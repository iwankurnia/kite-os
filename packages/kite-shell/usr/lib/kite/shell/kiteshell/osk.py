"""The on-screen keyboard's switch (part of kite-shell): the Keyboard tile in
quick settings, and the program `kite-osk` that shows the keyboard.

The choice is one key of ~/.config/kite/shell.ini, section [kite-shell]:

    osk    true | false          (missing: off)

written with `kite-shell-config set kite-shell osk true`. Wayfire's
`input-method-v1` plug-in (what tells the keyboard that a text field has the
focus) is in the compositor's plug-in list whenever kite-osk is installed,
not only while the choice is on: programs bind the text-input interface when
they start, so one started before the plug-in was loaded would never show the
keyboard (kite-shell-config's osk_plugin says more). It does nothing until
kite-osk binds the input method.

While the choice is on, this module keeps `kite-osk` running (restarting it
if it dies, at most three times a minute); when it is off, or the shell
ends, `kite-osk` is stopped. While it is off there is no keyboard process, no
timer and no animation; only the idle plug-in above stays loaded.

Tablet mode (kiteshell/tablet.py) calls `set_condition("tablet", True/False)`.
While "tablet" is True the keyboard is on whatever the tile says (nothing has
to be switched on by hand once the keyboard is detached), and the tile shows
it on. Clicking the tile in tablet mode switches the keyboard off (and on
again) until tablet mode ends: that choice is kept for the session only. In
laptop mode the tile works as it always did. Any other named condition is
still an extra "and": the keyboard runs only while the tile is on AND every
such condition is true.

    kite-shell-action osk-toggle        (the shell's action) switch it
    python3 -m kiteshell.osk status     on | off

Costs while idle: the shell's shared file monitor on shell.ini (already
there); one child process while on (about 35 MB of memory for Python and
GTK, no wake-ups: it sleeps in poll until the compositor sends a focus
change).
"""
import os
import sys
import time

KEY = "osk"
PROGRAM = os.environ.get("KITE_OSK_BIN", "/usr/lib/kite/shell/kite-osk")
SHELL_CONFIG = os.environ.get("KITE_SHELL_CONFIG_BIN", "kite-shell-config")
TITLE = "Keyboard"
TOOLTIP = "On-screen keyboard"
ICON = "input-keyboard-symbolic"
MAX_RESTARTS, WINDOW_S = 3, 60.0


# ------------------------------------------------------------ pure logic --
def chosen(values):
    """Whether the tile is on, from the shell.ini section VALUES."""
    return str((values or {}).get(KEY, "")).strip().lower() in ("true", "1", "yes", "on")


_conditions = {}
_dismissed = False          # tablet mode, and the tile was clicked off in it


def set_condition(name, ok):
    """The hook (see the module text). Returns the new state of wanted().
    A new "tablet" True forgets an earlier switch-off in tablet mode; a change
    reaches the keyboard process at once."""
    global _dismissed
    if name == "tablet":
        _dismissed = False
    _conditions[name] = bool(ok)
    if _runner is not None:
        _runner.apply()
    for fn in list(listeners):
        fn()
    return wanted()


listeners = []              # called when a condition changes (the quick settings tile)


def tablet():
    return bool(_conditions.get("tablet"))


def wanted(values=None, conditions=None, dismissed=None):
    """Whether kite-osk should be running."""
    if values is None:
        from . import shellconf
        values = shellconf.values()
    conds = _conditions if conditions is None else conditions
    off = _dismissed if dismissed is None else dismissed
    others = all(v for k, v in conds.items() if k != "tablet")
    if conds.get("tablet"):
        return (not off) and others
    return chosen(values) and others


def next_value(command, now_on):
    """The value to write for COMMAND (on, off, toggle), or None."""
    if command == "toggle":
        return "false" if now_on else "true"
    if command in ("on", "off"):
        return "true" if command == "on" else "false"
    return None


class Backoff:
    """At most MAX_RESTARTS starts inside WINDOW_S seconds: a keyboard that
    cannot start does not spin."""

    def __init__(self, limit=MAX_RESTARTS, window=WINDOW_S):
        self.limit, self.window, self.times = limit, window, []

    def allow(self, now):
        self.times = [t for t in self.times if now - t < self.window]
        if len(self.times) >= self.limit:
            return False
        self.times.append(now)
        return True


# ------------------------------------------------------------ the process --
class Runner:
    def __init__(self):
        self.proc = None
        self.backoff = Backoff()
        self.stopping = False

    def running(self):
        return self.proc is not None

    def start(self):
        if self.proc is not None:
            return True
        if not os.access(PROGRAM, os.X_OK):
            print("kiteshell.osk: %s is not installed" % PROGRAM, flush=True)
            return False
        if not self.backoff.allow(time.monotonic()):
            print("kiteshell.osk: kite-osk keeps ending, left off until the tile is switched again", flush=True)
            return False
        from gi.repository import Gio, GLib
        try:
            self.proc = Gio.Subprocess.new([PROGRAM], Gio.SubprocessFlags.NONE)
        except GLib.Error as e:
            print("kiteshell.osk: %s" % e.message, flush=True)
            return False
        self.stopping = False
        proc = self.proc
        proc.wait_async(None, lambda p, r: self.on_exit(p, r))
        return True

    def on_exit(self, proc, result):
        try:
            proc.wait_finish(result)
        except Exception:
            pass
        if proc is not self.proc:
            return
        self.proc = None
        if _app is not None:
            follow(_app, oskmodel_line("hidden"))     # a keyboard that ended mid-slide must not leave the bar lifted
        if not self.stopping and wanted():
            self.start()                       # it died: once more (Backoff limits it)

    def ask_hide(self):
        """The taskbar's Hide button: SIGUSR1 to kite-osk, which slides away as the
        old on-board chevron did. False when it is not running."""
        if self.proc is None:
            return False
        import signal
        try:
            self.proc.send_signal(int(signal.SIGUSR1))
            return True
        except Exception:
            return False

    def stop(self):
        self.stopping = True
        proc, self.proc = self.proc, None
        if proc is not None:
            import signal
            try:
                proc.send_signal(int(signal.SIGTERM))
            except Exception:
                pass

    def apply(self):
        if wanted():
            self.start()
        else:
            self.stop()


_runner = None
_app = None


def switch(command="toggle", done=None):
    """Set the tile (kite-shell-config set kite-shell osk ...) without
    blocking the shell; DONE(bool on) afterwards. False for a bad command."""
    global _dismissed
    from . import shellconf
    value = next_value(command, wanted())          # what is on screen now, tablet mode included
    if value is None:
        return False
    if tablet():
        _dismissed = value == "false"              # this session's tablet mode only
        if _runner is not None:
            _runner.apply()
        for fn in list(listeners):
            fn()
        if done is not None:
            done(value == "true")
        return True                                # tablet mode: the saved tile is left as it was
    from gi.repository import Gio, GLib
    try:
        proc = Gio.Subprocess.new([SHELL_CONFIG, "set", "kite-shell", KEY, value],
                                  Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE)
    except GLib.Error as e:
        print("kiteshell.osk: %s" % e.message, flush=True)
        return False
    proc.wait_async(None, lambda *_a: done(value == "true") if done is not None else None)
    return True


def is_on():
    return wanted()


def start(app):
    """The shell's actions `osk` (a string: on, off, toggle) and `osk-toggle`;
    and the process while the choice is on."""
    global _runner, _app
    from gi.repository import Gio, GLib
    from . import shellconf
    _app = app
    _runner = Runner()

    def on_keys(keys):
        if KEY in keys:
            _runner.backoff = Backoff()        # a new switch gets a fresh start
            _runner.apply()
    shellconf.watch(on_keys)
    action = Gio.SimpleAction.new("osk", GLib.VariantType.new("s"))
    action.connect("activate", lambda _a, p: switch(p.get_string() if p is not None else "toggle"))
    app.add_action(action)
    plain = Gio.SimpleAction.new("osk-toggle", None)
    plain.connect("activate", lambda *_a: switch("toggle"))
    app.add_action(plain)
    _runner.apply()
    watch_order(app)
    return _runner


def watch_order(app):
    """When kite-osk says it is on screen (its state file, see oskmodel), the
    taskbar registers its space again so that it sits above the keyboard.
    One inotify watch; no timer while idle."""
    global _state_monitor
    from gi.repository import Gio, GLib
    from . import oskmodel
    path = oskmodel.state_path(os.environ)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if not os.path.exists(path):
            with open(path, "w", encoding="utf-8") as f:
                f.write(oskmodel.HIDDEN + "\n")
        _state_monitor = Gio.File.new_for_path(path).monitor_file(Gio.FileMonitorFlags.NONE, None)
    except (OSError, GLib.Error) as e:
        print("kiteshell.osk: no keyboard order watch (%s)" % e, flush=True)
        return

    def changed(_m, _f, _o, event):
        if event not in (Gio.FileMonitorEvent.CHANGES_DONE_HINT, Gio.FileMonitorEvent.CREATED):
            return
        try:
            with open(path, encoding="utf-8") as f:
                line = oskmodel.parse_line(f.read())
        except OSError:
            return
        follow(app, line)
    _state_monitor.connect("changed", changed)

    def first_look():
        """A shell that starts while the keyboard is already up (a shell restart) shows the button."""
        if _runner is not None and _runner.running():
            try:
                with open(path, encoding="utf-8") as f:
                    follow(app, oskmodel.parse_line(f.read()))
            except OSError:
                pass
        return GLib.SOURCE_REMOVE
    GLib.idle_add(first_look)


_state_monitor = None


def oskmodel_line(text):
    from . import oskmodel
    return oskmodel.parse_line(text)


def follow(app, line):
    """Tell the taskbar what the keyboard is doing (a Line, see oskmodel): it lifts with
    the keyboard and carries its space."""
    panel = app.parts.get("panel")
    if panel is not None and hasattr(panel, "follow_keyboard"):
        panel.follow_keyboard(line)


def hide_keyboard():
    """Hide the keyboard (the taskbar button's click)."""
    return _runner is not None and _runner.ask_hide()


def stop(_app):
    if _runner is not None:
        _runner.stop()


def main(argv):
    if len(argv) == 2 and argv[1] == "status":
        from . import shellconf
        print("on" if chosen(shellconf.read()) else "off")
        return 0
    print(__doc__.strip())
    return 0 if len(argv) == 2 and argv[1] in ("-h", "--help") else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
