"""The side bars' coloured icons (owner, 2026-12-30): every page of the seven apps names one, KiteOS's theme has it,
and an icon theme without it gets the one-colour sign. Task Manager opens on Performance."""
import os
import re
import sys

import pytest

PACKAGES = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "packages"))
KITE = os.path.join(PACKAGES, "kite-shell", "usr", "lib", "kite")
THEME = os.path.join(PACKAGES, "kite-shell", "usr", "share", "icons", "KiteOS")
PAIRS = {"kite-shell/usr/bin/kite-tasks": 3, "kite-shell/usr/lib/kite/apps/kite-music": 4,
         "kite-storage/usr/bin/kite-app-centre": 5, "kite-notes/usr/lib/kite/notes/kitenotes/window.py": 3,
         "kite-firewall/usr/lib/kite/firewall/kite-firewall": 6}
TABLES = {"kite-machines/usr/lib/kite/machines/kite-machines": 8,
          "kite-shell/usr/lib/kite/shell/kitesettings/__init__.py": 25}


def text(name):
    with open(os.path.join(PACKAGES, name), encoding="utf-8") as f:
        return f.read()


def table(name):
    body = re.search(r"\nPICTURES = \{(.*?)\}", text(name), re.S).group(1)
    return dict(re.findall(r'"([a-z]+)": "([^"]+)"', body))


@pytest.fixture(scope="module")
def drawn():
    return {os.path.splitext(n)[0] for _d, _s, names in os.walk(THEME) for n in names}


@pytest.mark.parametrize("name", PAIRS)
def test_every_page_has_a_drawing(name, drawn):
    pairs = re.findall(r'\("([a-z-]+)", "([a-z-]+-symbolic)"\)', text(name))
    assert len(pairs) == PAIRS[name]
    for coloured, symbol in pairs:
        assert coloured in drawn and not coloured.endswith("-symbolic"), coloured
        assert symbol in drawn or "notes-" in symbol, symbol
    assert len({c for c, _s in pairs}) == len(pairs), "two pages look alike"


@pytest.mark.parametrize("name", TABLES)
def test_every_page_of_a_table_has_a_drawing(name, drawn):
    icons = table(name)
    assert len(icons) == TABLES[name] and not set(icons.values()) - drawn
    assert len(set(icons.values())) == len(icons), "two pages look alike"


def test_no_page_is_forgotten():
    sys.path[:0] = [os.path.join(KITE, "shell"), os.path.join(KITE, "ui")]
    from kitesettings import PAGES, PICTURES
    assert set(PICTURES) == set(PAGES)
    machines = "kite-machines/usr/lib/kite/machines/kite-machines"
    pages = re.search(r"\nPAGES = \((.*?)\n\)", text(machines), re.S).group(1)
    assert set(re.findall(r'^    \("([a-z]+)"', pages, re.M)) == set(table(machines))


def test_a_theme_without_the_drawing_gets_the_sign(monkeypatch):
    gi = pytest.importorskip("gi")
    gi.require_version("Gtk", "3.0")
    sys.path[:0] = [os.path.join(KITE, "ui")]
    import kiteui
    asked = []
    monkeypatch.setattr(kiteui, "icon_image", lambda name, size: asked.append((name, size)))
    theme = type("Theme", (), {"has_icon": staticmethod(lambda name: name == "there")})
    monkeypatch.setattr(kiteui.Gtk.IconTheme, "get_default", staticmethod(lambda: theme))
    kiteui.side_icon("there", "a-symbolic")
    kiteui.side_icon("not-there", "a-symbolic")
    assert asked == [("there", 16), ("a-symbolic", 16)]


def test_task_manager_opens_on_performance():
    code = text("kite-shell/usr/bin/kite-tasks")
    start = code[:code.index("def build_rail")]
    assert re.findall(r'set_visible_child_name\("(\w+)"\)', start)[-1] == "performance"
