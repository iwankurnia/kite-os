"""A KiteOS Files window: header bar (Back, Forward, Up, the path bar of
chips, Search, the Grid / List switch, the menu), side bar, folder view, job
cards and status line. Every action is a window GAction ("win.NAME"), used by
the menus, the keys and the buttons alike."""
import json
import os
import shutil
import subprocess

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

import kiteui  # noqa: E402

from . import archive, dialogs, engine, jobs, names, trash  # noqa: E402
from .sidebar import Sidebar, add_bookmark  # noqa: E402
from .view import Entry, FolderView  # noqa: E402

SETTINGS = os.path.expanduser("~/.config/kite/files.json")
DESKTOP_JSON = os.path.expanduser("~/.config/kite/desktop.json")
SORT_LABELS = (("name", "Name"), ("size", "Size"), ("type", "Type"), ("date", "Date modified"))


def load_settings():
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(data):
    try:
        os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
        tmp = SETTINGS + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
        os.replace(tmp, SETTINGS)
    except OSError:
        pass


class FilesWindow(kiteui.Window):
    def __init__(self, app, location=None, select=None):
        self.settings = load_settings()
        w, h = self._default_size()
        super().__init__(application=app, title="Files", default_size=(w, h))
        kiteui.add_class(self, "kite-files")
        self.app = app
        self.location = None
        self.back_stack, self.forward_stack = [], []
        self.search_mode = False
        self.trash_items = {}
        self._recent_handler = 0
        self._close_after_jobs = False

        self._build_header()
        self._build_body()
        self._build_actions()
        self.jobs = jobs.JobManager(self, self.dock)
        self.app.clipboard.listeners.append(self._clipboard_changed)
        self.connect("key-press-event", self._key)
        self.connect("button-press-event", self._mouse_buttons)
        self.connect("delete-event", self._closing)
        self.connect("destroy", self._destroyed)
        self.show_all()
        self.dock.hide()
        self.banner_revealer.set_reveal_child(False)
        self.go(location or os.path.expanduser("~"), select=select, remember=False)
        self.view.widget.grab_focus()

    def _default_size(self):
        """Fits the screen it opens on (1366 x 768 with a 40 px taskbar
        leaves about 1366 x 728): never more than the work area."""
        w, h = self.settings.get("width", 1180), self.settings.get("height", 680)
        display = Gdk.Display.get_default()
        mon = display.get_primary_monitor() or (display.get_monitor(0) if display.get_n_monitors() else None)
        if mon is not None:
            area = mon.get_workarea()
            w = min(w, max(640, area.width - 80))
            h = min(h, max(420, area.height - 88))     # Wayland: no work area, so leave the 40 px bar
        return max(640, w), max(420, h)

    # ------------------------------------------------------------ header --
    def _build_header(self):
        hb = self.header
        nav = Gtk.Box(spacing=2)
        self.back_button = kiteui.round_button("go-previous-symbolic", "Back (Alt+Left)")
        self.forward_button = kiteui.round_button("go-next-symbolic", "Forward (Alt+Right)")
        self.up_button = kiteui.round_button("go-up-symbolic", "Up (Alt+Up)")
        self.back_button.set_action_name("win.back")
        self.forward_button.set_action_name("win.forward")
        self.up_button.set_action_name("win.up")
        for b in (self.back_button, self.forward_button, self.up_button):
            nav.pack_start(b, False, False, 0)
        hb.pack_start(nav)

        # The middle: chips, or a typed path, or the search field.
        self.path_stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=100)
        self.path_stack.set_hexpand(True)
        self.path_stack.set_size_request(260, -1)
        self.crumb_box = Gtk.Box(spacing=0)
        kiteui.add_class(self.crumb_box, "kite-files-path")
        crumb_event = Gtk.EventBox()
        crumb_event.add(self.crumb_box)
        crumb_event.connect("button-press-event", self._crumbs_clicked)
        crumb_event.set_tooltip_text("Click an empty part (or press Ctrl+L) to type a path")
        self.path_stack.add_named(crumb_event, "crumbs")
        self.path_entry = Gtk.Entry()
        kiteui.add_class(self.path_entry, "kite-pill")
        self.path_entry.set_valign(Gtk.Align.CENTER)
        self.path_entry.connect("focus-out-event", lambda *_: self._end_path_edit())
        self.path_stack.add_named(self.path_entry, "entry")
        self.search_entry = kiteui.search_entry("Search this folder — Enter searches inside folders too")
        self.search_entry.connect("search-changed", self._search_changed)
        self.search_entry.connect("stop-search", lambda *_: self.end_search())
        self.path_stack.add_named(self.search_entry, "search")
        self.set_centre(self.path_stack)

        end = Gtk.Box(spacing=6)
        self.search_button = kiteui.round_button("system-search-symbolic", "Search (Ctrl+F)", toggle=True)
        self.search_button.connect("toggled", self._search_toggled)
        self.view_pill = kiteui.pill_group([("grid", "", "view-grid-symbolic"), ("list", "", "view-list-symbolic")],
                                           self._view_chosen, self.settings.get("view", "grid"))
        for child, tip in zip(self.view_pill.get_children(), ("Grid (Ctrl+1)", "List (Ctrl+2)")):
            child.set_tooltip_text(tip)
        self.menu_button = Gtk.MenuButton()
        self.menu_button.add(kiteui.icon_image("open-menu-symbolic"))
        kiteui.add_class(self.menu_button, "kite-round", "flat")
        self.menu_button.set_valign(Gtk.Align.CENTER)
        self.menu_button.set_tooltip_text("More")
        self.menu_button.set_menu_model(self._more_menu())
        pop = self.menu_button.get_popover()
        if pop is not None:
            kiteui.add_class(pop, "kite-menu")
        hb.pack_end(self.menu_button)
        hb.pack_end(self.view_pill)
        hb.pack_end(self.search_button)

    def _more_menu(self):
        menu = Gio.Menu()
        first = Gio.Menu()
        first.append("New folder", "win.new-folder")
        first.append("New window", "win.new-window")
        menu.append_section(None, first)
        show = Gio.Menu()
        show.append("Show hidden files", "win.show-hidden")
        sort = Gio.Menu()
        for key, label in SORT_LABELS:
            sort.append(label, "win.sort::" + key)
        sort_section = Gio.Menu()
        sort_section.append("Descending", "win.sort-descending")
        sort.append_section(None, sort_section)
        show.append_submenu("Sort by", sort)
        menu.append_section(None, show)
        here = Gio.Menu()
        here.append("Open in Terminal", "win.terminal-here")
        here.append("Add to bookmarks", "win.bookmark")
        here.append("Properties", "win.properties-here")
        menu.append_section(None, here)
        trash_section = Gio.Menu()
        trash_section.append("Empty Trash", "win.empty-trash")
        menu.append_section(None, trash_section)
        return menu

    # -------------------------------------------------------------- body --
    def _build_body(self):
        outer = Gtk.Box()
        self.add(outer)
        self.sidebar = Sidebar()
        self.sidebar.connect("open", lambda _s, loc: self.go(loc))
        self.sidebar.connect("failed", lambda _s, msg: kiteui.message(self, "Could not open", msg, error=True))
        self.sidebar.connect("dropped", self._sidebar_dropped)
        self.sidebar.connect("eject", lambda _s, mount: self._eject(mount))
        outer.pack_start(self.sidebar, False, False, 0)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        kiteui.add_class(content, "kite-files-content")
        outer.pack_start(content, True, True, 0)

        self.banner_revealer = Gtk.Revealer(transition_duration=120)
        self.banner_box = Gtk.Box(spacing=12)
        kiteui.add_class(self.banner_box, "kite-banner", "kite-files-banner")
        self.banner_label = kiteui.label("", wrap=True)
        self.banner_box.pack_start(self.banner_label, True, True, 0)
        self.banner_buttons = Gtk.Box(spacing=8)
        self.banner_box.pack_end(self.banner_buttons, False, False, 0)
        self.banner_revealer.add(self.banner_box)
        content.pack_start(self.banner_revealer, False, False, 0)

        self.view = FolderView(self.settings.get("view", "grid"))
        self.view.sort_key = self.settings.get("sort", "name")
        self.view.sort_desc = bool(self.settings.get("descending", False))
        self.view.show_hidden = bool(self.settings.get("hidden", False))
        self.view.on_sort_changed = self._sort_from_header
        self.view.on_middle_click = lambda path: self.app.open_window(path)
        self.view.connect("activated", lambda _v, path: self.open_paths([path]))
        self.view.connect("selection-changed", lambda *_: self._selection_changed())
        self.view.connect("menu", self._context_menu)
        self.view.connect("loaded", lambda *_: self._selection_changed())
        self.view.connect("dropped", lambda _v, paths, folder, op: self.jobs.transfer(op, paths, folder,
                                                                                         self._after_transfer))
        self.view.connect("failed", lambda _v, msg: self._load_failed(msg))
        content.pack_start(self.view, True, True, 0)

        self.dock = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        kiteui.add_class(self.dock, "kite-files-dock")
        content.pack_start(self.dock, False, False, 0)

        status = Gtk.Box(spacing=8)
        kiteui.add_class(status, "kite-files-status")
        self.status = kiteui.label("", "kite-muted", "kite-small", ellipsize=True)
        self.free = kiteui.label("", "kite-muted", "kite-small")
        status.pack_start(self.status, True, True, 0)
        status.pack_end(self.free, False, False, 0)
        content.pack_start(status, False, False, 0)

    def _banner(self, text=None, buttons=()):
        for child in self.banner_buttons.get_children():
            self.banner_buttons.remove(child)
        if not text:
            self.banner_revealer.set_reveal_child(False)
            return
        self.banner_label.set_text(text)
        for b in buttons:
            self.banner_buttons.pack_start(b, False, False, 0)
        self.banner_buttons.show_all()
        self.banner_revealer.set_reveal_child(True)

    # ----------------------------------------------------------- actions --
    def _build_actions(self):
        simple = {
            "back": self.go_back, "forward": self.go_forward, "up": self.go_up, "home": self.go_home,
            "reload": self.reload, "new-window": self.new_window, "new-folder": self.new_folder,
            "open": self.open_selection, "open-with": self.open_with, "open-new-window": self.open_in_new_window,
            "rename": self.rename, "copy": lambda: self.to_clipboard("copy"),
            "cut": lambda: self.to_clipboard("cut"), "paste": self.paste, "paste-into": self.paste_into,
            "duplicate": self.duplicate, "trash": self.move_to_trash, "delete": self.delete_forever,
            "restore": self.restore, "empty-trash": self.empty_trash, "select-all": self.select_all,
            "properties": self.properties, "properties-here": self.properties_here,
            "copy-path": self.copy_path, "terminal": self.terminal, "terminal-here": self.terminal_here,
            "wallpaper": self.set_wallpaper, "extract-here": self.extract_here, "extract-to": self.extract_to,
            "compress": self.compress, "bookmark": self.bookmark, "search": self.start_search,
            "location": self.edit_path, "show-contents": self.archive_contents,
            "open-folder": self.open_containing_folder, "close": self.close,
        }
        self.actions = {}
        for name, fn in simple.items():
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", lambda _a, _p, fn=fn: fn())
            self.add_action(action)
            self.actions[name] = action
        hidden = Gio.SimpleAction.new_stateful("show-hidden", None, GLib.Variant.new_boolean(self.view.show_hidden))
        hidden.connect("change-state", self._hidden_changed)
        self.add_action(hidden)
        sort = Gio.SimpleAction.new_stateful("sort", GLib.VariantType.new("s"),
                                             GLib.Variant.new_string(self.view.sort_key))
        sort.connect("change-state", self._sort_changed)
        self.add_action(sort)
        desc = Gio.SimpleAction.new_stateful("sort-descending", None, GLib.Variant.new_boolean(self.view.sort_desc))
        desc.connect("change-state", self._desc_changed)
        self.add_action(desc)
        view = Gio.SimpleAction.new_stateful("view", GLib.VariantType.new("s"),
                                             GLib.Variant.new_string(self.view.mode))
        view.connect("change-state", lambda a, v: (a.set_state(v), self._view_chosen(v.get_string())))
        self.add_action(view)

    def _enable(self, name, on):
        if name in self.actions:
            self.actions[name].set_enabled(on)

    # ----------------------------------------------------------- moving ---
    def go(self, location, select=None, remember=True):
        if location is None:
            return
        if location not in ("trash:", "recent:"):
            location = os.path.normpath(location)
            if not os.path.isdir(location):
                if os.path.lexists(location):
                    select = [location]
                    location = os.path.dirname(location)
                else:
                    kiteui.message(self, "Could not open", "“%s” is not there." % location, error=True)
                    return
            if not os.access(location, os.R_OK | os.X_OK):
                kiteui.message(self, "Could not open “%s”" % os.path.basename(location),
                               "You do not have permission to see what is in this folder.", error=True)
                return
        if self.search_mode:
            self.end_search(reload=False)
        if remember and self.location is not None and self.location != location:
            self.back_stack.append(self.location)
            self.forward_stack = []
        self.location = location
        self._stop_special()
        self.view.columns["date"].set_title("Deleted" if location == "trash:" else
                                            "Opened" if location == "recent:" else "Modified")
        self._banner(None)
        self.view.set_empty_text("This folder is empty", "Drop files here, or paste with Ctrl+V.")
        if location == "trash:":
            self._show_trash()
        elif location == "recent:":
            self._show_recent()
        else:
            self.view.load(location, select)
            self._update_free(location)
        self._update_header()
        self.sidebar.select_location(location)
        GLib.idle_add(self._focus_files)

    def _focus_files(self):
        """After a click in the side bar or the path bar the keys belong to the
        files again (arrows, type-ahead), unless a text field is in use."""
        if not isinstance(self.get_focus(), Gtk.Entry):
            self.view.widget.grab_focus()
        return False

    def _load_failed(self, message):
        kiteui.message(self, "Could not open this folder", message, error=True)

    def go_back(self):
        if self.back_stack:
            self.forward_stack.append(self.location)
            loc = self.back_stack.pop()
            self.go(loc, select=self._child_of(loc, self.location), remember=False)

    def go_forward(self):
        if self.forward_stack:
            self.back_stack.append(self.location)
            self.go(self.forward_stack.pop(), remember=False)

    def go_up(self):
        if self.location and self.location.startswith("/") and self.location != "/":
            self.go(os.path.dirname(self.location), select=[self.location])

    def go_home(self):
        self.go(os.path.expanduser("~"))

    @staticmethod
    def _child_of(parent, child):
        if parent and child and parent.startswith("/") and child.startswith("/") \
                and os.path.dirname(child) == parent:
            return [child]
        return None

    def reload(self):
        if self.search_mode:
            self._search_deep()
            return
        keep = self.view.selected_paths()
        self.go(self.location, select=keep, remember=False)

    def new_window(self):
        self.app.open_window(self.location if self.is_folder() else None)

    def is_folder(self):
        return bool(self.location) and self.location.startswith("/") and not self.search_mode

    def _update_header(self):
        self._enable("back", bool(self.back_stack))
        self._enable("forward", bool(self.forward_stack))
        self._enable("up", bool(self.location) and self.location.startswith("/") and self.location != "/")
        writable = self.is_folder() and os.access(self.location, os.W_OK)
        for name in ("new-folder", "paste"):
            self._enable(name, writable)
        for name in ("terminal-here", "bookmark", "properties-here"):
            self._enable(name, self.is_folder())
        self._enable("empty-trash", not trash.is_empty())
        self._render_crumbs()
        title = {"trash:": "Trash", "recent:": "Recent"}.get(self.location) or \
            (os.path.basename(self.location) or "/")
        if self.location == os.path.expanduser("~"):
            title = "Home"
        self.set_title("%s — Files" % title)

    def _render_crumbs(self):
        for child in self.crumb_box.get_children():
            self.crumb_box.remove(child)
        if self.location == "trash:":
            parts = [("Trash", "trash:")]
        elif self.location == "recent:":
            parts = [("Recent", "recent:")]
        else:
            places = {}
            for mount in Gio.VolumeMonitor.get().get_mounts():
                p = mount.get_root().get_path()
                if p and p != "/":
                    places[p] = mount.get_name()
            parts = names.crumbs(self.location, places=places)
        shown = parts
        if len(parts) > 5:
            shown = parts[:1] + [("…", parts[-5][1])] + parts[-4:]
        for i, (label, loc) in enumerate(shown):
            if i:
                sep = kiteui.label("›", "kite-muted")
                sep.set_margin_start(1)
                sep.set_margin_end(1)
                self.crumb_box.pack_start(sep, False, False, 0)
            last = i == len(shown) - 1
            b = kiteui.pill_button(label, flat=True, compact=True)
            kiteui.add_class(b, "kite-files-crumb", "current" if last else None)
            if i == 0 and loc == os.path.expanduser("~"):
                b = kiteui.pill_button(label, icon="user-home-symbolic", flat=True, compact=True)
                kiteui.add_class(b, "kite-files-crumb", "current" if last else None)
            child = b.get_child()
            if isinstance(child, Gtk.Label):
                child.set_ellipsize(3)
                child.set_max_width_chars(24)
            b.set_tooltip_text(loc if loc.startswith("/") else None)
            b.connect("clicked", lambda _b, loc=loc: self.go(loc) if loc != self.location else None)
            self.crumb_box.pack_start(b, False, False, 0)
        self.crumb_box.show_all()
        if self.path_stack.get_visible_child_name() == "entry":
            self.path_stack.set_visible_child_name("crumbs")

    def _crumbs_clicked(self, _w, event):
        if event.button == 1:
            self.edit_path()
            return True
        return False

    def edit_path(self):
        if self.search_mode:
            self.end_search()
        self.path_entry.set_text(self.location if self.is_folder() else "")
        self.path_stack.set_visible_child_name("entry")
        self.path_entry.grab_focus()
        self.path_entry.select_region(0, -1)

    def _end_path_edit(self):
        if self.path_stack.get_visible_child_name() == "entry":
            self.path_stack.set_visible_child_name("crumbs")
        return False

    def _path_typed(self, entry):
        target = names.parse_typed_path(entry.get_text(), self.location if self.is_folder() else
                                        os.path.expanduser("~"))
        self.path_stack.set_visible_child_name("crumbs")
        if "://" in target:
            gfile = Gio.File.new_for_uri(target)
            if gfile.get_path():
                target = gfile.get_path()
            else:
                self.sidebar._mount_uri(target)
                return
        self.go(target)
        self.view.widget.grab_focus()

    # ------------------------------------------------------ trash, recent --
    def _stop_special(self):
        if self._recent_handler:
            Gtk.RecentManager.get_default().disconnect(self._recent_handler)
            self._recent_handler = 0
        mon = getattr(self, "_trash_monitor", None)
        if mon is not None:
            mon.cancel()
            self._trash_monitor = None
        self.free.set_text("")

    def _show_trash(self):
        self.view.stop()
        self.view.folder = None
        self.view.set_empty_text("Trash is empty", "Things you delete wait here until you empty it.",
                                 "user-trash-symbolic")
        items = trash.list_all()
        self.trash_items = {}
        entries = []
        for item in items:
            e = Entry(item.path)
            e.name = item.display_name
            folder = os.path.dirname(item.original)
            e.subtitle = "From " + (folder.replace(os.path.expanduser("~"), "Home", 1) if folder else "/")
            e.mtime = item.deleted
            e.trash_item = item
            self.trash_items[item.path] = item
            entries.append(e)
        self.view._reset()
        self.view.folder = None
        self.view.loading = False
        self.view.set_entries(entries)
        if entries:
            empty = kiteui.pill_button("Empty Trash", destructive=True, compact=True)
            empty.connect("clicked", lambda *_: self.empty_trash())
            restore = kiteui.pill_button("Restore all", compact=True)
            restore.connect("clicked", lambda *_: self.restore(all_items=True))
            self._banner("Items stay in the Trash until you empty it. Restore puts an item back where it was.",
                         (restore, empty))
        try:
            th = trash.home_trash()
            th.ensure()
            mon = Gio.File.new_for_path(th.files).monitor_directory(Gio.FileMonitorFlags.NONE, None)
            mon.connect("changed", self._trash_changed)
            self._trash_monitor = mon
        except (GLib.Error, OSError):
            self._trash_monitor = None
        self._trash_timer = 0

    def _trash_changed(self, *_):
        if self.location != "trash:" or getattr(self, "_trash_timer", 0):
            return
        def again():
            self._trash_timer = 0
            if self.location == "trash:":
                keep = self.view.selected_paths()
                self._stop_special()
                self._show_trash()
                self.view.select_paths(keep, scroll=False)
                self._update_header()
            return False
        self._trash_timer = GLib.timeout_add(300, again)

    def _show_recent(self):
        self.view.set_empty_text("Nothing recent", "Files you open in your apps show up here.",
                                 "document-open-recent-symbolic")
        manager = Gtk.RecentManager.get_default()
        entries = []
        seen = set()
        for info in sorted(manager.get_items(), key=lambda i: -i.get_modified())[:200]:
            path = names.uri_to_path(info.get_uri())
            if not path or path in seen or not os.path.exists(path):
                continue
            seen.add(path)
            e = Entry(path)
            folder = os.path.dirname(path)
            e.subtitle = "In " + folder.replace(os.path.expanduser("~"), "Home", 1)
            e.mtime = info.get_modified()
            entries.append(e)
        self.view._reset()
        self.view.folder = None
        self.view.loading = False
        saved = self.view.sort_key, self.view.sort_desc
        self.view.sort_key, self.view.sort_desc = "date", True
        self.view.set_entries(entries)
        self.view.sort_key, self.view.sort_desc = saved
        self._recent_handler = manager.connect("changed", lambda *_: self._recent_changed())

    def _recent_changed(self):
        if self.location == "recent:":
            self._stop_special()
            self._show_recent()

    def _update_free(self, folder):
        gfile = Gio.File.new_for_path(folder)

        def done(f, result):
            try:
                info = f.query_filesystem_info_finish(result)
            except GLib.Error:
                return
            if self.location != folder:
                return
            free = info.get_attribute_uint64("filesystem::free")
            self.free.set_text("%s free" % names.format_size(free))
        gfile.query_filesystem_info_async("filesystem::free", GLib.PRIORITY_LOW, None, done)

    # -------------------------------------------------------- selection ---
    def selection(self):
        return self.view.selected_paths()

    def _selection_changed(self):
        paths = self.selection()
        entries = [self.view.entries[p] for p in paths if p in self.view.entries]
        total = self.view.count()
        if self.view.loading and not total:
            text = "Loading…"
        elif not entries:
            text = "%d item%s" % (total, "" if total == 1 else "s")
            if self.view.loading:
                text += " · searching…" if self.search_mode else " · loading…"
        else:
            size = sum(e.size for e in entries if not e.is_dir)
            folders = sum(1 for e in entries if e.is_dir)
            text = "%d of %d selected" % (len(entries), total)
            if len(entries) == 1:
                e = entries[0]
                text = "“%s”" % e.name + ("" if e.is_dir else " · " + names.format_size(e.size)) + \
                    " · " + e.type_name
            elif len(entries) - folders:
                text += " · %s" % names.format_size(size)
        self.status.set_text(text)
        has = bool(paths)
        in_trash = self.location == "trash:"
        for name in ("open", "copy", "cut", "copy-path", "properties", "delete"):
            self._enable(name, has)
        for name in ("rename", "trash", "duplicate", "compress"):
            self._enable(name, has and not in_trash)
        self._enable("restore", has and in_trash)
        self._enable("rename", len(paths) == 1 and not in_trash)

    def select_all(self):
        self.view.select_all()

    # ------------------------------------------------------------ menus ---
    def _context_menu(self, _view, path, event):
        paths = self.selection()
        menu = Gio.Menu()

        def section(*items):
            s = Gio.Menu()
            for label, action in items:
                if label:
                    s.append(label, action)
            if s.get_n_items():
                menu.append_section(None, s)

        if self.location == "trash:":
            if path is None:
                section(("Empty Trash", "win.empty-trash"))
            else:
                section(("Restore", "win.restore"))
                section(("Delete for ever…", "win.delete"))
                section(("Properties", "win.properties"))
        elif path is None:
            section(("New folder", "win.new-folder"), ("Paste", "win.paste"))
            section(("Select all", "win.select-all"),
                    ("Show hidden files", "win.show-hidden"))
            section(("Open in Terminal", "win.terminal-here"), ("Add to bookmarks", "win.bookmark"),
                    ("Properties", "win.properties-here"))
        else:
            entries = self.view.selected_entries()
            one = len(entries) == 1
            e = entries[0] if entries else None
            if one and e.is_dir:
                section(("Open", "win.open"), ("Open in new window", "win.open-new-window"),
                        ("Open in Terminal", "win.terminal"))
            else:
                apps = self._open_with_section(entries) if one else None
                section(("Open", "win.open"), ("Open with…", "win.open-with") if one else (None, None))
                if apps is not None:
                    menu.append_section(None, apps)
            if self.search_mode or self.location == "recent:":
                section(("Open folder it is in", "win.open-folder"))
            section(("Cut", "win.cut"), ("Copy", "win.copy"),
                    ("Paste into folder", "win.paste-into") if one and e.is_dir else (None, None),
                    ("Duplicate", "win.duplicate"))
            section(("Rename…", "win.rename") if one else (None, None),
                    ("Move to Trash", "win.trash"), ("Delete for ever…", "win.delete"))
            extra = []
            if all(archive.is_archive(x.name, x.content_type) and not x.is_dir for x in entries) and one:
                extra += [("Extract here", "win.extract-here"), ("Extract to…", "win.extract-to"),
                          ("Show contents", "win.show-contents")]
            else:
                extra.append(("Compress…", "win.compress"))
            if one and e.is_picture:
                extra.append(("Set as wallpaper", "win.wallpaper"))
            section(*extra)
            section(("Copy path", "win.copy-path"), ("Properties", "win.properties"))
        self._popup(menu, event)

    def _open_with_section(self, entries):
        e = entries[0]
        if not e.content_type:
            return None
        default = Gio.AppInfo.get_default_for_type(e.content_type, False)
        apps = [a for a in Gio.AppInfo.get_recommended_for_type(e.content_type)
                if not default or a.get_id() != default.get_id()][:3]
        if not apps:
            return None
        section = Gio.Menu()
        for app in apps:
            item = Gio.MenuItem.new("Open with %s" % app.get_display_name(), None)
            item.set_action_and_target_value("win.open-app", GLib.Variant.new_string(app.get_id() or ""))
            section.append_item(item)
        if not self.lookup_action("open-app"):
            action = Gio.SimpleAction.new("open-app", GLib.VariantType.new("s"))
            action.connect("activate", lambda _a, v: self._open_app(v.get_string()))
            self.add_action(action)
        return section

    def _open_app(self, app_id):
        app = Gio.DesktopAppInfo.new(app_id) if app_id else None
        if app is not None:
            self._launch(app, self.selection())

    def _popup(self, model, event):
        menu = Gtk.Menu.new_from_model(model)
        kiteui.add_class(menu, "kite-files-menu")
        menu.attach_to_widget(self, None)
        menu.connect("deactivate", lambda m: GLib.idle_add(m.destroy))
        menu.show_all()
        menu.popup_at_pointer(event)

    def _mouse_buttons(self, _w, event):
        if event.type == Gdk.EventType.BUTTON_PRESS:
            if event.button == 8:
                self.go_back()
                return True
            if event.button == 9:
                self.go_forward()
                return True
        return False

    # ------------------------------------------------------------- keys ---
    def _key(self, _w, event):
        key = event.keyval
        mods = event.state & Gtk.accelerator_get_default_mod_mask()
        ctrl = Gdk.ModifierType.CONTROL_MASK
        shift = Gdk.ModifierType.SHIFT_MASK
        alt = Gdk.ModifierType.MOD1_MASK
        focus = self.get_focus()
        in_entry = isinstance(focus, Gtk.Entry)
        K = Gdk
        if key == K.KEY_Escape:
            if self.path_stack.get_visible_child_name() == "entry":
                self.path_stack.set_visible_child_name("crumbs")
                self.view.widget.grab_focus()
                return True
            if self.search_mode:
                self.end_search()
                return True
            if self.app.clipboard.cut_paths():
                self.app.clipboard.clear()
                return True
            return False
        # Keys that always work.
        table = {
            (K.KEY_l, ctrl): self.edit_path, (K.KEY_f, ctrl): self.start_search,
            (K.KEY_n, ctrl): self.new_window, (K.KEY_N, ctrl | shift): self.new_folder,
            (K.KEY_n, ctrl | shift): self.new_folder, (K.KEY_w, ctrl): self.close,
            (K.KEY_F5, 0): self.reload, (K.KEY_r, ctrl): self.reload,
            (K.KEY_Left, alt): self.go_back, (K.KEY_Right, alt): self.go_forward,
            (K.KEY_Up, alt): self.go_up, (K.KEY_Home, alt): self.go_home,
            (K.KEY_h, ctrl): lambda: self.activate_action("show-hidden", None),
            (K.KEY_1, ctrl): lambda: self._view_chosen("grid"), (K.KEY_2, ctrl): lambda: self._view_chosen("list"),
            (K.KEY_F3, 0): self.start_search,
        }
        fn = table.get((key, mods))
        if fn is not None:
            fn()
            return True
        if in_entry and key in (K.KEY_Return, K.KEY_KP_Enter) and not mods:
            if focus is self.path_entry:
                self._path_typed(focus)
                return True
            if focus is self.search_entry:
                self._search_deep()
                return True
        if in_entry:
            return False
        table = {
            (K.KEY_BackSpace, 0): self.go_back, (K.KEY_Return, 0): self.open_selection,
            (K.KEY_KP_Enter, 0): self.open_selection, (K.KEY_F2, 0): self.rename,
            (K.KEY_Delete, 0): self.move_to_trash, (K.KEY_KP_Delete, 0): self.move_to_trash,
            (K.KEY_Delete, shift): self.delete_forever, (K.KEY_KP_Delete, shift): self.delete_forever,
            (K.KEY_c, ctrl): lambda: self.to_clipboard("copy"), (K.KEY_x, ctrl): lambda: self.to_clipboard("cut"),
            (K.KEY_v, ctrl): self.paste, (K.KEY_a, ctrl): self.select_all, (K.KEY_d, ctrl): self.bookmark,
            (K.KEY_Return, alt): self.properties, (K.KEY_Return, ctrl): self.open_in_new_window,
            (K.KEY_C, ctrl | shift): self.copy_path, (K.KEY_c, ctrl | shift): self.copy_path,
            (K.KEY_Menu, 0): self._keyboard_menu, (K.KEY_F10, shift): self._keyboard_menu,
        }
        if self.location == "trash:":
            table[(K.KEY_Delete, 0)] = self.delete_forever
        fn = table.get((key, mods))
        if fn is not None:
            fn()
            return True
        # Type-ahead wherever the focus is (a button, the side bar), not only
        # when the files have it.
        if focus is not self.view.widget:
            return self.view._key(self.view.widget, event)
        return False

    def _keyboard_menu(self):
        paths = self.selection()
        event = Gtk.get_current_event()
        self._context_menu(None, paths[0] if paths else None, event)

    # ------------------------------------------------------------ search ---
    def start_search(self):
        if not self.is_folder() and not self.search_mode:
            if self.location not in ("trash:", "recent:"):
                return
        if not self.search_button.get_active():
            self.search_button.set_active(True)
            return
        self.path_stack.set_visible_child_name("search")
        self.search_entry.grab_focus()

    def _search_toggled(self, button):
        if button.get_active():
            self.search_mode = False
            self.search_root = self.location
            self.path_stack.set_visible_child_name("search")
            self.search_entry.set_text("")
            self.search_entry.grab_focus()
        else:
            self.end_search()

    def _search_changed(self, entry):
        text = entry.get_text()
        if self.search_mode and not text:
            self.search_mode = False
            self.go(self.search_root, remember=False)
            return
        if self.search_mode:
            return            # deep results stay until Enter is pressed again
        if text:
            self.view.set_empty_text("No names here match “%s”" % text,
                                     "Press Enter to look in the folders inside this one too.",
                                     "system-search-symbolic")
        else:
            self.view.set_empty_text("This folder is empty", "Drop files here, or paste with Ctrl+V.")
        self.view.set_filter(text)
        self._selection_changed()

    def _search_deep(self, *_):
        text = self.search_entry.get_text().strip()
        root = getattr(self, "search_root", None)
        if not text or not root or not root.startswith("/"):
            return
        self.search_mode = True
        self.view.set_empty_text("Nothing found", "No names below this folder match “%s”." % text,
                                 "system-search-symbolic")

        where = "Home" if root == os.path.expanduser("~") else (os.path.basename(root) or "/")

        def done(count):
            if self.search_mode:
                self._banner("Found %s for “%s” in %s and the folders inside it." % (
                    "nothing" if not count else "1 item" if count == 1 else "%d items" % count, text, where))
            self._selection_changed()
        self.view.search(root, text, done)
        self._banner("Searching for “%s” in %s and the folders inside it…" % (text, where))
        self._selection_changed()

    def end_search(self, reload=True):
        was_deep = self.search_mode
        self.search_mode = False
        if self.search_button.get_active():
            self.search_button.handler_block_by_func(self._search_toggled)
            self.search_button.set_active(False)
            self.search_button.handler_unblock_by_func(self._search_toggled)
        self.path_stack.set_visible_child_name("crumbs")
        self.view.set_filter("")
        if was_deep and reload:
            self._banner(None)
            self.go(getattr(self, "search_root", self.location) or self.location, remember=False)
        self.view.widget.grab_focus()

    # ------------------------------------------------------------ view ---
    def _view_chosen(self, mode):
        if self.view.mode == mode:
            return
        self.view.set_mode(mode)
        self.view_pill.set_active_id(mode)
        self.settings["view"] = mode
        save_settings(self.settings)

    def _hidden_changed(self, action, value):
        action.set_state(value)
        self.view.set_show_hidden(value.get_boolean())
        self.settings["hidden"] = value.get_boolean()
        save_settings(self.settings)

    def _sort_changed(self, action, value):
        action.set_state(value)
        key = value.get_string()
        self.view.set_sort(key, self.view.sort_desc)
        self.settings["sort"] = key
        save_settings(self.settings)

    def _desc_changed(self, action, value):
        action.set_state(value)
        self.view.set_sort(self.view.sort_key, value.get_boolean())
        self.settings["descending"] = value.get_boolean()
        save_settings(self.settings)

    def _sort_from_header(self, key, desc):
        self.lookup_action("sort").set_state(GLib.Variant.new_string(key))
        self.lookup_action("sort-descending").set_state(GLib.Variant.new_boolean(desc))
        self.settings["sort"], self.settings["descending"] = key, desc
        save_settings(self.settings)

    # ------------------------------------------------------------ opening --
    def open_selection(self):
        self.open_paths(self.selection())

    def open_paths(self, paths):
        if not paths:
            return
        if self.location == "trash:":
            kiteui.message(self, "Restore it to open it",
                           "Items in the Trash cannot be opened. Restore puts the item back where it was.")
            return
        entries = [self.view.entries.get(p) or Entry(p) for p in paths]
        folders = [e for e in entries if e.is_dir]
        files = [e for e in entries if not e.is_dir]
        if folders and not files and len(folders) == 1:
            self.go(folders[0].path)
            return
        for extra in folders[1:] if not files else folders:
            self.app.open_window(extra.path)
        if folders and not files:
            self.go(folders[0].path)
        by_app = {}
        for e in files:
            app = Gio.AppInfo.get_default_for_type(e.content_type, False) if e.content_type else None
            if app is None:
                if archive.is_archive(e.name, e.content_type) and archive.available():
                    self._show_archive(e.path)
                else:
                    dialogs.open_with(self, e, lambda a, e=e: self._launch(a, [e.path]))
                continue
            by_app.setdefault(app.get_id() or id(app), (app, []))[1].append(e.path)
        for app, plist in by_app.values():
            self._launch(app, plist)

    def _launch(self, app, paths):
        files = [Gio.File.new_for_path(p) for p in paths]
        ctx = self.get_display().get_app_launch_context()
        try:
            if app.supports_files() or not app.supports_uris():
                app.launch(files, ctx)
            else:
                app.launch_uris([f.get_uri() for f in files], ctx)
            for p in paths:
                Gtk.RecentManager.get_default().add_item(names.path_to_uri(p))
        except GLib.Error as e:
            kiteui.message(self, "Could not open with %s" % app.get_display_name(), e.message, error=True)

    def open_with(self):
        entries = self.view.selected_entries()
        if len(entries) == 1:
            dialogs.open_with(self, entries[0], lambda a: self._launch(a, [entries[0].path]))

    def open_in_new_window(self):
        for e in self.view.selected_entries():
            if e.is_dir:
                self.app.open_window(e.path)

    def open_containing_folder(self):
        paths = self.selection()
        if paths:
            self.go(os.path.dirname(paths[0]), select=[paths[0]])

    # --------------------------------------------------------- file actions --
    def new_folder(self):
        if not self.is_folder():
            return
        name = dialogs.new_folder(self, self.location)
        if not name:
            return
        path = os.path.join(self.location, name)
        try:
            os.mkdir(path)
        except OSError as e:
            kiteui.message(self, "Could not make the folder", engine._message(e), error=True)
            return
        self.view.update_entry(Entry(path))
        self.view.select_paths([path])
        self.view._show_page()

    def rename(self):
        paths = self.selection()
        if len(paths) != 1 or self.location == "trash:":
            return
        old = paths[0]
        new = dialogs.rename(self, old)
        if not new:
            return
        target = os.path.join(os.path.dirname(old), new)
        try:
            if new.casefold() == os.path.basename(old).casefold():
                os.rename(old, target)          # only the case changes
            else:
                engine.rename_noreplace(old, target)
        except OSError as e:
            kiteui.message(self, "Could not rename", engine._message(e), error=True)
            return
        if self.view.folder == os.path.dirname(old):
            self.view.remove_entry(old)
            self.view.update_entry(Entry(target))
            self.view.select_paths([target])

    def to_clipboard(self, op):
        paths = self.selection()
        if not paths or self.location == "trash:":
            return              # restore first: the Trash is not a place to copy from
        self.app.clipboard.put(op, paths)
        n = len(paths)
        self.status.set_text("%s %s · paste with Ctrl+V" % (
            "Cut" if op == "cut" else "Copied", "“%s”" % os.path.basename(paths[0]) if n == 1
            else "%d items" % n))

    def _clipboard_changed(self):
        self.view.set_cut(self.app.clipboard.cut_paths())

    def paste(self, into=None):
        dest = into or (self.location if self.is_folder() else None)
        if not dest:
            return
        if not os.access(dest, os.W_OK):
            kiteui.message(self, "This folder is read-only",
                           "You cannot add files to “%s”." % (os.path.basename(dest) or dest), error=True)
            return

        def got(op, paths):
            if not paths:
                self.status.set_text("Nothing to paste: the clipboard holds no files.")
                return
            move = op == "cut"
            self.jobs.transfer("move" if move else "copy", paths, dest,
                               lambda res, err: self._after_transfer(res, err, clear_cut=move))
        self.app.clipboard.read(got)

    def paste_into(self):
        entries = self.view.selected_entries()
        if len(entries) == 1 and entries[0].is_dir:
            self.paste(into=entries[0].path)

    def _after_transfer(self, result, error, clear_cut=False):
        if clear_cut and result is not None and not result.cancelled:
            self.app.clipboard.clear()
        if result is None or not self.is_folder():
            return
        made = [p for p in result.created if os.path.dirname(p) == self.location]
        for p in made:
            if os.path.lexists(p):
                self.view.update_entry(Entry(p))
        if made:
            self.view._show_page()
            self.view.select_paths(made)

    def duplicate(self):
        paths = self.selection()
        if paths and self.location != "trash:":
            self.jobs.transfer("copy", paths, None, self._after_transfer)

    def move_to_trash(self):
        paths = self.selection()
        if not paths:
            return
        if self.location == "trash:":
            self.delete_forever()
            return
        if self.location == "recent:":
            pass

        def done(res, err):
            if res is None:
                return
            for p in paths:
                if not os.path.lexists(p):
                    self.view.remove_entry(p)
            self.view._show_page()
            self._update_header()
            if getattr(res, "no_trash", None):
                n = len(res.no_trash)
                if kiteui.confirm(self, "This drive has no Trash",
                                  "%s cannot be moved to the Trash. Delete %s for ever? This cannot be undone." % (
                                      "“%s”" % os.path.basename(res.no_trash[0]) if n == 1
                                      else "%d items" % n, "it" if n == 1 else "them"),
                                  ok="Delete for ever", destructive=True):
                    self.jobs.delete(res.no_trash, lambda r, e: self.reload())
            elif res.created:
                n = len(res.created)
                self.status.set_text("Moved %s to the Trash" % (
                    "“%s”" % os.path.basename(paths[0]) if n == 1 else "%d items" % n))
        self.jobs.trash(paths, done)

    def delete_forever(self):
        paths = self.selection()
        if not paths:
            return
        n = len(paths)
        what = "“%s”" % (self.view.entries[paths[0]].name if paths[0] in self.view.entries
                                   else os.path.basename(paths[0])) if n == 1 else "%d items" % n
        if not kiteui.confirm(self, "Delete %s for ever?" % what,
                              "It will not go to the Trash and cannot be brought back.",
                              ok="Delete for ever", destructive=True):
            return
        items = [self.trash_items[p] for p in paths if p in self.trash_items] if self.location == "trash:" else []

        def done(res, err):
            for item in items:
                try:
                    os.unlink(item.info)
                except OSError:
                    pass
            for p in paths:
                if not os.path.lexists(p):
                    self.view.remove_entry(p)
            self.view._show_page()
            self._update_header()
            self.sidebar.rebuild()
        self.jobs.delete(paths, done)

    def restore(self, all_items=False):
        if self.location != "trash:":
            return
        paths = list(self.trash_items) if all_items else self.selection()
        items = [self.trash_items[p] for p in paths if p in self.trash_items]
        if not items:
            return

        def work(cancel):
            res = engine.Result()
            for item in items:
                if cancel.is_set():
                    res.cancelled = True
                    break
                try:
                    res.created.append(trash.restore(item))
                except OSError as e:
                    res.failed.append((item.original, engine._message(e)))
            return res

        def done(res, err):
            if res is not None and res.created:
                n = len(res.created)
                self.status.set_text("Restored %s" % ("“%s”" % os.path.basename(res.created[0])
                                                     if n == 1 else "%d items" % n))
            self._trash_changed()
        self.jobs.run("Restoring %d item%s" % (len(items), "" if len(items) == 1 else "s"),
                      "edit-undo-symbolic", "restore", work, done)

    def empty_trash(self):
        if trash.is_empty():
            return
        n = len(trash.list_all())
        if not kiteui.confirm(self, "Empty the Trash?",
                              "%s will be deleted for ever. This cannot be undone." % (
                                  "1 item" if n == 1 else "%d items" % n),
                              ok="Empty Trash", destructive=True):
            return

        def done(res, err):
            self._update_header()
            self.sidebar.rebuild()
            if self.location == "trash:":
                self._trash_changed()
        self.jobs.run("Emptying the Trash", "user-trash-symbolic", "empty the Trash",
                      lambda cancel: trash.empty(cancel=cancel), done)

    def properties(self):
        entries = self.view.selected_entries()
        if entries:
            dialogs.Properties(self, entries)

    def properties_here(self):
        if self.is_folder():
            dialogs.Properties(self, [Entry(self.location)])

    def copy_path(self):
        paths = self.selection() or ([self.location] if self.is_folder() else [])
        if not paths:
            return
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text("\n".join(paths), -1)
        self.status.set_text("Path copied")

    def terminal(self):
        entries = self.view.selected_entries()
        folder = entries[0].path if len(entries) == 1 and entries[0].is_dir else self.location
        self._terminal(folder)

    def terminal_here(self):
        if self.is_folder():
            self._terminal(self.location)

    def _terminal(self, folder):
        if not folder or not folder.startswith("/"):
            return
        candidates = [("kite-terminal", ["--working-directory", folder]),
                      ("x-terminal-emulator", []), ("foot", ["--working-directory", folder]),
                      ("xfce4-terminal", ["--working-directory", folder]),
                      ("gnome-terminal", ["--working-directory", folder]), ("xterm", [])]
        for exe, args in candidates:
            full = shutil.which(exe)
            if full:
                try:
                    subprocess.Popen([full] + args, cwd=folder, start_new_session=True,
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
                    return
                except OSError:
                    continue
        kiteui.message(self, "No terminal found", "Install KiteOS Terminal or another terminal app.", error=True)

    def set_wallpaper(self):
        entries = self.view.selected_entries()
        if len(entries) != 1 or not entries[0].is_picture:
            return
        data = {}
        try:
            with open(DESKTOP_JSON, encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                data = {}
        except (OSError, ValueError):
            data = {}
        data["wallpaper"] = entries[0].path
        try:
            os.makedirs(os.path.dirname(DESKTOP_JSON), exist_ok=True)
            tmp = DESKTOP_JSON + ".kite-files"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=1)
            os.replace(tmp, DESKTOP_JSON)
        except OSError as e:
            kiteui.message(self, "Could not set the wallpaper", engine._message(e), error=True)
            return
        self.status.set_text("Wallpaper set")

    def bookmark(self):
        if self.is_folder():
            add_bookmark(self.location)
            self.status.set_text("Added “%s” to the bookmarks" % (os.path.basename(self.location) or "/"))

    # ---------------------------------------------------------- archives --
    def _archive_entry(self):
        entries = self.view.selected_entries()
        if len(entries) == 1 and not entries[0].is_dir and archive.is_archive(entries[0].name,
                                                                             entries[0].content_type):
            return entries[0]
        return None

    def _need_bsdtar(self):
        if archive.available():
            return True
        kiteui.message(self, "Archives need bsdtar", "Install the package libarchive-tools.", error=True)
        return False

    def extract_here(self, path=None, folder=None):
        e = None if path else self._archive_entry()
        path = path or (e.path if e else None)
        if not path or not self._need_bsdtar():
            return
        folder = folder or os.path.dirname(path)

        def done(made, err):
            if made and os.path.dirname(made) == self.location:
                self.view.update_entry(Entry(made))
                self.view._show_page()
                self.view.select_paths([made])
        self.jobs.run("Extracting “%s”" % os.path.basename(path), "package-x-generic-symbolic",
                      "extract", lambda cancel: archive.extract(path, folder, None, cancel), done)

    def extract_to(self, path=None):
        e = None if path else self._archive_entry()
        path = path or (e.path if e else None)
        if not path or not self._need_bsdtar():
            return
        chooser = Gtk.FileChooserDialog(title="Extract to", transient_for=self,
                                        action=Gtk.FileChooserAction.SELECT_FOLDER)
        chooser.add_button("Cancel", Gtk.ResponseType.CANCEL)
        kiteui.add_class(chooser.add_button("Extract here", Gtk.ResponseType.OK), "suggested-action")
        chooser.set_current_folder(os.path.dirname(path))
        r = chooser.run()
        folder = chooser.get_filename()
        chooser.destroy()
        if r == Gtk.ResponseType.OK and folder:
            self.extract_here(path, folder)

    def archive_contents(self):
        e = self._archive_entry()
        if e is not None:
            self._show_archive(e.path)

    def _show_archive(self, path):
        if not self._need_bsdtar():
            return

        def shown(entries):
            dialogs.archive_contents(self, path, entries, lambda: self.extract_here(path),
                                     lambda: self.extract_to(path))
        kiteui.run_async(lambda: archive.list_entries(path), shown,
                         lambda err: kiteui.message(self, "Could not read the archive", str(err), error=True))

    def compress(self):
        paths = self.selection()
        if not paths or not self._need_bsdtar():
            return
        answer = dialogs.compress(self, paths)
        if not answer:
            return
        out, fmt = answer

        def done(made, err):
            if made and os.path.dirname(made) == self.location:
                self.view.update_entry(Entry(made))
                self.view._show_page()
                self.view.select_paths([made])
        self.jobs.run("Compressing to “%s”" % os.path.basename(out), "package-x-generic-symbolic",
                      "compress", lambda cancel: archive.compress(paths, out, fmt, cancel), done)

    # ------------------------------------------------------ devices, drops --
    def _eject(self, mount):
        root = mount.get_root().get_path()
        if root and self.location and self.location.startswith(root):
            self.go_home()
        op = Gtk.MountOperation(parent=self)

        def done(m, result, eject):
            try:
                (m.eject_with_operation_finish if eject else m.unmount_with_operation_finish)(result)
                self.status.set_text("“%s” can be removed now" % m.get_name())
            except GLib.Error as e:
                kiteui.message(self, "Could not eject “%s”" % m.get_name(), e.message, error=True)
        if mount.can_eject():
            mount.eject_with_operation(Gio.MountUnmountFlags.NONE, op, None, done, True)
        else:
            mount.unmount_with_operation(Gio.MountUnmountFlags.NONE, op, None, done, False)

    def _sidebar_dropped(self, _s, paths, location, op):
        if op == "trash":
            sel = self.selection
            self.selection = lambda: paths
            try:
                self.move_to_trash()
            finally:
                self.selection = sel
            return
        self.jobs.transfer(op, paths, location, self._after_transfer)

    # ------------------------------------------------------------ closing --
    def _closing(self, *_):
        if not self.jobs.busy():
            return False
        if kiteui.confirm(self, "Stop what is running?",
                          "Copies that are not finished are stopped; nothing half-written is left behind.",
                          ok="Stop and close", destructive=True):
            self.jobs.cancel_all()
            self.hide()
            self._close_after_jobs = True
            GLib.timeout_add(200, self._close_when_idle)
        return True

    def _close_when_idle(self):
        if self.jobs.busy():
            return True
        self.destroy()
        return False

    def _destroyed(self, *_):
        self._stop_special()
        self.view.stop()
        if self._clipboard_changed in self.app.clipboard.listeners:
            self.app.clipboard.listeners.remove(self._clipboard_changed)
        w, h = self.get_size()
        if not self.is_maximized() and w > 0:
            s = load_settings()
            s["width"], s["height"] = w, h
            save_settings(s)
