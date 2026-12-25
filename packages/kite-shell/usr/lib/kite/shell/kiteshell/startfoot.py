"""The foot of KiteOS Start: who is signed in, the desktop on screen, how busy
the computer is, Settings and Power. A right click chooses what stands there
(start.json's "foot").

Nothing here runs while Start is closed: the desktop's name is asked of the
compositor when Start opens, and the processor's and the memory's share are read
from /proc then and every READ_S seconds while it is open.
"""
import os
import sys

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk, Pango  # noqa: E402

from . import startdata, tips  # noqa: E402
from .startkit import clear, kiteui, style, symbol  # noqa: E402

READ_S = 2
FIRST_MS = 350          # the first share needs two looks this far apart
PROC = os.environ.get("KITE_PROC", "/proc")
WORDS = {"desktop": "Desktop", "downloads": "Downloads", "usage": "Processor and memory"}

POWER = [
    ("system-lock-screen-symbolic", "Lock", ["kite-lock"]),
    ("weather-clear-night-symbolic", "Sleep", ["systemctl", "suspend"]),
    ("document-save-symbolic", "Hibernate", ["systemctl", "hibernate"]),
    ("system-reboot-symbolic", "Restart", ["systemctl", "reboot"]),
    ("system-shutdown-symbolic", "Shut down", ["systemctl", "poweroff"]),
    ("system-log-out-symbolic", "Sign out", None),       # the shell's own way (quick.sign_out)
]


def shared_avatar(size):
    """KiteOS's one account picture (kiteui.Avatar, A1-12): your picture, or
    the same default picture the login and lock screens and Settings show.
    None when the shared toolkit cannot be loaded."""
    try:
        return kiteui().Avatar(size, kiteui().avatar_file())
    except Exception as e:
        print("kiteshell.start: no shared avatar (%s)" % e, flush=True)
        return None


def read(name):
    try:
        with open(os.path.join(PROC, name)) as f:
            return f.read(4096)
    except OSError:
        return ""


class Foot(Gtk.EventBox):
    def __init__(self, start):
        super().__init__(visible_window=False)
        self.start = start
        self.timer, self.ticks = 0, None
        self.model = None
        bar = style(Gtk.Box(spacing=12), "footer")
        self.add(bar)
        self.connect("button-press-event", self.on_button)
        bar.pack_start(self.person(), True, True, 0)
        self.parts = {"desktop": self.desktop(), "downloads": self.downloads(), "usage": self.usage()}
        for name in startdata.FOOT:
            part = self.parts[name]
            part.set_valign(Gtk.Align.CENTER)
            part.show_all()
            part.set_no_show_all(True)
            bar.pack_start(part, False, False, 0)
        buttons = Gtk.Box(spacing=1)
        buttons.pack_start(self.settings(), False, False, 0)
        buttons.pack_start(self.power(), False, False, 0)
        bar.pack_start(buttons, False, False, 0)
        self.choose()

    # ------------------------------------------------------------ the parts --
    def person(self):
        name = GLib.get_real_name()
        if not name or name == "Unknown":
            name = GLib.get_user_name()
        avatar = shared_avatar(28)
        if avatar is None:
            avatar = symbol("avatar-default", 28)
        style(avatar, "avatar")
        who = style(Gtk.Label(label=name, xalign=0, ellipsize=Pango.EllipsizeMode.END), "name")
        tips.when_cut(who, who)                  # a long name in full on hover (A5-20)
        line = Gtk.Box(spacing=9)
        line.pack_start(avatar, False, False, 0)
        line.pack_start(who, True, True, 0)
        b = self.plain(line, "%s, your account" % name, lambda _b: self.start.open_settings("users"), "person")
        b.set_halign(Gtk.Align.START)
        return b

    @staticmethod
    def plain(child, name, do, *classes):
        b = style(Gtk.Button(focus_on_click=False, valign=Gtk.Align.CENTER), *classes)
        b.add(child)
        b.get_accessible().set_name(name)
        if do is not None:
            b.connect("clicked", do)
        return b

    def desktop(self):
        """The desktop on screen: its name opens the list of them, "+" makes one."""
        box = style(Gtk.Box(), "foot-chip")
        self.where = Gtk.Label(ellipsize=Pango.EllipsizeMode.END, max_width_chars=12)
        line = Gtk.Box(spacing=7)
        line.pack_start(style(Gtk.Box(valign=Gtk.Align.CENTER), "dot"), False, False, 0)
        line.pack_start(self.where, False, False, 0)
        self.name_button = style(Gtk.MenuButton(focus_on_click=False), "foot-part")
        self.name_button.remove(self.name_button.get_child()) if self.name_button.get_child() else None
        self.name_button.add(line)
        self.desks = style(Gtk.Popover(relative_to=self.name_button, position=Gtk.PositionType.TOP), "kite-start-popover")
        self.desk_rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.desks.add(self.desk_rows)
        self.desks.connect("show", lambda *_: self.start.busy_add(1))
        self.desks.connect("closed", lambda *_: self.start.busy_add(-1))
        self.name_button.set_popover(self.desks)
        self.name_button.connect("clicked", lambda _b: self.fill_desks())
        self.more = self.plain(symbol("list-add-symbolic", 14), "New desktop", self.on_new_desktop, "foot-part", "plus")
        self.more.set_tooltip_text("New desktop")
        box.pack_start(self.name_button, False, False, 0)
        box.pack_start(style(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), "part"), False, False, 0)
        box.pack_start(self.more, False, False, 0)
        return box

    def downloads(self):
        line = Gtk.Box(spacing=6)
        image = Gtk.Image.new_from_icon_name("folder", Gtk.IconSize.MENU)
        image.set_pixel_size(16)
        line.pack_start(image, False, False, 0)
        line.pack_start(Gtk.Label(label="Downloads"), False, False, 0)
        return self.plain(line, "Downloads folder", lambda _b: self.start.open_file(self.downloads_folder()),
                          "foot-chip", "foot-part")

    @staticmethod
    def downloads_folder():
        found = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD)
        return found if found and os.path.isdir(found) else os.path.expanduser("~")

    def usage(self):
        # always as wide as with two figures each: nothing beside it moves as they change
        self.shares = Gtk.Label(width_chars=18)
        b = self.plain(self.shares, "Processor and memory", lambda _b: self.start.run_tool("kite-tasks", "Task Manager"),
                       "foot-chip", "foot-part")
        b.set_tooltip_text("Task Manager")
        return b

    def settings(self):
        b = self.plain(symbol("kite-shell-settings-symbolic", 20), "Settings",
                       lambda _b: self.start.open_settings(), "round")
        b.set_tooltip_text("Settings")
        return b

    def power(self):
        power = style(Gtk.MenuButton(valign=Gtk.Align.CENTER, focus_on_click=False), "round")
        power.add(symbol("system-shutdown-symbolic", 20))
        power.set_tooltip_text("Power")
        power.get_accessible().set_name("Power")
        pop = style(Gtk.Popover(relative_to=power, position=Gtk.PositionType.TOP), "kite-start-popover")
        items = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.power_rows = {}
        for icon, words, cmd in POWER:
            b = self.menu_row(words, icon, lambda _b, c=cmd, p=pop: (p.popdown(), self.start.power(c)))
            self.power_rows[words] = b
            items.pack_start(b, False, False, 0)
        items.show_all()
        pop.add(items)
        pop.connect("show", lambda *_: (self.start.busy_add(1), self.ask_logind()))
        pop.connect("closed", lambda *_: self.start.busy_add(-1))
        power.set_popover(pop)
        return power

    @staticmethod
    def menu_row(words, icon, do):
        b = style(Gtk.Button(), "menu-row")
        row = Gtk.Box(spacing=10)
        row.pack_start(symbol(icon) if icon else Gtk.Box(width_request=16), False, False, 0)
        row.pack_start(Gtk.Label(label=words, xalign=0, ellipsize=Pango.EllipsizeMode.END, max_width_chars=32), True, True, 0)
        b.add(row)
        b.connect("clicked", do)
        return b

    # -------------------------------------------------------- open and closed --
    def opened(self):
        self.model = self.model or self.desktops()
        if self.model is not None:
            self.model.connect(self.show_desktop)
        self.show_desktop()
        self.read_usage(first=True)

    def closed(self):
        if self.model is not None:
            self.model.disconnect(self.show_desktop)
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        self.desks.popdown()

    @staticmethod
    def desktops():
        try:
            from . import desktops
            return desktops.get()
        except Exception as e:
            print("kiteshell.start: desktops: %s" % e, file=sys.stderr)
            return None

    def show_desktop(self, *_):
        if self.model is None or "desktop" not in startdata.foot(self.start.cfg):
            return
        names, at = self.model.names(), self.model.current()
        name = names[at] if 0 <= at < len(names) else names[0]
        self.where.set_text(name)
        self.name_button.get_accessible().set_name("Desktop: %s" % name)
        tips.when_cut(self.name_button, self.where)
        self.more.set_sensitive(len(names) < self.most())

    @staticmethod
    def most():
        from . import desktops
        return desktops.MAX_DESKTOPS

    def fill_desks(self):
        clear(self.desk_rows)
        if self.model is None:
            return
        at = self.model.current()
        for n, name in enumerate(self.model.names()):
            row = self.menu_row(name, "object-select-symbolic" if n == at else None, lambda _b, n=n: self.go(n))
            row.get_accessible().set_name("%s%s" % (name, ", on screen" if n == at else ""))
            self.desk_rows.pack_start(row, False, False, 0)
        self.desk_rows.show_all()

    def go(self, n):
        """To desktop N; Start goes, for one goes there to see it."""
        self.desks.popdown()
        self.start.close()
        self.model.switch(n)

    def on_new_desktop(self, _b):
        """A new desktop, on screen; Start stays, for the app that goes there."""
        if self.model is not None:
            self.start.stay()
            self.model.add(then_switch=True)
            GLib.timeout_add(250, lambda: self.start.is_open and self.show_desktop() and False)

    def read_usage(self, first=False):
        if "usage" not in startdata.foot(self.start.cfg):
            self.timer = 0
            return False
        now = startdata.cpu_ticks(read("stat"))
        share, memory = startdata.cpu_share(self.ticks if not first else None, now), startdata.memory_share(read("meminfo"))
        self.ticks = now
        self.shares.set_text("CPU %s  •  RAM %s" % tuple("–" if n is None else "%d%%" % n for n in (share, memory)))
        if first:
            self.timer = GLib.timeout_add(FIRST_MS, self.second_look)
        return True

    def second_look(self):
        self.read_usage()
        self.timer = GLib.timeout_add_seconds(READ_S, self.read_usage)
        return False

    # --------------------------------------------------------- what stands there --
    def choose(self):
        shown = startdata.foot(self.start.cfg)
        for name, part in self.parts.items():
            part.set_visible(name in shown)

    def on_button(self, _w, event):
        if event.button != 3:
            return False
        self.menu(event)
        return True

    def menu(self, event=None):
        menu = style(Gtk.Menu(), "kite-menu")
        for name in startdata.FOOT:
            item = Gtk.CheckMenuItem(label=WORDS[name], active=name in startdata.foot(self.start.cfg))
            item.connect("toggled", self.on_choice, name)
            menu.append(item)
        self.start.pop_menu(menu, self, event)

    def on_choice(self, item, name):
        s = self.start
        s.cfg = startdata.foot_with(s.cfg, name, item.get_active())
        s.save()
        self.choose()
        if s.is_open:
            if self.timer:
                GLib.source_remove(self.timer)
                self.timer = 0
            self.show_desktop()
            self.read_usage(first=True)

    # ------------------------------------------------------------------- power --
    def ask_logind(self):
        """Only what logind says can be done (Secure Boot refuses
        hibernation, a desktop may have no sleep), with the same rule as
        the power button's card (kiteshell.power.choices): asked each
        time the menu opens, without waiting (A1-17)."""
        ids = {"Sleep": "sleep", "Hibernate": "hibernate", "Restart": "reboot", "Shut down": "poweroff"}
        methods = ("CanSuspend", "CanHibernate", "CanPowerOff", "CanReboot")
        answers = {}

        def apply():
            try:
                from . import power
                offered = {cid for cid, _i, _l, _c in power.choices(answers)}
            except Exception as e:              # the power module is missing: logind's word alone
                print("kiteshell.start: power: %s" % e, file=sys.stderr)
                offered = {cid for label, cid in ids.items()
                           if answers.get({"sleep": "CanSuspend", "hibernate": "CanHibernate",
                                           "reboot": "CanReboot", "poweroff": "CanPowerOff"}[cid],
                                          "yes") in ("yes", "challenge")}
            for words, cid in ids.items():
                row = self.power_rows.get(words)
                if row is not None:
                    row.set_visible(cid in offered)

        def done(bus, result, method):
            try:
                answers[method] = bus.call_finish(result).unpack()[0]
            except GLib.Error:
                answers[method] = None          # no logind (a container): as if yes
            if len(answers) == len(methods):
                apply()
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        except GLib.Error:
            return
        for method in methods:
            bus.call("org.freedesktop.login1", "/org/freedesktop/login1",
                     "org.freedesktop.login1.Manager", method, None, GLib.VariantType("(s)"),
                     Gio.DBusCallFlags.NONE, 2000, None, done, method)
