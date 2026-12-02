"""Sticky keys and slow keys (Settings > Accessibility), without GTK.

The compositor's kite-a11y-keys plug-in does the work (compositor/kite-wayfire);
Settings only talks to it through kite-shell-config:

    kite-shell-config plugin on|off kite-a11y-keys      loaded while either is on
    kite-shell-config set kite-a11y-keys sticky true|false
    kite-shell-config set kite-a11y-keys slow true|false
    kite-shell-config set kite-a11y-keys slow_delay MS  (100 to 1000 here; 300)
    kite-shell-config set kite-a11y-keys shortcut_sticky true|false
                                                    (Shift five times; true)

The plug-in is loaded only while one of the two is on, so with both off it
costs nothing. With the plug-in off, both read as off, whatever shell.ini
still says.
"""
import glob
import os

from . import util

PLUGIN = "kite-a11y-keys"
DELAY_MIN, DELAY_MAX, DELAY_DEFAULT = 100, 1000, 300
DEFAULTS = {"sticky": False, "slow": False, "slow_delay": DELAY_DEFAULT, "shortcut_sticky": True}


def installed():
    """True when the compositor has the plug-in (as the follow-focus and
    magnifier switches check theirs)."""
    pattern = os.environ.get("KITE_WAYFIRE_PLUGINS", "/usr/lib/*/wayfire")
    return any(os.path.isfile(os.path.join(d, "lib%s.so" % PLUGIN)) for d in glob.glob(pattern))


def clamp_delay(ms):
    try:
        ms = int(round(float(ms)))
    except (TypeError, ValueError):
        return DELAY_DEFAULT
    return max(DELAY_MIN, min(DELAY_MAX, ms))


def _bool(text, default):
    if text is None:
        return default
    return text.strip().lower() in ("true", "1", "yes", "on")


def read_state():
    """{"installed", "on" (the plug-in loaded), "sticky", "slow", "slow_delay",
    "shortcut_sticky"}: what the page shows. Runs kite-shell-config: call it
    off the main loop."""
    state = dict(DEFAULTS, installed=installed(), on=False)
    if not state["installed"]:
        return state
    rc, out = util.run([util.shell_config(), "plugin", "list"])
    state["on"] = rc == 0 and PLUGIN in out.split()
    for key in ("sticky", "slow", "shortcut_sticky"):
        state[key] = _bool(util.wf_get(PLUGIN, key), DEFAULTS[key])
    state["slow_delay"] = clamp_delay(util.wf_get(PLUGIN, "slow_delay", DELAY_DEFAULT))
    if not state["on"]:
        state["sticky"] = state["slow"] = False
    return state


def commands(state, option, value):
    """The kite-shell-config calls (argv lists, without the program) that make
    OPTION ("sticky", "slow", "slow_delay" or "shortcut_sticky") VALUE, given
    the page's STATE: the option first, then the plug-in on when one of the
    two has just come on, off when both are now off. Turning one on while the
    plug-in is off also writes the other as off, so an old choice left in
    shell.ini does not come back unseen."""
    if option == "slow_delay":
        return [["set", PLUGIN, "slow_delay", str(clamp_delay(value))]]
    text = "true" if value else "false"
    calls = [["set", PLUGIN, option, text]]
    if option not in ("sticky", "slow"):
        return calls
    other = "slow" if option == "sticky" else "sticky"
    wanted = bool(value) or bool(state.get(other))
    if wanted and not state.get("on"):
        if not state.get(other):
            calls.append(["set", PLUGIN, other, "false"])
        calls.append(["plugin", "on", PLUGIN])
    elif not wanted and state.get("on"):
        calls.append(["plugin", "off", PLUGIN])
    return calls


def apply(state, option, value):
    """Run commands() and return the new state (STATE is not changed). Runs
    kite-shell-config: call it off the main loop."""
    new = dict(state)
    ok = True
    for argv in commands(state, option, value):
        ok = util.run([util.shell_config()] + argv)[0] == 0 and ok
        if argv[0] == "plugin":
            new["on"] = argv[1] == "on"
    new[option] = clamp_delay(value) if option == "slow_delay" else bool(value)
    new["ok"] = ok
    return new
