"""The power mode, as kite-power (kite-system) keeps it. No GTK here.

The mode follows the charger (Battery saver on battery, Best performance
plugged in); a choice made here holds until the charger is plugged in or
unplugged, or the computer restarts. /run/kite/power says "ac", "saving",
"balanced" or "full"; `kite-power saver|balanced|full` through pkexec
changes it (polkit action org.kiteos.power lets the person at the computer
do so without a password).
"""
import os

from . import util

UNTIL = "Chosen: until you plug in or unplug the charger, or restart."
# mode -> (title, line when the mode follows the charger, line when it was chosen)
TEXT = {
    "ac": ("Best performance", "Plugged in. Battery saver comes on when you unplug.", ""),
    "saving": ("Battery saver", "On battery. Everything Battery saver does is in force.",
               UNTIL + " Everything Battery saver does is in force."),
    "balanced": ("Balanced", "", UNTIL + " The devices and the screen save power as in Battery saver; "
                 "the processor and graphics run at full speed."),
    "full": ("Best performance", "", UNTIL),
}
STOPS = (("saver", "Battery saver"), ("balanced", "Balanced"), ("full", "Best performance"))
CPU_SAVING = "The processor stays at its base speed (no turbo) and prefers to save energy."
CPU_LOW_END = ("The processor keeps its boost, as a low-end processor needs it for the web, "
               "and leans towards saving energy.")
SAVING = (
    None,                       # CPU_SAVING or CPU_LOW_END, see saving_lines()
    "On laptops with performance and efficiency cores, system services run on the efficiency cores.",
    "The graphics chip's top speed is lowered; video still plays smoothly.",
    "Wi-Fi, PCI Express links and idle devices (webcam, card reader, USB, touchpad and sensor buses) "
    "sleep when not in use.",
    "The screen refreshes itself while the picture is still, where the panel can, so the graphics chip rests.",
    "Bluetooth is switched off when you unplug, if nothing is connected.",
    "Brave's energy saver runs: background tabs and video frame rates are throttled.",
    "The screen switches off and locks sooner when idle.",
)
BALANCED_DOES = ("Balanced keeps the savings of the devices and the screen (Wi-Fi, PCI Express, idle devices, "
                 "the screen's self refresh) and leaves the processor and graphics at full speed. "
                 "Choose it here; the charger never selects it.")


def state_file():
    return os.environ.get("KITE_POWER_STATE", "/run/kite/power")


def kite_power():
    return os.environ.get("KITE_POWER", "/usr/sbin/kite-power")


def offered():
    """Is kite-power on this computer at all?"""
    return os.access(kite_power(), os.X_OK)


def mode():
    m = util.read_text(state_file()).strip()
    return m if m in TEXT else "ac"


def stop(m):
    """Which of the three stops a mode stands on."""
    return {"saving": "saver", "balanced": "balanced"}.get(m, "full")


def chosen():
    """Was the mode chosen by hand (rather than following the charger)?"""
    folder = os.path.dirname(state_file())
    return any(os.path.exists(os.path.join(folder, n)) for n in ("power-full", "power-balanced", "power-saver"))


def describe(m=None):
    """(title, line under it) for the mode in force."""
    m = m or mode()
    title, auto, by_hand = TEXT[m]
    return title, (by_hand if chosen() else auto)


def saving_lines():
    boost = os.environ.get("KITE_TLP_BOOST", "/etc/tlp.d/61-kite-boost.conf")
    return [(line or (CPU_LOW_END if os.path.exists(boost) else CPU_SAVING)) for line in SAVING]


def choose(stop_name):
    """Switch to "saver", "balanced" or "full"; True when kite-power agreed."""
    return util.run(["pkexec", kite_power(), stop_name], timeout=120)[0] == 0


def charge_limit():
    """(offered on this computer, on) from `kite-power charge-limit`."""
    rc, out = util.run([kite_power(), "charge-limit"], timeout=10)
    return rc == 0, out.startswith("Charge limit: on")


def set_charge_limit(on):
    util.run(["pkexec", kite_power(), "charge-limit", "on" if on else "off"], timeout=120)
    return charge_limit()[1]


def sleep_cost():
    """What sleeping with the lid closed costs, or ""."""
    rc, out = util.run([kite_power(), "sleep"], timeout=10)
    return out.strip() if rc == 0 else ""


# ------------------------------------------------------------- idle times --
LOCK_CHOICES = ((60, "1 minute"), (120, "2 minutes"), (300, "5 minutes"), (600, "10 minutes"),
                (900, "15 minutes"), (1800, "30 minutes"), (0, "Never"))
SCREEN_OFF_CHOICES = ((60, "1 minute"), (120, "2 minutes"), (300, "5 minutes"), (600, "10 minutes"),
                      (900, "15 minutes"), (1800, "30 minutes"), (-1, "Never"))


def nearest(choices, value):
    """The choice whose time is closest to VALUE (so a hand-written 400 s
    shows as 5 minutes); "never" values match the Never choice."""
    never = next(v for v, _ in choices if v <= 0)
    if value is None or value <= 0:
        return never
    times = [v for v, _ in choices if v > 0]
    return min(times, key=lambda v: abs(v - value))


def screen_off():
    """Seconds before the compositor switches the screen off; -1 is never."""
    try:
        return int(float(util.wf_get("idle", "dpms_timeout", "-1")))
    except ValueError:
        return -1


def set_screen_off(seconds):
    return util.wf_set("idle", "dpms_timeout", int(seconds))
