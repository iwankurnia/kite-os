"""Task view (kiteshell/taskview.py): the strip's sizes, the search's keys,
Enter's choice. No screen needed."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.abspath(os.path.join(HERE, "..", "..", "packages", "kite-shell"))
sys.path.insert(0, os.path.join(PKG, "usr", "lib", "kite", "shell"))

import pytest  # noqa: E402

taskview = pytest.importorskip("kiteshell.taskview")
from gi.repository import Gdk  # noqa: E402


def test_thumbs_fit_at_1366():
    for count in range(1, 9):
        w, h = taskview.thumb_size(1366, 768, count, count < 8)
        cards = count + (count < 8)
        strip = cards * w + (cards - 1) * 12 + 24
        assert strip <= 1366 * 0.9
        assert 80 <= w <= 128
        assert abs(h - w * 768 / 1366) <= 1


def test_thumbs_follow_the_screen_shape():
    w, h = taskview.thumb_size(1920, 1200, 2, True)
    assert w == 128 and h == 80


def test_strip_stays_under_scale_margin():
    # picture + gap + name slot + padding + gap above the taskbar <= 128
    w, h = taskview.thumb_size(1366, 768, 3, True)
    assert h + 6 + 22 + 18 + 10 <= 128


def test_typed():
    none = Gdk.ModifierType(0)
    assert taskview.typed(Gdk.KEY_a, none) == "a"
    assert taskview.typed(Gdk.KEY_A, Gdk.ModifierType.SHIFT_MASK) == "A"
    assert taskview.typed(Gdk.KEY_space, none) == " "
    assert taskview.typed(Gdk.KEY_a, Gdk.ModifierType.CONTROL_MASK) is None
    assert taskview.typed(Gdk.KEY_Escape, none) is None
    assert taskview.typed(Gdk.KEY_BackSpace, none) is None
    assert taskview.typed(Gdk.KEY_Left, none) is None


def test_close_key():
    assert taskview.is_close_key(Gdk.KEY_w, Gdk.ModifierType.SUPER_MASK)
    assert taskview.is_close_key(Gdk.KEY_w, Gdk.ModifierType.MOD4_MASK)
    assert not taskview.is_close_key(Gdk.KEY_w, Gdk.ModifierType(0))


def test_first_match_is_the_most_recent():
    views = [
        {"id": 1, "role": "toplevel", "title": "Report.odt", "app-id": "writer", "last-focus-timestamp": 5},
        {"id": 2, "role": "toplevel", "title": "Home — Files", "app-id": "kite-files", "last-focus-timestamp": 9},
        {"id": 3, "role": "toplevel", "title": "Report draft", "app-id": "kite-text", "last-focus-timestamp": 7},
    ]
    assert taskview.first_match(views, "report")["id"] == 3
    assert taskview.first_match(views, "")["id"] == 2
    assert taskview.first_match(views, "nothing") is None


def test_desktop_keys():
    cs = Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SUPER_MASK
    assert taskview.desktop_keys(Gdk.KEY_Left, cs) == "left"
    assert taskview.desktop_keys(Gdk.KEY_Right, cs | Gdk.ModifierType.MOD4_MASK) == "right"
    assert taskview.desktop_keys(Gdk.KEY_d, cs) == "new"
    assert taskview.desktop_keys(Gdk.KEY_F4, cs) == "close"
    assert taskview.desktop_keys(Gdk.KEY_Left, Gdk.ModifierType.CONTROL_MASK) is None
    assert taskview.desktop_keys(Gdk.KEY_Left, Gdk.ModifierType.SUPER_MASK) is None


def test_window_holes_leave_out_the_shadow():
    # an app with client-side shadows, shown by scale at half size
    view = {"role": "toplevel", "mapped": True,
            "base-geometry": {"x": 148, "y": -34, "width": 1070, "height": 826},
            "geometry": {"x": 233, "y": 36, "width": 900, "height": 656},
            "bbox": {"x": 100, "y": 100, "width": 535, "height": 413}}
    (x, y, w, h), = taskview.window_holes([view])
    assert (x, y, w) == (100 + 42, 100 + 35, 450)
    assert h == 328 + taskview.LABEL_BELOW


def test_window_holes_skip_layers_and_follow_the_output():
    views = [{"role": "desktop-environment", "bbox": {"x": 0, "y": 0, "width": 9, "height": 9}},
             {"role": "toplevel", "mapped": False, "bbox": {"x": 0, "y": 0, "width": 9, "height": 9}},
             {"role": "toplevel", "bbox": {"x": 1400, "y": 10, "width": 100, "height": 50}}]
    assert taskview.window_holes(views, ox=1366) == [(34, 10, 100, 50 + taskview.LABEL_BELOW)]


def test_window_holes_leave_out_a_box_larger_than_the_screen():
    # a window of the desktop just left, its box stretched to (0, 0) by an
    # older kite-scale-titles: it must not let every click through
    views = [{"role": "toplevel", "bbox": {"x": 0, "y": 0, "width": 2350, "height": 599}},
             {"role": "toplevel", "bbox": {"x": 160, "y": 160, "width": 500, "height": 400}}]
    holes = taskview.window_holes(views, size=(1366, 768))
    assert holes == [(160, 160, 500, 400 + taskview.LABEL_BELOW)]
    assert len(taskview.window_holes(views)) == 2      # no size given: as before


def test_strip_origin_is_centred_above_the_taskbar():
    work = {"x": 0, "y": 0, "width": 1366, "height": 728}      # a 40 px taskbar
    x, y = taskview.strip_origin(work, 400, 120)
    assert x == (1366 - 400) // 2
    assert y == 728 - taskview.STRIP_MARGIN - 120               # the shadow margin hangs below
    x2, _ = taskview.strip_origin({"x": 100, "width": 1000, "height": 500}, 400, 100)
    assert x2 == 100 + 300


def test_task_view_brings_a_hidden_taskbar_up(monkeypatch):
    """Owner, 2026-12-10: a hidden taskbar comes up while Task view is open;
    the strip and the backdrop stay clear of it."""
    from kiteshell import autohide
    # a bar that hides keeps no place: the work area runs to the screen's foot
    work = {"x": 0, "y": 0, "width": 1366, "height": 768}
    _, y = taskview.strip_origin(work, 400, 120, lift=autohide.HEIGHT)
    assert y == 768 - taskview.STRIP_MARGIN - autohide.HEIGHT - 120
    monkeypatch.setattr(autohide, "room", lambda: 40)
    assert taskview.bar_lift() == 40
    monkeypatch.setattr(autohide, "room", lambda: 0)
    assert taskview.bar_lift() == 0
    # it holds the bar while open, and lets it go as it closes
    view = taskview.TaskView.__new__(taskview.TaskView)
    view.strip = view.backdrop = None
    view.lift = 0
    view.hold_bar(True)
    assert "taskview" in autohide.held()
    view.hold_bar(False)
    assert "taskview" not in autohide.held()
    src = open(taskview.__file__, encoding="utf-8").read()
    assert "self.hold_bar(True)" in src and "self.hold_bar(False)" in src


def test_drop_zones_follow_the_strip():
    zones = taskview.drop_zones((100, 600), [(0, 12, 8, 128, 90), (1, 152, 8, 128, 90), (2, 0, 0, 0, 5)])
    assert zones == [
        {"desktop": 0, "x": 112, "y": 608, "width": 128, "height": 90},
        {"desktop": 1, "x": 252, "y": 608, "width": 128, "height": 90},
    ]
    assert taskview.drop_zones((0, 0), []) == []
