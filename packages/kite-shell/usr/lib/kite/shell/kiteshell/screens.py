"""The main screen: the one with the taskbar, Start, notifications, the
volume pop-up and the desktop icons (Windows' "Make this my main display").

The choice is the compositor output's name (HDMI-A-1, eDP-1), saved by
Settings > Display with `kite-shell-config set kite-shell main_output NAME`
in ~/.config/kite/shell.ini (kite-shell-config keeps the `kite-shell`
section out of the file Wayfire reads). Without a choice, or when the chosen
screen is not connected or switched off, the main screen is the first one
the compositor lists.

    screens.main_monitor()          the Gdk.Monitor to use (None: no screen)
    screens.watch(callback)         CALLBACK() when the main screen may have
                                    changed (choice, screens added or taken
                                    away, a screen moved)

GTK on Wayland does not tell a monitor's connector name, so the compositor's
output list (`window-rules/list-outputs`) is matched to the GDK monitors by
their position in the layout.

Costs while idle: one Gio file monitor on shell.ini (inotify) and the
display's monitor signals; the compositor is asked only when something
changed and a part asks again (the answer is kept until then).
"""
import os

SECTION = "kite-shell"
KEY = "main_output"


def choices_path():
    home = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(home, "kite", "shell.ini")


def chosen_name(path=None):
    """The saved main screen's output name, or None. shell.ini is
    kite-shell-config's file: '[section]' and 'key = value' lines."""
    section = None
    try:
        with open(path or choices_path(), encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if line.startswith("[") and line.endswith("]"):
                    section = line[1:-1].strip()
                elif section == SECTION and "=" in line and not line.startswith("#"):
                    key, value = line.split("=", 1)
                    if key.strip() == KEY:
                        return value.strip() or None
    except (OSError, UnicodeDecodeError):
        pass
    return None


def main_position(outputs, name):
    """(x, y) of the main screen in the compositor's layout, from
    OUTPUTS (window-rules/list-outputs: [{"name", "geometry": {"x", "y",
    ...}}]): the one named NAME, else the first. None with no outputs."""
    found = [o for o in outputs or [] if isinstance(o, dict) and isinstance(o.get("geometry"), dict)]
    if not found:
        return None
    pick = next((o for o in found if name and o.get("name") == name), found[0])
    geo = pick["geometry"]
    return int(geo.get("x", 0)), int(geo.get("y", 0))


def pick_index(positions, wanted):
    """The index in POSITIONS ([(x, y)] of the GDK monitors) of the one at
    WANTED, else 0 (the first). -1 when there is no monitor."""
    if not positions:
        return -1
    if wanted is not None:
        for i, pos in enumerate(positions):
            if tuple(pos) == tuple(wanted):
                return i
    return 0


# ---------------------------------------------------------------- GTK

_state = None


class _State:
    def __init__(self):
        from gi.repository import Gdk, Gio, GLib
        self.callbacks = []
        self.cached = None           # the Gdk.Monitor worked out last
        self.valid = False
        self.display = Gdk.Display.get_default()
        self.geometry_handlers = {}
        self.file_monitor = None
        try:
            self.file_monitor = Gio.File.new_for_path(choices_path()).monitor_file(Gio.FileMonitorFlags.NONE, None)
            self.file_monitor.set_rate_limit(200)
            self.file_monitor.connect("changed", self.on_file)
        except GLib.Error as e:
            print("kiteshell.screens: %s" % e.message)
        self.name = chosen_name()
        if self.display is not None:
            self.display.connect("monitor-added", self.on_added)
            self.display.connect("monitor-removed", self.on_removed)
            for i in range(self.display.get_n_monitors()):
                self.follow_geometry(self.display.get_monitor(i))

    def follow_geometry(self, monitor):
        if monitor is not None and monitor not in self.geometry_handlers:
            self.geometry_handlers[monitor] = monitor.connect("notify::geometry", lambda *_a: self.changed())

    def on_added(self, _display, monitor):
        self.follow_geometry(monitor)
        self.changed()

    def on_removed(self, _display, monitor):
        handler = self.geometry_handlers.pop(monitor, None)
        if handler:
            try:
                monitor.disconnect(handler)
            except TypeError:
                pass
        if self.cached == monitor:
            self.cached = None
        self.changed()

    def on_file(self, _monitor, _file, _other, event):
        from gi.repository import Gio
        if event not in (Gio.FileMonitorEvent.CHANGES_DONE_HINT, Gio.FileMonitorEvent.CREATED,
                         Gio.FileMonitorEvent.DELETED, Gio.FileMonitorEvent.MOVED_IN,
                         Gio.FileMonitorEvent.RENAMED):
            return
        name = chosen_name()
        if name != self.name:
            self.name = name
            self.changed()

    def changed(self):
        from gi.repository import GLib
        before = self.cached if self.valid else None
        self.valid = False
        # After the compositor has settled (a screen added is listed by GDK
        # and the compositor at slightly different moments).
        GLib.idle_add(self.tell, before)

    def tell(self, before):
        if self.main() is before and before is not None:
            return False
        for callback in list(self.callbacks):
            try:
                callback()
            except Exception as e:                   # one part must not stop the others
                print("kiteshell.screens: %s" % e)
        return False

    def main(self):
        if self.valid:
            return self.cached
        display = self.display
        count = display.get_n_monitors() if display is not None else 0
        if not count:
            self.cached, self.valid = None, True
            return None
        monitors = [display.get_monitor(i) for i in range(count)]
        positions = []
        for m in monitors:
            geo = m.get_geometry()
            positions.append((geo.x, geo.y))
        wanted = None
        if count > 1:
            from . import wf
            try:
                outputs = wf.call("window-rules/list-outputs")
            except wf.Error:
                outputs = []
            wanted = main_position(outputs if isinstance(outputs, list) else [], self.name)
        self.cached = monitors[pick_index(positions, wanted)]
        self.valid = True
        return self.cached


def state():
    global _state
    if _state is None:
        _state = _State()
    return _state


def main_monitor(display=None):
    """The Gdk.Monitor of the main screen, or None while there is none."""
    return state().main()


def watch(callback):
    """Call CALLBACK() (no arguments) when the main screen may have changed."""
    state().callbacks.append(callback)


def unwatch(callback):
    if _state is not None and callback in _state.callbacks:
        _state.callbacks.remove(callback)
