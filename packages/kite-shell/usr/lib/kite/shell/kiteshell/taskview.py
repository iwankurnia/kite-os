"""Task view: search by typing and a strip of desktops, as in Windows 11.

The window pictures are the compositor's (Wayfire's `scale`, with KiteOS's
white pill labels). While scale is on, the shell adds two layer-shell
surfaces (namespace `kite-taskview`, layer OVERLAY):

* the **search field**, a white pill at the top centre. It holds the
  keyboard, so what is typed shows there; Wayfire's `scale-title-filter`
  hears the same keys and hides the windows whose title and app id do not
  hold the text. Backspace takes a letter off, Escape clears the text (a
  second Escape closes Task view), Enter opens the first window that
  matches (the most recently used one).
* the **keyboard**, as in Windows 11 (A3-7): the arrow keys and Tab /
  Shift+Tab move an accent ring between the windows scale shows (inside
  what the search left), Enter (or Space) opens the window in the ring,
  Delete or Ctrl+W closes it. The first key shows the ring on the window
  Enter would open. The ring and the moving are the compositor's
  (kite-scale-titles, over IPC); moving the pointer hides the ring: the
  last input wins.
* the **desktop strip** above the taskbar: one card per desktop (a small
  picture of its wallpaper and windows, its name), the current one marked
  with the accent, "New desktop" at the end, a close button on the card
  under the pointer. Each card is a miniature of its desktop as Task view
  shows it: the wallpaper and the windows' own pictures laid out the way
  scale lays them out (kite-scale-titles renders them; plain boxes without
  it), drawn again when windows open, close or move while Task view is
  open. A click on a card goes to that desktop and closes Task view at
  once, as in Windows 11 (`go_to`: scale ends, then vswitch slides; no
  name in the middle of the screen); a click on the current one only
  closes. Right-click renames in place. The desktop keys (below) keep Task
  view open instead: the desktops slide with their windows shown as Task
  view's tiles all the way, to and from a desktop without windows too
  (kite-scale-titles/switch).
* the **desktops flyout** (kiteshell/deskflyout.py): the same cards in a
  small card above the taskbar's Task view button while the pointer rests
  on it; its clicks go through `go_to` as well.

scale cannot open on a desktop without windows; Task view then shows the
strip alone over a dimmed screen with "No windows on this desktop".

Touch (owner, 2026-12-07): a finger swiped sideways anywhere in Task view
goes to the next desktop (leftwards) or the previous one (rightwards),
Task view staying open as with the desktop keys. On empty space the
backdrop below takes the touch (`backdrop_touch`); on a window the
compositor does (kite-scale-titles, kite-taskview-touch.hpp: a tap picks the
window, touch and hold grabs it, it shrinks over a desktop card and a lift
there moves it to that desktop) and sends {"event": "swipe", "step": 1|-1}
on the drop watch, which this module turns into the same desktop step. The
distances are the compositor's (TAP_SLOP, SWIPE_PX, FLICK_PX in 250 ms).

A click on empty space closes Task view, as in Windows (scale itself
ignores it): a clear surface (layer TOP) lies over the screen and takes
clicks everywhere but where scale shows a window, worked out from the
windows' bounding boxes once scale has laid them out (and again after
each switch of desktop: right away, and once more a little later).

The taskbar is not under that surface (its exclusive zone keeps the
surface clear of it), so the taskbar reports its own presses
(`pressed_on_bar`, kiteshell/panel.py): any press on it closes Task view
first. On empty bar space that is all (back to the window that had the
focus, as a click on empty space); on a button, the button then does what
it always does (an app's raises or starts it, Start, quick settings and
the calendar open), and the window focus is left to it. A press on the
Task view button closes it and its click then does not open it again
(`press_done` forgets the press once the click is over).

The desktop keys (Ctrl+Super+Left/Right/D/F4) are the shell's actions, not
vswitch's: inside Task view they switch through Task view's own steps
(scale off, slide, scale on) and Task view stays open. Switching with them
while Task view is closed shows the desktop's name for a moment in the
middle of the screen.

Actions of org.kiteos.Shell (`kite-shell-action NAME`): `task-view`
(open/close, also on a desktop without windows), `desktop-new` (add one and
go there), `desktop-close` (close the one on screen), `desktop-left`,
`desktop-right`.

Battery: while Task view is closed nothing runs but its own
compositor watch, which is silent until a plug-in starts or stops or the
desktop changes. The surfaces are built on first use and only hidden after.
While it is open a second watch hears windows open, close and move, so the
desktop pictures follow (once per burst, PICTURES_MS after the last); it is
closed with Task view. Nothing polls.

    python3 -m kiteshell.taskview      run it alone (testing)
"""
import os
import sys
import time

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango  # noqa: E402

from . import desktops, tips, wf  # noqa: E402

NAMESPACE = "kite-taskview"
SHARE = os.environ.get("KITE_SHELL_SHARE", "/usr/share/kite/shell")
SHADOW = 20              # px round a floating card for its shadow
OSD_MS = 900
WATCHDOG_MS = 1200       # a step of a switch that never reports back
HOLES_MS = 240           # scale has laid the windows out (its duration is 180 ms)
SLIDE_HOLES_MS = 60      # after a switch inside Task view (the windows are laid out already)
HOLES_AGAIN_MS = 600     # and once more, for a slow computer that drew its frames late
SEARCH_WIDTH = 400       # the search field's width (it never grows with the text)
QUERY_CHARS = 28
LABEL_BELOW = 16         # px of the window label (kite-scale-titles) below the window
EVENTS = ["plugin-activation-state-changed", "wset-workspace-changed"]
# Heard only while Task view is open: what changes a desktop's picture.
VIEW_EVENTS = ["view-mapped", "view-unmapped", "view-geometry-changed", "view-workspace-changed",
               "view-minimized", "view-wset-changed"]
PICTURES_MS = 150        # the desktop pictures are drawn again this long after the last change
SLIDE_QUIET_MS = 450     # no pictures drawn while a switch slides (it moves every window)
TILES_FIRST_MS = 40      # from an empty desktop: the empty state goes, then the slide starts
PLUGIN = "kite-scale-titles/"
STRIP_MARGIN = 10 - SHADOW   # the strip's bottom margin (layer-shell); negative: its shadow hangs below
ZONES_MS = 60            # the strip's places are sent this long after the last change of its layout


# A finger on the backdrop (the same distances as kite-taskview-touch.hpp).
TAP_SLOP = 14
SWIPE_PX = 60
FLICK_PX = 30
FLICK_MS = 250
SWIPE_RATIO = 1.2


# ------------------------------------------------------------ pure logic --

def backdrop_touch(dx, dy, ms):
    """What a finger that went down on empty space and lifted DX, DY px away
    MS later was: "tap" (Task view closes, as a click there), 1 (swiped left:
    the next desktop), -1 (right: the previous one) or None."""
    import math
    if math.hypot(dx, dy) <= TAP_SLOP:
        return "tap"
    if abs(dx) >= SWIPE_RATIO * abs(dy) and (abs(dx) >= SWIPE_PX or (abs(dx) >= FLICK_PX and ms <= FLICK_MS)):
        return 1 if dx < 0 else -1
    return None


def thumb_size(output_width, output_height, count, has_new, largest=128):
    """Size of one desktop's picture in the strip: at most LARGEST px wide
    (128: the strip then fits under scale's outer margin of 128 px), all
    cards and gaps inside 90 % of the screen, the screen's shape."""
    cards = count + (1 if has_new else 0)
    room = int(output_width * 0.9) - 2 * SHADOW - 28 - (cards - 1) * 12
    width = max(80, min(largest, room // max(cards, 1)))
    ratio = (output_height / output_width) if output_width > 0 else 0.5625
    return width, max(40, int(round(width * ratio)))


def first_match(views, text):
    """The window Enter opens: the most recently used one that matches."""
    found = [v for v in wf.order_views(views) if desktops.match(v, text)] if text else wf.order_views(views)
    return found[0] if found else None


def focused_view_id():
    """The compositor's focused window, or None."""
    try:
        info = (wf.call("window-rules/get-focused-view") or {}).get("info") or {}
    except wf.Error:
        return None
    return info.get("id") if info.get("role", "toplevel") == "toplevel" else None


def focus_view(view_id):
    if view_id is None:
        return
    try:
        wf.call("window-rules/focus-view", {"id": view_id})
    except wf.Error:
        pass                        # it has closed meanwhile


def is_close_key(keyval, state):
    """Super+W, Task view's own key, pressed while it is open."""
    return (keyval in (Gdk.KEY_w, Gdk.KEY_W)
            and bool(state & (Gdk.ModifierType.SUPER_MASK | Gdk.ModifierType.MOD4_MASK)))


def desktop_keys(keyval, state):
    """Ctrl+Super+Left/Right/D/F4 seen by Task view itself: "left",
    "right", "new", "close" or None."""
    mods = Gdk.ModifierType.SUPER_MASK | Gdk.ModifierType.MOD4_MASK
    if not (state & Gdk.ModifierType.CONTROL_MASK and state & mods):
        return None
    return {Gdk.KEY_Left: "left", Gdk.KEY_Right: "right", Gdk.KEY_d: "new", Gdk.KEY_D: "new",
            Gdk.KEY_F4: "close"}.get(keyval)


def nav_direction(keyval, state):
    """The way an arrow key or Tab moves Task view's selection: "left",
    "right", "up", "down", "next", "prev" or None (not with Ctrl, Alt or
    Super: those are other keys)."""
    if state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK
                | Gdk.ModifierType.SUPER_MASK | Gdk.ModifierType.MOD4_MASK):
        return None
    if keyval == Gdk.KEY_ISO_Left_Tab:
        return "prev"
    if keyval in (Gdk.KEY_Tab, Gdk.KEY_KP_Tab):
        return "prev" if state & Gdk.ModifierType.SHIFT_MASK else "next"
    return {Gdk.KEY_Left: "left", Gdk.KEY_KP_Left: "left", Gdk.KEY_Right: "right",
            Gdk.KEY_KP_Right: "right", Gdk.KEY_Up: "up", Gdk.KEY_KP_Up: "up",
            Gdk.KEY_Down: "down", Gdk.KEY_KP_Down: "down"}.get(keyval)


def is_close_window_key(keyval, state):
    """Delete, or Ctrl+W: close the window in the selection ring."""
    others = (Gdk.ModifierType.MOD1_MASK | Gdk.ModifierType.SUPER_MASK | Gdk.ModifierType.MOD4_MASK
              | Gdk.ModifierType.SHIFT_MASK)
    if state & others:
        return False
    if keyval in (Gdk.KEY_Delete, Gdk.KEY_KP_Delete):
        return not state & Gdk.ModifierType.CONTROL_MASK
    return keyval in (Gdk.KEY_w, Gdk.KEY_W) and bool(state & Gdk.ModifierType.CONTROL_MASK)


def view_id(view):
    return view.get("id") if view is not None else None


def window_holes(views, ox=0, oy=0, size=None):
    """Where scale shows windows, as (x, y, width, height) on the output.
    "bbox" follows scale's transform but holds the app's shadow too
    (client-side decorations); "base-geometry" is the same box untransformed
    and "geometry" the window itself, so the window's part of the box is
    taken at bbox's scale. A click on a shadow is a click on empty space.
    SIZE (the output's width, height): a box larger than the screen is no
    picture of Task view's and is left out (kite-wayfire-plugins before 0.5.4
    stretched a hidden window's box to the screen's corner, so after a switch
    to the left one window covered the screen and no click closed Task view)."""
    out = []
    for v in views:
        if v.get("role") != "toplevel" or not v.get("mapped", True):
            continue
        b = v.get("bbox") or {}
        if b.get("width", 0) <= 0 or b.get("height", 0) <= 0:
            continue
        if size and (b["width"] > size[0] or b["height"] > size[1]):
            continue
        x, y, w, h = b.get("x", 0), b.get("y", 0), b["width"], b["height"]
        base, g = v.get("base-geometry") or {}, v.get("geometry") or {}
        if base.get("width", 0) > 0 and base.get("height", 0) > 0 and g.get("width", 0) > 0:
            sx, sy = w / float(base["width"]), h / float(base["height"])
            x += (g.get("x", 0) - base.get("x", 0)) * sx
            y += (g.get("y", 0) - base.get("y", 0)) * sy
            w, h = g["width"] * sx, g.get("height", 0) * sy
        # the title pill hangs half below the window: a click on it opens it
        out.append((int(round(x)) - ox, int(round(y)) - oy, int(round(w)), int(round(h)) + LABEL_BELOW))
    return out


def strip_origin(workarea, width, height, lift=0):
    """Where the strip's layer-shell surface (anchored to the bottom edge
    only, STRIP_MARGIN above it) has its top-left corner, in the output's own
    coordinates: centred in the output's work area (what the taskbar leaves),
    its bottom edge STRIP_MARGIN above the work area's, and LIFT more
    (bar_lift: the room of a taskbar that hides). WORKAREA is Wayfire's
    {x, y, width, height}."""
    x = workarea.get("x", 0) + (workarea.get("width", 0) - width) // 2
    y = workarea.get("y", 0) + workarea.get("height", 0) - STRIP_MARGIN - lift - height
    return x, y


def bar_lift():
    """Task view brings a hidden taskbar up (owner, 2026-12-10: "when
    taskbar is hide, then I open task viewer please show the taskbar"). A bar
    that hides keeps no place of its own, so the work area runs to the
    screen's foot: the desktop strip and the click-catching backdrop stay
    this much higher, clear of the bar, while Task view is open. 0 when the
    bar keeps its place (no auto-hide, or "maximized" with nothing filling
    the screen)."""
    try:
        from . import autohide
        return autohide.room()
    except Exception:
        return 0


def drop_zones(origin, rects):
    """The desktop thumbnails as drop places for the compositor
    (kite-scale-titles/drop-zones): RECTS is [(desktop, x, y, width, height)]
    inside the strip, ORIGIN the strip's corner on the output. Empty ones are
    left out."""
    ox, oy = origin
    return [{"desktop": d, "x": int(ox + x), "y": int(oy + y), "width": int(w), "height": int(h)}
            for d, x, y, w, h in rects if w > 0 and h > 0]


def typed(keyval, state):
    """The character a key adds to the search, or None."""
    if state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK
                | Gdk.ModifierType.SUPER_MASK | Gdk.ModifierType.MOD4_MASK):
        return None
    code = Gdk.keyval_to_unicode(keyval)
    if code < 32 or code == 127:
        return None
    return chr(code)


# -------------------------------------------------------------------- UI --

_css_loaded = False


def load_css():
    global _css_loaded
    if _css_loaded:
        return
    _css_loaded = True
    path = os.path.join(SHARE, "taskview.css")
    screen = Gdk.Screen.get_default()
    if screen is None or not os.path.exists(path):
        return
    provider = Gtk.CssProvider()
    try:
        provider.load_from_path(path)
    except GLib.Error as e:
        print("kiteshell.taskview: %s" % e.message, file=sys.stderr)
        return
    Gtk.StyleContext.add_provider_for_screen(screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def layer_window(title, css, layer="OVERLAY", anchors=(), margins=None, keyboard="NONE",
                 namespace=NAMESPACE):
    gi.require_version("GtkLayerShell", "0.1")
    from gi.repository import GtkLayerShell as L
    win = Gtk.Window(type=Gtk.WindowType.TOPLEVEL, decorated=False, resizable=False)
    win.set_title(title)
    if L.is_supported():
        L.init_for_window(win)
        L.set_namespace(win, namespace)
        L.set_layer(win, getattr(L.Layer, layer))
        for edge in anchors:
            L.set_anchor(win, getattr(L.Edge, edge), True)
        for edge, px in (margins or {}).items():
            L.set_margin(win, getattr(L.Edge, edge), px)
        L.set_keyboard_mode(win, getattr(L.KeyboardMode, keyboard))
    win.set_app_paintable(True)
    visual = win.get_screen().get_rgba_visual()
    if visual is not None:
        win.set_visual(visual)
    win.get_style_context().add_class(css)
    win.connect("delete-event", lambda *_: True)
    return win


def set_keyboard(win, mode):
    from gi.repository import GtkLayerShell as L
    if L.is_supported() and L.is_layer_window(win):
        L.set_keyboard_mode(win, getattr(L.KeyboardMode, mode))


def input_to_card(widget, alloc, win):
    """Only the card takes clicks, not the clear margin round it for its
    shadow: a click there is a click on empty space (it closes Task view)."""
    import cairo
    rect = (alloc.x, alloc.y, alloc.width, alloc.height)

    def apply():
        # After GTK's own allocation of the window, which sets the window's
        # input region itself; the region goes out with the next commit.
        win.input_shape_combine_region(cairo.Region(cairo.RectangleInt(*rect)))
        win.queue_draw()
        return False
    GLib.idle_add(apply)


def theme_modes():
    """(apps' mode, the shell's) from kitetheme: ("light", "light") when it
    is not loaded. The miniatures draw windows in the apps' colours and the
    rings in the shell's."""
    try:
        import kitetheme
        f = kitetheme.follower()
        return f.state if f is not None and f.state else ("light", "light")
    except Exception:
        return ("light", "light")


def accent(widget):
    ok, colour = widget.get_style_context().lookup_color("theme_selected_bg_color")
    return colour if ok else Gdk.RGBA(0.1, 0.45, 0.9, 1)


def desktop_pictures(model, thumb, scale_factor, plugin):
    """{desktop: pixbuf}: each desktop's miniature from the compositor
    (kite-scale-titles/desktop-picture, at THUMB's size in device pixels),
    as Task view shows it; {} without the plug-in's call (PLUGIN: what
    plugin_calls() found). One call per desktop, only when asked."""
    out = {}
    if "desktop-picture" not in plugin:
        return out
    sf = scale_factor or 1
    here = model.focused_output().get("id")
    for i in range(model.count):
        data = {"x": i, "y": 0, "width": thumb[0] * sf, "height": thumb[1] * sf}
        if here is not None:
            data["output-id"] = here
        try:
            path = (wf.call(PLUGIN + "desktop-picture", data) or {}).get("path")
            if path:
                out[i] = GdkPixbuf.Pixbuf.new_from_file(path)
        except (wf.Error, GLib.Error) as e:
            print("kiteshell.taskview: %s" % e)
            break
    return out


def wallpaper_picture(cache, w, h):
    """The wallpaper cut to W x H (as the desktop shows it), kept in CACHE
    ({(path, w, h): pixbuf or None}) until the size or the wallpaper
    changes."""
    from . import wallpaper
    path = wallpaper.wallpaper_path()
    key = (path, w, h)
    if key not in cache:
        cache.clear()
        try:
            pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, w * 3, h * 3, True)
            sw, sh, left, top = wallpaper.cover(pb.get_width(), pb.get_height(), w, h)
            pb = pb.scale_simple(sw, sh, GdkPixbuf.InterpType.BILINEAR)
            cache[key] = pb.new_subpixbuf(left, top, w, h)
        except (GLib.Error, ValueError):
            cache[key] = None
    return cache[key]


def new_desktop_card(thumb, on_click):
    """"New desktop" at the end of a row of cards: a "+" in a frame of
    THUMB's size; ON_CLICK on a left click."""
    box = Gtk.EventBox(visible_window=False)
    box.get_style_context().add_class("tv-card")
    box.add_events(Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.ENTER_NOTIFY_MASK
                   | Gdk.EventMask.LEAVE_NOTIFY_MASK)
    column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    frame = Gtk.Box()
    frame.get_style_context().add_class("tv-new")
    frame.set_size_request(*thumb)
    plus = Gtk.Image.new_from_icon_name("list-add-symbolic", Gtk.IconSize.LARGE_TOOLBAR)
    frame.set_center_widget(plus)
    label = Gtk.Label(label="New desktop")
    label.get_style_context().add_class("tv-name")
    slot = Gtk.Box()
    slot.set_size_request(-1, 22)                 # as the desktops' names
    slot.set_center_widget(label)
    column.pack_start(frame, False, False, 0)
    column.pack_start(slot, False, False, 0)
    box.add(column)
    box.connect("enter-notify-event", lambda _b, e: _touch(e) or frame.get_style_context().add_class("hover"))
    box.connect("leave-notify-event", lambda *_a: frame.get_style_context().remove_class("hover"))
    box.connect("button-release-event", lambda _b, e: e.button == 1 and on_click())
    return box


def _touch(event):
    """An enter made from a finger: no hover frame (owner, 2026-12-07)."""
    from .taskbar import from_touch
    return from_touch(event)


def rounded(cr, x, y, w, h, r):
    import math
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


class Card:
    """One desktop in the strip."""

    def __init__(self, view, index, name):
        self.view = view
        self.index = index
        self.hover = False
        # The overlay is the card; the event box (the picture and the name)
        # is its main child, the close button floats over it. (An event box
        # round a GtkOverlay hears nothing: the overlay has its own window.)
        self.root = Gtk.Overlay()
        self.root.get_style_context().add_class("tv-card")
        self.box = Gtk.EventBox(visible_window=False, above_child=True)   # over the picture's window
        self.box.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK
                            | Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK)
        overlay = self.root
        column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.area = Gtk.DrawingArea()
        self.area.set_size_request(*view.thumb)
        self.area.connect("draw", self.draw)
        # The name is as wide as the picture, cut inside it, so every card
        # has the same width (A3-15); the whole name on hover.
        self.label = Gtk.Label(label=name, xalign=0.5, ellipsize=Pango.EllipsizeMode.END, max_width_chars=1)
        self.label.set_size_request(view.thumb[0], -1)
        self.label.get_style_context().add_class("tv-name")
        tips.when_cut(self.box, self.label)
        self.entry = None
        self.name_slot = Gtk.Box()
        self.name_slot.set_size_request(-1, 22)      # the rename field's height: no jump
        self.name_slot.set_center_widget(self.label)
        column.pack_start(self.area, False, False, 0)
        column.pack_start(self.name_slot, False, False, 0)
        self.box.add(column)
        overlay.add(self.box)
        self.close = Gtk.Button.new_from_icon_name("window-close-symbolic", Gtk.IconSize.MENU)
        self.close.set_tooltip_text("Close desktop")
        self.close.get_style_context().add_class("tv-close")
        self.close.set_halign(Gtk.Align.END)
        self.close.set_valign(Gtk.Align.START)
        self.close.set_margin_top(4)
        self.close.set_margin_end(4)
        self.close.set_no_show_all(True)
        self.close.connect("clicked", lambda _b: view.on_close_desktop(index))
        overlay.add_overlay(self.close)
        if index == view.current:
            self.root.get_style_context().add_class("current")
        self.box.connect("enter-notify-event", self.on_enter)
        self.box.connect("leave-notify-event", self.on_leave)
        self.box.connect("button-release-event", self.on_release)
        self.close.connect("leave-notify-event", self.on_leave)

    def on_enter(self, *_a):
        if not self.hover:
            self.hover = True
            if self.view.model.count > 1:
                self.close.show()
            self.area.queue_draw()
        return False

    def on_leave(self, widget, event):
        # Onto the close button (or back from it): still on the card.
        if event.detail == Gdk.NotifyType.INFERIOR:
            return False
        point = widget.translate_coordinates(self.root, int(event.x), int(event.y))
        a = self.root.get_allocation()
        if point is not None and 0 <= point[0] < a.width and 0 <= point[1] < a.height:
            return False
        self.hover = False
        self.close.hide()
        self.area.queue_draw()
        return False

    def on_release(self, _w, event):
        if self.entry is not None:
            return False
        if event.button == 1:
            self.view.on_card_click(self.index)
        elif event.button == 3:
            self.view.on_rename(self.index)
        return True

    # ---- rename in place ----
    def start_rename(self):
        if self.view.renaming is not None:
            self.view.renaming.finish(save=True)
        self.view.renaming = self
        self.entry = Gtk.Entry(text=self.label.get_text(), width_chars=14, max_length=40)
        self.entry.get_style_context().add_class("tv-rename")
        self.entry.connect("activate", lambda _e: self.finish(save=True))
        self.entry.connect("key-press-event", self.on_key)
        self.entry.connect("focus-out-event", lambda *_a: self.finish(save=True) and False)
        self.label.hide()
        self.box.set_above_child(False)           # the field takes clicks
        self.name_slot.set_center_widget(self.entry)
        self.entry.show()
        self.view.keyboard_to_strip(True)
        self.entry.grab_focus()

    def on_key(self, _e, event):
        if event.keyval == Gdk.KEY_Escape:
            self.finish(save=False)
            return True
        return False

    def finish(self, save):
        if self.entry is None:
            return False
        text, entry = self.entry.get_text(), self.entry
        self.entry = None
        self.view.renaming = None
        entry.destroy()
        self.name_slot.set_center_widget(self.label)
        self.label.show()
        self.box.set_above_child(True)
        self.view.keyboard_to_strip(False)
        if save:
            self.view.model.rename(self.index, text)    # the model's listener rebuilds the strip
        self.view.after_rename()
        return False

    # ---- the picture ----
    def draw(self, area, cr):
        w, h = area.get_allocated_width(), area.get_allocated_height()
        view = self.view
        radius = 6
        rounded(cr, 0.5, 0.5, w - 1, h - 1, radius)
        cr.save()
        cr.clip()
        sf = area.get_scale_factor() or 1
        picture = view.wallpaper(w * sf, h * sf)
        if picture is not None:
            cr.save()
            cr.scale(1.0 / sf, 1.0 / sf)
            Gdk.cairo_set_source_pixbuf(cr, picture, 0, 0)
            cr.paint()
            cr.restore()
        else:
            cr.set_source_rgba(0.85, 0.87, 0.9, 1)
            cr.paint()
        mini = view.pictures_of.get(self.index)
        if mini is not None:
            # the compositor's miniature, in device pixels
            cr.save()
            cr.scale(1.0 / sf, 1.0 / sf)
            Gdk.cairo_set_source_pixbuf(cr, mini, 0, 0)
            cr.paint()
            cr.restore()
        sx = w / float(view.out_w or 1)
        sy = h / float(view.out_h or 1)
        apps_mode, shell_mode = theme_modes()
        dark_apps = apps_mode == "dark"
        for v, d in ([] if mini is not None else view.placed):
            if d != self.index or v.get("minimized"):
                continue
            g = v.get("geometry") or {}
            x = (g.get("x", 0) - (d - view.current) * view.out_w) * sx
            y = g.get("y", 0) * sy
            ww, hh = max(4, g.get("width", 0) * sx), max(3, g.get("height", 0) * sy)
            rounded(cr, x + 0.5, y + 0.5, ww - 1, hh - 1, 2)
            if dark_apps:                           # a dark window (kite-palette's card)
                cr.set_source_rgba(0.17, 0.17, 0.17, 0.96)
                cr.fill_preserve()
                cr.set_source_rgba(1, 1, 1, 0.16)
            else:
                cr.set_source_rgba(1, 1, 1, 0.94)
                cr.fill_preserve()
                cr.set_source_rgba(0, 0, 0, 0.18)
            cr.set_line_width(1)
            cr.stroke()
        cr.restore()
        current = self.index == view.current
        hover = self.hover
        # (the taskbar's desktops flyout, deskflyout.Flyout, draws these
        # thumbnails too and takes no drops: it has no drop_hover)
        if getattr(view, "drop_hover", -1) == self.index:
            # a window tile is held over this desktop: letting go moves it here
            colour = accent(area)
            rounded(cr, 0.5, 0.5, w - 1, h - 1, radius)
            cr.set_source_rgba(colour.red, colour.green, colour.blue, 0.28)
            cr.fill_preserve()
            cr.set_source_rgba(colour.red, colour.green, colour.blue, 1)
            cr.set_line_width(3)
            cr.stroke()
        elif current or hover:
            colour = accent(area) if current else (Gdk.RGBA(1, 1, 1, 0.30) if shell_mode == "dark"
                                                   else Gdk.RGBA(0, 0, 0, 0.25))
            rounded(cr, 1, 1, w - 2, h - 2, radius)
            cr.set_source_rgba(colour.red, colour.green, colour.blue, colour.alpha)
            cr.set_line_width(2)
            cr.stroke()
        else:
            rounded(cr, 0.5, 0.5, w - 1, h - 1, radius)
            if shell_mode == "dark":
                cr.set_source_rgba(1, 1, 1, 0.12)
            else:
                cr.set_source_rgba(0, 0, 0, 0.12)
            cr.set_line_width(1)
            cr.stroke()
        return True


class TaskView:
    def __init__(self, app):
        self.app = app
        self.model = desktops.get()
        self.model.connect(self.on_model_changed)
        self.open = False
        self.mode = None                  # "scale" | "alone"
        self.scale_on = False
        self.scale_since = 0.0
        self.chain = None                 # a switch in steps: {"kind", "stage", ...}
        self.watchdog = 0
        self.text = ""
        self.renaming = None
        self.search = self.strip = self.backdrop = self.osd = None
        self.placed, self.current = [], 0
        self.cards = []
        self.out_w, self.out_h = 1366, 768
        self.thumb = (160, 90)
        self.pictures = {}                # (path, w, h) -> pixbuf
        self.osd_timer = 0
        self.holes_timer = 0
        self.holes_again = False
        self.parked = None                # see slide_to
        self.slid_at = 0.0                # when the last switch inside Task view began
        self.dim = True
        self.none = False                 # typed text matches no window
        self.return_view = None           # the window focused when Task view opened
        self.refocus = None               # focus it again once scale has ended
        self.plugin = set()               # kite-scale-titles' IPC calls, read when Task view opens
        self.pictures_of = {}             # desktop -> its miniature (a pixbuf)
        self.view_watch = None            # windows opening, closing, moving: only while open
        self.pictures_timer = 0
        self.drop_watch = None            # the compositor's "a tile is over a thumbnail": only while open
        self.drop_hover = -1              # the desktop whose thumbnail a dragged tile is over
        self.zones_timer = 0
        self.lift = 0                      # bar_lift() while open
        self.closed_by_press = False      # a press on the taskbar closed it (see pressed_on_bar)
        self.touch = None                 # a finger on the backdrop: (sequence, x, y, time) or "many"
        for name, handler in (("task-view", lambda *_a: self.toggle()),
                              ("desktop-new", lambda *_a: self.key_new()),
                              ("desktop-close", lambda *_a: self.key_close()),
                              ("desktop-left", lambda *_a: self.key_step(-1)),
                              ("desktop-right", lambda *_a: self.key_step(1))):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", handler)
            app.add_action(action)
        self.watch = wf.Watch(self.on_event, EVENTS)
        GLib.idle_add(self.first_sync)

    # ---- the desktop actions (keys, gestures, other programs) ----
    # While Task view is open the compositor will not switch desktops under
    # scale, so they go through Task view's own steps then.
    def key_new(self):
        if not self.open:
            if self.model.add(then_switch=True) is None:
                # Not without a word (A3-22).
                self.show_osd(-1, text="%d desktops at most" % desktops.MAX_DESKTOPS)
        elif self.chain is None:
            index = self.model.add()
            if index is not None:
                GLib.timeout_add(desktops.RELOAD_MS, lambda: self.on_pick_desktop(index) and False)

    def key_close(self):
        if not self.open:
            self.model.close(self.model.current())
        else:
            self.on_close_desktop(self.current)

    def key_step(self, delta):
        if not self.open:
            self.model.step(delta)
        elif 0 <= self.current + delta < self.model.count:
            self.on_pick_desktop(self.current + delta)

    def first_sync(self):
        self.model.sync_grid()
        return False

    # ---- the compositor's news ----
    def on_event(self, event):
        self.model.on_event(event)
        kind = event.get("event")
        if kind == "plugin-activation-state-changed":
            plugin, state = event.get("plugin"), bool(event.get("state"))
            if plugin == "scale":
                self.on_scale(state)
            elif plugin == "vswitch" and not state:
                self.on_switched()
        elif kind == "wset-workspace-changed":
            if self.chain is not None and self.chain["kind"] == "slide":
                self.end_slide()
            elif self.chain is not None and self.chain["kind"] == "go":
                self.end_chain()
            elif not self.open and self.chain is None:
                x = (event.get("new-workspace") or {}).get("x")
                if isinstance(x, int):
                    self.show_osd(x)

    def on_scale(self, on):
        self.scale_on = on
        if on:
            self.scale_since = time.monotonic()
            if self.chain is not None and self.chain["stage"] == "scale-on":
                self.end_chain()
            if not self.open or self.mode != "scale":
                self.show("scale")
            return
        if self.refocus is not None:
            view, self.refocus = self.refocus, None
            focus_view(view)
        chain = self.chain
        if chain is not None and chain["kind"] == "slide":
            # the desktop slid to has no windows: the strip alone
            self.end_chain()
            self.show("alone")
        elif chain is not None and chain["stage"] == "scale-off":
            self.next_step()
        elif chain is not None:
            pass                           # its own step reports back
        elif self.open and self.mode == "scale":
            # scale ended by itself with no window left on this desktop: it
            # found none (it bounces), the last one was closed (Delete), or
            # a switch slid on to a desktop without windows (its watch's
            # news may come before this): Task view stays, the strip alone
            if not self.model.views_on(self.model.current()):
                self.show("alone")
            else:
                self.hide()

    def on_switched(self):
        # A "go" ends at its wset-workspace-changed (else the watchdog), so
        # that news does not show the desktop's name.
        if self.chain is not None and self.chain["stage"] == "vswitch" and self.chain["kind"] != "go":
            self.reopen()

    # ---- open and close ----
    def toggle(self):
        if self.closed_by_press:
            return                         # the press on the Task view button closed it
        if self.open:
            self.close()
        elif self.model.views_on(self.model.current()):
            self.return_view = focused_view_id()
            try:
                wf.call("scale/toggle")
            except wf.Error as e:
                print("kiteshell.taskview: %s" % e)
        else:
            self.show("alone")

    def close(self):
        """Escape, Super+W, a click on empty space: back to the window that
        had the focus (scale gives it to its own selection as it ends:
        A3-4)."""
        self.end_chain()
        if self.scale_on:
            self.refocus = self.return_view
            try:
                wf.call("scale/toggle")
            except wf.Error:
                self.refocus = None
        self.hide()

    def pressed_on_bar(self, on_button=False):
        """The taskbar calls this for every press on it (see the module's
        notes). True when Task view was open and has closed. ON_BUTTON: the
        press is on one of the bar's buttons, whose own action follows on
        the release and decides the focus (an app's button raises its
        window; giving the focus back to the window of before, once scale
        has ended, could come after that and undo it)."""
        if not self.open:
            return False
        self.closed_by_press = True
        if on_button:
            self.return_view = None
        self.close()
        return True

    def press_done(self):
        self.closed_by_press = False

    def show(self, mode):
        self.build()
        if not self.open:
            from . import deskflyout
            deskflyout.hide_all()           # the taskbar's desktops flyout goes
            self.model.reload()            # another program may have changed the desktops
            if self.chain is None and self.return_view is None:
                self.return_view = focused_view_id()
            self.plugin = plugin_calls()
            if self.view_watch is None and "desktop-picture" in self.plugin:
                self.view_watch = wf.Watch(self.on_view_event, VIEW_EVENTS)
            if self.drop_watch is None and "drop-zones" in self.plugin and "drop-watch" in self.plugin:
                self.drop_watch = wf.Watch(self.on_drop_event, method=PLUGIN + "drop-watch")
        self.open, self.mode = True, mode
        self.hold_bar(True)
        self.set_text("")
        self.refresh()
        self.backdrop_mode(mode)
        if mode == "scale":
            set_keyboard(self.search, "EXCLUSIVE")
            self.search.show()
        else:
            self.search.hide()
        self.strip.show()
        self.schedule_zones()

    def hold_bar(self, on):
        """Keep the taskbar up while Task view is open, the strip and the
        backdrop above it (bar_lift)."""
        from . import autohide
        if on:
            self.lift = bar_lift()
            from gi.repository import GtkLayerShell as L
            if L.is_supported():
                for win, base in ((getattr(self, "strip", None), STRIP_MARGIN), (getattr(self, "backdrop", None), 0)):
                    if win is not None and L.is_layer_window(win):
                        L.set_margin(win, L.Edge.BOTTOM, base + self.lift)
        autohide.hold("taskview", on)

    def hide(self):
        if self.open:
            self.hold_bar(False)
        self.open, self.mode = False, None
        self.return_view = None
        if self.view_watch is not None:
            self.view_watch.close()
            self.view_watch = None
        if self.pictures_timer:
            GLib.source_remove(self.pictures_timer)
            self.pictures_timer = 0
        self.pictures_of = {}
        self.forget_zones()
        if self.renaming is not None:
            self.renaming.finish(save=True)
        if self.holes_timer:
            GLib.source_remove(self.holes_timer)
            self.holes_timer = 0
        for win in (self.search, self.strip, self.backdrop):
            if win is not None:
                win.hide()
        self.text = ""

    # ---- the surface under the strip: a click on empty space closes ----
    def backdrop_mode(self, mode):
        """"alone": the screen dimmed, "No windows on this desktop", the
        keyboard. "scale": clear and without the keyboard, taking clicks only
        where scale shows no window (scale itself ignores a click on empty
        space; Windows closes Task view on it)."""
        import cairo
        b = self.backdrop
        self.dim = mode != "scale"
        self.empty.set_visible(mode == "alone")
        set_keyboard(b, "NONE" if mode == "scale" else "EXCLUSIVE")
        if mode == "scale":
            b.input_shape_combine_region(cairo.Region())   # the windows' places come later
            self.schedule_holes()
        else:
            b.input_shape_combine_region(None)
        b.queue_draw()
        b.show()

    def schedule_holes(self, ms=HOLES_MS):
        """After scale has laid the windows out (and again after each
        letter typed, and after each switch of desktop: it lays them out
        anew), let clicks on them through, and take clicks everywhere else.
        Worked out twice: once when scale should be done, and once more a
        little later, so a computer that drew the move late (or a slide that
        ran long) does not leave the holes where the windows were before."""
        if self.holes_timer:
            GLib.source_remove(self.holes_timer)
        self.holes_again = True
        self.holes_timer = GLib.timeout_add(ms, self.update_holes)

    def update_holes(self):
        import cairo
        self.holes_timer = 0
        if self.holes_again:
            self.holes_again = False
            self.holes_timer = GLib.timeout_add(HOLES_AGAIN_MS, self.update_holes)
        if not (self.open and self.mode == "scale") or self.backdrop is None:
            return False
        geo = self.model.focused_output().get("geometry") or {}
        ox, oy = geo.get("x", 0), geo.get("y", 0)
        try:
            views = wf.call("window-rules/list-views")
        except wf.Error:
            return False
        a = self.backdrop.get_allocation()
        region = cairo.Region(cairo.RectangleInt(0, 0, max(a.width, 1), max(a.height, 1)))
        size = (geo.get("width") or self.out_w, geo.get("height") or self.out_h)
        for rect in ([] if self.none else window_holes(views, ox, oy, size)):
            region.subtract(cairo.RectangleInt(*rect))
        self.backdrop.input_shape_combine_region(region)
        self.backdrop.queue_draw()          # the new input region goes with the next commit
        return False

    # ---- switching desktops from the strip, step by step ----
    def start_chain(self, kind, **data):
        self.end_chain()
        self.chain = dict(kind=kind, **data)
        self.set_text("")
        self.watchdog = GLib.timeout_add(WATCHDOG_MS, self.on_watchdog)
        if self.scale_on:
            self.chain["stage"] = "scale-off"
            try:
                wf.call("scale/toggle")
            except wf.Error:
                self.next_step()
        else:
            self.next_step()

    def next_step(self):
        chain = self.chain
        kind = chain["kind"]
        if kind == "switch":
            if chain["target"] == self.model.current():
                self.reopen()
            else:
                chain["stage"] = "vswitch"
                self.model.switch(chain["target"])
        elif kind == "close":
            chain["stage"] = "closing"
            if not self.model.close(chain["target"], done=self.reopen):
                self.reopen()
        elif kind == "rename":
            chain["stage"] = "renaming"
            if self.watchdog:
                GLib.source_remove(self.watchdog)
                self.watchdog = 0
            self.mode = "alone"
            self.search.hide()
            self.backdrop_mode("alone")
            self.empty.hide()
            self.cards[chain["target"]].start_rename()
        elif kind == "restart":
            # Escape on a search: scale went off to forget the text and gave
            # the focus to its selection; give it back before it comes on.
            focus_view(self.return_view)
            self.reopen()
        elif kind == "go":
            chain["stage"] = "vswitch"
            self.model.switch(chain["target"])     # ends at wset-workspace-changed
        elif kind == "focus":
            self.end_chain()
            try:
                wf.call("window-rules/focus-view", {"id": chain["view"]})
            except wf.Error:
                pass
            self.hide()

    def reopen(self):
        """After a step: scale again on the desktop now on screen, or the
        strip alone when it has no windows."""
        if self.chain is None:
            return
        if self.chain["kind"] == "go":
            self.end_chain()               # Task view stays closed
            return
        self.refresh()
        if self.model.views_on(self.model.current()):
            self.chain["stage"] = "scale-on"
            try:
                wf.call("scale/toggle")
            except wf.Error:
                self.end_chain()
        else:
            self.end_chain()
            self.show("alone")

    def end_chain(self):
        self.chain = None
        if self.watchdog:
            GLib.source_remove(self.watchdog)
            self.watchdog = 0

    def on_watchdog(self):
        self.watchdog = 0
        if self.chain is not None:
            stage = self.chain["stage"]
            if stage == "slide":
                self.end_slide()
            elif stage in ("vswitch", "scale-off"):
                self.reopen() if stage == "vswitch" else self.next_step()
                if self.chain is not None:
                    self.watchdog = GLib.timeout_add(WATCHDOG_MS, self.on_watchdog)
            else:
                self.end_chain()
                if not self.scale_on and self.open and self.mode == "scale":
                    self.show("alone")
        return False

    # ---- what the strip asks ----
    def on_pick_desktop(self, index):
        if self.chain is not None:
            return
        if index == self.current and self.mode == "scale":
            return
        if "switch" in self.plugin and (self.mode == "alone" or self.scale_on):
            # kite-wayfire-plugins 0.5.6: the windows stay tiles all the way,
            # to and from a desktop without windows too
            self.slide_to(index)
        elif self.scale_on and self.mode == "scale" and "workspace" in self.plugin:
            self.slide_to(index)
        else:
            self.start_chain("switch", target=index)

    def on_card_click(self, index):
        self.go_to(index)

    def go_to(self, index):
        """A click on a desktop's card (here, or in the taskbar's desktops
        flyout): that desktop at once and Task view closed, as in Windows
        11. Scale ends first (the compositor will not switch desktops under
        it), then vswitch slides; the chain keeps the desktop's name from
        showing in the middle of the screen. On the desktop on screen it
        only closes (back to the window of before). True when it acts."""
        if self.chain is not None or not 0 <= index < self.model.count:
            return False
        here = self.current if self.open else self.model.current()
        if index == here:
            if not self.open:
                return False
            self.close()
            return True
        if self.renaming is not None:
            self.renaming.finish(save=True)
        self.start_chain("go", target=index)
        self.hide()
        return True

    def slide_to(self, index):
        """Another desktop with Task view open: the desktops slide
        (kite-scale-titles/switch on this screen, vswitch on the others) with
        the windows shown as Task view's tiles from the first frame to the
        last. To a desktop without windows, the old tiles slide out and scale
        ends once the slide is over: the strip alone (on_scale). From one,
        scale comes on for the new desktop before the slide's first frame.
        (kite-scale-titles/workspace, before 0.5.6: only with scale on.)"""
        self.end_chain()
        self.chain = dict(kind="slide", stage="slide", target=index)
        self.parked = None
        self.slid_at = time.monotonic()
        if self.mode == "alone" and "switch" in self.plugin and \
                any(d == index for _v, d in self.placed):
            # From an empty desktop to one with windows: its tiles come in
            # from the slide's first frame, so the empty state ("No windows",
            # the dimming) is taken away first, a frame or two before.
            self.set_mode("scale")
            GLib.timeout_add(TILES_FIRST_MS, lambda: self.switch_now(index) and False)
            return
        self.switch_now(index)

    def switch_now(self, index):
        if self.chain is None or self.chain.get("target") != index:
            return
        method = "switch" if "switch" in self.plugin else "workspace"
        self.watchdog = GLib.timeout_add(WATCHDOG_MS, self.on_watchdog)
        here = self.model.focused_output().get("id")
        try:
            for o in self.model.outputs() or [{"id": here}]:
                data = {"x": index, "y": 0}
                if o.get("id") is not None:
                    data["output-id"] = o["id"]
                if o.get("id") == here:
                    answer = wf.call(PLUGIN + method, data) or {}
                    if isinstance(answer, dict):
                        self.parked = answer.get("parked")
                        self.after_switch(answer)
                else:
                    try:
                        wf.call("vswitch/set-workspace", data)
                    except wf.Error:
                        pass               # another screen: it catches up with the next switch
        except wf.Error as e:
            print("kiteshell.taskview: %s" % e)
            self.end_chain()
            self.start_chain("switch", target=index)

    def after_switch(self, answer):
        """The new desktop's state at once (the compositor's news of scale
        starting or ending comes a few frames later, and the windows are
        already shown as tiles by then): its empty state, or its tiles."""
        windows = answer.get("windows")
        if not isinstance(windows, int) or not self.open:
            return
        if windows == 0 and self.mode == "scale":
            self.set_mode("alone")
        elif windows > 0 and self.mode == "alone" and answer.get("scale"):
            self.scale_on = True
            self.scale_since = time.monotonic()
            self.set_mode("scale")
        elif windows > 0 and self.mode == "scale" and not answer.get("scale"):
            self.set_mode("alone")         # scale did not come on after all

    def set_mode(self, mode):
        """What show() does to a Task view already open, without reading
        anything from the compositor: quick, so it lands with the slide."""
        self.mode = mode
        self.set_text("")
        self.backdrop_mode(mode)
        if mode == "scale":
            set_keyboard(self.search, "EXCLUSIVE")
            self.search.show()
        else:
            self.search.hide()

    def end_slide(self):
        """The desktop has changed under Task view: Escape now goes back to
        the last used window of this desktop, not of the one left."""
        target = self.chain["target"] if self.chain else None
        self.end_chain()
        # The window kite-scale-titles keeps on the screen (hidden) while it
        # slides to a desktop without windows belongs to the desktop left.
        here = [v for v, d in self.model.placed_views()
                if d in (target, -1) and view_id(v) != getattr(self, "parked", None)]
        self.return_view = view_id(first_match(here, ""))
        self.refresh(pictures=False)
        if self.open and self.mode == "scale":
            # kite-scale-titles (0.5.4) lays the new desktop's windows out
            # before the slide starts: their places are known now, and the
            # old desktop's places must stop letting clicks through at once.
            self.schedule_holes(SLIDE_HOLES_MS)

    def on_new_desktop(self, *_a):
        if self.chain is None:
            self.model.add()

    def on_close_desktop(self, index):
        if self.chain is None:
            self.start_chain("close", target=index)

    def on_model_changed(self):
        if self.open and self.renaming is None:
            self.refresh()

    # ---- the search field ----
    def set_text(self, text):
        self.text = text
        if self.search is None:
            return
        if text:
            self.query.set_text(text)
            self.query.get_style_context().remove_class("placeholder")
        else:
            self.query.set_text("Type to search windows")
            self.query.get_style_context().add_class("placeholder")
        views = [v for v, d in self.placed if d in (self.current, -1)] if text else []
        none = bool(text) and not any(desktops.match(v, text) for v in views)
        self.note.set_visible(none)
        if none != self.none:
            # scale-title-filter keeps showing the last windows that matched
            # when nothing does: they are dimmed and say so, and a click on
            # them is a click on empty space (A1-19).
            self.none = none
            if self.backdrop is not None:
                self.empty.set_text("No windows match" if none else "No windows on this desktop")
                if self.mode == "scale":
                    self.dim = none
                    self.empty.set_visible(none)
                    self.backdrop.queue_draw()
        if self.open and self.mode == "scale" and self.backdrop is not None:
            self.schedule_holes()

    def on_search_key(self, _w, event):
        key = event.keyval
        desktop_key = desktop_keys(key, event.state)
        if is_close_key(key, event.state):
            # Super+W: the compositor's own keys do not fire while scale
            # holds the keyboard, so Task view's key closes it from here.
            self.close()
        elif desktop_key is not None:
            # Ctrl+Super+Left/Right/D/F4: the same, for the desktop keys
            self.on_desktop_key(desktop_key)
        elif key == Gdk.KEY_Escape:
            if self.text:
                # scale-title-filter forgets its text only when scale ends
                self.start_chain("restart")
            else:
                self.close()
        elif nav_direction(key, event.state) is not None:
            self.move_selection(nav_direction(key, event.state))
        elif is_close_window_key(key, event.state):
            self.close_selected()
        elif key == Gdk.KEY_BackSpace:
            if self.text:
                self.set_text(self.text[:-1])
        elif key in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) or (key == Gdk.KEY_space and self.selected() is not None):
            # Enter, or Space with the ring shown (as Windows): the ringed
            # window, else the first that matches
            chosen = self.selected()
            target = view_id(self.enter_target()) if chosen is None else chosen
            if target is not None:
                if self.chain is None:
                    self.start_chain("focus", view=target)
            elif not self.text:
                self.close()
        else:
            char = typed(key, event.state)
            if char is not None:
                self.set_text(self.text + char)
        return True

    # ---- the selection ring (kite-scale-titles) ----
    def enter_target(self):
        """The window Enter opens without a ring: the most recently used one
        that matches the search."""
        return first_match([v for v, d in self.placed if d in (self.current, -1)], self.text)

    def move_selection(self, direction):
        if "select" not in self.plugin or self.chain is not None:
            return
        data = {"direction": direction}
        start = view_id(self.enter_target())
        if start is not None:
            data["start"] = start
        try:
            wf.call(PLUGIN + "select", data)
        except wf.Error as e:
            print("kiteshell.taskview: %s" % e)

    def selected(self):
        """The window in the ring, or None (no ring shown)."""
        if "state" not in self.plugin:
            return None
        try:
            state = wf.call(PLUGIN + "state") or {}
        except wf.Error:
            return None
        return state.get("selected") if state.get("keyboard") else None

    def close_selected(self):
        if "close-selected" not in self.plugin:
            return
        try:
            wf.call(PLUGIN + "close-selected")
        except wf.Error as e:
            print("kiteshell.taskview: %s" % e)
        self.schedule_holes(HOLES_MS * 2)       # scale lays the rest out anew

    # ---- the desktops' pictures (kite-scale-titles) ----
    def update_pictures(self):
        """Ask the compositor for each desktop's miniature (at the strip's
        size, in device pixels) and keep it for the cards."""
        self.pictures_of = {}
        if not self.open or self.strip is None:
            return
        self.pictures_of = desktop_pictures(self.model, self.thumb, self.strip.get_scale_factor(), self.plugin)

    def on_view_event(self, _event):
        """A window opened, closed or moved while Task view is open: draw
        the pictures again once the burst is over."""
        if self.pictures_timer:
            GLib.source_remove(self.pictures_timer)
        # A switch moves every window: not in the middle of its slide.
        if self.open and self.mode == "scale" and self.chain is None:
            self.schedule_holes()           # scale lays the windows out again
        quiet = int(SLIDE_QUIET_MS - (time.monotonic() - getattr(self, "slid_at", 0.0)) * 1000)
        self.pictures_timer = GLib.timeout_add(max(PICTURES_MS, quiet), self.on_pictures_timer)

    # ---- dropping a window tile on a desktop's thumbnail ----
    # The strip gets no pointer events while the compositor holds a drag, so
    # the compositor decides: it is told where the thumbnails are (only while
    # Task view is open) and moves the window when a tile is let go on one
    # (kite-scale-titles/drop-zones); it tells us which thumbnail a held tile
    # is over (drop-watch), so that one is marked. Both go with Task view.
    def schedule_zones(self):
        if "drop-zones" not in self.plugin or not self.open:
            return
        if self.zones_timer:
            GLib.source_remove(self.zones_timer)
        self.zones_timer = GLib.timeout_add(ZONES_MS, self.publish_zones)

    def publish_zones(self):
        self.zones_timer = 0
        if not (self.open and self.mode == "scale") or self.strip is None or not self.cards:
            return False
        info = self.model.focused_output()
        width, height = self.strip.get_allocated_width(), self.strip.get_allocated_height()
        if not info or width <= 1 or height <= 1:
            return False
        rects = []
        for card in self.cards:
            pos = card.root.translate_coordinates(self.strip, 0, 0)
            a = card.root.get_allocation()
            if pos is not None:
                rects.append((card.index, pos[0], pos[1], a.width, a.height))
        data = {"zones": drop_zones(strip_origin(info.get("workarea") or {}, width, height, self.lift), rects)}
        if info.get("id") is not None:
            data["output-id"] = info["id"]
        self.send_zones(data)
        return False

    def send_zones(self, data):
        try:
            wf.call(PLUGIN + "drop-zones", data)
        except wf.Error as e:
            print("kiteshell.taskview: %s" % e)

    def forget_zones(self):
        """Task view closes: no places, no news, nothing marked."""
        if getattr(self, "zones_timer", 0):
            GLib.source_remove(self.zones_timer)
        self.zones_timer = 0
        if getattr(self, "drop_watch", None) is not None:
            self.drop_watch.close()
        self.drop_watch = None
        self.drop_hover = -1
        if "drop-zones" in getattr(self, "plugin", ()):
            self.send_zones({"zones": []})

    def on_drop_event(self, event):
        if event.get("event") == "swipe":
            # a finger swiped sideways over a window (kite-scale-titles)
            step = event.get("step")
            if step in (1, -1) and self.open:
                self.key_step(step)
            return
        if event.get("event") != "drop-target":
            return
        desktop = event.get("desktop")
        desktop = desktop if isinstance(desktop, int) else -1
        if desktop != self.drop_hover and self.open:
            self.drop_hover = desktop
            for card in self.cards:
                card.area.queue_draw()

    def on_pictures_timer(self):
        self.pictures_timer = 0
        if self.open and self.renaming is None:
            self.update_pictures()
            for card in self.cards:
                card.area.queue_draw()
        return False

    def keyboard_to_strip(self, on):
        set_keyboard(self.strip, "EXCLUSIVE" if on else "NONE")
        if on:
            set_keyboard(self.search, "NONE")
            set_keyboard(self.backdrop, "NONE")
        elif self.mode == "scale":
            set_keyboard(self.search, "EXCLUSIVE")
        else:
            set_keyboard(self.backdrop, "EXCLUSIVE")

    # ---- renaming a desktop ----
    def on_rename(self, index):
        """Right-click on a card. scale-title-filter hears every key, so
        the name is typed with scale off (the strip over the dimmed screen)
        and Task view comes back after."""
        if self.chain is not None or not 0 <= index < len(self.cards):
            return
        if self.scale_on:
            self.start_chain("rename", target=index)
        else:
            self.cards[index].start_rename()

    def after_rename(self):
        if self.chain is not None and self.chain["kind"] == "rename":
            self.empty.show()
            self.watchdog = GLib.timeout_add(WATCHDOG_MS, self.on_watchdog)
            self.reopen()

    # ---- building ----
    def build(self):
        if self.search is not None:
            return
        load_css()
        self.search = layer_window("KiteOS Task view search", "kite-taskview",
                                   anchors=("TOP",), margins={"TOP": 20 - SHADOW}, keyboard="EXCLUSIVE")
        pill = Gtk.Box(spacing=10, margin=SHADOW)
        pill.get_style_context().add_class("tv-search")
        icon = Gtk.Image.new_from_icon_name("system-search-symbolic", Gtk.IconSize.MENU)
        # A fixed width; a long query is cut at its start, so what was just
        # typed stays in sight (A3-5).
        self.query = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.START,
                               width_chars=QUERY_CHARS, max_width_chars=QUERY_CHARS)
        self.query.get_style_context().add_class("query")
        self.query.set_hexpand(True)
        self.note = Gtk.Label(label="No matches")
        self.note.get_style_context().add_class("note")
        self.note.set_no_show_all(True)
        pill.pack_start(icon, False, False, 0)
        pill.pack_start(self.query, True, True, 0)
        pill.pack_end(self.note, False, False, 0)
        pill.set_size_request(SEARCH_WIDTH, -1)
        self.search.add(pill)
        pill.connect("size-allocate", input_to_card, self.search)
        pill.show_all()
        self.search.connect("key-press-event", self.on_search_key)

        self.strip = layer_window("KiteOS desktops", "kite-taskview",
                                  anchors=("BOTTOM",), margins={"BOTTOM": 10 - SHADOW})
        self.row = Gtk.Box(spacing=12, margin=SHADOW)
        self.row.get_style_context().add_class("tv-strip")
        self.strip.add(self.row)
        self.row.connect("size-allocate", input_to_card, self.strip)
        self.row.show()

        self.backdrop = layer_window("KiteOS Task view", "kite-taskview-backdrop", layer="TOP",
                                     anchors=("TOP", "BOTTOM", "LEFT", "RIGHT"), keyboard="EXCLUSIVE")
        empty = Gtk.Label(label="No windows on this desktop", halign=Gtk.Align.CENTER,
                          valign=Gtk.Align.CENTER)
        empty.get_style_context().add_class("tv-empty")
        self.backdrop.add(empty)
        self.empty = empty
        self.backdrop.connect("draw", self.draw_backdrop)
        self.backdrop.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.TOUCH_MASK)
        self.backdrop.connect("button-press-event", self.on_backdrop_press)
        self.backdrop.connect("touch-event", self.on_backdrop_touch)
        self.backdrop.connect("key-press-event", self.on_backdrop_key)

    def on_backdrop_press(self, _w, event):
        """A click on empty space closes Task view; a finger is decided when
        it lifts (on_backdrop_touch), so it can swipe instead."""
        if not _touch(event):
            self.close()
        return True

    def on_backdrop_touch(self, _w, event):
        kind = event.get_event_type()
        sequence = event.get_event_sequence()
        ok, x, y = event.get_root_coords()
        if kind == Gdk.EventType.TOUCH_BEGIN:
            self.touch = (sequence, x, y, event.get_time()) if self.touch is None else "many"
        elif kind == Gdk.EventType.TOUCH_END:
            touch, self.touch = self.touch, None
            if isinstance(touch, tuple) and touch[0] == sequence and ok:
                what = backdrop_touch(x - touch[1], y - touch[2], event.get_time() - touch[3])
                if what == "tap":
                    self.close()
                elif what in (1, -1) and self.open:
                    self.key_step(what)
        elif kind == Gdk.EventType.TOUCH_CANCEL:
            self.touch = None                # kite-touchpad's long press took it (its right click closes)
        return True

    def draw_backdrop(self, win, cr):
        """The screen dimmed a little on a desktop without windows; clear
        over scale's windows."""
        import cairo
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, (0.24 if self.none else 0.14) if self.dim else 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        return False

    def on_backdrop_key(self, _w, event):
        desktop_key = desktop_keys(event.keyval, event.state)
        if event.keyval == Gdk.KEY_Escape or is_close_key(event.keyval, event.state):
            self.close()
        elif desktop_key is not None:
            self.on_desktop_key(desktop_key)
        return True

    def on_desktop_key(self, what):
        {"left": lambda: self.key_step(-1), "right": lambda: self.key_step(1),
         "new": self.key_new, "close": self.key_close}[what]()

    def refresh(self, pictures=True):
        """Read where the windows are (one list-views) and redraw the strip
        (PICTURES: and ask the compositor for the desktops' pictures again;
        not after a switch, which changes no desktop's windows, so nothing
        is drawn for them while the desktops slide)."""
        if self.strip is None:
            return
        info = self.model.focused_output()
        geo = info.get("geometry") or {}
        self.out_w, self.out_h = geo.get("width") or self.out_w, geo.get("height") or self.out_h
        self.current = (info.get("workspace") or {}).get("x", 0)
        self.placed = self.model.placed_views()
        count = self.model.count
        has_new = count < desktops.MAX_DESKTOPS
        thumb = thumb_size(self.out_w, self.out_h, count, has_new)
        if pictures or thumb != self.thumb or not self.pictures_of:
            self.thumb = thumb
            self.update_pictures()
        for child in self.row.get_children():
            child.destroy()
        self.cards = []
        for i, name in enumerate(self.model.names()):
            card = Card(self, i, name)
            self.cards.append(card)
            self.row.pack_start(card.root, False, False, 0)
        if has_new:
            self.row.pack_start(self.new_card(), False, False, 0)
        self.row.show_all()
        self.strip.resize(1, 1)
        self.set_text(self.text)
        self.schedule_zones()

    def new_card(self):
        return new_desktop_card(self.thumb, self.on_new_desktop)

    def wallpaper(self, w, h):
        return wallpaper_picture(self.pictures, w, h)

    # ---- the desktop's name when switching by keys ----
    def show_osd(self, index, text=None):
        if self.osd is None:
            import cairo
            load_css()
            self.osd = layer_window("KiteOS desktop name", "kite-taskview", namespace="kite-osd")
            self.osd.connect("realize", lambda w: w.input_shape_combine_region(cairo.Region()))
            pill = Gtk.Box(margin=SHADOW)
            pill.get_style_context().add_class("tv-osd")
            self.osd_label = Gtk.Label()
            pill.set_center_widget(self.osd_label)
            self.osd.add(pill)
            pill.show_all()
        names = self.model.names()
        if text is None:
            text = names[index] if 0 <= index < len(names) else desktops.default_name(index)
        self.osd_label.set_text(text)
        if self.osd_timer:
            GLib.source_remove(self.osd_timer)
        self.osd_timer = GLib.timeout_add(OSD_MS, self.hide_osd)
        self.osd.resize(1, 1)
        self.osd.show()

    def hide_osd(self):
        self.osd_timer = 0
        if self.osd is not None:
            self.osd.hide()
        return False


def plugin_calls():
    """kite-scale-titles' IPC calls the compositor has (none without the
    plug-in), without the prefix."""
    try:
        return {m[len(PLUGIN):] for m in wf.methods() if m.startswith(PLUGIN)}
    except wf.Error:
        return set()


_state = None


def start(app):
    """Called once by kite-shell after its application has started."""
    global _state
    if _state is None:
        _state = TaskView(app)
    return _state


def stop(_app):
    if _state is not None and _state.watch is not None:
        _state.watch.close()
    if _state is not None and _state.view_watch is not None:
        _state.view_watch.close()


def main(argv=None):
    argv = sys.argv if argv is None else argv
    if len(argv) > 1 and argv[1] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    app = Gtk.Application(application_id=os.environ.get("KITE_SHELL_APP_ID", "org.kiteos.Shell.Test.Taskview"))

    def startup(a):
        a.hold()
        start(a)
    app.connect("startup", startup)
    app.connect("activate", lambda a: None)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, 15, app.quit)
    return app.run(argv[:1])


if __name__ == "__main__":
    sys.exit(main())
