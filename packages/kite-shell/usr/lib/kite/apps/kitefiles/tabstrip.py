"""The tabs in the title bar, as in Windows 11's File Explorer: each tab a
place's icon, its name and a close button (shown on the chosen tab and under
the pointer), a "+" after the last tab, the window's caption buttons at the
right end of the bar (the header bar draws those).

Tabs are as wide as TAB_MAX while they fit, narrower (down to TAB_MIN, the
name shortened) when there are many; the chosen tab never goes under
ACTIVE_MIN, so it keeps the most of its name (A4-6); only the chosen tab
and the one under the pointer give room to a close button, as Edge does
with narrow tabs. Past that the row scrolls: arrows at its ends show that
tabs are hidden and scroll it, and the chosen tab is kept in view. The chosen tab is
the toolbar's colour and runs into it, with Windows' small curves at its
foot; the others are only text on the bar until the pointer is over them.

Drag a tab along the row to reorder it; drop files on a tab to copy or move
them into its folder (a tab under a dragged file opens after a moment, so a
drop can go into the folder shown there)."""
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402

import kiteui  # noqa: E402

TAB_MIN, TAB_MAX = 96, 216
ACTIVE_MIN = 150
TAB_TARGET = "application/x-kite-files-tab"
URI_TARGET = "text/uri-list"
HOVER_OPEN_MS = 700
DRAG_ROOM = 48


class TabButton(Gtk.EventBox):
    """One tab. Asks for TAB_MIN (ACTIVE_MIN when chosen) .. TAB_MAX whatever
    its name, so that the tabs share the width alike."""

    def __init__(self, strip, tab):
        super().__init__()
        self.strip = strip
        self.tab = tab
        self.set_visible_window(False)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                        | Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        outer = Gtk.Box()
        kiteui.add_class(outer, "kite-files-tab")
        self.outer = outer
        foot_l, foot_r = Gtk.Box(), Gtk.Box()
        kiteui.add_class(foot_l, "kite-files-tab-foot", "left")
        kiteui.add_class(foot_r, "kite-files-tab-foot", "right")
        for foot in (foot_l, foot_r):
            foot.set_valign(Gtk.Align.END)
        body = Gtk.Box(spacing=8)
        kiteui.add_class(body, "kite-files-tab-body")
        self.icon = kiteui.icon_image("folder-symbolic", 16)
        self.label = Gtk.Label(xalign=0.0)
        self.label.set_ellipsize(Pango.EllipsizeMode.END)
        self.label.set_width_chars(1)
        self.close = Gtk.Button()
        self.close.add(kiteui.icon_image("window-close-symbolic", 16))
        self.close.set_relief(Gtk.ReliefStyle.NONE)
        self.close.set_focus_on_click(False)
        self.close.set_can_focus(False)
        self.close.set_valign(Gtk.Align.CENTER)
        self.close.set_tooltip_text("Close tab (Ctrl+W)")
        kiteui.add_class(self.close, "kite-files-tab-close")
        self.close.connect("clicked", lambda *_: strip.on_close(self.tab))
        self.close.set_no_show_all(True)
        self.close.get_child().show()
        body.pack_start(self.icon, False, False, 0)
        body.pack_start(self.label, True, True, 0)
        body.pack_end(self.close, False, False, 0)
        outer.pack_start(foot_l, False, False, 0)
        outer.pack_start(body, True, True, 0)
        outer.pack_start(foot_r, False, False, 0)
        self.add(outer)

        # Drag to reorder (registered before our own press handler, which
        # must not stop GTK seeing the start of a drag).
        self.drag_source_set(Gdk.ModifierType.BUTTON1_MASK,
                             [Gtk.TargetEntry.new(TAB_TARGET, Gtk.TargetFlags.SAME_APP, 1)],
                             Gdk.DragAction.MOVE)
        self.connect("drag-begin", self._drag_begin)
        self.connect("drag-data-get", self._drag_get)
        self.drag_dest_set(Gtk.DestDefaults.ALL,
                           [Gtk.TargetEntry.new(TAB_TARGET, Gtk.TargetFlags.SAME_APP, 1),
                            Gtk.TargetEntry.new(URI_TARGET, 0, 0)],
                           Gdk.DragAction.COPY | Gdk.DragAction.MOVE)
        self.connect("drag-data-received", self._drag_received)
        self.connect("drag-motion", self._drag_motion)
        self.connect("drag-leave", self._drag_leave)
        self._hover_timer = 0

        self.connect("button-press-event", self._pressed)
        self.connect("button-release-event", self._released)
        self.connect("enter-notify-event", self._enter)
        self.connect("leave-notify-event", self._leave)
        self.connect("destroy", lambda *_: self._stop_hover())

    # Every tab asks for the same width (see the class doc).
    def do_get_request_mode(self):
        return Gtk.SizeRequestMode.CONSTANT_SIZE

    def do_get_preferred_width(self):
        active = self.outer.get_style_context().has_class("active")
        return (ACTIVE_MIN if active else TAB_MIN), TAB_MAX

    def set_state(self, title, icon, active):
        self.label.set_text(title)
        self.icon.set_from_icon_name(icon, Gtk.IconSize.BUTTON)
        self.icon.set_pixel_size(16)
        self.set_tooltip_text(title)
        ctx = self.outer.get_style_context()
        was = ctx.has_class("active")
        (ctx.add_class if active else ctx.remove_class)("active")
        if was != active:
            self.queue_resize()
        self._show_close()

    def _show_close(self):
        """The close button takes room only on the chosen tab and under the
        pointer, so narrow tabs keep more of their names."""
        ctx = self.outer.get_style_context()
        self.close.set_visible(ctx.has_class("active") or ctx.has_class("hover"))

    def set_before_active(self, on):
        ctx = self.outer.get_style_context()
        (ctx.add_class if on else ctx.remove_class)("before-active")

    # ------------------------------------------------------------- mouse --
    def _pressed(self, _w, event):
        if event.type != Gdk.EventType.BUTTON_PRESS:
            return True                      # no double-click maximise on a tab
        if event.button == 1:
            self.strip.on_select(self.tab)
            return False                     # a drag may follow
        if event.button == 2:
            return True
        if event.button == 3:
            self.strip.on_menu(self.tab, event)
            return True
        return False

    def _released(self, _w, event):
        if event.button == 2:
            self.strip.on_close(self.tab)
            return True
        return False

    def _enter(self, _w, event):
        self.outer.get_style_context().add_class("hover")
        self._show_close()
        return False

    def _leave(self, _w, event):
        if event.detail != Gdk.NotifyType.INFERIOR:
            self.outer.get_style_context().remove_class("hover")
            self._show_close()
        return False

    # ------------------------------------------------------ drag and drop --
    def _drag_begin(self, _w, ctx):
        alloc = self.get_allocation()
        try:
            import cairo
            surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, alloc.width, alloc.height)
            cr = cairo.Context(surface)
            self.draw(cr)
            Gtk.drag_set_icon_surface(ctx, surface)
        except Exception:                     # no pycairo: GTK's default icon
            pass

    def _drag_get(self, _w, _ctx, data, _info, _time):
        data.set(Gdk.Atom.intern(TAB_TARGET, False), 8, str(self.tab.id).encode())

    def _drag_motion(self, _w, ctx, _x, _y, _time):
        target = self.drag_dest_find_target(ctx, None)
        if target is not None and target.name() == URI_TARGET and not self._hover_timer \
                and not self.outer.get_style_context().has_class("active"):
            self._hover_timer = GLib.timeout_add(HOVER_OPEN_MS, self._hover_open)
        return False

    def _hover_open(self):
        self._hover_timer = 0
        self.strip.on_select(self.tab)
        return False

    def _stop_hover(self):
        if self._hover_timer:
            GLib.source_remove(self._hover_timer)
            self._hover_timer = 0

    def _drag_leave(self, *_):
        self._stop_hover()

    def _drag_received(self, _w, ctx, _x, _y, data, info, time):
        self._stop_hover()
        if info == 1:
            try:
                tab_id = int(bytes(data.get_data()).decode())
            except (TypeError, ValueError):
                Gtk.drag_finish(ctx, False, False, time)
                return
            Gtk.drag_finish(ctx, True, False, time)
            self.strip.on_reorder(tab_id, self.tab)
            return
        uris = data.get_uris() or []
        Gtk.drag_finish(ctx, bool(uris), False, time)
        if uris:
            self.strip.on_drop(self.tab, uris, self)


class TabStrip(Gtk.Box):
    """The row of tabs. The window sets the callbacks: on_select(tab),
    on_close(tab), on_new(), on_reorder(tab_id, onto_tab), on_drop(tab, uris,
    widget), on_menu(tab, event)."""

    def __init__(self):
        super().__init__(spacing=0)
        kiteui.add_class(self, "kite-files-tabs")
        self.set_hexpand(True)
        self.set_valign(Gtk.Align.FILL)
        self.buttons = {}                    # tab id -> TabButton
        self.on_select = self.on_close = self.on_reorder = self.on_drop = self.on_menu = \
            lambda *a: None
        self.on_new = lambda: None

        self.row = Gtk.Box(homogeneous=False)
        kiteui.add_class(self.row, "kite-files-tab-row")
        # AUTOMATIC with its (overlay) scroll bar hidden by CSS, not EXTERNAL:
        # an EXTERNAL scroller asks for its whole content as its minimum, so
        # thirty tabs pushed the strip past the window's edge (A4-6).
        self.scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.AUTOMATIC,
                                           vscrollbar_policy=Gtk.PolicyType.NEVER)
        kiteui.add_class(self.scroller, "kite-files-tab-scroller")
        self.scroller.set_overlay_scrolling(True)
        self.scroller.set_min_content_width(ACTIVE_MIN + TAB_MIN)
        self.scroller.set_propagate_natural_width(True)
        self.scroller.set_shadow_type(Gtk.ShadowType.NONE)
        self.scroller.set_valign(Gtk.Align.FILL)
        self.scroller.add(self.row)
        viewport = self.scroller.get_child()
        viewport.set_shadow_type(Gtk.ShadowType.NONE)
        self.scroller.connect("scroll-event", self._wheel)
        # Arrows at the ends of a row that does not fit: hidden tabs are
        # never cut off without a sign (as Windows Terminal and Edge do).
        self.left = kiteui.round_button("go-previous-symbolic", "Earlier tabs", compact=True)
        self.right = kiteui.round_button("go-next-symbolic", "Later tabs", compact=True)
        for arrow, step in ((self.left, -1), (self.right, 1)):
            kiteui.add_class(arrow, "kite-files-tab-scroll")
            arrow.set_can_focus(False)
            arrow.get_child().show()
            arrow.set_no_show_all(True)
            arrow.connect("clicked", lambda _b, d=step: self._nudge(d))
        self.pack_start(self.left, False, False, 0)
        self.pack_start(self.scroller, False, True, 0)
        self.pack_start(self.right, False, False, 0)
        adj = self.scroller.get_hadjustment()
        adj.connect("changed", self._arrows)
        adj.connect("value-changed", self._arrows)

        self.plus = kiteui.round_button("list-add-symbolic", "New tab (Ctrl+T)", compact=True)
        kiteui.add_class(self.plus, "kite-files-tab-new")
        self.plus.set_can_focus(False)
        self.plus.connect("clicked", lambda *_: self.on_new())
        self.pack_start(self.plus, False, False, 0)
        # Room to grab the window by, as Windows keeps beside its tabs.
        grip = Gtk.Box()
        grip.set_size_request(DRAG_ROOM, -1)
        self.pack_start(grip, False, False, 0)
        self._scroll_source = 0

    def sync(self, model, title_of, icon_of):
        """Make the row show MODEL's tabs, in order, with their names."""
        wanted = [t.id for t in model]
        for tab_id in list(self.buttons):
            if tab_id not in wanted:
                self.buttons.pop(tab_id).destroy()
        for i, tab in enumerate(model):
            b = self.buttons.get(tab.id)
            if b is None:
                b = TabButton(self, tab)
                self.buttons[tab.id] = b
                self.row.pack_start(b, True, True, 0)
                b.show_all()
            self.row.reorder_child(b, i)
            b.set_state(title_of(tab), icon_of(tab), i == model.current)
            b.set_before_active(i == model.current - 1)
        self.keep_in_view()

    def update(self, tab, title, icon, active):
        b = self.buttons.get(tab.id)
        if b is not None:
            b.set_state(title, icon, active)

    def keep_in_view(self):
        if not self._scroll_source:
            self._scroll_source = GLib.idle_add(self._scroll_to_active)

    def _scroll_to_active(self):
        self._scroll_source = 0
        adj = self.scroller.get_hadjustment()
        for b in self.buttons.values():
            if b.outer.get_style_context().has_class("active"):
                a = b.get_allocation()
                if a.x < adj.get_value():
                    adj.set_value(a.x)
                elif a.x + a.width > adj.get_value() + adj.get_page_size():
                    adj.set_value(a.x + a.width - adj.get_page_size())
        return False

    def _arrows(self, adj):
        over = adj.get_upper() - adj.get_page_size() > 1
        self.left.set_visible(over)
        self.right.set_visible(over)
        self.left.set_sensitive(over and adj.get_value() > 0.5)
        self.right.set_sensitive(over and adj.get_value() < adj.get_upper() - adj.get_page_size() - 0.5)

    def _nudge(self, direction):
        adj = self.scroller.get_hadjustment()
        adj.set_value(max(0, min(adj.get_value() + direction * TAB_MAX,
                                 adj.get_upper() - adj.get_page_size())))

    def _wheel(self, _w, event):
        adj = self.scroller.get_hadjustment()
        if adj.get_upper() <= adj.get_page_size():
            return False
        ok, dx, dy = event.get_scroll_deltas()
        if not ok:
            dy = {Gdk.ScrollDirection.UP: -1, Gdk.ScrollDirection.LEFT: -1,
                  Gdk.ScrollDirection.DOWN: 1, Gdk.ScrollDirection.RIGHT: 1}.get(event.direction, 0)
            dx = 0
        step = (dx or dy) * TAB_MIN
        adj.set_value(max(0, min(adj.get_value() + step, adj.get_upper() - adj.get_page_size())))
        return True
