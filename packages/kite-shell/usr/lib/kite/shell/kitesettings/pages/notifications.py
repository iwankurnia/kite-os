"""Settings > Notifications, as Windows 11's: Do not disturb, and one switch
per app that has sent notifications.

The apps and their switches are ~/.config/kite/notifications.conf
(kiteshell/notifyprefs.py): the shell adds an app the first time it sends a
notification, this page turns it off or on, and the shell follows at once
(it watches the file). Off means not shown at all: no card, not kept in the
list. The speaker beside the switch takes away only the app's sound (which
sound it is: Settings > Sound > System sounds). Do not disturb is the shell's own action (`do-not-disturb` of
org.kiteos.Shell), read and changed over D-Bus; without the shell running
that switch is left out.

While the page is on screen it watches notifications.conf (a Gio file
monitor) and the shell's action state (a D-Bus signal); nothing else runs.
"""
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

import kiteui  # noqa: E402

from .. import widgets  # noqa: E402
from ..page import BasePage  # noqa: E402

try:
    from kiteshell import notifyprefs
except ImportError:                       # Settings without the shell beside it
    notifyprefs = None

SHELL = ("org.kiteos.Shell", "/org/kiteos/Shell")
DND = "do-not-disturb"


def icon_for(app):
    """A themed icon name for the app's row: its own when the theme has it,
    else a generic one; a web app's (kite-webapps) is a file."""
    theme = Gtk.IconTheme.get_default()
    if (app.get("icon") or "").startswith("kite-webapp-"):
        try:
            from kiteshell import webapps
            store = webapps.engine()[1]
            web = store.load(app["icon"][len("kite-webapp-"):])
            if web:
                return store.icon_of(web)
        except ImportError:
            pass
    for name in (app.get("icon"), app["name"].lower().replace(" ", "-")):
        if name and "/" not in name and theme is not None and theme.has_icon(name):
            return name
    return "preferences-system-notifications-symbolic"


class Page(BasePage):
    id = "notifications"
    title = "Notifications"
    icon = "preferences-system-notifications-symbolic"
    keywords = ("notification", "notifications", "alerts", "do not disturb", "banner", "quiet", "mute app",
                "pop-up")
    rows = (("dnd", "Do not disturb", "quiet focus silence"),
            ("apps", "Notifications from apps", "app sender on off turn off sound silent mute"))

    def available(self):
        return notifyprefs is not None

    def build(self):
        self.monitor = None
        self.actions = None
        self.action_handlers = []
        self.dnd_switch = widgets.switch(False, self.on_dnd)
        dnd_card = kiteui.Card()
        dnd_card.add_row(self.row("dnd", "Only urgent notifications come up; the others go "
                                         "straight to the list", self.dnd_switch,
                                  icon="notifications-disabled-symbolic"))
        self.dnd_section = widgets.section("General", dnd_card)
        self.dnd_section.set_no_show_all(True)
        self.list = kiteui.Card()
        self.empty = widgets.note("No app has sent a notification yet. Apps appear here after "
                                  "their first one.")
        self.empty.set_no_show_all(True)
        apps = self.anchor("apps", widgets.section("Notifications from apps", self.list, self.empty))
        apps_note = widgets.note("An app that is off shows no notifications at all, not even in the list "
                                 "beside the calendar.")
        return widgets.column(self.dnd_section, apps, apps_note)

    # ---- on screen ----
    def shown(self):
        self.fill()
        try:
            self.monitor = Gio.File.new_for_path(notifyprefs.path()).monitor_file(Gio.FileMonitorFlags.NONE, None)
            self.monitor.set_rate_limit(200)
            self.monitor.connect("changed", self.on_file)
        except GLib.Error as e:
            print("kite-settings: notifications: %s" % e.message)
        self.watch_shell()

    def hidden(self):
        if self.monitor is not None:
            self.monitor.cancel()
            self.monitor = None
        for handler in self.action_handlers:
            self.actions.disconnect(handler)
        self.action_handlers = []
        self.actions = None

    def on_file(self, _monitor, _file, _other, event):
        if event in (Gio.FileMonitorEvent.CHANGES_DONE_HINT, Gio.FileMonitorEvent.CREATED,
                     Gio.FileMonitorEvent.DELETED, Gio.FileMonitorEvent.MOVED_IN,
                     Gio.FileMonitorEvent.RENAMED):
            self.fill()

    def fill(self):
        apps = sorted(notifyprefs.read(), key=lambda a: a["name"].lower())
        widgets.sync_rows(self.list, [(app["name"], icon_for(app), lambda a=app: self.app_row(a)) for app in apps])
        for row, app in zip(self.list.get_children(), apps):
            switch, speaker = row.control.kite_parts
            switch.set_quietly(app["on"])
            self.show_sound(speaker, app)
            row.set_subtitle(None if app["on"] else "Off: nothing is shown")
        widgets.show(self.list, bool(apps))         # no empty frame
        self.empty.set_visible(not apps)

    def app_row(self, app):
        switch = widgets.switch(app["on"], lambda on: self.set_app(app["name"], on))
        icon = icon_for(app)
        if icon.startswith("/"):
            icon = Gtk.Image.new_from_gicon(Gio.FileIcon.new(Gio.File.new_for_path(icon)), Gtk.IconSize.BUTTON)
            icon.set_pixel_size(20)
        speaker = kiteui.round_button("audio-volume-high-symbolic", compact=True)
        speaker.connect("clicked", lambda *_: self.set_sound(app["name"], not speaker.kite_sound))
        controls = Gtk.Box(spacing=8)
        controls.pack_start(speaker, False, False, 0)
        controls.pack_start(switch, False, False, 0)
        controls.kite_parts = switch, speaker
        self.show_sound(speaker, app)
        row = kiteui.Row(app["name"], None, icon=icon, control=controls)
        widgets.speak(switch, app["name"])
        return row

    @staticmethod
    def show_sound(speaker, app):
        speaker.kite_sound = app["sound"]
        image = speaker.get_child()
        image.set_from_icon_name("audio-volume-high-symbolic" if app["sound"] else "audio-volume-muted-symbolic",
                                 Gtk.IconSize.BUTTON)
        speaker.set_tooltip_text("Turn its sound off" if app["sound"] else "Turn its sound on")
        widgets.speak(speaker, "%s: sound %s" % (app["name"], "on" if app["sound"] else "off"))
        speaker.set_sensitive(app["on"])

    def set_sound(self, name, sound):
        self.change(lambda apps: notifyprefs.set_sound(apps, name, sound))

    def set_app(self, name, on):
        self.change(lambda apps: notifyprefs.set_on(apps, name, on))

    def change(self, how):
        try:
            notifyprefs.write(how(notifyprefs.read()))
        except OSError as e:
            kiteui.message(self.window, "The setting could not be saved", str(e), error=True)
        self.fill()

    # ---- Do not disturb, the shell's action ----
    def watch_shell(self):
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except GLib.Error:
            return
        self.actions = Gio.DBusActionGroup.get(bus, *SHELL)
        self.action_handlers = [
            self.actions.connect("action-added::" + DND, lambda *_a: self.show_dnd()),
            self.actions.connect("action-removed::" + DND, lambda *_a: self.show_dnd()),
            self.actions.connect("action-state-changed::" + DND, lambda *_a: self.show_dnd()),
        ]
        # A DBusActionGroup asks the shell for its actions once something
        # looks; this list_actions() is that first look.
        self.actions.list_actions()
        self.show_dnd()

    def show_dnd(self):
        if self.actions is None or not self.actions.has_action(DND):
            self.dnd_section.hide()
            return
        state = self.actions.get_action_state(DND)
        self.dnd_switch.set_quietly(bool(state.get_boolean()) if state is not None else False)
        self.dnd_section.set_no_show_all(False)
        self.dnd_section.show_all()

    def on_dnd(self, on):
        if self.actions is not None and self.actions.has_action(DND):
            self.actions.change_action_state(DND, GLib.Variant.new_boolean(bool(on)))
