"""KiteOS Files: a folder dragged into the gap between sidebar rows, or under
them, is bookmarked (kitefiles/sidebar.py, owner 2026-12-04); the grid's names
stop at two lines (kitefiles/hug.py)."""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LIB = os.path.join(ROOT, "packages", "kite-shell", "usr", "lib", "kite")
sys.path.insert(0, os.path.join(LIB, "apps"))
sys.path.insert(0, os.path.join(LIB, "ui"))

from kitefiles import hug, names, sidebar  # noqa: E402


def test_pin_zone_is_the_gap_between_rows():
    # a 36 px row at y 100: 6 px at each edge pin, the middle drops into the place
    assert sidebar.pin_zone(100, 36, 100)
    assert sidebar.pin_zone(100, 36, 105)
    assert not sidebar.pin_zone(100, 36, 106)
    assert not sidebar.pin_zone(100, 36, 129)
    assert sidebar.pin_zone(100, 36, 130)
    # a thin row keeps most of its middle as a target
    assert not sidebar.pin_zone(0, 16, 5)
    assert sidebar.pin_zone(0, 16, 3)


def test_add_bookmarks_takes_new_folders_only(tmp_path, monkeypatch):
    marks = tmp_path / "gtk-3.0" / "bookmarks"
    monkeypatch.setattr(sidebar, "BOOKMARKS", str(marks))
    a, b = tmp_path / "Projects", tmp_path / "My Photos"
    a.mkdir()
    b.mkdir()
    afile = tmp_path / "notes.txt"
    afile.write_text("x")
    sidebar.add_bookmark(str(a))
    added = sidebar.add_bookmarks([str(a), str(afile), str(b), str(b)])
    assert added == [str(b)]
    assert [u for u, _n in sidebar.read_bookmarks()] == [names.path_to_uri(str(a)), names.path_to_uri(str(b))]
    assert sidebar.add_bookmarks([str(afile)]) == []


def test_grid_names_stop_at_two_lines():
    assert hug.MAX_LINES == 2
    view = open(os.path.join(LIB, "apps", "kitefiles", "view.py"), encoding="utf-8").read()
    assert "layout.set_ellipsize(Pango.EllipsizeMode.END)" in view
    assert "layout.set_height(-hug.MAX_LINES)" in view


def test_a_password_kept_by_an_older_kiteos_leaves_the_file(tmp_path, monkeypatch):
    marks = tmp_path / "bookmarks"
    marks.write_text("file:///a A\nsmb://me:secret@nas/share\n", encoding="utf-8")
    monkeypatch.setattr(sidebar, "BOOKMARKS", str(marks))
    assert sidebar.read_bookmarks() == [("file:///a", "A"), ("smb://me@nas/share", "share")]
    assert "secret" not in marks.read_text(encoding="utf-8") and marks.read_text(encoding="utf-8").startswith("file:///a A\n")


# ------------------------------------------ order and icons (owner, 2026-12-30) --
import pytest  # noqa: E402


@pytest.fixture
def bar(tmp_path, monkeypatch):
    from gi.repository import Gdk, Gtk
    if Gdk.Display.get_default() is None:
        pytest.skip("no display")
    (tmp_path / "Project").mkdir()
    marks = tmp_path / "bookmarks"
    marks.write_text("%s Project\nsmb://nas/share Share\n" % names.path_to_uri(str(tmp_path / "Project")))
    monkeypatch.setattr(sidebar, "BOOKMARKS", str(marks))
    window = Gtk.Window(default_width=240, default_height=1400)
    side = sidebar.Sidebar()
    window.add(side)
    window.show_all()
    settle()
    yield side
    window.destroy()


def settle():
    from gi.repository import GLib
    context, until = GLib.MainContext.default(), GLib.get_monotonic_time() + 300000
    while GLib.get_monotonic_time() < until:
        context.iteration(False)


def test_bookmarks_come_before_the_devices(bar):
    order = []
    for row in bar.list.get_children():
        if row.section not in order:
            order.append(row.section)
    assert order == [None, "Bookmarks", "Devices", "Network"]
    assert [r.kind for r in bar.list.get_children() if r.section == "Bookmarks"] == ["bookmark"]
    assert [r.kind for r in bar.list.get_children() if r.section == "Network"] == ["network", "connect"]


def test_add_to_bookmarks_comes_up_there_and_stays_still(bar):
    rows = bar.list.get_children()
    device = next(r for r in rows if r.section == "Devices")
    end = rows[-1].get_allocation()
    space = end.y + end.height + 20
    at = device.get_allocation()
    assert bar._drop_target(at.y + 1)[0] != "pin"               # no zone among the devices: the list would jump
    assert bar._drop_target(space) == ("pin", None)
    bar._show_pin_row(True)
    settle()
    kinds = [(r.section, r.kind) for r in bar.list.get_children()]
    assert kinds.index(("Bookmarks", "pin")) == kinds.index(("Bookmarks", "bookmark")) + 1
    assert bar._drop_target(space) == ("pin", None)             # although the rows moved down under the pointer
    bar._show_pin_row(False)
    settle()
    assert device.get_allocation().y == at.y


def test_every_place_has_a_coloured_icon_in_the_theme():
    icons = os.path.join(ROOT, "packages", "kite-shell", "usr", "share", "icons", "KiteOS")
    for name in list(sidebar.DIR_ICONS.values()) + ["kite-place-home", "kite-place-recent", "user-trash", "user-trash-full",
                                                    "folder", "folder-remote"]:
        for size in ("16x16", "scalable"):
            assert os.path.isfile(os.path.join(icons, size, "places", name + ".svg")), name
