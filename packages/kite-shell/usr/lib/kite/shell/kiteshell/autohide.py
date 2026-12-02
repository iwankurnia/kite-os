"""Taskbar auto-hide: what the rest of the shell needs to know.

`kite-shell-config set kite-shell taskbar_autohide VALUE` (Settings):

    false     the bar is always there and windows end above it (the default)
    true      as Windows' "Automatically hide the taskbar": the bar slides
              away when the pointer leaves it and comes back when the
              pointer touches the bottom edge of the screen
    overlap   the bar stays until a window covers its place, then hides
              the same way (better than Windows for a laptop screen that
              is mostly used with maximised windows)

While it hides, windows have the whole screen. It stays up while one of its
pop-ups, Start, a menu, the keyboard (Super+T) or notification cards are
on screen: those call hold(reason, True) and hold(reason, False).

    autohide.mode()          "off", "always" or "overlap"
    autohide.room()          px that things floating over the bar's place
                             (pop-ups, Start, notification cards, the volume
                             pop-up) leave free at the bottom: the bar's
                             height while auto-hide is on, else 0 (the bar's
                             exclusive zone keeps them above it then)
    autohide.hold(reason, on)

The bar itself (kiteshell/panel.py) registers with set_handler().
"""
from . import shellconf

KEY = "taskbar_autohide"
HEIGHT = 40                 # the bar's height (panel.HEIGHT)
TRIGGER = 2                 # px of the bottom edge that bring the bar back
HIDE_DELAY_MS = 500         # the pointer gone this long: the bar slides away
SLIDE_MS = 150

_handler = None
_holds = set()


def parse_mode(value):
    value = str(value or "").strip().lower()
    if value in ("overlap", "windows", "intellihide", "dodge"):
        return "overlap"
    if value in shellconf.TRUE or value == "always":
        return "always"
    return "off"


def mode():
    return parse_mode(shellconf.values().get(KEY))


def room():
    return HEIGHT if mode() != "off" else 0


def hold(reason, on):
    """Keep the bar up for REASON (any string) while ON."""
    if on:
        _holds.add(reason)
    else:
        _holds.discard(reason)
    if _handler is not None:
        try:
            _handler()
        except Exception as e:
            print("kiteshell.autohide: %s" % e)


def held():
    return set(_holds)


def set_handler(callback):
    global _handler
    _handler = callback


def should_show(mode_, pointer, holds, covered):
    """Whether the bar is up: always without auto-hide; with it while the
    pointer is on it or something holds it; in "overlap" mode also while no
    window covers its place."""
    if mode_ == "off":
        return True
    if pointer or holds:
        return True
    if mode_ == "overlap":
        return not covered
    return False


def covers(view, output, height=HEIGHT):
    """Whether VIEW (window-rules/list-views) covers the bar's place on
    OUTPUT (list-outputs): a mapped app window, not minimised, on the
    desktop OUTPUT shows, reaching into its bottom HEIGHT px."""
    if view.get("role") != "toplevel" or not view.get("mapped", True) or view.get("minimized"):
        return False
    if view.get("output-id") != output.get("id"):
        return False
    geo = view.get("geometry") or {}
    out = output.get("geometry") or {}
    width, screen = out.get("width", 0), out.get("height", 0)
    x, y = geo.get("x", 0), geo.get("y", 0)
    w, h = geo.get("width", 0), geo.get("height", 0)
    if w <= 0 or h <= 0 or width <= 0 or screen <= 0:
        return False
    # list-views gives places relative to the desktop on screen: a window
    # on another desktop is a screen width or more to the side.
    if x + w <= 0 or x >= width:
        return False
    return y + h > screen - height and y < screen
