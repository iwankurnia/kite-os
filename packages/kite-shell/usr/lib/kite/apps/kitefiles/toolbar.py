"""The two rows under the tabs, as in Windows 11's File Explorer.

The address row: Back, Forward, Up and Refresh as one group of compact
buttons, the path bar (the place's icon, then its parts with "›" between
them; click a part to go there, click the empty end or press Ctrl+L to type
a path) taking the free width, and the search field (a fixed 280 px, about
a quarter of the default window) at its right.

The command row: New (a menu), Cut, Copy, Paste, Rename and Delete as icon
buttons, Select (selection mode: tick boxes, for touch), then Sort, View and
"…" menus. The buttons follow the window's
actions ("win.cut" ...), so they are greyed out exactly when the action is
(nothing selected, a read-only folder)."""
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gio, GLib, GObject, Gtk, Pango  # noqa: E402

import kiteui  # noqa: E402

SORT_LABELS = (("name", "Name"), ("date", "Date modified"), ("type", "Type"), ("size", "Size"))
VIEW_LABELS = (("large", "Large icons"), ("icons", "Icons"), ("list", "List"), ("details", "Details"))
MAX_PARTS = 6
SEARCH_WIDTH = 280

# The menus' icons and keys (A4-27): the common commands carry their icon
# and every command with a key shows it at the right, as in Windows 11.
# The keys are the ones FilesWindow._key answers.
MENU_DECOR = {
    "win.open": ("document-open-symbolic", "Return"),
    "win.open-new-tab": ("tab-new-symbolic", "<Control>Return"),
    "win.open-new-window": ("window-new-symbolic", None),
    "win.cut": ("edit-cut-symbolic", "<Control>x"),
    "win.copy": ("edit-copy-symbolic", "<Control>c"),
    "win.paste": ("edit-paste-symbolic", "<Control>v"),
    "win.paste-into": ("edit-paste-symbolic", None),
    "win.duplicate": ("edit-copy-symbolic", None),
    "win.rename": ("document-edit-symbolic", "F2"),
    "win.trash": ("user-trash-symbolic", "Delete"),
    "win.delete": ("edit-delete-symbolic", "<Shift>Delete"),
    "win.restore": ("edit-undo-symbolic", None),
    "win.empty-trash": ("user-trash-symbolic", None),
    "win.properties": ("document-properties-symbolic", "<Alt>Return"),
    "win.properties-here": ("document-properties-symbolic", "<Alt>Return"),
    "win.copy-path": ("insert-link-symbolic", "<Control><Shift>c"),
    "win.open-folder": ("folder-open-symbolic", None),
    "win.extract-here": ("package-x-generic-symbolic", None),
    "win.extract-to": ("package-x-generic-symbolic", None),
    "win.wallpaper": ("preferences-desktop-wallpaper-symbolic", None),
    "win.new-text-file": ("document-new-symbolic", None),
    "win.folder-with": (None, None),
    "win.select-all": ("edit-select-all-symbolic", "<Control>a"),
    "win.start-selecting": ("object-select-symbolic", None),
    "win.done-selecting": ("object-select-symbolic", None),
    "win.reload": ("view-refresh-symbolic", "F5"),
    "win.new-folder": ("folder-new-symbolic", "<Control><Shift>n"),
    "win.new-window": ("window-new-symbolic", "<Control>n"),
    "win.bookmark": ("starred-symbolic", "<Control>d"),
    "win.terminal-here": ("utilities-terminal-symbolic", None),
    "win.terminal": ("utilities-terminal-symbolic", None),
    "win.compress": ("package-x-generic-symbolic", None),
    "win.show-contents": ("package-x-generic-symbolic", None),
    "win.show-hidden": (None, "<Control>h"),
    "win.preview": (None, "<Alt>p"),
}


def menu_item(label, action):
    """A Gio.MenuItem with its icon and key from MENU_DECOR."""
    item = Gio.MenuItem.new(label, action)
    icon, accel = MENU_DECOR.get((action or "").split("::")[0], (None, None))
    if icon:
        item.set_icon(Gio.ThemedIcon.new(icon))
    if accel:
        item.set_attribute_value("accel", GLib.Variant.new_string(accel))
    return item


def add(menu, label, action):
    menu.append_item(menu_item(label, action))


SUBMENU_ICONS = {"Open with": "view-app-grid-symbolic", "Sort by": "view-sort-ascending-symbolic",
                 "View": "view-grid-symbolic", "New": "document-new-symbolic"}


def submenu_item(label, submenu):
    """A submenu entry with its icon, so its words line up with the others."""
    item = Gio.MenuItem.new_submenu(label, submenu)
    if label in SUBMENU_ICONS:
        item.set_icon(Gio.ThemedIcon.new(SUBMENU_ICONS[label]))
    return item


def show_submenu_icons(menu):
    """GTK 3 draws a model's icon on ordinary items only, never on an item
    that opens a submenu ("Open with", "Sort by", "View", "New"), whose words
    then start left of the others' (A4-27). Give those items the icon here,
    through the menu item's own "icon" property, in MENU and its submenus."""
    for child in menu.get_children():
        sub = child.get_submenu() if isinstance(child, Gtk.MenuItem) else None
        if sub is None:
            continue
        try:
            text = child.get_property("text")
        except TypeError:                    # not a model item: leave it
            text = None
        if text in SUBMENU_ICONS:
            child.set_property("icon", Gio.ThemedIcon.new(SUBMENU_ICONS[text]))
        show_submenu_icons(sub)
    return menu


def _icon_button(icon, tooltip, action=None):
    b = kiteui.round_button(icon, tooltip, compact=True)
    kiteui.add_class(b, "kite-files-tool")
    b.set_focus_on_click(False)       # Tab reaches it; a click leaves the keys with the files
    if action:
        b.set_action_name(action)
    return b


def menu_button(label, icon, model, tooltip=None, chevron=True):
    """A command-row menu button: icon, label, a small arrow; MODEL opens as
    an ordinary menu (the same as the right-click menus). TOOLTIP only for
    one without a LABEL (its words are on screen otherwise)."""
    b = Gtk.MenuButton()
    b.set_use_popover(False)
    b.set_focus_on_click(False)       # Tab reaches it; a click leaves the keys with the files
    kiteui.add_class(b, "kite-round", "flat", "compact", "kite-files-tool",
                     "labelled" if label else None)
    box = Gtk.Box(spacing=6)
    box.pack_start(kiteui.icon_image(icon, 16), False, False, 0)
    if label:
        box.pack_start(Gtk.Label(label=label), False, False, 0)
    if chevron:
        arrow = kiteui.icon_image("pan-down-symbolic", 16)
        kiteui.add_class(arrow, "kite-files-chevron")
        box.pack_start(arrow, False, False, 0)
    box.set_halign(Gtk.Align.CENTER)
    b.add(box)
    b.set_valign(Gtk.Align.CENTER)
    b.set_menu_model(model)
    menu = b.get_popup()
    if menu is not None:
        kiteui.add_class(menu, "kite-files-menu")
    if tooltip and not label:
        b.set_tooltip_text(tooltip)
    return b


def toggle_button(label, icon, action):
    """A labelled command-row button that stays pressed while its window
    action's boolean state is on (Select: selection mode). No tooltip: its
    words are on screen."""
    b = Gtk.ToggleButton()
    b.set_focus_on_click(False)
    kiteui.add_class(b, "kite-round", "flat", "compact", "kite-files-tool", "labelled")
    box = Gtk.Box(spacing=6)
    box.pack_start(kiteui.icon_image(icon, 16), False, False, 0)
    box.pack_start(Gtk.Label(label=label), False, False, 0)
    box.set_halign(Gtk.Align.CENTER)
    b.add(box)
    b.set_valign(Gtk.Align.CENTER)
    b.set_action_name(action)
    return b


def separator():
    sep = Gtk.Box()
    kiteui.add_class(sep, "kite-files-tool-sep")
    sep.set_valign(Gtk.Align.CENTER)
    return sep


class PathBar(Gtk.Stack):
    """The address field. Signals: go(location) when a part is clicked,
    edit() when the empty part is clicked, typed(text) when a typed path is
    confirmed with Enter, cancelled() on Escape."""

    __gsignals__ = {
        "go": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        "edit": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "typed": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        "cancelled": (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    def __init__(self):
        super().__init__(transition_type=Gtk.StackTransitionType.NONE)
        self.set_hexpand(True)
        self.location = None
        self.parts = Gtk.Box(spacing=0)
        kiteui.add_class(self.parts, "kite-files-address")
        self.place_image = kiteui.icon_image("folder-symbolic", 16)
        kiteui.add_class(self.place_image, "kite-files-address-place")
        self.parts.pack_start(self.place_image, False, False, 0)
        self.crumbs = Gtk.Box(spacing=0)
        self.parts.pack_start(self.crumbs, False, False, 0)
        event = Gtk.EventBox()
        event.add(self.parts)
        event.connect("button-press-event", self._pressed)
        self.add_named(event, "parts")
        self.entry = Gtk.Entry()
        kiteui.add_class(self.entry, "kite-files-address-entry")
        self.entry.connect("focus-out-event", lambda *_: (self.show_parts(), False)[1])
        self.entry.connect("key-press-event", self._entry_key)
        self.add_named(self.entry, "entry")

    def set_parts(self, parts, icon):
        """PARTS: [(label, location)] from the root to here; ICON: the place's."""
        for child in self.crumbs.get_children():
            child.destroy()
        self.place_image.set_from_icon_name(icon, Gtk.IconSize.BUTTON)
        self.place_image.set_pixel_size(16)
        shown = parts
        if len(parts) > MAX_PARTS:
            shown = parts[:1] + [("…", parts[-MAX_PARTS + 1][1])] + parts[-MAX_PARTS + 2:]
        for i, (label, loc) in enumerate(shown):
            sep = Gtk.Label(label="›")
            kiteui.add_class(sep, "kite-files-address-sep")
            self.crumbs.pack_start(sep, False, False, 0)
            b = Gtk.Button()
            text = Gtk.Label(label=label)
            text.set_ellipsize(Pango.EllipsizeMode.END)
            text.set_max_width_chars(22)
            b.add(text)
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.set_can_focus(False)            # Ctrl+L / Alt+D edits the path from the keyboard
            kiteui.add_class(b, "kite-files-crumb", "current" if i == len(shown) - 1 else None)
            if label == "…":                 # the folders left out: say which
                b.set_tooltip_text(loc if loc.startswith("/") else None)
            else:
                kiteui.tooltip_when_cut(text)   # a long name, only while it is cut short
            b.connect("clicked", lambda _b, loc=loc: self.emit("go", loc))
            self.crumbs.pack_start(b, False, False, 0)
        self.crumbs.show_all()

    def edit(self, text):
        self.entry.set_text(text)
        self.set_visible_child_name("entry")
        self.entry.grab_focus()
        self.entry.select_region(0, -1)

    def editing(self):
        return self.get_visible_child_name() == "entry"

    def show_parts(self):
        if self.editing():
            self.set_visible_child_name("parts")

    def _pressed(self, _w, event):
        """A click beside the parts (not on one) asks to type a path."""
        if event.button == 1:
            self.emit("edit")
            return True
        return False

    def _entry_key(self, _w, event):
        if event.keyval == Gdk.KEY_Escape:
            self.show_parts()
            self.emit("cancelled")
            return True
        return False


class Toolbar(Gtk.Box):
    """Both rows. `path`, `search`, and the menu models to fill come from the
    window."""

    def __init__(self, new_menu, sort_menu, view_menu, more_menu):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        kiteui.add_class(self, "kite-files-toolbar")

        # Address row.
        row = Gtk.Box(spacing=4)
        kiteui.add_class(row, "kite-files-address-row")
        nav = Gtk.Box(spacing=2)
        self.back = _icon_button("go-previous-symbolic", "Back (Alt+Left)", "win.back")
        self.forward = _icon_button("go-next-symbolic", "Forward (Alt+Right)", "win.forward")
        self.up = _icon_button("go-up-symbolic", "Up (Alt+Up)", "win.up")
        self.refresh = _icon_button("view-refresh-symbolic", "Refresh (F5)", "win.reload")
        for b in (self.back, self.forward, self.up, self.refresh):
            nav.pack_start(b, False, False, 0)
        row.pack_start(nav, False, False, 0)
        self.path = PathBar()
        row.pack_start(self.path, True, True, 0)
        self.search = Gtk.SearchEntry(placeholder_text="Search")
        kiteui.add_class(self.search, "kite-files-search")
        self.search.set_valign(Gtk.Align.CENTER)
        # A fixed width, as Explorer's (about a quarter of the default window):
        # a width that followed the row's allocation could feed back into it.
        self.search.set_size_request(SEARCH_WIDTH, -1)
        row.pack_start(self.search, False, False, 0)
        self.pack_start(row, False, False, 0)

        # Command row.
        cmd = Gtk.Box(spacing=2)
        kiteui.add_class(cmd, "kite-files-command-row")
        self.new = menu_button("New", "list-add-symbolic", new_menu)
        cmd.pack_start(self.new, False, False, 0)
        cmd.pack_start(separator(), False, False, 0)
        for icon, tip, action in (("edit-cut-symbolic", "Cut (Ctrl+X)", "win.cut"),
                                  ("edit-copy-symbolic", "Copy (Ctrl+C)", "win.copy"),
                                  ("edit-paste-symbolic", "Paste (Ctrl+V)", "win.paste"),
                                  ("edit-rename-symbolic", "Rename (F2)", "win.rename"),
                                  ("edit-delete-symbolic", "Delete (Delete)", "win.remove")):
            cmd.pack_start(_icon_button(icon, tip, action), False, False, 0)
        cmd.pack_start(separator(), False, False, 0)
        # Selection mode, for a touch screen: each item shows a tick box and a
        # tap ticks it (no Ctrl or Shift on a finger)
        self.select = toggle_button("Select", "object-select-symbolic", "win.select-mode")
        cmd.pack_start(self.select, False, False, 0)
        cmd.pack_start(separator(), False, False, 0)
        self.sort = menu_button("Sort", "view-sort-ascending-symbolic", sort_menu)
        self.view = menu_button("View", "view-grid-symbolic", view_menu)
        cmd.pack_start(self.sort, False, False, 0)
        cmd.pack_start(self.view, False, False, 0)
        cmd.pack_start(separator(), False, False, 0)
        self.more = menu_button(None, "view-more-horizontal-symbolic", more_menu, "More", chevron=False)
        cmd.pack_start(self.more, False, False, 0)
        self.pack_start(cmd, False, False, 0)

    def set_view_icon(self, mode):
        icon = {"details": "view-list-symbolic", "list": "view-list-symbolic"}.get(mode, "view-grid-symbolic")
        box = self.view.get_child()
        box.get_children()[0].set_from_icon_name(icon, Gtk.IconSize.BUTTON)
        box.get_children()[0].set_pixel_size(16)

    def set_sort_icon(self, descending):
        box = self.sort.get_child()
        icon = "view-sort-descending-symbolic" if descending else "view-sort-ascending-symbolic"
        box.get_children()[0].set_from_icon_name(icon, Gtk.IconSize.BUTTON)
        box.get_children()[0].set_pixel_size(16)


def menus():
    """The command row's menus (Gio.Menu models on the window's actions)."""
    new = Gio.Menu()
    add(new, "Folder", "win.new-folder")
    add(new, "Text file", "win.new-text-file")

    sort = Gio.Menu()
    keys = Gio.Menu()
    for key, label in SORT_LABELS:
        keys.append(label, "win.sort::" + key)
    sort.append_section(None, keys)
    order = Gio.Menu()
    add(order, "Ascending", "win.sort-order::ascending")
    add(order, "Descending", "win.sort-order::descending")
    sort.append_section(None, order)

    view = Gio.Menu()
    layouts = Gio.Menu()
    for key, label in VIEW_LABELS:
        layouts.append(label, "win.view::" + key)
    view.append_section(None, layouts)
    show = Gio.Menu()
    add(show, "Show hidden files", "win.show-hidden")
    add(show, "Preview pane", "win.preview")
    view.append_section(None, show)

    more = Gio.Menu()
    sel = Gio.Menu()
    add(sel, "Select all", "win.select-all")
    add(sel, "Select none", "win.select-none")
    add(sel, "Invert selection", "win.invert-selection")
    more.append_section(None, sel)
    here = Gio.Menu()
    add(here, "Open in Terminal", "win.terminal-here")
    add(here, "Copy path", "win.copy-path")
    add(here, "Add to bookmarks", "win.bookmark")
    add(here, "New window", "win.new-window")
    more.append_section(None, here)
    last = Gio.Menu()
    add(last, "Empty Trash", "win.empty-trash")
    add(last, "Properties", "win.properties-here")
    more.append_section(None, last)
    return new, sort, view, more
