"""Low-battery warnings. Part of kite-shell.

xfce4-power-manager warned in KiteOS 1.x; this does it in desktop 2, as
Windows 11 does:

* at 10 % (and running on the battery): "Battery low", with a button that
  turns Battery saver on (`pkexec kite-power saver`, as quick settings does)
  when it is not on already;
* at 5 %, or when UPower itself says the level is critical: "Battery very
  low", urgent (it stays until it is closed and shows in Do not disturb too),
  saying what the computer will do on its own a little later. That action is
  UPower's (CriticalPowerAction in /etc/UPower/UPower.conf, set to Hibernate
  by kite-hibernate-setup, as in 1.x; else Debian's HybridSleep, which falls
  back to switching off): it happens even with the shell gone.
* plugging the charger in takes the warning away; each warning is shown once
  per discharge.

Everything comes from UPower's display device by signals (its properties
change when UPower reads the battery): no timer, no polling. Costs nothing
while idle beyond the signals UPower sends anyway; quick settings listens to
the same device on the same bus connection, so a change wakes the shell once,
not twice.
"""
import os
import sys

from gi.repository import Gio, GLib

LOW = 10                       # %
CRITICAL = 5                   # %
NOTE_ID = "battery"
KITE_POWER = os.environ.get("KITE_POWER", "/usr/sbin/kite-power")
POWER_STATE = os.environ.get("KITE_POWER_STATE", "/run/kite/power")

# UPower's WarningLevel
LEVEL_CRITICAL = 4
LEVEL_ACTION = 5


def log(text):
    print("kiteshell.battery: %s" % text, flush=True)


# ---------------------------------------------------------------- logic

class Warner:
    """What to show for a battery reading. `update()` returns "low",
    "critical", "withdraw" or None (nothing new)."""

    def __init__(self, low=LOW, critical=CRITICAL):
        self.low = low
        self.critical = critical
        self.stage = 0                # 0 nothing shown, 1 low shown, 2 critical shown

    def update(self, percent, discharging, level=0):
        if not discharging:
            if self.stage:
                self.stage = 0
                return "withdraw"
            return None
        if percent is None:
            return None
        want = 0
        if percent <= self.critical or (level or 0) >= LEVEL_CRITICAL:
            want = 2
        elif percent <= self.low:
            want = 1
        if want > self.stage:
            self.stage = want
            return "critical" if want == 2 else "low"
        return None


def minutes_text(seconds):
    if not seconds or seconds <= 0:
        return ""
    minutes = int(round(seconds / 60.0))
    if minutes < 1:
        return "less than a minute"
    if minutes < 60:
        return "about %d min" % minutes
    hours, rest = divmod(minutes, 60)
    return "about %d h %d min" % (hours, rest) if rest else "about %d h" % hours


def action_words(action):
    """UPower's GetCriticalAction() in words, for the critical warning."""
    return {"Hibernate": "Soon the computer will hibernate: your work is kept, but plug in now.",
            "HybridSleep": "Soon the computer will go to sleep and save your work to the disk. Plug in now.",
            "Suspend": "Soon the computer will go to sleep. Save your work and plug in now.",
            "PowerOff": "Soon the computer will switch off. Save your work and plug in now.",
            }.get(action, "Save your work and plug in the charger now.")


def message(kind, percent, seconds, saver_on, action=None):
    """(title, body, offer Battery saver) for a warning."""
    left = "%d %% left" % int(round(percent))
    time_left = minutes_text(seconds)
    if time_left:
        left += " (%s)" % time_left
    if kind == "critical":
        return "Battery very low", "%s. %s" % (left, action_words(action)), False
    if saver_on:
        return "Battery low", "%s. Plug in the charger." % left, False
    return "Battery low", "%s. Plug in the charger, or turn on Battery saver." % left, True


def saver_on(path=None):
    try:
        with open(path or POWER_STATE) as f:
            return f.read().strip() == "saving"
    except OSError:
        return False


# ---------------------------------------------------------------- the part

class Battery:
    def __init__(self, app):
        self.app = app
        self.warner = Warner()
        self.client = None
        self.device = None
        self.handlers = []

    def start(self):
        action = Gio.SimpleAction.new("battery-saver", None)
        action.connect("activate", lambda *_a: self.battery_saver())
        self.app.add_action(action)
        try:
            import gi
            gi.require_version("UPowerGlib", "1.0")
            from gi.repository import UPowerGlib
            UPowerGlib.Client.new_async(None, self.on_client)
        except (ImportError, ValueError, AttributeError) as e:
            log("no UPower library (%s), left out" % e)
        return self

    def on_client(self, _source, result):
        from gi.repository import UPowerGlib
        try:
            self.client = UPowerGlib.Client.new_finish(result)
            self.device = self.client.get_display_device()
        except GLib.Error as e:
            log("UPower: %s" % e.message)
            return
        if self.device is None:
            return
        for prop in ("percentage", "state", "warning-level", "is-present"):
            self.handlers.append(self.device.connect("notify::" + prop, lambda *_a: self.check()))
        self.check()

    def stop(self):
        for h in self.handlers:
            try:
                self.device.disconnect(h)
            except Exception:
                pass
        self.handlers = []

    def reading(self):
        from gi.repository import UPowerGlib
        d = self.device
        if d is None or not d.props.is_present or d.props.kind != UPowerGlib.DeviceKind.BATTERY:
            return None, False, 0, 0
        discharging = d.props.state in (UPowerGlib.DeviceState.DISCHARGING,
                                        UPowerGlib.DeviceState.PENDING_DISCHARGE,
                                        UPowerGlib.DeviceState.EMPTY)
        return d.props.percentage, discharging, d.props.warning_level, d.props.time_to_empty

    def check(self):
        percent, discharging, level, seconds = self.reading()
        what = self.warner.update(percent, discharging, level)
        if what == "withdraw":
            self.app.withdraw_notification(NOTE_ID)
        elif what in ("low", "critical"):
            self.show(what, percent, seconds)

    def critical_action(self):
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
            reply = bus.call_sync("org.freedesktop.UPower", "/org/freedesktop/UPower",
                                  "org.freedesktop.UPower", "GetCriticalAction", None,
                                  GLib.VariantType.new("(s)"), Gio.DBusCallFlags.NONE, 1000, None)
            return reply.unpack()[0]
        except GLib.Error:
            return None

    def show(self, kind, percent, seconds):
        on = saver_on()
        title, body, offer = message(kind, percent, seconds, on,
                                     self.critical_action() if kind == "critical" else None)
        offer = offer and os.access(KITE_POWER, os.X_OK)
        note = Gio.Notification.new(title)
        note.set_body(body)
        icon = "battery-level-0-symbolic" if kind == "critical" else "battery-level-10-symbolic"
        note.set_icon(Gio.ThemedIcon.new_with_default_fallbacks(icon))
        note.set_priority(Gio.NotificationPriority.URGENT if kind == "critical"
                          else Gio.NotificationPriority.HIGH)
        if offer:
            note.add_button("Turn on Battery saver", "app.battery-saver")
        self.app.send_notification(NOTE_ID, note)
        log("%s warning at %d %%" % (kind, int(round(percent))))

    def battery_saver(self):
        try:
            Gio.Subprocess.new(["pkexec", KITE_POWER, "saver"],
                               Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE
                               ).wait_async(None, None, None)
        except GLib.Error as e:
            log("Battery saver: %s" % e.message)
        self.app.withdraw_notification(NOTE_ID)


_part = None


def start(app):
    global _part
    _part = Battery(app).start()
    return _part


def stop(_app):
    if _part is not None:
        _part.stop()


if __name__ == "__main__":
    from . import app as shell_app
    sys.exit(shell_app.run_alone("battery"))
