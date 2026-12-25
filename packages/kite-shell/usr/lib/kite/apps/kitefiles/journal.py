"""What was being copied or moved when the computer went off.

A copy that is cut short (a power cut, a flat battery, a crash, signing out)
leaves nothing wrong behind: the engine gives a file its name only once it is
whole. But the rest is missing, and nobody would say so. So each copy is written
down before it starts and crossed out when it is over; what is still written down
when Files opens is offered again: Continue, or Leave it.

    written(op, sources, dest, job.run)   the job's Result; on its worker thread
    interrupted()                         [Entry] nobody works on any more
    left(entry)                           the sources that are still there
    answer(entry, ask, cancel)            for engine.Job(ask_conflict=...): Continue
    clean(entry)                          its half-written files
    end(entry.path)                       crossed out

One small file each in ~/.local/state/kite/files, nothing that runs. No GTK.
From the phone's kitemedia/files/journal.py. Tested by tests/shell/test_files_journal.py.
"""
import json
import os
import re
import secrets
import stat
import time

from . import engine, names, places

PART = re.compile(r"^\.(?P<name>.*)" + re.escape(engine.PART) + r"[0-9a-f]{6}$", re.S)
KEPT_DAYS = 30              # one whose drive never came back
_state = {"leaving": False}


def folder():
    base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    return os.path.join(base, "kite", "files")


def leaving():
    """The session ends: a copy that is stopped now was not stopped by the
    person, so it stays written down."""
    _state["leaving"] = True


class Entry:
    def __init__(self, path, op, sources, dest, point="/", started=0):
        self.path, self.op, self.sources, self.dest = path, op, sources, dest
        self.point, self.started = point, started


# ------------------------------------------------------------ written down --
def _born(pid):
    """When the process PID began (the kernel's ticks), or None: a number is
    used again after a restart."""
    try:
        with open("/proc/%d/stat" % pid, "rb") as f:
            return int(f.read().rsplit(b")", 1)[1].split()[19])
    except (OSError, ValueError, IndexError):
        return None


def _boot():
    try:
        with open("/proc/sys/kernel/random/boot_id", encoding="ascii") as f:
            return f.read().strip()
    except OSError:
        return ""


def _at_once(op, sources, dest):
    """A move on one drive only gives names: over before it is written down."""
    if op != "move":
        return False
    try:
        return all(engine._same_device(s, dest) for s in sources)
    except OSError:
        return False


def begin(op, sources, dest):
    """Write it down; the file's path, or None when even that failed (a full
    disk must not keep anybody from moving things off it)."""
    dest = os.path.abspath(dest)
    data = {"op": op, "sources": [os.path.abspath(s) for s in sources], "dest": dest,
            "point": places.mount_of(dest)[0], "pid": os.getpid(), "born": _born(os.getpid()),
            "boot": _boot(), "started": int(time.time())}
    path = os.path.join(folder(), "copy-%s.json" % secrets.token_hex(6))
    try:
        os.makedirs(folder(), mode=0o700, exist_ok=True)
        with open(path + ".new", "w", encoding="ascii") as f:       # (json writes odd bytes as \\udcXX)
            json.dump(data, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(path + ".new", path)
        fd = os.open(folder(), os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            os.fsync(fd)                # its name too
        finally:
            os.close(fd)
        return path
    except OSError:
        end(path + ".new")
        end(path)
        return None


def end(ticket):
    if ticket:
        try:
            os.unlink(ticket)
        except OSError:
            pass


def written(op, sources, dest, run, instead=None):
    """RUN() with the job written down until it is over. INSTEAD: the entry
    this one continues, crossed out once this one is written."""
    ticket = None if dest is None or _at_once(op, sources, dest) else begin(op, sources, dest)
    if instead is not None and (ticket or dest is None):
        end(instead.path)
    result = None
    try:
        result = run()
        if instead is not None and not ticket:      # (that could not be written down: the old one held till here)
            end(instead.path)
        return result
    finally:
        if not (_state["leaving"] and (result is None or result.cancelled)):
            end(ticket)


# ------------------------------------------------------------ and read again --
def _entries():
    """[(Entry, still at work)]; what is no entry is taken away."""
    out = []
    try:
        listed = sorted(os.listdir(folder()))
    except OSError:
        return out
    for name in listed:
        path = os.path.join(folder(), name)
        if name.startswith("copy-") and name.endswith(".json.new"):
            try:
                if time.time() - os.stat(path).st_mtime > 60:       # the power went while it was written
                    os.unlink(path)
            except OSError:
                pass
        if not (name.startswith("copy-") and name.endswith(".json")):
            continue
        try:
            with open(path, encoding="ascii") as f:
                data = json.load(f)
            entry = Entry(path, data["op"], data["sources"], data["dest"], data["point"], int(data["started"]))
            good = entry.op in ("copy", "move") and entry.sources and isinstance(entry.sources, list) and \
                all(isinstance(p, str) and p.startswith("/") for p in entry.sources + [entry.dest, entry.point])
            working = data["boot"] == _boot() and data["born"] is not None and _born(int(data["pid"])) == data["born"]
        except FileNotFoundError:
            continue
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            good = working = False
        if good:
            out.append((entry, working))
        else:
            end(path)
    return out


def left(entry):
    """The sources that are still there; what is not was moved, or is gone."""
    return [s for s in entry.sources if os.path.lexists(s)]


def interrupted():
    """What can be gone on with now, the newest first. One whose drive is not
    here waits for it; a move with nothing left to move was in fact over."""
    out = []
    for entry, working in _entries():
        if working:
            continue
        if not (os.path.isdir(entry.dest) and places.mount_of(entry.dest)[0] == entry.point):
            here = False                # the drive is away (its empty mount point is not the drive)
        else:
            here = bool(left(entry))
            if not here and all(os.path.isdir(os.path.dirname(s)) for s in entry.sources):
                clean(entry)
                end(entry.path)
                continue
        if here:
            out.append(entry)
        elif not -86400 < time.time() - entry.started < KEPT_DAYS * 86400:
            end(entry.path)
    return sorted(out, key=lambda e: -e.started)


def words(entry):
    """What the note in Files says."""
    n = len(entry.sources)
    return "%s %s to “%s” was interrupted." % (
        "Moving" if entry.op == "move" else "Copying",
        "“%s”" % names.base(entry.sources[0]) if n == 1 else "%d items" % n, names.base(entry.dest) or entry.dest)


# ----------------------------------------------------------------- continue --
def answer(entry, ask, cancel=None):
    """The engine's questions about names that are there: what this copy itself
    brought over is not asked about. ASK(conflict) for anything else."""
    chosen = {}         # "do the same for the others", kept here: the engine would use it for our own files too

    def ask_conflict(clash):
        if clash.kind == "folder":
            return engine.MERGE, False
        if clash.kind == "file" and abs(clash.src_mtime - clash.dst_mtime) < 2.1:       # (FAT: to two seconds)
            whole = cut = False
            if clash.dst_size <= clash.src_size:
                whole, cut = _compare(clash.src, clash.dst, cancel)
            if whole and entry.op == "copy":
                return engine.SKIP, False           # it is there
            # The same name, size and time are no proof that the words are there: a stick that lost its
            # power may have a file's name and nothing in it. A move takes its source away, so after another whole copy.
            if whole or cut or _made_since(clash.dst, entry.started):
                return engine.REPLACE, False
        reply = chosen.get(clash.kind, chosen.get("*"))
        if reply in clash.choices:
            return reply, False
        reply, for_all = ask(clash)
        if for_all:
            chosen[clash.kind] = chosen["*"] = reply
        return reply, False
    return ask_conflict


def _made_since(path, started):
    """Is the file PATH itself (not its date) from this copy? FAT cannot say."""
    try:
        return os.lstat(path).st_ctime >= started - 2
    except OSError:
        return False


def _compare(source, copy, cancel=None):
    """(COPY is the same as SOURCE, COPY is SOURCE cut short: the beginning of
    it and then nothing, or only zeros)."""
    begun = True
    try:
        with open(source, "rb") as a, open(copy, "rb") as b:
            while True:
                if cancel is not None and cancel.is_set():
                    raise engine.Cancelled()
                one, other = a.read(engine.CHUNK), b.read(engine.CHUNK)
                if begun and one == other:
                    if not one:
                        return True, False
                    continue
                if begun:
                    begun = False
                    same = os.path.commonprefix((one, other))
                    if other[len(same):].strip(b"\0"):
                        return False, False
                elif other.strip(b"\0"):
                    return False, False
                if not other:
                    return False, True
    except OSError:
        return False, False


# --------------------------------------------------------- half-written files --
def clean(entry):
    """Remove the half-written files of ENTRY, and nothing else: only names the
    engine gives, in the target folder and in the folders this copy made there.
    None while another copy works in that folder: they may be its own."""
    for other, working in _entries():
        if working and (_inside(other.dest, entry.dest) or _inside(entry.dest, other.dest)):
            return 0
    tops = {os.path.basename(s) for s in entry.sources}
    gone = 0

    def drop(where, wanted):
        nonlocal gone
        try:
            listed = os.listdir(where)
        except OSError:
            return
        for name in listed:
            found = PART.match(name)
            if not found or (wanted is not None and found.group("name") not in wanted):
                continue
            path = os.path.join(where, name)
            try:
                st = os.lstat(path)
                if not stat.S_ISDIR(st.st_mode) and st.st_uid == os.getuid():
                    os.unlink(path)
                    gone += 1
            except OSError:
                pass
    drop(entry.dest, tops | {n[:60] for n in tops})
    for top in tops:
        made = os.path.join(entry.dest, top)
        if os.path.isdir(made) and not os.path.islink(made):
            for where, _folders, _files in os.walk(made):       # (follows no link)
                drop(where, None)
    return gone


def _inside(path, other):
    return path == other or path.startswith(other.rstrip("/") + "/")
