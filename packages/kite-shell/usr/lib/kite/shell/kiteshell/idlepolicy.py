"""What an idle computer does, for kite-idle and kite-idle-sleep. No GTK.

The times (seconds; 0 means never), as KiteOS 1.x had them in
xfce4-power-manager (inactivity-on-battery 30 min then hibernate,
inactivity-on-ac never, brightness-on-battery 120 s to 30 %):

    SLEEP_ON_BATTERY = 1800     sleep after 30 min idle on battery
    SLEEP_PLUGGED_IN = 0        never while plugged in
    DIM_ON_BATTERY   = 120      dim the screen to 30 % after 2 min on battery

They follow the power source, not the chosen power mode: Battery saver,
Balanced and Best performance on battery all sleep after 30 minutes, as 1.x
did. ~/.config/kite/idle.conf may set its own (same KEY=SECONDS lines as
LOCK_AFTER; Settings > Battery writes them).

"Sleep" is hibernation where logind says it works (CanHibernate: yes), as in
1.x; else suspend. Nothing happens while something holds it awake: a
logind inhibitor that blocks idle or sleep, or a media player that is
playing (MPRIS). A video in fullscreen or an app's Wayland idle inhibitor
keep the compositor from reporting idle at all, so swayidle never fires.
"""
import os
import re

DEFAULTS = {"LOCK_AFTER": None, "SLEEP_ON_BATTERY": 1800, "SLEEP_PLUGGED_IN": 0, "DIM_ON_BATTERY": 120}
DIM_PERCENT = 30
_LINE = re.compile(r'^\s*([A-Z_]+)\s*=\s*"?([0-9]{1,6})"?\s*(#.*)?$')


def conf_path():
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                        "kite", "idle.conf")


def read_conf(text):
    """KEY=NUMBER lines (the last one wins); anything else is ignored. The
    file is read, never run."""
    values = {}
    for line in text.splitlines():
        m = _LINE.match(line)
        if m and m.group(1) in DEFAULTS:
            values[m.group(1)] = int(m.group(2))
    return values


def settings(path=None):
    out = dict(DEFAULTS)
    try:
        with open(path or conf_path(), encoding="utf-8") as f:
            out.update(read_conf(f.read()))
    except OSError:
        pass
    return out


def sleep_after(on_battery, conf):
    """Seconds of idleness before sleep for this power source (0 = never)."""
    return int(conf["SLEEP_ON_BATTERY"] if on_battery else conf["SLEEP_PLUGGED_IN"]) or 0


def should_sleep(fired_at, on_battery, conf, inhibited):
    """swayidle's timeout of FIRED_AT seconds went off: sleep now? The
    timeouts are fixed when the session starts, so one is registered for
    each source's time and this decides by the source in force now (a
    charger plugged in or out while idle counts)."""
    wanted = sleep_after(on_battery, conf)
    return bool(wanted) and wanted <= fired_at and not inhibited


def sleep_command(can_hibernate, can_suspend):
    if can_hibernate == "yes":
        return ["systemctl", "hibernate"]
    if can_suspend in ("yes", "challenge"):
        return ["systemctl", "suspend"]
    return None


def blocking(inhibitors):
    """INHIBITORS: logind's ListInhibitors rows (what, who, why, mode, uid,
    pid). True when one blocks idle or sleep."""
    for row in inhibitors:
        what, mode = row[0], row[3]
        if mode == "block" and any(w in ("idle", "sleep") for w in what.split(":")):
            return True
    return False


def dim_target(current, top, percent=DIM_PERCENT):
    """The raw brightness to dim to, or None when the screen is already at
    or below it."""
    target = max(1, int(round(top * percent / 100.0)))
    return target if current > target else None


def timeouts(conf):
    """The distinct sleep times swayidle must watch for (seconds, sorted)."""
    return sorted({t for t in (conf["SLEEP_ON_BATTERY"], conf["SLEEP_PLUGGED_IN"]) if t and t > 0})


def power_source(on_battery_upower, supplies=None):
    """On battery? UPower's OnBattery when it answered; else the sysfs power
    supplies [(type, online)]: a battery and no mains online."""
    if on_battery_upower is not None:
        return bool(on_battery_upower)
    supplies = supplies or []
    has_battery = any(t == "Battery" for t, _ in supplies)
    mains = any((t == "Mains" or t.startswith("USB")) and online for t, online in supplies)
    if has_battery:
        return not mains
    return False
