"""Web apps in the background, the shell's part (kiteshell/webapps.py): one
waker for all, one check at a time, what is cut off made again, connections
that come back. A pretended world: no processes, no clock."""
import json
import os

import pytest

from webapps_common import home, record
from kiteshell import checkin, webapps
from kitewebapps import lock, store

NOON = 1_800_000_000


class World:
    def __init__(self):
        self.time, self.jobs, self.timers, self.number = NOON, [], {}, 0
        self.started, self.running, self.signals, self.followed = [], {}, [], []
        self.net, self.is_saving, self.has_browser = (True, False, False), False, True

    def now(self):
        return self.time

    def at(self, when, window, callback):
        job = (checkin.snap(when, window, checkin.grid_for("saving" if self.is_saving else "")), callback)
        self.jobs.append(job)
        return job

    def cancel(self, job):
        if job in self.jobs:
            self.jobs.remove(job)

    def after(self, seconds, callback):
        self.number += 1
        self.timers[self.number] = (self.time + seconds, callback)
        return self.number

    def forget(self, timer):
        self.timers.pop(timer, None)

    def start(self, argv, done):
        self.number += 1
        pid = 100000 + self.number
        self.started.append((self.time, argv[1], argv[2]))
        self.running[pid] = (argv[1], argv[2], done)
        return pid

    def follow(self, pid, done):
        self.followed.append((pid, done))
        return True

    def signal(self, pid, sig):
        self.signals.append((pid, sig))

    def network(self):
        return self.net

    def saving(self):
        return self.is_saving

    def browser(self):
        return self.has_browser

    # ---- the test's hands
    def go(self, seconds):
        """Time passes; what comes due happens."""
        end = self.time + seconds
        while True:
            due = [(when, 0, job) for job in self.jobs for when in [job[0]]] + [(w, 1, n) for n, (w, _c) in self.timers.items()]
            due = min((d for d in due if d[0] <= end), default=None, key=lambda d: d[:2])
            if due is None:
                break
            self.time = max(self.time, due[0])
            if due[1] == 0:
                self.jobs.remove(due[2])
                due[2][1]()
            else:
                self.timers.pop(due[2])[1]()
        self.time = end

    def end(self, ident, code=0, result="ok", took=25):
        """The process for IDENT ends as kite-webapp would."""
        pid = next(p for p, r in self.running.items() if r[1] == ident)
        what, _ident, done = self.running.pop(pid)
        if what == "check":
            if result == "killed":
                store.note(ident, running="check")
            elif code == 0:
                store.note(ident, when=self.time, result=result, running="")
        self.time += took
        done(code)

    def names(self):
        return [r[:2] for r in self.running.values()]


@pytest.fixture
def world(tmp_path, monkeypatch):
    home(tmp_path, monkeypatch)
    return World()


def keeper(world, *apps):
    for app in apps:
        record(store, app.pop("id"), created=NOON, **app)
    k = webapps.Keeper(world)
    k.changed()
    k.read()
    return k


def test_nothing_to_do_is_nothing_at_all(world):
    keeper(world, {"id": "chat1"}, {"id": "chat2"})
    assert world.jobs == [] and world.timers == {} and world.started == []


def test_one_waker_for_all_and_one_check_at_a_time(world):
    keeper(world, *({"id": "chat%d" % n, "background": "times", "every": 15} for n in range(3)))
    assert len(world.jobs) == 1
    world.go(899)
    assert world.started == []
    world.go(1)
    assert world.started == [(NOON + 900, "check", "chat0")] and world.jobs == []        # on the shared quarter of an hour
    world.end("chat0")
    assert world.names() == [("check", "chat1")]
    world.end("chat1")
    world.end("chat2")
    assert world.names() == [] and len(world.jobs) == 1
    assert world.jobs[0][0] == NOON + 1800                                               # the next one is together again


def test_a_check_that_was_cut_off_is_made_again_once(world):
    keeper(world, {"id": "chat1", "background": "times"}, {"id": "chat2", "background": "times"})
    world.go(900)
    world.end("chat1", code=-9, result="killed")
    assert world.names() == [("check", "chat2")]
    world.end("chat2")
    assert world.names() == [("check", "chat1")]
    world.end("chat1", code=-9, result="killed")
    assert world.names() == [] and store.state("chat1")["result"] == "cut" and len(world.jobs) == 1
    before = len(world.started)
    world.go(600)
    assert len(world.started) == before


def test_nothing_while_offline_and_soon_once_when_back(world):
    k = keeper(world, {"id": "chat1", "background": "times", "every": 5})
    world.net = (False, False, False)
    k.changed()
    world.go(4000)
    assert world.started == []
    world.net = (True, True, False)                 # a hotel's page is not the internet
    k.changed()
    world.go(60)
    assert world.started == []
    world.net = (True, False, False)
    k.changed()
    k.changed()
    world.go(webapps.SOON)
    assert [s[1:] for s in world.started] == [("check", "chat1")]
    world.end("chat1")
    world.go(100)
    assert len(world.started) == 1


def test_signed_in_while_offline(world):
    world.net = (False, False, False)
    k = keeper(world, {"id": "chat1", "background": "times"})
    world.go(1000)
    assert world.started == []
    world.net = (True, False, False)
    k.changed()
    world.go(webapps.SOON)
    assert [s[2] for s in world.started] == ["chat1"]


def test_after_a_sleep_it_waits_for_the_network(world):
    keeper(world, {"id": "chat1", "background": "times"})
    when, callback = world.jobs.pop()
    world.time = when + 7200                        # the computer slept through its moment
    callback()
    assert world.started == []
    world.go(webapps.SOON)
    assert len(world.started) == 1


def test_metered_saver_and_an_open_window(world):
    k = keeper(world, {"id": "chat1", "background": "times"}, {"id": "chat2", "background": "times", "metered": True},
               {"id": "chat3", "background": "times", "saver": "off", "metered": True})
    world.net = (True, False, True)
    world.go(900)
    assert world.names() == [("check", "chat2")]
    world.end("chat2")
    world.end("chat3")
    assert world.names() == []
    world.is_saving = True
    k.changed()
    start = len(world.started)
    world.go(3600)
    assert [s[2] for s in world.started[start:]] == ["chat2"]        # twice as rare; chat1 is metered, chat3 not at all


def test_while_the_window_is_open_nobody_looks(world):
    keeper(world, {"id": "chat1", "background": "times"})
    fd = lock.take("chat1", "window")
    try:
        world.go(2000)
        assert world.started == []
    finally:
        os.close(fd)
    world.go(1000)
    assert len(world.started) == 1


def test_not_now_is_no_reason_to_ask_again_and_again(world):
    """The keyring is locked: kite-webapp says 3."""
    keeper(world, {"id": "chat1", "background": "times", "every": 15})
    world.go(900)
    world.end("chat1", code=3, took=1)
    world.go(800)
    assert len(world.started) == 1
    world.go(200)
    assert len(world.started) == 2


def test_switched_off_while_it_waits(world):
    k = keeper(world, {"id": "chat1", "background": "times"}, {"id": "chat2", "background": "times"})
    world.go(900)
    store.change("chat2", background="off")
    k.read()
    world.end("chat1")
    assert world.names() == []
    store.remove("chat1")
    k.read()
    assert world.jobs == []


# ---- connected
def test_connections_begin_one_after_the_other_and_come_back(world):
    keeper(world, *({"id": "chat%d" % n, "background": "always"} for n in range(3)))
    world.go(webapps.BETWEEN)
    assert world.names() == [("stay", "chat0")]
    world.go(webapps.BETWEEN * 2)
    assert len(world.names()) == 3 and world.jobs == []
    world.end("chat1", code=4, took=0)                                  # it broke
    world.go(5)
    assert len(world.names()) == 2
    world.go(webapps.BACK_OFF[0] + webapps.BETWEEN)
    assert len(world.names()) == 3
    for wait in webapps.BACK_OFF[1:] + webapps.BACK_OFF[-1:]:           # and again: ever more slowly
        world.end("chat1", code=4, took=0)
        world.go(wait - 5)
        assert len(world.names()) == 2
        world.go(10 + webapps.BETWEEN)
        assert len(world.names()) == 3


def test_the_window_takes_it_and_it_comes_back_after(world):
    k = keeper(world, {"id": "chat1", "background": "always"})
    world.go(webapps.BETWEEN)
    fd = lock.take("chat1", "window")
    world.end("chat1", code=0, took=0)
    k.window_gone()
    world.go(5000)
    assert world.names() == []
    os.close(fd)
    k.window_gone()
    world.go(webapps.BETWEEN)
    assert world.names() == [("stay", "chat1")]


def test_ended_by_a_person_it_is_not_back_at_once(world):
    keeper(world, {"id": "chat1", "background": "always"})
    world.go(webapps.BETWEEN)
    world.end("chat1", code=0, took=0)
    world.go(webapps.ENDED - 10)
    assert world.names() == []
    world.go(20 + webapps.BETWEEN)
    assert world.names() == [("stay", "chat1")]


def test_other_settings_begin_it_again(world):
    k = keeper(world, {"id": "chat1", "background": "always"})
    world.go(webapps.BETWEEN)
    pid = next(iter(world.running))
    store.change("chat1", every=30)                                     # nothing to it
    k.read()
    assert world.signals == []
    store.change("chat1", url="https://other.example.org/")
    k.read()
    assert world.signals == [(pid, 15)]
    world.end("chat1", code=0, took=0)
    world.go(webapps.BETWEEN)
    assert world.names() == [("stay", "chat1")]


def test_a_connection_on_money_or_battery(world):
    k = keeper(world, {"id": "chat1", "background": "always", "saver": "off"})
    world.go(webapps.BETWEEN)
    pid = next(iter(world.running))
    world.net = (True, False, True)
    k.changed()
    assert (pid, 15) in world.signals
    world.end("chat1", code=0, took=0)
    world.net, world.is_saving = (True, False, False), True
    k.changed()
    world.go(webapps.ENDED + 60)
    assert world.names() == []
    world.is_saving = False
    k.changed()
    world.go(webapps.BETWEEN)
    assert world.names() == [("stay", "chat1")]


def test_back_online_it_is_told(world):
    k = keeper(world, {"id": "chat1", "background": "always"})
    world.go(webapps.BETWEEN)
    world.net = (False, False, False)
    k.changed()
    assert world.signals == []                                          # it stands: the site itself finds its way back
    world.net = (True, False, False)
    k.changed()
    k.changed()
    assert [s for _p, s in world.signals] == [10]


def test_a_shell_that_starts_again_finds_its_connections(world):
    fd = lock.take("chat1", "stay")
    try:
        k = keeper(world, {"id": "chat1", "background": "always"})
        world.go(60)
        assert world.started == [] and [p for p, _d in world.followed] == [os.getpid()]
        store.change("chat1", background="off")
        k.read()
        assert world.signals == [(os.getpid(), 15)]
    finally:
        os.close(fd)


def test_the_end_of_the_session(world):
    k = keeper(world, {"id": "chat1", "background": "always"}, {"id": "chat2", "background": "times"})
    world.go(webapps.BETWEEN)
    pid = next(iter(world.running))
    k.stop()
    assert world.signals == [(pid, 15)] and world.jobs == [] and world.timers == {}
    world.end("chat1", code=0)
    world.go(9999)
    assert world.names() == []


def test_after_the_sign_in_the_desktop_comes_first(world):
    for n in (1, 2):
        record(store, "chat%d" % n, background="always")
    k = webapps.Keeper(world, early=True)
    k.changed()
    k.read()
    world.go(webapps.SIGNED_IN - 1)
    assert world.started == []
    world.go(1 + webapps.BETWEEN)
    assert len(world.names()) == 2


def test_one_that_cannot_connect_holds_up_nobody(world):
    keeper(world, {"id": "chat1", "background": "always"}, {"id": "chat2", "background": "always"})
    fd = lock.take("chat1", "window")                   # opened in the seconds before its turn
    world.go(webapps.BETWEEN * 2)
    os.close(fd)
    assert world.names() == [("stay", "chat2")]


def test_what_is_no_news_does_nothing(world, monkeypatch):
    k = keeper(world, {"id": "chat1", "background": "always"})
    asked = []
    monkeypatch.setattr(k, "connect", lambda: asked.append(1))
    for _ in range(50):
        k.changed()                                     # quick.Status tells of each step of the volume
    assert asked == []


# ---- whose is it
def test_whose_window_and_whose_process():
    assert webapps.of_window("brave-a.example.org__room_7-kite-webapp-chat3f2a") == "kite-webapp-chat3f2a"
    assert webapps.of_window("brave-browser") is None and webapps.of_window(None) is None
    profile = "--user-data-dir=/home/a b/.local/share/kite/webapps/chat3f2a/profile"
    assert webapps.of_command(["/usr/bin/brave", profile, "--app=x"]) == "kite-webapp-chat3f2a"
    assert webapps.of_command(["/opt/brave.com/brave/brave --enable-features=X %s --app=x" % profile]) == "kite-webapp-chat3f2a"
    assert webapps.of_command(["/usr/bin/python3", "-I", "/usr/lib/kite/webapps/kite-webapp", "stay", "chat3f2a"]) == "kite-webapp-chat3f2a"
    for other in (["brave", "--user-data-dir=/home/a/.config/Brave"], [], ["brave", profile + "-other"], ["kite-webapp", "stay", "../x"]):
        assert webapps.of_command(other) is None


def test_the_part_loads_nothing_without_an_app(tmp_path, monkeypatch):
    home(tmp_path, monkeypatch)
    assert not webapps.is_any()
    record(store)
    assert webapps.is_any()
    from kiteshell import taskbar
    monkeypatch.setattr(taskbar, "pins_path", lambda: str(tmp_path / "taskbar.json"))
    with open(tmp_path / "taskbar.json", "w") as f:
        json.dump({"pins": ["kite-files.desktop", "kite-webapp-gone1.desktop", "kite-webapp-chat1.desktop"]}, f)
    part = webapps.Part.__new__(webapps.Part)
    part.store = store
    part.tidy_pins()
    assert taskbar.load_pins() == ["kite-files.desktop", "kite-webapp-chat1.desktop"]
