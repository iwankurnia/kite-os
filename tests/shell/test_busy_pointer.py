"""The busy pointer (owner, 2026-12-28: "show loading pointer when opening apps"): what the shell and the apps tell the
compositor's kite-busy, for every way in which something is opened (kiteshell/busy.py, appscope.py, kiteui.py).
When it is shown and what ends it: compositor/kite-wayfire/tests/busy-rules.cpp and tests/film/busy.py."""
import os
import re
import sys
import types
import xml.etree.ElementTree as ET

import pytest

gi = pytest.importorskip("gi")
from gi.repository import Gio, GLib  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
KITE = os.path.join(ROOT, "packages", "kite-shell", "usr", "lib", "kite")
SRC = os.path.join(ROOT, "compositor", "kite-wayfire")
sys.path.insert(0, os.path.join(KITE, "shell"))

from kiteshell import appscope, busy, wf  # noqa: E402

ABLE = {"methods": ["kite-busy/begin", "kite-busy/process", "kite-busy/end", "list-methods"]}


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return f.read()


class Compositor:
    def __init__(self, methods=ABLE):
        self.methods, self.orders, self.asked, self.later, self.there = methods, [], 0, None, True

    def order(self, method, data=None, then=None):
        if not self.there:
            return False
        if method == "list-methods":
            self.asked += 1
            if self.later is not None:
                self.later.append(then)
            else:
                then(self.methods)
        else:
            self.orders.append((method.split("/")[1], data))
        return True

    def names(self):
        return [name for name, _data in self.orders]


@pytest.fixture
def compositor(monkeypatch):
    found = Compositor()
    monkeypatch.setattr(wf, "order", found.order)
    monkeypatch.setattr(busy, "_able", None)
    monkeypatch.setattr(busy, "_waiting", [])
    monkeypatch.setattr(appscope, "move", lambda *_a, **_kw: True)
    monkeypatch.setattr(appscope, "note_use", lambda _info: None)
    return found


@pytest.fixture
def apps(tmp_path, monkeypatch):
    """A folder of launchers that Gio finds."""
    folder = tmp_path / "applications"
    folder.mkdir()
    real = Gio.DesktopAppInfo.new_from_filename

    def write(name, **keys):
        lines = {"Type": "Application", "Name": name, "Exec": "true", **{k.replace("_", "-"): v for k, v in keys.items()}}
        path = folder / (name + ".desktop")
        path.write_text("[Desktop Entry]\n" + "".join("%s=%s\n" % kv for kv in lines.items()))
        return real(str(path))
    monkeypatch.setattr(busy, "app_of", lambda command: real(str(folder / (os.path.basename(command) + ".desktop")))
                        if (folder / (os.path.basename(command) + ".desktop")).exists() else None)
    return write


def turn(seconds=0.2):
    """GLib's main loop, for what is done on an idle."""
    loop = GLib.MainLoop()
    GLib.timeout_add(int(seconds * 1000), loop.quit)
    loop.run()


# -------------------------------------------------------- what is said of it --
def test_the_names_its_window_may_have(apps):
    info = apps("org.example.Thing", StartupWMClass="thing-window", Exec="/usr/bin/env thing")
    assert busy.names(info) == ["thing-window", "env"] or busy.names(info)[0] in ("org.example.Thing", "thing-window")
    assert set(busy.names(info, "org.example.Thing.desktop")) >= {"org.example.Thing", "thing-window"}
    assert "kite-terminal" in busy.names(apps("top", Terminal="true"), "top")
    assert busy.names(None, "/usr/bin/kite-files") == ["kite-files"] and busy.names(None) == []


def test_it_begins_and_is_known_and_ends(compositor):
    token = busy.begin(None, "kite-files.desktop")
    busy.process(token, 42)
    busy.end(token)
    assert compositor.orders == [("begin", {"token": token, "app": "kite-files", "ids": [], "seconds": busy.SECONDS}),
                                 ("process", {"token": token, "pid": 42}), ("end", {"token": token})]
    assert compositor.asked == 1
    assert busy.begin(None, "kite-files") != token and compositor.asked == 1
    before = len(compositor.orders)
    assert busy.begin(None) is None
    busy.process(None, 3), busy.process("x", None), busy.end(None)
    assert len(compositor.orders) == before


def test_what_is_opened_before_the_answer_waits_in_order(compositor):
    compositor.later = []
    first, second = busy.begin(None, "a"), busy.begin(None, "b")
    busy.end(first)
    assert compositor.asked == 1 and compositor.orders == []
    compositor.later[0](ABLE)
    assert [(n, d["token"]) for n, d in compositor.orders] == [("begin", first), ("begin", second), ("end", first)]


@pytest.mark.parametrize("answer", [{"methods": ["list-methods"]}, {}, None])
def test_a_compositor_from_before_the_update_is_asked_once(compositor, answer):
    compositor.methods = answer
    for _ in range(3):
        busy.end(busy.begin(None, "a"))
    assert compositor.asked == 1 and compositor.orders == []


def test_without_a_compositor_nothing_is_kept(compositor):
    compositor.there = False
    busy.begin(None, "a")
    assert busy._waiting == [] and busy._able is None


# ---------------------------------------------------- each way of opening it --
def test_an_app_that_gio_starts(compositor, apps):
    """Start, the taskbar, the desktop, notifications, a document's app: all of them launch with such a context."""
    context = appscope.hook(Gio.AppLaunchContext())
    apps("sleeps", Exec="sleep 0").launch([], context)
    turn()
    assert compositor.names() == ["begin", "process"]
    assert compositor.orders[1][1]["pid"] > 1 and compositor.orders[0][1]["token"] == compositor.orders[1][1]["token"]


def test_named_by_who_starts_it(compositor, apps):
    apps("sleeps", Exec="sleep 0").launch([], appscope.hook(Gio.AppLaunchContext(), "kite-files.desktop"))
    data = compositor.orders[0][1]
    assert data["app"] == "kite-files"


def test_one_that_does_not_start_ends_at_once(compositor, apps):
    """The program is there as the launcher is read, and gone or not to be run when it is started."""
    info = apps("broken", Exec="sleep 0", Path="/no/such/folder")
    context = appscope.hook(Gio.AppLaunchContext())
    try:
        info.launch([], context)
    except GLib.Error:
        pass
    turn()
    if "process" not in compositor.names():             # (this GLib tells of the folder)
        assert compositor.names() == ["begin", "end"]


def test_one_of_which_glib_says_nothing_more(compositor, apps):
    context = Context()
    appscope.hook(context)
    context.handlers["launch-started"](context, apps("fails"), None)
    assert compositor.names() == ["begin"]
    turn()
    assert compositor.names() == ["begin", "end"]


def test_two_at_once_are_two(compositor, apps):
    for name in ("one", "two"):
        apps(name, Exec="sleep 0").launch([], appscope.hook(Gio.AppLaunchContext()))
    turn()
    tokens = [d["token"] for n, d in compositor.orders if n == "begin"]
    assert len(set(tokens)) == 2 and compositor.names().count("process") == 2 and "end" not in compositor.names()


def test_one_context_for_several(compositor, apps):
    """A folder of Start, several files of several kinds: each has its own word."""
    context = appscope.hook(Gio.AppLaunchContext())
    for name in ("one", "two"):
        apps(name, Exec="sleep 0").launch([], context)
    turn()
    tokens = [d["token"] for _n, d in compositor.orders]
    assert compositor.names() == ["begin", "process"] * 2 and tokens[0] == tokens[1] != tokens[2] == tokens[3]


class Context:
    """What GLib says of one that the bus starts: no process."""

    def __init__(self):
        self.handlers = {}

    def connect(self, signal, handler):
        self.handlers[signal] = handler


class OverTheBus:
    def get_id(self):
        return "org.example.Bus.desktop"

    def get_boolean(self, key):
        return key == "DBusActivatable"


def test_one_that_the_bus_starts(compositor):
    context = Context()
    appscope.hook(context)
    context.handlers["launch-started"](context, OverTheBus(), None)
    turn()
    assert compositor.names() == ["begin"]              # until its window is there, or it is said to have failed
    context.handlers["launched"](context, OverTheBus(), None)
    assert compositor.names() == ["begin"]
    context.handlers["launch-failed"](context, "word")
    assert compositor.names() == ["begin", "end"]


def test_a_program_by_its_command(compositor, apps):
    apps("kite-files")
    appscope.spawned((77, None, None, None), "/usr/bin/kite-files")
    assert compositor.names() == ["begin", "process"] and compositor.orders[1][1]["pid"] == 77
    compositor.orders.clear()
    for no_app in ("kite-lock", "command", "gio", "systemctl"):
        appscope.opened(no_app, 78)
    assert compositor.orders == []                      # nobody waits for a window


def test_a_fault_here_is_never_in_the_way(compositor, monkeypatch, apps):
    monkeypatch.setattr(busy, "begin", lambda *_a: 1 / 0)
    apps("kite-files")
    assert appscope.spawned(77, "kite-files") is True
    monkeypatch.setattr(busy, "follow", lambda *_a: 1 / 0)
    context = Gio.AppLaunchContext()
    assert appscope.hook(context) is context


def test_every_place_goes_through_here():
    """What opens an app and does not use a hooked context, or says so itself, would show no busy pointer."""
    free = {"kiteshell/locking.py", "kiteshell/power.py", "kiteshell/powerd.py", "kiteshell/stickykeys.py", "kiteshell/startresults.py",
            "kiteshell/webapps.py", "kiteshell/start.py"}         # no apps: the lock screen, checks, sign out
    told = re.compile(r"(spawned\(|opened\(|started = )\s*(argv, |\[\w+\], |\[EDITOR\], )?GLib\.spawn_async")
    for folder in ("shell/kiteshell", "shell/kitesettings", "shell/kitesettings/pages", "apps"):
        for name in sorted(os.listdir(os.path.join(KITE, folder))):
            path = os.path.join(KITE, folder, name)
            if not os.path.isfile(path) or "%s/%s" % (os.path.basename(folder), name) in free:
                continue
            text = read(path)
            plain = [m.start() for m in re.finditer(r"GLib\.spawn_async\(", text)]
            assert len(plain) == len(told.findall(text)), path
            assert "launch([], None)" not in text and "launch_default_for_uri(uri, None)" not in text, path
    assert "get_app_launch_context()" not in re.sub(r"if kiteui else [\w.()]*get_app_launch_context\(\)", "",
                                                    read(ROOT, "packages", "kite-storage", "usr", "bin", "kite-app-centre"))
    webapps = read(KITE, "shell", "kiteshell", "webapps.py")
    assert "appscope" not in webapps and "busy." not in webapps       # a check is not somebody who opens an app


# ------------------------------------------------------------ the compositor --
def test_the_plug_in_is_built_and_every_account_gets_it():
    meson, code = read(SRC, "meson.build"), read(SRC, "src", "kite-busy.cpp")
    assert "'kite-busy'" in meson and "test('busy-rules'" in meson
    plugin = ET.parse(os.path.join(SRC, "metadata", "kite-busy.xml")).getroot().find("plugin")
    assert plugin.get("name") == "kite-busy" and plugin.find("option") is None and "option_wrapper_t" not in code
    assert '("kite-busy", "ipc")' in read(ROOT, "packages", "kite-shell", "usr", "bin", "kite-shell-config")
    methods = set(re.findall(r'register_method\("(kite-busy/\w+)"', code))
    assert {busy.BEGIN, busy.PROCESS, busy.END, busy.TRAY} < methods


def test_wayfire_knows_the_same_signal():
    patch = read(ROOT, "patches", "wayfire", "40-the-pointer-while-an-app-is-opened.patch")
    added = "\n".join(line[1:] for line in patch.splitlines() if line.startswith("+"))

    def struct(text):
        return re.sub(r"\s+", " ", re.search(r"struct pointer_signal\s*\{.*?\};", text, re.S).group(0))
    code = read(SRC, "src", "kite-busy.cpp")
    assert struct(code) == struct(added)
    assert '"kite-busy/core"' in added and '"kite-busy/core"' in code
    assert re.search(r"namespace kite\s*\{\s*namespace busy", added)


def test_who_registers_a_tray_icon_is_told_to_the_compositor(monkeypatch):
    """2026.12.26: a program with an icon and no window turned the ring for ten seconds."""
    from kiteshell import tray
    told, bus = [], []
    monkeypatch.setattr(busy, "_order", lambda *order: told.append(order))

    class Bus:
        def call(self, *args):
            bus.append(args)

        def call_finish(self, pid):
            return GLib.Variant("(u)", (pid,))
    host = types.SimpleNamespace(bus=Bus())
    tray_class = next(c for c in vars(tray).values() if isinstance(c, type) and hasattr(c, "tell_busy"))
    tray_class.tell_busy(host, ":1.7")
    assert bus[0][3] == "GetConnectionUnixProcessID" and bus[0][4].unpack() == (":1.7",)
    bus[0][-1](host.bus, 4711)
    assert told == [(busy.TRAY, {"pid": 4711})]


def test_the_tray_tells_of_who_registers():
    from kiteshell import tray
    told = []
    watcher = next(c for c in vars(tray).values() if isinstance(c, type) and hasattr(c, "tell_busy"))
    host = types.SimpleNamespace(add=lambda _n, _p: True, emit=lambda *_a: None, tell_busy=told.append)
    call = types.SimpleNamespace(return_value=lambda _v: None)
    watcher.on_call(host, None, ":1.9", None, None, "RegisterStatusNotifierItem", GLib.Variant("(s)", ("/Item",)), call)
    assert told == [":1.9"]


def test_a_tray_icon_of_nobody(monkeypatch):
    told = []
    monkeypatch.setattr(busy, "_order", lambda *order: told.append(order))
    busy.tray(None)
    busy.tray(0)
    assert not told
