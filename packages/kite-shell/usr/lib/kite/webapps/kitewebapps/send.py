"""Notifications in a web app's name: how many are unread, that it wants a
sign-in, the answer to somebody who asked. Its messages come from its browser
itself (kiteshell/notify.py gives them the app's name)."""
import html

from . import store

NAME, PATH = "org.freedesktop.Notifications", "/org/freedesktop/Notifications"


def _bus():
    from gi.repository import Gio
    return Gio.bus_get_sync(Gio.BusType.SESSION, None)


def notify(app, title, body="", replaces=0, answer=False, later=None):
    """Send one, in the name of APP (None: of Web Apps); its number, or 0. ANSWER: to what a person has just pressed. LATER:
    do not wait, and call it with the number (the shell, which is the one that shows it)."""
    from gi.repository import GLib
    title, body = store.whole(title), store.whole(body)
    name, icon, entry = (app["name"], store.icon_of(app), store.PREFIX + app["id"]) if app else ("Web Apps", "kite-webapps", "kite-webapps")
    hints = {"desktop-entry": GLib.Variant("s", entry), "category": GLib.Variant("s", "x-kite.answer" if answer else "im.received"),
             "urgency": GLib.Variant("y", 1)}
    if answer:
        hints["transient"] = GLib.Variant("b", True)
    try:
        what = (NAME, PATH, NAME, "Notify",
                GLib.Variant("(susssasa{sv}i)", (name, replaces & 0xFFFFFFFF, icon, store.clean(title, 300) or name,
                                                 html.escape(body[:2000], quote=False), [], hints, -1)),
                GLib.VariantType.new("(u)"), 0, 5000, None)
        if later is None:
            return _bus().call_sync(*what).unpack()[0]

        def done(bus, result):
            try:
                later(bus.call_finish(result).unpack()[0])
            except GLib.Error as e:
                print("kite-webapp: %s" % e.message, flush=True)
                later(0)
        _bus().call(*what, done)
        return 0
    except (GLib.Error, TypeError, ValueError) as e:
        print("kite-webapp: %s" % e, flush=True)
        return 0
