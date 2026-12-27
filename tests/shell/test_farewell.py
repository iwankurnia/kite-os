"""From the desktop, or the login page, to the shutdown screen without a gap (kiteshell/farewell.py, kitelock/leaving.py,
kite-farewell.service). What it looks like was filmed in a virtual machine; here: who waits for whom, and for how long."""
import os
import sys

import pytest

gi = pytest.importorskip("gi")
from gi.repository import GLib  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SHELL = os.path.join(ROOT, "packages", "kite-shell", "usr", "lib", "kite", "shell")
sys.path.insert(0, SHELL)
from kiteshell import farewell  # noqa: E402

SYSTEMD = os.path.join(ROOT, "packages", "kite-shell", "usr", "lib", "systemd", "system")


class Fds:
    def __init__(self):
        self.r, self.w = os.pipe()

    def steal_fds(self):
        return [self.w]

    def given_back(self):
        """logind sees the other end closed."""
        os.set_blocking(self.r, False)
        try:
            return os.read(self.r, 1) == b""
        except BlockingIOError:
            return False


class Bus:
    """logind, as far as it is asked."""

    def __init__(self):
        self.asked, self.fds, self.gone = [], [], []

    def signal_subscribe(self, _sender, _iface, name, _path, _arg, _flags, handler):
        assert name == "PrepareForShutdown"
        self.tell = lambda on: handler(self, "", "", "", name, GLib.Variant("(b)", (on,)))
        return 7

    def signal_unsubscribe(self, handler):
        self.gone.append(handler)

    def call_with_unix_fd_list(self, _name, _path, _iface, method, params, _reply, _flags, _timeout, _list, _cancel, done):
        assert method == "Inhibit"
        self.asked.append(params.unpack())
        self.fds.append(Fds())
        done(self, None)

    def call_with_unix_fd_list_finish(self, _result):
        return None, self.fds[-1]


class Screen:
    def __init__(self, picture=True, after=3):
        self.picture, self.after, self.did = picture, after, []

    def show(self):
        self.did.append("show")
        return self.picture

    def covered(self):
        self.after -= 1
        return self.after <= 0

    def back(self):
        self.did.append("back")


def turn(ms):
    loop = GLib.MainLoop()
    GLib.timeout_add(ms, loop.quit)
    loop.run()


def test_the_computer_waits_until_the_screen_is_covered():
    bus, screen = Bus(), Screen()
    farewell.Farewell(bus, screen)
    assert bus.asked[0][0] == "shutdown" and bus.asked[0][3] == "delay"       # a block would refuse the shutdown
    bus.tell(True)
    assert screen.did == ["show"] and not bus.fds[0].given_back()
    turn(150)
    assert bus.fds[0].given_back()


def test_no_picture_or_a_fault_holds_nobody_up():
    bus = Bus()
    farewell.Farewell(bus, Screen(picture=False))
    bus.tell(True)
    assert bus.fds[0].given_back()

    class Broken(Screen):
        def show(self):
            raise RuntimeError("no compositor")
    bus = Bus()
    farewell.Farewell(bus, Broken())
    bus.tell(True)
    assert bus.fds[0].given_back()


def test_a_screen_that_is_never_covered_holds_it_up_for_a_moment_only(monkeypatch):
    monkeypatch.setattr(farewell, "WAIT", 90)
    bus = Bus()
    farewell.Farewell(bus, Screen(after=10 ** 6))
    bus.tell(True)
    turn(300)
    assert bus.fds[0].given_back()
    assert farewell.WAIT <= 5000                        # logind itself waits no longer than that


def test_called_off_the_desktop_is_back_and_it_waits_again_next_time():
    bus, screen = Bus(), Screen(after=1)
    farewell.Farewell(bus, screen)
    bus.tell(True)
    turn(80)
    bus.tell(False)
    assert screen.did == ["show", "back"] and len(bus.asked) == 2 and not bus.fds[1].given_back()


def test_stopped_it_keeps_nothing():
    bus = Bus()
    held = farewell.Farewell(bus, Screen())
    held.stop()
    assert bus.fds[0].given_back() and bus.gone == [7]


def test_the_console_is_kept_quiet_by_a_service_of_every_way_out():
    for way in ("poweroff", "reboot", "halt", "kexec"):
        link = os.path.join(SYSTEMD, way + ".target.wants", "kite-farewell.service")
        assert os.path.islink(link) and os.path.exists(link)
    with open(os.path.join(SYSTEMD, "kite-farewell.service"), encoding="utf-8") as f:
        unit = f.read()
    assert "DefaultDependencies=no" in unit                     # else the shutdown itself would stop it at once
    assert "--until-off" in unit and "boot-%%ux%%u.cover" in unit and "User=_greetd" in unit and "ExecStart=-" in unit


def test_the_login_page_fades_into_the_picture(tmp_path):
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, Gtk
    if not Gtk.init_check([])[0]:
        pytest.skip("no display")
    cairo = pytest.importorskip("cairo")
    from kitelock import cover, leaving
    top, page = Gtk.Window(), Gtk.Overlay()
    page.add(Gtk.Label(label="the page"))
    top.add(page)
    top.set_default_size(300, 200)
    left = leaving.Leaving(page, str(tmp_path))
    top.show_all()
    turn(120)
    assert not left.get_visible() and left.show() is False      # no picture for this screen: the page stays
    monitor = Gdk.Display.get_default().get_monitor_at_window(page.get_window()).get_geometry()
    still = cairo.ImageSurface(cairo.FORMAT_RGB24, monitor.width, monitor.height)
    ring = cairo.ImageSurface(cairo.FORMAT_RGB24, 8, 8)
    assert cover.write(cover.path("boot", monitor.width, monitor.height, str(tmp_path)), monitor.width, monitor.height, still, (1, 1, 8, 8), [ring])
    assert left.show() is True and not left.covered()
    turn(700)
    assert left.covered()
    left.back()
    assert not left.get_visible() and not left.covered()
    top.destroy()
