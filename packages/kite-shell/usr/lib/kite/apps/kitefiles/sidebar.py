"""The side bar: places (home and the XDG folders), Recent, Trash, Devices
(Gio.VolumeMonitor, live), Network (GVfs bookmarks and network mounts) and
the person's GTK bookmarks. It listens to the volume monitor and the
bookmarks file only while its window exists."""
import os

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gio, GLib, GObject, Gtk  # noqa: E402

import kiteui  # noqa: E402

from . import names, trash  # noqa: E402

BOOKMARKS = os.path.expanduser("~/.config/gtk-3.0/bookmarks")
USER_DIRS = os.path.expanduser("~/.config/user-dirs.dirs")
DIR_ICONS = {"DESKTOP": "user-desktop-symbolic", "DOCUMENTS": "folder-documents-symbolic",
             "DOWNLOAD": "folder-download-symbolic", "MUSIC": "folder-music-symbolic",
             "PICTURES": "folder-pictures-symbolic", "VIDEOS": "folder-videos-symbolic"}
DIR_LABELS = {"DESKTOP": "Desktop", "DOCUMENTS": "Documents", "DOWNLOAD": "Downloads", "MUSIC": "Music",
              "PICTURES": "Pictures", "VIDEOS": "Videos"}


def user_dirs():
    """[(KEY, label, path)] for the XDG user folders that exist."""
    home = os.path.expanduser("~")
    try:
        with open(USER_DIRS, encoding="utf-8") as f:
            found = names.parse_user_dirs(f.read(), home)
    except OSError:
        found = {}
    out = []
    for key, default in names.USER_DIR_DEFAULTS:
        path = found.get(key) or os.path.join(home, default)
        if os.path.isdir(path):
            label = DIR_LABELS[key]
            if os.path.basename(path) != default:
                label = os.path.basename(path)
            out.append((key, label, path))
    return out


def read_bookmarks():
    try:
        with open(BOOKMARKS, encoding="utf-8") as f:
            return names.parse_bookmarks(f.read())
    except OSError:
        return []


def write_bookmarks(items):
    os.makedirs(os.path.dirname(BOOKMARKS), exist_ok=True)
    tmp = BOOKMARKS + ".kite-tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(names.format_bookmarks(items))
    os.replace(tmp, BOOKMARKS)


def add_bookmark(path):
    uri = names.path_to_uri(path)
    items = read_bookmarks()
    if any(u == uri for u, _n in items):
        return
    items.append((uri, ""))
    write_bookmarks(items)


def remove_bookmark(uri):
    write_bookmarks([(u, n) for u, n in read_bookmarks() if u != uri])


class PlaceRow(Gtk.ListBoxRow):
    def __init__(self, kind, label, icon, location=None, obj=None, eject=None, tooltip=None):
        super().__init__()
        self.kind = kind              # place, computer, trash, recent, mount, volume, bookmark, network
        self.location = location      # a path, "computer:", "trash:", "recent:" or a URI
        self.obj = obj                # Gio.Mount / Gio.Volume
        box = Gtk.Box(spacing=12)
        image = kiteui.icon_image(icon, 16)
        box.pack_start(image, False, False, 0)
        text = kiteui.label(label, ellipsize=True)
        box.pack_start(text, True, True, 0)
        if eject is not None:
            button = kiteui.round_button("media-eject-symbolic", "Eject", compact=True)
            kiteui.add_class(button, "kite-files-eject")
            button.connect("clicked", lambda *_: eject())
            box.pack_end(button, False, False, 0)
        self.add(box)
        if tooltip:
            self.set_tooltip_text(tooltip)


class Sidebar(Gtk.Box):
    """Signals: open(location), mount-failed(message), dropped(paths, location, op)."""

    __gsignals__ = {
        "open": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        "open-tab": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        "failed": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        "dropped": (GObject.SignalFlags.RUN_FIRST, None, (object, str, str)),
        "eject": (GObject.SignalFlags.RUN_FIRST, None, (object,)),
    }

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        kiteui.add_class(self, "kite-files-side")
        self.list = Gtk.ListBox()
        kiteui.add_class(self.list, "kite-sidebar")
        self.list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.list.set_header_func(self._header)
        self.list.connect("row-activated", self._activated)
        self.list.connect("button-press-event", self._pressed)
        self.list.drag_dest_set(Gtk.DestDefaults.ALL, [Gtk.TargetEntry.new("text/uri-list", 0, 0)],
                                Gdk.DragAction.COPY | Gdk.DragAction.MOVE)
        self.list.connect("drag-data-received", self._drag_received)
        self.list.connect("drag-motion", self._drag_motion)
        self.list.connect("drag-leave", lambda *_: self.list.drag_unhighlight_row())
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroller.add(self.list)
        self.pack_start(scroller, True, True, 0)
        self.set_size_request(210, -1)
        self._current = None
        self._sections = {}

        self.volumes = Gio.VolumeMonitor.get()
        self._handlers = [self.volumes.connect(sig, lambda *_: self._queue_rebuild())
                          for sig in ("mount-added", "mount-removed", "mount-changed",
                                      "volume-added", "volume-removed", "volume-changed",
                                      "drive-connected", "drive-disconnected")]
        self._bookmark_monitor = None
        try:
            self._bookmark_monitor = Gio.File.new_for_path(BOOKMARKS).monitor_file(Gio.FileMonitorFlags.NONE, None)
            self._bookmark_monitor.connect("changed", lambda *_: self._queue_rebuild())
        except GLib.Error:
            pass
        self._trash_monitor = None
        try:
            th = trash.home_trash()
            th.ensure()
            self._trash_monitor = Gio.File.new_for_path(th.files).monitor_directory(Gio.FileMonitorFlags.NONE, None)
            self._trash_monitor.connect("changed", lambda *_: self._queue_rebuild())
        except (GLib.Error, OSError):
            pass
        self._rebuild_source = 0
        self.connect("destroy", self._destroyed)
        self.rebuild()

    def _destroyed(self, *_):
        for h in self._handlers:
            self.volumes.disconnect(h)
        self._handlers = []
        for mon in (self._bookmark_monitor, self._trash_monitor):
            if mon is not None:
                mon.cancel()
        if self._rebuild_source:
            GLib.source_remove(self._rebuild_source)

    def _queue_rebuild(self):
        if not self._rebuild_source:
            self._rebuild_source = GLib.timeout_add(200, self._rebuild_now)

    def _rebuild_now(self):
        self._rebuild_source = 0
        self.rebuild()
        return False

    # ------------------------------------------------------------ content --
    def rebuild(self):
        for child in self.list.get_children():
            self.list.remove(child)
        self._sections = {}
        home = os.path.expanduser("~")
        add = self._add
        add(None, PlaceRow("place", "Home", "user-home-symbolic", home))
        for key, label, path in user_dirs():
            add(None, PlaceRow("place", label, DIR_ICONS.get(key, "folder-symbolic"), path))
        add(None, PlaceRow("recent", "Recent", "document-open-recent-symbolic", "recent:"))
        full = not trash.is_empty()
        add(None, PlaceRow("trash", "Trash", "user-trash-full-symbolic" if full else "user-trash-symbolic",
                           "trash:"))

        # Devices
        add("Devices", PlaceRow("computer", "Computer", "computer-symbolic", "computer:",
                                tooltip="Your folders and drives"))
        add("Devices", PlaceRow("place", "File system", "drive-harddisk-symbolic", "/",
                                tooltip="The whole file system"))
        network_rows = []
        seen_volumes = set()
        for mount in self.volumes.get_mounts():
            if mount.is_shadowed():
                continue
            root = mount.get_root()
            path = root.get_path()
            volume = mount.get_volume()
            if volume is not None:
                seen_volumes.add(volume)
            label = mount.get_name()
            icon = _symbolic(mount.get_symbolic_icon() or mount.get_icon(), "drive-removable-media-symbolic")
            uri = root.get_uri()
            eject = None
            if mount.can_eject() or mount.can_unmount():
                eject = (lambda m=mount: self.emit("eject", m))
            location = path or uri
            if not uri.startswith("file://") or (path and path.startswith(os.path.join(
                    os.environ.get("XDG_RUNTIME_DIR", "/run/user/%d" % os.getuid()), "gvfs"))):
                network_rows.append(PlaceRow("mount", label, icon, location, mount, eject, tooltip=uri))
            else:
                add("Devices", PlaceRow("mount", label, icon, location, mount, eject, tooltip=path))
        for volume in self.volumes.get_volumes():
            if volume in seen_volumes or volume.get_mount() is not None:
                continue
            if not volume.can_mount():
                continue
            icon = _symbolic(volume.get_symbolic_icon() or volume.get_icon(), "drive-harddisk-symbolic")
            add("Devices", PlaceRow("volume", volume.get_name(), icon, None, volume,
                                    tooltip="Not mounted: click to open"))

        # Network: GVfs bookmarks and network mounts. Bookmarks: local folders.
        local, remote = [], []
        for uri, label in read_bookmarks():
            path = names.uri_to_path(uri)
            if path is not None:
                if os.path.isdir(path):
                    local.append(PlaceRow("bookmark", label, "folder-symbolic", path, tooltip=path))
            else:
                remote.append(PlaceRow("network", label, "folder-remote-symbolic", uri, tooltip=uri))
        for row in network_rows + remote:
            add("Network", row)
        for row in local:
            row.bookmark_uri = names.path_to_uri(row.location)
            add("Bookmarks", row)
        self.list.show_all()
        self.select_location(self._current)

    def _add(self, section, row):
        row.section = section
        if section and section not in self._sections:
            self._sections[section] = row
        self.list.add(row)

    def _header(self, row, before):
        section = getattr(row, "section", None)
        if section and (before is None or getattr(before, "section", None) != section):
            label = kiteui.section_label(section)
            label.set_margin_top(14)
            label.set_margin_bottom(4)
            label.set_margin_start(12)
            row.set_header(label)
        else:
            row.set_header(None)

    def select_location(self, location):
        self._current = location
        best, best_len = None, -1
        for row in self.list.get_children():
            loc = row.location
            if not loc or location is None:
                continue
            if loc == location:
                best, best_len = row, 10 ** 6
                break
            # The deepest place that contains the location, but Home and
            # Computer only when they are exactly the location.
            if loc not in ("/", os.path.expanduser("~")) and location.startswith(loc.rstrip("/") + "/") \
                    and len(loc) > best_len:
                best, best_len = row, len(loc)
        if best is not None:
            self.list.select_row(best)
        else:
            self.list.unselect_all()

    # ------------------------------------------------------------ clicks ---
    def _activated(self, _list, row):
        if row.kind == "volume":
            self._mount_volume(row.obj)
            return
        if row.kind == "network":
            self._mount_uri(row.location)
            return
        if row.location:
            self.emit("open", row.location)

    def _mount_volume(self, volume):
        op = Gtk.MountOperation(parent=self.get_toplevel())

        def done(vol, result):
            try:
                vol.mount_finish(result)
            except GLib.Error as e:
                if not e.matches(Gio.io_error_quark(), Gio.IOErrorEnum.FAILED_HANDLED):
                    self.emit("failed", "Could not open “%s”: %s" % (vol.get_name(), e.message))
                return
            mount = vol.get_mount()
            if mount is not None and mount.get_root().get_path():
                self.emit("open", mount.get_root().get_path())
        volume.mount(Gio.MountMountFlags.NONE, op, None, done)

    def _mount_uri(self, uri):
        gfile = Gio.File.new_for_uri(uri)
        path = gfile.get_path()
        if path and os.path.isdir(path):
            self.emit("open", path)
            return
        op = Gtk.MountOperation(parent=self.get_toplevel())

        def done(f, result):
            try:
                f.mount_enclosing_volume_finish(result)
            except GLib.Error as e:
                if not e.matches(Gio.io_error_quark(), Gio.IOErrorEnum.ALREADY_MOUNTED):
                    if not e.matches(Gio.io_error_quark(), Gio.IOErrorEnum.FAILED_HANDLED):
                        self.emit("failed", "Could not connect to %s: %s" % (uri, e.message))
                    return
            local = f.get_path()
            if local:
                self.emit("open", local)
            else:
                self.emit("failed", "%s is connected, but KiteOS Files needs GVfs's FUSE folder "
                                    "(package gvfs-fuse) to show it." % uri)
        gfile.mount_enclosing_volume(Gio.MountMountFlags.NONE, op, None, done)

    def _pressed(self, _list, event):
        if event.type != Gdk.EventType.BUTTON_PRESS or event.button not in (2, 3):
            return False
        row = self.list.get_row_at_y(int(event.y))
        if row is None:
            return False
        if event.button == 2:
            if row.location and row.kind not in ("volume", "network"):
                self.emit("open-tab", row.location)
                return True
            return False
        menu = Gtk.Menu()
        kiteui.add_class(menu, "kite-files-menu")

        def item(text, cb):
            mi = Gtk.MenuItem(label=text)
            mi.connect("activate", lambda *_: cb())
            menu.append(mi)
        if row.location and row.kind not in ("volume", "network"):
            item("Open", lambda: self.emit("open", row.location))
            item("Open in new tab", lambda: self.emit("open-tab", row.location))
            if row.kind not in ("trash", "recent", "computer"):
                item("Open in new window", lambda: Gio.Application.get_default().open_window(row.location))
        if row.kind == "trash":
            item("Empty Trash", lambda: self.get_toplevel().activate_action("empty-trash", None))
        if row.kind == "bookmark":
            item("Remove from bookmarks", lambda: remove_bookmark(row.bookmark_uri))
        if row.kind == "mount" and row.obj is not None and (row.obj.can_eject() or row.obj.can_unmount()):
            item("Eject" if row.obj.can_eject() else "Unmount", lambda: self.emit("eject", row.obj))
        if not menu.get_children():
            return False
        menu.show_all()
        menu.attach_to_widget(self.list, None)
        menu.popup_at_pointer(event)
        return True

    # ------------------------------------------------------------- drops ---
    def _drag_motion(self, _list, ctx, x, y, time):
        row = self.list.get_row_at_y(y)
        if row is not None and (row.kind in ("trash", "place", "bookmark") or
                                (row.kind == "mount" and row.location and row.location.startswith("/"))):
            self.list.drag_highlight_row(row)
            Gdk.drag_status(ctx, Gdk.DragAction.MOVE if row.kind == "trash" else ctx.get_suggested_action(), time)
        else:
            self.list.drag_unhighlight_row()
            Gdk.drag_status(ctx, 0, time)
        return True

    def _drag_received(self, _list, ctx, x, y, data, _info, time):
        row = self.list.get_row_at_y(y)
        paths = [p for p in (names.uri_to_path(u) for u in (data.get_uris() or [])) if p]
        if row is None or not paths:
            return
        if row.kind == "trash":
            self.emit("dropped", paths, "trash:", "trash")
            return
        if not (row.location and row.location.startswith("/")):
            return
        try:
            same = os.lstat(paths[0]).st_dev == os.stat(row.location).st_dev
        except OSError:
            same = False
        self.emit("dropped", paths, row.location, "move" if same else "copy")


def _symbolic(gicon, fallback):
    if isinstance(gicon, Gio.ThemedIcon):
        for name in gicon.get_names():
            return name if name.endswith("-symbolic") else name + "-symbolic"
    return fallback
