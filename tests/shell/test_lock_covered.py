"""The lock screen says "covered" (and kite-lock lets the computer sleep) only
once the compositor has locked AND every lock window has a frame on the
screen, or LIMIT seconds after "locked" (kitelock/covered.py)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SHELL = os.path.join(HERE, "..", "..", "packages", "kite-shell", "usr", "lib", "kite", "shell")
sys.path.insert(0, os.path.abspath(SHELL))

from kitelock import covered  # noqa: E402


def gate():
    said = []
    return covered.Covered(said.append), said


def test_locked_alone_is_not_covered():
    g, said = gate()
    g.add("eDP-1")
    g.locked()
    assert said == []


def test_a_drawn_frame_alone_is_not_covered():
    g, said = gate()
    g.add("eDP-1")
    g.presented("eDP-1")
    assert said == []


def test_locked_then_drawn():
    g, said = gate()
    g.add("eDP-1")
    g.locked()
    g.presented("eDP-1")
    assert said == ["drawn"]


def test_drawn_then_locked():
    g, said = gate()
    g.add("eDP-1")
    g.presented("eDP-1")
    g.locked()
    assert said == ["drawn"]


def test_every_monitor_must_be_drawn():
    g, said = gate()
    g.add("eDP-1")
    g.add("HDMI-A-1")
    g.locked()
    g.presented("eDP-1")
    assert said == []
    g.presented("HDMI-A-1")
    assert said == ["drawn"]


def test_an_unplugged_monitor_is_not_waited_for():
    g, said = gate()
    g.add("eDP-1")
    g.add("HDMI-A-1")
    g.locked()
    g.presented("eDP-1")
    g.forget("HDMI-A-1")
    assert said == ["drawn"]


def test_limit_after_locked_covers_a_dark_screen():
    g, said = gate()
    g.add("eDP-1")
    g.locked()
    g.expire()
    assert said == ["limit"]


def test_limit_before_locked_does_nothing():
    """The timer runs from "locked"; without it nothing is covered."""
    g, said = gate()
    g.add("eDP-1")
    g.expire()
    assert said == []


def test_said_once_only():
    g, said = gate()
    g.add("eDP-1")
    g.locked()
    g.presented("eDP-1")
    g.expire()
    g.presented("eDP-1")
    g.locked()
    assert said == ["drawn"]


def test_a_monitor_plugged_in_after_covered_changes_nothing():
    g, said = gate()
    g.add("eDP-1")
    g.locked()
    g.presented("eDP-1")
    g.add("HDMI-A-1")
    g.check()
    assert said == ["drawn"]
    assert g.waiting == set()


def test_no_monitor_at_all_is_covered_at_locked():
    g, said = gate()
    g.locked()
    assert said == ["drawn"]


def test_limit_is_short():
    """swayidle holds sleep up while it waits; logind allows 5 s in all."""
    assert 0 < covered.LIMIT <= 2.5


# -- presented_since: GTK's frame timings, as (complete, presentation time) --
def test_presented_frame_found():
    timings = {3: (True, 0), 4: (True, 123456)}
    assert covered.presented_since(timings.get, 3, 5)


def test_complete_without_a_presentation_time_is_not_drawn():
    """A frame that committed nothing, or no presentation feedback."""
    timings = {3: (True, 0), 4: (True, 0)}
    assert not covered.presented_since(timings.get, 3, 4)


def test_incomplete_frame_is_not_drawn():
    timings = {3: (False, 0)}
    assert not covered.presented_since(timings.get, 3, 3)


def test_frames_before_the_start_do_not_count():
    timings = {1: (True, 999), 5: (True, 0)}
    assert not covered.presented_since(timings.get, 2, 5)


def test_negative_start_is_clamped():
    timings = {0: (True, 7)}
    assert covered.presented_since(timings.get, -4, 0)


def test_an_unplugged_screens_window_is_kept():
    """Destroying it is a protocol error (gtk-session-lock takes the surface
    away before its lock surface): the compositor ended kite-lock, and the
    screen that was left showed the desktop until the next one had drawn
    (2026-12-24). Wayfire patch 11 makes keeping it safe. A session that was
    updated while it runs has a Wayfire without that patch: there the window
    must not draw again. With the caret blinking on it, the first pulled cable
    ended the session (2 of 2); drawn no more, 12 of 12 pulls were survived,
    as in 2026.12.12."""
    import ast
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.join(here, "..", "..")
    with open(os.path.join(root, "packages", "kite-shell", "usr", "lib", "kite", "shell", "kite-lock"),
              encoding="utf-8") as f:
        source = f.read()
    method = next(n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.FunctionDef) and n.name == "remove_monitor")
    called = {n.func.attr for n in ast.walk(method) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
    assert "destroy" not in called and {"append", "forget", "freeze_updates"} <= called
    assert os.path.isfile(os.path.join(root, "patches", "wayfire", "11-lock-surface-of-a-screen-that-goes.patch"))
