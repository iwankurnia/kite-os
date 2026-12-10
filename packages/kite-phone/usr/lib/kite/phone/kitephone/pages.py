"""The Phone app's Photos and Manage pages (owner, 2026-12-08: an app
manager and a gallery, with drag and drop to Files). GTK 3; the Phone app
requires the versions before it imports this. The work on the phone is
kitephone.library's, run off the main loop.

Photos: the phone's photos and videos, newest first, 120 at a time (more as
the grid is scrolled to its end); thumbnails read in bundles and kept in the
cache. Double-click opens one here; dragging one or a selection into Files
(or anywhere that takes files) copies them there; Save puts the selection in
Pictures > Phone. Files dropped on the page go to the phone's Download folder.

Files: the phone's storage, folder by folder (hidden files behind a switch).
A click opens a folder or a file; dragging one into Files here copies it;
files and folders dropped on the page go into the folder shown. Its menu
saves to Downloads, renames and deletes (on the phone: there is no bin).

Manage: every app on the phone with its version and size (All, System or
User, the apps a person installed, first), sorted by name or size. Open, Stop, Save APK and
Uninstall (apps a person installed); dragging an app into Files saves its
APK there. An APK (or a folder of one app's APKs) dropped on the page, or
chosen with Install, is installed on the phone.

Battery: nothing is read until a page is shown, and nothing runs while it
is not; a drag copies only what it carries.
"""
import os
import time
from datetime import datetime

from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk

import kiteui
import kitetouch  # noqa: E402  (beside kiteui)

from . import adb as adbmod
from . import companion, library

URI_TARGETS = [Gtk.TargetEntry.new("text/uri-list", 0, 0)]
DEBUG = bool(os.environ.get("KITE_PHONE_DEBUG"))


def debug(*words):
    if DEBUG:
        import sys
        print("kite-phone:", *words, file=sys.stderr, flush=True)
DRAG_WAIT = 30 * 60             # a drop waits at most this long for the copy from the phone


def pictures_dir():
    return GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES) or \
        os.path.join(os.path.expanduser("~"), "Pictures")


def dropped_paths(data):
    out = []
    for uri in data.get_uris() or []:
        try:
            path, _host = GLib.filename_from_uri(uri)
        except GLib.Error:
            continue
        if path and os.path.exists(path):
            out.append(path)
    return out


def head_row(title, on_rescan=None):
    """A page's head: its title at the left, room for buttons at the right
    (the last of them, with ON_RESCAN, reads the phone again)."""
    row = Gtk.Box(spacing=8)
    row.set_margin_start(24)
    row.set_margin_end(24)
    row.set_margin_top(20)
    row.set_margin_bottom(12)
    name = kiteui.label(title, "kite-title")
    row.pack_start(name, False, False, 0)
    count = kiteui.label("", "kite-muted")
    count.set_valign(Gtk.Align.END)
    count.set_margin_bottom(3)
    row.pack_start(count, False, False, 0)
    row.again = None
    if on_rescan is not None:
        again = kiteui.round_button("view-refresh-symbolic", "Read the phone again", compact=True)
        again.connect("clicked", lambda *_: on_rescan())
        row.pack_end(again, False, False, 0)
        row.again = again
    return row, count


def scanning(button, on):
    """The rescan button turns while the phone is read (owner, 2026-12-08:
    to see that it is scanning); only then: no animation runs otherwise."""
    if button is not None:
        ctx = button.get_style_context()
        (ctx.add_class if on else ctx.remove_class)("kite-phone-scanning")


class DragOut:
    """Files on the phone dragged out: copied here when the drag starts, and
    handed over as files when they are dropped (the window keeps drawing
    while the drop waits for the copy)."""

    def __init__(self, jobs):
        self.paths, self.pending, self.failed = [], len(jobs), 0
        for job in jobs:
            kiteui.run_async(job, done=self.done, failed=self.fail)

    def done(self, path):
        debug("drag copy done", path)
        self.pending -= 1
        if path:
            self.paths.append(path)
        else:
            self.failed += 1

    def fail(self, _e):
        debug("drag copy failed", _e)
        self.pending -= 1
        self.failed += 1
        return False

    def wait(self):
        ctx = GLib.MainContext.default()
        until = time.monotonic() + DRAG_WAIT
        while self.pending > 0 and time.monotonic() < until:
            ctx.iteration(True)
        return list(self.paths)


class Page(Gtk.Box):
    """What both pages share: the phone they show, a note at their top."""

    def __init__(self, win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.win = win
        self.lib = None
        self.key = None
        self.shown = False

    def set_phone(self, phone):
        """The phone (GetState's) or None. The same phone reached under
        another adb name (its address, its Wi-Fi announcement: the agent
        moves between them) carries on as it is; another phone, or the
        phone gone, starts again (found 2026-12-08: each move cleared the
        page, and a drag out of it lost its source)."""
        serial = phone.get("serial") if phone and phone.get("state") == "device" else None
        key = phone["id"] if serial else None
        if key is not None and key == self.key:
            self.lib.serial = serial
            return
        if key == self.key:
            return
        self.key = key
        self.lib = library.Library(adbmod.Adb(), serial, phone["id"]) if key else None
        self.reset()
        if self.shown:
            self.load()

    def rescan(self):
        """Read the phone again and change only what changed."""
        self.load()

    def busy(self, on):
        self.loading = on
        scanning(getattr(self, "again", None), on)

    def show_now(self, on):
        self.shown = on
        if on:
            self.load()

    def note(self, text, kind=None):
        self.win.show_banner(text, kind)

    def reset(self):
        pass

    def load(self):
        pass


# ---------------------------------------------------------------- Photos
def no_touch_hover(widget):
    """No hover look from a finger (owner, 2026-12-10: "scrolling still
    hovering the item"; 2026-12-07: no hover from touch): a list lights the
    row under the pointer on an enter or a motion, and a finger brings both.
    Connect after a drag source: its handlers still see the finger."""
    def touch(_w, event):
        return kitetouch.touch_crossing(event) if event.type in (
            Gdk.EventType.ENTER_NOTIFY, Gdk.EventType.LEAVE_NOTIFY) else kitetouch.is_touch(event)
    widget.connect("enter-notify-event", touch)
    widget.connect("motion-notify-event", touch)


class TileFlash(kitetouch.GrabFlash):
    """The grabbed flash (kitetouch, as in KiteOS Files) over a held tile of
    a GtkFlowBox, painted over it after the list has drawn it."""

    def __init__(self, flow):
        self.flow = flow
        super().__init__(lambda _child: flow.queue_draw())
        flow.connect_after("draw", self._draw)

    def _draw(self, flow, cr):
        level = self.level()
        if level > 0 and self.item is not None:
            a = self.item.get_allocation()
            kitetouch.paint_grab(cr, a.x, a.y, a.width, a.height, kitetouch.accent_of(flow), level)
        return False


class PhotosPage(Page):
    PAGE = 120
    TILE = 132

    def __init__(self, win):
        super().__init__(win)
        self.items = []
        self.total = 0
        self.loading = False
        self.tiles = {}             # thumb name -> its Gtk.Image
        self.drag = None
        head, self.count = head_row("Photos", self.rescan)
        self.again = head.again
        self.save_button = kiteui.pill_button("Save to Pictures", icon="document-save-symbolic", compact=True)
        self.save_button.set_sensitive(False)
        self.save_button.connect("clicked", lambda *_: self.save_selected())
        send = kiteui.pill_button("Send to phone...", icon="document-send-symbolic", compact=True, flat=True)
        send.connect("clicked", lambda *_: self.choose_and_send())
        head.pack_end(self.save_button, False, False, 0)
        head.pack_end(send, False, False, 0)
        self.pack_start(head, False, False, 0)

        self.flow = Gtk.FlowBox(homogeneous=True, selection_mode=Gtk.SelectionMode.MULTIPLE,
                                activate_on_single_click=False, max_children_per_line=40,
                                min_children_per_line=2, row_spacing=4, column_spacing=4,
                                valign=Gtk.Align.START)
        self.flow.connect("child-activated", kitetouch.unless_touch(lambda _f, child: self.open_item(child.item)))
        self.flow.connect("selected-children-changed", lambda *_: self.save_button.set_sensitive(
            bool(self.flow.get_selected_children())))
        # A finger, as in KiteOS Files (owner, 2026-12-10): a tap selects a
        # photo, a tap on a selected photo opens it; a selected photo held
        # flashes (grabbed), lifted then it is the compositor's right click
        # (the menu below), moved past the drag distance it is dragged. A
        # slide only scrolls. Before the drag source and the right-click:
        # its handlers go first.
        self.flash = TileFlash(self.flow)
        kitetouch.hold_gate(self.flow, lambda x, y: self.flow.get_child_at_pos(int(x), int(y)),
                            on_hold=self.on_hold, on_unhold=self.on_unhold,
                            is_selected=lambda child: child.is_selected(),
                            select=lambda child: kitetouch.select_only(self.flow, child),
                            activate=lambda child: self.open_item(child.item))
        # a right-click: Open, Save to Pictures, Delete (owner, 2026-12-08)
        self.flow.connect("button-press-event", self.on_press)
        self.empty = kiteui.label("", "kite-muted", wrap=True, xalign=0.5)
        self.empty.set_no_show_all(True)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin=24)
        body.set_margin_top(0)
        body.pack_start(self.empty, False, False, 0)
        body.pack_start(self.flow, False, False, 0)
        self.more = kiteui.label("", "kite-muted", xalign=0.5)
        body.pack_start(self.more, False, False, 0)
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroller.add(body)
        scroller.connect("edge-reached", lambda _s, pos: pos == Gtk.PositionType.BOTTOM and self.load())
        self.pack_start(scroller, True, True, 0)

        # into Files: the selection; from Files: to the phone
        self.flow.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, URI_TARGETS, Gdk.DragAction.COPY)
        self.flow.connect("drag-begin", self.on_drag_begin)
        self.flow.connect("drag-data-get", self.on_drag_get)
        self.flow.connect("drag-end", lambda *_: setattr(self, "drag", None))
        self.drag_dest_set(Gtk.DestDefaults.ALL, URI_TARGETS, Gdk.DragAction.COPY)
        self.connect("drag-data-received", self.on_drop)

    def reset(self):
        self.items, self.total, self.tiles = [], 0, {}
        self.busy(False)
        for c in self.flow.get_children():
            self.flow.remove(c)
        self.count.set_text("")
        self.more.set_text("")
        self.show_empty("The phone is not connected. Its photos show here when it is." if not self.lib else "")

    def show_empty(self, text):
        self.empty.set_text(text)
        self.empty.set_visible(bool(text))

    def rescan(self):
        """The newest photos again: new ones go in at the top, gone ones go;
        the rest stays where it is (no clearing, the scroll kept)."""
        lib = self.lib
        if lib is None or self.loading:
            return
        if not self.items:
            self.load()
            return
        self.busy(True)
        count = max(self.PAGE, len(self.items))
        kiteui.run_async(lambda: lib.media(0, count), done=lambda res: self.got_rescan(lib, res),
                         failed=lambda e: self.got_rescan(lib, None))

    def got_rescan(self, lib, res):
        if lib is not self.lib:
            return False
        self.busy(False)
        if res is None:
            return False
        children = {c.item["id"]: c for c in self.flow.get_children()}
        fresh = res["items"]
        keep = {it["id"] for it in fresh}
        for item_id, child in children.items():
            if item_id not in keep:
                self.tiles.pop(companion.thumb_name(child.item), None)
                self.flow.remove(child)
        new = []
        for pos, it in enumerate(fresh):
            if it["id"] not in children:
                child = self.tile(it)
                self.flow.insert(child, pos)
                child.show_all()
                new.append(it)
        self.items = fresh + [it for it in self.items[len(fresh):] if it["id"] not in keep]
        self.total = res["total"]
        self.count.set_text("%d" % self.total)
        self.show_empty("" if self.items else "No photos or videos on the phone.")
        if new:
            kiteui.run_async(lambda: lib.thumbs(new), done=lambda paths: self.got_thumbs(lib, paths))
        return False

    def load(self):
        """The next PAGE photos (the first when there are none yet)."""
        lib = self.lib
        if lib is None or self.loading or (self.items and len(self.items) >= self.total):
            return
        self.busy(True)
        if not self.items:
            self.show_empty("Reading the phone's photos...")
        offset = len(self.items)
        kiteui.run_async(lambda: lib.media(offset, self.PAGE), done=lambda res: self.got_media(lib, res),
                         failed=lambda e: self.got_media(lib, None))

    def got_media(self, lib, res):
        if lib is not self.lib:
            return False
        self.busy(False)
        if res is None:
            self.show_empty("The phone's photos could not be read. They need the KiteOS Phone companion "
                            "1.0.27 or later on the phone (it is updated when the phone connects).")
            return False
        self.total = res["total"]
        new = res["items"]
        self.items += new
        if not self.items:
            self.show_empty("No photos or videos on the phone.")
            return False
        self.show_empty("")
        self.count.set_text("%d" % self.total)
        for it in new:
            self.flow.add(self.tile(it))
        self.flow.show_all()
        left = self.total - len(self.items)
        self.more.set_text("Scroll for more" if left > 0 else "")
        kiteui.run_async(lambda: lib.thumbs(new), done=lambda paths: self.got_thumbs(lib, paths))
        return False

    def tile(self, it):
        over = Gtk.Overlay()
        image = Gtk.Image()
        image.set_size_request(self.TILE, self.TILE)
        image.get_style_context().add_class("kite-phone-thumb")
        over.add(image)
        if it["kind"] == "video":
            badge = Gtk.Box(spacing=4, halign=Gtk.Align.END, valign=Gtk.Align.END)
            badge.get_style_context().add_class("kite-phone-badge")
            badge.pack_start(kiteui.icon_image("media-playback-start-symbolic", 12), False, False, 0)
            secs = it["duration"] // 1000
            badge.pack_start(kiteui.label("%d:%02d" % (secs // 60, secs % 60)), False, False, 0)
            over.add_overlay(badge)
        child = Gtk.FlowBoxChild()
        child.add(over)
        child.item = it
        when = datetime.fromtimestamp(it["taken"] / 1000).strftime("%-d %B %Y, %H:%M") if it["taken"] else ""
        child.set_tooltip_text("\n".join(x for x in (it["name"], when, kiteui.format_size(it["size"])) if x))
        self.tiles[companion.thumb_name(it)] = image
        return child

    def got_thumbs(self, lib, paths):
        if lib is not self.lib:
            return
        for name, path in paths.items():
            image = self.tiles.get(name)
            if image is None:
                continue
            try:
                pb = GdkPixbuf.Pixbuf.new_from_file(path)
                image.set_from_pixbuf(kiteui.square_pixbuf(pb, self.TILE))
            except GLib.Error:
                pass

    def on_hold(self, child):
        self.flash.start(child)
        # held: the slide that follows drags instead of scrolling
        scroller = self.flow.get_ancestor(Gtk.ScrolledWindow)
        if scroller is not None:
            scroller.set_kinetic_scrolling(False)

    def on_unhold(self, _child):
        self.flash.stop()
        scroller = self.flow.get_ancestor(Gtk.ScrolledWindow)
        if scroller is not None:
            scroller.set_kinetic_scrolling(True)

    def selected_items(self):
        return [c.item for c in self.flow.get_selected_children()]

    def on_press(self, flow, event):
        if event.type != Gdk.EventType.BUTTON_PRESS or event.button != 3:
            return False
        child = flow.get_child_at_pos(int(event.x), int(event.y))
        if child is None:
            return False
        if not child.is_selected():
            flow.unselect_all()
            flow.select_child(child)
        items = self.selected_items()
        one = len(items) == 1
        kiteui.popup_menu(flow, event, [
            ("Open", lambda: self.open_item(items[0]), one, "document-open-symbolic"),
            ("Save to Pictures", self.save_selected, True, "document-save-symbolic"),
            None,
            ("Delete..." if one else "Delete %d..." % len(items), lambda: self.delete_items(items), True,
             "user-trash-symbolic"),
        ])
        return True

    def delete_items(self, items):
        lib = self.lib
        what = items[0]["name"] if len(items) == 1 else "%d photos and videos" % len(items)
        if lib is None or not kiteui.confirm(self.win, "Delete %s?" % what,
                                             "They are deleted from the phone." if len(items) > 1 else
                                             "It is deleted from the phone.", ok="Delete", destructive=True):
            return

        def done(n):
            if n < len(items):
                self.note("%d of %d could not be deleted." % (len(items) - n, len(items)), "error")
            self.rescan()
        kiteui.run_async(lambda: sum(1 for it in items if lib.delete_media(it)), done=done)

    def open_item(self, item):
        lib = self.lib
        if lib is None:
            return

        def opened(path):
            if not path:
                self.note("%s could not be copied from the phone." % item["name"], "error")
                return
            try:
                Gio.AppInfo.launch_default_for_uri(GLib.filename_to_uri(path), None)
            except GLib.Error as e:
                self.note("%s could not be opened: %s" % (item["name"], e.message), "error")
        kiteui.run_async(lambda: lib.cached(item), done=opened)

    def save_selected(self):
        lib, items = self.lib, self.selected_items()
        if lib is None or not items:
            return
        folder = os.path.join(pictures_dir(), "Phone")
        self.save_button.set_sensitive(False)

        def work():
            return sum(1 for it in items if lib.pull(it["path"], folder, it["name"]))

        def done(n):
            self.save_button.set_sensitive(True)
            if n == len(items):
                self.note("Saved %d to Pictures > Phone." % n if n > 1 else "Saved to Pictures > Phone.")
            else:
                self.note("%d of %d could not be copied from the phone." % (len(items) - n, len(items)), "error")
        kiteui.run_async(work, done=done)

    # dragging out
    def on_drag_begin(self, flow, ctx):
        items = self.selected_items()
        lib = self.lib
        if not items or lib is None:
            self.drag = None
            return
        self.drag = DragOut([(lambda it=it: lib.cached(it)) for it in items])
        image = self.tiles.get(companion.thumb_name(items[0]))
        pb = image.get_pixbuf() if image is not None else None
        if pb is not None:
            Gtk.drag_set_icon_pixbuf(ctx, pb.scale_simple(72, 72, GdkPixbuf.InterpType.BILINEAR), 36, 36)

    def on_drag_get(self, _flow, _ctx, data, _info, _time):
        if self.drag is None:
            return
        paths = self.drag.wait()
        if self.drag.failed:
            self.note("%d could not be copied from the phone." % self.drag.failed, "error")
        data.set_uris([GLib.filename_to_uri(p) for p in paths])

    # to the phone
    def on_drop(self, _w, ctx, _x, _y, data, _info, time_):
        if Gtk.drag_get_source_widget(ctx) is self.flow:
            return                                  # dropped back on itself
        self.send(dropped_paths(data))

    def choose_and_send(self):
        dialog = Gtk.FileChooserNative.new("Send to the phone", self.win, Gtk.FileChooserAction.OPEN, "Send", None)
        dialog.set_select_multiple(True)
        if dialog.run() == Gtk.ResponseType.ACCEPT:
            self.send([f.get_path() for f in dialog.get_files() if f.get_path()])
        dialog.destroy()

    def send(self, paths):
        lib = self.lib
        files = [p for p in paths if os.path.isfile(p)]
        if not files:
            if paths:
                self.note("Only files can be sent to the phone, not folders.", "error")
            return
        if lib is None:
            self.note("The phone is not connected.", "error")
            return
        self.note("Sending %d to the phone..." % len(files) if len(files) > 1 else
                  "Sending %s to the phone..." % os.path.basename(files[0]))

        def done(n):
            if n == len(files):
                self.note("Sent to the phone's Download folder.")
                if self.shown:                      # a photo sent comes in at the top
                    self.rescan()
            else:
                self.note("%d of %d could not be sent." % (len(files) - n, len(files)), "error")
        kiteui.run_async(lambda: sum(1 for p in files if lib.push(p)), done=done)


# ----------------------------------------------------------------- Files
class FilesPage(Page):
    ICON = 24

    def __init__(self, win):
        super().__init__(win)
        self.folder = library.PHONE_HOME
        self.entries = []
        self.loading = False
        self.drag = None
        head, self.count = head_row("Files", self.rescan)
        self.again = head.again
        self.up = kiteui.round_button("go-up-symbolic", "Up a folder", compact=True)
        self.up.connect("clicked", lambda *_: self.go(os.path.dirname(self.folder)))
        self.where = kiteui.label("", "kite-muted")
        self.where.set_ellipsize(1)                 # the start of a long path goes first
        self.where.set_valign(Gtk.Align.END)
        self.where.set_margin_bottom(3)
        # hidden files: a switch with its name (owner, 2026-12-08)
        self.hidden = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.hidden.connect("notify::active", lambda *_: self.fill())
        hidden_row = Gtk.Box(spacing=8, valign=Gtk.Align.CENTER)
        hidden_row.pack_start(kiteui.label("Hidden files"), False, False, 0)
        hidden_row.pack_start(self.hidden, False, False, 0)
        hidden_row.set_margin_end(8)
        new = kiteui.pill_button("New folder", icon="folder-new-symbolic", compact=True, flat=True)
        new.connect("clicked", lambda *_: self.new_folder())
        send = kiteui.pill_button("Send here...", icon="document-send-symbolic", compact=True)
        send.connect("clicked", lambda *_: self.choose_and_send())
        head.remove(self.count)
        head.pack_start(self.where, True, True, 0)
        for w in (send, new, hidden_row):
            head.pack_end(w, False, False, 0)
        head.pack_start(self.up, False, False, 0)
        head.reorder_child(self.up, 0)              # before the title
        self.pack_start(head, False, False, 0)
        # as Files here (owner, 2026-12-08): a click chooses (Ctrl or Shift
        # for more, to drag several), a double-click opens, a right-click
        # gives the menu
        self.card = kiteui.Card()
        self.card.set_selection_mode(Gtk.SelectionMode.MULTIPLE)
        self.card.set_activate_on_single_click(False)
        self.card.set_valign(Gtk.Align.START)
        # dragged into Files here: the list is the drag source, as the photo
        # grid is (a row's own drag never started once the list chose rows:
        # it took the press for choosing), carrying the chosen rows or the
        # one pressed on
        self.pressed = None
        self.card.connect("button-press-event", self.on_card_press)
        self.card.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, URI_TARGETS, Gdk.DragAction.COPY)
        self.card.connect("drag-begin", lambda _w, ctx: self.on_drag_begin(self.pressed, ctx))
        self.card.connect("drag-data-get", self.on_drag_get)
        self.card.connect("drag-failed", lambda _w, _c, result: debug("files drag failed:", result) or False)
        no_touch_hover(self.card)
        self.card.connect("drag-end", lambda *_: setattr(self, "drag", None))
        self.empty = kiteui.label("", "kite-muted", wrap=True, xalign=0.5)
        self.empty.set_no_show_all(True)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin=24)
        body.set_margin_top(0)
        body.pack_start(self.empty, False, False, 0)
        body.pack_start(self.card, False, False, 0)
        self.scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.scroller.add(body)
        self.pack_start(self.scroller, True, True, 0)
        self.drag_dest_set(Gtk.DestDefaults.ALL, URI_TARGETS, Gdk.DragAction.COPY)
        self.connect("drag-data-received", self.on_drop)

    def reset(self):
        self.folder, self.entries = library.PHONE_HOME, []
        self.busy(False)
        self.card.clear()
        self.card.hide()
        self.where.set_text("")
        self.show_empty("The phone is not connected. Its files show here when it is." if not self.lib else "")

    def show_empty(self, text):
        self.empty.set_text(text)
        self.empty.set_visible(bool(text))

    def load(self):
        if not self.entries:
            self.go(self.folder)

    def rescan(self):
        self.go(self.folder, again=True)

    def go(self, folder, again=False):
        """Show FOLDER; AGAIN: the same folder read again, the list changed
        only if what is in it did, the scroll kept."""
        lib = self.lib
        if lib is None or not library.phone_path_ok(folder):
            return
        self.busy(True)

        def done(entries):
            if lib is not self.lib:
                return
            self.busy(False)
            if entries is None:
                self.note("%s could not be opened on the phone." % folder, "error")
                return
            same = folder == self.folder
            if same and entries == self.entries and self.card.get_children():
                return
            self.folder, self.entries = folder, entries
            self.fill()
            if not (again and same):
                self.scroller.get_vadjustment().set_value(0)
        kiteui.run_async(lambda: lib.listing(folder), done=done, failed=lambda e: done(None))

    def fill(self):
        self.card.clear()
        shown = [e for e in self.entries if self.hidden.get_active() or not e["name"].startswith(".")]
        home = os.path.normpath(self.folder) == library.PHONE_HOME
        self.where.set_text("Phone" + ("" if home else self.folder[len(library.PHONE_HOME):]
                                       if self.folder.startswith(library.PHONE_HOME + "/") else
                                       " · " + self.folder))
        self.up.set_sensitive(os.path.normpath(self.folder) not in ("/storage",))
        self.show_empty("" if shown else "This folder is empty.")
        for e in shown:
            self.card.add_row(self.row(e))
        self.card.set_visible(bool(shown))
        self.card.show_all()

    def row(self, e):
        if e["dir"]:
            icon, words = "folder", ""
        else:
            kind, _sure = Gio.content_type_guess(e["name"], None)
            gicon = Gio.content_type_get_icon(kind)
            icon = next((n for n in gicon.get_names() if Gtk.IconTheme.get_default().has_icon(n)),
                        "text-x-generic") if hasattr(gicon, "get_names") else "text-x-generic"
            words = library.human_size(e["size"])
        when = datetime.fromtimestamp(e["mtime"]).strftime("%-d %b %Y, %H:%M") if e["mtime"] else ""
        more = kiteui.round_button("view-more-symbolic", "More", compact=True)
        more.connect("button-press-event", lambda w, ev: self.menu(w, ev, e) or True)
        row = kiteui.Row(e["name"], " · ".join(x for x in (words, when) if x),
                         icon=kiteui.icon_image(icon, self.ICON), control=more)
        row.entry = e
        row.set_selectable(True)
        row.set_activatable(True)               # a double-click (activate_on_single_click off)
        row.set_can_focus(True)
        row.on_activate = (lambda: self.go(e["path"])) if e["dir"] else (lambda: self.open(e))
        return row

    def chosen(self, row):
        """The rows a drag or a menu acts on: the selection when ROW is in it,
        else ROW alone (now chosen)."""
        selected = self.card.get_selected_rows()
        if row is None or row in selected:
            return [r.entry for r in selected]
        self.card.unselect_all()
        self.card.select_row(row)
        return [row.entry]

    def menu(self, widget, event, e):
        row = widget if isinstance(widget, Gtk.ListBoxRow) else widget.get_ancestor(Gtk.ListBoxRow)
        if row is not None:
            self.chosen(row)
        kiteui.popup_menu(widget, event, [
            ("Open", lambda: self.go(e["path"]) if e["dir"] else self.open(e), True, "document-open-symbolic"),
            ("Save to Downloads", lambda: self.save(e), True, "document-save-symbolic"),
            ("Rename...", lambda: self.rename(e), True, "document-edit-symbolic"),
            None,
            ("Delete...", lambda: self.delete(e), True, "user-trash-symbolic"),
        ])
        return True

    def local_copy(self, e):
        """The file or folder in the cache here (for opening and dragging)."""
        lib = self.lib
        import hashlib
        folder = library.cache_dir("browse", lib.phone_id, hashlib.sha1(e["path"].encode()).hexdigest()[:16])
        if os.path.isdir(folder):
            import shutil
            shutil.rmtree(folder, ignore_errors=True)
        return lib.pull_any(e["path"], folder, e["name"])

    def open(self, e):
        if self.lib is None:
            return

        def opened(path):
            if not path:
                self.note("%s could not be copied from the phone." % e["name"], "error")
                return
            try:
                Gio.AppInfo.launch_default_for_uri(GLib.filename_to_uri(path), None)
            except GLib.Error as err:
                self.note("%s could not be opened: %s" % (e["name"], err.message), "error")
        kiteui.run_async(lambda: self.local_copy(e), done=opened)

    def save(self, e):
        lib = self.lib
        if lib is None:
            return
        folder = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD) or os.path.expanduser("~")
        self.note("Copying %s from the phone..." % e["name"])
        kiteui.run_async(lambda: lib.pull_any(e["path"], folder, e["name"]), done=lambda path: self.note(
            "Saved %s in Downloads." % os.path.basename(path) if path else
            "%s could not be copied from the phone." % e["name"], None if path else "error"))

    def rename(self, e):
        lib = self.lib
        name = kiteui.ask_text(self.win, "Rename", None, value=e["name"], ok="Rename")
        if lib is None or not name or name == e["name"]:
            return
        kiteui.run_async(lambda: lib.rename(e["path"], name), done=lambda ok: (
            self.go(self.folder, again=True) if ok else self.note("%s could not be renamed (is the name taken?)." % e["name"],
                                                      "error")))

    def delete(self, e):
        lib = self.lib
        what = "the folder %s and everything in it" % e["name"] if e["dir"] else e["name"]
        if lib is None or not kiteui.confirm(self.win, "Delete %s?" % e["name"],
                                             "It is deleted from the phone for good: %s." % what,
                                             ok="Delete", destructive=True):
            return
        kiteui.run_async(lambda: lib.delete(e["path"]), done=lambda ok: (
            self.go(self.folder, again=True) if ok else self.note("%s could not be deleted." % e["name"], "error")))

    def new_folder(self):
        lib = self.lib
        name = kiteui.ask_text(self.win, "New folder", None, value="New folder", ok="Create")
        if lib is None or not name:
            return
        kiteui.run_async(lambda: lib.make_folder(self.folder, name), done=lambda ok: (
            self.go(self.folder, again=True) if ok else self.note("The folder could not be made.", "error")))

    def on_card_press(self, card, event):
        """The row under a press (the drag that may follow starts from it);
        a right-click gives that row's menu (the list has the clicks, not
        its rows)."""
        self.pressed = card.get_row_at_y(int(event.y)) if event.window == card.get_window() else None
        if event.type == Gdk.EventType.BUTTON_PRESS and event.button == 3 and self.pressed is not None:
            self.menu(self.pressed, event, self.pressed.entry)
            return True
        return False

    def on_drag_begin(self, row, ctx):
        entries = self.chosen(row)
        if not entries:
            self.drag = None
            return
        debug("files drag begin", [x["path"] for x in entries], "lib", self.lib is not None)
        if self.lib is None:
            self.drag = None
            return
        self.drag = DragOut([(lambda x=x: self.local_copy(x)) for x in entries])
        Gtk.drag_set_icon_name(ctx, "folder" if entries[0]["dir"] else "text-x-generic", 0, 0)

    def on_drag_get(self, _row, _ctx, data, _info, _time):
        debug("files drag data asked; drag", self.drag is not None)
        if self.drag is None:
            return
        paths = self.drag.wait()
        if not paths:
            self.note("It could not be copied from the phone.", "error")
        data.set_uris([GLib.filename_to_uri(p) for p in paths])

    def on_drop(self, _w, ctx, _x, _y, data, _info, _time):
        debug("files drop", data.get_uris(), "own", Gtk.drag_get_source_widget(ctx) is self.card)
        if Gtk.drag_get_source_widget(ctx) is self.card:
            return                                  # its own rows
        self.send(dropped_paths(data))

    def choose_and_send(self):
        dialog = Gtk.FileChooserNative.new("Send to the phone", self.win, Gtk.FileChooserAction.OPEN, "Send", None)
        dialog.set_select_multiple(True)
        if dialog.run() == Gtk.ResponseType.ACCEPT:
            self.send([f.get_path() for f in dialog.get_files() if f.get_path()])
        dialog.destroy()

    def send(self, paths):
        lib, folder = self.lib, self.folder
        if lib is None or not paths:
            return
        self.note("Sending %d to the phone..." % len(paths) if len(paths) > 1 else
                  "Sending %s to the phone..." % os.path.basename(paths[0].rstrip("/")))

        def done(n):
            if n == len(paths):
                self.note("Sent to %s on the phone." % (os.path.basename(folder) or "the phone"))
            else:
                self.note("%d of %d could not be sent." % (len(paths) - n, len(paths)), "error")
            if self.folder == folder:
                self.go(folder, again=True)
        kiteui.run_async(lambda: sum(1 for p in paths if lib.push_into(p, folder)), done=done)


# ---------------------------------------------------------------- Manage
class ManagePage(Page):
    ICON = 32

    def __init__(self, win):
        super().__init__(win)
        self.apps = []
        self.icons = {}
        self.loading = False
        self.drag = None
        head, self.count = head_row("Manage apps", self.rescan)
        self.again = head.again
        self.search = kiteui.search_entry("Search apps")
        self.search.connect("search-changed", lambda *_: self.fill())
        self.sort = kiteui.pill_group([("name", "Name"), ("size", "Size")], on_change=lambda _i: self.fill())
        # which apps (owner, 2026-12-08): all of them, the phone's own
        # (system) or those a person installed (user, the first shown)
        self.kind = kiteui.pill_group([("all", "All"), ("system", "System"), ("user", "User")],
                                      on_change=lambda _i: self.fill(), active="user")
        install = kiteui.pill_button("Install...", icon="list-add-symbolic", compact=True)
        install.connect("clicked", lambda *_: self.choose_and_install())
        for w in (install, self.kind, self.sort, self.search):
            head.pack_end(w, False, False, 0)
        self.pack_start(head, False, False, 0)
        self.card = kiteui.Card()
        self.card.set_valign(Gtk.Align.START)
        # the list has the clicks (its rows have none of their own): a
        # right-click gives the app's menu, a drag into Files its APK
        self.pressed = None
        self.card.connect("button-press-event", self.on_card_press)
        self.card.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, URI_TARGETS, Gdk.DragAction.COPY)
        self.card.connect("drag-begin", lambda _w, ctx: self.on_drag_begin(
            self.pressed, ctx, self.pressed.app if self.pressed is not None else None))
        self.card.connect("drag-data-get", self.on_drag_get)
        self.card.connect("drag-end", lambda *_: setattr(self, "drag", None))
        self.empty = kiteui.label("", "kite-muted", wrap=True, xalign=0.5)
        self.empty.set_no_show_all(True)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin=24)
        body.set_margin_top(0)
        body.pack_start(self.empty, False, False, 0)
        body.pack_start(self.card, False, False, 0)
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroller.add(body)
        self.pack_start(scroller, True, True, 0)
        self.drag_dest_set(Gtk.DestDefaults.ALL, URI_TARGETS, Gdk.DragAction.COPY)
        self.connect("drag-data-received", self.on_drop)

    def on_card_press(self, card, event):
        self.pressed = card.get_row_at_y(int(event.y)) if event.window == card.get_window() else None
        if event.type == Gdk.EventType.BUTTON_PRESS and event.button == 3 and self.pressed is not None:
            self.menu(self.pressed, event, self.pressed.app)
            return True
        return False

    def reset(self):
        self.apps, self.icons = [], {}
        self.busy(False)
        self.card.clear()
        self.card.hide()
        self.count.set_text("")
        self.show_empty("The phone is not connected. Its apps show here when it is." if not self.lib else "")

    def show_empty(self, text):
        self.empty.set_text(text)
        self.empty.set_visible(bool(text))

    def rescan(self):
        self.load(again=True)

    def load(self, again=False):
        lib = self.lib
        if lib is None or self.loading or (self.apps and not again):
            return
        self.busy(True)
        if not self.apps:
            self.show_empty("Reading the phone's apps...")

        def work():
            apps = lib.packages()
            icons = lib.icons([a["package"] for a in apps]) if apps else {}
            return apps, icons

        def done(res):
            if lib is not self.lib:
                return
            self.busy(False)
            apps, icons = res
            if apps is None:
                self.show_empty("The phone's apps could not be read. This needs the KiteOS Phone companion "
                                "1.0.27 or later on the phone (it is updated when the phone connects).")
                return
            if apps == self.apps and icons == self.icons and self.card.get_children():
                return                              # read again, nothing changed
            self.apps, self.icons = apps, icons
            self.fill()
        kiteui.run_async(work, done=done, failed=lambda e: done((None, {})))

    def fill(self):
        if not self.apps:
            return
        self.card.clear()
        term = self.search.get_text().strip().lower()
        kind = self.kind.get_active_id()
        shown = [a for a in self.apps if (kind == "all" or (kind == "system") == bool(a["system"]))
                 and (not term or term in a["label"].lower() or term in a["package"].lower())]
        if self.sort.get_active_id() == "size":
            shown.sort(key=lambda a: -library.app_size(a))
        else:
            shown.sort(key=lambda a: a["label"].lower())
        self.count.set_text("%d" % len(shown))
        self.show_empty("" if shown else "No app is called that.")
        for a in shown:
            self.card.add_row(self.row(a))
        self.card.set_visible(bool(shown))
        self.card.show_all()

    def row(self, a):
        image = None
        if a["package"] in self.icons:
            try:
                image = Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(
                    self.icons[a["package"]], self.ICON, self.ICON))
            except GLib.Error:
                image = None
        image = image or kiteui.icon_image("application-x-executable", self.ICON)
        words = [w for w in (("Version %s" % a["version"]) if a["version"] else "",
                             library.human_size(library.app_size(a)) if library.app_size(a) else "",
                             "Off" if not a["enabled"] else "") if w]
        controls = Gtk.Box(spacing=6)
        if a["launchable"]:
            open_ = kiteui.pill_button("Open", compact=True, flat=True)
            open_.connect("clicked", lambda *_: self.win.launch(a["package"]))
            controls.pack_start(open_, False, False, 0)
        more = kiteui.round_button("view-more-symbolic", "More", compact=True)
        more.connect("button-press-event", lambda w, e: self.menu(w, e, a) or True)
        controls.pack_start(more, False, False, 0)
        row = kiteui.Row(a["label"], " · ".join(words), icon=image, control=controls)
        row.set_tooltip_text(a["package"])
        row.app = a
        return row

    def menu(self, widget, event, a):
        kiteui.popup_menu(widget, event, [
            ("Open", lambda: self.win.launch(a["package"]), a["launchable"], "window-new-symbolic"),
            ("Stop", lambda: self.stop(a), True, "process-stop-symbolic"),
            ("Save APK...", lambda: self.save_apk(a), True, "document-save-symbolic"),
            None,
            ("Uninstall...", lambda: self.uninstall(a), library.removable(a), "user-trash-symbolic"),
        ])
        return True

    def stop(self, a):
        lib = self.lib
        if lib:
            kiteui.run_async(lambda: lib.stop(a["package"]), done=lambda _r: self.note("%s stopped." % a["label"]))

    def save_apk(self, a):
        lib = self.lib
        if lib is None:
            return
        dialog = Gtk.FileChooserNative.new("Save %s" % a["label"], self.win, Gtk.FileChooserAction.SELECT_FOLDER,
                                           "Save here", None)
        dialog.set_current_folder(GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD)
                                  or os.path.expanduser("~"))
        folder = dialog.get_filename() if dialog.run() == Gtk.ResponseType.ACCEPT else None
        dialog.destroy()
        if not folder:
            return
        self.note("Copying %s from the phone..." % a["label"])

        def done(path):
            if path:
                self.note("Saved %s." % os.path.basename(path))
            else:
                self.note("%s could not be copied from the phone." % a["label"], "error")
        kiteui.run_async(lambda: lib.save_apk(a, folder), done=done)

    def uninstall(self, a):
        lib = self.lib
        if lib is None:
            return
        what = "Remove the update of %s?" % a["label"] if a.get("system") else "Uninstall %s?" % a["label"]
        text = ("The phone goes back to the version it came with." if a.get("system") else
                "It is removed from the phone with its data.")
        if not kiteui.confirm(self.win, what, text, ok="Uninstall", destructive=True):
            return

        def done(res):
            ok, words = res
            if ok:
                self.note("%s is uninstalled." % a["label"])
                self.load(again=True)
            else:
                self.note("%s was not uninstalled: %s" % (a["label"], words or "the phone refused."), "error")
        kiteui.run_async(lambda: lib.uninstall(a["package"]), done=done)

    def on_drag_begin(self, row, ctx, a):
        lib = self.lib
        if lib is None or a is None:
            self.drag = None
            return
        folder = library.cache_dir("apks", lib.phone_id, a["package"])

        def job():
            if os.path.isdir(folder):
                import shutil
                shutil.rmtree(folder, ignore_errors=True)
            return lib.save_apk(a, folder)
        self.drag = DragOut([job])
        path = self.icons.get(a["package"])
        if path:
            try:
                Gtk.drag_set_icon_pixbuf(ctx, GdkPixbuf.Pixbuf.new_from_file_at_size(path, 48, 48), 24, 24)
            except GLib.Error:
                pass

    def on_drag_get(self, _row, _ctx, data, _info, _time):
        if self.drag is None:
            return
        paths = self.drag.wait()
        if not paths:
            self.note("The app could not be copied from the phone.", "error")
        data.set_uris([GLib.filename_to_uri(p) for p in paths])

    def on_drop(self, _w, ctx, _x, _y, data, _info, _time):
        if Gtk.drag_get_source_widget(ctx) is self.card:
            return                                  # one of its own rows
        for path in dropped_paths(data):
            self.install(path)

    def choose_and_install(self):
        dialog = Gtk.FileChooserNative.new("Install on the phone", self.win, Gtk.FileChooserAction.OPEN,
                                           "Install", None)
        apk = Gtk.FileFilter()
        apk.set_name("Android apps (APK)")
        apk.add_pattern("*.apk")
        dialog.add_filter(apk)
        path = dialog.get_filename() if dialog.run() == Gtk.ResponseType.ACCEPT else None
        dialog.destroy()
        if path:
            self.install(path)

    def install(self, path):
        lib = self.lib
        if lib is None:
            self.note("The phone is not connected.", "error")
            return
        name = os.path.basename(path)
        if not (os.path.isdir(path) or name.lower().endswith(".apk")):
            self.note("%s is not an Android app (APK)." % name, "error")
            return
        self.note("Installing %s on the phone... The phone may ask you to allow it." % name)

        def done(res):
            ok, words = res
            if ok:
                self.note("%s is installed on the phone." % name)
                self.load(again=True)
            else:
                self.note("%s was not installed: %s" % (name, words.splitlines()[-1] if words else
                                                        "the phone refused."), "error")
        kiteui.run_async(lambda: lib.install(path), done=done)


CSS = b"""@keyframes kite-phone-spin { from { -gtk-icon-transform: rotate(0turn); }
    to { -gtk-icon-transform: rotate(1turn); } }
.kite-phone-scanning image { animation: kite-phone-spin 0.9s linear infinite; }
.kite-phone-thumb { background-color: alpha(@theme_fg_color, 0.06); border-radius: 4px; }
.kite-phone-badge { background-color: alpha(black, 0.55); color: white; border-radius: 999px;
    padding: 2px 7px; margin: 6px; font-size: 0.85em; }
flowboxchild:selected .kite-phone-thumb { opacity: 0.75; }
flowboxchild { padding: 3px; border-radius: 6px; }
flowboxchild:selected { background-color: @theme_selected_bg_color; }
"""
