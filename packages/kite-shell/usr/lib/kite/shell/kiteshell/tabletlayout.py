"""Tablet layout: the shell's look for a computer used as a tablet (owner,
2026-12-13: "learn from android tablet").

    desktop layout   the taskbar along the bottom with the tray, quick
                     settings and the clock at its right end (Windows 11)
    tablet layout    a status bar along the top (kiteshell/statusbar.py):
                     notification icons on the left, the date and time in the
                     middle, the tray and the status icons on the right; a
                     swipe down (or a tap) on its left or middle opens the
                     notification shade, on its right Quick settings, both
                     full screen (kiteshell/popup.py, shade mode); new
                     notifications drop in at the top centre
                     (kiteshell/notify.py); the taskbar keeps Start, Task view
                     and the apps

When: as the on-screen keyboard's Automatic (owner: "tablet mode and quick
setting like keyboard"). Tablet mode (kiteshell/tablet.py: the kernel's
tablet-mode switch, or a tablet-like chassis with no keyboard) switches it on
and off by itself; the Tablet layout tile in Quick settings switches it by
hand, and that choice holds until tablet mode next changes, when Automatic
takes over again. Nothing is saved: a new session starts on Automatic.

    from kiteshell import tabletlayout
    tabletlayout.active()            the tablet layout is in force
    tabletlayout.listeners           callables run (no arguments) when it changes
    tabletlayout.set_auto(on)        tablet.py: tablet mode came or went
    tabletlayout.toggle()            the tile

Costs nothing: no timer, no watch of its own; it is told.
"""

TITLE = "Tablet layout"
TOOLTIP = "Status bar along the top, notifications and quick settings full screen"
ICON = "input-tablet-symbolic"

_auto = False           # tablet mode
_override = None        # the tile, tapped: True, False or None (follow tablet mode)
listeners = []


def wanted(auto, override):
    """In force or not: the tile's choice while there is one, else tablet mode."""
    return bool(auto) if override is None else bool(override)


def active():
    return wanted(_auto, _override)


def _changed(before):
    if active() == before:
        return
    for fn in list(listeners):
        try:
            fn()
        except Exception as e:                  # one listener must not stop the rest
            print("kiteshell.tabletlayout: %s: %s" % (type(e).__name__, e), flush=True)


def set_auto(on):
    """Tablet mode came (ON) or went: Automatic takes over again."""
    global _auto, _override
    on = bool(on)
    before = active()
    if on != _auto:
        _override = None
    _auto = on
    _changed(before)


def set_override(value):
    """The tile's choice: True, False, or None to follow tablet mode."""
    global _override
    before = active()
    _override = None if value is None else bool(value)
    _changed(before)


def toggle():
    """The tile: the other layout than the one in force, until tablet mode
    next changes. Tapped back to what tablet mode says, it follows it again."""
    want = not active()
    set_override(None if want == bool(_auto) else want)


def reset():
    """Back to the start (tests)."""
    global _auto, _override
    _auto = False
    _override = None
    del listeners[:]
