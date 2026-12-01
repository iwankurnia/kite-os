"""Three-finger touchpad swipes for the Wayland session.

kite-gestures.service (kite-desktop, root: it reads the touchpad through
libinput) hands each swipe to the session over D-Bus: the action "swipe" of
org.kiteos.Switcher at /org/kiteos/Switcher, with one of
    up, down                         Task view on, Task view off
    h-begin, h-next, h-prev, h-end, h-cancel   a sideways swipe, step by step
In the X11 session kite-switcher answers. Here the shell does, and passes
them to the compositor:

    up / down     scale (Task view) on / off. Whether it is on is heard from
                  the compositor's events, so a swipe down while it is off
                  does nothing, and closing it with a click is noticed.
    sideways      the compositor's Alt+Tab card (kite-switcher) opens on the
                  first step, each step moves its frame, lifting the fingers
                  goes there, a cancelled swipe closes it. Without that
                  plug-in: when the fingers lift, the window that many steps
                  back in "last used" order gets the focus (one flick right:
                  the previous window, as a quick Alt+Tab does).

Costs nothing while idle: one D-Bus name on the shell's own connection and
one open socket to the compositor that is silent until a plug-in starts or
stops.
"""
from gi.repository import Gio, GLib

from . import wf

BUS_NAME = "org.kiteos.Switcher"
# A sideways swipe, step by step, as the Alt+Tab card's own calls.
SWITCHER = {"h-begin": "kite-switcher/next", "h-next": "kite-switcher/next", "h-prev": "kite-switcher/prev",
            "h-end": "kite-switcher/commit", "h-cancel": "kite-switcher/cancel"}
PATH = "/org/kiteos/Switcher"


def pick(order, steps):
    """Which window a sideways swipe of STEPS (right positive) ends on, given
    the windows' ids in last-used order (current first). None = stay."""
    if not order or steps == 0:
        return None
    return order[steps % len(order)]


class Gestures:
    def __init__(self):
        self.scale_on = False
        self.steps = 0
        self.switcher = None                # kite-switcher there? asked on the first swipe
        self.watch = wf.Watch(self.on_event, ["plugin-activation-state-changed"])

    def has_switcher(self):
        if self.switcher is None:
            self.switcher = "kite-switcher/next" in wf.methods()
        return self.switcher

    def on_event(self, event):
        if event.get("event") == "plugin-activation-state-changed" and event.get("plugin") == "scale":
            self.scale_on = bool(event.get("state"))

    def swipe(self, kind):
        try:
            if kind == "up" and not self.scale_on:
                wf.call("scale/toggle")
            elif kind == "down" and self.scale_on:
                wf.call("scale/toggle")
            elif kind.startswith("h-") and self.has_switcher():
                wf.call(SWITCHER[kind])
            elif kind == "h-begin":
                self.steps = 0
            elif kind == "h-next":
                self.steps += 1
            elif kind == "h-prev":
                self.steps -= 1
            elif kind == "h-cancel":
                self.steps = 0
            elif kind == "h-end":
                steps, self.steps = self.steps, 0
                target = pick([v["id"] for v in wf.views()], steps)
                if target is not None:
                    wf.call("window-rules/focus-view", {"id": target})
        except wf.Error as e:
            self.switcher = None                # ask again next time (a plug-in may have gone)
            print("kiteshell.gestures: %s" % e)


_state = None


def start(app):
    """Answer org.kiteos.Switcher on the shell's session-bus connection."""
    global _state
    _state = Gestures()
    group = Gio.SimpleActionGroup()
    action = Gio.SimpleAction.new("swipe", GLib.VariantType.new("s"))
    action.connect("activate", lambda _a, param: _state.swipe(param.get_string()))
    group.add_action(action)
    bus = app.get_dbus_connection() or Gio.bus_get_sync(Gio.BusType.SESSION, None)
    bus.export_action_group(PATH, group)
    _state.group = group
    Gio.bus_own_name_on_connection(bus, BUS_NAME, Gio.BusNameOwnerFlags.NONE, None, None)
    return _state


if __name__ == "__main__":
    import sys
    from gi.repository import Gtk
    test = Gtk.Application(application_id="org.kiteos.Shell.GesturesTest")
    test.connect("activate", lambda a: (a.hold(), start(a)))
    sys.exit(test.run(sys.argv))
