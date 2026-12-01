"""Settings > Your account: your picture, your password and the login
screen background.

Carried over from kite-login-settings. Your picture (one of KiteOS's, or
your own) is cropped to a square, saved as ~/.face and handed to
AccountsService (SetIconFile, allowed for your own account without a
password); AccountsService keeps the copy the login and lock screens show,
because the login screen cannot read your home folder. The login background
is set by kite-login-theme through pkexec (one of KiteOS's three pictures, or
your own); the lock screen shows the desktop wallpaper. Without a picture,
KiteOS's one default picture is shown (kiteui.Avatar), as on the login and
lock screens and in Start (A1-12).

The password is changed through passwd (password.py), so the system's own
password rules apply; the current one is asked for first, as Windows does.
"""
import os

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, Gio, GLib, Gtk  # noqa: E402

import kiteui  # noqa: E402

from .. import password, util, widgets  # noqa: E402
from ..page import BasePage  # noqa: E402

CHOICES = (("frosted", "Frosted"), ("aurora", "Aurora"), ("dusk", "Dusk"))
AVATAR = 96
THUMB = (152, 86)


def avatars_dir():
    return os.environ.get("KITE_AVATARS", "/usr/share/kite/avatars")


def backgrounds_dir():
    return os.environ.get("KITE_BACKGROUNDS", "/usr/share/backgrounds/kite")


def login_theme():
    return os.environ.get("KITE_LOGIN_THEME", "/usr/bin/kite-login-theme")


def face_path():
    return os.path.expanduser("~/.face")


def accounts_user():
    """A proxy for this account in AccountsService, or None. Blocking: call
    it off the main loop."""
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        path = bus.call_sync("org.freedesktop.Accounts", "/org/freedesktop/Accounts",
                             "org.freedesktop.Accounts", "FindUserById", GLib.Variant("(x)", (os.getuid(),)),
                             GLib.VariantType("(o)"), Gio.DBusCallFlags.NONE, 5000, None).unpack()[0]
        return Gio.DBusProxy.new_sync(bus, Gio.DBusProxyFlags.NONE, None, "org.freedesktop.Accounts", path,
                                      "org.freedesktop.Accounts.User", None)
    except GLib.Error:
        return None


def set_icon_file(path):
    """Tell AccountsService which picture is ours; raises when it cannot."""
    user = accounts_user()
    if user is None:
        raise RuntimeError("AccountsService is not running, so the login screen cannot show your picture")
    try:
        user.call_sync("SetIconFile", GLib.Variant("(s)", (path,)), Gio.DBusCallFlags.NONE, 10000, None)
    except GLib.Error as e:
        raise RuntimeError(e.message.split(":", 1)[-1].strip())


def current_icon():
    """The picture file now in use, or None."""
    user = accounts_user()
    if user is not None:
        value = user.get_cached_property("IconFile")
        if value is not None and value.unpack() and os.path.isfile(value.unpack()):
            return value.unpack()
    return face_path() if os.path.isfile(face_path()) else None


def current_background():
    """What kite-login-theme says the login screen shows now ("" if unknown)."""
    rc, out = util.run([login_theme()], timeout=10)
    return out.splitlines()[0].split(": ", 1)[-1] if rc == 0 and out else ""


def make_face(path):
    """Crop any picture (SVG too) to a 256 px square and save it as ~/.face."""
    if path.endswith(".svg"):
        source = GdkPixbuf.Pixbuf.new_from_file_at_size(path, 256, 256)
    else:
        source = GdkPixbuf.Pixbuf.new_from_file(path)
    face = widgets.square(source, 256)
    face.savev(face_path() + ".tmp", "png", [], [])
    os.replace(face_path() + ".tmp", face_path())
    os.chmod(face_path(), 0o644)


class Page(BasePage):
    id = "users"
    title = "Your account"
    icon = "avatar-default-symbolic"
    keywords = ("user", "picture", "avatar", "photo", "login", "sign in", "lock screen", "face", "name",
                "background", "account", "password")
    rows = (("picture", "Your picture", "avatar photo face"),
            ("password", "Password", "change password passwd secret"),
            ("login-background", "Login screen background", "sign in wallpaper"))

    def build(self):
        self.busy = False
        name = GLib.get_real_name()
        name = name if name and name != "Unknown" else GLib.get_user_name()
        self.name = name
        self.avatar = kiteui.Avatar(AVATAR)
        self.choose = kiteui.pill_button("Choose a picture…", icon="folder-pictures-symbolic")
        self.choose.connect("clicked", self.on_choose_picture)
        self.remove = kiteui.pill_button("Remove", flat=True)
        self.remove.connect("clicked", self.on_remove_picture)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        text.set_valign(Gtk.Align.CENTER)
        text.pack_start(kiteui.label(name, "kite-big-value"), False, False, 0)
        text.pack_start(kiteui.label("Shown on the login screen and the lock screen.", "kite-muted"), False, False, 0)
        text.pack_start(widgets.buttons(self.choose, self.remove), False, False, 4)
        head = Gtk.Box(spacing=20)
        head.pack_start(self.avatar, False, False, 0)
        head.pack_start(text, True, True, 0)

        self.avatars = Gtk.FlowBox()
        kiteui.add_class(self.avatars, "kite-pictures", "round")
        self.avatars.set_selection_mode(Gtk.SelectionMode.NONE)
        self.avatars.set_activate_on_single_click(True)
        self.avatars.set_homogeneous(True)
        self.avatars.set_min_children_per_line(4)
        self.avatars.set_max_children_per_line(8)
        self.avatars.connect("child-activated", lambda _f, child: self.set_face(child.path))
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.pack_start(head, False, False, 0)
        box.pack_start(self.avatars, False, False, 0)
        self.picture_card = self.anchor("picture", kiteui.card_box(box, padding=16))

        self.flow = Gtk.FlowBox()
        kiteui.add_class(self.flow, "kite-pictures")
        self.flow.set_selection_mode(Gtk.SelectionMode.NONE)
        self.flow.set_activate_on_single_click(True)
        self.flow.set_homogeneous(True)
        self.flow.set_min_children_per_line(2)
        self.flow.set_max_children_per_line(4)
        self.flow.set_column_spacing(4)
        self.flow.set_row_spacing(4)
        # three pictures in a four-wide line: at their own size from the left,
        # not stretched, so the chosen one's frame hugs its picture
        self.flow.set_halign(Gtk.Align.START)
        self.flow.connect("child-activated", self.on_background)
        self.backgrounds = {}
        own = kiteui.pill_button("Choose a picture…", icon="folder-pictures-symbolic")
        own.connect("clicked", self.on_choose_background)
        own.set_halign(Gtk.Align.START)
        own.set_margin_start(14)
        own.set_margin_bottom(14)
        self.own_note = kiteui.label("", "kite-muted")
        self.own_note.set_margin_start(14)
        self.own_note.set_margin_bottom(10)
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        inner.pack_start(self.flow, False, False, 0)
        inner.pack_start(self.own_note, False, False, 0)
        inner.pack_start(own, False, False, 0)
        kiteui.add_class(inner, "kite-card")
        self.anchor("login-background", inner)
        self.login_section = widgets.section("Login screen background", inner)
        self.login_note = widgets.note("Changing it asks for your password. The lock screen shows your "
                                       "desktop wallpaper.")
        widgets.show(self.login_section, False)
        widgets.show(self.login_note, False)
        self.status = widgets.note("")
        self.status.set_no_show_all(True)
        self.loaded = False
        change = kiteui.pill_button("Change")
        change.connect("clicked", self.on_change_password)
        password_card = kiteui.Card()
        password_card.add_row(self.row("password", "Asked for when you sign in, unlock the screen or change "
                                       "the computer's settings", change, icon="dialog-password-symbolic",
                                       title="Your password"))
        return widgets.column(widgets.section("Your picture", self.picture_card), self.status,
                              widgets.section("Password", password_card),
                              self.login_section, self.login_note)

    # ------------------------------------------------------------ life cycle --
    def shown(self):
        self.later(self.gather, self.fill)

    def gather(self):
        pictures, backgrounds = [], []
        if not self.loaded:
            try:
                names = sorted(f for f in os.listdir(avatars_dir()) if f.endswith((".svg", ".png")))
            except OSError:
                names = []
            for name in names:
                path = os.path.join(avatars_dir(), name)
                try:
                    pictures.append((path, name, GdkPixbuf.Pixbuf.new_from_file_at_size(path, 112, 112)))
                except GLib.Error:
                    continue
            if os.access(login_theme(), os.X_OK):
                for key, label in CHOICES:
                    path = os.path.join(backgrounds_dir(), "login-%s.jpg" % key)
                    try:
                        backgrounds.append((key, label, widgets.load_cover(path, *THUMB)))
                    except GLib.Error:
                        continue
        picture = current_icon()
        face = None
        if picture:
            try:
                face = GdkPixbuf.Pixbuf.new_from_file(picture)
            except GLib.Error:
                pass
        return {"avatars": pictures, "backgrounds": backgrounds, "face": face, "picture": picture,
                "current": current_background() if os.access(login_theme(), os.X_OK) else None}

    def fill(self, info):
        if not self.loaded:
            self.loaded = True
            for path, name, pixbuf in info["avatars"]:
                picture = widgets.Picture(52)
                picture.set_pixbuf(widgets.square(pixbuf, 52))
                child = Gtk.FlowBoxChild()
                child.add(picture)
                child.path = path
                child.set_tooltip_text(os.path.splitext(name)[0].capitalize())
                self.avatars.add(child)
            for key, label, pixbuf in info["backgrounds"]:
                picture = widgets.Picture(THUMB[0], THUMB[1], radius=6)
                picture.set_pixbuf(pixbuf)
                child = Gtk.FlowBoxChild()
                child.add(picture)
                child.key = key
                child.set_tooltip_text(label)
                self.backgrounds[key] = child
                self.flow.add(child)
            self.avatars.show_all()
            self.flow.show_all()
        self.show_face(info["face"], info["picture"])
        current = info["current"]
        offered = current is not None
        widgets.show(self.login_section, offered)
        widgets.show(self.login_note, offered)
        if offered:
            self.mark_background(current)

    def show_face(self, pixbuf, path):
        self.avatar.set_pixbuf(pixbuf)
        widgets.show(self.remove, bool(path))      # nothing to remove: no dead button

    def mark_background(self, current):
        for key, child in self.backgrounds.items():
            context = child.get_style_context()
            if current.startswith(key) or ("login-%s" % key) in current:
                context.add_class("kite-chosen")
            else:
                context.remove_class("kite-chosen")
        self.own_note.set_text("Your own picture is in use." if current.startswith("own picture") else "")
        self.own_note.set_visible(bool(self.own_note.get_text()))

    def say(self, text):
        self.status.set_text(text)
        self.status.set_visible(bool(text))

    # ----------------------------------------------------------------- picture --
    def on_choose_picture(self, _button):
        path = widgets.choose_picture(self.window, "Choose your picture")
        if path:
            self.set_face(path)

    def set_face(self, path):
        def work():
            make_face(path)
            note = "Your picture is set."
            try:
                set_icon_file(face_path())
            except RuntimeError as e:
                note = "Your picture is saved, but the login screen will not show it: %s." % e
            return note

        def done(note):
            self.say(note)
            self.shown()

        kiteui.run_async(work, done, lambda e: self.say("Your picture could not be set: %s" % e))

    def on_remove_picture(self, _button):
        def work():
            if os.path.exists(face_path()):
                os.remove(face_path())
            try:
                set_icon_file("")
            except RuntimeError:
                pass
            return "Your picture is removed."

        def done(note):
            self.say(note)
            self.avatar.set_pixbuf(None)
            widgets.show(self.remove, False)
            self.shown()

        kiteui.run_async(work, done, lambda e: self.say("Your picture could not be removed: %s" % e))

    # -------------------------------------------------------------- background --
    def apply_background(self, argument, words):
        if self.busy:
            return
        self.busy = True
        self.say("Waiting for your password…")

        def done(ok):
            self.busy = False
            self.say(("%s You will see it the next time the login screen appears." % words) if ok else
                     "The login screen background was not changed.")
            self.later(current_background, lambda current: self.mark_background(current or ""))

        kiteui.run_async(lambda: util.run(["pkexec", login_theme(), argument], timeout=180)[0] == 0, done,
                         lambda e: done(False))

    def on_background(self, _flow, child):
        label = dict(CHOICES)[child.key]
        self.apply_background(child.key, "The login screen background is now %s." % label)

    def on_choose_background(self, _button):
        path = widgets.choose_picture(self.window, "Choose a login screen background")
        if path:
            self.apply_background(path, "The login screen background is now your picture.")

    # ---------------------------------------------------------------- password --
    def on_change_password(self, _button):
        PasswordDialog(self.window, self.name, self.say).present()


class PasswordDialog(Gtk.Dialog):
    """Current password, the new one twice, a strength hint; the change runs
    off the main loop and the dialog stays open with the reason when it is
    refused."""

    def __init__(self, parent, name, say):
        super().__init__(title="Change your password", transient_for=parent, modal=True)
        self.name, self.say_done = name, say
        self.busy = False
        self.set_default_size(420, -1)
        self.set_resizable(False)
        self.add_button("Cancel", Gtk.ResponseType.CANCEL)
        self.ok = self.add_button("Change password", Gtk.ResponseType.OK)
        kiteui.add_class(self.ok, "suggested-action")
        self.set_default_response(Gtk.ResponseType.OK)
        area = self.get_content_area()
        area.set_border_width(0)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.set_margin_top(20)
        box.set_margin_bottom(16)
        box.set_margin_start(24)
        box.set_margin_end(24)
        area.pack_start(box, True, True, 0)
        box.pack_start(kiteui.label("Change your password", "kite-dialog-title"), False, False, 0)
        box.pack_start(kiteui.label("You will use the new password the next time you sign in or unlock "
                                    "the screen.", "kite-muted", wrap=True), False, False, 4)
        self.current = self.field(box, "Current password")
        self.new = self.field(box, "New password")
        self.meter = Gtk.LevelBar(min_value=0, max_value=4, mode=Gtk.LevelBarMode.DISCRETE)
        kiteui.add_class(self.meter, "kite-strength")
        for name, value in (("low", 1.0), ("high", 2.0), ("full", 4.0)):     # weak in the warning colour
            self.meter.add_offset_value(name, value)
        self.meter.set_no_show_all(True)
        self.hint = kiteui.label("", "kite-muted", "kite-small")
        box.pack_start(self.meter, False, False, 2)
        box.pack_start(self.hint, False, False, 0)
        self.again = self.field(box, "New password again")
        self.error = kiteui.label("", "kite-error-text", wrap=True)
        self.error.set_no_show_all(True)
        box.pack_start(self.error, False, False, 4)
        for entry in (self.current, self.new, self.again):
            entry.connect("changed", self.check)
        self.again.set_activates_default(True)
        self.connect("response", self.on_response)
        kiteui.dialog_look(self)
        self.show_all()
        self.check()

    @staticmethod
    def field(box, title):
        head = kiteui.label(title, "kite-field-label")
        head.set_margin_top(8)
        box.pack_start(head, False, False, 0)
        entry = Gtk.Entry(visibility=False, input_purpose=Gtk.InputPurpose.PASSWORD)
        kiteui.add_class(entry, "kite-field")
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
        box.pack_start(entry, False, False, 0)
        return entry

    def check(self, *_):
        new, again = self.new.get_text(), self.again.get_text()
        score, words = password.strength(new, self.name)
        self.meter.set_visible(bool(new))
        self.meter.set_value(max(score, 0.5) if new else 0)
        self.hint.set_text(words)
        self.hint.set_visible(bool(words))
        problem = ""
        if again and new != again:
            problem = "The two new passwords are not the same."
        elif new and new == self.current.get_text():
            problem = "The new password is the same as the current one."
        self.show_error(problem)
        self.ok.set_sensitive(not self.busy and bool(self.current.get_text()) and bool(new)
                              and new == again and not problem)

    def show_error(self, text):
        self.error.set_text(text)
        self.error.set_visible(bool(text))

    def on_response(self, _dialog, response):
        if response != Gtk.ResponseType.OK:
            self.destroy()
            return
        self.stop_emission_by_name("response")
        if self.busy or not self.ok.get_sensitive():
            return
        self.busy = True
        self.ok.set_sensitive(False)
        self.show_error("")
        self.ok.set_label("Changing…")
        old, new = self.current.get_text(), self.new.get_text()

        def done(result):
            ok, why = result
            self.busy = False
            self.ok.set_label("Change password")
            if ok:
                self.say_done("Your password is changed.")
                self.destroy()
                return
            self.show_error(why)
            if "current password" in why.lower():
                self.current.set_text("")
                self.current.grab_focus()
            self.check()
            self.show_error(why)

        kiteui.run_async(lambda: password.change(old, new), done,
                         lambda e: done((False, "The password was not changed: %s" % e)))
