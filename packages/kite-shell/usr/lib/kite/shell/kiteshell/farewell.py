"""Switching off and starting again without a gap (owner, 27 December 2026: "please check screen continuity ... from
desktop to shutdown/restart").

Filmed before: the desktop was cut off in one frame, then a second of one plain colour with "The system will power off
now!" on it, then the kite. Now the desktop fades into the start screen's picture (kiteshell/cover.py), which the
shutdown screen shows as well; kite-farewell.service keeps it on the console between the two.

It does not matter who asks: Start, the power button, a command, an update. logind says so before it does anything
(PrepareForShutdown) and waits for whoever holds a "delay": this module, until the screen is covered, WAIT ms at most
(logind itself waits five seconds at most). A delay is no block: nothing is refused because of it. The login page
(kite-greeter) uses the same class with a picture of its own (kitelock/leaving.py).

Battery: one connection that waits for a signal of logind's; nothing runs.
"""
import os
import sys

LOGIND, LOGIND_PATH, LOGIND_IFACE = "org.freedesktop.login1", "/org/freedesktop/login1", "org.freedesktop.login1.Manager"
WAIT = 900                      # ms: the longest the computer waits for the picture
LOOK = 15                       # ms between two looks whether it is there

_farewell = None


class Desktop:
    """How the desktop is covered: by the compositor's plug-in."""

    @staticmethod
    def show():
        from . import app as shell_app
        from . import cover
        shell_app.mark_ending()                 # what ends the shell now is no crash of its own
        return cover.farewell()

    @staticmethod
    def covered():
        from . import cover
        return cover.covered()

    @staticmethod
    def back():
        from . import cover
        cover.release(0, cover.FAREWELL_FADE)


class Farewell:
    """SCREEN: show() -> whether there is a picture to come, covered(), back()."""

    def __init__(self, bus, screen=Desktop):
        self.bus, self.screen, self.fds, self.stopped, self.asking = bus, screen, None, False, False
        self.handler = bus.signal_subscribe(LOGIND, LOGIND_IFACE, "PrepareForShutdown", LOGIND_PATH, None, 0, self.on_signal)
        self.take()

    def take(self):
        """Ask logind to wait for us before it switches off."""
        from gi.repository import Gio, GLib
        if self.fds is not None or self.asking:
            return
        self.asking = True
        self.bus.call_with_unix_fd_list(
            LOGIND, LOGIND_PATH, LOGIND_IFACE, "Inhibit",
            GLib.Variant("(ssss)", ("shutdown", "KiteOS", "The screen fades before the computer switches off", "delay")),
            GLib.VariantType.new("(h)"), Gio.DBusCallFlags.NONE, 5000, None, None, self.on_taken)

    def on_taken(self, bus, result):
        from gi.repository import GLib
        self.asking = False
        try:
            _value, fds = bus.call_with_unix_fd_list_finish(result)
        except GLib.Error as e:
            print("kiteshell.farewell: %s" % e.message, file=sys.stderr)
            return
        self.fds = fds
        if self.stopped:
            self.let_go()

    def let_go(self):
        """The computer may go on."""
        if self.fds is not None:
            for fd in self.fds.steal_fds():
                try:
                    os.close(fd)
                except OSError:
                    pass
            self.fds = None

    def on_signal(self, _bus, _sender, _path, _iface, _name, params):
        if params.unpack()[0]:
            self.begin()
        else:                                   # called off (shutdown -c): the desktop again
            self.screen.back()
            self.take()

    def begin(self):
        from gi.repository import GLib
        try:
            shown = self.screen.show()
        except Exception as e:                  # noqa: BLE001 - the computer switches off all the same
            print("kiteshell.farewell: %s" % e, file=sys.stderr)
            shown = False
        if not shown:
            self.let_go()
            return
        left = [WAIT // LOOK]

        def look():
            left[0] -= 1
            if left[0] <= 0 or self.screen.covered():
                self.let_go()
                return False
            return True
        GLib.timeout_add(LOOK, look)

    def stop(self):
        self.stopped = True
        self.bus.signal_unsubscribe(self.handler)
        self.let_go()


def start(_app):
    global _farewell
    from gi.repository import Gio, GLib

    def got(_source, result):
        global _farewell
        try:
            bus = Gio.bus_get_finish(result)
        except GLib.Error as e:
            print("kiteshell.farewell: %s" % e.message, file=sys.stderr)
            return
        if _farewell is None:
            _farewell = Farewell(bus)
    Gio.bus_get(Gio.BusType.SYSTEM, None, got)


def stop(_app=None):
    global _farewell
    if _farewell is not None:
        _farewell.stop()
        _farewell = None
