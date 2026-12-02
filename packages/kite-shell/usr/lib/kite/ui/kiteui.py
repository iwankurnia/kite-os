"""The KiteOS app toolkit: what every KiteOS app shares, so they look alike.

    import sys; sys.path.insert(0, "/usr/lib/kite/ui")
    import kiteui

    kiteui.init("kite-files")                       # once, before any window
    win = kiteui.Window(application=app, title="Files", default_size=(900, 600))
    win.header.pack_start(kiteui.round_button("go-previous-symbolic", "Back"))
    win.set_centre(kiteui.pill_group([("grid", "Grid"), ("list", "List")], on_change))
    card = kiteui.Card()
    card.add_row(kiteui.Row("Wi-Fi", "Connected to Home", control=Gtk.Switch()))
    win.add(kiteui.page(kiteui.page_title("Network"), card))

The look itself is /usr/share/kite/ui/kite-ui.css (class names start with
"kite-"); the design language is described in docs/DESKTOP2.md. Nothing here
runs on its own or keeps a process alive.

Shapes: every button, field and group is a rounded rectangle (4 px corners;
menus and cards 8 px), never a pill or a circle; only a toggle switch stays
pill-shaped. The names pill_button, round_button and pill_group and the
classes kite-pill, kite-round and kite-pill-group are kept from an earlier
look so that no caller breaks.
"""
import math
import os
import threading

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango  # noqa: E402

CSS = os.environ.get("KITE_UI_CSS", "/usr/share/kite/ui/kite-ui.css")
_loaded = False


def init(name=None, extra_css=None):
    """Load the shared look (and an app's own CSS file after it). NAME becomes
    the program name, which is the window's app id on Wayland: the taskbar
    finds NAME.desktop by it, so name the launcher file the same."""
    global _loaded
    if name:
        GLib.set_prgname(name)
    screen = Gdk.Screen.get_default()
    if screen is None:
        return
    paths = ([] if _loaded else [CSS]) + ([extra_css] if extra_css else [])
    for path in paths:
        if not os.path.isfile(path):
            continue
        provider = Gtk.CssProvider()
        try:
            provider.load_from_path(path)
        except GLib.Error as e:
            print("kiteui: %s: %s" % (path, e.message))
            continue
        Gtk.StyleContext.add_provider_for_screen(screen, provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    if not _loaded:
        _follow_contrast(screen)
    _loaded = True


CONTRAST_CSS = os.environ.get("KITE_UI_CONTRAST_CSS", "/usr/share/kite/ui/kite-ui-contrast.css")
_contrast = {"provider": None}


def _follow_contrast(screen):
    """Settings > Accessibility > High contrast switches GTK's HighContrast
    theme on; while it is in use our own greys (muted text, hair lines)
    become strong too (kite-ui-contrast.css, above every app's own CSS).
    A signal, no polling."""
    settings = Gtk.Settings.get_default()
    if settings is None or not os.path.isfile(CONTRAST_CSS):
        return

    def follow(*_args):
        high = "highcontrast" in (settings.get_property("gtk-theme-name") or "").lower()
        if high and _contrast["provider"] is None:
            provider = Gtk.CssProvider()
            try:
                provider.load_from_path(CONTRAST_CSS)
            except GLib.Error as e:
                print("kiteui: %s: %s" % (CONTRAST_CSS, e.message))
                return
            Gtk.StyleContext.add_provider_for_screen(screen, provider,
                                                     Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
            _contrast["provider"] = provider
        elif not high and _contrast["provider"] is not None:
            Gtk.StyleContext.remove_provider_for_screen(screen, _contrast["provider"])
            _contrast["provider"] = None

    settings.connect("notify::gtk-theme-name", follow)
    follow()


def add_class(widget, *names):
    ctx = widget.get_style_context()
    for name in names:
        if name:
            ctx.add_class(name)
    return widget


# ----------------------------------------------------------------- window --
class Window(Gtk.ApplicationWindow):
    """An app window with the KiteOS header bar. `header` is the Gtk.HeaderBar;
    `set_centre()` puts a widget (a segmented control, a search field) in its
    true centre in place of the title."""

    def __init__(self, title="", default_size=(900, 600), **kwargs):
        super().__init__(**kwargs)
        add_class(self, "kite-window")
        self.set_default_size(*default_size)
        self.header = Gtk.HeaderBar(show_close_button=True, title=title)
        add_class(self.header, "kite-header")
        self.set_titlebar(self.header)
        self.set_title(title)

    def set_centre(self, widget):
        self.header.set_custom_title(widget)
        if widget is not None:
            widget.show_all()


# ---------------------------------------------------------------- buttons --
def icon_image(name, size=16):
    image = Gtk.Image.new_from_icon_name(name, Gtk.IconSize.BUTTON)
    image.set_pixel_size(size)
    return image


def pill_button(label=None, icon=None, tooltip=None, suggested=False, destructive=False,
                flat=False, compact=False):
    """A text button (optionally with an icon before the text): a rounded
    rectangle with 4 px corners."""
    button = Gtk.Button()
    if icon and label:
        box = Gtk.Box(spacing=8)
        box.pack_start(icon_image(icon), False, False, 0)
        box.pack_start(Gtk.Label(label=label), False, False, 0)
        box.set_halign(Gtk.Align.CENTER)
        button.add(box)
    elif icon:
        button.add(icon_image(icon))
    else:
        button.set_label(label or "")
    add_class(button, "kite-pill", "suggested-action" if suggested else None,
              "destructive-action" if destructive else None, "flat" if flat else None,
              "compact" if compact else None)
    button.set_valign(Gtk.Align.CENTER)
    if tooltip:
        button.set_tooltip_text(tooltip)
    return button


def round_button(icon, tooltip=None, suggested=False, flat=True, compact=False, toggle=False):
    """A lone icon button: a square with 4 px corners."""
    button = Gtk.ToggleButton() if toggle else Gtk.Button()
    button.add(icon_image(icon))
    add_class(button, "kite-round", "suggested-action" if suggested else None,
              "flat" if flat else None, "compact" if compact else None)
    button.set_valign(Gtk.Align.CENTER)
    if tooltip:
        button.set_tooltip_text(tooltip)
    return button


def pill_group(items, on_change=None, active=None):
    """Tabs or a choice as one segmented control (a 4 px track, the chosen
    one filled): ITEMS is [(id, label)] or [(id, label, icon)].
    `on_change(id)` is called when the choice changes. The returned box has `.get_active_id()` and `.set_active_id(id)`."""
    box = Gtk.Box()
    add_class(box, "kite-pill-group")
    box.set_halign(Gtk.Align.CENTER)
    box.set_valign(Gtk.Align.CENTER)
    buttons = {}
    state = {"busy": False, "active": active if active is not None else (items[0][0] if items else None)}

    def choose(item_id, notify=True):
        state["busy"] = True
        for key, b in buttons.items():
            b.set_active(key == item_id)
        state["busy"] = False
        changed = state["active"] != item_id
        state["active"] = item_id
        if notify and changed and on_change:
            on_change(item_id)

    def toggled(button, item_id):
        if state["busy"]:
            return
        if button.get_active():
            choose(item_id)
        elif state["active"] == item_id:          # no "none chosen" state
            state["busy"] = True
            button.set_active(True)
            state["busy"] = False

    for item in items:
        item_id, label = item[0], item[1]
        button = Gtk.ToggleButton()
        if len(item) > 2 and item[2]:
            inner = Gtk.Box(spacing=6)
            inner.pack_start(icon_image(item[2]), False, False, 0)
            inner.pack_start(Gtk.Label(label=label), False, False, 0)
            button.add(inner)
        else:
            button.set_label(label)
        button.connect("toggled", toggled, item_id)
        buttons[item_id] = button
        box.pack_start(button, False, False, 0)
    choose(state["active"], notify=False)
    box.get_active_id = lambda: state["active"]
    box.set_active_id = lambda item_id: choose(item_id, notify=False)
    return box


def search_entry(placeholder="Search"):
    entry = Gtk.SearchEntry(placeholder_text=placeholder)
    add_class(entry, "kite-pill")
    entry.set_valign(Gtk.Align.CENTER)
    return entry


# ------------------------------------------------------------------ text --
def label(text="", *classes, wrap=False, selectable=False, xalign=0.0, ellipsize=False):
    widget = Gtk.Label(label=text, xalign=xalign)
    widget.set_halign(Gtk.Align.START if xalign == 0.0 else Gtk.Align.FILL)
    if wrap:
        widget.set_line_wrap(True)
        widget.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        widget.set_max_width_chars(60)
    if ellipsize:
        widget.set_ellipsize(Pango.EllipsizeMode.END)
    widget.set_selectable(selectable)
    return add_class(widget, *classes)


def page_title(text, subtitle=None):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    box.pack_start(label(text, "kite-title"), False, False, 0)
    if subtitle:
        box.pack_start(label(subtitle, "kite-subtitle", wrap=True), False, False, 0)
    return box


def section_label(text):
    return label(text, "kite-section")


def page(*children, width=720, margin=24, spacing=16, scroll=True):
    """A page body: its children in a column of at most WIDTH pixels, centred,
    inside a scroller."""
    column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)
    column.set_margin_top(margin)
    column.set_margin_bottom(margin)
    column.set_margin_start(margin)
    column.set_margin_end(margin)
    for child in children:
        column.pack_start(child, False, False, 0)
    holder = Gtk.Box()
    holder.set_halign(Gtk.Align.CENTER)
    column.set_size_request(min(width, 320), -1)
    holder.pack_start(column, True, True, 0)
    column.set_hexpand(True)
    holder.set_hexpand(True)
    holder.set_halign(Gtk.Align.FILL)
    column.set_halign(Gtk.Align.CENTER)
    column.set_property("width-request", width if width else -1)
    if not scroll:
        holder.column = column
        return holder
    scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
    scroller.add(holder)
    scroller.column = column
    return scroller


# ------------------------------------------------------------ cards, rows --
class Row(Gtk.ListBoxRow):
    """A card row: icon, title and subtitle on the left, a control on the
    right. With ON_ACTIVATE the whole row is clickable."""

    def __init__(self, title, subtitle=None, icon=None, control=None, on_activate=None, icon_size=20):
        super().__init__()
        self.on_activate = on_activate
        self.set_activatable(on_activate is not None)
        self.set_selectable(False)
        # Tab stops only where something happens: a row that does nothing
        # itself is skipped (its control, if any, still takes the focus).
        self.set_can_focus(on_activate is not None)
        box = Gtk.Box(spacing=12)
        add_class(box, "kite-row")
        if icon is not None:
            image = icon if isinstance(icon, Gtk.Widget) else icon_image(icon, icon_size)
            image.set_valign(Gtk.Align.CENTER)
            box.pack_start(image, False, False, 0)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        text.set_valign(Gtk.Align.CENTER)
        self.title = label(title, "kite-row-title", ellipsize=True)
        # a control beside it may shrink the title, but never to a bare "..."
        self.title.set_width_chars(min(len(title or ""), 14))
        text.pack_start(self.title, False, False, 0)
        self.subtitle = label(subtitle or "", "kite-row-subtitle", wrap=True)
        self.subtitle.set_no_show_all(not subtitle)
        text.pack_start(self.subtitle, False, False, 0)
        box.pack_start(text, True, True, 0)
        if control is not None:
            control.set_valign(Gtk.Align.CENTER)
            box.pack_end(control, False, False, 0)
        elif on_activate is not None:
            box.pack_end(icon_image("go-next-symbolic"), False, False, 0)
        self.control = control
        self.add(box)

    def set_subtitle(self, text):
        self.subtitle.set_text(text or "")
        self.subtitle.set_visible(bool(text))


class Card(Gtk.ListBox):
    """A white rounded box of rows with hair lines between them."""

    def __init__(self):
        super().__init__()
        add_class(self, "kite-card")
        self.set_selection_mode(Gtk.SelectionMode.NONE)
        self.connect("row-activated", self._activated)

    @staticmethod
    def _activated(_box, row):
        if getattr(row, "on_activate", None):
            row.on_activate()

    def add_row(self, row):
        self.add(row)
        return row

    def clear(self):
        for child in self.get_children():
            self.remove(child)


def card_box(child, padding=14):
    """A card around any widget (not a list of rows)."""
    frame = Gtk.Box()
    add_class(frame, "kite-card")
    child.set_margin_top(padding)
    child.set_margin_bottom(padding)
    child.set_margin_start(padding)
    child.set_margin_end(padding)
    frame.pack_start(child, True, True, 0)
    return frame


def empty_state(icon, title, text=None, button=None):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    add_class(box, "kite-empty")
    box.set_valign(Gtk.Align.CENTER)
    box.set_halign(Gtk.Align.CENTER)
    box.set_margin_top(32)
    box.set_margin_bottom(32)
    box.pack_start(icon_image(icon, 48), False, False, 0)
    box.pack_start(label(title, "kite-empty-title", xalign=0.5), False, False, 0)
    if text:
        box.pack_start(label(text, "kite-muted", wrap=True, xalign=0.5), False, False, 0)
    if button is not None:
        button.set_halign(Gtk.Align.CENTER)
        button.set_margin_top(8)
        box.pack_start(button, False, False, 0)
    return box


def banner(text, kind=None, button=None):
    """A soft rounded note across a page. KIND: None, "warning" or "error"."""
    box = Gtk.Box(spacing=12)
    add_class(box, "kite-banner", kind)
    box.pack_start(label(text, wrap=True), True, True, 0)
    if button is not None:
        box.pack_end(button, False, False, 0)
    return box


# ---------------------------------------------------------------- dialogs --
def dialog_look(dialog):
    """One dialog pattern for every KiteOS app (A4-10), as Windows 11's:
    no title strip (the title is the first line of the dialog), title and
    text left-aligned, the buttons at the right of a footer band, 8 px
    corners all round. Call before the dialog is shown."""
    add_class(dialog, "kite-dialog")
    if not isinstance(dialog, Gtk.MessageDialog) and not dialog.get_realized():
        header = dialog.get_header_bar() if hasattr(dialog, "get_header_bar") else None
        if header is None and dialog.get_titlebar() is None:
            strip = Gtk.Box()                    # an empty title bar: no strip is drawn
            strip.set_size_request(-1, 0)
            add_class(strip, "kite-dialog-strip")
            dialog.set_titlebar(strip)
    if isinstance(dialog, Gtk.MessageDialog):
        for child in dialog.get_message_area().get_children():
            if isinstance(child, Gtk.Label):
                child.set_xalign(0.0)
                child.set_halign(Gtk.Align.FILL)
                child.set_justify(Gtk.Justification.LEFT)
                child.set_max_width_chars(56)
    area = dialog.get_action_area() if hasattr(dialog, "get_action_area") else None
    if isinstance(area, Gtk.ButtonBox):
        area.set_layout(Gtk.ButtonBoxStyle.END)
        area.set_homogeneous(False)
        area.set_spacing(8)
        dialog.connect("show", _footer_to_edges, area)
    return dialog


def _footer_to_edges(dialog, footer):
    """GTK 3 keeps the buttons inside the content box, so the margins an app
    gives that box would inset the footer band: move them onto the other
    children, once, so the band runs to the dialog's edges."""
    if getattr(dialog, "kite_spread", False):
        return
    dialog.kite_spread = True
    box = dialog.get_content_area()
    border = box.get_border_width()
    top, bottom = box.get_margin_top() + border, box.get_margin_bottom() + border
    start, end = box.get_margin_start() + border, box.get_margin_end() + border
    if not (top or bottom or start or end):
        return
    box.set_border_width(0)
    for side in ("top", "bottom", "start", "end"):
        getattr(box, "set_margin_" + side)(0)
    kids = [c for c in box.get_children() if c is not footer and c is not footer.get_parent()]
    for child in kids:
        child.set_margin_start(child.get_margin_start() + start)
        child.set_margin_end(child.get_margin_end() + end)
    if kids:
        kids[0].set_margin_top(kids[0].get_margin_top() + top)
        kids[-1].set_margin_bottom(kids[-1].get_margin_bottom() + bottom)


def confirm(parent, title, text=None, ok="OK", cancel="Cancel", destructive=False):
    """Ask; True when the person chose OK."""
    dialog = Gtk.MessageDialog(transient_for=parent, modal=True, message_type=Gtk.MessageType.QUESTION,
                               text=title, secondary_text=text)
    dialog.add_button(cancel, Gtk.ResponseType.CANCEL)
    button = dialog.add_button(ok, Gtk.ResponseType.OK)
    add_class(button, "destructive-action" if destructive else "suggested-action")
    dialog.set_default_response(Gtk.ResponseType.CANCEL if destructive else Gtk.ResponseType.OK)
    dialog_look(dialog)
    answer = dialog.run()
    dialog.destroy()
    return answer == Gtk.ResponseType.OK


def message(parent, title, text=None, error=False):
    dialog = Gtk.MessageDialog(transient_for=parent, modal=True,
                               message_type=Gtk.MessageType.ERROR if error else Gtk.MessageType.INFO,
                               buttons=Gtk.ButtonsType.CLOSE, text=title, secondary_text=text)
    dialog_look(dialog)
    dialog.run()
    dialog.destroy()


def ask_text(parent, title, text=None, value="", ok="OK", placeholder=None, password=False):
    """Ask for one line of text; None when cancelled."""
    dialog = Gtk.MessageDialog(transient_for=parent, modal=True, message_type=Gtk.MessageType.OTHER,
                               text=title, secondary_text=text)
    entry = Gtk.Entry(text=value, activates_default=True, visibility=not password)
    add_class(entry, "kite-field")
    if password:
        # an eye to see what was typed, as Windows has (A4-37)
        entry.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY, "view-reveal-symbolic")
        entry.set_icon_tooltip_text(Gtk.EntryIconPosition.SECONDARY, "Show the password")

        def eye(e, _pos, _event):
            shown = not e.get_visibility()
            e.set_visibility(shown)
            e.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY,
                                      "view-conceal-symbolic" if shown else "view-reveal-symbolic")
            e.set_icon_tooltip_text(Gtk.EntryIconPosition.SECONDARY,
                                    "Hide the password" if shown else "Show the password")
        entry.connect("icon-press", eye)
    if placeholder:
        entry.set_placeholder_text(placeholder)
    dialog.get_message_area().pack_end(entry, False, False, 0)
    dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
    add_class(dialog.add_button(ok, Gtk.ResponseType.OK), "suggested-action")
    dialog.set_default_response(Gtk.ResponseType.OK)
    dialog_look(dialog)
    dialog.show_all()
    answer = dialog.run()
    result = entry.get_text() if answer == Gtk.ResponseType.OK else None
    dialog.destroy()
    return result


# ---------------------------------------------------------------- avatars --
ACCOUNT_ICONS = "/var/lib/AccountsService/icons"


def avatar_file(home=None, name=None):
    """The picture file of an account, or None: ~/.face first (the account
    itself can read it), else the copy AccountsService keeps for the login
    screen. HOME and NAME default to this program's own account."""
    home = home if home is not None else os.path.expanduser("~")
    name = name or GLib.get_user_name()
    for path in ((os.path.join(home, ".face") if home else None),
                 os.path.join(os.environ.get("KITE_ACCOUNT_ICONS", ACCOUNT_ICONS), name)):
        try:
            if path and os.path.isfile(path) and os.access(path, os.R_OK) and os.path.getsize(path) > 0:
                return path
        except OSError:
            pass
    return None


def draw_avatar(cr, size, widget, pixbuf=None):
    """An account picture in a circle of SIZE px at (0, 0): PIXBUF (square,
    any size) when there is one, else KiteOS's one default picture for
    everyone (A1-12): a head and shoulders in the accent colour on a pale
    disc of it, the same on the login screen, the lock screen, Start and
    Settings. Colours come from WIDGET's theme, never a fixed blue."""
    r = size / 2.0
    cr.save()
    cr.arc(r, r, r, 0, 2 * math.pi)
    cr.clip()
    if pixbuf is not None:
        scale = size / float(max(1, pixbuf.get_width()))
        cr.scale(scale, scale)
        Gdk.cairo_set_source_pixbuf(cr, pixbuf, 0, 0)
        cr.paint()
        cr.restore()
        return
    found, accent = widget.get_style_context().lookup_color("theme_selected_bg_color")
    red, green, blue = (accent.red, accent.green, accent.blue) if found else (0.1, 0.45, 0.91)
    cr.set_source_rgb(0.86 + 0.14 * red, 0.86 + 0.14 * green, 0.86 + 0.14 * blue)
    cr.paint()
    cr.set_source_rgb(red, green, blue)
    cr.arc(r, size * 0.40, size * 0.17, 0, 2 * math.pi)      # head
    cr.fill()
    cr.arc(r, size * 1.02, size * 0.36, 0, 2 * math.pi)      # shoulders
    cr.fill()
    cr.restore()


def square_pixbuf(pixbuf, px):
    """The middle square of PIXBUF scaled to PX x PX."""
    w, h = pixbuf.get_width(), pixbuf.get_height()
    side = min(w, h)
    sub = pixbuf.new_subpixbuf((w - side) // 2, (h - side) // 2, side, side)
    return sub.scale_simple(px, px, GdkPixbuf.InterpType.BILINEAR)


class Avatar(Gtk.DrawingArea):
    """An account picture in a circle; KiteOS's default picture without one.
    `set_file(path or None)` (a broken file shows the default),
    `set_pixbuf(pixbuf or None)`. Sharp on a 2x screen."""

    def __init__(self, size, path=None):
        super().__init__()
        self.size = size
        self.pixbuf = None
        self.set_size_request(size, size)
        self.set_halign(Gtk.Align.CENTER)
        self.set_valign(Gtk.Align.CENTER)
        add_class(self, "kite-avatar")
        self.connect("draw", lambda _w, cr: draw_avatar(cr, self.size, self, self.pixbuf) or False)
        if path:
            self.set_file(path)

    def set_file(self, path):
        pixbuf = None
        if path:
            try:
                px = self.size * max(1, self.get_scale_factor())
                image = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, px * 2, px * 2, True)
                if min(image.get_width(), image.get_height()) < px:
                    image = GdkPixbuf.Pixbuf.new_from_file(path)
                pixbuf = square_pixbuf(image, px)
            except Exception:                   # not a picture: the default one
                pixbuf = None
        self.pixbuf = pixbuf
        self.queue_draw()

    def set_pixbuf(self, pixbuf):
        if pixbuf is not None:
            pixbuf = square_pixbuf(pixbuf, self.size * max(1, self.get_scale_factor()))
        self.pixbuf = pixbuf
        self.queue_draw()


def round_choice(widget, size, tooltip=None):
    """One item of a round picker (account pictures, colour swatches): a
    FlowBoxChild holding WIDGET (SIZE px, round) inside a ring box, for a
    FlowBox with the class "kite-round-picker" (kite-ui.css). Mark the
    chosen one with the class "kite-chosen" on the child."""
    ring = Gtk.Box()
    add_class(ring, "kite-round-choice")
    ring.set_halign(Gtk.Align.CENTER)
    ring.set_valign(Gtk.Align.CENTER)
    widget.set_halign(Gtk.Align.CENTER)
    widget.set_valign(Gtk.Align.CENTER)
    ring.pack_start(widget, False, False, 0)
    side = size + 2 * (2 + 3)                       # padding 2 px + ring 3 px on each side
    ring.set_size_request(side, side)
    child = Gtk.FlowBoxChild()
    child.set_halign(Gtk.Align.CENTER)
    child.add(ring)
    if tooltip:
        child.set_tooltip_text(tooltip)
    return child


# ------------------------------------------------------------------ work --
def run_async(work, done=None, failed=None):
    """Run WORK() off the main loop; then DONE(result) or FAILED(exception)
    on the main loop. For anything slow: D-Bus calls, subprocesses, disk."""
    def runner():
        try:
            result = work()
        except Exception as e:                         # handed to the caller, never lost
            if failed is not None:
                GLib.idle_add(failed, e)
            else:
                print("kiteui.run_async: %s" % e)
            return
        if done is not None:
            GLib.idle_add(lambda: (done(result), False)[1])
    threading.Thread(target=runner, daemon=True).start()


def format_size(n):
    """Bytes as people read them: 0 B, 942 B, 1.5 KB, 12 MB, 3.4 GB."""
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1000 or unit == "TB":
            if unit == "B":
                return "%d B" % n
            return ("%.1f %s" % (n, unit)) if n < 10 else ("%d %s" % (round(n), unit))
        n /= 1000.0
    return "%d TB" % n
