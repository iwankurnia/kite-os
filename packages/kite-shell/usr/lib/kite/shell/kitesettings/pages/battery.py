"""Settings > Battery: the power mode (what kite-power-settings did in the
X11 desktop), the charge limit where the laptop offers one, what sleep
costs, and when the screen switches off and locks.

Everything about power goes through kite-power (kite-system); see power.py.
While the page is on screen it watches /run/kite/power (a file monitor) and
UPower's battery (D-Bus signals). Rows that only make sense with a battery
are hidden on a computer without one.
"""
import os

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

import kiteui  # noqa: E402

from .. import power, sysinfo, util, widgets  # noqa: E402
from ..page import BasePage  # noqa: E402

UPOWER = "org.freedesktop.UPower"
DISPLAY_DEVICE = "/org/freedesktop/UPower/devices/DisplayDevice"
STATES = {1: "charging", 2: "on battery", 4: "fully charged", 5: "waiting to charge", 6: "on battery"}


def duration(seconds):
    hours, minutes = int(seconds) // 3600, (int(seconds) % 3600) // 60
    if hours and minutes:
        return "%d h %d min" % (hours, minutes)
    return "%d h" % hours if hours else "%d min" % minutes


def battery_words(props):
    """UPower's DisplayDevice properties as a line: "87 %, charging, 40 min
    until full". "" when there is no battery."""
    if not props.get("IsPresent"):
        return ""
    parts = ["%d %%" % round(props.get("Percentage", 0))]
    state = props.get("State", 0)
    if state in STATES:
        parts.append(STATES[state])
    if state == 1 and props.get("TimeToFull"):
        parts.append("%s until full" % duration(props["TimeToFull"]))
    elif state in (2, 6) and props.get("TimeToEmpty"):
        parts.append("about %s left" % duration(props["TimeToEmpty"]))
    return ", ".join(parts)


def gather():
    """The slow parts, read off the main loop."""
    battery = sysinfo.has_battery()
    offered = power.offered()
    limit = power.charge_limit() if offered and battery else (False, False)
    return {"battery": battery, "offered": offered, "limit": limit,
            "sleep": power.sleep_cost() if offered and battery else "",
            "lock": util.lock_after(), "screen": power.screen_off()}


class Page(BasePage):
    id = "battery"
    title = "Battery"
    icon = "battery-symbolic"
    keywords = ("power", "battery saver", "performance", "balanced", "charge", "charging", "sleep", "suspend",
                "screen off", "lock", "idle", "energy", "mode")
    rows = (("mode", "Power mode", "battery saver balanced best performance"),
            ("level", "Battery", "charge level percent time left"),
            ("charge-limit", "Stop charging at about 80 %", "battery health limit wear"),
            ("sleep-cost", "Asleep with the lid closed", "sleep suspend cost drain"),
            ("screen-off", "Switch the screen off after", "idle blank display"),
            ("lock-after", "Lock the screen after", "idle lock password"),
            ("what", "What the power modes do", "explain battery saver balanced"))

    def __init__(self, window=None):
        super().__init__(window)
        # A computer without a battery calls this page Power, as Windows
        # does (A4-39); its id stays "battery" (the contract).
        try:
            if not sysinfo.has_battery():
                self.title = "Power"
                self.icon = "system-shutdown-symbolic"
        except Exception:
            pass

    def build(self):
        self.file_monitor = None
        self.upower = None
        self.upower_handler = 0
        self.switching = False

        # power mode
        self.mode_title = kiteui.label("", "kite-mode-title")
        self.mode_line = kiteui.label("", "kite-muted", wrap=True)
        self.mode_pill = kiteui.pill_group(power.STOPS, self.on_mode, active=power.stop(power.mode()))
        self.mode_pill.set_halign(Gtk.Align.START)
        self.mode_pill.set_margin_top(8)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.pack_start(self.mode_title, False, False, 0)
        box.pack_start(self.mode_line, False, False, 0)
        box.pack_start(self.mode_pill, False, False, 0)
        self.mode_card = self.anchor("mode", kiteui.card_box(box, padding=16))
        self.mode_section = widgets.section("Power mode", self.mode_card)

        # battery
        self.level = self.row("level", "", icon="battery-symbolic")
        self.limit_switch = widgets.switch(False, self.on_limit)
        self.limit_row = self.row("charge-limit", "The battery wears out more slowly. Switch it off before "
                                  "a day away from the charger.", self.limit_switch)
        self.sleep_row = self.row("sleep-cost", "")
        self.battery_card = kiteui.Card()
        for row in (self.level, self.limit_row, self.sleep_row):
            self.battery_card.add_row(row)
        self.battery_section = widgets.section("Battery", self.battery_card)
        widgets.show(self.battery_section, False)

        # idle times
        self.screen_off = widgets.dropdown([(str(v), label) for v, label in power.SCREEN_OFF_CHOICES], None,
                                           self.on_screen_off, width=170)
        self.lock_after = widgets.dropdown([(str(v), label) for v, label in power.LOCK_CHOICES], None,
                                           self.on_lock_after, width=170)
        idle = kiteui.Card()
        idle.add_row(self.row("screen-off", "When nothing is typed or moved", self.screen_off))
        idle.add_row(self.row("lock-after", "Your password is asked for to come back", self.lock_after))
        idle_section = widgets.section("When the computer is left alone", idle)

        # what the modes do, folded away
        self.what = Gtk.Revealer()
        self.what.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.what.set_transition_duration(150)
        lines = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        lines.pack_start(kiteui.label("Battery saver", "kite-row-title"), False, False, 0)
        for line in power.saving_lines():
            lines.pack_start(kiteui.label("•  " + line, wrap=True), False, False, 0)
        head = kiteui.label("Balanced", "kite-row-title")
        head.set_margin_top(6)
        lines.pack_start(head, False, False, 0)
        lines.pack_start(kiteui.label(power.BALANCED_DOES, wrap=True), False, False, 0)
        holder = kiteui.card_box(lines, padding=16)
        holder.set_margin_top(8)
        self.what.add(holder)
        self.what_arrow = kiteui.icon_image("pan-down-symbolic")
        what_card = kiteui.Card()
        what_card.add_row(self.row("what", "Battery saver and Balanced, spelt out", self.what_arrow,
                                   on_activate=self.toggle_what))
        self.what_section = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.what_section.pack_start(what_card, False, False, 0)
        self.what_section.pack_start(self.what, False, False, 0)
        return widgets.column(self.mode_section, self.battery_section, idle_section, self.what_section)

    # ------------------------------------------------------------ life cycle --
    def shown(self):
        self.show_mode()
        self.later(gather, self.fill)
        folder = os.path.dirname(power.state_file())
        if os.path.isdir(folder):
            try:
                self.file_monitor = Gio.File.new_for_path(folder).monitor_directory(Gio.FileMonitorFlags.NONE, None)
                self.file_monitor.connect("changed", lambda *_: self.show_mode())
            except GLib.Error:
                self.file_monitor = None
        Gio.DBusProxy.new_for_bus(Gio.BusType.SYSTEM, Gio.DBusProxyFlags.DO_NOT_AUTO_START, None, UPOWER,
                                  DISPLAY_DEVICE, "org.freedesktop.UPower.Device", None, self.on_upower)

    def hidden(self):
        if self.file_monitor is not None:
            self.file_monitor.cancel()
            self.file_monitor = None
        if self.upower is not None and self.upower_handler:
            self.upower.disconnect(self.upower_handler)
        self.upower = None
        self.upower_handler = 0

    def on_upower(self, _source, result):
        try:
            proxy = Gio.DBusProxy.new_for_bus_finish(result)
        except GLib.Error:
            return
        if not self.on_screen or not proxy.get_name_owner():
            return
        self.upower = proxy
        self.upower_handler = proxy.connect("g-properties-changed", lambda *_: self.show_level())
        self.show_level()

    # ----------------------------------------------------------------- showing --
    def show_mode(self):
        title, line = power.describe()
        self.mode_title.set_text(title)
        self.mode_line.set_text(line)
        self.mode_line.set_visible(bool(line))
        if not self.switching:
            self.mode_pill.set_active_id(power.stop(power.mode()))

    def show_level(self):
        if self.upower is None:
            return
        props = {}
        for name in ("IsPresent", "Percentage", "State", "TimeToFull", "TimeToEmpty", "IconName"):
            value = self.upower.get_cached_property(name)
            if value is not None:
                props[name] = value.unpack()
        words = battery_words(props)
        if words:
            self.level.set_subtitle(words[0].upper() + words[1:])
            widgets.show(self.level)

    def fill(self, info):
        widgets.show(self.mode_section, info["offered"])
        offered, on = info["limit"]
        widgets.show(self.battery_section, info["battery"])
        if info["battery"]:
            if self.upower is None:
                widgets.show(self.level, False)
            widgets.show(self.limit_row, offered)
            self.limit_switch.set_quietly(on)
            widgets.show(self.sleep_row, bool(info["sleep"]))
            self.sleep_row.set_subtitle(info["sleep"])
            self.show_level()
            if not (offered or info["sleep"] or self.upower is not None):
                widgets.show(self.battery_section, False)
        self.screen_off.set_quietly(str(power.nearest(power.SCREEN_OFF_CHOICES, info["screen"])))
        self.lock_after.set_quietly(str(power.nearest(power.LOCK_CHOICES, info["lock"])))

    def toggle_what(self):
        opening = not self.what.get_reveal_child()
        self.what.set_reveal_child(opening)
        self.what_arrow.set_from_icon_name("pan-up-symbolic" if opening else "pan-down-symbolic",
                                           Gtk.IconSize.BUTTON)

    # ----------------------------------------------------------------- changes --
    def on_mode(self, stop_name):
        if stop_name == power.stop(power.mode()):
            return
        self.switching = True

        def done(_ok):
            self.switching = False
            self.show_mode()                    # the control goes where the mode really is

        kiteui.run_async(lambda: power.choose(stop_name), done, lambda e: done(False))

    def on_limit(self, on):
        self.limit_switch.set_sensitive(False)

        def done(now):
            self.limit_switch.set_sensitive(True)
            self.limit_switch.set_quietly(bool(now))

        kiteui.run_async(lambda: power.set_charge_limit(on), done, lambda e: done(not on))

    def on_screen_off(self, value):
        kiteui.run_async(lambda: power.set_screen_off(int(value)))

    def on_lock_after(self, value):
        try:
            util.set_lock_after(int(value))
        except OSError as e:
            kiteui.message(self.window, "The setting could not be saved", str(e), error=True)
