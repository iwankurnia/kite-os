"""What the panel's pop-ups share (calendar, quick settings).

A pop-up is a card that opens above the bar by the button that opened it. It
closes on Escape, on a click anywhere outside it and when another pop-up
opens. Opening and closing is a fade with a small slide (120 ms).

How: one layer-shell surface (namespace `kite-popup`) covers the monitor
above the bar and is see-through; the card sits in it. A click on the
see-through part is the "click outside". Other monitors get a see-through
surface of their own for the time the pop-up is open. Clicks on the bar are
the panel's to report (`pressed_on_bar`), because the bar is not covered.

    class Calendar(popup.Popup):
        def build(self):   return a widget          (once, on first opening)
        def shown(self):   start listening, refresh
        def hidden(self):  stop listening

    popup.close_all()          close whatever is open
    popup.current()            the open pop-up or None
    popup.opened_hooks         callables run when one of these opens (so that
                               other parts, Start for one, can close theirs)
    popup.closed_hooks         callables run when one of these closes

With Reduce motion (kiteshell/motion.py) the card only fades. With taskbar
auto-hide (kiteshell/autohide.py) the card keeps the bar's height free below
it, as the bar is then shown over the screen's bottom edge.

A pop-up with `slide_from = "right"` (the calendar and notifications, as
Windows 11's notification centre) slides in from the screen's right edge
instead, flush right, and goes back the same way; `fill_height = True` makes
its card as tall as the room above the bar. Its card then lies in a
Gtk.Overlay and is placed by hand (`place_card`), so it can sit partly off
the screen while it slides without the window growing. It can also follow a
finger (kite-edge's swipe from the right edge, kiteshell/gestures.py):

    popup.drag_begin(distance)   open it, DISTANCE px of it showing
    popup.drag_to(distance)      the finger moved
    popup.drag_end(distance, speed)   the finger lifted (speed px/ms,
                                 inwards positive): it opens the rest of the
                                 way when it is a third out or was flicked,
                                 else it goes back and closes

Costs nothing while closed: the surfaces are unmapped and nothing listens.
The animation runs on the frame clock for 120 ms and stops; a drag redraws
only when the finger moves.
"""
import gi
gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gdk, Gtk, GtkLayerShell  # noqa: E402

NAMESPACE = "kite-popup"
GAP = 8                 # between the card and the bar, and the screen's edges
SLIDE = 8               # how far the card travels while it fades in
OPEN_MS = 120
CLOSE_MS = 90
BAR = 40                # the panel's height, when the work area cannot tell
DRAG_OPEN = 1.0 / 3     # a dragged card opens when this much of it is out ...
FLICK = 0.3             # ... or the finger was this fast inwards (px/ms)

_current = None
_closed_by_press = None
opened_hooks = []
closed_hooks = []


def current():
    return _current


def close_all():
    if _current is not None:
        _current.close()


def pressed_on_bar():
    """The panel calls this for every press on the bar: an open pop-up
    closes. The button that opened it then sees `toggle` and must not open
    it again; `press_done` forgets that once the click is over."""
    global _closed_by_press
    if _current is not None:
        _closed_by_press = _current
        _current.close()


def press_done():
    global _closed_by_press
    _closed_by_press = None


def place(centre, card_width, monitor_width, gap=GAP):
    """Left edge of a card of CARD_WIDTH centred on CENTRE (or flush right
    when CENTRE is None), kept GAP away from the monitor's edges."""
    if centre is None:
        x = monitor_width - card_width - gap
    else:
        x = int(round(centre - card_width / 2.0))
    x = min(x, monitor_width - card_width - gap)
    return max(gap, x)


def slide_x(monitor_width, card_width, level, slide=True, gap=GAP):
    """Left edge of a card that slides in from the right: flush right (GAP
    from the edge) when LEVEL is 1, just off the screen at 0."""
    x = monitor_width - card_width - gap
    if slide:
        x += int(round((1.0 - min(1.0, max(0.0, level))) * (card_width + gap)))
    return x


def drag_level(distance, card_width, gap=GAP):
    """How far (0..1) a card dragged in by DISTANCE px is out."""
    return min(1.0, max(0.0, float(distance) / max(1.0, card_width + gap)))


def drag_opens(level, speed):
    """A dragged card that the finger let go opens the rest of the way (True)
    or goes back: a quick flick decides by its direction, else how far."""
    if speed >= FLICK:
        return True
    if speed <= -FLICK:
        return False
    return level >= DRAG_OPEN


def ease_out(t):
    t = min(1.0, max(0.0, t))
    return 1.0 - (1.0 - t) * (1.0 - t)


def layer_window(monitor=None, keyboard=False):
    """A see-through layer surface over a whole monitor (above the bar)."""
    win = Gtk.Window()
    win.set_decorated(False)
    win.get_style_context().add_class("kite-popup-window")
    visual = win.get_screen().get_rgba_visual()
    if visual is not None:
        win.set_visual(visual)
    GtkLayerShell.init_for_window(win)
    GtkLayerShell.set_namespace(win, NAMESPACE)
    GtkLayerShell.set_layer(win, GtkLayerShell.Layer.TOP)
    for edge in (GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT,
                 GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM):
        GtkLayerShell.set_anchor(win, edge, True)
    GtkLayerShell.set_exclusive_zone(win, 0)
    if monitor is not None:
        GtkLayerShell.set_monitor(win, monitor)
    mode = GtkLayerShell.KeyboardMode.EXCLUSIVE if keyboard else GtkLayerShell.KeyboardMode.NONE
    GtkLayerShell.set_keyboard_mode(win, mode)
    win.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
    return win


def toasts(show):
    """Notification pop-ups (kiteshell.notify's cards) step aside while one
    of these cards is open: none shows over it (a new one waits unseen, the
    open list has it already) and their time stops, so they come back
    afterwards with the time they had left."""
    try:
        from . import notify
        server = notify.server()
    except Exception:
        return
    if server is None:
        return
    try:
        server.suppress(not show)
    except Exception as e:
        print("kiteshell.popup: notification pop-ups: %s" % e)


def set_tip(button, text):
    """A bar button's tooltip, kept aside while its card is open."""
    from .tips import wrap
    text = wrap(text)
    if button.get_style_context().has_class("open"):
        button.kite_tip = text
    else:
        button.set_tooltip_text(text)


class Popup:
    name = "popup"
    slide_from = None       # "right": slides in from the screen's right edge
    fill_height = False     # the card is as tall as the room above the bar

    def mark_anchor(self, anchor):
        """The button that opened the card shows its hover pill while the
        card is open."""
        old = getattr(self, "anchor", None)
        if old is not None and old is not anchor:
            old.get_style_context().remove_class("open")
            set_tip(old, getattr(old, "kite_tip", None))
        self.anchor = anchor
        if anchor is not None and not anchor.get_style_context().has_class("open"):
            # No tooltip over its own open card (A1-14): kept aside, back
            # when the card closes.
            anchor.kite_tip = anchor.get_tooltip_text()
            anchor.get_style_context().add_class("open")
            anchor.set_tooltip_text(None)
            anchor.trigger_tooltip_query()

    def __init__(self, app):
        self.app = app
        self.window = None
        self.card = None
        self.catchers = []
        self.is_open = False
        self.tick = 0
        self.anim = None            # (start time, duration, from, to)
        self.level = 0.0            # 0 hidden .. 1 shown
        self.room = 600             # height a card may fill, set on opening
        self.slide = SLIDE          # px it travels (0 with Reduce motion), set on opening
        self.below = 0              # px kept free under it (the bar's, with auto-hide)
        self.overlay = None         # slide_from: the Gtk.Overlay the card lies in
        self.card_rect = (0, 0, 0, 0)   # slide_from: where place_card put it (window px)
        self.dragging = False       # a finger is sliding it (drag_*)

    # ---- for the pop-up itself ----
    def build(self):
        raise NotImplementedError

    def shown(self):
        pass

    def hidden(self):
        pass

    # ---- opening and closing ----
    def toggle(self, anchor=None):
        if self.is_open:
            self.close()
        elif _closed_by_press is self:
            pass                     # this very click closed it
        else:
            self.open(anchor)

    def open(self, anchor=None, dragging=False):
        global _current
        if self.is_open:
            return
        if _current is not None and _current is not self:
            _current.close(animate=False)
        for hook in list(opened_hooks):
            try:
                hook(self)
            except Exception as e:
                print("kiteshell.popup: %s" % e)
        display = Gdk.Display.get_default()
        monitor = None
        centre = None
        if anchor is not None and anchor.get_window() is not None:
            monitor = display.get_monitor_at_window(anchor.get_window())
            top = anchor.get_toplevel()
            spot = anchor.translate_coordinates(top, 0, 0)
            if spot is not None:
                centre = spot[0] + anchor.get_allocated_width() / 2.0
        if monitor is None:
            from . import screens
            monitor = screens.main_monitor()
        if self.window is None:
            self.make_window()
        if monitor is not None:
            GtkLayerShell.set_monitor(self.window, monitor)
            width = monitor.get_geometry().width
            # above the bar (GTK on Wayland gives the whole monitor as the work area)
            self.room = monitor.get_workarea().height
            if self.room >= monitor.get_geometry().height:
                self.room -= BAR
        else:
            width = self.window.get_screen().get_width()
            self.room = self.window.get_screen().get_height() - BAR
        from . import autohide, motion
        self.slide = motion.slide(SLIDE)
        self.below = autohide.room()
        # what a card may fill: the room above the bar, less the gaps
        self.room = max(200, self.room - 2 * GAP)
        self.card.show_all()
        self.is_open = True
        _current = self
        self.mark_anchor(anchor)
        toasts(False)
        try:
            self.shown()
        except Exception as e:
            print("kiteshell.%s: %s" % (self.name, e))
        if self.overlay is None:
            # The preferred width counts the margins: measure without the old one.
            self.card.set_margin_start(0)
            card_width = max(self.card.get_preferred_width()[1], 1)
            self.card.set_margin_start(place(centre, card_width, width))
        self.level = 0.0
        self.apply_level()
        self.window.show()
        self.window.present()
        self.cover_other_monitors(display, monitor)
        if not dragging:
            self.animate(1.0, OPEN_MS)

    def close(self, animate=True):
        global _current
        if not self.is_open:
            return
        self.is_open = False
        self.dragging = False
        if _current is self:
            _current = None
        for win in self.catchers:
            win.destroy()
        self.catchers = []
        self.mark_anchor(None)
        if _current is None:
            toasts(True)
        try:
            self.hidden()
        except Exception as e:
            print("kiteshell.%s: %s" % (self.name, e))
        for hook in list(closed_hooks):
            try:
                hook(self)
            except Exception as e:
                print("kiteshell.popup: %s" % e)
        if animate and self.window is not None and self.window.get_mapped():
            self.animate(0.0, CLOSE_MS)
        else:
            self.stop_animation()
            self.level = 0.0
            if self.window is not None:
                self.window.hide()

    # ---- the surfaces ----
    def make_window(self):
        self.window = layer_window(keyboard=True)
        self.window.connect("key-press-event", self.on_key)
        self.window.connect("button-press-event", self.on_press)
        self.window.connect("delete-event", lambda *_a: True)
        self.card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.card.get_style_context().add_class("kite-popup-card")
        self.card.get_style_context().add_class("kite-" + self.name)
        content = self.build()
        if content is not None:
            self.card.pack_start(content, True, True, 0)
        if self.slide_from == "right":
            # Placed by hand (place_card): it may lie partly off the screen.
            self.overlay = Gtk.Overlay()
            self.overlay.add(Gtk.Box())
            self.overlay.add_overlay(self.card)
            self.overlay.connect("get-child-position", self.place_card)
            self.overlay.show_all()
            self.window.add(self.overlay)
            return
        holder = Gtk.Box()
        self.card.set_halign(Gtk.Align.START)
        self.card.set_valign(Gtk.Align.END)
        self.card.set_margin_bottom(GAP)
        holder.pack_start(self.card, True, True, 0)
        holder.show()
        self.window.add(holder)

    def place_card(self, overlay, widget, rect):
        """Where a sliding card lies (Gtk.Overlay's get-child-position)."""
        if widget is not self.card:
            return False
        width, height = overlay.get_allocated_width(), overlay.get_allocated_height()
        w = max(1, min(self.card.get_preferred_width()[1], width - 2 * GAP))
        room = max(1, height - 2 * GAP - self.below)
        if self.fill_height:
            h = room
        else:
            h = max(1, min(self.card.get_preferred_height_for_width(w)[1], room))
        x = slide_x(width, w, self.level, self.slide > 0)
        y = height - GAP - self.below - h
        rect.x, rect.y, rect.width, rect.height = x, y, w, h
        self.card_rect = (x, y, w, h)
        return True

    def cover_other_monitors(self, display, mine):
        for i in range(display.get_n_monitors()):
            monitor = display.get_monitor(i)
            if monitor is None or monitor == mine:
                continue
            win = layer_window(monitor)
            win.connect("button-press-event", lambda *_a: self.close() or True)
            win.show()
            self.catchers.append(win)

    def on_key(self, _window, event):
        if event.keyval == Gdk.KEY_Escape:
            self.close()
            return True
        return False

    def on_press(self, _window, event):
        """A press nobody in the card took: outside the card it closes."""
        if not self.is_open:
            return True
        if self.overlay is not None:
            x, y, w, h = self.card_rect
        else:
            area = self.card.get_allocation()
            x, y, w, h = area.x, area.y, area.width, area.height
        inside = (x <= event.x_root < x + w and y <= event.y_root < y + h)
        if not inside:
            self.close()
        return True

    # ---- the fade and slide ----
    def apply_level(self):
        if self.overlay is not None:
            # Slides fully drawn; with Reduce motion (no slide) it fades.
            self.card.set_opacity(1.0 if self.slide > 0 else self.level)
            self.overlay.queue_allocate()
            return
        self.card.set_opacity(self.level)
        self.card.set_margin_bottom(GAP + self.below - self.slide + int(round(self.slide * self.level)))

    # ---- following a finger (slide_from only) ----
    def card_width(self):
        w = self.card_rect[2]
        if w <= 1 and self.card is not None:
            w = self.card.get_preferred_width()[1]
        return max(1, w)

    def drag_begin(self, distance=0):
        """A finger swiped in from the edge: open it under the finger."""
        if self.slide_from != "right":
            self.open(self.default_anchor())
            return
        if self.is_open and not self.dragging:
            return                          # already out: a swipe changes nothing
        if not self.is_open:
            self.open(self.default_anchor(), dragging=True)
        self.stop_animation()
        self.dragging = True
        self.drag_to(distance)

    def drag_to(self, distance):
        if not self.dragging or not self.is_open:
            return
        level = drag_level(distance, self.card_width())
        if self.slide <= 0:
            level = 1.0 if level > 0 else 0.0     # Reduce motion: no following, it is just there
        self.level = level
        self.apply_level()

    def drag_end(self, distance, speed=0.0):
        if not self.dragging or not self.is_open:
            return
        self.dragging = False
        level = drag_level(distance, self.card_width()) if distance > 0 else 0.0
        if drag_opens(level, speed):
            self.animate(1.0, max(40, int(OPEN_MS * (1.0 - self.level))))
        else:
            self.close()

    def default_anchor(self):
        """The button a drag-opened card belongs to (None: no button)."""
        return None

    def animate(self, target, duration):
        self.stop_animation()
        if not Gtk.Settings.get_default().get_property("gtk-enable-animations"):
            self.finish(target)
            return
        self.anim = (None, duration * 1000.0, self.level, target)
        self.tick = self.window.add_tick_callback(self.on_tick)

    def stop_animation(self):
        if self.tick and self.window is not None:
            self.window.remove_tick_callback(self.tick)
        self.tick = 0
        self.anim = None

    def finish(self, target):
        self.level = target
        self.apply_level()
        if target <= 0.0 and not self.is_open:
            self.window.hide()

    def on_tick(self, _widget, clock):
        start, duration, begin, target = self.anim
        now = clock.get_frame_time()
        if start is None:
            start = now
            self.anim = (start, duration, begin, target)
        t = ease_out((now - start) / duration)
        self.level = begin + (target - begin) * t
        if t >= 1.0:
            self.tick = 0
            self.anim = None
            self.finish(target)
            return False
        self.apply_level()
        return True
