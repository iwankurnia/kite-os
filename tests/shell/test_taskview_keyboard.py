"""Task view by keyboard (A3-7), the slide between desktops and the desktop
pictures: the shell's side (kiteshell/taskview.py) with the compositor's IPC
stood in, and the plug-ins' sources and metadata (compositor/kite-wayfire).
No screen needed."""
import os
import re
import sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
PKG = os.path.join(REPO, "packages", "kite-shell")
SRC = os.path.join(REPO, "compositor", "kite-wayfire")
sys.path.insert(0, os.path.join(PKG, "usr", "lib", "kite", "shell"))

import pytest  # noqa: E402

taskview = pytest.importorskip("kiteshell.taskview")
from gi.repository import Gdk  # noqa: E402

NONE = Gdk.ModifierType(0)


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return f.read()


# ------------------------------------------------------------------ keys --
def test_arrows_and_tab_move_the_selection():
    d = taskview.nav_direction
    assert d(Gdk.KEY_Left, NONE) == "left" and d(Gdk.KEY_KP_Left, NONE) == "left"
    assert d(Gdk.KEY_Right, NONE) == "right"
    assert d(Gdk.KEY_Up, NONE) == "up" and d(Gdk.KEY_Down, NONE) == "down"
    assert d(Gdk.KEY_Tab, NONE) == "next"
    assert d(Gdk.KEY_Tab, Gdk.ModifierType.SHIFT_MASK) == "prev"
    assert d(Gdk.KEY_ISO_Left_Tab, Gdk.ModifierType.SHIFT_MASK) == "prev"


def test_desktop_keys_and_letters_are_not_moves():
    d = taskview.nav_direction
    both = Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SUPER_MASK
    assert d(Gdk.KEY_Left, both) is None              # Ctrl+Super+Left: the desktop to the left
    assert d(Gdk.KEY_Right, Gdk.ModifierType.MOD1_MASK) is None
    assert d(Gdk.KEY_a, NONE) is None
    assert d(Gdk.KEY_Return, NONE) is None
    # and the arrows still add nothing to the search
    assert taskview.typed(Gdk.KEY_Left, NONE) is None and taskview.typed(Gdk.KEY_Tab, NONE) is None


def test_delete_and_ctrl_w_close_the_chosen_window():
    k = taskview.is_close_window_key
    assert k(Gdk.KEY_Delete, NONE) and k(Gdk.KEY_KP_Delete, NONE)
    assert k(Gdk.KEY_w, Gdk.ModifierType.CONTROL_MASK)
    assert not k(Gdk.KEY_w, NONE)                      # a "w" typed into the search
    assert not k(Gdk.KEY_w, Gdk.ModifierType.SUPER_MASK)   # Super+W closes Task view instead
    assert not k(Gdk.KEY_Delete, Gdk.ModifierType.SHIFT_MASK)


# ------------------------------------------- the shell with a stand-in IPC --
class FakeModel:
    def __init__(self, placed, current=0, count=2):
        self._placed, self._current, self.count = placed, current, count

    def placed_views(self):
        return self._placed

    def views_on(self, index):
        return [v for v, d in self._placed if d in (index, -1)]

    def current(self):
        return self._current

    @staticmethod
    def focused_output():
        return {"id": 1, "geometry": {"width": 1366, "height": 768}, "workspace": {"x": 0}}

    @staticmethod
    def outputs():
        return [{"id": 1}, {"id": 2}]


def view(i, title, stamp):
    return {"id": i, "role": "toplevel", "title": title, "app-id": "app", "last-focus-timestamp": stamp}


@pytest.fixture
def tv(monkeypatch):
    calls = []
    answers = {}

    def call(method, data=None, timeout=2.0):
        calls.append((method, data))
        answer = answers.get(method, {"result": "ok"})
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(taskview.wf, "call", call)
    t = object.__new__(taskview.TaskView)
    t.plugin = {"select", "state", "close-selected", "workspace", "desktop-picture"}
    t.placed = [(view(1, "Files", 5), 0), (view(2, "Terminal", 9), 0), (view(3, "Notes", 7), 1)]
    t.current, t.text, t.chain, t.watchdog, t.holes_timer = 0, "", None, 0, 0
    t.open, t.mode, t.scale_on = True, "scale", True
    t.model = FakeModel(t.placed)
    t.calls, t.answers = calls, answers
    return t


def test_first_key_starts_on_the_window_enter_would_open(tv):
    tv.move_selection("right")
    method, data = tv.calls[-1]
    assert method == "kite-scale-titles/select"
    assert data == {"direction": "right", "start": 2}      # the most recently used one here


def test_the_start_follows_the_search(tv):
    tv.text = "fil"
    tv.move_selection("next")
    assert tv.calls[-1][1] == {"direction": "next", "start": 1}


def test_no_plugin_no_ring(tv):
    tv.plugin = set()
    tv.move_selection("left")
    assert tv.calls == []
    assert tv.selected() is None


def test_selected_only_with_the_ring_shown(tv):
    tv.answers["kite-scale-titles/state"] = {"result": "ok", "selected": 3, "keyboard": True}
    assert tv.selected() == 3
    tv.answers["kite-scale-titles/state"] = {"result": "ok", "selected": None, "keyboard": False}
    assert tv.selected() is None


def test_enter_opens_the_ringed_window(tv, monkeypatch):
    started = []
    monkeypatch.setattr(tv, "start_chain", lambda kind, **d: started.append((kind, d)), raising=False)
    tv.answers["kite-scale-titles/state"] = {"result": "ok", "selected": 1, "keyboard": True}
    event = type("E", (), {"keyval": Gdk.KEY_Return, "state": NONE})()
    tv.on_search_key(None, event)
    assert started == [("focus", {"view": 1})]


def test_enter_without_ring_opens_the_first_match(tv, monkeypatch):
    started = []
    monkeypatch.setattr(tv, "start_chain", lambda kind, **d: started.append((kind, d)), raising=False)
    tv.answers["kite-scale-titles/state"] = {"result": "ok", "selected": None, "keyboard": False}
    event = type("E", (), {"keyval": Gdk.KEY_KP_Enter, "state": NONE})()
    tv.on_search_key(None, event)
    assert started == [("focus", {"view": 2})]


def test_arrow_keys_reach_the_compositor_not_the_search(tv):
    event = type("E", (), {"keyval": Gdk.KEY_Down, "state": NONE})()
    assert tv.on_search_key(None, event) is True
    assert tv.calls[-1][0] == "kite-scale-titles/select" and tv.text == ""


def test_delete_closes_through_the_plugin(tv, monkeypatch):
    monkeypatch.setattr(tv, "schedule_holes", lambda ms=0: None, raising=False)
    event = type("E", (), {"keyval": Gdk.KEY_Delete, "state": NONE})()
    tv.on_search_key(None, event)
    assert tv.calls[-1][0] == "kite-scale-titles/close-selected"


def test_slide_keeps_scale_on_here_and_vswitch_elsewhere(tv, monkeypatch):
    monkeypatch.setattr(taskview.GLib, "timeout_add", lambda ms, fn: 7)
    monkeypatch.setattr(taskview.GLib, "source_remove", lambda src: None)
    tv.on_pick_desktop(1)
    assert tv.chain["kind"] == "slide" and tv.chain["target"] == 1
    methods = [(m, d.get("output-id")) for m, d in tv.calls]
    assert ("kite-scale-titles/workspace", 1) in methods       # the screen Task view is on
    assert ("vswitch/set-workspace", 2) in methods             # another screen


def test_slide_needs_the_plugin_and_scale(tv, monkeypatch):
    started = []
    monkeypatch.setattr(tv, "start_chain", lambda kind, **d: started.append((kind, d)), raising=False)
    tv.plugin = set()
    tv.on_pick_desktop(1)
    assert started == [("switch", {"target": 1})]              # scale off, slide, scale on


def test_end_of_slide_escape_stays_on_the_new_desktop(tv, monkeypatch):
    monkeypatch.setattr(taskview.GLib, "source_remove", lambda src: None)
    monkeypatch.setattr(tv, "refresh", lambda pictures=True: None, raising=False)
    monkeypatch.setattr(tv, "schedule_holes", lambda ms=0: None, raising=False)
    tv.chain = {"kind": "slide", "stage": "slide", "target": 1}
    tv.end_slide()
    assert tv.chain is None and tv.return_view == 3


def test_scale_ending_on_an_empty_desktop_keeps_the_strip(tv, monkeypatch):
    shown = []
    monkeypatch.setattr(tv, "show", lambda mode: shown.append(mode), raising=False)
    monkeypatch.setattr(taskview.GLib, "source_remove", lambda src: None)
    tv.refocus = None
    tv.model = FakeModel([(view(1, "Files", 5), 0)], current=1)
    tv.on_scale(False)
    assert shown == ["alone"]


def test_plugin_calls_from_the_method_list(monkeypatch):
    monkeypatch.setattr(taskview.wf, "methods", lambda: {"kite-scale-titles/select", "scale/toggle",
                                                         "kite-scale-titles/desktop-picture"})
    assert taskview.plugin_calls() == {"select", "desktop-picture"}


def test_view_events_are_heard_only_while_open():
    assert "view-mapped" not in taskview.EVENTS and "view-geometry-changed" not in taskview.EVENTS
    assert {"view-mapped", "view-unmapped", "view-geometry-changed"} <= set(taskview.VIEW_EVENTS)
    code = read(PKG, "usr", "lib", "kite", "shell", "kiteshell", "taskview.py")
    # opened in show(), closed in hide(): nothing listens while Task view is closed
    assert "self.view_watch = wf.Watch(self.on_view_event, VIEW_EVENTS)" in code
    assert "self.view_watch.close()" in code


# ------------------------------------------------- the compositor's side --
SCALE_TITLES = read(SRC, "src", "kite-scale-titles.cpp")


def test_scale_titles_ipc_calls_match_the_shell():
    names = set(re.findall(r'IPC \+ "([a-z-]+)"', SCALE_TITLES))
    assert {"select", "state", "close-selected", "workspace", "desktop-picture"} <= names
    code = read(PKG, "usr", "lib", "kite", "shell", "kiteshell", "taskview.py")
    for name in ("select", "state", "close-selected", "workspace", "desktop-picture"):
        assert '"%s"' % name in code or "PLUGIN + \"%s\"" % name in code


def test_ring_follows_the_design_radii():
    values = dict(re.findall(r"constexpr int (RING_\w+)\s*=\s*(\d+)", SCALE_TITLES))
    assert values == {"RING_W": "3", "RING_GAP": "3", "RING_R": "8"}
    assert "kite-switcher/accent_color" in SCALE_TITLES        # the shell's accent, not a fixed blue


def test_scale_titles_needs_json_only_for_ipc():
    meson = read(SRC, "meson.build")
    assert "-DKITE_HAVE_IPC" in meson
    assert SCALE_TITLES.count("#ifdef KITE_HAVE_IPC") >= 2


def test_version_has_the_task_view_ipc():
    # The IPC calls came in 0.5.3; later versions keep them.
    m = re.search(r"version: '(\d+)\.(\d+)\.(\d+)'", read(SRC, "meson.build"))
    assert m and tuple(int(x) for x in m.groups()) >= (0, 5, 3)


@pytest.mark.parametrize("name", ["kite-magnifier", "kite-follow-focus"])
def test_new_plugins_declare_what_they_read(name):
    plugin = ET.parse(os.path.join(SRC, "metadata", name + ".xml")).getroot().find("plugin")
    assert plugin.get("name") == name
    options = {o.get("name") for o in plugin.iter("option")}
    for o in plugin.iter("option"):
        assert o.find("default") is not None, o.get("name")
    code = read(SRC, "src", name + ".cpp")
    read_by_code = set(re.findall(r'"%s/([a-z_]+)"' % re.escape(name), code))
    assert read_by_code == options, sorted(read_by_code ^ options)
    meson = read(SRC, "meson.build")
    assert "'%s'" % name in meson and "DECLARE_WAYFIRE_PLUGIN" in code


def test_magnifier_has_the_windows_keys():
    plugin = ET.parse(os.path.join(SRC, "metadata", "kite-magnifier.xml")).getroot().find("plugin")
    value = {o.get("name"): o.find("default").text for o in plugin.iter("option")}
    assert "<super> KEY_EQUAL" in value["zoom_in"] and "KEY_KPPLUS" in value["zoom_in"]
    assert "<super> KEY_MINUS" in value["zoom_out"]
    assert value["reset"] == "<super> KEY_ESC"
    assert float(value["step"]) == 1.0


def test_follow_focus_waits_and_does_not_raise():
    plugin = ET.parse(os.path.join(SRC, "metadata", "kite-follow-focus.xml")).getroot().find("plugin")
    value = {o.get("name"): o.find("default").text for o in plugin.iter("option")}
    assert 100 <= int(value["delay"]) <= 500 and value["raise"] == "false"
    code = read(SRC, "src", "kite-follow-focus.cpp")
    assert "wl_timer" in code and "set_redraw_always" not in code
