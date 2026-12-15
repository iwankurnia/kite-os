"""Where a phone app's window opens: at the right edge of the screen, like a
side card (owner, 2026-12-16: "always open new app stream window on the right
side of the screen like a side card"), GAP points from the edge and in the
middle of the free height. The size is the window's own. Only a window that
opens is put there; after that it goes where it is dragged.

Wayfire puts every new window in the middle (its place plug-in), and a
Wayland window cannot choose its own place, so it is moved over the
compositor's IPC as soon as it is there: on its "view-mapped" event (first()),
while its opening fade has hardly begun, so no jump shows. Battery: one
connection while a window is awaited, closed once it is there; no timer.
"""
import sys

SHELL_LIB = "/usr/lib/kite/shell"
GAP = 8                 # points to the screen's edge, as the shell's own cards


def compositor():
    """The shell's module for the compositor's IPC (ImportError without it)."""
    if SHELL_LIB not in sys.path:
        sys.path.insert(0, SHELL_LIB)
    from kiteshell import wf
    return wf


def spot(width, height, room, card=None):
    """Where a WIDTH x HEIGHT window goes in ROOM, the work area (a dict with
    x, y, width, height): (x, y). With CARD, the width of the window that
    comes after it, it is centred where that one will be (the launch icon).
    Too large a window starts at the room's left or top, so its title bar
    shows."""
    across = max(width, card or 0)
    x = room["x"] + room["width"] - GAP - across
    x = max(x, room["x"]) + (across - width) // 2
    y = room["y"] + max(0, (room["height"] - height) // 2)
    return x, y


def put(wf, view, card=None):
    """Move VIEW (as the IPC describes it) to its place; False when the
    compositor does not say enough to know where that is."""
    box = view.get("geometry")
    out = next((o for o in wf.call("window-rules/list-outputs") if o.get("id") == view.get("output-id")), None)
    room = (out or {}).get("workarea")
    if not box or not room or not room.get("width"):
        return False
    x, y = spot(box["width"], box["height"], room, card)
    wf.call("window-rules/configure-view", {"id": view["id"], "geometry": dict(box, x=x, y=y)})
    return True


def first(wf, wanted, found):
    """FOUND(view) once, when the first window for which WANTED(view) is true
    opens. Returns the watch, to close() when it is no longer awaited."""
    def event(ev):
        view = ev.get("view") or {}
        if ev.get("event") == "view-mapped" and wanted(view):
            watch.close()
            found(view)
    watch = wf.Watch(event, ["view-mapped"])
    return watch
