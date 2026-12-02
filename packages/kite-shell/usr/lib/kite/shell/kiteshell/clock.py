"""The clock at the end of the bar and its calendar pop-up.

The clock shows the time over the date and wakes once a minute, on the
minute (one timer, set anew each time, so it never drifts and a long sleep
cannot leave it a minute behind: logind's "woke up" signal sets it again).
12 or 24 hours follows GSettings org.gnome.desktop.interface clock-format.

The pop-up (as on Windows 11) has the notifications on top, grouped by the
app that sent them (a header with its icon and name and a button that clears
that app's; the app with the newest first), with Clear all and Do not
disturb, and the calendar under them: the shell's own month grid, today
filled with the accent as a circle (A2-27, A5-26), the day picked with a
quiet ring, so today keeps its mark whatever is clicked. While the pop-up is
open one timer waits for midnight, when today's mark moves on;
it also listens to the notification history (kiteshell.notify); closed, to
nothing. Without the notify module the calendar is shown alone.

Dates (A2-16): the order of day, month and year is `kite-shell date_order`
in shell.ini (Settings > Region): dmy (the default, 02/12/2026), mdy
(12/02/2026) or ymd (2026-12-02), followed through the shell's one shell.ini
watch; the names of months and days are the language's (LC_TIME, which
kite-session takes from ~/.config/kite/locale.conf), English without one.
The calendar's weeks start on Sunday with mdy (as in the United States) and
on Monday otherwise (owner, 2026-12-02); an open calendar follows a change
at once (its own shellconf watch, only while it is open).

Costs while idle: one wake a minute.
"""
import datetime
import time

DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTH_NAMES = ("January", "February", "March", "April", "May", "June", "July", "August",
               "September", "October", "November", "December")
ORDERS = ("dmy", "mdy", "ymd")
_REFERENCE_MONDAY = datetime.date(2001, 1, 1)          # a Monday


def date_order(value=None):
    """shell.ini's date_order (or VALUE): "dmy", "mdy" or "ymd"."""
    if value is None:
        try:
            from . import shellconf
            value = shellconf.values().get("date_order")
        except Exception:
            value = None
    value = str(value or "").strip().lower()
    return value if value in ORDERS else "dmy"


def _locale_name(fmt, when, fallback):
    """strftime's name in the language in use; FALLBACK when it gives none
    (or bytes it cannot decode)."""
    try:
        text = when.strftime(fmt).strip()
    except (ValueError, UnicodeError):
        text = ""
    return text or fallback


def month_name(month):
    return _locale_name("%B", datetime.date(2001, month, 1), MONTH_NAMES[month - 1])


def month_abbr(month):
    return _locale_name("%b", datetime.date(2001, month, 1), MONTH_NAMES[month - 1][:3])


def weekday_name(weekday):
    """Monday is 0."""
    return _locale_name("%A", _REFERENCE_MONDAY + datetime.timedelta(days=weekday), DAY_NAMES[weekday])


def weekday_short(weekday):
    """The calendar's column head: two letters where the language writes
    in Latin letters ("Mo"), the language's own short name otherwise."""
    name = _locale_name("%a", _REFERENCE_MONDAY + datetime.timedelta(days=weekday), DAY_NAMES[weekday][:3])
    name = name.rstrip(".")
    return name[:2] if name.isascii() else name


# ---------------------------------------------------------------- data

def first_weekday(order=None):
    """The calendar's first column: 6 (Sunday) for mdy, else 0 (Monday)."""
    return 6 if date_order(order) == "mdy" else 0


def time_text(now, twenty_four=True):
    """"14:05", or "2:05 pm" on a 12-hour clock."""
    if twenty_four:
        return "%02d:%02d" % (now.hour, now.minute)
    hour = now.hour % 12 or 12
    return "%d:%02d %s" % (hour, now.minute, "am" if now.hour < 12 else "pm")


def date_text(now, order=None):
    """The short date under the time: 01/12/2026 (dmy), 12/01/2026 (mdy),
    2026-12-01 (ymd)."""
    order = date_order(order)
    if order == "mdy":
        return "%02d/%02d/%04d" % (now.month, now.day, now.year)
    if order == "ymd":
        return "%04d-%02d-%02d" % (now.year, now.month, now.day)
    return "%02d/%02d/%04d" % (now.day, now.month, now.year)


def clock_text(now, twenty_four=True, order=None):
    return time_text(now, twenty_four), date_text(now, order)


def day_text(now):
    return weekday_name(now.weekday())


def long_date_text(now, order=None):
    """"1 December 2026"; "December 1, 2026" (mdy); "2026 December 1" (ymd)."""
    order = date_order(order)
    month = month_name(now.month)
    if order == "mdy":
        return "%s %d, %d" % (month, now.day, now.year)
    if order == "ymd":
        return "%d %s %d" % (now.year, month, now.day)
    return "%d %s %d" % (now.day, month, now.year)


def ms_to_midnight(now):
    """Milliseconds from NOW (a datetime) to just past the next midnight."""
    tomorrow = (now + datetime.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return int((tomorrow - now).total_seconds() * 1000) + 50


def month_grid(year, month, first_weekday=0):
    """The days a month page shows: six weeks of seven dates, starting on
    FIRST_WEEKDAY (0 Monday), the month's own and its neighbours' around it.
    [[(date, in this month), ... 7], ... 6]."""
    first = datetime.date(year, month, 1)
    start = first - datetime.timedelta(days=(first.weekday() - first_weekday) % 7)
    weeks = []
    for w in range(6):
        week = []
        for d in range(7):
            day = start + datetime.timedelta(days=w * 7 + d)
            week.append((day, day.month == month))
        weeks.append(week)
    return weeks


def step_month(year, month, delta):
    """(year, month) DELTA months on."""
    index = year * 12 + (month - 1) + delta
    return index // 12, index % 12 + 1


def month_title(year, month, order=None):
    if date_order(order) == "ymd":
        return "%d %s" % (year, month_name(month))
    return "%s %d" % (month_name(month), year)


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
        from . import shellconf
        shellconf.watch(self.on_choices)
        self.refresh()

    def on_choices(self, keys):
        """Settings > Region changed the order of the date."""
        if "date_order" in keys:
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


# ---------------------------------------------------------------- notification text

def ago_text(then, now, twenty_four=True, order=None):
    """When a notification came, as the list shows it: "Now", "12 min ago",
    "14:05" (earlier today), "Yesterday", "28 Nov" ("Nov 28" for mdy)."""
    seconds = now - then
    if seconds < 60:
        return "Now"
    if seconds < 3600:
        return "%d min ago" % int(seconds // 60)
    a = datetime.datetime.fromtimestamp(then)
    b = datetime.datetime.fromtimestamp(now)
    if a.date() == b.date():
        return time_text(a, twenty_four)
    if (b.date() - a.date()).days == 1:
        return "Yesterday"
    if date_order(order) == "mdy":
        return "%s %d" % (month_abbr(a.month), a.day)
    return "%d %s" % (a.day, month_abbr(a.month))


def app_label(note):
    """The sender's name for a history entry, or "Notification"."""
    return (note.get("app") or note.get("app_name") or "").strip() or "Notification"


def group_key(note):
    return ((note.get("desktop_entry") or "").strip() or app_label(note)).lower()


def group_notes(notes):
    """NOTES (newest first) grouped by app (A2-21): [(key, label, [notes])],
    the app with the newest notification first, each group newest first."""
    groups = {}
    order = []
    for note in notes:
        key = group_key(note)
        if key not in groups:
            groups[key] = (app_label(note), [])
            order.append(key)
        groups[key][1].append(note)
    return [(key, groups[key][0], groups[key][1]) for key in order]


# ---------------------------------------------------------------- the pop-up

_calendar = None


def notify_xalign(text):
    from .notify import text_xalign
    return text_xalign(text)


def note_clickable(note):
    """Whether a click on a note in the list can do anything: it has a
    default action, or the app that sent it is known."""
    keys = [k for k, _t in (note.get("actions") or [])]
    return "default" in keys or bool(note.get("desktop_entry"))


def _make_calendar(app):
    import os
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf, Gio, GLib, Gtk, Pango
    from . import popup, tips

    def image(name, size=16):
        img = Gtk.Image.new_from_icon_name(name, Gtk.IconSize.MENU)
        img.set_pixel_size(size)
        img.set_property("use-fallback", True)
        return img

    def note_icon(text, size=24):
        """A notification's icon: a name, a file or file:// address."""
        text = (text or "").strip()
        if text.startswith("file://"):
            text = Gio.File.new_for_uri(text).get_path() or ""
        if text and os.path.isabs(text):
            try:
                img = Gtk.Image.new_from_pixbuf(
                    GdkPixbuf.Pixbuf.new_from_file_at_scale(text, size, size, True))
                return img
            except GLib.Error:
                text = ""
        return image(text or "preferences-system-notifications-symbolic", size)

    def note_picture(note, size=32):
        """A history entry's own picture (image-data kept as a pixbuf, or an
        image file), or None."""
        pixbuf = note.get("pixbuf")
        if pixbuf is not None:
            try:
                if max(pixbuf.get_width(), pixbuf.get_height()) > size:
                    ratio = size / float(max(pixbuf.get_width(), pixbuf.get_height()))
                    pixbuf = pixbuf.scale_simple(max(1, int(pixbuf.get_width() * ratio)),
                                                 max(1, int(pixbuf.get_height() * ratio)),
                                                 GdkPixbuf.InterpType.BILINEAR)
                return Gtk.Image.new_from_pixbuf(pixbuf)
            except Exception:
                return None
        path = (note.get("image") or "").strip()
        if path.startswith("file://"):
            path = Gio.File.new_for_uri(path).get_path() or ""
        if path and os.path.isabs(path) and os.path.isfile(path):
            try:
                return Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_scale(path, size, size, True))
            except GLib.Error:
                return None
        return None

    def notifications():
        """kiteshell.notify's server, or None (then the calendar is alone)."""
        try:
            from . import notify
        except Exception:
            return None
        server = getattr(notify, "server", None)
        return server() if callable(server) else None

    class Calendar(popup.Popup):
        """Notifications on top (newest first), the calendar under them: two
        cards in one pop-up, as on Windows 11."""
        name = "calendar"

        def __init__(self, app):
            super().__init__(app)
            self.server = None
            self.history_handler = 0
            self.dnd_handler = 0
            self.midnight = 0
            self.today = None
            self.picked = None
            self.page = None                    # (year, month) shown

        def build(self):
            self.card.get_style_context().add_class("kite-stack")
            stack = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=popup.GAP)

            # -- notifications --
            self.notes = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            self.notes.get_style_context().add_class("kite-subcard")
            self.notes.get_style_context().add_class("kite-notes")
            self.notes.set_no_show_all(True)
            head = Gtk.Box(spacing=6)
            head.get_style_context().add_class("notes-head")
            title = Gtk.Label(label="Notifications", xalign=0)
            title.get_style_context().add_class("notes-title")
            head.pack_start(title, True, True, 0)
            self.dnd = Gtk.ToggleButton()
            self.dnd.get_style_context().add_class("round")
            self.dnd.get_style_context().add_class("dnd")
            self.dnd_icon = image("preferences-system-notifications-symbolic")
            self.dnd.add(self.dnd_icon)
            self.dnd.connect("toggled", self.on_dnd_toggled)
            head.pack_end(self.dnd, False, False, 0)
            self.clear = Gtk.Button(label="Clear all")
            self.clear.get_style_context().add_class("pill")
            self.clear.connect("clicked", self.on_clear)
            head.pack_end(self.clear, False, False, 0)
            self.notes.pack_start(head, False, False, 0)
            self.scroller = Gtk.ScrolledWindow()
            self.scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            self.scroller.set_propagate_natural_height(True)
            self.list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            self.list.get_style_context().add_class("notes-list")
            self.scroller.add(self.list)
            self.notes.pack_start(self.scroller, True, True, 0)
            self.empty = Gtk.Label(label="No new notifications")
            self.empty.get_style_context().add_class("notes-empty")
            self.notes.pack_start(self.empty, False, False, 0)
            stack.pack_start(self.notes, True, True, 0)

            # -- the calendar --
            self.cal_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            self.cal_card.get_style_context().add_class("kite-subcard")
            self.cal_card.get_style_context().add_class("kite-calendar-box")
            self.day = Gtk.Label(xalign=0)
            self.day.get_style_context().add_class("calendar-day")
            self.date = Gtk.Label(xalign=0)
            self.date.get_style_context().add_class("calendar-date")
            self.cal_card.pack_start(self.day, False, False, 0)
            self.cal_card.pack_start(self.date, False, False, 0)
            self.cal_card.pack_start(self.build_month(), False, False, 0)
            stack.pack_end(self.cal_card, False, False, 0)
            return stack

        # ---- the month ----
        def build_month(self):
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            box.get_style_context().add_class("kite-month")
            head = Gtk.Box(spacing=4)
            head.get_style_context().add_class("month-head")
            self.month_label = Gtk.Label(xalign=0)
            self.month_label.get_style_context().add_class("month-title")
            head.pack_start(self.month_label, True, True, 0)
            for icon, tip, delta in (("go-up-symbolic", "Previous month", -1),
                                     ("go-down-symbolic", "Next month", 1)):
                button = Gtk.Button()
                button.get_style_context().add_class("month-step")
                button.add(image(icon))
                button.set_tooltip_text(tip)
                button.connect("clicked", lambda _b, d=delta: self.turn(d))
                head.pack_start(button, False, False, 0)
            box.pack_start(head, False, False, 0)
            self.grid = Gtk.Grid(column_homogeneous=True, row_spacing=2, column_spacing=2)
            self.grid.get_style_context().add_class("month-grid")
            self.heads = []
            for col in range(7):
                lab = Gtk.Label()
                lab.get_style_context().add_class("month-dayname")
                self.grid.attach(lab, col, 0, 1, 1)
                self.heads.append(lab)
            self.cells = []
            for row in range(6):
                for col in range(7):
                    cell = Gtk.Button()
                    cell.get_style_context().add_class("month-day")
                    cell.set_halign(Gtk.Align.CENTER)
                    cell.add(Gtk.Label())
                    cell.connect("clicked", self.on_day)
                    self.grid.attach(cell, col, row + 1, 1, 1)
                    self.cells.append(cell)
            box.pack_start(self.grid, False, False, 0)
            return box

        def show_month(self):
            year, month = self.page
            first = first_weekday()
            for col, lab in enumerate(self.heads):
                lab.set_text(weekday_short((first + col) % 7))
            self.month_label.set_text(month_title(year, month))
            days = [d for week in month_grid(year, month, first) for d in week]
            for cell, (day, inside) in zip(self.cells, days):
                cell.kite_date = day
                cell.get_child().set_text(str(day.day))
                ctx = cell.get_style_context()
                for name, on in (("today", day == self.today), ("picked", day == self.picked and day != self.today),
                                 ("other-month", not inside)):
                    if on:
                        ctx.add_class(name)
                    else:
                        ctx.remove_class(name)
                cell.set_tooltip_text(None)

        def turn(self, delta):
            self.page = step_month(self.page[0], self.page[1], delta)
            self.show_month()

        def on_day(self, cell):
            day = getattr(cell, "kite_date", None)
            if day is None:
                return
            self.picked = day
            if (day.year, day.month) != tuple(self.page):
                self.page = (day.year, day.month)
            self.show_month()

        def set_today(self):
            now = datetime.datetime.now()
            self.today = now.date()
            self.day.set_text(day_text(now))
            self.date.set_text(long_date_text(now))

        def on_midnight(self):
            """Today's mark moves on at midnight (one timer while open)."""
            self.midnight = 0
            before = self.today
            self.set_today()
            if self.page == (before.year, before.month) and self.page != (self.today.year, self.today.month) \
                    and self.picked in (None, before):
                self.page = (self.today.year, self.today.month)
            self.show_month()
            self.midnight = GLib.timeout_add(ms_to_midnight(datetime.datetime.now()), self.on_midnight)
            return False

        def on_choices(self, keys):
            """Settings > Region changed the date order while the calendar
            is open: the long date, the month's title and the first day of
            the week follow at once."""
            if "date_order" in keys and self.page is not None:
                self.set_today()
                self.show_month()

        # ---- opening and closing ----
        def shown(self):
            try:
                from . import shellconf
                shellconf.watch(self.on_choices)
            except Exception as e:
                print("kiteshell.clock: %s" % e)
            self.set_today()
            self.picked = None
            self.page = (self.today.year, self.today.month)
            self.show_month()
            if self.midnight:
                GLib.source_remove(self.midnight)
            self.midnight = GLib.timeout_add(ms_to_midnight(datetime.datetime.now()), self.on_midnight)
            self.server = notifications()
            if self.server is None:
                self.notes.hide()
                return
            self.notes.show()
            for child in self.notes.get_children():
                child.show_all()
            try:
                self.history_handler = self.server.connect("history-changed", lambda *_a: self.fill())
            except TypeError:
                self.history_handler = 0
            if self.app.lookup_action("do-not-disturb") is not None:
                self.dnd_handler = self.app.connect("action-state-changed::do-not-disturb",
                                                    lambda *_a: self.show_dnd())
            self.show_dnd()
            # The list gets the height the calendar leaves.
            cal_height = self.cal_card.get_preferred_height()[1]
            spare = self.room - cal_height - popup.GAP - 60     # 60: the list's header and padding
            self.scroller.set_max_content_height(max(96, spare))
            self.fill()

        def hidden(self):
            try:
                from . import shellconf
                shellconf.unwatch(self.on_choices)
            except Exception:
                pass
            if self.midnight:
                GLib.source_remove(self.midnight)
                self.midnight = 0
            if self.server is not None and self.history_handler:
                self.server.disconnect(self.history_handler)
            self.history_handler = 0
            if self.dnd_handler:
                self.app.disconnect(self.dnd_handler)
                self.dnd_handler = 0
            self.server = None

        # ---- the list ----
        def fill(self):
            for child in self.list.get_children():
                child.destroy()
            try:
                notes = list(self.server.history()) if self.server is not None else []
            except Exception as e:
                print("kiteshell.clock: notifications: %s" % e)
                notes = []
            settings = getattr(getattr(self.app, "parts", {}).get("panel"), "clock", None)
            twenty_four = settings.twenty_four() if settings is not None else True
            now = time.time()
            for key, label_text, group in group_notes(notes):
                self.list.pack_start(self.group_head(key, label_text, group), False, False, 0)
                for note in group:
                    self.list.pack_start(self.row(note, now, twenty_four), False, False, 0)
            self.list.show_all()
            self.scroller.set_visible(bool(notes))
            self.empty.set_visible(not notes)
            self.clear.set_visible(bool(notes))

        def group_head(self, key, label_text, group):
            """An app's header in the list: its icon, its name, and a button
            that clears that app's notifications (A2-21)."""
            head = Gtk.Box(spacing=8)
            head.get_style_context().add_class("note-group")
            first = group[0]
            gicon = None
            try:
                from .notify import app_gicon
                gicon = app_gicon(first.get("app_name") or first.get("app") or "", first.get("desktop_entry") or "",
                                  first.get("app_icon") or "")
            except Exception as e:
                print("kiteshell.clock: app icon: %s" % e)
            icon = Gtk.Image.new_from_gicon(gicon, Gtk.IconSize.MENU) if gicon is not None else \
                image("preferences-system-notifications-symbolic")
            icon.set_pixel_size(16)
            head.pack_start(icon, False, False, 0)
            name = Gtk.Label(label=label_text, xalign=0, ellipsize=Pango.EllipsizeMode.END)
            name.get_style_context().add_class("note-group-name")
            tips.when_cut(name, name)
            head.pack_start(name, True, True, 0)
            clear = Gtk.Button()
            clear.get_style_context().add_class("note-close")
            clear.add(image("window-close-symbolic", 12))
            clear.set_tooltip_text("Clear all")
            ids = [n.get("id") for n in group]
            clear.connect("clicked", lambda _b: self.dismiss_many(ids))
            head.pack_end(clear, False, False, 0)
            return head

        def dismiss_many(self, ids):
            server = self.server
            if server is None:
                return
            method = getattr(server, "dismiss_many", None)
            if callable(method):
                method(ids)
                return
            for note_id in ids:
                self.dismiss(note_id)

        def row(self, note, now, twenty_four):
            box = Gtk.Box(spacing=10)
            box.get_style_context().add_class("note")
            # The app's icon is in the group's header; a row shows only a
            # picture of its own (a photo, a contact's face).
            picture = note_picture(note)
            if picture is not None:
                picture.set_valign(Gtk.Align.START)
                box.pack_start(picture, False, False, 0)
            text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            top = Gtk.Box(spacing=6)
            summary = note.get("summary") or ""
            summary_label = None
            label = Gtk.Label(label=summary or app_label(note), xalign=notify_xalign(summary),
                              ellipsize=Pango.EllipsizeMode.END)
            label.set_max_width_chars(26)
            label.get_style_context().add_class("note-summary")
            summary_label = label
            when = Gtk.Label(label=ago_text(note.get("time") or now, now, twenty_four), xalign=1)
            when.get_style_context().add_class("note-time")
            top.pack_start(label, True, True, 0)
            top.pack_end(when, False, False, 0)
            text.pack_start(top, False, False, 0)
            body = " ".join((note.get("body") or "").split())
            body_label = None
            if body:
                label = Gtk.Label(label=body, xalign=notify_xalign(body), wrap=True, lines=3,
                                  ellipsize=Pango.EllipsizeMode.END)
                label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
                label.set_max_width_chars(34)
                label.get_style_context().add_class("note-body")
                text.pack_start(label, False, False, 0)
                body_label = label
            # The note's own buttons, as on its pop-up (A2-7).
            actions = [(k, t) for k, t in (note.get("actions") or []) if k != "default" and t]
            if actions:
                row = Gtk.Box(spacing=6, margin_top=6)
                for key, title in actions[:3]:
                    button = Gtk.Button()
                    button.add(Gtk.Label(label=title, ellipsize=Pango.EllipsizeMode.END, max_width_chars=14))
                    button.get_style_context().add_class("pill")
                    button.connect("clicked", lambda _b, i=note.get("id"), k=key: self.act(i, k))
                    row.pack_start(button, False, False, 0)
                text.pack_start(row, False, False, 0)
            if summary_label is not None:
                tips.when_cut(summary_label, summary_label)
            box.pack_start(text, True, True, 0)
            close = Gtk.Button()
            close.get_style_context().add_class("note-close")
            close.add(image("window-close-symbolic", 12))
            close.set_tooltip_text("Dismiss")
            close.set_valign(Gtk.Align.START)
            close.connect("clicked", lambda _b, i=note.get("id"): self.dismiss(i))
            side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            side.pack_start(close, False, False, 0)
            if body_label is not None and len(body) > 90:
                # A long text: a chevron shows all of it (A2-7).
                more = Gtk.Button()
                more.get_style_context().add_class("note-close")
                arrow = image("pan-down-symbolic", 12)
                more.add(arrow)
                more.set_tooltip_text("Show all")
                more.connect("clicked", self.on_expand, body_label, arrow)
                side.pack_start(more, False, False, 0)
            box.pack_end(side, False, False, 0)
            # A click on the note does what a click on its pop-up does: its
            # default action, or its app (A2-7). It is then dealt with.
            if note_clickable(note):
                events = Gtk.EventBox()
                events.add(box)
                events.get_style_context().add_class("note-click")
                events.connect("button-release-event",
                               lambda _w, e, i=note.get("id"): e.button == 1 and self.act(i, "default"))
                return events
            return box

        def on_expand(self, button, label, arrow):
            open_ = label.get_lines() != -1
            label.set_lines(-1 if open_ else 3)
            label.set_ellipsize(Pango.EllipsizeMode.NONE if open_ else Pango.EllipsizeMode.END)
            arrow.set_from_icon_name("pan-up-symbolic" if open_ else "pan-down-symbolic", Gtk.IconSize.MENU)
            arrow.set_pixel_size(12)
            button.set_tooltip_text("Show less" if open_ else "Show all")

        def act(self, note_id, key):
            """A note's action (or "default") from the list: its sender
            hears it, or its app starts; the pop-up closes."""
            server = self.server
            if server is None or note_id is None:
                return False
            try:
                server.invoke(note_id, key)
            except Exception as e:
                print("kiteshell.clock: notification: %s" % e)
            self.close()
            return True

        def dismiss(self, note_id):
            server = self.server
            if server is None:
                return
            for name in ("dismiss", "forget"):
                method = getattr(server, name, None)
                if callable(method):
                    method(note_id)
                    break

        def on_clear(self, _button):
            if self.server is not None and callable(getattr(self.server, "clear_history", None)):
                self.server.clear_history()

        # ---- do not disturb ----
        def dnd_on(self):
            if self.app.lookup_action("do-not-disturb") is None:
                return None
            state = self.app.get_action_state("do-not-disturb")
            return bool(state.unpack()) if state is not None and state.is_of_type(GLib.VariantType.new("b")) else False

        def show_dnd(self):
            on = self.dnd_on()
            self.dnd.set_visible(on is not None)
            if on is None:
                return
            self.dnd_busy = True
            self.dnd.set_active(on)
            self.dnd_busy = False
            self.dnd_icon.set_from_icon_name("notifications-disabled-symbolic" if on else
                                             "preferences-system-notifications-symbolic", Gtk.IconSize.MENU)
            self.dnd.set_tooltip_text("Do not disturb")

        def on_dnd_toggled(self, button):
            if getattr(self, "dnd_busy", False) or self.app.lookup_action("do-not-disturb") is None:
                return
            if button.get_active() != self.dnd_on():
                if self.app.get_action_parameter_type("do-not-disturb") is None:
                    self.app.activate_action("do-not-disturb", None)
                else:
                    self.app.change_action_state("do-not-disturb", GLib.Variant("b", button.get_active()))
            self.show_dnd()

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
