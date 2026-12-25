"""The files in a container or in a volume, through the engine (no GTK).

    ContainerFiles(client, ident, running)      a container's
    VolumeFiles(client, volume)                 a volume's (through a Helper container)
        .list(path) -> [entry]                  folders first; entry: name, path, kind ("folder",
                                                "file", "link", "other"), size, mtime, mode, owner, target, mark
        .read(path, limit) -> (bytes, tarinfo)  .write(path, bytes, like=tarinfo)
        .save(path, folder)                     to this computer; the new file's or folder's path
        .put(paths, folder)                     from this computer
        .make_folder(path)   .delete(path)
        .can_delete                             False: needs the container to run
        .close()
    volume_clone / volume_empty / volume_export / volume_import
    parse_listing(bytes, folder), tree_of(file object)

A running container lists its folders itself (find and stat, which every image with a shell has).
One that is stopped, or has no shell, is read as the tar the engine makes of it: slower, and only
the first time.
"""
import gzip
import io
import lzma
import os
import posixpath
import stat as stat_mod
import tarfile
import time
import zlib

from . import containers, engine

MARK = {0: "changed", 1: "added", 2: "deleted"}
LIST = ('test -d "$1/." || exit 9; find "$1/." -mindepth 1 -maxdepth 1 -exec stat -c "\1%f %s %Y %U:%G %N" {} + 2>/dev/null; true')
TREE_MAX = 400000               # files read of a stopped container at most
HELPER_IMAGE = "docker.io/library/busybox:latest"
HELPER_LIFE = 1800              # s: it ends by itself when the app could not end it


def clean(path):
    path = posixpath.normpath("/" + (path or "").lstrip("/"))
    return "/" if path in ("//", ".") else path


def entry(name, folder, mode, size, mtime, owner="", target=""):
    kind = ("folder" if stat_mod.S_ISDIR(mode) else "link" if stat_mod.S_ISLNK(mode)
            else "file" if stat_mod.S_ISREG(mode) else "other")
    return {"name": name, "path": posixpath.join(folder, name), "kind": kind, "size": size, "mtime": mtime,
            "mode": stat_mod.filemode(mode), "owner": owner, "target": target, "mark": ""}


def ordered(entries):
    return sorted(entries, key=lambda e: (e["kind"] != "folder", e["name"].lower(), e["name"]))


def _unquote(text):
    """GNU stat puts names in quotes ('a b', "it's", 'a'$'\\n''b'), BusyBox puts none."""
    if text[:1] not in "'\"":
        return text, ""
    out, i, more = [], 0, ""
    while i < len(text):
        if text[i] == "'":
            end = text.find("'", i + 1)
            if end < 0:
                return text, ""
            out.append(text[i + 1:end])
            i = end + 1
        elif text[i] == '"':
            end = text.find('"', i + 1)
            if end < 0:
                return text, ""
            out.append(text[i + 1:end])
            i = end + 1
        elif text.startswith("$'", i):
            end = i + 2
            while end < len(text) and text[end] != "'":
                end += 2 if text[end] == "\\" else 1
            try:
                out.append(text[i + 2:end].encode("latin-1", "backslashreplace").decode("unicode_escape")
                           .encode("latin-1").decode("utf-8", "replace"))
            except (UnicodeDecodeError, UnicodeEncodeError):
                out.append(text[i + 2:end])
            i = end + 1
        elif text[i] == "\\" and i + 1 < len(text):
            out.append(text[i + 1])
            i += 2
        else:
            more = text[i:]
            break
    return "".join(out), more


def parse_listing(data, folder):
    """The answer to LIST: one "\\1MODE SIZE TIME USER:GROUP NAME" each."""
    out = []
    for part in data.decode("utf-8", "replace").split("\1")[1:]:
        fields = part.rstrip("\n").split(" ", 4)
        if len(fields) < 5:
            continue
        try:
            mode, size, mtime = int(fields[0], 16), int(fields[1]), int(fields[2])
        except ValueError:
            continue
        name, more = _unquote(fields[4])
        target = ""
        if stat_mod.S_ISLNK(mode):
            if more.startswith(" -> "):
                target = _unquote(more[4:])[0]
            elif " -> " in name:                # BusyBox: no quotes
                name, target = name.split(" -> ", 1)
        name = name.rsplit("/", 1)[-1] if not name.endswith("/") else posixpath.basename(name.rstrip("/"))
        if name and name != ".":
            out.append(entry(name, folder, mode, size, mtime, fields[3], target))
    return out


_KINDS = {tarfile.DIRTYPE: stat_mod.S_IFDIR, tarfile.SYMTYPE: stat_mod.S_IFLNK, tarfile.CHRTYPE: stat_mod.S_IFCHR,
          tarfile.BLKTYPE: stat_mod.S_IFBLK, tarfile.FIFOTYPE: stat_mod.S_IFIFO}


def tree_of(stream, base="/"):
    """{folder: {name: entry}} of the tar STREAM, whose names start at BASE's own last part."""
    tree = {}
    tar = tarfile.open(fileobj=stream, mode="r|*")
    top = posixpath.basename(base.rstrip("/"))
    for n, info in enumerate(tar):
        if n >= TREE_MAX:
            break
        name = posixpath.normpath("/" + info.name).lstrip("/")
        if top:
            name = name[len(top):].lstrip("/") if name == top or name.startswith(top + "/") else name
        if not name or name == ".":
            continue
        folder, _slash, leaf = name.rpartition("/")
        folder = clean(posixpath.join(base, folder))
        mode = info.mode | _KINDS.get(info.type, stat_mod.S_IFREG)
        tree.setdefault(folder, {})[leaf] = entry(leaf, folder, mode, info.size, int(info.mtime), "", info.linkname)
        tar.members = []                        # a stream keeps every member it has read
    return tree


class ContainerFiles:
    root = "/"

    def __init__(self, client, ident, running=False):
        self.client, self.ident, self.running = client, ident, running
        self.tree = None
        self.marks = None

    @property
    def can_delete(self):
        return self.running

    def close(self):
        pass

    def inner(self, path):
        """PATH as the container knows it."""
        return clean(path)

    def forget(self):
        self.tree = self.marks = None

    # ---- looking ----
    def list(self, path):
        path = clean(path)
        found = None
        if self.running:
            found = self._ask(path)
        if found is None:
            found = self._from_tar(path)
        marks = self.changes()
        for e in found:
            e["mark"] = marks.get(self.inner(e["path"]), "")
        here = self.inner(path).rstrip("/") + "/"
        names = {e["name"] for e in found}
        for gone, kind in marks.items():        # what the image has and the container deleted
            if kind == "deleted" and gone.startswith(here) and "/" not in gone[len(here):] and gone[len(here):] not in names:
                e = entry(gone[len(here):], path, stat_mod.S_IFREG, 0, 0)
                e["mark"], e["mode"] = kind, ""
                found.append(e)
        return ordered(found)

    def _ask(self, path):
        try:
            code, out, _err = self.client.exec_run(self.ident, ["sh", "-c", LIST, "sh", self.inner(path).rstrip("/")], user="0")
        except engine.EngineError as e:
            if e.status in (404, 409) or "running" in str(e).lower():
                self.running = False            # it stopped meanwhile
            return None
        if code == 9:
            raise engine.EngineError("%s is not a folder." % path, 404)
        if code != 0 or (not out and code is None):
            return None                         # no shell in it
        return parse_listing(out, path)

    def _from_tar(self, path):
        if self.tree is None:
            box = {}

            def take(response):
                box["tree"] = tree_of(response, self.inner("/"))
            self.client.archive_get(self.ident, self.inner("/"), take)
            self.tree = box["tree"]
        if path != "/" and path not in self.tree:
            folder, name = posixpath.split(path)
            known = self.tree.get(folder, {}).get(name)
            if known is None or known["kind"] != "folder":
                raise engine.EngineError("%s is not a folder." % path, 404)
        return [dict(e) for e in self.tree.get(path, {}).values()]

    def changes(self):
        if self.marks is None:
            try:
                self.marks = {c.get("Path"): MARK.get(c.get("Kind"), "") for c in self.client.changes(self.ident)}
            except engine.EngineError:
                self.marks = {}
        return self.marks

    # ---- one file ----
    def read(self, path, limit=2 << 20):
        got = {}

        def take(response):
            tar = tarfile.open(fileobj=response, mode="r|*")
            info = tar.next()
            if info is None or not info.isreg():
                raise engine.EngineError("%s is not a file." % path)
            if info.size > limit:
                raise engine.EngineError("%s is too large to show here (%d MB). Save it to this computer." % (
                    posixpath.basename(path), info.size >> 20))
            got["data"], got["info"] = tar.extractfile(info).read(), info
        self.client.archive_get(self.ident, self._followed(path), take)
        return got["data"], got["info"]

    def _followed(self, path):
        """Where the link PATH leads (the engine sends the link itself)."""
        path = self.inner(path)
        for _ in range(8):
            got = {}

            def take(response):
                info = tarfile.open(fileobj=response, mode="r|*").next()
                got["to"] = info.linkname if info is not None and info.issym() else None
            self.client.archive_get(self.ident, path, take)
            if not got["to"]:
                break
            path = clean(posixpath.join(posixpath.dirname(path), got["to"]))
        return path

    def write(self, path, data, like=None):
        """A file that was there (LIKE, from read()) keeps its rights, and its owner while the container
        runs: the engine's archives name root for every file. True when the owner may have changed."""
        target = self._followed(path) if like is not None else self.inner(path)
        owner = None
        if like is not None and self.running:
            code, out, _err = self.client.exec_run(self.ident, ["stat", "-c", "%u:%g", target], user="0")
            owner = out.decode("ascii", "replace").strip() if code == 0 else None
        info = tarfile.TarInfo(posixpath.basename(target))
        info.size, info.mtime = len(data), int(time.time())
        info.mode = like.mode if like is not None else 0o644
        if like is not None:
            info.uid, info.gid = like.uid, like.gid
        self._put([(info, data)], posixpath.dirname(target))
        if owner and owner != "0:0":
            code, _out, _err = self.client.exec_run(self.ident, ["chown", owner, target], user="0")
            return code != 0
        return like is not None and owner is None

    def _put(self, members, folder):
        out = io.BytesIO()
        with tarfile.open(fileobj=out, mode="w") as tar:
            for info, data in members:
                tar.addfile(info, io.BytesIO(data))
        try:
            self.client.archive_put(self.ident, folder, out.getvalue())
        except engine.EngineError as e:
            if "resource busy" in str(e):
                raise engine.EngineError("%s cannot be written from here: the engine puts it there itself (as hosts, hostname and "
                                         "resolv.conf), or it is a file of this computer." % posixpath.join(folder, members[0][0].name)) from None
            if "read-only" in str(e).lower():
                raise engine.EngineError("That folder is read only in the container.") from None
            raise
        self.forget()

    def make_folder(self, path):
        path = self.inner(path)
        info = tarfile.TarInfo(posixpath.basename(path))
        info.type, info.mode, info.mtime = tarfile.DIRTYPE, 0o755, int(time.time())
        self._put([(info, b"")], posixpath.dirname(path))

    def delete(self, path):
        if clean(path) == "/":
            raise engine.EngineError("That is everything.")
        if not self.running:
            raise engine.EngineError("Start the container to delete files in it.")
        _code, _out, err = self.client.exec_run(self.ident, ["rm", "-rf", "--", self.inner(path)], user="0", timeout=300)
        if err.strip():
            raise engine.EngineError(err.decode("utf-8", "replace").strip()[:300])
        self.forget()

    # ---- to and from this computer ----
    def save(self, path, folder, box=None):
        """PATH into FOLDER of this computer, beside what is there (never over it)."""
        name = posixpath.basename(clean(path)) or "files"
        target = free_name(folder, name)
        part = target + ".part"
        os.mkdir(part)
        try:
            def take(response):
                with tarfile.open(fileobj=response, mode="r|*") as tar:
                    # nothing outside the folder, no devices, no setuid (Python's "data" rules)
                    for info in tar:
                        try:
                            tar.extract(info, part, set_attrs=True, filter="data")
                        except tarfile.FilterError:
                            continue            # a link that leads out of it, a device
            self.client.archive_get(self.ident, self.inner(path), take, box)
            inside = [n for n in os.listdir(part)]
            if box and box[-1].closed and box[-1].response is None:
                raise engine.EngineError("Stopped.")
            if len(inside) == 1:
                os.rename(os.path.join(part, inside[0]), target)
            elif inside:
                os.rename(part, target)
            else:
                raise engine.EngineError("There is nothing in it that can be saved here.")
            return target
        finally:
            if os.path.isdir(part):
                import shutil
                shutil.rmtree(part, ignore_errors=True)

    def put(self, paths, folder):
        """Files and folders of this computer into FOLDER; they belong to root there."""
        import tempfile

        def plain(info):
            info.uid = info.gid = 0
            info.uname = info.gname = "root"
            return info
        with tempfile.TemporaryFile(dir=os.path.expanduser("~/.cache") if os.path.isdir(os.path.expanduser("~/.cache"))
                                    else None) as f:
            with tarfile.open(fileobj=f, mode="w") as tar:
                for path in paths:
                    tar.add(path, arcname=os.path.basename(path.rstrip("/")), filter=plain)
            f.seek(0)
            self.client.archive_put(self.ident, self.inner(folder), f, timeout=3600)
        self.forget()


def free_name(folder, name):
    base, dot, ending = name.partition(".")
    if not base:
        base, dot, ending = name, "", ""
    n, path = 1, os.path.join(folder, name)
    while os.path.lexists(path):
        n += 1
        path = os.path.join(folder, "%s (%d)%s%s" % (base, n, dot, ending))
    return path


# --------------------------------------------------------------- volumes --
class Helper:
    """A small container of the app's own with VOLUMES ({volume name: folder}) in it, to reach their files as
    the engine does: a rootless volume may belong to accounts only the engine can act as, and Docker's belong
    to root. It has no network, ends by itself and is not shown in the lists."""

    def __init__(self, client, volumes, say=None):
        self.client = client
        self.ident = None
        problem = None
        for image in self._images():
            try:
                self.ident = self._start(image, volumes)
                return
            except engine.EngineError as e:
                problem = e
                if e.status == 404 and "volume" in str(e).lower():
                    raise
        if say is not None:
            say("Getting busybox (4 MB), which reads the volume…")
        try:
            client.pull_sync(HELPER_IMAGE)
            self.ident = self._start(HELPER_IMAGE, volumes)
        except engine.EngineError as e:
            raise engine.EngineError("The volume's files need a small image with a shell (busybox), and it could "
                                     "not be had: %s" % (e if problem is None else "%s; %s" % (e, problem))) from None

    def _images(self):
        """Images here that may have a shell, the likeliest first; three tries are enough."""
        rows = [r for r in containers.image_rows(self.client.images()) if not r["dangling"]]

        def rank(row):
            words = row["title"].lower()
            for n, name in enumerate(("busybox", "alpine", "debian", "ubuntu")):
                if name in words:
                    return n, row["size"]
            return 9, row["size"]
        return [r["id"] for r in sorted(rows, key=rank)[:3]]

    def _start(self, image, volumes):
        body = {"Image": image, "Entrypoint": ["sh", "-c", "sleep %d" % HELPER_LIFE], "Cmd": [], "User": "0",
                "Labels": {containers.HELPER_LABEL: "1"}, "StopSignal": "SIGKILL",
                "HostConfig": {"AutoRemove": True, "NetworkMode": "none",
                               "Binds": ["%s:%s" % (name, where) for name, where in volumes.items()]}}
        ident = self.client.create(body)
        try:
            self.client.start(ident)
        except engine.EngineError:
            try:
                self.client.remove(ident, force=True)
            except engine.EngineError:
                pass
            raise
        return ident

    def run(self, script, timeout=3600):
        code, _out, err = self.client.exec_run(self.ident, ["sh", "-c", script], user="0", timeout=timeout)
        if code:
            raise engine.EngineError(err.decode("utf-8", "replace").strip()[:300] or "It failed (exit code %s)." % code)

    def close(self):
        ident, self.ident = self.ident, None
        if ident:
            try:
                self.client.remove(ident, force=True)
            except engine.EngineError:
                pass

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


class VolumeFiles(ContainerFiles):
    can_delete = True

    def __init__(self, client, volume, say=None):
        super().__init__(client, "", True)
        self.volume, self.say = volume, say
        self.helper = None
        self.marks = {}

    def ready(self):
        if self.helper is None:
            self.helper = Helper(self.client, {self.volume: "/volume"}, self.say)
            self.ident = self.helper.ident

    def list(self, path):
        self.ready()
        self.running = True
        try:
            return super().list(path)
        except engine.EngineError as e:
            if e.status != 404 or "container" not in str(e).lower():
                raise
            self.helper = None                  # it ended by itself after half an hour
            self.ready()
            return super().list(path)

    def inner(self, path):
        return clean("/volume" + clean(path))

    def forget(self):
        self.tree, self.marks = None, {}

    def close(self):
        if self.helper is not None:
            self.helper.close()
            self.helper = None


def users_of(client, volume):
    """The running containers that have VOLUME: they are stopped while its files are exchanged."""
    out = []
    for c in client.containers(all=False):
        if any(m.get("Type") == "volume" and m.get("Name") == volume for m in c.get("Mounts") or []) \
                and (c.get("State") or "").lower() in ("running", "paused"):
            out.append(c.get("Id"))
    return out


class Paused:
    """The containers that use VOLUME stand still meanwhile (stopped, and started again after)."""

    def __init__(self, client, volume):
        self.client, self.idents = client, users_of(client, volume)

    def __enter__(self):
        for ident in self.idents:
            self.client.stop(ident)

    def __exit__(self, *_):
        problems = []
        for ident in reversed(self.idents):
            try:
                self.client.start(ident)
            except engine.EngineError as e:
                problems.append(str(e))
        if problems and _[0] is None:
            raise engine.EngineError("It is done, but a container did not start again: %s" % "; ".join(problems))


def volume_clone(client, source, name, say=None):
    client.create_volume(name)
    try:
        with Paused(client, source), Helper(client, {source: "/from", name: "/to"}, say) as helper:
            helper.run("cp -a /from/. /to/")
    except engine.EngineError:
        try:
            client.remove_volume(name)
        except engine.EngineError:
            pass
        raise


def volume_empty(client, name, say=None):
    with Paused(client, name), Helper(client, {name: "/volume"}, say) as helper:
        helper.run("find /volume -mindepth 1 -delete")


def volume_export(client, name, path, say=None, box=None):
    """Everything in the volume as a .tar.gz, which `podman volume import` and Docker Desktop read."""
    part = path + ".part"

    def take(response):
        with gzip.open(part, "wb", compresslevel=5) as f, tarfile.open(fileobj=response, mode="r|*") as tar, \
                tarfile.open(fileobj=f, mode="w|") as out:
            for info in tar:
                name_in = posixpath.normpath(info.name)
                name_in = name_in[len("volume"):].lstrip("/") if name_in.split("/")[0] == "volume" else name_in
                if name_in in ("", "."):
                    continue
                info.name = "./" + name_in
                if info.islnk():                # a second name of a file in it
                    link = posixpath.normpath(info.linkname)
                    info.linkname = "./" + (link[len("volume"):].lstrip("/") if link.split("/")[0] == "volume" else link)
                out.addfile(info, tar.extractfile(info) if info.isreg() else None)
                tar.members, out.members = [], []
    try:
        with Paused(client, name), Helper(client, {name: "/volume"}, say) as helper:
            client.archive_get(helper.ident, "/volume", take, box)
        os.replace(part, path)
    finally:
        if os.path.exists(part):
            os.unlink(part)


def volume_import(client, name, path, say=None):
    """What is in the archive PATH (.tar, .tar.gz, .tar.xz) takes the place of what is in the volume."""
    try:
        # read to its end before anything is deleted: a download that was cut off begins well
        with tarfile.open(path, mode="r|*") as tar:
            for _info in tar:
                tar.members = []
    except (tarfile.TarError, OSError, EOFError, zlib.error, lzma.LZMAError) as e:
        raise engine.EngineError("%s is not an archive that can be read (%s)." % (os.path.basename(path), e)) from None
    with Paused(client, name), Helper(client, {name: "/volume"}, say) as helper:
        helper.run("find /volume -mindepth 1 -delete")
        with open(path, "rb") as f:
            client.archive_put(helper.ident, "/volume", f, timeout=3600)
