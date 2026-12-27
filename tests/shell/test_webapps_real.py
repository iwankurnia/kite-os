"""Web Apps, what the shell's Keeper asks of the world (kiteshell/webapps.py,
Real): the compositor's events and orders, against webapps_compositor.py, and
what is known of a browser that has gone."""
import os
import signal
import subprocess
import sys
import time

import pytest

pytest.importorskip("gi")
from gi.repository import GLib  # noqa: E402

from webapps_common import home, record  # noqa: E402
from webapps_compositor import Compositor  # noqa: E402
from kiteshell import webapps, wf  # noqa: E402
from kitewebapps import brave, store  # noqa: E402


class Ear:
    """Stands for the Keeper."""

    def __init__(self):
        self.heard = []

    def seen(self, views, away, keep):
        self.heard.append(("seen", [v["app_id"] for v in views], [v["app_id"] for v in away], keep))

    def is_being_made(self, view):
        self.heard.append(("made", view["app_id"]))

    def mapped(self, view):
        self.heard.append(("mapped", view["app_id"], view["pid"], view["asks"]))

    def unmapped(self, view):
        self.heard.append(("unmapped", view["id"]))

    def titled(self, view):
        self.heard.append(("titled", view["title"]))

    def changed_away(self, away):
        self.heard.append(("away", [(v["id"], v["asks"]) for v in away]))


@pytest.fixture
def world(tmp_path, monkeypatch):
    home(tmp_path, monkeypatch)
    monkeypatch.setenv("WAYFIRE_SOCKET", str(tmp_path / "way.socket"))
    monkeypatch.setattr(wf, "_line", wf.Line())             # (the one connection for orders: the test before had its own)
    c = Compositor(str(tmp_path / "way.socket"))
    c.leave = str(tmp_path / "leave")
    c.real = webapps.Real()
    yield c
    c.real.unwatch()
    c.end()


def turn(until, seconds=5):
    end = time.monotonic() + seconds
    while not until():
        assert time.monotonic() < end, "it did not happen"
        while GLib.MainContext.default().iteration(False):
            pass
        time.sleep(0.01)


def show(world, app_id="brave-a.example__-Default", pid=1):
    return world.open(app_id=app_id, title="A", pid=pid, leave=world.leave)


def test_windows_come_to_the_keepers_ears(world):
    ear, real = Ear(), world.real
    show(world, "x")
    assert real.watch(ear) is True
    assert ear.heard == [("seen", ["x"], [], [])]
    number = show(world)
    turn(lambda: ("mapped", "brave-a.example__-Default", 1, False) in ear.heard)
    real.order("kite-away/put", view_id=number)
    turn(lambda: ("away", [(number, False)]) in ear.heard)
    for sign in ("asks", "popup"):
        world.sign(number, **{sign: True})
        turn(lambda: ear.heard[-1] == ("away", [(number, True)]))
        world.sign(number)
        turn(lambda: ear.heard[-1] == ("away", [(number, False)]))
    world.tell("window-rules/events/watch", {"event": "view-app-id-changed", "view": dict(world.views[number], mapped=False)})
    turn(lambda: ("made", "brave-a.example__-Default") in ear.heard)
    world.tell("window-rules/events/watch", {"event": "view-title-changed", "view": dict(world.views[number], title="B")})
    turn(lambda: ("titled", "B") in ear.heard)
    assert sorted(real.windows_of(1)) == [("brave-a.example__-Default", "A"), ("x", "A")] and real.windows_of(2) == []
    world.close(number)
    turn(lambda: ("unmapped", number) in ear.heard)


def test_a_window_that_is_only_being_made_can_have_sent_a_message(world):
    with world.lock:
        world.views[5] = {"id": 5, "app-id": "brave-a.example__-Default", "title": "", "pid": 1, "role": "toplevel", "mapped": False, "leave": world.leave}
    assert world.real.windows_of(1) == [("brave-a.example__-Default", "")]


def test_a_compositor_from_before_the_update(world):
    world.able = False
    assert world.real.watch(Ear()) is False


def test_the_pages_question_closes_before_its_window(world):
    """Else "Save as" of a page that nobody saw comes up on the screen."""
    world.question = True
    world.expected["brave-a.example__-Default"] = time.monotonic() + 5
    number = show(world)
    assert 900 in world.away
    world.real.watch(Ear())
    world.real.order("kite-away/close", view_id=number)
    turn(lambda: world.views == {})
    assert [d["view_id"] for m, d in world.log if m == "kite-away/close"] == [900, number]


def test_how_fresh_the_browser_is(world, tmp_path, monkeypatch):
    program = tmp_path / "chromium"
    program.write_text("x")
    monkeypatch.setattr(brave, "find", lambda: str(program))
    assert world.real.fresh() < 5
    monkeypatch.setattr(world.real, "now", lambda: time.time() + 3600)
    assert world.real.fresh() > 3500 and not world.real.is_brave()
    program.unlink()
    assert world.real.fresh() is None
    monkeypatch.setattr(brave, "find", lambda: None)
    assert world.real.fresh() is None


@pytest.mark.parametrize("going", [True, False])
def test_whether_the_computer_is_being_switched_off(world, monkeypatch, going):
    from gi.repository import Gio
    asked = []

    class Bus:
        def call_sync(self, *what):
            asked.append(what[4].unpack())
            return GLib.Variant("(v)", (GLib.Variant("b", going),))
    monkeypatch.setattr(Gio, "bus_get_sync", lambda *_a: Bus())
    assert world.real.leaving() is going and asked == [("org.freedesktop.login1.Manager", "PreparingForShutdown")]


def test_what_is_known_of_a_browser_that_has_gone(world):
    assert world.real.by_hand(77) == ""
    for words, told in (("", "ended"), ("again", "again")):
        store.write(os.path.join(store.run_dir(), "77.ended"), words)
        assert world.real.by_hand(77) == told and world.real.by_hand(77) == ""
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    gone = []
    assert world.real.follow(p.pid, lambda: gone.append(1))
    p.send_signal(signal.SIGKILL)
    turn(lambda: gone == [1])
    p.wait()
    assert not world.real.follow(p.pid, lambda: None)


def test_whether_somebody_checks_and_who_asked_for_a_window(world):
    import fcntl
    from kitewebapps import away
    assert not world.real.checking()
    os.makedirs(store.run_dir(), exist_ok=True)
    with open(os.path.join(store.run_dir(), "checks.lock"), "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        assert world.real.checking()
    assert not world.real.checking()
    away.is_opening("chat1", "unseen")
    assert not world.real.asked_for("chat1")
    away.is_opening("chat1", "person")
    assert world.real.asked_for("chat1") and not world.real.asked_for("chat1")          # one window for one click
    away.is_opening("chat1", "person")
    os.utime(away._note("chat1"), (1, 1))
    assert not world.real.asked_for("chat1")


def test_a_program_of_ours_runs_and_says_how_it_ended(world):
    codes = []
    assert world.real.start([sys.executable, "-c", "raise SystemExit(3)"], codes.append) > 0
    turn(lambda: codes == [3])
    assert world.real.start(["/nowhere"], codes.append) == 0


def test_in_use_goes_by_the_person(world, monkeypatch):
    monkeypatch.setattr(brave, "person_in_use", lambda: "Profile 1")
    assert not world.real.in_use(record(store)) and world.real.in_use(record(store, brave="Profile 1"))
    assert world.real.in_use(record(store, profile=store.new_profile("Work")["id"]))
