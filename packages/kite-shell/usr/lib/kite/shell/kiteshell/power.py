"""The power button, while the session runs. Part of kite-shell.

Left to itself, logind switches the computer off the moment the power button
is pressed, and unsaved work is lost. In KiteOS 1.x xfce4-power-manager took
the button and asked (power-button-action 3); this does the same:

* the shell asks the compositor for the KEY_POWER key (Wayfire's IPC,
  `command/register-binding`, also while the screen is locked or an app holds
  the shortcuts), and only once that worked
* takes logind's `handle-power-key` inhibitor, so logind leaves the button
  alone for as long as the shell runs. When the shell stops (or crashes) the
  inhibitor goes with it and logind's own behaviour is back: the login
  screen and a text console are as before.
* A press shows a card in the middle of the screen: Sleep, Hibernate (where
  it is set up), Shut down, Restart, and Sign out. Escape or a click beside
  it cancels. With the screen locked a press puts the computer to sleep, as
  Windows does, since nobody can choose on the lock screen.
* Holding the button down for several seconds still switches the computer
  off: that is the firmware's, nothing here can stop it.

    kite-shell-action power-menu      the same card from anywhere

Settings > Battery chooses what a press does ("When I press the power
button": Ask me, Sleep, Hibernate, Shut down, Do nothing) and what closing
the lid does ("When I close the lid": Sleep, Hibernate, Shut down, Do
nothing), in ~/.config/kite/buttons.conf (POWER_BUTTON, LID_CLOSE), read when
the button is pressed or the lid closes. Sleep, the default for the lid, is
logind's own (HandleLidSwitch, as kite-system sets it up); for any other
choice the shell takes logind's `handle-lid-switch` inhibitor and does it
itself, except when another screen is in use (then the lid only switches
the built-in screen off, kiteshell/lid.py). If the shell stops, logind's own
behaviour is back.

It also gives the compositor the screen-off time for the power source in
force ([idle] dpms_timeout) when the charger is plugged in or out, from
~/.config/kite/idle.conf (SCREEN_OFF_ON_BATTERY, SCREEN_OFF_PLUGGED_IN; Settings
> Battery); without those keys it leaves the one time alone.

Costs nothing while idle: one open socket to the compositor, one file
descriptor for the inhibitor, UPower's property signals (OnBattery,
LidIsClosed) and an inotify watch on buttons.conf; nothing runs until the
button is pressed, the lid moves or the charger is plugged in or out.
"""
import os
import socket
import sys

from gi.repository import Gio, GLib

LOGIND = "org.freedesktop.login1"
LOGIND_PATH = "/org/freedesktop/login1"
LOGIND_IFACE = "org.freedesktop.login1.Manager"
LOCK_NAME = "org.kiteos.Lock"
KEY = os.environ.get("KITE_POWER_KEY", "KEY_POWER")

# (id, icon, label, command) in the order the card shows them (Windows'
# power menu: Sleep, Shut down, Restart; Hibernate after Sleep where it works).
CHOICES = (
    ("sleep", "weather-clear-night-symbolic", "Sleep", ["systemctl", "suspend"]),
    ("hibernate", "document-save-symbolic", "Hibernate", ["systemctl", "hibernate"]),
    ("poweroff", "system-shutdown-symbolic", "Shut down", ["systemctl", "poweroff"]),
    ("reboot", "system-reboot-symbolic", "Restart", ["systemctl", "reboot"]),
)


def log(text):
    print("kiteshell.power: %s" % text, flush=True)


# ---------------------------------------------------------------- logic

def choices(can):
    """The card's choices. CAN maps logind's answers ("CanSuspend" ...) to
    "yes", "no", "challenge", "na"; a choice logind says no to is left out,
    except Shut down, which is always offered."""
    ask = {"sleep": "CanSuspend", "hibernate": "CanHibernate", "poweroff": "CanPowerOff",
           "reboot": "CanReboot"}
    out = []
    for cid, icon, label, cmd in CHOICES:
        answer = can.get(ask[cid])
        if cid == "hibernate":
            ok = answer == "yes"               # only where it is really set up
        elif cid == "poweroff":
            ok = True
        else:
            ok = answer in (None, "yes", "challenge")
        if ok:
            out.append((cid, icon, label, cmd))
    return out


ACTIONS = ("sleep", "hibernate", "poweroff", "nothing")


def press_action(locked, dialog_open, choice="ask"):
    """What one press of the button does: "menu", "sleep", "hibernate",
    "poweroff" or "nothing". CHOICE is Settings' "When I press the power
    button" ("ask" shows the card; with the screen locked, where nobody can
    choose, "ask" sleeps, as Windows does)."""
    if dialog_open:
        return "nothing"
    if choice in ACTIONS:
        return choice
    if locked:
        return "sleep"
    return "menu"


def lid_action(choice, closed, docked):
    """What closing the lid does here: None (logind's own, or nothing to
    do) or one of "hibernate", "poweroff", "nothing". Sleep is left to
    logind; with another screen in use (DOCKED) the lid only switches the
    built-in screen off (lid.py)."""
    if not closed or docked or choice not in ACTIONS or choice == "sleep":
        return None
    return choice


def wants_lid(choice):
    """Does the shell take the lid from logind for this choice?"""
    return choice in ACTIONS and choice != "sleep"


def command(action, can_hibernate=None):
    """The systemctl command for an action; hibernation falls back to sleep
    where logind says it does not work."""
    if action == "hibernate" and can_hibernate == "yes":
        return ["systemctl", "hibernate"]
    if action in ("sleep", "hibernate"):
        return ["systemctl", "suspend"]
    if action == "poweroff":
        return ["systemctl", "poweroff"]
    return None


def screen_off_for(on_battery, times):
    """The compositor's dpms_timeout (-1 never) for the power source in
    force, or None when idle.conf keeps no time per source. TIMES:
    {"SCREEN_OFF_ON_BATTERY", "SCREEN_OFF_PLUGGED_IN"}: seconds, 0 never, or None."""
    battery, plugged = times.get("SCREEN_OFF_ON_BATTERY"), times.get("SCREEN_OFF_PLUGGED_IN")
    if battery is None and plugged is None:
        return None
    value = battery if on_battery else plugged
    if value is None:
        return None
    return int(value) if int(value) > 0 else -1


def choices_now():
    """Settings' choices: {"POWER_BUTTON", "LID_CLOSE"} (defaults when unset)."""
    try:
        from kitesettings import power as settings
        return settings.buttons()
    except Exception as e:
        log("buttons.conf: %s" % e)
        return {"POWER_BUTTON": "ask", "LID_CLOSE": "sleep"}


def idle_times():
    try:
        from kitesettings import power as settings
        return settings.idle_settings()
    except Exception as e:
        log("idle.conf: %s" % e)
        return {}


def binding_request(key=KEY):
    return {"binding": key, "exec-always": True}


def is_our_event(event, binding_id):
    return (isinstance(event, dict) and event.get("event") == "command-binding"
            and event.get("binding-id") == binding_id)


# ---------------------------------------------------------------- the compositor

class KeyWatch:
    """The power key, through the compositor's IPC. `callback()` on a press.
    The binding lives as long as this connection: closing it (or the shell
    ending) gives the key back."""

    def __init__(self, callback):
        self.callback = callback
        self.sock = None
        self.source = None
        self.binding = None

    def start(self):
        from . import wf
        path = wf.socket_path()
        if not path:
            raise OSError("no compositor socket")
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(2.0)
        self.sock.connect(path)
        wf._send(self.sock, "command/register-binding", binding_request())
        answer = wf._receive(self.sock)
        if not isinstance(answer, dict) or answer.get("result") != "ok" or "binding-id" not in answer:
            self.close()
            raise OSError("the compositor did not take %s: %s" % (KEY, answer))
        self.binding = answer["binding-id"]
        self.sock.settimeout(None)
        self.source = GLib.io_add_watch(self.sock.fileno(), GLib.PRIORITY_DEFAULT,
                                        GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, self._ready)
        return self.binding

    def _ready(self, _fd, condition):
        from . import wf
        if condition & (GLib.IO_HUP | GLib.IO_ERR):
            self.source = None
            self.close()
            return False
        try:
            event = wf._receive(self.sock)
        except (OSError, ValueError):
            self.source = None
            self.close()
            return False
        if is_our_event(event, self.binding):
            try:
                self.callback()
            except Exception as e:
                log("press: %s: %s" % (type(e).__name__, e))
        return True

    def close(self):
        if self.source is not None:
            GLib.source_remove(self.source)
            self.source = None
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None
        if hasattr(self, "on_closed") and callable(self.on_closed):
            self.on_closed()


# ---------------------------------------------------------------- the part

class PowerButton:
    def __init__(self, app):
        self.app = app
        self.keys = None
        self.inhibitor = None          # Gio.UnixFDList holding logind's fd
        self.lid_inhibitor = None      # the same for the lid, only while it is ours
        self.lid_asking = False
        self.dialog = None
        self.system = None
        self.upower = None
        self.upower_handler = 0
        self.lid_closed = None
        self.on_battery = None
        self.conf_monitor = None

    def start(self):
        action = Gio.SimpleAction.new("power-menu", None)
        action.connect("activate", lambda *_a: self.show_menu())
        self.app.add_action(action)
        try:
            self.system = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        except GLib.Error as e:
            log("no system bus (%s)" % e.message)
        self.watch_power()
        self.keys = KeyWatch(self.pressed)
        self.keys.on_closed = self.release
        try:
            self.keys.start()
        except OSError as e:
            # Without the key the inhibitor would make the button do nothing.
            log("power key not taken, logind keeps it (%s)" % e)
            self.keys = None
            return self
        self.inhibit()
        return self

    def stop(self):
        if self.keys is not None:
            keys, self.keys = self.keys, None
            keys.close()
        self.release()
        self.release_lid()
        if self.conf_monitor is not None:
            self.conf_monitor.cancel()
            self.conf_monitor = None
        if self.upower is not None and self.upower_handler:
            self.upower.disconnect(self.upower_handler)
        self.upower = None
        if self.dialog is not None:
            self.dialog.close()

    # ---- UPower: the charger and the lid ----
    def watch_power(self):
        if self.system is None:
            return
        Gio.DBusProxy.new(self.system, Gio.DBusProxyFlags.DO_NOT_AUTO_START, None,
                          "org.freedesktop.UPower", "/org/freedesktop/UPower", "org.freedesktop.UPower",
                          None, self.on_upower)
        try:
            from kitesettings import power as settings
            path = settings.buttons_path()
            os.makedirs(os.path.dirname(path), exist_ok=True)
            self.conf_monitor = Gio.File.new_for_path(path).monitor_file(Gio.FileMonitorFlags.NONE, None)
            self.conf_monitor.connect("changed", lambda *_a: self.follow_lid_choice())
        except Exception as e:
            log("buttons.conf not watched (%s)" % e)

    def on_upower(self, _source, result):
        try:
            proxy = Gio.DBusProxy.new_finish(result)
        except GLib.Error as e:
            log("UPower: %s" % e.message)
            return
        if not proxy.get_name_owner():
            return
        self.upower = proxy
        self.upower_handler = proxy.connect("g-properties-changed", self.on_upower_changed)
        self.on_battery = self.cached("OnBattery")
        self.lid_closed = self.cached("LidIsClosed")
        self.screen_off()
        self.follow_lid_choice()

    def cached(self, name):
        value = self.upower.get_cached_property(name) if self.upower is not None else None
        return bool(value.unpack()) if value is not None else None

    def on_upower_changed(self, _proxy, changed, _invalidated):
        changed = changed.unpack()
        if "OnBattery" in changed and bool(changed["OnBattery"]) != self.on_battery:
            self.on_battery = bool(changed["OnBattery"])
            self.screen_off()
        if "LidIsClosed" in changed:
            closed = bool(changed["LidIsClosed"])
            was, self.lid_closed = self.lid_closed, closed
            if closed and not was:
                self.lid_shut()

    def screen_off(self):
        """The screen-off time for the power source in force, when Settings
        keeps one per source."""
        if self.on_battery is None:
            return
        value = screen_off_for(self.on_battery, idle_times())
        if value is not None:
            self.run(["kite-shell-config", "set", "idle", "dpms_timeout", str(value)])

    # ---- the lid ----
    def follow_lid_choice(self):
        lid_present = self.cached("LidIsPresent")
        want = bool(lid_present) and wants_lid(choices_now()["LID_CLOSE"])
        if want and self.lid_inhibitor is None and not self.lid_asking and self.system is not None:
            self.lid_asking = True
            self.system.call_with_unix_fd_list(
                LOGIND, LOGIND_PATH, LOGIND_IFACE, "Inhibit",
                GLib.Variant("(ssss)", ("handle-lid-switch", "KiteOS",
                                        "Closing the lid does what Settings says", "block")),
                GLib.VariantType.new("(h)"), Gio.DBusCallFlags.NONE, -1, None, None, self.on_lid_inhibited)
        elif not want:
            self.release_lid()

    def on_lid_inhibited(self, bus, result):
        self.lid_asking = False
        try:
            _value, fds = bus.call_with_unix_fd_list_finish(result)
        except GLib.Error as e:
            log("logind keeps the lid (%s)" % e.message)
            return
        self.lid_inhibitor = fds
        if not wants_lid(choices_now()["LID_CLOSE"]):       # changed back meanwhile
            self.release_lid()

    def release_lid(self):
        if self.lid_inhibitor is not None:
            for fd in self.lid_inhibitor.steal_fds():
                try:
                    os.close(fd)
                except OSError:
                    pass
            self.lid_inhibitor = None

    @staticmethod
    def docked():
        """Is another screen than the built-in one in use?"""
        from . import lid
        code, text = lid.run(["wlr-randr", "--json"])
        outputs = lid.parse_outputs(text) if code == 0 else []
        return any(o["enabled"] and not lid.is_internal(o["name"]) for o in outputs)

    def lid_shut(self):
        if self.lid_inhibitor is None:
            return                              # logind does it (Sleep), or the shell has no say
        what = lid_action(choices_now()["LID_CLOSE"], True, self.docked())
        if what is None or what == "nothing":
            log("lid closed: %s" % ("another screen is in use" if what is None else "nothing, as chosen"))
            return
        cmd = command(what, self.can().get("CanHibernate"))
        log("lid closed: %s" % " ".join(cmd))
        self.run(cmd)

    # ---- logind ----
    def inhibit(self):
        if self.system is None:
            return
        self.system.call_with_unix_fd_list(
            LOGIND, LOGIND_PATH, LOGIND_IFACE, "Inhibit",
            GLib.Variant("(ssss)", ("handle-power-key", "KiteOS",
                                    "The power button asks what to do", "block")),
            GLib.VariantType.new("(h)"), Gio.DBusCallFlags.NONE, -1, None, None,
            self.on_inhibited)

    def on_inhibited(self, bus, result):
        try:
            _value, fds = bus.call_with_unix_fd_list_finish(result)
        except GLib.Error as e:
            log("logind keeps the power button (%s)" % e.message)
            return
        if self.keys is None:            # stopped meanwhile
            for fd in fds.steal_fds():
                os.close(fd)
            return
        self.inhibitor = fds

    def release(self):
        if self.inhibitor is not None:
            for fd in self.inhibitor.steal_fds():
                try:
                    os.close(fd)
                except OSError:
                    pass
            self.inhibitor = None

    def can(self):
        answers = {}
        if self.system is None:
            return answers
        for name in ("CanSuspend", "CanHibernate", "CanPowerOff", "CanReboot"):
            try:
                reply = self.system.call_sync(LOGIND, LOGIND_PATH, LOGIND_IFACE, name, None,
                                              GLib.VariantType.new("(s)"), Gio.DBusCallFlags.NONE,
                                              1000, None)
                answers[name] = reply.unpack()[0]
            except GLib.Error:
                pass
        return answers

    # ---- a press ----
    def locked(self):
        try:
            bus = self.app.get_dbus_connection()
            reply = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus",
                                  "org.freedesktop.DBus", "NameHasOwner", GLib.Variant("(s)", (LOCK_NAME,)),
                                  GLib.VariantType.new("(b)"), Gio.DBusCallFlags.NONE, 1000, None)
            return reply.unpack()[0]
        except (GLib.Error, AttributeError):
            return False

    def pressed(self):
        what = press_action(self.locked(), self.dialog is not None and self.dialog.is_open(),
                            choices_now()["POWER_BUTTON"])
        if what == "menu":
            self.show_menu()
        elif what != "nothing":
            cmd = command(what, self.can().get("CanHibernate") if what == "hibernate" else None)
            log("power button: %s" % " ".join(cmd))
            self.run(cmd)

    @staticmethod
    def run(cmd):
        try:
            GLib.spawn_async(cmd, flags=GLib.SpawnFlags.SEARCH_PATH | GLib.SpawnFlags.STDOUT_TO_DEV_NULL
                             | GLib.SpawnFlags.STDERR_TO_DEV_NULL)
        except GLib.Error as e:
            log("%s: %s" % (" ".join(cmd), e.message))

    def sign_out(self):
        # kite-shell-guard must not start the shell again as the session ends.
        from . import app as shell_app
        shell_app.mark_ending()
        try:
            from . import quick
            quick.sign_out()
            return
        except Exception as e:                 # the panel's part is missing: logind's way
            log("sign out: %s" % e)
        sid = os.environ.get("XDG_SESSION_ID")
        if sid:
            self.run(["loginctl", "terminate-session", sid])

    # ---- the card ----
    def show_menu(self):
        if self.dialog is not None and self.dialog.is_open():
            return
        from gi.repository import Gtk
        from . import sysdialog
        self.dialog = sysdialog.Dialog(self.app, "kite-power-dialog")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        box.pack_start(sysdialog.heading("Power", "Choose what the computer does now."), False, False, 0)
        row = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER)
        first = None
        for cid, icon, label, cmd in choices(self.can()):
            tile = self.tile(icon, label)
            tile.connect("clicked", lambda _b, c=cmd: self.choose(c))
            row.pack_start(tile, False, False, 0)
            if first is None:
                first = tile
        box.pack_start(row, False, False, 0)
        foot = Gtk.Box(spacing=8)
        out = sysdialog.button("Sign out")
        out.get_style_context().add_class("kite-dialog-link")
        out.connect("clicked", lambda *_a: (self.dialog.close(), self.sign_out()))
        foot.pack_start(out, False, False, 0)
        cancel = sysdialog.button("Cancel")
        cancel.connect("clicked", lambda *_a: self.dialog.close())
        foot.pack_end(cancel, False, False, 0)
        box.pack_start(foot, False, False, 0)
        self.dialog.set_content(box)
        self.dialog.present(focus=first)

    @staticmethod
    def tile(icon, label):
        from gi.repository import Gtk
        b = Gtk.Button()
        b.get_style_context().add_class("kite-power-tile")
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, valign=Gtk.Align.CENTER)
        image = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.DND)
        image.set_pixel_size(28)
        inner.pack_start(image, False, False, 0)
        inner.pack_start(Gtk.Label(label=label), False, False, 0)
        b.add(inner)
        return b

    def choose(self, cmd):
        if self.dialog is not None:
            self.dialog.close()
        self.run(cmd)


_part = None


def start(app):
    global _part
    _part = PowerButton(app).start()
    return _part


def stop(_app):
    if _part is not None:
        _part.stop()


if __name__ == "__main__":
    from . import app as shell_app
    sys.exit(shell_app.run_alone("power"))
