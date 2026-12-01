"""The look the lock screen and the login screen share (GTK 3).

  Screen    one monitor's worth: the softened picture, a large clock
            ("clock" stage) or a frosted card with a small clock above it
            ("card" stage), and the corners (battery, buttons with their words)
  Card      picture in a circle, name, a rounded box, messages
  Avatar    a picture in a circle, or a drawn figure when there is none

Nothing here moves by itself: the stage change is one short cross-fade, and
the clock's text is set by whoever owns the Screen (once a minute).
"""
import math
import os
import sys

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gtk, Pango  # noqa: E402

from . import clock, wallpaper  # noqa: E402

CSS = os.environ.get("KITE_LOCK_CSS", "/usr/share/kite/shell/lock.css")
FADE = 150                      # ms, the one animation
PLAIN = (0.106, 0.165, 0.227)   # the compositor's background colour, when there is no picture


def load_css(*extra):
    """Load lock.css, then any further style sheets (the login screen's
    accent colour) over it."""
    screen = Gdk.Screen.get_default()
    for step, path in enumerate((CSS,) + extra):
        if not path:
            continue
        provider = Gtk.CssProvider()
        try:
            provider.load_from_path(path)
        except Exception as e:      # a broken style sheet must not stop a lock screen
            print("kitelock: %s: %s" % (path, e))
            continue
        Gtk.StyleContext.add_provider_for_screen(screen, provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + step)


def add_class(widget, *names):
    for name in names:
        widget.get_style_context().add_class(name)
    return widget


def corner_button(icon, label, callback):
    """A corner button: one symbolic icon and its word ("Sleep"). The word is
    on the button, not in a tooltip: a lock surface cannot show tooltips at
    all (it has no parent window for a pop-up), and a word is clearer than a
    picture alone. It takes the keyboard (Tab) and shows the focus ring."""
    button = Gtk.Button()
    box = Gtk.Box(spacing=8)
    box.pack_start(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON), False, False, 0)
    box.pack_start(Gtk.Label(label=label), False, False, 0)
    button.add(box)
    button.get_accessible().set_name(label)
    button.set_focus_on_click(False)
    button.connect("clicked", lambda _b: callback())
    return add_class(button, "kl-pill")


class Backdrop(Gtk.DrawingArea):
    """The softened picture, filling the widget. The soft copy is made once
    per size; `on_light(bool)` is told whether the picture is a light one."""

    def __init__(self, path, on_light=None):
        super().__init__()
        self.path = path
        self.on_light = on_light
        self.picture = None
        self.size = None
        self.connect("draw", self.draw)

    def prepare(self, width, height):
        if self.size == (width, height) or width < 2 or height < 2:
            return
        self.size = (width, height)
        self.picture = wallpaper.soften(self.path, width, height) if self.path else None
        if self.on_light:
            self.on_light(wallpaper.lightness(self.picture) > 0.62 if self.picture else False)

    def draw(self, _widget, cr):
        width, height = self.get_allocated_width(), self.get_allocated_height()
        self.prepare(width, height)
        if self.picture is not None:
            Gdk.cairo_set_source_pixbuf(cr, self.picture, 0, 0)
        else:
            cr.set_source_rgb(*PLAIN)
        cr.paint()
        return False


class _OwnAvatar(Gtk.DrawingArea):
    """A picture in a circle; a drawn figure on a tinted circle without one.
    Only used when the shared one (kiteui.Avatar) cannot be loaded: a lock
    screen must come up whatever else is missing."""

    def __init__(self, size):
        super().__init__()
        self.size = size
        self.pixbuf = None
        self.set_size_request(size, size)
        self.set_halign(Gtk.Align.CENTER)
        self.connect("draw", self.draw)

    def set_file(self, path):
        self.pixbuf = None
        if path:
            try:
                px = self.size * max(1, self.get_scale_factor())
                image = GdkPixbuf.Pixbuf.new_from_file(path)
                w, h, x, y = wallpaper.cover(image.get_width(), image.get_height(), px, px)
                image = image.scale_simple(w, h, GdkPixbuf.InterpType.BILINEAR)
                self.pixbuf = image.new_subpixbuf(x, y, px, px)
            except Exception:       # not a picture: the drawn figure
                self.pixbuf = None
        self.queue_draw()

    def draw(self, _widget, cr):
        size, r = self.size, self.size / 2.0
        cr.arc(r, r, r, 0, 2 * math.pi)
        cr.clip()
        if self.pixbuf is not None:
            scale = size / float(self.pixbuf.get_width())
            cr.scale(scale, scale)
            Gdk.cairo_set_source_pixbuf(cr, self.pixbuf, 0, 0)
            cr.paint()
            return False
        found, accent = self.get_style_context().lookup_color("theme_selected_bg_color")
        red, green, blue = (accent.red, accent.green, accent.blue) if found else (0.1, 0.45, 0.91)
        cr.set_source_rgb(0.86 + 0.14 * red, 0.86 + 0.14 * green, 0.86 + 0.14 * blue)
        cr.paint()
        cr.set_source_rgb(red, green, blue)
        cr.arc(r, size * 0.40, size * 0.17, 0, 2 * math.pi)      # head
        cr.fill()
        cr.arc(r, size * 1.02, size * 0.36, 0, 2 * math.pi)      # shoulders
        cr.fill()
        return False


def _shared_avatar():
    """KiteOS's one account picture (kiteui.Avatar, A1-12): the same default
    picture on the login screen, the lock screen, Start and Settings."""
    lib = os.environ.get("KITE_UI_LIB", "/usr/lib/kite/ui")
    try:
        if os.path.isdir(lib) and lib not in sys.path:
            sys.path.append(lib)
        import kiteui
        return kiteui.Avatar
    except Exception as e:                  # never stop a lock screen over a picture
        print("kitelock: the shared avatar is missing (%s); using its own" % e)
        return None


Avatar = _shared_avatar() or _OwnAvatar


class Card(Gtk.Box):
    """The frosted card: who, a box to type in, and what there is to say.

    on_submit(text) is called for Enter or the arrow button with what was
    typed (never for an empty box), and with None for the plain button that
    replaces the box when nothing has to be typed (offer())."""

    def __init__(self, on_submit, prompts=False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        add_class(self, "kl-card")
        self.on_submit = on_submit
        self.busy = False
        self.prompts = prompts

        self.avatar = Avatar(96)
        self.pack_start(self.avatar, False, False, 0)
        self.name = add_class(Gtk.Label(), "kl-name")
        self.name.set_ellipsize(Pango.EllipsizeMode.END)
        self.name.set_max_width_chars(24)
        self.pack_start(self.name, False, False, 0)

        # Room for the login screen's list of people.
        self.extra = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.pack_start(self.extra, False, False, 0)

        # The box, with what it asks for above it when that is not the
        # password (the login screen: "User name", a code). GTK 3 hides a
        # box's placeholder while the box has the keyboard, which it always
        # has here. The line is kept (empty) on the login screen so the card
        # does not move when a second step comes; the lock screen only ever
        # asks for a password.
        field = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, halign=Gtk.Align.CENTER)
        self.prompt = add_class(Gtk.Label(xalign=0), "kl-prompt")
        self.prompt.set_no_show_all(not prompts)
        field.pack_start(self.prompt, False, False, 0)

        self.row = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER)
        self.entry = add_class(Gtk.Entry(), "kl-entry")
        self.entry.set_visibility(False)
        self.entry.set_input_purpose(Gtk.InputPurpose.PASSWORD)
        self.entry.set_property("caps-lock-warning", False)     # the card has its own hint
        self.entry.set_placeholder_text("Password")
        self.entry.set_width_chars(22)
        self.entry.get_accessible().set_name("Password")
        self.entry.connect("activate", lambda _e: self.submit())
        self.go = add_class(Gtk.Button(), "kl-go")
        self.go.add(Gtk.Image.new_from_icon_name("go-next-symbolic", Gtk.IconSize.BUTTON))
        self.go.get_accessible().set_name("Unlock")
        self.go.set_can_focus(False)
        self.go.connect("clicked", lambda _b: self.submit())
        self.row.pack_start(self.entry, False, False, 0)
        self.row.pack_start(self.go, False, False, 0)
        add_class(self.row, "kl-row")
        field.pack_start(self.row, False, False, 0)

        # The plain button that takes the box's place (offer()): as tall as
        # the box (lock.css), so the card does not move when one replaces
        # the other.
        self.plain = add_class(Gtk.Button(label="Sign in"), "kl-pill", "accent")
        self.plain.set_halign(Gtk.Align.CENTER)
        self.plain.set_no_show_all(True)
        self.plain.connect("clicked", lambda _b: (not self.busy) and self.on_submit(None))
        field.pack_start(self.plain, False, False, 0)
        self.pack_start(field, False, False, 0)

        # Under the box: one line for a message or a finger or a face, then
        # the Caps Lock line. Their room is kept whether or not anything is
        # shown (the picture's height or two lines of text, whichever is
        # taller, then one line), so the card never changes size or moves
        # when a message, the reader or the Caps Lock hint comes and goes.
        status = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        add_class(status, "kl-status")
        self.message = add_class(Gtk.Label(), "kl-message")
        self.message.set_line_wrap(True)
        self.message.set_max_width_chars(34)
        self.message.set_justify(Gtk.Justification.CENTER)
        self.caps = add_class(Gtk.Label(), "kl-caps")
        # A finger or a face (kitelock/signin.py): its picture in a small
        # button beside two lines, what is happening ("Touch the fingerprint
        # reader") and a hint under it ("or type your password"; after a
        # miss "Try again", a link that starts another attempt, as clicking
        # the picture does). While the reader or the camera looks, the
        # picture breathes. No tooltips: a lock surface cannot show them.
        # Hidden on computers where nothing is switched on.
        self.line = Gtk.Box(spacing=10, halign=Gtk.Align.CENTER)
        self.signin = add_class(Gtk.Button(), "kl-signin")
        self.signin_icon = Gtk.Image()
        self.signin.add(self.signin_icon)
        self.signin.set_can_focus(False)
        self.signin.set_valign(Gtk.Align.CENTER)
        self.signin.set_no_show_all(True)
        self.signin.connect("clicked", lambda _b: self.retry())
        self.signin_state = None
        self.on_retry = None
        self.signin_icon.show()
        words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        self.hint = add_class(Gtk.Label(xalign=0), "kl-signin-hint")
        self.hint.set_no_show_all(True)
        self.hint.connect("activate-link", lambda _l, _uri: self.retry() or True)
        words.pack_start(self.message, False, False, 0)
        words.pack_start(self.hint, False, False, 0)
        self.line.pack_start(self.signin, False, False, 0)
        self.line.pack_start(words, False, False, 0)
        status.pack_start(self.line, False, False, 0)
        status.pack_start(self.caps, False, False, 0)
        self.pack_start(status, False, False, 0)
        self.message.connect("style-updated", lambda _w: self.keep_room())
        self.keep_room()

    def keep_room(self):
        """The message line's height: two lines of the message's text (the
        size follows the text size setting), at least the picture's 34 px."""
        layout = self.message.create_pango_layout("Ag\nAg")
        height = layout.get_pixel_size()[1]
        self.line.set_size_request(-1, max(34, height))

    def take_typing(self, window, event):
        """A letter typed while Tab has put the keyboard on a person, a
        button or the link goes into the box, as on Windows' sign-in
        screen: the box takes the keyboard and GTK hands it the key."""
        char = Gdk.keyval_to_unicode(event.keyval)
        if char <= 32 or char == 127 or event.state & (Gdk.ModifierType.CONTROL_MASK |
                                                        Gdk.ModifierType.MOD1_MASK):
            return
        if self.busy or not self.row.get_visible() or window.get_focus() is self.entry:
            return
        self.focus()

    def retry(self):
        if self.on_retry and self.signin_state == "failed" and not self.busy:
            self.on_retry()
            self.focus()            # the box keeps the keyboard (also after Tab, Enter on the link)

    def submit(self):
        text = self.entry.get_text()
        if self.busy or not text:
            return
        self.on_submit(text)

    def set_person(self, name, picture):
        self.name.set_text(name)
        self.avatar.set_file(picture)

    def ask(self, hint="Password", secret=True):
        """Show the box, empty, for typing `hint`."""
        self.plain.hide()
        self.row.show()
        self.entry.set_text("")
        self.entry.set_visibility(not secret)
        self.entry.set_placeholder_text(hint)
        self.entry.get_accessible().set_name(hint)
        self.prompt.set_text("" if hint == "Password" else hint)
        self.set_busy(False)

    def offer(self, label):
        """Nothing to type: one button in place of the box."""
        self.prompt.set_text("")
        self.row.hide()
        self.plain.set_label(label)
        self.plain.show()
        self.set_busy(False)
        self.plain.grab_focus()

    def say(self, text="", error=False):
        self.message.set_text(text or "")
        context = self.message.get_style_context()
        if error:
            context.add_class("error")
        else:
            context.remove_class("error")

    def set_signin(self, icon=None, state=None, text="", hint=""):
        """The finger-or-face line: state "waiting" (the picture breathes),
        "failed" (the picture is a button that tries again, and the hint's
        "Try again" a link that does the same) or None (gone). `hint` is
        the small line under `text`, Pango markup (signin.hint_markup)."""
        context = self.signin.get_style_context()
        for name in ("waiting", "failed"):
            context.remove_class(name)
        self.signin_state = state
        if state is None or not icon:
            self.signin.hide()
            self.hint.set_text("")
            self.hint.hide()
            self.message.set_xalign(0.5)
            self.message.set_justify(Gtk.Justification.CENTER)
            if text is not None:
                self.say(text)
            return
        self.signin_icon.set_from_icon_name(icon, Gtk.IconSize.LARGE_TOOLBAR)
        context.add_class(state)
        self.signin.get_accessible().set_name(text)
        self.signin.show()
        self.message.set_xalign(0)
        self.message.set_justify(Gtk.Justification.LEFT)
        self.hint.set_markup(hint or "")
        self.hint.set_visible(bool(hint))
        self.say(text)

    def set_caps(self, on):
        self.caps.set_text("Caps Lock is on" if on else "")

    def set_busy(self, busy):
        """While a password is being checked nothing can be typed or sent."""
        self.busy = busy
        for widget in (self.entry, self.go, self.plain):
            widget.set_sensitive(not busy)
        if not busy:
            self.focus()

    def clear(self):
        self.entry.set_text("")

    def focus(self):
        if self.row.get_visible():
            self.entry.grab_focus_without_selecting()


class Screen(Gtk.Overlay):
    """What one monitor shows. `stage` is "clock" or "card"."""

    def __init__(self, picture, on_submit, start="clock", hint="", twelve_hour=False, prompts=False):
        super().__init__()
        add_class(self, "kl-screen", "on-dark")
        self.twelve_hour = twelve_hour
        self.stage = start
        self.add(Backdrop(picture, self.set_light))

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(FADE)

        # The clock stage: time and date, large, a little above the middle.
        big = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, halign=Gtk.Align.CENTER,
                      valign=Gtk.Align.CENTER)
        add_class(big, "kl-clock")
        self.time = add_class(Gtk.Label(), "kl-time")
        self.date = add_class(Gtk.Label(), "kl-date")
        big.pack_start(self.time, False, False, 0)
        big.pack_start(self.date, False, False, 0)
        if hint:
            big.pack_start(add_class(Gtk.Label(label=hint), "kl-hint"), False, False, 0)
        self.stack.add_named(big, "clock")

        # The card stage: a small clock, then the card.
        middle = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, halign=Gtk.Align.CENTER,
                         valign=Gtk.Align.CENTER)
        self.small = add_class(Gtk.Label(), "kl-small-clock")
        middle.pack_start(self.small, False, False, 0)
        self.card = Card(on_submit, prompts)
        middle.pack_start(self.card, False, False, 0)
        self.stack.add_named(middle, "card")
        self.add_overlay(self.stack)

        # The corners, shown with the card: bottom right (battery, round
        # buttons) and bottom left (the login screen's session chooser).
        self.right = Gtk.Box(spacing=8, halign=Gtk.Align.END, valign=Gtk.Align.END)
        self.left = Gtk.Box(spacing=8, halign=Gtk.Align.START, valign=Gtk.Align.END)
        self.battery = add_class(Gtk.Box(spacing=6), "kl-chip")
        self.battery_icon = Gtk.Image()
        self.battery_label = Gtk.Label()
        self.battery.pack_start(self.battery_icon, False, False, 0)
        self.battery.pack_start(self.battery_label, False, False, 0)
        self.battery.set_no_show_all(True)
        self.right.pack_start(self.battery, False, False, 0)
        self.corners = []
        for box in (self.left, self.right):
            add_class(box, "kl-corner")
            revealer = Gtk.Revealer(halign=box.get_halign(), valign=Gtk.Align.END)
            revealer.set_transition_type(Gtk.RevealerTransitionType.CROSSFADE)
            revealer.set_transition_duration(FADE)
            revealer.add(box)
            self.add_overlay(revealer)
            self.corners.append(revealer)

        self.tick()
        self.connect("map", lambda _w: self.show_stage(self.stage, animate=False))

    def set_light(self, light):
        """Dark text on a light picture, white text on a dark one."""
        context = self.get_style_context()
        context.remove_class("on-dark" if light else "on-light")
        context.add_class("on-light" if light else "on-dark")

    def tick(self, now=None):
        """Set the clock's text (the owner calls this once a minute)."""
        time_text = clock.time_text(now, self.twelve_hour)
        date_text = clock.date_text(now)
        self.time.set_text(time_text)
        self.date.set_text(date_text)
        self.small.set_text("%s  ·  %s" % (time_text, date_text))

    def show_stage(self, stage, animate=True):
        self.stage = stage
        kind = Gtk.StackTransitionType.CROSSFADE if animate else Gtk.StackTransitionType.NONE
        self.stack.set_visible_child_full(stage, kind)
        for revealer in self.corners:
            revealer.set_reveal_child(stage == "card")
        if stage == "card":
            self.card.focus()

    def set_battery(self, state):
        """state: (percent, charging, icon name), or None for no battery."""
        if state is None:
            self.battery.hide()
            return
        percent, charging, icon = state
        self.battery_icon.set_from_icon_name(icon, Gtk.IconSize.BUTTON)
        self.battery_icon.show()
        self.battery_label.set_text("%d %%" % percent)
        self.battery_label.show()
        self.battery.get_accessible().set_name("Battery %d %%%s" % (percent, ", charging" if charging else ""))
        self.battery.show()

    def add_corner_button(self, icon, label, callback, left=False):
        button = corner_button(icon, label, callback)
        (self.left if left else self.right).pack_start(button, False, False, 0)
        button.show_all()
        return button
