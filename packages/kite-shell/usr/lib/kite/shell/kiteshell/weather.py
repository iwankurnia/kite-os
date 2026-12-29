"""The weather on the taskbar: the shell's part of the KiteOS extra
kite-weather (Settings > Appearance > Weather).

    desktop layout  a button at the far left (panel.place_weather: beside the keyboard button when that is there,
                    before the tray when the apps are at the left): a picture of the weather, the temperature, a word.
                    A click opens Card: now, the next hours, the coming days.
    tablet layout   Strip, a card over the notifications (clock.py): the shade, and the pop-up that drops from the
                    status bar. A tap unfolds the hours and the days.
    Start           "Weather" (kite-shell-action weather) opens Card in both.

The extra's program asks for the forecast (/usr/lib/kite/weather/kite-weather,
a process of its own that ends when it is done); this module says when.
weatherstate.py has the file, and what the weather is now.

When: half an hour after the last one, at a check-in that the shell's other
jobs share (checkin.py). Not in Battery saver, not on a metered network and not
behind the lock screen: what is shown then is the last forecast's word for the
hour. Whoever opens the weather gets a new one on any network. Without a network
it waits until NetworkManager says that there is one.

Costs: nothing without the extra but one more listener to the shell's watches
on the apps and on shell.ini. With it: one shared timer, a process for a second
or two and 10 to 15 KB every half hour while the screen is not locked.
"""
import time

from . import checkin, shellconf, weatherstate as state

EVERY, WINDOW = 1800, 900
SIGNED_IN = 45                          # seconds after the shell's start: the session is busy before
OLD = 1500                              # opened with a forecast older than this: a new one is asked for
TRY_AGAIN, LONGEST = 900, 3 * 3600
ONLINE = 5                              # seconds after a network came: names are not found at once
UNLOCKED = 3
HOURS, DAYS = 8, 7
STRIP_DAYS = 4
CHANCE = 30                             # % of rain, from which it is said (as the Weather app for Android)
SETTINGS = ["kite-settings", "appearance", "weather"]


def log(text):
    print("kiteshell.weather: %s" % text, flush=True)


def clock_words(when):
    import kitetime
    return kitetime.clock(when)


def hour_words(when):
    import kitetime
    return "%d %s" % (when.hour % 12 or 12, "am" if when.hour < 12 else "pm") if kitetime.twelve() else "%02d:00" % when.hour


def updated(fetched, failed=False, at=None):
    """"Updated 14:05", with the day when it was another."""
    import kitetime
    same = time.localtime(fetched)[:3] == time.localtime(at)[:3]
    words = "Updated %s" % (kitetime.clock(fetched) if same else kitetime.at("%-d %b, ", fetched))
    return words + ". No new forecast could be fetched" if failed else words


class Service:
    def __init__(self, app):
        from gi.repository import Gio
        self.app = app
        self.panel = app.parts.get("panel")
        self.on = False
        self.place = self.data = None
        self.listeners = []                 # called when there is something else to show
        self.job = self.process = None
        self.failed = 0                     # looks in a row that did not work
        self.waiting = False                # for a network
        self.soon = self.lock_watch = 0
        self.button = self.card = None
        self.apps = Gio.AppInfoMonitor.get()        # the extra comes or goes: its .desktop file does
        self.apps.connect("changed", lambda *_a: state.installed() != self.there and self.settle())
        shellconf.watch(self.on_choices)
        action = Gio.SimpleAction.new("weather", None)
        action.connect("activate", lambda *_a: self.open())
        app.add_action(action)
        self.settle(first=SIGNED_IN)

    # ---- on and off ----
    def settle(self, first=0):
        """As the switch and the place say, and whether the extra is there. FIRST: seconds until a look that is due."""
        values = shellconf.values()
        self.there = state.installed()
        self.on = self.there and shellconf.is_true(values.get(state.KEY) or "true")
        self.fahrenheit = state.fahrenheit(values.get(state.UNITS_KEY))
        place = state.place(values) if self.there else None
        moved = place is not None and self.place is not None and place.where != self.place.where
        self.place = place
        self.data = state.read(place.where) if place else None
        if not self.there or moved:
            self.stop()
            if not self.there and self.card is not None:
                self.card.close(animate=False)
        if not self.on:
            self.stop()
        elif self.place is not None:
            self.arm(first)
        self.say()

    def stop(self):
        checkin.cancel(self.job)
        self.job, self.failed = None, 0
        self.wait_for_network(False)
        self.wait_for_unlock(False)
        if self.process is not None:
            self.process.force_exit()
            self.process = None

    def on_choices(self, keys):
        if keys & {state.KEY, state.PLACE_KEY, state.UNITS_KEY}:
            self.settle()

    # ---- when ----
    def age(self):
        return max(0, time.time() - self.data["fetched"]) if self.data else 1 << 30

    def arm(self, first=0):
        """The next look: half an hour after the last, FIRST seconds from now at the soonest."""
        left = max(first, EVERY - self.age())
        if left <= 0:
            self.on_due()
        else:
            self.again(left)

    def again(self, seconds):
        checkin.cancel(self.job)
        self.job = checkin.after(seconds, WINDOW, self.on_due, name="weather")

    def on_due(self):
        from . import drives
        from .dailypicture import network
        self.job = None
        if not self.on or self.process is not None or self.place is None:
            return False
        if drives.locked():
            self.wait_for_unlock(True)      # and no timer until then
            return False
        why = "saving" if checkin.read_power_state() == "saving" else network()
        if why:
            self.wait_for_network(why == "offline")
            self.again(EVERY)
            self.say()                      # the last forecast's word for this hour
        else:
            self.look()
        return False

    def wait_for_network(self, on):
        from . import quick
        if on != self.waiting:
            self.waiting = on
            (quick.status().listen if on else quick.status().unlisten)(self.on_network)
        if not on and self.soon:
            from gi.repository import GLib
            GLib.source_remove(self.soon)
            self.soon = 0

    def on_network(self):
        from gi.repository import GLib
        from .dailypicture import network
        if network() != "offline" and not self.soon:
            def go():
                self.soon = 0
                self.wait_for_network(False)
                self.on_due()
                return False
            self.soon = GLib.timeout_add_seconds(ONLINE, go)

    def wait_for_unlock(self, on):
        from gi.repository import Gio
        from .drives import LOCK
        if on and not self.lock_watch:
            self.lock_watch = Gio.bus_watch_name(Gio.BusType.SESSION, LOCK, Gio.BusNameWatcherFlags.NONE, None, self.on_unlocked)
        elif not on and self.lock_watch:
            Gio.bus_unwatch_name(self.lock_watch)
            self.lock_watch = 0

    def on_unlocked(self, *_args):
        from gi.repository import GLib

        def go():
            if self.lock_watch and self.job is None:
                self.wait_for_unlock(False)
                self.on_due()               # (locked again meanwhile: it waits again)
            return False
        GLib.timeout_add_seconds(UNLOCKED, go)

    # ---- the program ----
    def look(self):
        from gi.repository import Gio, GLib
        try:
            process = Gio.Subprocess.new(["nice", "-n", "10", state.PROGRAM, "look", "%.2f" % self.place.lat,
                                          "%.2f" % self.place.lon], Gio.SubprocessFlags.STDOUT_SILENCE)
        except GLib.Error as e:
            log(e.message)
            self.looked(False)
            return
        self.process = process
        process.wait_async(None, self.on_ended)
        self.say()

    def on_ended(self, process, result):
        try:
            process.wait_finish(result)
            worked = process.get_if_exited() and process.get_exit_status() == 0
        except Exception:                   # noqa: BLE001
            worked = False
        if self.process is process:         # (else: another place was chosen, or it is off)
            self.process = None
            self.looked(worked)

    def looked(self, worked):
        self.data = state.read(self.place.where)
        if worked and self.data:
            self.failed = 0
            wait = EVERY
        else:
            self.failed += 1
            wait = min(LONGEST, TRY_AGAIN << min(self.failed - 1, 8))
        if self.on:
            self.again(wait)
        self.say()

    def asked(self):
        """Somebody looks at it now: a forecast that is not new is asked for again, on any network."""
        if self.there and self.place is not None and self.process is None and self.age() > OLD:
            checkin.cancel(self.job)
            self.job = None
            self.look()

    # ---- what is shown ----
    def say(self):
        if self.button is None and self.on and self.panel is not None:
            self.button = _make_button(self)
            self.panel.set_weather(self.button)
        if self.button is not None:
            self.button.fill()
            self.panel.show_weather()
        for listener in list(self.listeners):
            listener()

    def now(self):
        return state.now(self.data) if self.data else None

    def nothing(self):
        """What is said without a forecast."""
        if self.place is None:
            return "Choose a place in Settings to see its weather."
        if self.process is not None:
            return "Fetching the forecast…"
        return "No forecast yet. It comes as soon as there is a connection."

    def open(self):
        if not self.there:
            return
        if self.card is None:
            self.card = _make_card(self)
        button = self.button
        self.card.toggle(button if button is not None and button.get_mapped() else None)


# ----------------------------------------------------------------- the button --
def _make_button(service):
    from gi.repository import Gtk
    from . import popup

    class Button(Gtk.Button):
        def __init__(self):
            super().__init__(valign=Gtk.Align.CENTER)
            for name in ("panel-button", "weather"):
                self.get_style_context().add_class(name)
            self.set_no_show_all(True)
            self.px = 24
            box = Gtk.Box(spacing=8)
            self.image = Gtk.Image()
            self.lines = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
            self.temperature, self.word = Gtk.Label(xalign=0), Gtk.Label(xalign=0)
            self.temperature.get_style_context().add_class("clock-time")
            self.word.get_style_context().add_class("clock-date")
            self.lines.pack_start(self.temperature, False, False, 0)
            self.lines.pack_start(self.word, False, False, 0)
            box.pack_start(self.image, False, False, 0)
            box.pack_start(self.lines, False, False, 0)
            self.add(box)
            box.show_all()
            self.connect("clicked", lambda _b: service.open())

        def wanted(self):
            return service.on

        def set_icon_size(self, px):
            self.px = px
            self.image.set_pixel_size(px)

        def set_compact(self, on):
            """A narrow screen: the picture and the temperature."""
            self.word.set_visible(not on)

        def fill(self):
            now = service.now()
            if now is None:
                icon, temperature, word = "kite-weather", "Weather", "Fetching…" if service.process else "No forecast"
                tip = service.nothing()
            else:
                icon, temperature, word = now["icon"], state.degrees(now["c"], service.fahrenheit), now["word"]
                tip = "%s: %s, %s\n%s" % (service.place.name, temperature, word[0].lower() + word[1:],
                                          state.line(service.data, clock_words))
            self.image.set_from_icon_name(icon, Gtk.IconSize.LARGE_TOOLBAR)
            self.image.set_pixel_size(self.px)
            self.temperature.set_text(temperature)
            self.word.set_text(word)
            popup.set_tip(self, tip)

    return Button()


# ------------------------------------------------------- the forecast's parts --
def _parts():
    """The widgets that Card and Strip are made of."""
    from gi.repository import Gtk, Pango

    def label(cls, x=0.0, cut=False):
        made = Gtk.Label(xalign=x)
        made.get_style_context().add_class(cls)
        if cut:
            made.set_ellipsize(Pango.EllipsizeMode.END)
        return made

    def picture(px):
        made = Gtk.Image()
        made.set_pixel_size(px)
        return made

    def show(image, name, word):
        image.set_from_icon_name(name, Gtk.IconSize.DND)
        image.get_accessible().set_name(word)
        image.set_tooltip_text(word)

    class Hours(Gtk.Box):
        """The next hours, side by side."""

        def __init__(self):
            super().__init__(homogeneous=True)
            self.get_style_context().add_class("weather-hours")
            self.columns = []
            for _i in range(HOURS):
                box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
                parts = label("weather-small", 0.5), picture(24), label("weather-degrees", 0.5), label("weather-chance", 0.5)
                for part in parts:
                    box.pack_start(part, False, False, 0)
                self.pack_start(box, True, True, 0)
                self.columns.append((box, parts))

        def fill(self, data, f):
            rows = state.coming(data, HOURS)
            for i, (box, (when, image, warm, chance)) in enumerate(self.columns):
                box.set_opacity(1.0 if i < len(rows) else 0.0)
                if i < len(rows):
                    row = rows[i]
                    when.set_text(hour_words(state.local(data, row["t"])))
                    show(image, row["icon"], row["word"])
                    warm.set_text(state.degrees(row["c"], f))
                    chance.set_text(chance_words(row["p"]))

    class Days(Gtk.Grid):
        """The coming days, one under the other."""

        def __init__(self, count):
            super().__init__(column_spacing=12)
            self.get_style_context().add_class("weather-days")
            self.rows = []
            for i in range(count):
                parts = label("weather-day", cut=True), label("weather-chance", 1.0), picture(24), \
                    label("weather-low", 1.0), label("weather-degrees", 1.0)
                parts[0].set_hexpand(True)
                for x, part in enumerate(parts):
                    self.attach(part, x, i, 1, 1)
                self.rows.append(parts)

        def fill(self, data, f):
            rows = state.days(data, len(self.rows))
            for i, parts in enumerate(self.rows):
                for part in parts:
                    part.set_visible(i < len(rows))
                if i < len(rows):
                    row = rows[i]
                    when = state.local(data, row["t"] + 43200)
                    parts[0].set_text("Today" if i == 0 else when.strftime("%A"))
                    parts[1].set_text(chance_words(row["p"]))
                    show(parts[2], row["icon"], row["word"])
                    parts[3].set_text(state.degrees(row["lo"], f))
                    parts[4].set_text(state.degrees(row["hi"], f))

    return label, picture, show, Hours, Days


def chance_words(chance):
    return "%d %%" % state.whole(chance) if chance is not None and chance >= CHANCE else ""


def reach(now, f):
    """"High 31° · Low 26°"."""
    return "" if now["hi"] is None else "High %s · Low %s" % (state.degrees(now["hi"], f), state.degrees(now["lo"], f))


# ------------------------------------------------------------------ the pop-up --
def _make_card(service):
    from gi.repository import Gtk
    from . import popup, quick
    label, picture, show, Hours, Days = _parts()

    def upright(*children, spacing=0):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing, valign=Gtk.Align.CENTER)
        for child in children:
            box.pack_start(child, False, False, 0)
        return box

    class Card(popup.Popup):
        name = "weather"
        never_shade = True
        centred = True                      # opened from Start in the tablet layout, where there is no button

        def build(self):
            self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            self.where = label("weather-place", cut=True)
            self.region = label("weather-small", cut=True)
            self.nothing = label("weather-line")
            self.nothing.set_line_wrap(True)
            self.nothing.set_max_width_chars(40)
            self.image = picture(64)
            self.temperature, self.word = label("weather-now"), label("weather-word")
            self.reach, self.feels = label("weather-small", 1.0), label("weather-small", 1.0)
            head = Gtk.Box(spacing=14)
            head.get_style_context().add_class("weather-head")
            head.pack_start(self.image, False, False, 0)
            head.pack_start(upright(self.temperature, self.word), False, False, 0)
            head.pack_end(upright(self.feels, self.reach, spacing=4), False, False, 0)
            self.line = label("weather-line")
            self.line.set_line_wrap(True)
            self.line.set_max_width_chars(44)
            self.tiles = []
            tiles = Gtk.Box(homogeneous=True, spacing=8)
            tiles.get_style_context().add_class("weather-tiles")
            for name in ("Humidity", "Wind", "Rain chance"):
                title, value = label("weather-small"), label("weather-value")
                title.set_text(name)
                tile = upright(title, value)
                tile.get_style_context().add_class("weather-tile")
                tiles.pack_start(tile, True, True, 0)
                self.tiles.append(value)
            self.hours, self.days = Hours(), Days(DAYS)
            self.forecast = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            for part in (head, self.line, tiles, self.hours, self.days):
                self.forecast.pack_start(part, False, False, 0)
            self.foot = label("weather-foot")
            self.foot.set_line_wrap(True)
            self.foot.set_max_width_chars(48)
            link = Gtk.Button()
            link.get_style_context().add_class("link-row")
            link.add(Gtk.Label(label="Weather settings", xalign=0))
            link.connect("clicked", lambda _b: (self.close(), quick.run(SETTINGS)))
            for part in (self.where, self.region, self.nothing, self.forecast, self.foot, link):
                self.box.pack_start(part, False, False, 0)
            self.box.show_all()
            for part in (self.region, self.nothing, self.forecast, self.foot):
                part.set_no_show_all(True)
            return self.box

        def shown(self):
            service.listeners.append(self.fill)
            self.fill()
            service.asked()

        def hidden(self):
            service.listeners.remove(self.fill)

        def fill(self):
            now, data, f = service.now(), service.data, service.fahrenheit
            place = service.place
            self.where.set_text(place.name if place else "Weather")
            self.region.set_text(place.region if place else "")
            self.region.set_visible(bool(place and place.region))
            for part in (self.forecast, self.foot):
                part.set_visible(now is not None)
            self.nothing.set_visible(now is None)
            if now is None:
                self.nothing.set_text(service.nothing())
                return
            show(self.image, now["icon"], now["word"])
            self.temperature.set_text(state.degrees(now["c"], f))
            self.word.set_text(now["word"])
            self.feels.set_text("Feels like %s" % state.degrees(now["f"], f))
            self.reach.set_text(reach(now, f))
            self.line.set_text(state.line(data, clock_words) + ".")
            for tile, words in zip(self.tiles, ("%d %%" % state.whole(now["h"]), state.wind(now["w"], f),
                                                "–" if now["p"] is None else "%d %%" % state.whole(now["p"]))):
                tile.set_text(words)
            self.hours.fill(data, f)
            self.days.fill(data, f)
            self.foot.set_text("%s. Forecast: Open-Meteo.com%s" % (
                updated(data["fetched"], service.failed > 0),
                ". Now: airport %s, NOAA" % now["station"] if now["station"] else ""))
            self.fit()

        def fit_room(self):
            super().fit_room()
            self.fit()

        def fit(self):
            """As many days as there is room for (a low screen, large text)."""
            for n in range(DAYS, 1, -1):
                for i, parts in enumerate(self.days.rows):
                    for part in parts:
                        part.set_visible(i < n and bool(parts[0].get_text()))
                if self.box.get_preferred_height()[1] <= getattr(self, "room", 1 << 20) - 32:
                    break

    return Card(service.app)


# --------------------------------------------------------- with the notifications --
def make_strip(resized):
    """The card over the notifications in the tablet layout, or None before the module has started. RESIZED(): it was
    folded or unfolded."""
    return _make_strip(_service, resized) if _service is not None else None


def _make_strip(service, resized):
    from gi.repository import Gtk
    label, picture, show, Hours, Days = _parts()

    class Strip(Gtk.Box):
        def __init__(self):
            super().__init__(orientation=Gtk.Orientation.VERTICAL)
            for name in ("kite-subcard", "kite-weather-strip"):
                self.get_style_context().add_class(name)
            self.set_no_show_all(True)
            self.unfolded = False
            self.image = picture(40)
            self.temperature, self.word = label("weather-now"), label("weather-word", cut=True)
            self.where, self.reach = label("weather-small", 1.0, cut=True), label("weather-small", 1.0)
            self.arrow = picture(16)
            left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
            left.pack_start(self.word, False, False, 0)
            self.line = label("weather-small", cut=True)
            left.pack_start(self.line, False, False, 0)
            right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
            right.pack_start(self.where, False, False, 0)
            right.pack_start(self.reach, False, False, 0)
            box = Gtk.Box(spacing=12)
            for part, wide in ((self.image, False), (self.temperature, False), (left, True), (right, False), (self.arrow, False)):
                box.pack_start(part, wide, wide, 0)
            self.head = Gtk.Button()
            self.head.get_style_context().add_class("weather-strip-head")
            self.head.add(box)
            self.head.connect("clicked", lambda _b: self.unfold(not self.unfolded))
            self.pack_start(self.head, False, False, 0)
            self.more = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            self.more.get_style_context().add_class("weather-more")
            self.hours, self.days = Hours(), Days(STRIP_DAYS)
            self.foot = label("weather-foot")
            self.foot.set_line_wrap(True)
            for part in (self.hours, self.days, self.foot):
                self.more.pack_start(part, False, False, 0)
            self.pack_start(self.more, False, False, 0)
            self.head.show_all()
            self.more.show_all()
            self.unfold(False, tell=False)

        def unfold(self, on, tell=True):
            self.unfolded = on
            self.more.set_visible(on)
            self.arrow.set_from_icon_name("pan-up-symbolic" if on else "pan-down-symbolic", Gtk.IconSize.MENU)
            self.head.get_accessible().set_name("Weather: %s" % ("show less" if on else "show the next hours and days"))
            if tell:
                resized()

        def begin(self):
            """The shade or the pop-up opens with it: folded, and up to date. False: the weather is off."""
            self.unfold(False, tell=False)
            if self.fill not in service.listeners:
                service.listeners.append(self.fill)
            self.fill()
            service.asked()
            return self.get_visible()

        def end(self):
            if self.fill in service.listeners:
                service.listeners.remove(self.fill)

        def fill(self):
            now, f = service.now(), service.fahrenheit
            was = self.get_visible()
            self.set_visible(service.on and now is not None)
            if now is not None:
                show(self.image, now["icon"], now["word"])
                self.temperature.set_text(state.degrees(now["c"], f))
                self.word.set_text(now["word"])
                self.line.set_text(state.line(service.data, clock_words))
                self.where.set_text(service.place.name)
                self.reach.set_text(reach(now, f))
                self.hours.fill(service.data, f)
                self.days.fill(service.data, f)
                self.foot.set_text("%s. Forecast: Open-Meteo.com" % updated(service.data["fetched"], service.failed > 0))
            if was != self.get_visible():
                resized()

        def height(self):
            """What it takes from the notifications' room."""
            return self.get_preferred_height()[1] if self.get_visible() else 0

    return Strip()


_service = None


def start(app):
    global _service
    _service = Service(app)
    return _service


def stop(_app):
    if _service is not None:
        _service.stop()
