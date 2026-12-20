"""The signs that an app is using the microphone or the camera, as Windows 11
shows them: a red microphone and a red camera at the front of the tray,
beside "Your screen is being shared" (kiteshell/screenshare.py), while any app
records sound or has a camera open. Part of kite-shell.

    hover    "Brave is using your microphone"
             "Brave and Sound Recorder are using your microphone"
    click    a small card with the apps and their icons; the microphone's
             has "Sound settings" under them (Settings > Sound). Settings has
             no camera page, so the camera's card is the list alone.

The microphone: a recording is a PulseAudio "source output" (PipeWire's pulse
server shows every recording stream of PipeWire's own apps there too) that is
not paused (corked) and records from a real source, not from a ".monitor"
(what a sink plays: a screen recording's sound, Windows does not count it
either). KiteOS's own sound filters are not apps: the microphone's noise
reduction (kite-mic: its "kite.mic.capture" stream records the microphone
whenever an app records from it) and the speaker and headphone filters
(kitesettings.pactl.is_own_filter). Settings > Sound's input level meter is
counted, as Windows counts its own Settings.

The camera: a process has a V4L2 capture node (/dev/videoN that udev marks
":capture:"; not the metadata nodes beside them) open. The kernel reports
every open and close of a watched node by any process through inotify
(IN_OPEN, IN_CLOSE_*; checked on this kernel on a character device); each
burst of those is followed, 150 ms later, by one look through /proc/*/fd to
see who holds a node now. That is when the apps are named. The shell's own
short looks at the room's light (auto brightness: kiteshell/camlight.py, run
from the shell or Settings, and the v4l2-ctl it runs) never show the sign: a
look that is over within the 150 ms is not even looked for, and a longer one
is recognised by its command and left out. The Camera app and facial
recognition (Howdy) do count. Howdy runs as root, whose open files the shell
cannot read: an open the kernel reported that no readable process explains is
put down to Howdy while a Howdy process is running ("Facial recognition"),
and forgotten otherwise. PipeWire holds the node for apps that use the camera
through it (the camera portal): those apps are found in one `pw-dump`, the
streams linked to a camera node.

Battery: nothing new runs while nothing records. The microphone shares the
`pactl subscribe` the shell already runs for the volume (kiteshell/media.py,
watch_events); only the lines about recordings and sources lead to a read, two
short pactl runs 100 ms after a burst. The camera is one inotify descriptor
(the capture nodes and /dev itself, for a camera plugged in later) that wakes
the shell only when a node is opened or closed. No timer, no polling.

    python3 -m kiteshell.privacy --test-print   follow both, printing every
                                                change, without the shell
"""
import ctypes
import json
import os
import re
import struct
import sys

MIC = "microphone"
CAMERA = "camera"
ICONS = {MIC: "kite-microphone-in-use-symbolic", CAMERA: "kite-camera-in-use-symbolic"}
TITLES = {MIC: "Microphone in use", CAMERA: "Camera in use"}
SOUND_SETTINGS = "Sound settings"
UNKNOWN = "An app"
FACE = "Facial recognition"
FACE_ICON = "auth-face-symbolic"         # Settings > Sign-in's own
FALLBACK_ICONS = {MIC: "audio-input-microphone-symbolic", CAMERA: "camera-web-symbolic"}

MIC_FACILITIES = ("source-output", "source", "server")
MIC_SETTLE_MS = 100     # a recording that starts is several events: one read after them
CAMERA_SETTLE_MS = 150  # opens and closes within this are never looked for

# Recording streams of KiteOS's own that are an app's in all but name:
# the name the stream gives -> the .desktop Name to show.
OWN_STREAM_NAMES = {"KiteOS Settings": "Settings"}
# Programs that record for whoever runs them: their own name says nothing,
# the stream's application.name says more.
GENERIC_PROGRAMS = {"python3", "python", "sh", "bash", "dash", "parec", "pacat", "pw-record", "pw-cat",
                    "arecord", "gst-launch-1.0", "kite-apphost", "ffmpeg"}
INTERPRETERS = ("python", "perl", "ruby", "node", "sh", "bash", "dash")

# inotify (linux/inotify.h)
IN_CLOSE_WRITE = 0x00000008
IN_CLOSE_NOWRITE = 0x00000010
IN_OPEN = 0x00000020
IN_CREATE = 0x00000100
IN_DELETE = 0x00000200
IN_Q_OVERFLOW = 0x00004000
IN_IGNORED = 0x00008000
IN_ONLYDIR = 0x01000000
NODE_MASK = IN_OPEN | IN_CLOSE_WRITE | IN_CLOSE_NOWRITE
DIR_MASK = IN_CREATE | IN_DELETE | IN_ONLYDIR
EVENT = struct.Struct("iIII")
VIDEO_NAME = re.compile(r"^video\d+$")


def log(text):
    print("kiteshell.privacy: %s" % text, flush=True)


# ------------------------------------------------------------- the words --
def join_names(names):
    """"Brave", "Brave and Zoom", "Brave, Zoom and Teams" (no comma before
    "and"); four or more: "Brave, Zoom and 2 other apps"."""
    names = [n for n in names if n]
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    if len(names) <= 3:
        return ", ".join(names[:-1]) + " and " + names[-1]
    rest = len(names) - 2
    return "%s, %s and %d other apps" % (names[0], names[1], rest)


def tip(names, kind):
    """The tooltip: "Brave is using your microphone", "Brave and Sound
    Recorder are using your camera"."""
    names = unique([n for n in names if n]) or [UNKNOWN]
    verb = "is" if len(names) == 1 else "are"
    return "%s %s using your %s" % (join_names(names), verb, kind)


def unique(items):
    out = []
    for item in items:
        if item not in out:
            out.append(item)
    return out


# ------------------------------------------------------------ microphone --
def parse_sources_short(text):
    """`pactl list sources short`: {index (str): name}."""
    out = {}
    for line in (text or "").splitlines():
        parts = line.split("\t")
        if len(parts) >= 2 and parts[0].strip().isdigit():
            out[parts[0].strip()] = parts[1].strip()
    return out


def recorders(outputs_text, sources_text):
    """Who records, from `LC_ALL=C pactl list source-outputs` and `pactl
    list sources short`: [{"index", "app", "binary", "pid", "icon"}] of the
    streams that are not paused, record from a real source (not a monitor)
    and are not one of KiteOS's own filters."""
    from kitesettings import pactl
    sources = parse_sources_short(sources_text)
    out = []
    for block in pactl._blocks(outputs_text):
        if block["kind"] != "Source Output" or block["corked"]:
            continue
        props = block["properties"]
        if pactl.is_own_filter(props.get("node.name"), props):
            continue
        source = sources.get(str(block.get("source") or "").strip(), "")
        if source.endswith(".monitor") or props.get("stream.capture.sink") == "true":
            continue
        if source and pactl.is_own_filter(source, {}) and not source.startswith("kite.mic.input"):
            continue            # the speaker's or headphones' filter: what plays, not a microphone
        try:
            pid = int(props.get("application.process.id") or 0)
        except ValueError:
            pid = 0
        out.append({"index": block["index"], "app": (props.get("application.name") or "").strip(),
                    "binary": (props.get("application.process.binary") or "").strip(),
                    "pid": pid, "icon": (props.get("application.icon_name") or "").strip()})
    return out


MIC_SCRIPT = "pactl list source-outputs; printf '\\036'; pactl list sources short"


class MicWatch:
    """Which apps record, from the sound server's events. SCHEDULE(ms, fn)
    runs FN once after MS (returns an id), READ(done) reads MIC_SCRIPT's
    printout and calls done(text or None), ON_CHANGE(streams) gets the
    recordings (recorders()) when they change."""

    def __init__(self, schedule, read, on_change):
        self.schedule, self.read, self.on_change = schedule, read, on_change
        self.pending = 0
        self.reading = False
        self.again = False
        self.streams = []

    def event(self, event, facility):
        if facility not in MIC_FACILITIES:
            return
        if event == "gone" and facility == "server":
            self.take(None)
            return
        if not self.pending:
            self.pending = self.schedule(MIC_SETTLE_MS, self.due) or 1

    def due(self):
        self.pending = 0
        if self.reading:
            self.again = True
            return False
        self.reading = True
        self.read(self.done)
        return False

    def done(self, text):
        self.reading = False
        self.take(text)
        if self.again:
            self.again = False
            self.due()

    def take(self, text):
        streams = []
        if text:
            outputs, _sep, sources = text.partition("\x1e")
            streams = recorders(outputs, sources)
        key = sorted((s["index"], s["app"], s["binary"], s["pid"]) for s in streams)
        if key != sorted((s["index"], s["app"], s["binary"], s["pid"]) for s in self.streams):
            self.streams = streams
            self.on_change(streams)


# ---------------------------------------------------------------- camera --
def _read(path, binary=False):
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return None
    return data if binary else data.decode("utf-8", "replace")


def capture_nodes(dev="/dev", sysfs="/sys/class/video4linux", udev="/run/udev/data"):
    """/dev/videoN of every V4L2 node that captures pictures. udev's database
    says which do (ID_V4L_CAPABILITIES=:capture:); a node udev has not
    described yet is taken, so a camera is never missed."""
    out = []
    try:
        names = sorted(os.listdir(sysfs), key=lambda n: (len(n), n))
    except OSError:
        names = []
    for name in names:
        if not VIDEO_NAME.match(name):
            continue
        numbers = (_read(os.path.join(sysfs, name, "dev")) or "").strip()
        caps = None
        for line in (_read(os.path.join(udev, "c" + numbers)) or "").splitlines() if numbers else ():
            if line.startswith("E:ID_V4L_CAPABILITIES="):
                caps = line.split("=", 1)[1]
        if caps is not None and ":capture:" not in caps:
            continue
        out.append(os.path.join(dev, name))
    return out


def pids(proc="/proc"):
    try:
        return sorted(int(n) for n in os.listdir(proc) if n.isdigit())
    except OSError:
        return []


def holders(nodes, proc="/proc"):
    """{pid: [nodes it has open]} of the processes whose open files can be
    read (the person's own); a root process's cannot."""
    wanted = set(nodes)
    out = {}
    if not wanted:
        return out
    for pid in pids(proc):
        folder = os.path.join(proc, str(pid), "fd")
        try:
            fds = os.listdir(folder)
        except OSError:
            continue
        for fd in fds:
            try:
                target = os.readlink(os.path.join(folder, fd))
            except OSError:
                continue
            if target in wanted:
                out.setdefault(pid, [])
                if target not in out[pid]:
                    out[pid].append(target)
    return out


def cmdline(pid, proc="/proc"):
    raw = _read(os.path.join(proc, str(pid), "cmdline"), binary=True)
    return [a.decode("utf-8", "replace") for a in (raw or b"").split(b"\0") if a]


def comm(pid, proc="/proc"):
    return (_read(os.path.join(proc, str(pid), "comm")) or "").strip()


def parent(pid, proc="/proc"):
    stat = _read(os.path.join(proc, str(pid), "stat")) or ""
    try:
        return int(stat[stat.rfind(")") + 2:].split()[1])
    except (IndexError, ValueError):
        return 0


def is_camlight(pid, proc="/proc"):
    return any(os.path.basename(a) == "camlight.py" for a in cmdline(pid, proc)[:3])


def own_reader(pid, proc="/proc", shell_pid=None):
    """One of KiteOS's own looks at the room's light: the shell itself, a
    camlight.py (from the shell or Settings), or the v4l2-ctl one of those
    or another KiteOS program runs."""
    shell_pid = os.getpid() if shell_pid is None else shell_pid
    if pid == shell_pid or is_camlight(pid, proc):
        return True
    if comm(pid, proc) == "v4l2-ctl":
        up = parent(pid, proc)
        return (up == shell_pid or is_camlight(up, proc)
                or any(a.startswith("/usr/lib/kite/") for a in cmdline(up, proc)[:2]))
    return False


def face_running(proc="/proc"):
    """Is Howdy (facial recognition) running? Its compare.py or the howdy
    command; their command lines can be read whoever runs them."""
    for pid in pids(proc):
        for arg in cmdline(pid, proc)[:3]:
            base = os.path.basename(arg)
            if base == "howdy" or ("/howdy/" in arg and base.endswith(".py")):
                return True
    return False


def pipewire_holder(pid, proc="/proc"):
    return comm(pid, proc) in ("pipewire", "wireplumber")


def pw_camera_users(dump):
    """The apps that take pictures from a camera through PipeWire, from
    `pw-dump`'s JSON (text or parsed): [{"app", "binary", "pid", "icon"}] of
    the nodes linked from a camera's node (device.api v4l2 or libcamera,
    or media.role Camera); not a screen share's."""
    if isinstance(dump, (str, bytes)):
        try:
            dump = json.loads(dump)
        except ValueError:
            return []
    nodes, links = {}, []
    for obj in dump if isinstance(dump, list) else []:
        kind = str(obj.get("type") or "")
        info = obj.get("info") or {}
        if kind.endswith(":Node"):
            nodes[obj.get("id")] = info.get("props") or {}
        elif kind.endswith(":Link"):
            links.append((info.get("output-node-id"), info.get("input-node-id")))

    def camera(props):
        return (str(props.get("media.class") or "").startswith("Video/Source")
                and (props.get("device.api") in ("v4l2", "libcamera") or props.get("media.role") == "Camera"))

    cams = {nid for nid, props in nodes.items() if camera(props)}
    out = []
    for src, dst in links:
        if src in cams and dst in nodes and dst not in cams:
            props = nodes[dst]
            try:
                pid = int(props.get("application.process.id") or props.get("pipewire.sec.pid") or 0)
            except ValueError:
                pid = 0
            user = {"app": str(props.get("application.name") or "").strip(),
                    "binary": str(props.get("application.process.binary") or "").strip(),
                    "pid": pid, "icon": str(props.get("application.icon_name") or "").strip()}
            if user not in out:
                out.append(user)
    return out


def parse_events(data):
    """inotify's bytes: [(wd, mask, name)]."""
    out = []
    i = 0
    while i + EVENT.size <= len(data):
        wd, mask, _cookie, length = EVENT.unpack_from(data, i)
        name = data[i + EVENT.size:i + EVENT.size + length].split(b"\0", 1)[0].decode("utf-8", "replace")
        out.append((wd, mask, name))
        i += EVENT.size + length
    return out


class CameraState:
    """What inotify said: for each node, opens not yet closed. The kernel
    folds two identical events in a row into one, so this is a hint, never
    the answer: the answer is who holds a node (holders())."""

    def __init__(self):
        self.count = {}

    def event(self, node, mask):
        """One event on NODE (None: the queue overflowed). True when it may
        change who uses a camera."""
        if mask & IN_Q_OVERFLOW or node is None:
            self.count = {k: 0 for k in self.count}
            return True
        if mask & IN_IGNORED:
            self.count.pop(node, None)
            return True
        if mask & IN_OPEN:
            self.count[node] = self.count.get(node, 0) + 1
            return True
        if mask & (IN_CLOSE_WRITE | IN_CLOSE_NOWRITE):
            self.count[node] = max(0, self.count.get(node, 0) - 1)
            return True
        return False

    def opened(self):
        return any(n > 0 for n in self.count.values())

    def forget(self):
        self.count = {k: 0 for k in self.count}


def camera_users(state, nodes, proc="/proc", shell_pid=None, found=None, face=None):
    """(pids of the apps that hold a camera, through_pipewire, face): the
    look made after a burst of events. FOUND: holders() (looked up when
    None); FACE: face_running() (looked up when needed and None). A count
    that no readable process and no Howdy explains is forgotten."""
    found = holders(nodes, proc) if found is None else found
    apps = [pid for pid in sorted(found) if not own_reader(pid, proc, shell_pid)]
    through = [pid for pid in apps if pipewire_holder(pid, proc)]
    apps = [pid for pid in apps if pid not in through]
    hidden = False
    if not found and state.opened():
        hidden = face_running(proc) if face is None else face
        if not hidden:
            state.forget()
    return apps, bool(through), hidden


# ----------------------------------------------------------------- names --
def program(pid, proc="/proc"):
    """What PID runs: the script for an interpreter, else the program (as
    Task Manager names it)."""
    try:
        exe = os.path.basename(os.readlink(os.path.join(proc, str(pid), "exe")).replace(" (deleted)", ""))
    except OSError:
        exe = ""
    argv = cmdline(pid, proc)
    if exe.startswith(INTERPRETERS) and len(argv) > 1:
        args = iter(argv[1:])
        for a in args:
            if a == "-c":                       # a program on the command line: the interpreter
                break
            if a == "-m":                       # python3 -m module
                return next(args, exe)
            if not a.startswith("-"):
                return os.path.basename(a)
    return exe or (os.path.basename(argv[0]) if argv else "") or comm(pid, proc)


def scope_app(pid, proc="/proc"):
    """The desktop id of the scope the app runs in, when KiteOS's shell
    (app-kite-<id>-<pid>.scope, kiteshell/appscope.py) or Flatpak
    (app-flatpak-<id>-<n>.scope) made it, else None."""
    text = _read(os.path.join(proc, str(pid), "cgroup")) or ""
    for line in text.splitlines():
        m = re.search(r"/app-(kite|flatpak)-(.+)-\d+\.scope(/|$)", line)
        if m:
            return re.sub(r"\\x([0-9a-fA-F]{2})", lambda x: chr(int(x.group(1), 16)), m.group(2))
    return None


def app_dirs():
    """The folders of .desktop files, the person's first, Flatpak's too."""
    data_home = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    dirs = [os.path.join(data_home, "applications"),
            os.path.join(data_home, "flatpak", "exports", "share", "applications")]
    for d in (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":"):
        if d:
            dirs.append(os.path.join(d, "applications"))
    dirs.append("/var/lib/flatpak/exports/share/applications")
    return unique(dirs)


_tasks = None


def app_index(dirs=None):
    """Task Manager's index of .desktop files (kite-tasks AppIndex), read
    now; None without Task Manager."""
    global _tasks
    if _tasks is None:
        from . import hang
        _tasks = hang.load_tasks() or False
    if not _tasks:
        return None
    try:
        return _tasks.AppIndex(dirs or app_dirs())
    except Exception as e:
        log("app index: %s" % e)
        return None


class Namer:
    """A user's name and icon: the app's .desktop file where one can be
    found, else what the stream or process says. INDEX: a kite-tasks
    AppIndex (or None); PROC: /proc."""

    def __init__(self, index, proc="/proc"):
        self.index = index
        self.proc = proc
        self.by_name = {}
        if index is not None:
            for _did, app in getattr(index, "ids", []):
                self.by_name.setdefault(app["name"].lower(), app)

    def _live_pid(self, pid, binary):
        """PID when it is the stream's process here, else 0: a Flatpak app
        gives its sandbox's own number, which is another process here."""
        if not pid or not os.path.isdir(os.path.join(self.proc, str(pid))):
            return 0
        if not binary:
            return pid
        try:
            exe = os.path.basename(os.readlink(os.path.join(self.proc, str(pid), "exe")))
        except OSError:
            exe = ""
        names = {comm(pid, self.proc), program(pid, self.proc), exe}
        return pid if binary in names or binary[:15] in names else 0

    def _from_pid(self, pid):
        if self.index is None or not pid:
            return None
        prog = program(pid, self.proc)
        if prog not in GENERIC_PROGRAMS:
            scoped = scope_app(pid, self.proc)
            if scoped:
                app = self.index.find_id(scoped)
                if app:
                    return app
        if prog in GENERIC_PROGRAMS:
            return None
        return self.index.find(prog, comm(pid, self.proc))

    def name(self, app_name="", binary="", pid=0, icon="", kind=MIC):
        """{"name", "icon"} for a stream or process."""
        app_name = OWN_STREAM_NAMES.get(app_name, app_name)
        found = self.by_name.get(app_name.lower()) if app_name else None
        if found is None:
            found = self._from_pid(self._live_pid(pid, binary))
        if found is None and self.index is not None and binary and binary not in GENERIC_PROGRAMS:
            found = self.index.find(binary, binary)
        if found is not None:
            label = found["name"]
            # the app's own shorter name ("Brave" of "Brave Web Browser")
            if app_name and len(app_name) < len(label) and label.lower().startswith(app_name.lower() + " "):
                label = app_name
            return {"name": label, "icon": found.get("icon") or icon or FALLBACK_ICONS[kind]}
        label = app_name or (program(pid, self.proc) if pid and os.path.isdir(os.path.join(self.proc, str(pid)))
                             else "") or binary or UNKNOWN
        return {"name": label, "icon": icon or FALLBACK_ICONS[kind]}


def name_users(namer, users, kind):
    """[{"name", "icon"}] for USERS (dicts with app/binary/pid/icon, or
    pids), one entry per app."""
    out = []
    for user in users:
        if isinstance(user, int):
            entry = namer.name(pid=user, kind=kind)
        else:
            entry = namer.name(user.get("app", ""), user.get("binary", ""), user.get("pid", 0),
                               user.get("icon", ""), kind)
        if entry["name"] not in [e["name"] for e in out]:
            out.append(entry)
    return out


# --------------------------------------------------- the watchers, in GLib --
class Inotify:
    """One inotify descriptor in the main loop; ON_EVENTS([(wd, mask,
    name)]) for what it reads. Nothing runs while it is silent."""

    def __init__(self, on_events):
        from gi.repository import GLib
        self.libc = ctypes.CDLL(None, use_errno=True)
        self.fd = self.libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
        if self.fd < 0:
            raise OSError(ctypes.get_errno(), "inotify_init1")
        self.on_events = on_events
        self.source = GLib.unix_fd_add_full(GLib.PRIORITY_DEFAULT, self.fd, GLib.IOCondition.IN, self.ready)

    def add(self, path, mask):
        wd = self.libc.inotify_add_watch(self.fd, os.fsencode(path), mask)
        return wd if wd >= 0 else None

    def remove(self, wd):
        self.libc.inotify_rm_watch(self.fd, wd)

    def ready(self, _fd, _condition):
        try:
            data = os.read(self.fd, 64 * 1024)
        except BlockingIOError:
            return True
        except OSError as e:
            log("inotify: %s" % e)
            return False
        self.on_events(parse_events(data))
        return True

    def close(self):
        from gi.repository import GLib
        if self.source:
            GLib.source_remove(self.source)
            self.source = 0
        if self.fd >= 0:
            os.close(self.fd)
            self.fd = -1


class CameraWatch:
    """The camera's watcher in the main loop: ON_CHANGE(users) with users a
    list of pids, {"app", ...} dicts (PipeWire's) and FACE for Howdy."""

    def __init__(self, on_change, dev="/dev", sysfs="/sys/class/video4linux", udev="/run/udev/data",
                 proc="/proc", shell_pid=None):
        self.on_change = on_change
        self.dev, self.sysfs, self.udev, self.proc = dev, sysfs, udev, proc
        self.shell_pid = os.getpid() if shell_pid is None else shell_pid
        self.state = CameraState()
        self.watches = {}          # wd -> node
        self.pending = 0
        self.rescan_due = 0
        self.users = []
        self.dumping = None
        self.inotify = Inotify(self.on_events)
        self.dir_wd = self.inotify.add(dev, DIR_MASK)
        self.watch_nodes()
        self.settle()                                  # a camera already in use when the shell starts

    def watch_nodes(self):
        have = set(self.watches.values())
        for node in capture_nodes(self.dev, self.sysfs, self.udev):
            if node in have:
                continue
            wd = self.inotify.add(node, NODE_MASK)
            if wd is not None:
                self.watches[wd] = node

    def nodes(self):
        return sorted(set(self.watches.values()))

    def on_events(self, events):
        from gi.repository import GLib
        moved = False
        for wd, mask, name in events:
            if mask & IN_Q_OVERFLOW:
                moved = self.state.event(None, mask) or moved
            elif wd == self.dir_wd:
                if VIDEO_NAME.match(name or "") and not self.rescan_due:
                    # a camera came or went: udev describes it and opens it
                    # up to the video group first
                    self.rescan_due = GLib.timeout_add(1500, self.rescan)
            elif wd in self.watches:
                node = self.watches[wd]
                if mask & IN_IGNORED:
                    del self.watches[wd]
                moved = self.state.event(node, mask) or moved
        if moved:
            self.settle()

    def rescan(self):
        self.rescan_due = 0
        self.watch_nodes()
        self.settle()
        return False

    def settle(self):
        from gi.repository import GLib
        if not self.pending:
            self.pending = GLib.timeout_add(CAMERA_SETTLE_MS, self.look)

    def look(self):
        self.pending = 0
        apps, through, hidden = camera_users(self.state, self.nodes(), self.proc, self.shell_pid)
        users = list(apps) + ([FACE] if hidden else [])
        if through:
            self.dump(users)
        else:
            self.tell(users)
        return False

    def dump(self, users):
        """Ask PipeWire who reads its camera nodes (one pw-dump)."""
        from gi.repository import Gio, GLib
        try:
            proc = Gio.Subprocess.new(["pw-dump"], Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error:
            self.tell(users + [{"app": "", "binary": "", "pid": 0, "icon": ""}])
            return
        self.dumping = proc

        def done(p, result):
            if p is not self.dumping:
                return
            self.dumping = None
            try:
                _ok, out, _err = p.communicate_utf8_finish(result)
            except GLib.Error:
                out = ""
            found = pw_camera_users(out or "[]")
            self.tell(users + (found or [{"app": "", "binary": "", "pid": 0, "icon": ""}]))

        proc.communicate_utf8_async(None, None, done)

    def tell(self, users):
        if users != self.users:
            self.users = users
            self.on_change(users)

    def close(self):
        from gi.repository import GLib
        for name in ("pending", "rescan_due"):
            if getattr(self, name):
                GLib.source_remove(getattr(self, name))
                setattr(self, name, 0)
        self.inotify.close()


def start_mic(on_change):
    """The microphone's watcher on the volume's `pactl subscribe`. Returns
    (MicWatch, handle) or None without a sound server's tools."""
    import shutil
    from gi.repository import Gio, GLib
    from . import media
    if not shutil.which("pactl"):
        return None

    def schedule(ms, fn):
        return GLib.timeout_add(ms, fn)

    def read(done):
        launcher = Gio.SubprocessLauncher.new(Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
        launcher.setenv("LC_ALL", "C", True)
        try:
            proc = launcher.spawnv(["sh", "-c", MIC_SCRIPT])
        except GLib.Error:
            done(None)
            return

        def finished(p, result):
            try:
                ok, out, _err = p.communicate_finish(result)
                text = out.get_data().decode("utf-8", "replace") if ok and out is not None else None
            except GLib.Error:
                text = None
            done(text)

        proc.communicate_async(None, None, finished)

    watch = MicWatch(schedule, read, on_change)
    handle = media.volume().watch_events(watch.event)
    watch.event("new", "server")          # what records now (the shell may start mid-call)
    return watch, handle


# ------------------------------------------------------------- the signs --
class Sign:
    """One sign in the tray: a red icon while USERS is not empty, its
    tooltip naming them, a card listing them on a click. TRAY:
    kiteshell.tray.Tray."""

    def __init__(self, tray, kind):
        from gi.repository import Gtk
        self.tray = tray
        self.kind = kind
        self.users = []                 # [{"name", "icon"}]
        self.widget = Gtk.Button()
        self.widget.set_valign(Gtk.Align.CENTER)
        self.widget.set_no_show_all(True)
        for cls in ("tray-item", "privacy-sign"):
            self.widget.get_style_context().add_class(cls)
        self.image = Gtk.Image.new_from_icon_name(ICONS[kind], Gtk.IconSize.MENU)
        self.image.set_pixel_size(tray.icon_size)
        self.widget.add(self.image)
        self.image.show()
        self.widget.connect("clicked", lambda b: card(self).toggle(b))
        self.card = None

    @property
    def on(self):
        return bool(self.users)

    def set_icon_size(self, px):
        self.image.set_pixel_size(px)

    def set_users(self, users):
        from . import popup
        if users == self.users:
            return
        self.users = users
        popup.set_tip(self.widget, tip([u["name"] for u in users], self.kind))
        self.widget.set_visible(bool(users))
        self.tray.relayout()
        if self.card is not None:
            self.card.refresh()
            if not users and self.card.is_open:
                self.card.close()


def card(sign):
    if sign.card is None:
        sign.card = _make_card(sign)
    return sign.card


def _make_card(sign):
    from gi.repository import Gtk, Pango
    from . import popup

    class Card(popup.Popup):
        """The apps that use the microphone or the camera; for the
        microphone, a way to Settings > Sound."""
        name = "privacy"

        def __init__(self, app):
            super().__init__(app)
            self.rows = None

        def build(self):
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            title = Gtk.Label(label=TITLES[sign.kind], xalign=0)
            title.get_style_context().add_class("privacy-title")
            box.pack_start(title, False, False, 0)
            self.rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            self.rows.get_style_context().add_class("privacy-list")
            box.pack_start(self.rows, False, False, 0)
            if sign.kind == MIC:
                link = Gtk.Button()
                link.get_style_context().add_class("link-row")
                label = Gtk.Label(label=SOUND_SETTINGS, xalign=0)
                link.add(label)
                link.connect("clicked", lambda _b: self.open_sound())
                box.pack_start(link, False, False, 0)
            self.refresh()
            return box

        def refresh(self):
            if self.rows is None:
                return
            for child in self.rows.get_children():
                child.destroy()
            for user in sign.users:
                row = Gtk.Box(spacing=12)
                row.get_style_context().add_class("privacy-row")
                image = Gtk.Image.new_from_icon_name(user.get("icon") or FALLBACK_ICONS[sign.kind],
                                                     Gtk.IconSize.LARGE_TOOLBAR)
                image.set_pixel_size(24)
                row.pack_start(image, False, False, 0)
                label = Gtk.Label(label=user["name"], xalign=0)
                label.set_ellipsize(Pango.EllipsizeMode.END)
                label.set_max_width_chars(32)
                label.get_style_context().add_class("privacy-app")
                row.pack_start(label, True, True, 0)
                self.rows.pack_start(row, False, False, 0)
            self.rows.show_all()

        def shown(self):
            self.refresh()

        def open_sound(self):
            from . import quick
            self.close()
            quick.run(["kite-settings", "sound"])

    return Card(sign.tray.app)


class Signs:
    """The microphone's and the camera's signs in TRAY, after the screen's
    (screenshare.Sign), and their watchers."""

    def __init__(self, tray, position=1):
        self.tray = tray
        self.mic = Sign(tray, MIC)
        self.camera = Sign(tray, CAMERA)
        for offset, sign in enumerate((self.mic, self.camera)):
            tray.widget.pack_start(sign.widget, False, False, 0)
            tray.widget.reorder_child(sign.widget, position + offset)
        self.namer = None
        self.mic_watch = None
        self.camera_watch = None
        try:
            self.mic_watch = start_mic(self.on_mic)
        except Exception as e:
            log("microphone: %s: %s" % (type(e).__name__, e))
        try:
            self.camera_watch = CameraWatch(self.on_camera)
        except Exception as e:
            log("camera: %s: %s" % (type(e).__name__, e))

    def names(self, users, kind):
        if not users:
            self.namer = None                       # read the .desktop files afresh next time
            return []
        if self.namer is None:
            self.namer = Namer(app_index())
        return name_users(self.namer, users, kind)

    def on_mic(self, streams):
        self.mic.set_users(self.names(streams, MIC))

    def on_camera(self, users):
        named = self.names([u for u in users if u != FACE], CAMERA) if users else []
        if FACE in users:
            named.append({"name": FACE, "icon": FACE_ICON})
        if users and not named:
            named = [{"name": UNKNOWN, "icon": FALLBACK_ICONS[CAMERA]}]
        self.camera.set_users(named)

    @property
    def signs(self):
        return [self.mic, self.camera]


# ------------------------------------------------------------- test print --
def test_print():
    """Follow the microphone and the camera without the shell; print each
    change (`python3 -m kiteshell.privacy --test-print`)."""
    import time
    from gi.repository import GLib
    loop = GLib.MainLoop()
    namer = Namer(app_index())

    def say(kind, users):
        named = name_users(namer, [u for u in users if u != FACE], kind) if users else []
        if FACE in users:
            named.append({"name": FACE, "icon": FACE_ICON})
        print("%s %s: %s" % (time.strftime("%H:%M:%S"), kind,
                             tip([n["name"] for n in named], kind) if named else "not in use"), flush=True)

    start_mic(lambda streams: say(MIC, streams))
    watch = CameraWatch(lambda users: say(CAMERA, users))
    print("watching %s; Ctrl+C ends" % ", ".join(watch.nodes() or ["no camera"]), flush=True)
    import signal
    for signum in (signal.SIGINT, signal.SIGTERM):
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signum, lambda *_a: loop.quit() or False)
    loop.run()
    watch.close()       # media's atexit stops its `pactl subscribe`


if __name__ == "__main__":
    if "--test-print" in sys.argv[1:]:
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        test_print()
    else:
        print(__doc__)
