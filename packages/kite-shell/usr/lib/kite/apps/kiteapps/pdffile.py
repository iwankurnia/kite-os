"""PDF files on the disk, for Preview: held from the moment they are opened, taken apart and put together by qpdf within
limits, and looked at before one takes another's place. No GTK here.

Neither qpdf nor Poppler says that the disk was full: both end well with an empty or a cut file (27 December 2026). So
what they wrote is looked at (whole()) before anything is replaced by it. Working files have no name (Nameless): a crash
leaves none behind, and no name of a person's file or folder goes to qpdf on its standard input."""
import errno
import json
import os
import re
import shutil
import stat
import subprocess
import threading

from . import common

NO_ROOM = "There is no room left on this disk. The file is as it was, and what you did is still here."
TOO_MUCH = "This PDF takes more memory or time than Preview gives it. Nothing was replaced."
KEEP_MOST = 100 << 20               # bytes: a larger PDF is not copied at the first change (Held.keep)
ANSWER_MOST = 48 << 20              # bytes of JSON that are read: it takes some ten times that in memory


def own(fd):
    """The way to a file that is open here, for this program and for qpdf."""
    return "/proc/%d/fd/%d" % (os.getpid(), fd)


class Nameless:
    """A working file without a name: gone with its last user, also after a crash. In memory (PRIVATE: what is not
    protected while it is worked on), else on the disk the home is on."""

    def __init__(self, private=False):
        self.fd = -1
        if not private:
            folder = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "kite")
            try:
                os.makedirs(folder, mode=0o700, exist_ok=True)
                self.fd = os.open(folder, os.O_TMPFILE | os.O_RDWR | os.O_CLOEXEC, 0o600)
            except OSError:
                pass                                        # a file system that has no such files
        if self.fd < 0:
            self.fd = os.memfd_create("kite-preview", os.MFD_CLOEXEC)
        self.path = own(self.fd)

    def __del__(self):
        if self.fd >= 0:
            os.close(self.fd)


def _mark(st):
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns


class Held:
    """A PDF as it was when it was opened, whatever happens to its name: saving, exporting and printing start from it, what
    was done can still be undone after Save, and the file may be renamed or deleted meanwhile."""

    def __init__(self, path):
        self.fd = self.place = -1
        self.fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC)
        self.path = own(self.fd)                # stays the same, also when keep() puts a copy behind it
        self.place = os.dup(self.fd)            # the file itself: follows its name
        self.mark = _mark(os.fstat(self.fd))
        self.kept = False
        self.lock = threading.Lock()

    def __del__(self):
        for fd in (self.fd, self.place):
            if fd >= 0:
                os.close(fd)

    def touched(self):
        """Whether another program wrote into the very file that is held. (Most put a new one in its place.)"""
        return not self.kept and _mark(os.fstat(self.fd)) != self.mark

    def keep(self):
        """A copy of our own, at the first change: a program that writes into the file cannot spoil what is saved."""
        with self.lock:
            size = os.fstat(self.fd).st_size
            if self.kept or self.touched() or size > KEEP_MOST:
                return
            try:
                copy, at = Nameless(), 0
                while at < size:
                    part = os.pread(self.fd, 1 << 20, at)
                    if not part:
                        return
                    done = 0
                    while done < len(part):
                        done += os.write(copy.fd, part[done:])
                    at += len(part)
                if self.touched():                          # while it was copied
                    return
                os.dup2(copy.fd, self.fd, inheritable=False)
                self.kept = True
            except OSError:
                pass                                        # no room for it: the file itself has to do

    def whereabouts(self, path):
        """What became of the file opened at PATH: ("same", PATH), ("moved", where it is now), ("other", PATH) when
        something else is there or it was changed, ("gone", None)."""
        try:
            return ("same" if _mark(os.stat(path)) == self.mark else "other"), path
        except OSError:
            pass
        try:
            now = os.readlink("/proc/self/fd/%d" % self.place)
            if _mark(os.stat(now)) == self.mark and "/Trash/" not in now and "/.Trash" not in now:
                return "moved", now
        except OSError:
            pass
        return "gone", None

    def written(self, path):
        """Our own Save put a new file at PATH: that is the one to know again."""
        fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC)
        os.dup2(fd, self.place, inheritable=False)
        os.close(fd)
        self.mark = _mark(os.fstat(self.place))
        self.kept = True                        # (what is held is the first one, which nobody can reach by a name now)


# ---------------------------------------------------- what was written --
def whole(path, pages, password=None):
    """Raise unless a whole PDF of PAGES pages is at PATH: an end, a table where the end says it is (a hole before it
    moves it), and Poppler opens it."""
    from gi.repository import Gio, GLib, Poppler
    try:
        with open(path, "rb") as f:
            size = f.seek(0, os.SEEK_END)
            f.seek(max(0, size - 2048))
            tail = f.read()
            m = re.search(rb"startxref\s+(\d+)\s+%%EOF\s*$", tail)
            table = b""
            if m:
                f.seek(int(m.group(1)))
                table = f.read(40)
        good = re.match(rb"\s*(xref|\d+\s+\d+\s+obj)", table) is not None
        if good:
            doc = Poppler.Document.new_from_file(Gio.File.new_for_path(path).get_uri(), password)
            good = doc.get_n_pages() == pages
    except (GLib.Error, OverflowError):
        good = False
    if good:
        return
    room = os.statvfs(path)
    if room.f_bavail * room.f_frsize < 4 << 20:
        raise OSError(errno.ENOSPC, NO_ROOM)
    raise RuntimeError("What was written is not a whole PDF, so nothing was replaced. The file is as it was, and what you did "
                       "is still here.")


def put(source, target):
    """Copy SOURCE's bytes over the file at TARGET; a full disk is an error."""
    with open(source, "rb") as a, open(target, "wb") as b:
        shutil.copyfileobj(a, b, 1 << 20)


def sweep(folder):
    """Take away what a Save of ours that never ended (a crash, a power cut) left in FOLDER: hidden copies of the
    person's file. Only this account's own files, named as ours, whose program is gone (its number and the moment it
    began are in the name; names without them: from before the computer was started)."""
    try:
        with open("/proc/stat", "rb") as f:
            booted = int(re.search(rb"^btime (\d+)", f.read(), re.M).group(1))
        with os.scandir(folder) as entries:
            found = [(e.name, m) for e in entries for m in [_LEFT.fullmatch(e.name)] if m]
    except (OSError, AttributeError):
        return
    for name, m in found:
        path = os.path.join(folder, name)
        try:
            st = os.lstat(path)
            if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_nlink != 1:
                continue
            if common.began(int(m.group(1))) != m.group(2) if m.group(1) else st.st_mtime < booted:
                os.unlink(path)
        except OSError:
            pass


_LEFT = re.compile(r"\.kite-(?:save|preview)-(?:(\d+)-(\d+)-)?[a-z0-9_]{8}(?:\.\w{1,5})?")


# ----------------------------------------------------------------- qpdf --
class TooMuch(RuntimeError):
    """A PDF that would take more memory or time than it is worth."""


def qpdf(args, password=None, lines=None, seconds=600):
    """Run qpdf with ARGS; what it says. PASSWORD goes in on its standard input: on the command line every program that
    runs could read it. LINES: arguments that go there as well, for the one option that takes a password in no other
    way; never a name of the person's in them. It may take memory in proportion to the files, and so much time."""
    sizes = 0
    for a in args + (lines or []):
        try:
            sizes += os.stat(a.split("=", 1)[-1]).st_size if "/" in a else 0
        except (OSError, ValueError):
            pass
    memory = min(2 << 30, (256 << 20) + 40 * sizes)
    given = lines if lines is not None else [password] if password is not None else []
    if any("\n" in g or "\r" in g for g in given):
        raise RuntimeError("A password cannot have a line break in it.")
    command = ["prlimit", "--as=%d" % memory, "--core=0", "--", "qpdf"] + (
        ["@-"] if lines is not None else ["--password-file=-"] if password is not None else []) + args
    said = Nameless(private=True)
    run = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=said.fd)
    late = threading.Timer(seconds, run.kill)
    late.start()
    try:
        try:
            run.stdin.write("".join(g + "\n" for g in given).encode())
            run.stdin.close()
        except BrokenPipeError:
            pass
        out, size = [], 0
        while True:
            part = run.stdout.read(1 << 20)
            if not part:
                break
            size += len(part)
            if size > ANSWER_MOST:
                raise TooMuch(TOO_MUCH)
            out.append(part)
        code = run.wait()
    finally:
        late.cancel()
        run.stdout.close()
        if run.poll() is None:
            run.kill()
            run.wait()
    words = os.pread(said.fd, 16 << 20, 0).decode("utf-8", "replace").strip()
    if code < 0 or "bad_alloc" in words:                # (it leaves out what it had no room for, and calls that a warning)
        raise TooMuch(TOO_MUCH)
    if code not in (0, 3):                              # 3: written, with warnings
        raise RuntimeError(words[:2000] or "qpdf failed")
    return b"".join(out)


def objects(path, password=None, more=(), seconds=60):
    """What is in the PDF at PATH, as qpdf's --json=2 puts it: its "pages" and its objects ("qpdf")."""
    return json.loads(qpdf(["--json=2", "--json-key=pages", "--json-key=qpdf", *more, path], password, seconds=seconds))


def page_objects(path, numbers):
    """The same, but only what has to be known to put something on the pages NUMBERS: a PDF may have a million objects."""
    pages = json.loads(qpdf(["--json=2", "--json-key=pages", path]))["pages"]
    wanted, known, head = {pages[n]["object"] for n in numbers}, {}, {}
    while wanted:
        got = json.loads(qpdf(["--json=2", "--json-key=qpdf", "--json-object=trailer"] +
                              ["--json-object=" + ref.rsplit(" ", 1)[0].replace(" ", ",") for ref in sorted(wanted)] + [path]))["qpdf"]
        head = got[0]
        known.update(got[1])
        found = [(known.get("obj:" + ref) or {}).get("value") for ref in wanted]
        more = [d.get(key) for d in found if isinstance(d, dict)
                for key in ("/Parent", "/Annots", "/MediaBox", "/CropBox", "/Rotate")]
        wanted = {ref for ref in more if isinstance(ref, str) and ref.endswith(" R") and "obj:" + ref not in known}
    return {"pages": pages, "qpdf": [head, known]}


def update(path, changes, out):
    """Write the PDF at PATH to OUT with CHANGES (qpdf's JSON); everything else in it stays as it was."""
    said = Nameless(private=True)
    with open(said.path, "w", encoding="utf-8") as f:
        json.dump(changes, f)
    qpdf([path, "--update-from-json=" + said.path, out])


def unlock(path, password, out):
    """Write the PDF at PATH to OUT without its password (for a private working copy: qpdf then adds to it as to any
    other)."""
    qpdf(["--decrypt", path, out], password)


def lock(plain, original, password, out):
    """Write PLAIN to OUT, protected as ORIGINAL is (opened with PASSWORD): the same passwords, encryption and
    permissions. All three are to be ways to open files (own()), not names."""
    qpdf([], lines=[plain, "--copy-encryption=" + original, "--encryption-file-password=" + password, out])

