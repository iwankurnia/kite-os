"""The sounds of a USB device going in and coming out (owner, 2026-12-30), as
Windows has them: any device, not only sticks (kiteshell/drives.py shows the
card for those). The sounds themselves are kiteshell/sounds.py.

What counts is a device somebody plugged in, not the computer's own: its
camera, Bluetooth and fingerprint reader are USB devices too, and come and go
with flight mode and sleep. The kernel says which port is which ("removable"
in sysfs): a device is an outside one when its port, or the port of a hub on
the way to it, is "removable"; its own when it is "fixed". Where the firmware
does not say ("unknown"), what was there when the shell started counts as the
computer's own, and everything else as plugged in.

A hub or a dock with six devices makes one sound (sounds.GAP_S). Around sleep
there is none: devices are found again when the computer wakes (AWAKE_S).

It listens to udev through libudev itself (ctypes; the library is part of
every Debian, a GObject one would be a new package), with a filter in the
kernel for USB devices only: the shell is not woken by anything else.

Costs: one socket, asleep until a USB device comes or goes; none at all while
the sound is switched off.
"""
import ctypes
import glob
import os
import sys
import time

from . import shellconf, sounds

SYSFS = "/sys/bus/usb/devices"
KEY = sounds.EVENTS["device-added"][0]
AWAKE_S = 8.0                   # after waking: devices come back, none was plugged in


def log(text):
    print("kiteshell.devicesounds: %s" % text, file=sys.stderr, flush=True)


# ------------------------------------------------------------- pure logic --
def read(path):
    try:
        with open(path, encoding="ascii", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return ""


def port(path):
    """"removable", "fixed" or "unknown" for the device at PATH (its real
    sysfs folder): removable when any port on the way to it is."""
    own = read(os.path.join(path, "removable")) or "unknown"
    at, words = path, []
    while os.path.exists(os.path.join(at, "idVendor")):
        words.append(read(os.path.join(at, "removable")))
        at = os.path.dirname(at)
    return "removable" if "removable" in words else own if own == "fixed" else "unknown"


def same_device(path):
    """What tells a device on a port from another one there."""
    return read(os.path.join(path, "idVendor")), read(os.path.join(path, "idProduct"))


class Known:
    """Which USB devices are there, and which of them make a sound."""

    def __init__(self, port=port, identity=same_device):
        self.port, self.identity = port, identity
        self.outside = {}                       # path: does it make a sound
        self.own = {}                           # there at the start on a port that does not say: path: identity

    def begin(self, paths):
        for path in paths:
            where = self.port(path)
            self.outside[path] = where == "removable"
            if where == "unknown":
                self.own[path] = self.identity(path)

    def added(self, path):
        """A device came: the event to sound, or None."""
        if path in self.outside:                # it was there already
            return None
        where = self.port(path)
        ours = where == "fixed" or where == "unknown" and path in self.own and self.own[path] == self.identity(path)
        self.outside[path] = not ours
        return None if ours else "device-added"

    def removed(self, path):
        return "device-removed" if self.outside.pop(path, False) else None


def present(folder=SYSFS):
    """The real folders of the USB devices there now (not their interfaces)."""
    return [os.path.realpath(p) for p in glob.glob(os.path.join(folder, "*"))
            if os.path.exists(os.path.join(p, "idVendor"))]


# ----------------------------------------------------------------- libudev --
class Udev:
    """USB devices coming and going, from udev: FD to wait on, events() to read."""

    def __init__(self):
        lib = self.lib = ctypes.CDLL("libudev.so.1", use_errno=True)
        pointer, text = ctypes.c_void_p, ctypes.c_char_p
        for name, answer, takes in (
                ("udev_new", pointer, []), ("udev_unref", pointer, [pointer]),
                ("udev_monitor_new_from_netlink", pointer, [pointer, text]),
                ("udev_monitor_unref", pointer, [pointer]),
                ("udev_monitor_filter_add_match_subsystem_devtype", ctypes.c_int, [pointer, text, text]),
                ("udev_monitor_enable_receiving", ctypes.c_int, [pointer]),
                ("udev_monitor_get_fd", ctypes.c_int, [pointer]),
                ("udev_monitor_receive_device", pointer, [pointer]),
                ("udev_device_get_action", text, [pointer]), ("udev_device_get_syspath", text, [pointer]),
                ("udev_device_unref", pointer, [pointer])):
            function = getattr(lib, name)
            function.restype, function.argtypes = answer, takes
        self.udev = lib.udev_new()
        self.monitor = lib.udev_monitor_new_from_netlink(self.udev, b"udev") if self.udev else None
        if not self.monitor or \
                lib.udev_monitor_filter_add_match_subsystem_devtype(self.monitor, b"usb", b"usb_device") < 0 or \
                lib.udev_monitor_enable_receiving(self.monitor) < 0:
            self.close()
            raise OSError("udev does not answer")
        self.fd = lib.udev_monitor_get_fd(self.monitor)

    def events(self):
        """[(action, sysfs path)] that wait to be read."""
        out = []
        while len(out) < 200:
            device = self.lib.udev_monitor_receive_device(self.monitor)
            if not device:
                break
            action, path = self.lib.udev_device_get_action(device), self.lib.udev_device_get_syspath(device)
            self.lib.udev_device_unref(device)
            if action and path:
                out.append((action.decode(errors="replace"), path.decode(errors="replace")))
        return out

    def close(self):
        if self.monitor:
            self.lib.udev_monitor_unref(self.monitor)
        if self.udev:
            self.lib.udev_unref(self.udev)
        self.monitor = self.udev = None


# ---------------------------------------------------------------- the part --
class DeviceSounds:
    def __init__(self, source=Udev, play=sounds.play, there=present, clock=time.monotonic):
        self.make, self.play, self.there, self.clock = source, play, there, clock
        self.source = self.known = None
        self.watch = 0
        self.asleep, self.quiet_until = False, 0.0

    def follow(self, values):
        """Listen while the sound is switched on, and only then."""
        on = sounds.is_on(values, sounds.MASTER) and sounds.is_on(values, KEY)
        if on and self.source is None:
            self.listen()
        elif not on and self.source is not None:
            self.stop()

    def listen(self):
        from gi.repository import GLib
        try:
            self.source = self.make()
        except (OSError, AttributeError) as e:
            log("no sounds for devices: %s" % e)
            return
        self.known = Known()
        self.known.begin(self.there())
        self.watch = GLib.io_add_watch(self.source.fd, GLib.PRIORITY_DEFAULT,
                                       GLib.IOCondition.IN | GLib.IOCondition.ERR | GLib.IOCondition.HUP, self.ready)

    def ready(self, _fd, condition):
        from gi.repository import GLib
        if not condition & GLib.IOCondition.IN:
            log("udev has gone")
            self.watch = 0
            self.stop()
            return False
        self.take(self.source.events())
        return True

    def take(self, events):
        for action, path in events:
            what = self.known.added(path) if action == "add" else \
                self.known.removed(path) if action == "remove" else None
            if what and not self.asleep and self.clock() >= self.quiet_until:
                self.play(what)

    def sleep(self, going):
        """logind: the computer goes to sleep (True), or has woken."""
        self.asleep = bool(going)
        if not going:
            self.quiet_until = self.clock() + AWAKE_S

    def stop(self):
        if self.watch:
            from gi.repository import GLib
            GLib.source_remove(self.watch)
            self.watch = 0
        if self.source is not None:
            self.source.close()
            self.source = self.known = None


_part = None


def _changed(keys):
    if _part is not None and keys & {sounds.MASTER, KEY}:
        _part.follow(shellconf.values())


def start(_app):
    global _part
    from gi.repository import Gio, GLib
    _part = DeviceSounds()
    shellconf.watch(_changed)
    _part.follow(shellconf.values())
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        bus.signal_subscribe("org.freedesktop.login1", "org.freedesktop.login1.Manager", "PrepareForSleep",
                             "/org/freedesktop/login1", None, Gio.DBusSignalFlags.NONE,
                             lambda _c, _s, _p, _i, _n, params: _part.sleep(params.unpack()[0]))
    except GLib.Error as e:
        log("sleep is not heard of: %s" % e.message)
    return _part


def stop(_app):
    shellconf.unwatch(_changed)
    if _part is not None:
        _part.stop()
