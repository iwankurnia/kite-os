"""Video's picture under the window (kiteapps/under.py): the parts that need no
screen. The rest was tried in a desk (docs/lessons/apps.md)."""
import os
import sys

import pytest

APPS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "packages", "kite-shell", "usr", "lib", "kite", "apps")
sys.path.insert(0, APPS)
try:
    from kiteapps import under
except (ImportError, ValueError):
    pytest.skip("no GStreamer here", allow_module_level=True)


def test_one_change_is_followed_at_once():
    room = under.Room()
    room.change(10.0, 960, 600)
    assert room.picture() == room.hole() == (960, 600)
    room.change(11.0, 1920, 1000)               # maximised
    assert room.picture() == room.hole() == (1920, 1000) and not room.dragging
    room.change(12.0, 700, 400)
    assert room.picture() == room.hole() == (700, 400)


def test_a_drag_never_shows_what_is_behind():
    """The compositor may still show the window's frame of a while ago: its hole must lie within the picture of now."""
    for step in (-12, 9):
        room, holes = under.Room(), []
        for n in range(60):
            now = 5 + n * 0.03
            room.change(now, 960 + step * n, 600)
            for when, hole in holes:
                if now - when <= 0.15:
                    assert hole[0] <= room.picture()[0], (step, n)
            if n > 0:
                holes.append((now, room.hole()))
                assert room.picture()[0] <= 960 + step * n         # and the picture never lies over the window's edge
        assert room.dragging
        room.settle()
        assert room.picture() == room.hole() == (960 + step * 59, 600)
    room = under.Room()
    room.change(1.0, 50, 40)
    room.change(1.1, 48, 40)
    assert room.hole() == (0, 0)


def test_the_title_bar_is_opaque_but_for_its_corners():
    region = under.header_region(85, 70, 960, 36, True)
    assert region.contains_point(500, 71) and region.contains_point(86, 90)
    assert not region.contains_point(86, 71) and not region.contains_point(1043, 72) and not region.contains_point(500, 107)
    assert under.header_region(0, 0, 1366, 36, False).contains_point(0, 0)


def test_only_rgb_without_alpha():
    caps = ("video/x-raw(memory:DMABuf), format=(string)DMA_DRM, drm-format=(string){ NV12:0x0100000000000002, YU12, "
            "AR24:0x0100000000000002, XB24:0x0100000000000002, XR24, P010:0x0100000000000002 }")
    assert under.rgb_formats(caps) == ["XB24:0x0100000000000002", "XR24"]
    assert under.rgb_formats("video/x-raw, format=(string){ BGRx, NV12 }") == []


def test_the_picture_is_turned_and_can_be_given_up():
    with open(os.path.join(APPS, "kite-video"), encoding="utf-8") as f:
        text = f.read()
    assert '"rotate-method", "auto"' in text and "videoflip method=automatic" in text
    with open(os.path.join(APPS, "kiteapps", "under.py"), encoding="utf-8") as f:
        assert '"rotate-method", "auto"' in f.read()
    assert text.count("self._other_way()") >= 4
