"""The built-in screen with the lid closed and another screen in use. Part of
kite-shell.

logind leaves a laptop awake when its lid is closed while another screen is
attached (HandleLidSwitchDocked=ignore), but the closed built-in screen would
stay part of the desktop: windows, Start and the taskbar could land on a
screen nobody sees. In 1.x xfsettingsd switched it off; here:

* lid closed, and another screen is on: the built-in screen is switched off
  (`kite-shell-config set output:NAME mode off`, the same way Settings >
  Display changes a screen), so everything moves to the screens in use;
* lid opened, or the last other screen goes: it is switched back on, to the
  mode it had (the user's own choice is put back, or KiteOS's default);
* lid closed and no other screen: nothing here; logind puts the computer to
  sleep as before.

The built-in screen is the one whose connector is eDP, LVDS or DSI (what the
kernel calls a laptop's panel), so nothing is assumed about the computer.
What was switched off is noted in ~/.local/state/kite/lid-output.json, so a
session that ended with the lid closed gets its screen back at the next
start when the lid is open.

Events only: UPower's LidIsClosed property (PropertiesChanged; logind's own
LidClosed property sends no change signal) and GDK's monitor-added/removed.
Costs nothing while idle; wlr-randr runs once per lid or screen change.
"""
import json
import os
import subprocess
import sys

from gi.repository import GLib

INTERNAL = ("eDP", "LVDS", "DSI")
STATE = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"),
                     "kite", "lid-output.json")


def log(text):
    print("kiteshell.lid: %s" % text, flush=True)


# ---------------------------------------------------------------- logic

def is_internal(name, internal=None):
    """eDP-1, LVDS-1, DSI-1 ... (KITE_LID_INTERNAL names one for tests)."""
    override = internal if internal is not None else os.environ.get("KITE_LID_INTERNAL")
    if override:
        return name in override.split(",")
    return name.split("-")[0] in INTERNAL


def decide(lid_closed, outputs, switched_off=None, internal=None):
    """OUTPUTS: [{"name", "enabled"}] as the compositor has them now.
    SWITCHED_OFF: the built-in screen this module turned off (or None).
    Returns ("off", NAME), ("on", NAME) or None."""
    builtin = [o for o in outputs if is_internal(o["name"], internal)]
    others_on = [o for o in outputs if not is_internal(o["name"], internal) and o.get("enabled")]
    if lid_closed and others_on:
        for o in builtin:
            if o.get("enabled"):
                return ("off", o["name"])
        return None
    if switched_off:
        return ("on", switched_off)
    return None


def parse_outputs(text):
    """name and enabled from `wlr-randr --json`."""
    try:
        data = json.loads(text)
    except ValueError:
        return []
    if not isinstance(data, list):
        return []
    return [{"name": str(o.get("name", "")), "enabled": bool(o.get("enabled", True))}
            for o in data if isinstance(o, dict)]


def read_state(path=None):
    try:
        with open(path or STATE, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) and data.get("name") else None
    except (OSError, ValueError):
        return None


def write_state(data, path=None):
    path = path or STATE
    if data is None:
        try:
            os.unlink(path)
        except OSError:
            pass
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(tmp, path)


def own_choice(listing, name):
    """The user's own `mode` for output NAME from `kite-shell-config list`
    (lines "section key = value" or "[section]" blocks), or None."""
    section = None
    for line in listing.splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
            continue
        if "=" not in line:
            continue
        key, value = (s.strip() for s in line.split("=", 1))
        parts = key.split()
        if len(parts) == 2:
            sec, key = parts
        else:
            sec = section
        if sec == "output:" + name and key == "mode":
            return value
    return None


# ---------------------------------------------------------------- the part

def run(cmd):
    try:
        done = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, timeout=5)
        return done.returncode, done.stdout
    except (OSError, subprocess.SubprocessError) as e:
        log("%s: %s" % (cmd[0], e))
        return 1, ""


class Lid:
    def __init__(self, app):
        self.app = app
        self.client = None
        self.handlers = []
        self.monitors = None
        self.pending = 0

    def start(self):
        try:
            import gi
            gi.require_version("UPowerGlib", "1.0")
            from gi.repository import UPowerGlib
            UPowerGlib.Client.new_async(None, self.on_client)
        except (ImportError, ValueError, AttributeError) as e:
            log("no UPower library (%s)" % e)
            self.recover()
        return self

    def on_client(self, _source, result):
        from gi.repository import Gdk
        try:
            self.client = UPowerGlib_finish(result)
        except GLib.Error as e:
            log("UPower: %s" % e.message)
            self.recover()
            return
        if not self.client.get_lid_is_present():
            self.recover()                     # not a laptop: only undo an old switch
            return
        self.handlers.append(self.client.connect("notify::lid-is-closed", lambda *_a: self.later()))
        display = Gdk.Display.get_default()
        if display is not None:
            self.monitors = display
            self.handlers.append(display.connect("monitor-added", lambda *_a: self.later()))
            self.handlers.append(display.connect("monitor-removed", lambda *_a: self.later()))
        self.later()

    def stop(self):
        for h in self.handlers:
            for obj in (self.client, self.monitors):
                try:
                    if obj is not None and obj.handler_is_connected(h):
                        obj.disconnect(h)
                except Exception:
                    pass
        self.handlers = []

    def later(self):
        """Settle first: a dock brings several screens at once."""
        if self.pending:
            GLib.source_remove(self.pending)
        self.pending = GLib.timeout_add(400, self.apply)

    def recover(self):
        """Lid open (or no lid) at start, but an earlier session left the
        built-in screen off: put it back."""
        state = read_state()
        if state:
            self.switch("on", state["name"], state)

    def apply(self):
        self.pending = 0
        closed = bool(self.client.get_lid_is_closed()) if self.client is not None else False
        code, text = run(["wlr-randr", "--json"])
        outputs = parse_outputs(text) if code == 0 else []
        state = read_state()
        what = decide(closed, outputs, state["name"] if state else None)
        if what is not None:
            self.switch(what[0], what[1], state)
        return GLib.SOURCE_REMOVE

    def switch(self, how, name, state):
        if how == "off":
            _code, listing = run(["kite-shell-config", "list"])
            write_state({"name": name, "had": own_choice(listing, name)})
            code, _ = run(["kite-shell-config", "set", "output:" + name, "mode", "off"])
            log("lid closed with another screen: %s off%s" % (name, "" if code == 0 else " FAILED"))
        else:
            had = (state or {}).get("had")
            if had:
                code, _ = run(["kite-shell-config", "set", "output:" + name, "mode", had])
            else:
                code, _ = run(["kite-shell-config", "unset", "output:" + name, "mode"])
            if code == 0:
                write_state(None)
            log("%s back on%s" % (name, "" if code == 0 else " FAILED"))


def UPowerGlib_finish(result):
    from gi.repository import UPowerGlib
    return UPowerGlib.Client.new_finish(result)


_part = None


def start(app):
    global _part
    _part = Lid(app).start()
    return _part


def stop(_app):
    if _part is not None:
        _part.stop()


if __name__ == "__main__":
    from . import app as shell_app
    sys.exit(shell_app.run_alone("lid"))
