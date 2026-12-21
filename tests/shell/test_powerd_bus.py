"""kite-powerd on a private session bus, the way apps reach it: org.kiteos.Power1,
org.freedesktop.ScreenSaver, the impl.portal.Inhibit back end (alone, and
behind the real xdg-desktop-portal), holds dropped with their connection,
WakeAt, and idle.conf followed live. No compositor (the daemon then keeps
only its keep-alive service) and no system bus (KITE_POWERD_SYSTEM_BUS=none):
logind, UPower and the screen are left out; kite-shell-config, kite-lock and
the backlight are stand-ins."""
import os
import shutil
import subprocess
import sys
import time

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SHELL = os.path.abspath(os.path.join(HERE, "..", "..", "packages", "kite-shell", "usr", "lib", "kite", "shell"))
sys.path.insert(0, SHELL)
PKG = os.path.abspath(os.path.join(SHELL, "..", "..", "..", ".."))
PORTALS = os.path.join(PKG, "usr", "share", "xdg-desktop-portal")
POWERD = os.path.join(SHELL, "kite-powerd")
NAME, PATH = "org.kiteos.Power1", "/org/kiteos/Power1"

gi = pytest.importorskip("gi")
from gi.repository import Gio, GLib  # noqa: E402

pytestmark = pytest.mark.skipif(not shutil.which("dbus-daemon"), reason="needs dbus-daemon")


class World:
    def __init__(self, tmp_path):
        self.tmp = tmp_path
        (tmp_path / "config" / "kite").mkdir(parents=True)
        fake = tmp_path / "fake"
        fake.mkdir()
        (fake / "kite-shell-config").write_text('#!/bin/sh\n[ "$1" = get ] && echo 300\nexit 0\n')
        (fake / "kite-lock").write_text('#!/bin/sh\necho locked >> "%s"\n' % (tmp_path / "locks"))
        for f in ("kite-shell-config", "kite-lock"):
            os.chmod(str(fake / f), 0o755)
        (tmp_path / "cmdline").write_text("root=UUID=x quiet\n")
        self.bus_proc = subprocess.Popen(["dbus-daemon", "--session", "--nofork", "--print-address"],
                                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        self.address = self.bus_proc.stdout.readline().strip()
        self.env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "DBUS_SESSION_BUS_ADDRESS": self.address,
                    "XDG_CONFIG_HOME": str(tmp_path / "config"), "XDG_RUNTIME_DIR": str(tmp_path),
                    "XDG_CACHE_HOME": str(tmp_path / "cache"), "XDG_STATE_HOME": str(tmp_path / "state"),
                    "KITE_POWERD_SYSTEM_BUS": "none", "KITE_SHELL_CONFIG": str(fake / "kite-shell-config"),
                    "KITE_LOCK": str(fake / "kite-lock"), "KITE_BACKLIGHT_DIR": str(tmp_path / "no-backlight"),
                    "KITE_SYS": str(tmp_path / "no-sys"), "KITE_CMDLINE": str(tmp_path / "cmdline"),
                    "KITE_POWER_STATE": str(tmp_path / "power"), "GIO_USE_VFS": "local", "LANG": "C.UTF-8",
                    "XDG_CURRENT_DESKTOP": "KiteOS"}
        self.procs = [self.bus_proc]
        self.daemon = self.start([sys.executable, POWERD, "--no-guard"])
        self.conns = []
        self.bus = self.connect()
        assert self.wait(lambda: self.has_owner(NAME)), "kite-powerd did not come up"

    def start(self, argv):
        proc = subprocess.Popen(argv, env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        self.procs.append(proc)
        return proc

    def connect(self):
        conn = Gio.DBusConnection.new_for_address_sync(
            self.address, Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,
            None, None)
        self.conns.append(conn)
        return conn

    @staticmethod
    def wait(test, seconds=10):
        end = time.time() + seconds
        ctx = GLib.MainContext.default()
        while time.time() < end:
            while ctx.pending():
                ctx.iteration(False)
            if test():
                return True
            time.sleep(0.05)
        return False

    def has_owner(self, name):
        return self.call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "NameHasOwner",
                         GLib.Variant("(s)", (name,)), "(b)")[0]

    def call(self, dest, path, iface, method, args=None, reply=None, conn=None):
        answer = (conn or self.bus).call_sync(dest, path, iface, method, args,
                                              GLib.VariantType.new(reply) if reply else None,
                                              Gio.DBusCallFlags.NONE, 5000, None)
        return answer.unpack() if answer is not None else None

    def power(self, method, args=None, reply=None, conn=None):
        return self.call(NAME, PATH, NAME, method, args, reply, conn)

    def prop(self, name):
        return self.call(NAME, PATH, "org.freedesktop.DBus.Properties", "Get", GLib.Variant("(ss)", (NAME, name)),
                         "(v)")[0]

    def holders(self):
        return [(kind, app, reason) for _c, kind, app, reason, _d in self.prop("Holders")]

    def close(self):
        for conn in self.conns:
            try:
                conn.close_sync(None)
            except GLib.Error:
                pass
        for proc in reversed(self.procs):
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


@pytest.fixture
def world(tmp_path):
    w = World(tmp_path)
    try:
        yield w
    finally:
        w.close()


def test_keep_screen_on_and_release(world):
    cookie = world.power("KeepScreenOn", GLib.Variant("(ss)", ("org.kiteos.Video", "Playing a video")), "(u)")[0]
    assert cookie > 0 and world.holders() == [("screen", "org.kiteos.Video", "Playing a video")]
    assert world.prop("State") == "active"
    other = world.connect()
    world.power("Release", GLib.Variant("(u)", (cookie,)), conn=other)       # not its own: nothing
    assert len(world.holders()) == 1
    world.power("Release", GLib.Variant("(u)", (cookie,)))
    assert world.holders() == []


def test_a_crashed_app_keeps_nothing_awake(world):
    app = world.connect()
    world.power("StayAwake", GLib.Variant("(ss)", ("org.kiteos.Files", "Copying")), "(u)", conn=app)
    world.call("org.freedesktop.ScreenSaver", "/ScreenSaver", "org.freedesktop.ScreenSaver", "Inhibit",
               GLib.Variant("(ss)", ("firefox", "video-playing")), "(u)", conn=app)
    assert sorted(world.holders()) == [("awake", "org.kiteos.Files", "Copying"),
                                       ("screen", "firefox", "video-playing")]
    app.close_sync(None)
    assert world.wait(lambda: world.holders() == [])


def test_screensaver_interface(world):
    ss = ("org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver", "org.freedesktop.ScreenSaver")
    cookie = world.call(*ss, "Inhibit", GLib.Variant("(ss)", ("mpv", "")), "(u)")[0]
    assert world.holders() == [("screen", "mpv", "")]
    assert world.call(*ss, "GetActive", None, "(b)") == (False,)
    world.call(*ss, "SimulateUserActivity")
    world.call(*ss, "UnInhibit", GLib.Variant("(u)", (cookie,)))
    assert world.holders() == []


def test_portal_back_end_maps_flags_and_closes(world):
    portal = ("org.freedesktop.impl.portal.desktop.kitepower", "/org/freedesktop/portal/desktop",
              "org.freedesktop.impl.portal.Inhibit")
    handle = "/org/freedesktop/portal/desktop/request/1_9/t1"
    world.call(*portal, "Inhibit", GLib.Variant("(ossua{sv})", (handle, "org.example.Flat", "", 12 | 1,
                                                                {"reason": GLib.Variant("s", "Downloading")})))
    assert sorted(world.holders()) == [("screen", "org.example.Flat", "Downloading"),
                                       ("suspend", "org.example.Flat", "Downloading")]
    world.call(portal[0], handle, "org.freedesktop.impl.portal.Request", "Close")
    assert world.holders() == []
    session = "/org/freedesktop/portal/desktop/session/1_9/m"
    assert world.call(*portal, "CreateMonitor", GLib.Variant("(ooss)", (handle + "m", session, "app", "")),
                      "(u)") == (0,)
    version = world.call(portal[0], session, "org.freedesktop.DBus.Properties", "Get",
                         GLib.Variant("(ss)", ("org.freedesktop.impl.portal.Session", "version")), "(v)")[0]
    assert version == 1
    world.call(portal[0], session, "org.freedesktop.impl.portal.Session", "Close")


def test_wake_at_a_passed_time_comes_at_once(world):
    got = []
    world.bus.signal_subscribe(NAME, NAME, "Wake", PATH, None, Gio.DBusSignalFlags.NONE,
                               lambda *a: got.append(a[5].unpack()[0]))
    cookie = world.power("WakeAt", GLib.Variant("(stus)", ("mail", int(time.time()) - 5, 0, "check")), "(u)")[0]
    assert world.wait(lambda: got == [cookie], 5)
    assert world.holders() == []
    later = world.power("WakeAt", GLib.Variant("(stus)", ("mail", int(time.time()) + 3600, 600, "x")), "(u)")[0]
    rows = world.power("ListHolders", None, "(a(ussst))")[0]
    assert [r[0] for r in rows] == [later] and rows[0][1] == "wake" and rows[0][4] >= time.time() + 3600


def test_settings_changes_count_without_a_restart(world):
    assert world.prop("Plan")["lock"] == 600 and world.prop("Plan")["dim"] == 120
    (world.tmp / "config" / "kite" / "idle.conf").write_text("LOCK_AFTER=120\nDIM_ON_BATTERY=0\n")
    assert world.wait(lambda: world.prop("Plan")["lock"] == 120 and world.prop("Plan")["dim"] == 0)
    (world.tmp / "power").write_text("saving\n")
    (world.tmp / "config" / "kite" / "idle.conf").write_text("DIM_ON_BATTERY=0\n")
    world.power("Reload")
    assert world.prop("Plan")["lock"] == 300                 # Battery saver's default
    assert world.daemon.poll() is None


def test_the_newest_daemon_takes_over(world):
    """A daemon left over from an ended session must not keep the next
    session's from running: the newest takes the names, the old one ends
    (status 3, which its guard does not restart)."""
    second = world.start([sys.executable, POWERD, "--no-guard"])
    assert world.wait(lambda: world.daemon.poll() is not None)
    assert world.daemon.returncode == 3 and second.poll() is None
    assert world.has_owner(NAME) and world.prop("State") == "active"


def test_a_crashed_daemon_hands_its_holds_to_the_next(world):
    app = world.connect()
    cookie = world.power("KeepScreenOn", GLib.Variant("(ss)", ("org.kiteos.Video", "Playing a video")), "(u)",
                         conn=app)[0]
    gone = world.connect()
    world.power("StayAwake", GLib.Variant("(ss)", ("org.kiteos.Files", "Copying")), "(u)", conn=gone)
    world.daemon.kill()                                       # a crash: no clean end
    world.daemon.wait(timeout=5)
    gone.close_sync(None)                                     # this app left meanwhile
    world.daemon = world.start([sys.executable, POWERD, "--no-guard"])
    assert world.wait(lambda: world.has_owner(NAME))
    assert world.wait(lambda: world.holders() == [("screen", "org.kiteos.Video", "Playing a video")])
    world.power("Release", GLib.Variant("(u)", (cookie,)), conn=app)      # the old cookie still works
    assert world.holders() == []


def test_wake_at_in_milliseconds_is_refused_not_kept(world):
    millis = int(time.time() * 1000)
    with pytest.raises(GLib.Error) as err:
        world.power("WakeAt", GLib.Variant("(stus)", ("mail", millis, 0, "check")), "(u)")
    assert "InvalidArgs" in str(err.value)
    with pytest.raises(GLib.Error):
        world.power("WakeAt", GLib.Variant("(stus)", ("mail", int(time.time()), 10 ** 9, "x")), "(u)")
    assert world.holders() == [] and world.daemon.poll() is None
    assert world.power("ListHolders", None, "(a(ussst))")[0] == []


def test_portal_holds_are_all_or_none_and_limited_per_app(world):
    portal = ("org.freedesktop.impl.portal.desktop.kitepower", "/org/freedesktop/portal/desktop",
              "org.freedesktop.impl.portal.Inhibit")
    from kiteshell import keepalive
    for n in range(keepalive.MAX_PER_APP - 1):
        world.call(*portal, "Inhibit", GLib.Variant("(ossua{sv})", ("/org/freedesktop/portal/desktop/request/1_1/a%d" % n,
                                                                    "org.example.Loop", "", 8, {})))
    assert len(world.holders()) == keepalive.MAX_PER_APP - 1
    with pytest.raises(GLib.Error) as err:                    # screen + suspend: one would fit, so neither
        world.call(*portal, "Inhibit", GLib.Variant("(ossua{sv})", ("/org/freedesktop/portal/desktop/request/1_1/z",
                                                                    "org.example.Loop", "", 12, {})))
    assert "LimitsExceeded" in str(err.value)
    assert len(world.holders()) == keepalive.MAX_PER_APP - 1
    world.call(*portal, "Inhibit", GLib.Variant("(ossua{sv})", ("/org/freedesktop/portal/desktop/request/1_1/o",
                                                                "org.example.Other", "", 12, {})))
    assert len(world.holders()) == keepalive.MAX_PER_APP + 1    # another app still can


@pytest.mark.skipif(not os.path.exists("/usr/libexec/xdg-desktop-portal"), reason="needs xdg-desktop-portal")
def test_the_real_portal_reaches_the_back_end(world, tmp_path):
    portals = tmp_path / "portals"
    portals.mkdir()
    shutil.copy(os.path.join(PORTALS, "portals", "kite-power.portal"), str(portals))
    shutil.copy(os.path.join(PORTALS, "kiteos-portals.conf"), str(portals))
    env = dict(world.env, XDG_DESKTOP_PORTAL_DIR=str(portals))
    proc = subprocess.Popen(["/usr/libexec/xdg-desktop-portal", "-r"], env=env, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)
    world.procs.append(proc)
    assert world.wait(lambda: world.has_owner("org.freedesktop.portal.Desktop"))
    app = world.connect()
    handle = world.call("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop",
                        "org.freedesktop.portal.Inhibit", "Inhibit",
                        GLib.Variant("(sua{sv})", ("", 8, {"reason": GLib.Variant("s", "Presenting")})), "(o)",
                        conn=app)[0]
    assert handle and world.wait(lambda: [h[0] for h in world.holders()] == ["screen"])
    assert world.holders()[0][2] == "Presenting"
    app.close_sync(None)                                      # the app goes: the portal closes the request
    assert world.wait(lambda: world.holders() == [])


# ------------------------------------------- a session that is ending --
class SilentCompositor:
    """A Wayland socket that accepts and never answers (a compositor busy
    shutting down), its lock file held as a live one holds it."""

    def __init__(self, runtime, name="wayland-silent"):
        import fcntl
        import socket
        self.name = name
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.bind(os.path.join(str(runtime), name))
        self.sock.listen(4)
        self.lock = os.open(os.path.join(str(runtime), name + ".lock"), os.O_RDWR | os.O_CREAT, 0o600)
        fcntl.flock(self.lock, fcntl.LOCK_EX)

    def close(self):
        os.close(self.lock)
        self.sock.close()


def test_no_daemon_without_its_compositor(tmp_path):
    """The compositor gone (sign-out): end at once, take no name. One that
    does not answer: end within the time limit (status 1, the guard looks
    again), take no name either."""
    w = World(tmp_path)
    try:
        env = dict(w.env, WAYLAND_DISPLAY="wayland-gone")
        gone = subprocess.run([sys.executable, POWERD, "--no-guard"], env=env, timeout=30,
                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        assert gone.returncode == 0 and "has gone" in gone.stderr
        silent = SilentCompositor(tmp_path)
        try:
            began = time.time()
            stuck = subprocess.run([sys.executable, POWERD, "--no-guard"], env=dict(w.env, WAYLAND_DISPLAY=silent.name),
                                   timeout=30, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
            assert stuck.returncode == 1 and time.time() - began < 15, stuck.stderr
        finally:
            silent.close()
        assert w.daemon.poll() is None                        # the first one (no Wayland) kept its names
    finally:
        w.close()
