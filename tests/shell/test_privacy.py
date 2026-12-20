"""The microphone and camera in-use signs (kiteshell/privacy.py): who records
from `pactl`'s listings (monitors and KiteOS's own noise filter left out),
the shared `pactl subscribe` (kiteshell/media.py), who holds a camera from a
fake /proc, the inotify counts and the look after them (auto brightness left
out, Howdy counted), PipeWire's camera users, names from .desktop files, the
words, and the signs' place in the tray beside the screen-share sign. No
sound server, no camera, no screen."""
import os
import struct
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PKG = os.path.join(ROOT, "packages", "kite-shell")
SHELL = os.path.join(PKG, "usr", "lib", "kite", "shell")
TASKS = os.path.join(PKG, "usr", "bin", "kite-tasks")
sys.path.insert(0, SHELL)

from kiteshell import privacy as P  # noqa: E402

SHELL_PID = 500


# ------------------------------------------------------------- the words --
def test_tooltip_for_one_two_three_and_more_apps():
    assert P.tip(["Brave"], "microphone") == "Brave is using your microphone"
    assert P.tip(["Brave", "Sound Recorder"], "microphone") == "Brave and Sound Recorder are using your microphone"
    assert P.tip(["Brave", "Zoom", "Camera"], "camera") == "Brave, Zoom and Camera are using your camera"
    assert P.tip(["Brave", "Zoom", "Teams", "Slack"], "camera") == \
        "Brave, Zoom and 2 other apps are using your camera"


def test_tooltip_counts_an_app_once_and_never_says_nothing():
    assert P.tip(["Brave", "Brave"], "microphone") == "Brave is using your microphone"
    assert P.tip([], "camera") == "An app is using your camera"
    assert P.tip(["", None], "microphone") == "An app is using your microphone"


# ------------------------------------------------------------ microphone --
def output(index, source, props, corked=False, client="n/a"):
    lines = ["Source Output #%d" % index, "\tDriver: PipeWire", "\tOwner Module: n/a",
             "\tClient: %s" % client, "\tSource: %d" % source,
             "\tSample Specification: float32le 1ch 48000Hz", "\tChannel Map: mono",
             "\tCorked: %s" % ("yes" if corked else "no"), "\tMute: no",
             "\tVolume: mono: 65536 / 100% / 0.00 dB", "\t        balance 0.00",
             "\tBuffer Latency: 0 usec", "\tProperties:"]
    lines += ['\t\t%s = "%s"' % kv for kv in props.items()]
    return "\n".join(lines) + "\n"


SOURCES = "\n".join([
    "67\talsa_output.pci-0000_00_1f.3.HiFi__Speaker__sink.monitor\tPipeWire\ts32le 2ch 48000Hz\tSUSPENDED",
    "69\talsa_input.pci-0000_00_1f.3.HiFi__Mic1__source\tPipeWire\ts32le 2ch 48000Hz\tRUNNING",
    "97\tkite.mic.input\tPipeWire\tfloat32le 1ch 48000Hz\tRUNNING",
    "98\tkite.mic.reference.monitor\tPipeWire\tfloat32le 1ch 48000Hz\tSUSPENDED",
    "100\tkite.speaker.input.monitor\tPipeWire\tfloat32le 2ch 48000Hz\tRUNNING",
    "166\tbluez_input.77:FF:29:15:EE:FE\tPipeWire\tfloat32le 1ch 48000Hz\tSUSPENDED",
]) + "\n"


def listing():
    return "".join([
        # kite-mic's own capture: uncorked whenever an app records through it
        output(96, 69, {"node.name": "kite.mic.capture", "media.name": "Echo-Cancel Capture",
                        "node.virtual": "true"}),
        # pw-record through the noise filter (wireplumber's smart filter)
        output(1168, 97, {"application.name": "pw-record", "node.name": "pw-record", "media.name": "rec.wav"},
               client="135"),
        # Brave straight from the microphone
        output(1200, 69, {"application.name": "Brave", "application.process.id": "21055",
                          "application.process.binary": "brave", "media.name": "AudioInputStream"},
               client="1199"),
        # a paused stream: not recording
        output(1201, 69, {"application.name": "Zoom", "application.process.binary": "zoom"}, corked=True),
        # a screen recording's sound: what the speaker plays
        output(1202, 67, {"application.name": "wf-recorder", "application.process.binary": "wf-recorder"}),
        output(1203, 100, {"application.name": "OBS", "application.process.binary": "obs"}),
        # the noise filter's reference: KiteOS's own
        output(1204, 98, {"node.name": "kite.mic.reference.capture"}),
        # a headset's microphone
        output(1205, 166, {"application.name": "Teams", "application.process.binary": "teams"}),
    ])


def test_recorders_are_the_apps_on_a_real_source():
    got = P.recorders(listing(), SOURCES)
    assert [r["app"] for r in got] == ["pw-record", "Brave", "Teams"]
    brave = got[1]
    assert brave == {"index": 1200, "app": "Brave", "binary": "brave", "pid": 21055, "icon": ""}


def test_no_recordings_or_no_server_is_nobody():
    assert P.recorders("", SOURCES) == []
    assert P.recorders(output(96, 69, {"node.name": "kite.mic.capture"}), SOURCES) == []
    assert P.recorders(listing(), "") != []           # sources unknown: a stream still counts


def test_sources_short_listing():
    assert P.parse_sources_short(SOURCES)["97"] == "kite.mic.input"
    assert P.parse_sources_short("garbage\n\n") == {}


class Later:
    """GLib.timeout_add in a list."""

    def __init__(self):
        self.due = []

    def __call__(self, ms, fn):
        self.due.append((ms, fn))
        return len(self.due)

    def run(self):
        due, self.due = self.due, []
        for _ms, fn in due:
            fn()


def make_mic():
    later = Later()
    reads = []
    changes = []
    watch = P.MicWatch(later, reads.append, changes.append)
    return watch, later, reads, changes


def test_mic_events_lead_to_one_read_and_a_change():
    watch, later, reads, changes = make_mic()
    for event in (("new", "client"), ("change", "sink-input"), ("change", "sink"), ("change", "card")):
        watch.event(*event)
    assert later.due == []                               # nothing about recordings: no read
    watch.event("new", "source-output")
    watch.event("change", "source-output")
    watch.event("change", "source")
    assert len(later.due) == 1 and later.due[0][0] == P.MIC_SETTLE_MS
    later.run()
    assert len(reads) == 1
    reads.pop()(listing() + "\x1e" + SOURCES)
    assert [s["app"] for s in changes[-1]] == ["pw-record", "Brave", "Teams"]
    watch.event("change", "source-output")               # the same recordings again: no change told
    later.run()
    reads.pop()(listing() + "\x1e" + SOURCES)
    assert len(changes) == 1


def test_mic_events_during_a_read_read_again():
    watch, later, reads, changes = make_mic()
    watch.event("new", "source-output")
    later.run()
    watch.event("remove", "source-output")               # while the first read runs
    later.run()
    assert len(reads) == 1                               # not two at once
    reads.pop()(listing() + "\x1e" + SOURCES)
    assert len(reads) == 1                               # the second follows the first
    reads.pop()("\x1e" + SOURCES)
    assert changes[-1] == []


def test_the_sound_server_going_ends_every_recording():
    watch, later, reads, changes = make_mic()
    watch.event("new", "server")
    later.run()
    reads.pop()(listing() + "\x1e" + SOURCES)
    assert changes[-1]
    watch.event("gone", "server")
    assert changes[-1] == []
    watch.done(None)                                     # a read that failed: nobody
    assert changes[-1] == []


# ------------------------------------------------- the shared subscription --
def test_volume_shares_its_pactl_subscribe(monkeypatch):
    """watch_events keeps the one process running and hands it every line;
    the last one gone stops it (as the last `changed` listener does)."""
    pytest.importorskip("gi")
    from kiteshell import media
    vol = media.Volume.__new__(media.Volume)
    media._Level.__init__(vol)
    vol._event_hooks = {}
    vol._sub = None
    vol._settle = 0
    vol._retry = 0
    vol._retried = False
    started, stopped = [], []

    def watch():
        started.append(1)
        vol._sub = object()
        vol._tell("new", "server")
    monkeypatch.setattr(vol, "_watch", watch)
    monkeypatch.setattr(vol, "_unwatch", lambda: (stopped.append(1), setattr(vol, "_sub", None)))
    heard = []
    handle = vol.watch_events(lambda *e: heard.append(e))
    assert started == [1] and heard == [("new", "server")]
    second = vol.watch_events(lambda *e: heard.append(("2",) + e))
    assert started == [1]                                # one process for both
    vol._tell("new", "source-output")
    assert ("new", "source-output") in heard and ("2", "new", "source-output") in heard
    vol.unwatch_events(handle)
    assert stopped == []
    vol.unwatch_events(second)
    assert stopped == [1]


def test_volume_reads_hand_lines_to_the_hooks():
    source = open(os.path.join(SHELL, "kiteshell", "media.py"), encoding="utf-8").read()
    on_line = source.split("def _on_line", 1)[1].split("\n    def ", 1)[0]
    assert "self._tell(*event)" in on_line
    assert 'self._tell("gone", "server")' in on_line
    from kiteshell import media
    assert media.parse_event("Event 'new' on source-output #1168") == ("new", "source-output")


# ---------------------------------------------------------------- camera --
def make_proc(root, pid, comm="app", cmdline=("app",), fds=(), ppid=1, exe=None, cgroup=None):
    folder = root / str(pid)
    (folder / "fd").mkdir(parents=True)
    (folder / "comm").write_text(comm + "\n")
    (folder / "cmdline").write_bytes(b"\0".join(a.encode() for a in cmdline) + b"\0")
    (folder / "stat").write_text("%d (%s) S %d 0 0\n" % (pid, comm, ppid))
    for n, target in enumerate(fds):
        os.symlink(target, str(folder / "fd" / str(n + 3)))
    if exe:
        os.symlink(exe, str(folder / "exe"))
    if cgroup:
        (folder / "cgroup").write_text(cgroup + "\n")
    return folder


@pytest.fixture
def proc(tmp_path):
    root = tmp_path / "proc"
    root.mkdir()
    make_proc(root, 1, "systemd", ("/sbin/init",), ("/dev/null",))
    make_proc(root, SHELL_PID, "kite-shell", ("/usr/bin/python3", "/usr/lib/kite/shell/kite-shell"),
              ("/dev/null", "socket:[1]"))
    return root


def test_capture_nodes_skip_metadata_nodes(tmp_path):
    sysfs, udev = tmp_path / "sys", tmp_path / "udev"
    udev.mkdir()
    for n, caps in ((0, ":capture:"), (1, ":"), (2, ":capture:"), (3, ":"), (10, None)):
        (sysfs / ("video%d" % n)).mkdir(parents=True)
        (sysfs / ("video%d" % n) / "dev").write_text("81:%d\n" % n)
        if caps is not None:
            (udev / ("c81:%d" % n)).write_text("E:ID_V4L_VERSION=2\nE:ID_V4L_CAPABILITIES=%s\n" % caps)
    (sysfs / "v4l-subdev0").mkdir()
    got = P.capture_nodes("/dev", str(sysfs), str(udev))
    assert got == ["/dev/video0", "/dev/video2", "/dev/video10"]       # video10: udev has not said yet
    assert P.capture_nodes("/dev", str(tmp_path / "none"), str(udev)) == []


def test_holders_from_a_fake_proc(proc):
    make_proc(proc, 700, "brave", ("/opt/brave.com/brave/brave",), ("/dev/null", "/dev/video0", "/dev/video0"))
    make_proc(proc, 701, "kite-camera", ("/usr/bin/python3", "/usr/lib/kite/apps/kite-camera"),
              ("/dev/video2",))
    make_proc(proc, 702, "other", ("other",), ("/dev/video1",))           # a metadata node: not asked for
    root_only = make_proc(proc, 703, "python3", ("python3", "/lib/security/howdy/compare.py"))
    os.chmod(str(root_only / "fd"), 0)                                       # a root process's
    try:
        assert P.holders(["/dev/video0", "/dev/video2"], str(proc)) == {700: ["/dev/video0"], 701: ["/dev/video2"]}
        assert P.holders([], str(proc)) == {}
    finally:
        os.chmod(str(root_only / "fd"), 0o755)


def test_own_readers_are_the_shell_and_its_light_readings(proc):
    make_proc(proc, 800, "python3", ("/usr/bin/python3", "/usr/lib/kite/shell/kiteshell/camlight.py", "Front"),
              ppid=SHELL_PID)
    make_proc(proc, 801, "v4l2-ctl", ("v4l2-ctl", "-d", "/dev/video0", "--stream-mmap"), ppid=800)
    make_proc(proc, 802, "v4l2-ctl", ("v4l2-ctl", "--list-formats-ext"), ppid=SHELL_PID)
    make_proc(proc, 803, "kite-settings", ("/usr/bin/python3", "/usr/lib/kite/shell/kite-settings"))
    make_proc(proc, 804, "v4l2-ctl", ("v4l2-ctl", "--all"), ppid=803)
    make_proc(proc, 810, "bash", ("bash",))
    make_proc(proc, 811, "v4l2-ctl", ("v4l2-ctl", "--stream-mmap"), ppid=810)            # someone's own
    make_proc(proc, 812, "kite-camera", ("/usr/bin/python3", "/usr/lib/kite/apps/kite-camera"), ppid=SHELL_PID)
    own = [pid for pid in (SHELL_PID, 800, 801, 802, 804, 811, 812)
           if P.own_reader(pid, str(proc), SHELL_PID)]
    assert own == [SHELL_PID, 800, 801, 802, 804]


def ev(node_wd, mask, name=""):
    raw = name.encode() + b"\0" * (16 - len(name)) if name else b""
    return struct.pack("iIII", node_wd, mask, 0, len(raw)) + raw


def test_inotify_bytes_are_read():
    data = ev(1, P.IN_OPEN) + ev(7, P.IN_CREATE, "video4") + ev(1, P.IN_CLOSE_NOWRITE)
    assert P.parse_events(data) == [(1, P.IN_OPEN, ""), (7, P.IN_CREATE, "video4"), (1, P.IN_CLOSE_NOWRITE, "")]
    assert P.parse_events(b"") == []


def test_counts_follow_opens_and_closes():
    s = P.CameraState()
    assert s.event("/dev/video0", P.IN_OPEN)
    assert s.event("/dev/video0", P.IN_OPEN)
    assert s.opened()
    s.event("/dev/video0", P.IN_CLOSE_WRITE)
    s.event("/dev/video0", P.IN_CLOSE_NOWRITE)
    assert not s.opened()
    s.event("/dev/video0", P.IN_CLOSE_NOWRITE)          # a close of an open before the watch began
    assert s.count["/dev/video0"] == 0
    s.event("/dev/video2", P.IN_OPEN)
    assert s.event(None, P.IN_Q_OVERFLOW) and not s.opened()
    s.event("/dev/video2", P.IN_OPEN)
    s.event("/dev/video2", P.IN_IGNORED)                 # unplugged
    assert not s.opened() and "/dev/video2" not in s.count
    assert not s.event("/dev/video0", P.IN_CREATE)


def test_the_camera_app_shows_and_auto_brightness_does_not(proc):
    state = P.CameraState()
    nodes = ["/dev/video0"]
    # auto brightness reads the light: camlight.py and its v4l2-ctl hold the camera
    make_proc(proc, 800, "python3", ("/usr/bin/python3", "/usr/lib/kite/shell/kiteshell/camlight.py"),
              ppid=SHELL_PID)
    make_proc(proc, 801, "v4l2-ctl", ("v4l2-ctl", "-d", "/dev/video0", "--stream-mmap"), ("/dev/video0",),
              ppid=800)
    state.event("/dev/video0", P.IN_OPEN)
    assert P.camera_users(state, nodes, str(proc), SHELL_PID, face=False) == ([], False, False)
    # the Camera app opens it too
    make_proc(proc, 900, "kite-camera", ("/usr/bin/python3", "/usr/lib/kite/apps/kite-camera"), ("/dev/video0",))
    state.event("/dev/video0", P.IN_OPEN)
    assert P.camera_users(state, nodes, str(proc), SHELL_PID, face=False) == ([900], False, False)


def test_pipewire_holding_a_camera_asks_pipewire(proc):
    make_proc(proc, 1657, "pipewire", ("/usr/bin/pipewire",), ("/dev/video0",))
    state = P.CameraState()
    state.event("/dev/video0", P.IN_OPEN)
    assert P.camera_users(state, ["/dev/video0"], str(proc), SHELL_PID, face=False) == ([], True, False)


def test_an_open_nobody_explains_is_howdy_or_forgotten(proc):
    state = P.CameraState()
    state.event("/dev/video2", P.IN_OPEN)                   # root's: its files cannot be read
    assert P.camera_users(state, ["/dev/video2"], str(proc), SHELL_PID) == ([], False, False)
    assert not state.opened()                               # no Howdy running: forgotten (no stuck sign)
    make_proc(proc, 950, "python3", ("/usr/bin/python3", "/lib/security/howdy/compare.py", "eyvan"))
    state.event("/dev/video2", P.IN_OPEN)
    assert P.camera_users(state, ["/dev/video2"], str(proc), SHELL_PID) == ([], False, True)
    state.event("/dev/video2", P.IN_CLOSE_NOWRITE)
    assert P.camera_users(state, ["/dev/video2"], str(proc), SHELL_PID) == ([], False, False)


def test_face_running_sees_howdy(proc):
    assert not P.face_running(str(proc))
    make_proc(proc, 951, "howdy", ("/usr/bin/python3", "/usr/bin/howdy", "add"))
    assert P.face_running(str(proc))


def pw(oid, kind, props=None, out_node=None, in_node=None):
    obj = {"id": oid, "type": "PipeWire:Interface:" + kind, "info": {}}
    if props is not None:
        obj["info"]["props"] = props
    if kind == "Link":
        obj["info"].update({"output-node-id": out_node, "input-node-id": in_node})
    return obj


def test_pipewire_camera_users_are_the_streams_linked_to_a_camera():
    dump = [
        pw(109, "Node", {"media.class": "Video/Source", "device.api": "v4l2", "media.role": "Camera",
                         "node.name": "v4l2_input.pci-0000_00_14.0-usb-0_8_1.0"}),
        pw(120, "Node", {"media.class": "Video/Source", "node.name": "xdpw_screencast"}),
        pw(130, "Node", {"media.class": "Stream/Input/Video", "application.name": "Firefox",
                         "application.process.binary": "firefox-esr", "application.process.id": "4321"}),
        pw(131, "Node", {"media.class": "Stream/Input/Video", "application.name": "Brave"}),
        pw(140, "Link", out_node=109, in_node=130),
        pw(141, "Link", out_node=120, in_node=131),         # a screen share, not a camera
    ]
    assert P.pw_camera_users(dump) == [{"app": "Firefox", "binary": "firefox-esr", "pid": 4321, "icon": ""}]
    import json
    assert P.pw_camera_users(json.dumps(dump)) == P.pw_camera_users(dump)
    assert P.pw_camera_users("not json") == [] and P.pw_camera_users([]) == []


# ----------------------------------------------------------------- names --
def desktop(folder, did, name, exe, icon=None, wmclass=None):
    lines = ["[Desktop Entry]", "Type=Application", "Name=%s" % name, "Exec=%s" % exe,
             "Icon=%s" % (icon or did)]
    if wmclass:
        lines.append("StartupWMClass=%s" % wmclass)
    (folder / (did + ".desktop")).write_text("\n".join(lines) + "\n")


@pytest.fixture
def namer(tmp_path, proc):
    from kiteshell import hang
    tasks = hang.load_tasks(TASKS)
    apps = tmp_path / "apps"
    apps.mkdir()
    desktop(apps, "brave-browser", "Brave Web Browser", "/usr/bin/brave-browser-stable %U", wmclass="brave-browser")
    desktop(apps, "kite-recorder", "Sound Recorder", "kite-recorder")
    desktop(apps, "kite-settings", "Settings", "kite-settings")
    desktop(apps, "kite-camera", "Camera", "kite-camera")
    desktop(apps, "com.spotify.Client", "Spotify", "/usr/bin/flatpak run com.spotify.Client")
    desktop(apps, "kite-terminal", "Terminal", "kite-terminal")
    make_proc(proc, 21055, "brave", ("/opt/brave.com/brave/brave", "--type=utility"),
              exe="/opt/brave.com/brave/brave")
    make_proc(proc, 900, "kite-camera", ("/usr/bin/python3", "/usr/lib/kite/apps/kite-camera"),
              exe="/usr/bin/python3.13")
    make_proc(proc, 3000, "spotify", ("/app/extra/share/spotify/spotify",), exe="/app/extra/share/spotify/spotify",
              cgroup="0::/user.slice/user-1000.slice/user@1000.service/app.slice/"
                     "app-flatpak-com.spotify.Client-3000.scope")
    make_proc(proc, 3100, "pw-record", ("pw-record", "x.wav"), exe="/usr/bin/pw-record",
              cgroup="0::/user.slice/user-1000.slice/user@1000.service/app.slice/"
                     "app-kite-kite\\x2dterminal-3090.scope")
    return P.Namer(tasks.AppIndex([str(apps)]), str(proc))


def test_names_come_from_the_desktop_files(namer):
    assert namer.name("Sound Recorder", "python3", 0) == {"name": "Sound Recorder", "icon": "kite-recorder"}
    assert namer.name("KiteOS Settings", "parec", 0)["name"] == "Settings"     # the input level meter
    brave = namer.name("Brave", "brave", 21055)
    assert brave == {"name": "Brave", "icon": "brave-browser"}                 # its own shorter name
    assert namer.name("Chromium input", "brave", 21055)["name"] == "Brave Web Browser"
    assert namer.name(pid=900, kind=P.CAMERA) == {"name": "Camera", "icon": "kite-camera"}
    assert namer.name("Spotify", "spotify", 3000)["icon"] == "com.spotify.Client"    # Flatpak's scope


def test_names_without_a_desktop_file(namer):
    assert namer.name("pw-record", "", 0) == {"name": "pw-record", "icon": P.FALLBACK_ICONS[P.MIC]}
    assert namer.name("", "", 0, kind=P.CAMERA) == {"name": P.UNKNOWN, "icon": P.FALLBACK_ICONS[P.CAMERA]}
    # a pid that is not the stream's own process here (a sandbox's number) is not used
    assert namer.name("Spotify", "spotify", 21055)["name"] == "Spotify"
    # a recorder run in a terminal the shell started: the terminal
    assert namer.name(pid=3100)["name"] == "pw-record"
    assert P.scope_app(3100, namer.proc) == "kite-terminal"


def test_one_entry_per_app(namer):
    users = [{"app": "Brave", "binary": "brave", "pid": 21055, "icon": ""},
             {"app": "Brave", "binary": "brave", "pid": 21055, "icon": ""},
             {"app": "Sound Recorder", "binary": "python3", "pid": 0, "icon": ""}]
    assert [u["name"] for u in P.name_users(namer, users, P.MIC)] == ["Brave", "Sound Recorder"]


def test_namer_without_task_manager():
    n = P.Namer(None, "/nonexistent")
    assert n.name("Brave", "brave", 0) == {"name": "Brave", "icon": P.FALLBACK_ICONS[P.MIC]}


# ------------------------------------------------------- in the tray --
class FakeBox:
    def __init__(self):
        self.children = []
        self.visible = None

    def pack_start(self, widget, *_a):
        self.children.append(widget)

    def reorder_child(self, widget, position):
        self.children.remove(widget)
        self.children.insert(position, widget)

    def set_visible(self, on):
        self.visible = on


class FakeSign:
    def __init__(self, tray, kind):
        self.widget = "sign:" + kind
        self.kind = kind
        self.users = []

    @property
    def on(self):
        return bool(self.users)


def test_the_signs_sit_after_the_screen_share_sign(monkeypatch):
    monkeypatch.setattr(P, "Sign", FakeSign)
    monkeypatch.setattr(P, "start_mic", lambda on_change: None)
    monkeypatch.setattr(P, "CameraWatch", lambda on_change: None)
    tray = type("T", (), {})()
    tray.widget = FakeBox()
    tray.widget.pack_start("chevron-box")
    tray.widget.pack_start("screen-share")
    tray.widget.reorder_child("screen-share", 0)
    signs = P.Signs(tray, position=1)
    assert tray.widget.children == ["screen-share", "sign:microphone", "sign:camera", "chevron-box"]
    assert [s.kind for s in signs.signs] == [P.MIC, P.CAMERA]


def test_a_sign_alone_shows_the_tray():
    """relayout: the tray's box shows with no tray icons while any sign is
    on (screen share, microphone or camera), so it also goes to the tablet
    layout's status bar, which takes the whole box."""
    from kiteshell import tray as T
    t = T.Tray.__new__(T.Tray)
    t.order, t.items = [], {}
    t.inline, t.more, t.widget = FakeBox(), FakeBox(), FakeBox()
    mic = FakeSign(None, P.MIC)
    t.signs = [FakeSign(None, "screen"), mic, FakeSign(None, P.CAMERA)]
    t.relayout()
    assert t.widget.visible is False
    mic.users = [{"name": "Brave"}]
    t.relayout()
    assert t.widget.visible is True


def test_the_tray_makes_the_signs_and_sizes_them():
    source = open(os.path.join(SHELL, "kiteshell", "tray.py"), encoding="utf-8").read()
    init = source.split("class Tray:", 1)[1].split("    def set_icon_size", 1)[0]
    assert init.index("screenshare.Sign(self)") < init.index("privacy.Signs(self, position=len(self.signs))")
    assert "for sign in self.signs:\n            sign.set_icon_size(px)" in source
    statusbar = open(os.path.join(SHELL, "kiteshell", "statusbar.py"), encoding="utf-8").read()
    assert "self.tray_slot.pack_start(widget, False, False, 0)" in statusbar     # the whole box moves


def test_the_signs_are_red_like_the_screen_share_sign():
    css = open(os.path.join(PKG, "usr", "share", "kite", "shell", "shell.css"), encoding="utf-8").read()
    assert "window.kite-panel button.privacy-sign image,\nwindow.kite-statusbar button.privacy-sign image" \
        " { color: #e0323b; }" in css
    assert ".kite-popup-card.kite-privacy" in css


def test_the_signs_have_their_icons():
    folder = os.path.join(PKG, "usr", "share", "icons", "KiteOS", "symbolic", "status")
    for icon in P.ICONS.values():
        assert os.path.isfile(os.path.join(folder, icon + ".svg")), icon


# -------------------------------------------------------- with a screen --
def test_sign_tooltip_and_visibility_with_gtk():
    gi = pytest.importorskip("gi")
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk  # noqa: F401
    if Gdk.Display.get_default() is None:
        pytest.skip("no screen")
    relayouts = []
    tray = type("T", (), {})()
    tray.icon_size = 16
    tray.relayout = lambda: relayouts.append(1)
    tray.app = None
    sign = P.Sign(tray, P.MIC)
    assert not sign.widget.get_visible() and not sign.on
    sign.set_users([{"name": "Brave", "icon": "brave-browser"}, {"name": "Sound Recorder", "icon": ""}])
    assert sign.widget.get_visible() and sign.on and relayouts
    assert sign.widget.get_tooltip_text() == "Brave and Sound Recorder are using your microphone"
    sign.set_users([])
    assert not sign.widget.get_visible()
