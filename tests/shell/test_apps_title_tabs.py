"""Tabs in the title bar, shared by Files, Terminal and Text Editor
(owner, 2026-12-02; A4-17, A5-14): the GTK-free order and keys (ui/kitetabs.py),
the Terminal's tab names, and that the three apps use the one strip."""
import os
import re
import sys

ROOT = os.path.join(os.path.dirname(__file__), "..", "..", "packages", "kite-shell", "usr", "lib", "kite")
sys.path.insert(0, os.path.join(ROOT, "ui"))
sys.path.insert(0, os.path.join(ROOT, "apps"))

import kitetabs  # noqa: E402
from kiteapps import termargs  # noqa: E402
from kitefiles import tabs as filetabs  # noqa: E402


class T:
    def __init__(self, name):
        self.id = kitetabs.new_id()
        self.name = name

    def __repr__(self):
        return self.name


def names(model):
    return [t.name for t in model]


def test_add_selects_and_beside_stacks_after_current():
    m = kitetabs.TabList()
    assert m.active is None and m.current == -1
    a, b = m.add(T("a")), m.add(T("b"))
    assert m.active is b
    m.select(0)
    m.add_beside(T("a1"))
    m.add_beside(T("a2"))
    assert names(m) == ["a", "a1", "a2", "b"] and m.active is a
    assert m.find(b.id) is b and m.find(-1) is None


def test_close_chooses_right_neighbour_then_left():
    m = kitetabs.TabList()
    for n in "abcd":
        m.add(T(n))
    m.select(1)
    m.close(1)
    assert m.active.name == "c"
    m.select(len(m) - 1)
    m.close(len(m) - 1)
    assert m.active.name == "c" and names(m) == ["a", "c"]
    m.close(0)
    m.close(0)
    assert m.active is None and m.current == -1


def test_step_wraps_and_numbers():
    m = kitetabs.TabList()
    for n in "abc":
        m.add(T(n))
    assert m.select_next(1).name == "a"            # from the last: round to the first
    assert m.select_next(-1).name == "c"
    assert m.select_number(2).name == "b"
    assert m.select_number(9).name == "c"          # Ctrl+9: the last
    assert m.select_number(5) is None and m.active.name == "c"


def test_move_keeps_the_chosen_tab():
    m = kitetabs.TabList()
    for n in "abc":
        m.add(T(n))
    m.select(0)
    m.move(0, 2)
    assert names(m) == ["b", "c", "a"] and m.active.name == "a"


def test_files_model_is_the_shared_one():
    m = filetabs.Tabs()
    assert isinstance(m, kitetabs.TabList)
    one = m.new("/a")
    m.open_beside("/a/1")
    assert [t.location for t in m] == ["/a", "/a/1"] and m.active is one


def test_keys_every_app():
    k = kitetabs.key_action
    assert k("Tab", ctrl=True) == ("step", 1)
    assert k("ISO_Left_Tab", ctrl=True, shift=True) == ("step", -1)
    assert k("Tab", ctrl=True, shift=True) == ("step", -1)
    assert k("Page_Down", ctrl=True) == ("step", 1) and k("Page_Up", ctrl=True) == ("step", -1)
    assert k("1", ctrl=True) == ("number", 1) and k("9", ctrl=True) == ("number", 9)
    assert k("0", ctrl=True) is None                # Ctrl+0 is the zoom's
    assert k("t", ctrl=True) == ("new",) and k("w", ctrl=True) == ("close",)
    assert k("T", ctrl=True, shift=True) == ("new",) and k("W", ctrl=True, shift=True) == ("close",)
    assert k("t") is None and k("Tab") is None and k("t", ctrl=True, alt=True) is None


def test_keys_terminal_leaves_ctrl_t_and_w_to_the_shell():
    k = kitetabs.key_action
    assert k("t", ctrl=True, terminal=True) is None
    assert k("w", ctrl=True, terminal=True) is None
    assert k("T", ctrl=True, shift=True, terminal=True) == ("new",)
    assert k("W", ctrl=True, shift=True, terminal=True) == ("close",)
    assert k("Tab", ctrl=True, terminal=True) == ("step", 1)
    assert k("3", ctrl=True, terminal=True) == ("number", 3)


def test_terminal_tab_names_are_the_folder():
    assert termargs.tab_title("kite@kite-rig: ~") == "~"
    assert termargs.tab_title("kite@kite-rig: ~/notes") == "notes"
    assert termargs.tab_title("kite@kite-rig: /usr/share/doc") == "doc"
    assert termargs.tab_title("kite@kite-rig: /") == "/"
    assert termargs.tab_title("htop") == "htop"
    assert termargs.tab_title("vim: notes.txt") == "vim: notes.txt"
    assert termargs.tab_title("") == "" and termargs.tab_title(None) is None


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def test_the_three_apps_use_the_one_strip():
    files = read("apps", "kitefiles", "window.py")
    assert "kiteui.TitleTabs(" in files and "set_title_tabs(" in files
    assert not os.path.exists(os.path.join(ROOT, "apps", "kitefiles", "tabstrip.py"))
    for app in ("kite-terminal", "kite-text"):
        text = read("apps", app)
        assert "kiteui.TitleTabs(" in text and "set_title_tabs(" in text, app
        assert "Gtk.Notebook" not in text, app          # no second row of tabs any more
        assert "kitetabs.TabList()" in text and "kiteui.tab_key(" in text, app
    assert "terminal=True" in read("apps", "kite-terminal")
    assert "modified_of=" in read("apps", "kite-text")   # the unsaved dot


def test_tab_css_is_shared():
    css = os.path.join(ROOT, "..", "..", "share", "kite")
    with open(os.path.join(css, "ui", "kite-ui.css"), encoding="utf-8") as f:
        shared = f.read()
    with open(os.path.join(css, "apps", "files.css"), encoding="utf-8") as f:
        files = f.read()
    for cls in ("kite-title-tab-body", "kite-title-tab-close", "kite-title-tab-dot", "kite-title-tab-scroll",
                "kite-title-tab-new", "kite-title-tabbed"):
        assert "." + cls in shared, cls
    assert not re.search(r"\.kite-files-tab\b", files)
