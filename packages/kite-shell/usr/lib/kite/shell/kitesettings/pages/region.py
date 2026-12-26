"""Settings > Region and language: your language, the formats of dates,
numbers and money, the clock's and the calendar's ways, and the language of
the whole computer (the login screen, new accounts).

Your language and formats are written to ~/.config/kite/locale.conf and
take effect the next time you sign in (locales.py says who reads what); the
page has the button for it. Every language Debian knows is offered. One this
computer does not have ready is made ready first by kite-language, as root
(an administrator's password); so are the letters and the translations it
lacks, from the internet.

The clock's 12 or 24 hours (GSettings clock-format), the order of its short
date and the calendar's first day (kite-shell-config kite-shell date_order,
week_start) change the taskbar at once, and follow a region that is chosen.
Nothing here runs while the page is hidden, but a language being made ready
is finished.
"""
import datetime
import os

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

import kiteui  # noqa: E402

from .. import locales, util, widgets  # noqa: E402
from ..page import BasePage  # noqa: E402

SCHEMA = "org.gnome.desktop.interface"
ACCOUNTS = "org.freedesktop.Accounts"


def interface_settings():
    source = Gio.SettingsSchemaSource.get_default()
    if source is None or source.lookup(SCHEMA, True) is None:
        return None
    return Gio.Settings.new(SCHEMA)


class Page(BasePage):
    id = "region"
    title = "Region and language"
    icon = "globe-symbolic"
    keywords = ("language", "region", "locale", "country", "formats", "date format", "number format",
                "currency", "money", "decimal", "24 hour", "12 hour", "clock", "translation", "translate",
                "first day of the week")
    rows = (("language", "Language", "display language translation add a language letters fonts"),
            ("formats", "Regional format", "region country dates numbers money currency decimal measurement metric"),
            ("time-format", "Time format", "24 hour 12 hour am pm clock"),
            ("date-order", "Short date", "date order day month year clock taskbar format"),
            ("week-start", "First day of the week", "calendar monday sunday saturday"),
            ("login", "Login screen and new accounts", "system language whole computer"))

    def build(self):
        self.known = {}             # locale -> (its own words, English words)
        self.ready = set()          # the ones this computer can use now
        self.choice = {}
        self.lacks = []             # letters and translations to fetch
        self.busy = False
        self.settings = interface_settings()
        self.message = Gtk.Box()
        widgets.show(self.message, False)

        self.language_button = widgets.shrinkable(kiteui.pill_button("…", compact=True), 18)
        self.language_button.connect("clicked", self.on_language)
        self.formats_button = widgets.shrinkable(kiteui.pill_button("…", compact=True), 18)
        self.formats_button.connect("clicked", self.on_formats)
        card = kiteui.Card()
        card.add_row(self.row("language", "Brave, OnlyOffice and other apps use it where they are translated. "
                              "KiteOS itself is in English only.", self.language_button, icon="globe-symbolic"))
        self.formats_row = self.row("formats", "Dates, numbers and money", self.formats_button,
                                    icon="accessories-calculator-symbolic")
        card.add_row(self.formats_row)
        self.lacks_button = kiteui.pill_button("Get", compact=True)
        self.lacks_button.connect("clicked", self.on_lacks)
        self.lacks_row = kiteui.Row("Something is missing for this language", "", icon="dialog-warning-symbolic",
                                    control=self.lacks_button)
        card.add_row(self.lacks_row)
        self.spinner = Gtk.Spinner()
        self.work_row = kiteui.Row("Making the language ready", "", icon=self.spinner)
        card.add_row(self.work_row)
        self.out_button = kiteui.pill_button("Sign out", compact=True)
        self.out_button.connect("clicked", self.on_sign_out)
        self.out_row = kiteui.Row("Sign out to use it", "Apps start with the new language and formats the next "
                                  "time you sign in.", icon="system-log-out-symbolic", control=self.out_button)
        card.add_row(self.out_row)
        for row in (self.lacks_row, self.work_row, self.out_row):
            widgets.show(row, False)
        self.language_section = widgets.section("Language and region", card, widgets.note(
            "To type in another language, add its keyboard layout on the Keyboard page."))

        today = datetime.date.today()
        self.time_drop = widgets.dropdown((("24h", "24-hour (13:00)"), ("12h", "12-hour (1:00 pm)")), None,
                                          self.on_time_format)
        self.date_drop = widgets.dropdown(
            [(order, "%s (%s)" % (locales.short_date(order, today.year, today.month, today.day), words))
             for order, words in (("dmy", "day first"), ("mdy", "month first"), ("ymd", "year first"))],
            None, self.on_date_order)
        self.week_drop = widgets.dropdown((("", "As the region has it"), ("monday", "Monday"), ("sunday", "Sunday"),
                                           ("saturday", "Saturday")), None, self.on_week_start)
        clock = kiteui.Card()
        clock.add_row(self.row("time-format", "On the taskbar and the lock screen", self.time_drop,
                               icon="preferences-system-time-symbolic"))
        clock.add_row(self.row("date-order", "Under the time on the taskbar", self.date_drop,
                               icon="office-calendar-symbolic"))
        clock.add_row(self.row("week-start", "In the taskbar's calendar", self.week_drop,
                               icon="view-list-symbolic"))
        self.clock_section = widgets.section("Clock and calendar", clock)

        self.login_value = kiteui.label("", "kite-muted", ellipsize=True)
        self.login_value.set_max_width_chars(26)
        self.login_button = kiteui.pill_button("Use mine", compact=True)
        self.login_button.connect("clicked", self.on_login)
        login = kiteui.Card()
        login.add_row(self.row("login", "The login screen and new accounts use it. Changing it asks for an "
                               "administrator's password.", widgets.buttons(self.login_value, self.login_button),
                               icon="computer-symbolic", title="Language of this computer"))
        self.login_section = widgets.section("Whole computer", login)
        return widgets.column(self.message, self.language_section, self.clock_section, self.login_section)

    # ------------------------------------------------------------ life cycle --
    def shown(self):
        self.reread()

    def reread(self):
        self.show_clock()
        self.later(self.gather, self.fill)

    def gather(self):
        choice = locales.read_choice()
        formats = choice.get("LC_TIME") or choice.get("LANG")
        ready = set(locales.installed())
        return {"known": self.known or locales.known(), "ready": ready, "choice": choice,
                "examples": locales.format_examples(formats) if formats in ready else None,
                "system": locales.system_language(), "order": locales.date_order(), "week": locales.week_start(),
                "pending": locales.pending()}

    def fill(self, info):
        self.known, self.ready, self.choice = info["known"], info["ready"], info["choice"]
        language, formats = self.choice.get("LANG", ""), self.choice.get("LC_TIME", "")
        widgets.button_words(self.language_button, self.words(language))
        widgets.button_words(self.formats_button, self.words(formats))
        examples = info["examples"]
        self.formats_row.set_subtitle("%s · %s · %s · weeks begin on %s" % (
            locales.apart(examples["date"]), examples["number"], locales.apart(examples["money"]),
            examples["week"].capitalize())
            if examples else "Dates, numbers and money")
        self.login_value.set_text(self.words(locales.normalise(info["system"]) or ""))
        self.date_drop.set_quietly(info["order"])
        self.week_drop.set_quietly(info["week"])
        widgets.show(self.out_row, info["pending"] and not self.busy)
        self.allow()
        if language and language in self.ready and not self.busy:
            self.later(lambda: locales.missing(language, formats), self.show_lacks, extra=True)
        else:
            self.show_lacks([])

    def allow(self):
        """The buttons rest while a language is made ready."""
        language = self.choice.get("LANG", "")
        for button in (self.language_button, self.formats_button):
            button.set_sensitive(bool(self.known) and not self.busy)
        self.login_button.set_sensitive(language in self.ready and not self.busy
                                        and language != locales.normalise(locales.system_language()))

    def show_lacks(self, items):
        self.lacks = items
        words = locales.missing_words(items) if items else ""
        if items:
            self.lacks_row.set_subtitle("%s can be fetched from the internet." % (words[0].upper() + words[1:]))
        widgets.show(self.lacks_row, bool(items) and not self.busy)

    def words(self, name):
        if not name:
            return "English (computer default)"      # C.UTF-8: untranslated, ISO-like formats
        own, _english = self.known.get(name) or (None, None)
        return own if own and self.can_draw(own) else self.english(name)

    def english(self, name):
        return self.known[name][1] if name in self.known else locales.fallback_words(name)

    def can_draw(self, text):
        """The fonts here have these letters (else a row of boxes)."""
        if text.isascii():
            return True
        layout = self.language_button.create_pango_layout(text)
        return layout.get_unknown_glyphs_count() == 0

    def say(self, text, kind=None):
        for child in self.message.get_children():
            self.message.remove(child)
        if text:
            self.message.pack_start(kiteui.banner(text, kind), True, True, 0)
        widgets.show(self.message, bool(text))

    # ----------------------------------------------------------------- choices --
    def choose(self, title, current):
        """One of all languages. What people look for is there in three ways:
        its own name, the English one, the code."""
        items = []
        for name, (own, english) in self.known.items():
            items.append((name, locales.label_for((own if self.can_draw(own) else english, english))))
        # the ones this computer has ready come first, then by the alphabet
        items.sort(key=lambda item: (item[0] not in self.ready, self.known[item[0]][1].lower()))
        return widgets.choose_from_list(self.window, title, items, current,
                                        placeholder="Search for a language or country")

    def write(self, **choice):
        try:
            locales.write_choice(**choice)
        except OSError as e:
            kiteui.message(self.window, "The choice could not be saved", str(e), error=True)
            return False
        return True

    def on_language(self, _button):
        picked = self.choose("Language", self.choice.get("LANG"))
        if not picked or picked == self.choice.get("LANG"):
            return
        # The formats stay what they were (Windows keeps the two apart as
        # well); where none were ever set they go with the language.
        formats = self.choice.get("LC_TIME")
        formats = formats if formats in self.ready else None
        self.with_ready(picked, formats or picked, lambda: self.use_language(picked, formats))

    def use_language(self, picked, formats):
        if not self.write(language=picked, formats=formats or picked):
            return
        self.tell_accounts(picked)
        if formats:
            self.refill()
        else:
            self.follow_region(picked)

    def on_formats(self, _button):
        picked = self.choose("Regional format", self.choice.get("LC_TIME"))
        if not picked or picked == self.choice.get("LC_TIME"):
            return
        self.with_ready(picked, picked, lambda: self.use_formats(picked), is_format=True)

    def use_formats(self, picked):
        if self.write(formats=picked):
            self.follow_region(picked)

    def follow_region(self, picked):
        """The taskbar's clock and calendar take the region's own ways, as in
        Windows; each can be changed below."""
        def got(examples):
            self.on_date_order(examples["order"])
            self.on_week_start("")
            if self.settings is not None:
                self.settings.set_string("clock-format", examples["clock"])
            self.show_clock()
            self.refill()
        kiteui.run_async(lambda: locales.format_examples(picked), got)

    def refill(self):
        if self.on_screen:
            self.later(self.gather, self.fill)

    def with_ready(self, name, formats, then, is_format=False):
        """THEN() once the language NAME can be used here: at once, or when
        the person has said yes and kite-language has made it ready."""
        self.say(None)
        if name in self.ready:
            then()
            return

        def ask(items):
            text = "“%s” is not ready on this computer yet. KiteOS makes it ready first, which can take a minute " \
                   "and asks for an administrator's password." % self.words(name)
            if items:
                words = locales.missing_words(items)
                text += "\n\n%s%s come%s from the internet." % (
                    words[0].upper(), words[1:], "" if len(items) > 1 or items[0]["kind"] == "letters" else "s")
            if kiteui.confirm(self.window, "Add this %s?" % ("format" if is_format else "language"), text,
                              ok="Add"):
                self.work(locales.Work("add", name, formats), then)
        self.later(lambda: locales.missing(name, formats), ask)

    def work(self, job, then=None, well=None):
        """Run JOB (kite-language as root) and show how it goes. The page may
        be left meanwhile and the window closed: the choice is kept when the
        language is ready."""
        self.busy = True
        app = self.window.get_application() if self.window is not None else None
        if app is not None:
            app.hold()
        self.say(None)
        self.allow()
        widgets.show(self.lacks_row, False)
        widgets.show(self.out_row, False)
        self.work_row.title.set_text("Making the language ready")
        self.work_row.set_subtitle("An administrator's password is asked for")
        widgets.show(self.work_row)
        self.spinner.start()

        def told(kind, words):
            if kind == "step":
                self.step = words
                self.work_row.set_subtitle(words)
            else:
                self.work_row.set_subtitle("%s: %s %%" % (self.step, words))
            return False

        def done(result):
            self.busy = False
            if app is not None:
                app.release()
            self.spinner.stop()
            widgets.show(self.work_row, False)
            went_well, words = result
            if went_well:
                if words:
                    self.say("%s. The language itself is ready; try again when the internet is there." % words,
                             "warning")
                elif well:
                    self.say(well)
                if then is not None:
                    then()
            else:
                self.say("Nothing was changed. %s" % words if words else "Nothing was changed.",
                         "error" if words else None)
            self.allow()
            self.refill()

        def failed(error):
            done((False, str(error)))

        self.step = "Working"
        kiteui.run_async(lambda: job.run(lambda *a: GLib.idle_add(told, *a)), done, failed)

    def on_lacks(self, _button):
        language = self.choice.get("LANG")
        self.work(locales.Work("add", language, self.choice.get("LC_TIME") or language))

    def tell_accounts(self, language):
        """The account service hears it too: Flathub's apps take the languages
        they fetch from there. Nothing depends on it, so nothing is said."""
        def found(bus, result):
            try:
                path = bus.call_finish(result).unpack()[0]
            except GLib.Error:
                return
            bus.call(ACCOUNTS, path, ACCOUNTS + ".User", "SetLanguage", GLib.Variant("(s)", (language,)), None,
                     Gio.DBusCallFlags.NONE, 5000, None, None)
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        except GLib.Error:
            return
        bus.call(ACCOUNTS, "/org/freedesktop/Accounts", ACCOUNTS, "FindUserById",
                 GLib.Variant("(x)", (os.getuid(),)), None, Gio.DBusCallFlags.NONE, 5000, None, found)

    def on_sign_out(self, _button):
        if kiteui.confirm(self.window, "Sign out now?", "All your apps are closed. Save your work first.",
                          ok="Sign out"):
            from kiteshell import quick
            quick.sign_out()

    # ------------------------------------------------------- clock, calendar --
    def show_clock(self):
        if self.settings is not None:
            self.time_drop.set_quietly("12h" if self.settings.get_string("clock-format") == "12h" else "24h")
        else:
            self.time_drop.set_sensitive(False)

    def on_time_format(self, value):
        if self.settings is not None:
            self.settings.set_string("clock-format", value)

    def on_date_order(self, order):
        self.save(lambda: locales.set_date_order(order))

    def on_week_start(self, day):
        self.save(lambda: locales.set_week_start(day))

    # --------------------------------------------------------- whole computer --
    def on_login(self, _button):
        language = self.choice.get("LANG")
        if language and language in self.ready:
            self.work(locales.Work("computer", language, self.choice.get("LC_TIME") or language, letters=False),
                      well="The login screen and new accounts now use %s." % self.words(language))
