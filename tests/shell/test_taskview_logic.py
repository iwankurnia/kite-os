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
