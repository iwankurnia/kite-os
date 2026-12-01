"""The clock at the end of the bar and its calendar pop-up.

The clock shows the time over the date and wakes once a minute, on the
minute (one timer, set anew each time, so it never drifts and a long sleep
cannot leave it a minute behind: logind's "woke up" signal sets it again).
12 or 24 hours follows GSettings org.gnome.desktop.interface clock-format.

The pop-up (as on Windows 11) has the notifications on top, newest first,
with Clear all and Do not disturb, and the calendar under them, styled after
the X11 desktop's: quiet day names and arrows, no heading frame, today as an
accent-coloured number with a short bar under it. While it is open it listens
to the notification history (kiteshell.notify); closed, to nothing. Without
the notify module the calendar is shown alone.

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


# ---------------------------------------------------------------- notification text

def ago_text(then, now, twenty_four=True):
    """When a notification came, as the list shows it: "Now", "12 min ago",
    "14:05" (earlier today), "Yesterday", "28 Nov"."""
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
    return "%d %s" % (a.day, MONTH_NAMES[a.month - 1][:3])


def app_label(note):
    """The sender's name for a history entry, or "Notification"."""
    return (note.get("app") or "").strip() or "Notification"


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
            self.calendar = Gtk.Calendar()
            self.calendar.set_display_options(Gtk.CalendarDisplayOptions.SHOW_HEADING |
                                              Gtk.CalendarDisplayOptions.SHOW_DAY_NAMES)
            self.cal_card.pack_start(self.calendar, False, False, 0)
            stack.pack_end(self.cal_card, False, False, 0)
            return stack

        # ---- opening and closing ----
        def shown(self):
            now = datetime.datetime.now()
            self.day.set_text(day_text(now))
            self.date.set_text(long_date_text(now))
            self.calendar.select_month(now.month - 1, now.year)
            self.calendar.select_day(now.day)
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
            for note in notes:
                self.list.pack_start(self.row(note, now, twenty_four), False, False, 0)
            self.list.show_all()
            self.scroller.set_visible(bool(notes))
            self.empty.set_visible(not notes)
            self.clear.set_visible(bool(notes))

        def row(self, note, now, twenty_four):
            box = Gtk.Box(spacing=10)
            box.get_style_context().add_class("note")
            icon = note_icon(note.get("icon"))
            icon.set_valign(Gtk.Align.START)
            box.pack_start(icon, False, False, 0)
            text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            top = Gtk.Box(spacing=6)
            app_name = Gtk.Label(label=app_label(note), xalign=0, ellipsize=Pango.EllipsizeMode.END)
            app_name.get_style_context().add_class("note-app")
            when = Gtk.Label(label=ago_text(note.get("time") or now, now, twenty_four), xalign=1)
            when.get_style_context().add_class("note-time")
            top.pack_start(app_name, True, True, 0)
            top.pack_end(when, False, False, 0)
            text.pack_start(top, False, False, 0)
            tips.when_cut(app_name, app_name)
            summary = note.get("summary") or ""
            summary_label = None
            if summary:
                label = Gtk.Label(label=summary, xalign=notify_xalign(summary), ellipsize=Pango.EllipsizeMode.END)
                label.set_max_width_chars(30)
                label.get_style_context().add_class("note-summary")
                text.pack_start(label, False, False, 0)
                summary_label = label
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
            self.dnd.set_tooltip_text("Do not disturb is on: only urgent notifications come up"
                                      if on else "Do not disturb")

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
