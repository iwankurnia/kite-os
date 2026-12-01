"""The Settings window: a side bar of pages with a search field, and the
page on its right. See page.py for what a page is.

One instance (Gtk.Application org.kiteos.Settings): `kite-settings PAGE`
while it runs hands PAGE to the running window and raises it. Other parts
can also call the action `open-page` with a page id:

    gdbus call --session --dest org.kiteos.Settings --object-path /org/kiteos/Settings \
        --method org.gtk.Actions.Activate open-page "[<'network'>]" {}

Nothing runs while the window is closed (the process exits with it), and a
page only listens to the system while it is the one on screen.
"""
import importlib
import os
import signal
import sys
import traceback

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

import kiteui  # noqa: E402

from . import PAGES, search, widgets  # noqa: E402
from .page import BasePage  # noqa: E402

APP_ID = "org.kiteos.Settings"
CSS = os.environ.get("KITE_SETTINGS_CSS", "/usr/share/kite/shell/settings.css")
USAGE = """kite-settings [PAGE]

Open KiteOS Settings, on PAGE when one is named. A window that is already
open is raised and shown on that page.

Pages: %s

  -h, --help    this text
  --list        the page ids, one per line"""


def log(text):
    print("kite-settings: %s" % text, file=sys.stderr)


class BrokenPage(BasePage):
    """Stands in for a page whose file could not even be loaded."""

    def __init__(self, window, name, error):
        super().__init__(window)
        self.id = name
        self.title = name.capitalize()
        self.icon = "dialog-warning-symbolic"
        self.error = error

    def build(self):
        return widgets.error_card("This page could not be loaded.", self.error)


def load_pages(window):
    """One Page object per name in PAGES; a page that fails to load is
    replaced by a stand-in, so the others still work."""
    pages = []
    for name in PAGES:
        try:
            module = importlib.import_module("kitesettings.pages." + name)
            page = module.Page(window)
            if page.id != name:
                raise ValueError("the page's id is %r, not %r" % (page.id, name))
        except Exception:                                   # a broken page must not take the window down
            log("page %s did not load:\n%s" % (name, traceback.format_exc()))
            page = BrokenPage(window, name, traceback.format_exc(limit=1).strip().splitlines()[-1])
        pages.append(page)
    return pages


def fit_to_screen(width, height):
    """The default window size, cut down to fit a small or scaled screen: the
    taskbar (40 px) and a little air are left free."""
    try:
        display = Gdk.Display.get_default()
        area = (display.get_primary_monitor() or display.get_monitor(0)).get_geometry()
        return min(width, area.width - 24), min(height, area.height - 40 - 28)
    except (AttributeError, TypeError):
        return width, height


class SettingsWindow(kiteui.Window):
    def __init__(self, app):
        super().__init__(application=app, title="Settings", default_size=fit_to_screen(1040, 680))
        self.set_icon_name("preferences-system")
        self.set_size_request(720, 480)
        kiteui.add_class(self, "kite-settings")
        self.pages = {}                 # id -> page
        self.order = []                 # ids of the pages the side bar lists
        self.built = {}                 # id -> the page's scroller in the stack
        self.current = None
        self.filling = False

        for page in load_pages(self):
            try:
                listed = bool(page.available())
            except Exception:
                log("%s.available():\n%s" % (page.id, traceback.format_exc()))
                listed = True
            self.pages[page.id] = page
            if listed:
                self.order.append(page.id)
        self.index = search.build_index([self.pages[i] for i in self.order])

        body = Gtk.Box()
        self.add(body)

        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        kiteui.add_class(side, "kite-settings-side")
        side.set_size_request(232, -1)
        self.search = kiteui.search_entry("Search settings")
        self.search.set_margin_top(12)
        self.search.set_margin_start(12)
        self.search.set_margin_end(12)
        self.search.connect("search-changed", self.on_search)
        self.search.connect("activate", self.on_search_enter)
        self.search.connect("stop-search", lambda *_: self.search.set_text(""))
        side.pack_start(self.search, False, False, 0)
        self.sidebar = Gtk.ListBox()
        kiteui.add_class(self.sidebar, "kite-sidebar")
        self.sidebar.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.sidebar.connect("row-selected", self.on_row_selected)
        self.sidebar.connect("row-activated", self.on_row_activated)
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroller.add(self.sidebar)
        side.pack_start(scroller, True, True, 0)
        self.no_hits = kiteui.label("Nothing found", "kite-muted", xalign=0.5)
        self.no_hits.set_no_show_all(True)
        self.no_hits.set_margin_bottom(12)
        side.pack_start(self.no_hits, False, False, 0)
        body.pack_start(side, False, False, 0)
        # No line between the side bar and the page, as in Windows 11's
        # Settings: space separates them (a line would also stop short of the
        # top now that the title bar has no line under it).

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(120)
        self.stack.set_hexpand(True)
        body.pack_start(self.stack, True, True, 0)

        self.fill_sidebar(search.search(self.index, ""))
        self.connect("key-press-event", self.on_key)
        self.connect("delete-event", self.on_close)
        body.show_all()
        self.header.show_all()

    # -------------------------------------------------------------- side bar --
    def fill_sidebar(self, hits):
        """The side bar's rows for HITS: pages, then the rows found in them."""
        self.filling = True
        for child in self.sidebar.get_children():
            self.sidebar.remove(child)
        select = None
        for hit in hits:
            page = self.pages[hit.page]
            row = Gtk.ListBoxRow()
            row.page_id, row.row_key = hit.page, hit.row
            box = Gtk.Box(spacing=12)
            if hit.row is None:
                box.pack_start(kiteui.icon_image(page.icon, 16), False, False, 0)
                box.pack_start(kiteui.label(page.title, ellipsize=True), True, True, 0)
            else:
                kiteui.add_class(row, "kite-search-hit")
                box.pack_start(kiteui.icon_image("go-next-symbolic", 16), False, False, 0)
                text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
                text.set_valign(Gtk.Align.CENTER)
                text.pack_start(kiteui.label(hit.title, ellipsize=True), False, False, 0)
                text.pack_start(kiteui.label(hit.page_title, "kite-muted", "kite-small", ellipsize=True),
                                False, False, 0)
                box.pack_start(text, True, True, 0)
            row.add(box)
            self.sidebar.add(row)
            if hit.row is None and hit.page == self.current:
                select = row
        self.sidebar.show_all()
        self.sidebar.select_row(select)
        self.no_hits.set_visible(not hits)
        self.filling = False

    def on_search(self, entry):
        self.fill_sidebar(search.search(self.index, entry.get_text()))

    def on_search_enter(self, _entry):
        rows = self.sidebar.get_children()
        if rows:
            self.show_page(rows[0].page_id, rows[0].row_key)

    def on_row_selected(self, _listbox, row):
        if row is not None and not self.filling:
            self.show_page(row.page_id, row.row_key)

    def on_row_activated(self, _listbox, row):
        # a click on the row that is already selected: jump again
        if row is not None and not self.filling and row.row_key:
            self.show_page(row.page_id, row.row_key)

    def select_in_sidebar(self, page_id):
        self.filling = True
        chosen = None
        for row in self.sidebar.get_children():
            if row.page_id == page_id and row.row_key is None:
                chosen = row
        if chosen is not None:
            self.sidebar.select_row(chosen)
        elif self.sidebar.get_selected_row() is not None and \
                self.sidebar.get_selected_row().page_id != page_id:
            self.sidebar.unselect_all()
        self.filling = False

    def on_key(self, _window, event):
        ctrl = event.state & Gdk.ModifierType.CONTROL_MASK
        if ctrl and event.keyval in (Gdk.KEY_f, Gdk.KEY_k):
            self.search.grab_focus()
            return True
        if ctrl and event.keyval in (Gdk.KEY_q, Gdk.KEY_w):
            self.close()
            return True
        if event.keyval == Gdk.KEY_Escape and self.search.get_text():
            self.search.set_text("")
            return True
        return False

    # ------------------------------------------------------------------ pages --
    def call(self, page, name):
        """Run a page's shown() or hidden(); its errors stay its own."""
        page.on_screen = name == "shown"
        try:
            getattr(page, name)()
        except Exception:
            log("%s.%s():\n%s" % (page.id, name, traceback.format_exc()))

    def build_page(self, page):
        try:
            body = page.build()
            if not isinstance(body, Gtk.Widget):
                raise TypeError("build() returned %r, not a widget" % (body,))
        except Exception:
            log("page %s did not build:\n%s" % (page.id, traceback.format_exc()))
            page.shown = page.hidden = lambda: None          # what was not built has nothing to refresh
            body = widgets.error_card("This page could not be shown.",
                                      traceback.format_exc(limit=1).strip().splitlines()[-1])
        column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        column.set_margin_top(22)
        column.set_margin_bottom(28)
        column.set_margin_start(24)
        column.set_margin_end(24)
        column.pack_start(kiteui.page_title(page.title), False, False, 0)
        column.pack_start(body, False, False, 0)
        clamp = widgets.Clamp(720)
        clamp.add(column)
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroller.add(clamp)
        scroller.column = column
        scroller.show_all()
        self.stack.add_named(scroller, page.id)
        self.built[page.id] = scroller
        return scroller

    def show_page(self, page_id, row_key=None):
        if page_id not in self.pages:
            log("there is no page called %r" % page_id)
            return False
        page = self.pages[page_id]
        if self.current != page_id:
            if self.current is not None:
                self.call(self.pages[self.current], "hidden")
            if page_id not in self.built:
                self.build_page(page)
            self.current = page_id
            self.stack.set_visible_child_name(page_id)
            self.call(page, "shown")
        self.select_in_sidebar(page_id)
        if row_key:
            GLib.idle_add(self.jump_to, page, row_key)
        return True

    def jump_to(self, page, row_key):
        """Scroll a row into view and mark it for a moment."""
        widget = page.anchors.get(row_key)
        scroller = self.built.get(page.id)
        if widget is None or scroller is None or not widget.get_mapped():
            return False
        spot = widget.translate_coordinates(scroller.column, 0, 0)
        if spot is not None:
            adj = scroller.get_vadjustment()
            adj.set_value(max(0, min(spot[1] - 60, adj.get_upper() - adj.get_page_size())))
        kiteui.add_class(widget, "kite-flash")
        GLib.timeout_add(1200, lambda: (widget.get_style_context().remove_class("kite-flash"), False)[1])
        return False

    def show_first(self):
        if self.current is None and self.order:
            self.show_page(self.order[0])

    def on_close(self, *_):
        if self.current is not None:
            self.call(self.pages[self.current], "hidden")
            self.current = None
        return False


class Settings(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.window = None

    def do_startup(self):
        Gtk.Application.do_startup(self)
        kiteui.init("kite-settings", extra_css=CSS)
        action = Gio.SimpleAction.new("open-page", GLib.VariantType.new("s"))
        action.connect("activate", lambda _a, page: self.open(page.get_string()))
        self.add_action(action)
        for sig in (signal.SIGTERM, signal.SIGINT):
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, self.on_signal)

    def on_signal(self):
        for window in Gtk.Window.list_toplevels():     # an open dialog has its own loop: close it first
            if window is not self.window:
                window.destroy()
        if self.window is not None:
            self.window.on_close()
        self.quit()
        return GLib.SOURCE_REMOVE

    def do_activate(self):
        self.open(None)

    def do_command_line(self, command_line):
        args = [a for a in command_line.get_arguments()[1:] if not a.startswith("-")]
        page = args[0] if args else None
        if page is not None and page not in PAGES:
            command_line.printerr_literal("kite-settings: there is no page called %s (pages: %s)\n"
                                          % (page, ", ".join(PAGES)))
            page = None
        self.open(page)
        return 0

    def open(self, page):
        if self.window is None:
            self.window = SettingsWindow(self)
            self.window.connect("destroy", self.on_destroyed)
        if page:
            self.window.show_page(page)
        self.window.show_first()
        self.window.present()
        if self.window.get_focus() is self.window.search:
            selected = self.window.sidebar.get_selected_row()
            (selected or self.window.sidebar).grab_focus()

    def on_destroyed(self, *_):
        self.window = None


def main(argv):
    args = argv[1:]
    if any(a in ("-h", "--help") for a in args):
        print(USAGE % ", ".join(PAGES))
        return 0
    if "--list" in args:
        print("\n".join(PAGES))
        return 0
    GLib.set_prgname("kite-settings")
    return Settings().run(argv)
