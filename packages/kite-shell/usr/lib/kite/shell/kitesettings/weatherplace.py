"""Settings > Appearance > Weather > Place: a city found by its name.

The extra's program asks Open-Meteo's list of places (kite-weather find
WORDS), a moment after the typing stops. Without words there is one row: the
time zone's main city, which is what the weather shows until another is chosen.
"""
import json
import subprocess

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

import kiteui  # noqa: E402
import kitetouch  # noqa: E402
from kiteshell import weatherstate  # noqa: E402

PAUSE_MS = 500
SHORTEST = 2                            # letters
FROM_ZONE = ""                          # the choice "as the time zone": weather_place is taken away
SECONDS = 30


def find(words):
    """[(what weather_place would say, name, region)], or None: it could not be asked."""
    try:
        done = subprocess.run([weatherstate.PROGRAM, "find", words], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              timeout=SECONDS, check=True)
        return [(weatherstate.write_place(p["lat"], p["lon"], p["name"], p["region"]), p["name"], p["region"])
                for p in json.loads(done.stdout.decode("utf-8"))]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return None


def choose(parent, current):
    """The new value of weather_place (FROM_ZONE: none), or None: nothing was chosen. CURRENT: the value now."""
    dialog = Chooser(parent, current)
    answer = dialog.run()
    row = dialog.list.get_selected_row()
    chosen = row.value if answer == Gtk.ResponseType.OK and row is not None else None
    dialog.end()
    return chosen


class Chooser(Gtk.Dialog):
    def __init__(self, parent, current):
        super().__init__(title="Place", transient_for=parent, modal=True, use_header_bar=True)
        self.set_default_size(*kiteui.fit_to_screen(round(420 * max(1.0, kiteui.text_scale())), 480, parent))
        kiteui.add_class(self, "kite-window")
        self.add_button("Cancel", Gtk.ResponseType.CANCEL)
        self.ok = self.add_button("Choose", Gtk.ResponseType.OK)
        kiteui.add_class(self.ok, "suggested-action")
        self.due = 0
        self.asked = None               # the words whose answer is awaited or shown
        self.gone = False
        self.current = current
        box = self.get_content_area()
        box.set_spacing(10)
        box.set_border_width(14)
        self.entry = kiteui.search_entry("Search for a city")
        box.pack_start(self.entry, False, False, 0)
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        kiteui.add_class(scroller, "kite-card", "kite-list-frame")
        self.list = Gtk.ListBox(activate_on_single_click=False)
        kiteui.add_class(self.list, "kite-choices")
        self.words = kiteui.label("", "kite-muted", wrap=True, xalign=0.5)
        self.words.set_margin_top(24)
        self.words.set_margin_start(12)
        self.words.set_margin_end(12)
        self.words.show()
        self.list.set_placeholder(self.words)
        scroller.add(self.list)
        kiteui.let_go(scroller)
        box.pack_start(scroller, True, True, 0)
        self.entry.connect("changed", self.on_changed)
        self.entry.connect("activate", self.on_enter)
        self.list.connect("row-activated", kitetouch.unless_touch(lambda *_: self.response(Gtk.ResponseType.OK)))
        kitetouch.attach(self.list, lambda _x, y: self.list.get_row_at_y(int(y)), lambda row: row.is_selected(),
                         lambda _row: self.response(Gtk.ResponseType.OK))
        self.list.connect("row-selected", lambda _l, row: self.ok.set_sensitive(row is not None))
        self.ok.set_sensitive(False)
        self.first()
        self.show_all()
        self.entry.grab_focus()

    def end(self):
        self.gone = True
        if self.due:
            GLib.source_remove(self.due)
        self.destroy()

    def fill(self, rows, words=""):
        for row in self.list.get_children():
            self.list.remove(row)
        self.words.set_text(words)
        for value, name, region in rows:
            row = Gtk.ListBoxRow()
            row.value = value
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin=8, margin_start=12, margin_end=12)
            box.pack_start(kiteui.label(name, ellipsize=True), False, False, 0)
            if region:
                box.pack_start(kiteui.label(region, "kite-muted", "kite-small", ellipsize=True), False, False, 0)
            row.add(box)
            row.show_all()
            self.list.add(row)
            if value == self.current:
                self.list.select_row(row)

    def first(self):
        """Without words: the place in use, and the time zone's."""
        zone = weatherstate.zone_place()
        rows = [(FROM_ZONE, zone.name, "The main city of your time zone")] if zone else []
        now = weatherstate.read_place(self.current)
        if now is not None:
            rows.insert(0, (self.current, now.name, now.region))
        self.fill(rows, "Type the name of a city")

    def on_changed(self, _entry):
        if self.due:
            GLib.source_remove(self.due)
            self.due = 0
        words = self.entry.get_text().strip()
        if words == self.asked:
            return
        self.asked = None
        if len(words) < SHORTEST:
            self.first()
        else:
            self.due = GLib.timeout_add(PAUSE_MS, self.ask)

    def ask(self):
        self.due = 0
        words = self.asked = self.entry.get_text().strip()
        self.fill([], "Searching…")

        def done(found):
            if self.gone or self.asked != words:
                return                  # other words are there by now
            if found is None:
                self.asked = None       # Enter asks again
                self.fill([], "The list of places cannot be reached. Check the connection, then press Enter.")
            else:
                self.fill(found, "Nothing found")
                if found:
                    self.list.select_row(self.list.get_row_at_index(0))
        kiteui.run_async(lambda: find(words), done)
        return False

    def on_enter(self, _entry):
        """Enter searches at once; with an answer there it takes the row that is marked."""
        if self.asked is not None and self.list.get_selected_row() is not None:
            self.response(Gtk.ResponseType.OK)
        elif self.asked is None and len(self.entry.get_text().strip()) >= SHORTEST:
            if self.due:
                GLib.source_remove(self.due)
            self.ask()
