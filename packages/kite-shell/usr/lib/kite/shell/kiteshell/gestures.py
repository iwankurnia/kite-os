"""Three-finger touchpad swipes for the Wayland session.

kite-gestures.service (kite-desktop, root: it reads the touchpad through
libinput) hands each swipe to the session over D-Bus: the action "swipe" of
org.kiteos.Switcher at /org/kiteos/Switcher, with one of
    up, down                         Task view on, Task view off
    h-begin, h-next, h-prev, h-end, h-cancel   a sideways swipe, step by step
In the X11 session kite-switcher answers. Here the shell does, and passes
them to the compositor:

    up / down     Task view follows the fingers by itself (owner,
                  2026-12-22: as GNOME): the compositor's kite-overview reads
                  the touchpad's swipes, so while it is in the plug-in list
                  these two are left to it. Without it: the shell's
                  `task-view` action, or the compositor's scale alone. A
                  swipe down while it is off does nothing, nor a swipe up
                  while it is on; for scale alone, whether it is on is heard
                  from the compositor's events, so closing it with a click is
                  noticed.
    sideways      the compositor's Alt+Tab card (kite-switcher) opens on the
                  first step (kite-gestures sends that step right after
                  h-begin, so h-begin itself does nothing: one short swipe
                  right lands on the previous window, one short swipe left on
                  the oldest, as in 1.x), each further step moves its frame,
                  lifting the fingers goes there, a cancelled swipe closes it. Without that
                  plug-in: when the fingers lift, the window that many steps
                  back in "last used" order gets the focus (one flick right:
                  the previous window, as a quick Alt+Tab does).

Sideways swipes now change the desktop (owner, 2026-12-07): Wayfire's vswipe
plug-in (three fingers, sideways only, [vswipe] in wayfire.ini) follows the
fingers itself, so while it is in the compositor's plug-in list the h-*
steps are left to it. Without it (an older config) the first step of a
sideways swipe is a desktop step here (left: the next desktop, as the
content follows the fingers); the Alt+Tab card path above is then no longer
used, but kept for its tests and the X11 session's switcher.

Touch screen edge swipes (kite-edge, compositor/kite-wayfire): the shell
watches kite-edge/watch and gets {"event": "edge-swipe", "edge", "phase",
"distance", "speed"}:

    bottom, begin       a hidden taskbar comes up (auto-hide, owner 2026-12-10);
                        with the taskbar up, Task view opens under the finger
                        and follows it (not closed: a swipe only opens). From
                        then on the compositor's plug-ins talk to each other
    right, begin/move   the notification centre and calendar slide in from
                        the right with the finger (kiteshell/clock.py's
                        Calendar, popup.Popup's drag_* methods)
    right, end          it opens all the way or goes back, by how far and
                        how fast the finger went; cancel: it goes back
    top, begin          the tablet layout's status bar comes in over a
                        full-screen app (statusbar.reveal), as on Android; a
                        second swipe down, on the bar, opens a shade. kite-edge
                        reports the top edge only while the shell asks for it
                        (kite-edge/top, on while the tablet layout is in force
                        and the bar is not already showing) and only over a
                        full-screen window, so title bars keep their touch
    left                Back, Android style: the floating Back indicator
                        (kiteshell/backbubble.py) follows the finger on
                        begin/move and leaves on end/cancel; the
                        compositor alone decides Back and sends XF86Back
                        on a committed lift

Costs nothing while idle: one D-Bus name on the shell's own connection and
two open sockets to the compositor that are silent until a plug-in starts or
stops, or a finger swipes in from an edge. The Back indicator's surface is
made on the first left-edge swipe and unmapped between swipes.
"""
import configparser
import os

from gi.repository import Gio, GLib

from . import wf

BUS_NAME = "org.kiteos.Switcher"
# A sideways swipe, step by step, as the Alt+Tab card's own calls. h-begin
# has none: the first h-next / h-prev opens the card (A3-2: opening on
# h-begin as well put the frame one window too far).
SWITCHER = {"h-begin": None, "h-next": "kite-switcher/next", "h-prev": "kite-switcher/prev",
            "h-end": "kite-switcher/commit", "h-cancel": "kite-switcher/cancel"}


def switcher_calls(kinds, steps_seen=False):
    """The compositor calls for a run of swipe events KINDS (for tests): a
    swipe that ends or is cancelled before any step calls nothing."""
    calls = []
    for kind in kinds:
        if kind == "h-begin":
            steps_seen = False
            continue
        if kind in ("h-next", "h-prev"):
            steps_seen = True
        elif not steps_seen:
            continue
        if SWITCHER.get(kind):
            calls.append(SWITCHER[kind])
    return calls
PATH = "/org/kiteos/Switcher"


def pick(order, steps):
    """Which window a sideways swipe of STEPS (right positive) ends on, given
    the windows' ids in last-used order (current first). None = stay."""
    if not order or steps == 0:
        return None
    return order[steps % len(order)]


def compositor_plugins(path=None):
    """The plug-ins in the compositor's config (the one kite-shell-config
    builds), as a set; empty when it cannot be read."""
    if path is None:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
        path = os.path.join(base, "kite", "wayfire.ini")
    parser = configparser.ConfigParser(interpolation=None, strict=False, comment_prefixes=("#",),
                                       inline_comment_prefixes=None)
    try:
        with open(path, encoding="utf-8") as f:
            parser.read_file(f)
        return set(parser.get("core", "plugins", fallback="").split())
    except (OSError, configparser.Error, UnicodeError):
        return set()


def desktop_step(kind):
    """The desktop step for a sideways swipe without vswipe: the first
    h-next (the fingers moved left: the next desktop) or h-prev; 0 else."""
    return {"h-next": 1, "h-prev": -1}.get(kind, 0)


EDGE_METHOD = "kite-edge/watch"
TOP_METHOD = "kite-edge/top"


class Edges:
    """kite-edge's touch screen edge swipes (see the top)."""

    def __init__(self, app, gestures):
        self.app = app
        self.gestures = gestures
        self.watch = None
        self.top_sent = None
        methods = wf.methods()
        if EDGE_METHOD in methods:
            self.watch = wf.Watch(self.on_event, method=EDGE_METHOD)
        self.has_top = TOP_METHOD in methods
        from . import tabletlayout
        tabletlayout.listeners.append(self.follow_layout)
        self.follow_layout()

    def statusbar(self):
        panel = getattr(self.app, "parts", {}).get("panel")
        return getattr(panel, "statusbar", None)

    def follow_layout(self):
        """The top edge is wanted while the tablet layout is in force and its
        status bar is not already showing over a full-screen app."""
        from . import tabletlayout
        bar = self.statusbar()
        self.set_top(tabletlayout.active() and not (bar is not None and bar.revealed()))

    def set_top(self, on):
        on = bool(on)
        if not self.has_top or self.watch is None or on == self.top_sent:
            return
        try:
            wf.call(TOP_METHOD, {"on": on})
            self.top_sent = on
        except wf.Error as e:
            print("kiteshell.gestures: top edge: %s" % e)

    def calendar(self):
        try:
            from . import clock
            return clock.calendar(self.app)
        except Exception as e:
            print("kiteshell.gestures: calendar: %s" % e)
            return None

    def back_bubble(self):
        try:
            from . import backbubble
            return backbubble.get()
        except Exception as e:
            print("kiteshell.gestures: Back indicator: %s" % e)
            return None

    def on_event(self, event):
        if not isinstance(event, dict) or event.get("event") != "edge-swipe":
            return
        edge, phase = event.get("edge"), event.get("phase")
        distance = float(event.get("distance") or 0)
        speed = float(event.get("speed") or 0)
        if edge == "bottom" and phase == "begin":
            from . import autohide
            if autohide.reveal_by_touch():
                return                  # a hidden taskbar came up: this swipe is used up
            if not self.gestures.task_view(True, follow=True) and not self.gestures.scale_on:
                wf.call("scale/toggle")
        elif edge == "right":
            cal = self.calendar()
            if cal is None:
                return
            if phase == "begin":
                cal.drag_begin(distance)
            elif phase == "move":
                cal.drag_to(distance)
            elif phase == "end":
                cal.drag_end(distance, speed)
            elif phase == "cancel":
                cal.drag_end(0, -1.0)
        elif edge == "top" and phase == "begin":
            bar = self.statusbar()
            if bar is not None:
                bar.reveal()
        elif edge == "left":
            bubble = self.back_bubble()     # only draws: Back is the compositor's
            if bubble is not None:
                try:
                    bubble.on_event(event)
                except Exception as e:      # never let drawing stop the gestures
                    print("kiteshell.gestures: Back indicator: %s" % e)


class Gestures:
    def __init__(self, app=None):
        self.app = app
        self.scale_on = False
        self.steps = 0
        self.stepped = False                # a sideways swipe has opened the card
        self.switcher = None                # kite-switcher there? asked on the first swipe
        self.vswipe = None                  # vswipe in the compositor? read on the first swipe
        self.overview = None                # kite-overview? the same
        self.desk_stepped = False           # this sideways swipe has made its desktop step
        self.watch = wf.Watch(self.on_event, ["plugin-activation-state-changed"])

    def has_switcher(self):
        if self.switcher is None:
            self.switcher = "kite-switcher/next" in wf.methods()
        return self.switcher

    def on_event(self, event):
        if event.get("event") == "plugin-activation-state-changed" and event.get("plugin") == "scale":
            self.scale_on = bool(event.get("state"))

    def task_view(self, on, follow=False):
        """Task view on or off. True when the shell's own Task view did it.
        FOLLOW: a finger from the screen's edge takes it along."""
        app = self.app
        view = (getattr(app, "parts", None) or {}).get("taskview") if app is not None else None
        if view is None or app.lookup_action("task-view") is None:
            return False
        if bool(getattr(view, "open", False)) != on:
            if follow and hasattr(view, "start_open"):
                view.start_open(follow=True)
            else:
                app.activate_action("task-view", None)
        return True

    def has_overview(self):
        """The compositor's own Task view follows three fingers up and down."""
        if self.overview is None:
            self.overview = "kite-overview" in compositor_plugins()
        return self.overview

    def has_vswipe(self):
        if self.vswipe is None:
            self.vswipe = "vswipe" in compositor_plugins()
        return self.vswipe

    def desktop_swipe(self, kind):
        """A sideways swipe changes the desktop (True: handled here). With
        vswipe the compositor does it all; without, one step per swipe."""
        if self.has_vswipe():
            return True
        if kind == "h-begin":
            self.desk_stepped = False
        elif desktop_step(kind) and not self.desk_stepped:
            self.desk_stepped = True
            app = self.app
            name = "desktop-right" if desktop_step(kind) > 0 else "desktop-left"
            if app is not None and app.lookup_action(name) is not None:
                app.activate_action(name, None)
            else:
                from . import desktops
                desktops.get().step(desktop_step(kind))
        return True

    def swipe(self, kind):
        try:
            if kind in ("up", "down") and (self.has_overview() or self.task_view(kind == "up")):
                pass
            elif kind.startswith("h-") and self.desktop_swipe(kind):
                pass
            elif kind == "up" and not self.scale_on:
                wf.call("scale/toggle")
            elif kind == "down" and self.scale_on:
                wf.call("scale/toggle")
            elif kind.startswith("h-") and self.has_switcher():
                if kind == "h-begin":
                    self.stepped = False
                elif kind in ("h-next", "h-prev"):
                    self.stepped = True
                    wf.call(SWITCHER[kind])
                elif self.stepped and SWITCHER.get(kind):
                    self.stepped = False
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
    _state = Gestures(app)
    try:
        _state.edges = Edges(app, _state)
    except Exception as e:                   # the edge swipes are extra: never stop the gestures
        print("kiteshell.gestures: edge swipes: %s" % e)
        _state.edges = None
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


def top_edge_changed():
    """kiteshell.statusbar: it came in over a full-screen app or went back;
    the top edge is asked for again (or not) to match."""
    edges = getattr(_state, "edges", None) if _state is not None else None
    if edges is not None:
        edges.follow_layout()
