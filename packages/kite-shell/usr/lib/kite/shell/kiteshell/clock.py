"""The clock at the end of the bar and its calendar pop-up.

The clock shows the time over the date and wakes once a minute, on the
minute (one timer, set anew each time, so it never drifts and a long sleep
cannot leave it a minute behind: logind's "woke up" signal sets it again).
12 or 24 hours follows GSettings org.gnome.desktop.interface clock-format.

The calendar is styled after the X11 desktop's: quiet day names and arrows,
no heading frame, today as an accent-coloured number with a short bar under
it. It reads the date when it opens and listens to nothing.

Costs while idle: one wake a minute.
"""
import datetime
import time

DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTH_NAMES = ("January", "February", "March", "April", "May", "June", "July", "August",
               "September", "October", "November", "December")


# ---------------------------------------------------------------- data

def time_text(now, twenty_four=True):
    """"14:05", or "2:05 pm" on a 12-hour clock."""
    if twenty_four:
        return "%02d:%02d" % (now.hour, now.minute)
    hour = now.hour % 12 or 12
    return "%d:%02d %s" % (hour, now.minute, "am" if now.hour < 12 else "pm")


def date_text(now):
    """The short date under the time, as on the X11 desktop: 01/12/2026."""
    return "%02d/%02d/%04d" % (now.day, now.month, now.year)


def clock_text(now, twenty_four=True):
    return time_text(now, twenty_four), date_text(now)


def day_text(now):
    return DAY_NAMES[now.weekday()]


def long_date_text(now):
    """"1 December 2026"."""
    return "%d %s %d" % (now.day, MONTH_NAMES[now.month - 1], now.year)


def ms_to_next_minute(now_seconds):
    """Milliseconds from NOW (seconds since the epoch, a float) to just past
    the next full minute: never 0, at most a minute and a bit."""
    left = 60.0 - (now_seconds % 60.0)
    return int(left * 1000) + 20


def is_24h(value):
    """GSettings' clock-format ("24h" or "12h"); anything else is 24 hours."""
    return value != "12h"


# ---------------------------------------------------------------- the clock

class Clock:
    """Keeps a button's two lines up to date."""

    def __init__(self, on_change):
        from gi.repository import Gio
        self.on_change = on_change
        self.source = 0
        self.settings = None
        self.bus = None
        self.subscriptions = []
        self.last = None
        source = Gio.SettingsSchemaSource.get_default()
        if source is not None and source.lookup("org.gnome.desktop.interface", True) is not None:
            self.settings = Gio.Settings.new("org.gnome.desktop.interface")
            self.settings.connect("changed::clock-format", lambda *_a: self.refresh())
        Gio.bus_get(Gio.BusType.SYSTEM, None, self.on_system_bus)
        self.refresh()

    def twenty_four(self):
        return is_24h(self.settings.get_string("clock-format")) if self.settings else True

    def text(self):
        return clock_text(datetime.datetime.now(), self.twenty_four())

    def refresh(self):
        """Show the time now and wake again on the next minute."""
        from gi.repository import GLib
        if self.source:
            GLib.source_remove(self.source)
        self.source = GLib.timeout_add(ms_to_next_minute(time.time()), self.on_minute)
        text = self.text()
        if text != self.last:
            self.last = text
            self.on_change(*text)

    def on_minute(self):
        self.source = 0
        self.refresh()
        return False

    def on_system_bus(self, _source, result):
        from gi.repository import Gio, GLib
        try:
            self.bus = Gio.bus_get_finish(result)
        except GLib.Error:
            return
        # Back from sleep: the timer did not count the time asleep.
        self.subscriptions.append(self.bus.signal_subscribe(
            "org.freedesktop.login1", "org.freedesktop.login1.Manager", "PrepareForSleep",
            "/org/freedesktop/login1", None, Gio.DBusSignalFlags.NONE, self.on_sleep))
        # The time zone or the clock was set (Settings > Date and time).
        self.subscriptions.append(self.bus.signal_subscribe(
            "org.freedesktop.timedate1", "org.freedesktop.DBus.Properties", "PropertiesChanged",
            "/org/freedesktop/timedate1", None, Gio.DBusSignalFlags.NONE, self.on_time_set))

    def on_sleep(self, _bus, _sender, _path, _iface, _signal, params):
        if not params.unpack()[0]:
            self.refresh()

    def on_time_set(self, *_args):
        time.tzset()
        self.refresh()

    def stop(self):
        from gi.repository import GLib
        if self.source:
            GLib.source_remove(self.source)
            self.source = 0
        for sub in self.subscriptions:
            self.bus.signal_unsubscribe(sub)
        self.subscriptions = []


# ---------------------------------------------------------------- the calendar

_calendar = None


def _make_calendar(app):
    from gi.repository import Gtk
    from . import popup

    class Calendar(popup.Popup):
        name = "calendar"

        def build(self):
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            box.get_style_context().add_class("kite-calendar-box")
            self.day = Gtk.Label(xalign=0)
            self.day.get_style_context().add_class("calendar-day")
            self.date = Gtk.Label(xalign=0)
            self.date.get_style_context().add_class("calendar-date")
            box.pack_start(self.day, False, False, 0)
            box.pack_start(self.date, False, False, 0)
            line = Gtk.Box()
            line.get_style_context().add_class("kite-line")
            box.pack_start(line, False, False, 0)
            self.calendar = Gtk.Calendar()
            self.calendar.set_display_options(Gtk.CalendarDisplayOptions.SHOW_HEADING |
                                              Gtk.CalendarDisplayOptions.SHOW_DAY_NAMES)
            box.pack_start(self.calendar, False, False, 0)
            return box

        def shown(self):
            now = datetime.datetime.now()
            self.day.set_text(day_text(now))
            self.date.set_text(long_date_text(now))
            self.calendar.select_month(now.month - 1, now.year)
            self.calendar.select_day(now.day)

    return Calendar(app)


def calendar(app):
    global _calendar
    if _calendar is None:
        _calendar = _make_calendar(app)
    return _calendar


def toggle(app, anchor=None):
    """Open or close the calendar (by the clock when the panel is there)."""
    if anchor is None:
        panel = getattr(app, "parts", {}).get("panel")
        anchor = getattr(panel, "clock_button", None)
    calendar(app).toggle(anchor)


def start(app):
    """Run alone (python3 -m kiteshell.clock): just the calendar."""
    toggle(app)
    return calendar(app)


if __name__ == "__main__":
    import sys
    from kiteshell import app as _app
    sys.exit(_app.run_alone("clock"))
