"""Settings: every page builds, and keeps the page contract. Needs a display
(Wayland or X11); skipped without one. No services are needed: a page whose
service is missing must still build and say so."""
import os
import sys

import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..", "..", "packages", "kite-shell", "usr", "lib", "kite")
sys.path.insert(0, os.path.join(ROOT, "shell"))
sys.path.insert(0, os.path.join(ROOT, "ui"))

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

if not Gtk.init_check()[0]:
    pytest.skip("no display", allow_module_level=True)

from kitesettings import PAGES, search  # noqa: E402
from kitesettings.app import load_pages  # noqa: E402


@pytest.fixture(autouse=True)
def quiet_home(tmp_path, monkeypatch):
    """Pages read and write the account's files: point them at a scratch folder."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("KITE_SHELL_CONFIG", "/nonexistent/kite-shell-config")
    monkeypatch.setenv("KITE_POWER", "/nonexistent/kite-power")
    monkeypatch.setenv("KITE_DRIVERS", "/nonexistent/kite-drivers")
    monkeypatch.setenv("KITE_LOGIN_THEME", "/nonexistent/kite-login-theme")


def test_every_page_loads_with_its_contract():
    pages = load_pages(None)
    assert [p.id for p in pages] == list(PAGES)
    for page in pages:
        assert page.title and page.icon.endswith("-symbolic") and page.keywords, page.id
        assert not page.__class__.__name__ == "BrokenPage", page.id


@pytest.mark.parametrize("name", PAGES)
def test_page_builds_shows_and_hides(name):
    page = next(p for p in load_pages(None) if p.id == name)
    body = page.build()
    assert isinstance(body, Gtk.Widget)
    page.on_screen = True
    page.shown()
    for _ in range(50):                      # let anything the page started finish its first round
        Gtk.main_iteration_do(False)
    page.on_screen = False
    page.hidden()
    if name == "display":                    # its rows are made when the screens have been read
        return
    # every row the search can jump to has a widget to jump to
    for row in page.rows:
        assert row[0] in page.anchors, "%s: the search row %r has no widget" % (name, row[0])


def test_search_reaches_every_page_by_title():
    pages = load_pages(None)
    index = search.build_index(pages)
    for page in pages:
        assert page.id in search.pages_of(search.search(index, page.title)), page.id
