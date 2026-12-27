"""Web apps in the background, the shell's part (kiteshell/webapps.py): one
waker for all, one check at a time, what is cut off made again, windows that
are put away and come back, browsers that crash and that are ended. A pretended
world: no processes, no compositor, no clock."""
import json
import os

import pytest

from webapps_common import home, record
from kiteshell import checkin, webapps
from kitewebapps import rules, store

NOON = 1_800_000_000


class World:
    def __init__(self):
        self.time, self.jobs, self.timers, self.number = NOON, [], {}, 0
        self.set = 0                            # how far somebody has set the clock from the time that passes
        self.started, self.running, self.followed = [], {}, {}
        self.keeper, self.able, self.views, self.keep = None, True, {}, set()
        self.orders, self.told, self.titles, self.watched = [], [], False, 0
        self.orderly, self.hand, self.age, self.goes, self.focus = True, "", 99999, False, (1, "Terminal", "kite-terminal")
        self.brave, self.others, self.a_check, self.opened = True, set(), False, set()
        self.behind, self.people = "", False    # what was in front before a window came; several persons in Brave
        self.pages, self.asks_first, self.scans = {}, set(), 0          # pid -> s of processor; windows that ask before they go
        self.net, self.is_saving, self.has_browser = (True, False, False), False, True
        self.battery = False

    def now(self):
        return self.time + self.set

    def steady(self):
        return self.time

    def soon_after(self, seconds, window, callback):
        job = (checkin.snap(self.time + seconds, window, checkin.grid_for("saving" if self.is_saving else "")), callback)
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
        self.followed[pid] = done
        return True

    def is_brave(self):
        return self.brave

    def in_use(self, app):
        return app["brave"] not in self.others

    def checking(self):
        return self.a_check

    def several(self):
        return self.people

    def in_front_before(self, _number):
        return self.behind

    def asked_for(self, ident):
        found = ident in self.opened
        self.opened.discard(ident)
        return found

    def renderers(self, _profile):
        self.scans += 1
        return dict(self.pages)

    def windows_of(self, pid):
        return [(v["app_id"], v["title"]) for v in self.views.values() if v["pid"] == pid]

    def in_order(self, _profile, _pid):
        return self.orderly

    def by_hand(self, _pid):
        return self.hand

    def fresh(self):
        return self.age

    def leaving(self):
        return self.goes

    def front(self):
        return self.focus

    def tell(self, app, title, body="", replaces=0, done=None):
        self.told.append((app["id"] if app else None, title, body, replaces))
        if done:
            done(70 + len(self.told))

    # ---- the compositor
    def watch(self, keeper):
        self.keeper, self.watched = keeper, self.watched + 1
        keeper.seen([dict(v) for n, v in self.views.items() if not v["away"]], [dict(v) for v in self.views.values() if v["away"]], list(self.keep))
        return self.able

    def unwatch(self):
        self.watched -= 1

    def hear_titles(self, on):
        self.titles = on

    def aways(self):
        self.keeper.changed_away([dict(v) for v in self.views.values() if v["away"]])

    def order(self, method, **data):
        self.orders.append((method.split("/")[1], data))
        if method == "kite-away/keep":
            (self.keep.add if data["on"] else self.keep.discard)(data["app_id"])
        elif method == "kite-away/bring":
            self.views[data["view_id"]]["away"] = False
            self.focus = data["view_id"], self.views[data["view_id"]]["title"], self.views[data["view_id"]]["app_id"]
            self.aways()
        elif method == "kite-away/close":
            if data["view_id"] in self.views and data["view_id"] not in self.asks_first:
                self.close(data["view_id"])
        elif method == "kite-away/put":
            self.views[data["view_id"]]["away"] = True
            self.aways()

    def map(self, ident, away=False, pid=500, title="Chat", app_id=None):
        """A window comes; its number."""
        self.number += 1
        view = {"id": self.number, "app_id": app_id or store.window_class(store.load(ident)), "title": title, "pid": pid, "away": away,
                "geometry": {"x": 10, "y": 20, "width": 800, "height": 600}, "output": 1, "tiled": False, "minimized": False, "asks": False, "permission": False}
        self.views[self.number] = view
        self.keeper.mapped(dict(view))
        if away:
            self.aways()
        return view["id"]

    def close(self, number):
        view = self.views.pop(number)
        self.keeper.unmapped(dict(view, pid=-1))
        if view["away"]:
            self.aways()

    def by_person(self, number):
        """The X of its title bar."""
        if self.views[number]["app_id"] in self.keep:
            self.time += 5
            self.views[number]["away"] = True
            self.aways()
        else:
            self.close(number)

    def asks(self, number, on=True, permission=False):
        self.views[number].update(asks=on, permission=permission)
        self.aways()

    def rename(self, number, title):
        self.views[number]["title"] = title
        if self.titles:
            self.keeper.titled(dict(self.views[number]))

    def crash(self, pid=500, orderly=False, first=True):
        """The browser goes; its windows before (FIRST) or after the shell hears of it."""
        self.orderly = orderly
        mine = [n for n, v in self.views.items() if v["pid"] == pid]
        if first:
            for n in mine:
                self.close(n)
        self.followed.pop(pid)()
        if not first:
            for n in mine:
                self.close(n)
        self.go(webapps.NEW)

    def shown(self, away):
        return sorted(v["app_id"].split("_")[0][6:] for v in self.views.values() if v["away"] is away)

    def network(self):
        return self.net

    def saving(self):
        return self.is_saving

    def on_battery(self):
        return self.battery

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
                store.note(ident, when=self.now() - 1, result=result, running="")
        self.time += took
        if what == "stay" and code == 0:
            self.map(ident, away=True)
        if what == "open" and code == 0 and not any(v["app_id"] == store.window_class(store.load(ident)) for v in self.views.values()):
            self.opened.add(ident)
            self.map(ident)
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


def test_a_round_is_one_waking_up_all_day(world):
    """Three apps of 40 s each: not the first on the quarter and the others each at a time of its own."""
    keeper(world, *({"id": "chat%d" % n, "background": "times", "every": 15} for n in range(3)))
    wakings = 0
    for _ in range(96):
        world.go(900 - world.time % 900 if world.time % 900 else 0)
        if not world.running:
            world.go(900)
        wakings += 1
        while world.running:
            world.end(next(iter(world.running.values()))[1], took=40)
        assert len(world.jobs) == 1 and world.jobs[0][0] % 900 == 0
    counts = [len([s for s in world.started if s[2] == "chat%d" % n]) for n in range(3)]
    assert counts == [96, 96, 96]


@pytest.mark.parametrize("battery,part", [(True, .26), (False, .51)])
def test_a_browser_does_not_run_all_day(world, battery, part):
    """Twenty apps of 80 s every five minutes: on battery a quarter of the time at most, each in its turn."""
    world.battery = battery
    keeper(world, *({"id": "chat%02d" % n, "background": "times", "every": 5} for n in range(20)))
    busy = 0
    while world.time < NOON + 12 * 3600:
        if world.running:
            world.end(next(iter(world.running.values()))[1], took=80)
            busy += 80
        else:
            world.go(10)
    assert busy / (12 * 3600) < part
    counts = [len([s for s in world.started if s[2] == "chat%02d" % n]) for n in range(20)]
    assert max(counts) - min(counts) <= 1 and min(counts) >= (6 if battery else 12)


def test_the_rest_holds_when_the_network_comes_back(world):
    world.battery = True
    k = keeper(world, {"id": "chat1", "background": "times", "every": 5})
    world.go(300)
    world.end("chat1", took=200)
    for _ in range(10):
        world.net = (False, False, False)
        k.changed()
        world.go(20)
        world.net = (True, False, False)
        k.changed()
        world.go(20)
    assert len(world.started) == 1
    world.battery = False                               # plugged in: a shorter rest
    k.plan()
    world.go(400)
    assert len(world.started) == 2


def test_too_many_for_one_round_take_turns(world):
    """Twenty apps every five minutes, 40 s each: nobody waits for ever, nobody is asked twice as often."""
    keeper(world, *({"id": "chat%02d" % n, "background": "times", "every": 5} for n in range(20)))
    while world.time < NOON + 6 * 3600:
        if world.running:
            world.end(next(iter(world.running.values()))[1], took=40)
        else:
            world.go(30)
    counts = [len([s for s in world.started if s[2] == "chat%02d" % n]) for n in range(20)]
    assert max(counts) - min(counts) <= 1 and min(counts) >= 12          # (13 minutes of it, and as long a rest)


@pytest.mark.parametrize("by", [-30 * 86400, -3600, 30 * 86400])
def test_a_clock_that_is_set_stops_nothing(world, by):
    k = keeper(world, {"id": "chat1", "background": "times"})
    world.go(900)
    world.end("chat1")
    world.set = by
    k.read()                                            # (another shell, a changed setting)
    before = len(world.started)
    for _ in range(8):
        world.go(900)
        if world.running:
            world.end("chat1")
    assert 7 <= len(world.started) - before <= 9
    again = webapps.Keeper(world)                       # and the same after a new sign-in
    again.changed()
    again.read()
    before = len(world.started)
    world.go(1300)
    assert len(world.started) > before


def test_a_state_from_the_future(world):
    """The clock was wrong when it was written down, and a new session finds it."""
    record(store, "chat1", background="times", created=NOON)
    store.note("chat1", when=NOON + 30 * 86400, result="ok")
    k = webapps.Keeper(world)
    k.changed()
    k.read()
    world.go(1300)
    assert world.names() == [("check", "chat1")]


def test_who_has_waited_longest_is_first(world):
    for n, ago in enumerate((1000, 5000, 3000)):
        record(store, "chat%d" % n, background="times", created=NOON - ago)
    k = webapps.Keeper(world)
    k.changed()
    k.read()
    world.go(1300)
    for _ in range(3):
        world.end(next(iter(world.running.values()))[1])
    assert [s[2] for s in world.started] == ["chat1", "chat2", "chat0"]


def test_after_battery_saver_or_a_paid_connection_it_goes_on_soon(world):
    k = keeper(world, {"id": "chat1", "background": "times", "every": 60}, {"id": "chat2", "background": "times", "saver": "off"})
    world.net = (True, False, True)
    k.changed()
    world.go(3700)
    assert world.started == []
    world.net = (True, False, False)
    k.changed()
    world.go(60)
    assert world.names() == [("check", "chat1")] or world.names() == [("check", "chat2")]
    while world.running:
        world.end(next(iter(world.running.values()))[1])
    world.is_saving = True
    k.changed()
    before = len(world.started)
    world.go(2000)
    assert len(world.started) == before
    world.is_saving = False
    k.changed()
    world.go(60)
    assert world.names() == [("check", "chat2")]


def test_an_opened_keyring_is_noticed(world):
    k = keeper(world, {"id": "chat1", "background": "times", "every": 60}, {"id": "chat2", "background": "always"})
    world.go(webapps.BETWEEN)
    world.end("chat2", code=3, took=0)
    while ("check", "chat1") not in world.names():
        world.go(10)
    world.end("chat1", code=3, took=0)
    world.end("chat2", code=3, took=0) if ("stay", "chat2") in world.names() else None
    k.unlocked()
    world.go(60)
    assert sorted(world.names()) == [("check", "chat1"), ("stay", "chat2")]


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
    number = world.map("chat1")
    world.go(2000)
    assert world.started == []
    world.by_person(number)                             # nothing keeps it: it is closed
    assert world.views == {} and store.state("chat1")["when"] == world.time
    world.go(1200)
    assert len(world.started) == 1


def test_a_check_that_opens_its_window_is_no_person(world):
    """Its window comes and is away at once: what the last check said stays."""
    keeper(world, {"id": "chat1", "background": "times"})
    store.note("chat1", when=NOON - 5, count=3, result="ok", running="check")
    number = world.map("chat1", away=True, title="(4) Chat")
    assert store.state("chat1")["when"] == NOON - 5 and store.state("chat1")["running"] == "check"
    world.close(number)
    assert store.state("chat1")["count"] == 3 and store.state("chat1")["running"] == "check"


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
def two(world, **more):
    """An app that is connected, and its window away."""
    k = keeper(world, dict({"id": "chat1", "background": "always"}, **more))
    world.go(webapps.BETWEEN)
    world.end("chat1", took=0)
    return k, next(iter(world.views))


def test_connections_begin_one_after_the_other_and_come_back(world):
    keeper(world, *({"id": "chat%d" % n, "background": "always", "url": "https://c%d.example.org/" % n} for n in range(3)))
    world.go(webapps.BETWEEN)
    assert world.names() == [("stay", "chat0")]
    world.go(webapps.BETWEEN * 2)
    assert len(world.names()) == 3 and world.jobs == []
    for n in range(3):
        world.end("chat%d" % n, code=4 if n == 1 else 0, took=0)        # one did not come
    assert world.shown(True) == ["c0.example.org", "c2.example.org"]
    world.go(webapps.BACK_OFF[0] + webapps.BETWEEN)
    for wait in webapps.BACK_OFF[1:] + webapps.BACK_OFF[-1:]:           # and again: ever more slowly
        assert world.names() == [("stay", "chat1")]
        world.end("chat1", code=4, took=0)
        world.go(wait - 5)
        assert world.names() == []
        world.go(10 + webapps.BETWEEN)
    assert world.names() == [("stay", "chat1")] and len(world.keep) == 3


def test_closed_it_goes_on_and_open_it_is_the_same_window(world):
    _k, number = two(world)
    assert store.state("chat1")["running"] == "stay" and world.titles
    world.order("kite-away/bring", view_id=number)
    with open(os.path.join(store.run_dir(), "chat1.window")) as f:
        assert f.read() == "open"
    world.go(9999)
    world.rename(number, "(2) Chat")
    world.by_person(number)
    assert world.views[number]["away"] and len(world.started) == 1
    assert store.state("chat1")["count"] == 2 and store.state("chat1")["running"] == "stay"
    world.go(9999)
    assert len(world.started) == 1 and world.told == []                 # what was left unread is no news


def test_opened_before_it_was_connected(world):
    """A person opens it at the sign-in, before its turn: no second window, and closed it goes on."""
    keeper(world, {"id": "chat1", "background": "always"})
    number = world.map("chat1")
    world.go(9999)
    assert world.started == []
    world.by_person(number)
    world.go(9999)
    assert world.started == [] and world.shown(True) == ["chat.example.org"]


def test_a_window_that_closes_itself_comes_back_and_one_that_was_ended_later(world):
    _k, number = two(world)
    world.close(number)
    world.go(webapps.LOST + webapps.BACK_OFF[0] + webapps.BETWEEN)
    assert world.names() == [("stay", "chat1")]
    world.end("chat1", took=0)
    store.note("chat1", ended=world.now())                              # `kite-webapp stop`: Start, "End"
    world.close(next(iter(world.views)))
    world.go(webapps.ENDED - 10)
    assert world.names() == []
    world.go(20 + webapps.BETWEEN)
    assert world.names() == [("stay", "chat1")]


def test_other_settings_begin_it_again(world):
    k, number = two(world)
    store.change("chat1", every=30, name="Talk")                        # nothing to it
    k.read()
    assert number in world.views
    store.change("chat1", url="https://other.example.org/")
    k.read()
    assert world.views == {}
    world.go(webapps.BETWEEN)
    assert world.names() == [("stay", "chat1")] and world.keep == {"brave-other.example.org__-Default"}


def test_switched_off_its_window_closes_unless_somebody_has_it(world):
    k, _number = two(world)
    store.change("chat1", background="off")
    k.read()
    assert world.views == {} and world.keep == set() and store.state("chat1")["running"] == ""
    number = world.map("chat1")
    store.change("chat1", background="always")
    k.read()
    store.change("chat1", background="off")
    k.read()
    assert number in world.views
    world.by_person(number)
    assert world.views == {}


def test_a_connection_on_money_or_battery(world):
    k, _number = two(world, saver="off")
    world.net = (True, False, True)
    k.changed()
    assert world.views == {} and world.keep == set()                    # and a window that is closed now is closed
    world.net, world.is_saving = (True, False, False), True
    k.changed()
    world.go(600)
    assert world.names() == []
    world.is_saving = False
    k.changed()
    world.go(webapps.BETWEEN)                                           # at once: it was not a person who ended it
    assert world.names() == [("stay", "chat1")]


def test_a_page_that_could_not_be_loaded_is_opened_anew_when_the_network_is_back(world):
    k, number = two(world)
    world.net = (False, False, False)
    k.changed()
    world.rename(number, "chat.example.org")                            # (Brave's own page says so)
    world.go(webapps.SETTLE)
    assert store.state("chat1")["result"] == rules.UNREACHABLE and number in world.views
    world.net = (True, False, False)
    k.changed()
    assert world.views == {}
    world.go(webapps.BETWEEN)
    world.end("chat1", took=0)
    world.net = (False, False, False)
    k.changed()
    world.net = (True, False, False)
    k.changed()
    k.woke()
    assert len(world.views) == 1 and world.names() == []                # one that was loaded sees for itself


def test_a_list_that_comes_late_brings_no_window_back(world):
    """What is away is told on another line than what has closed; either may be first."""
    k, number = two(world)
    late = [dict(world.views[number])]
    world.close(number)
    k.changed_away(late)
    assert k.views == {}
    world.go(webapps.LOST + webapps.BACK_OFF[0] + webapps.BETWEEN)
    assert world.names() == [("stay", "chat1")]


def test_more_unread_in_the_title_is_told_when_no_message_says_it(world):
    k, number = two(world)
    world.rename(number, "(3) Chat")
    world.go(webapps.SETTLE)
    assert world.told == [("chat1", "3 unread", "", 0)] and store.state("chat1")["count"] == 3
    for title in ("Ann wrote", "(3) Chat") * 5:                         # it blinks
        world.rename(number, title)
        world.go(webapps.SETTLE)
    assert len(world.told) == 1
    assert k.heard("chat1", ("", "Ann", "Hi")) == "show"
    world.rename(number, "(4) Chat")
    world.go(webapps.SETTLE)
    assert len(world.told) == 1 and store.state("chat1")["count"] == 4  # the message has said it
    world.go(60)
    world.rename(number, "(5) Chat")
    world.go(webapps.SETTLE)
    assert world.told[-1] == ("chat1", "5 unread", "", 71)              # in the place of the one before
    store.change("chat1", notifications=False)
    k.read()
    world.go(60)
    world.rename(number, "(6) Chat")
    world.go(webapps.SETTLE)
    assert len(world.told) == 2


def test_a_lost_sign_in_is_said_once_a_day(world):
    k, number = two(world)
    world.rename(number, "Sign in to Chat")
    world.go(webapps.SETTLE)
    assert world.told == [] and store.state("chat1")["result"] == rules.SIGNED_OUT          # nobody was signed in there yet
    k.heard("chat1", ("", "Ann", "Hi"))
    world.go(400)
    world.rename(number, "Chat")
    world.go(webapps.SETTLE)
    world.rename(number, "Sign in to Chat")                             # one that goes on by itself
    world.go(webapps.SETTLE)
    world.rename(number, "Chat")
    world.go(webapps.OUT + webapps.SETTLE)
    assert world.told == []
    for _ in range(3):
        world.rename(number, "Sign in to Chat")
        world.go(webapps.OUT + webapps.SETTLE)
        world.rename(number, "Chat")
        world.go(webapps.SETTLE)
    assert [t[1] for t in world.told] == ["Chat wants you to sign in again"]


def test_a_sign_in_a_person_has_seen_is_not_told(world):
    k, number = two(world)
    k.heard("chat1", ("", "Ann", "Hi"))
    world.go(400)
    world.order("kite-away/bring", view_id=number)
    world.rename(number, "Sign in to Chat")
    world.go(webapps.OUT + webapps.SETTLE)
    world.by_person(number)
    world.go(600)
    assert world.told == [] and store.state("chat1")["result"] == rules.SIGNED_OUT


def test_a_sign_in_that_was_there_from_the_start_is_told(world):
    record(store, background="always", created=NOON - 9999)
    store.note("chat1", proved=True)
    k = webapps.Keeper(world)
    k.changed()
    k.read()
    world.map("chat1", away=True, title="Sign in")                      # (it has its title before the shell hears that it is away)
    world.go(webapps.OUT + 1)
    assert [t[1] for t in world.told] == ["Chat wants you to sign in again"]


def test_a_shell_that_starts_again_finds_its_windows(world):
    _k, number = two(world)
    _k.stop()
    assert world.timers == {} and number in world.views and world.keep and world.watched == 0
    again = webapps.Keeper(world)
    again.changed()
    again.read()
    world.go(9999)
    assert len(world.started) == 1 and store.state("chat1")["running"] == "stay" and 500 in world.followed
    store.change("chat1", background="off")
    again.read()
    assert world.views == {} and world.keep == set()


def test_a_connection_to_the_compositor_that_was_cut(world):
    """Meanwhile one window has gone and another has come."""
    k, number = two(world)
    del world.views[number]
    world.keeper, keeping = None, world.keeper
    record(store, "chat2", url="https://two.example.org/", created=NOON)
    k.read()
    world.keeper = keeping
    other = {"id": 999, "app_id": "brave-two.example.org__-Default", "title": "Two", "pid": 500, "geometry": None, "output": 1, "tiled": False,
             "minimized": False, "asks": False, "permission": False}
    k.seen([other], [], list(world.keep))
    assert k.view_of("chat1") is None and k.view_of("chat2")["id"] == 999
    world.go(webapps.LOST + webapps.BACK_OFF[0] + webapps.BETWEEN)
    assert world.names() == [("stay", "chat1")]


def test_the_end_of_the_session(world):
    k = keeper(world, {"id": "chat1", "background": "always"}, {"id": "chat2", "background": "times", "url": "https://two.example.org/"})
    world.go(webapps.BETWEEN)
    k.stop()
    assert world.jobs == [] and world.timers == {}
    world.end("chat1", code=4)
    world.go(9999)
    assert world.names() == []


def test_after_the_sign_in_the_desktop_comes_first(world):
    for n in (1, 2):
        record(store, "chat%d" % n, background="always", url="https://c%d.example.org/" % n)
    k = webapps.Keeper(world, early=True)
    k.changed()
    k.read()
    world.go(webapps.SIGNED_IN - 1)
    assert world.started == []
    world.go(1 + webapps.BETWEEN)
    assert len(world.names()) == 2


def test_an_older_compositor_opens_no_windows_behind_ones_back(world):
    """After an update, until the next sign-in: a window that cannot be put away would jump up every quarter of an hour."""
    world.able = False
    keeper(world, {"id": "chat1", "background": "always"}, {"id": "chat2", "background": "times", "url": "https://two.example.org/"})
    world.go(9999)
    assert world.started == [] and world.orders == []


def test_what_is_no_news_does_nothing(world, monkeypatch):
    k = keeper(world, {"id": "chat1", "background": "always"})
    asked = []
    monkeypatch.setattr(k, "connect", lambda: asked.append(1))
    for _ in range(50):
        k.changed()                                     # quick.Status tells of each step of the volume
    assert asked == []


def test_titles_are_listened_to_only_while_one_is_connected(world):
    k = keeper(world, {"id": "chat1"})
    world.map("chat1")
    assert not world.titles
    store.change("chat1", background="always")
    k.read()
    assert world.titles
    store.change("chat1", background="off")
    k.read()
    assert not world.titles


# ---- nothing unseen before a person has said so, and questions
def test_nothing_is_opened_unseen_before_the_site_may_send(world):
    """Brave takes a question that nobody answers for a no, and after the fourth it asks no more for a week."""
    k = keeper(world, {"id": "chat1", "background": "times", "allowed": ""}, {"id": "chat2", "background": "always", "allowed": "", "url": "https://two.example.org/"})
    world.go(9999)
    assert world.started == [] and world.keep == set()
    number = world.map("chat2")                                         # opened to say yes: closed, it closes
    world.go(100)
    assert world.keep == set()
    world.by_person(number)
    assert world.views == {}
    for ident in ("chat1", "chat2"):
        store.change(ident, allowed="default/Default")
    k.read()
    world.go(1000)
    assert sorted(s[1:] for s in world.started) == [("check", "chat1"), ("stay", "chat2")]
    store.change("chat2", profile=store.new_profile("Work")["id"])      # another profile: another permission
    k.read()
    world.end("chat2", code=4)
    before = len(world.started)
    world.go(3000)
    assert ("stay", "chat2") not in [s[1:] for s in world.started[before:]]


def test_a_question_that_nobody_sees_is_told_once_and_ends_it(world):
    k, number = two(world)
    told = []
    webapps.on_asking.append(lambda: told.append(set(k.asking)))
    try:
        world.asks(number)
        world.aways()
        assert [t[1] for t in world.told] == ["Chat has a question for you"] and k.asking == {"chat1"} == told[-1]
        world.close(number)                                             # it goes, question and all: not again unseen
        world.go(9999)
        assert world.names() == [] and len(world.told) == 1
        world.opened.add("chat1")
        number = world.map("chat1")
        world.go(webapps.NEW)
        assert k.asking == set() == told[-1] and store.state("chat1")["asks"] == 0
        world.by_person(number)
        assert world.shown(True) == ["chat.example.org"]
    finally:
        webapps.on_asking.clear()


def test_a_question_during_a_check(world):
    """The check has told it, and ended."""
    k = keeper(world, {"id": "chat1", "background": "times"})
    world.go(900)
    store.note("chat1", asks=world.now())
    world.end("chat1", result="asks")
    assert k.asking == {"chat1"} and world.told == []
    world.go(9999)
    assert len(world.started) == 1
    number = world.map("chat1")
    world.go(webapps.NEW)
    world.by_person(number)
    world.go(2000)
    assert k.asking == set() and len(world.started) == 2


def test_a_permission_that_is_asked_for_again_is_explained(world):
    _k, number = two(world)
    world.asks(number, permission=True)
    (_ident, title, text, _), = world.told
    assert title == "Chat asks for a permission" and "ended with its window" in text and "Remember my decision” choose “forever”, then “Allow”" in text


def test_a_message_that_is_surely_its_own_says_that_it_may_send(world):
    """Nobody has to come back to the page to say so."""
    k = keeper(world, {"id": "chat1", "background": "times", "allowed": ""})
    world.map("chat1")
    k.heard("chat1", ("", "Ann", "Hi"))
    assert store.may_send(store.load("chat1"))


@pytest.mark.parametrize("before", [False, True])
def test_a_browsers_message_that_was_clicked_brings_the_window_that_asks(world, monkeypatch, before):
    k, number = two(world)
    monkeypatch.setattr(webapps, "_part", type("Part", (), {"keeper": k}))
    if before:                                                          # (it does not say so twice)
        world.asks(number)
    webapps.browser_clicked()
    world.go(1)
    if not before:
        world.asks(number)
    assert world.shown(False) == ["chat.example.org"] and len(world.told) == before
    world.go(webapps.NEW)
    assert k.asking == set()


# ---- the process of its page
def test_a_page_whose_process_has_gone_is_opened_anew(world):
    """The window stays and looks as before: no messages come any more."""
    world.pages = {7: 3.0, 8: 0.03}                                     # a tab at work, and the empty one Brave keeps ready
    keeper(world, {"id": "chat1", "background": "always"})
    world.go(webapps.BETWEEN)
    world.end("chat1", took=0)
    world.pages = {7: 3.9, 8: 0.2, 9: 0.03}
    world.go(webapps.PAGE[1])
    assert 8 in world.followed and 7 not in world.followed and 9 not in world.followed
    for turn, pid in enumerate((8, 9, 10)):
        assert store.state("chat1")["running"] == "stay"
        world.followed.pop(pid)()
        world.go(webapps.NEW)
        assert world.views == {} and store.state("chat1")["running"] == "" and store.state("chat1")["result"] == rules.BROKEN
        world.go(webapps.BETWEEN)
        if turn == 2:
            break                                                       # the third time in ten minutes: not at once
        world.pages = {7: 3.9, pid + 1: 0.03}
        world.end("chat1", took=0)
        world.pages = {7: 3.9, pid + 1: 0.2}
        world.go(webapps.PAGE[1])
    assert world.names() == []
    world.go(webapps.ENDED + webapps.BETWEEN)
    assert world.names() == [("stay", "chat1")]


def test_what_a_page_does_before_its_first_picture_counts(world):
    """At that moment it has done most of its work; the empty process beside it is still being made."""
    k = keeper(world, {"id": "chat1", "background": "always"})
    world.go(webapps.BETWEEN)
    world.pages = {8: 0.01, 9: 0.01}
    k.is_being_made({"id": world.number + 1, "app_id": "brave-chat.example.org__-Default"})
    world.pages = {8: 0.09, 9: 0.02}
    world.end("chat1", took=0)
    world.pages = {8: 0.1, 9: 0.05}
    world.go(webapps.PAGE[1])
    assert 8 in world.followed and 9 not in world.followed


def test_a_page_that_dies_at_once_and_a_tab_that_comes_at_once(world):
    keeper(world, {"id": "chat1", "background": "always"})
    world.go(webapps.BETWEEN)
    world.pages = {7: 3.0, 8: 0.03}
    world.end("chat1", took=0)
    world.pages = {7: 3.0, 8: 0.2, 9: 0.03}
    world.go(webapps.PAGE[0])
    world.pages = {7: 3.0, 8: 0.25, 9: 2.0}                             # somebody opens a tab, and it works more
    world.go(webapps.PAGE[1] - webapps.PAGE[0])
    assert 8 in world.followed and 9 not in world.followed
    world.close(next(iter(world.views)))
    world.go(webapps.LOST + webapps.BACK_OFF[0] + webapps.BETWEEN)
    world.pages = {7: 3.0, 8: 0.03}
    world.end("chat1", took=0)
    world.pages = {7: 3.0, 8: 0.2, 9: 0.03}
    world.go(webapps.PAGE[0])
    world.pages = {7: 3.0, 9: 0.03}                                     # it has gone before anybody knew it
    world.go(webapps.PAGE[1] - webapps.PAGE[0] + webapps.NEW)
    assert world.views == {} and store.state("chat1")["result"] == rules.BROKEN
    world.go(webapps.BETWEEN)
    assert world.names() == [("stay", "chat1")]


def test_the_browser_that_ends_with_the_window_we_closed_is_no_end(world):
    k, number = two(world)
    k.views[number]["page"] = 8
    k.page_gone(number, 8)
    world.go(webapps.NEW)
    assert world.views == {}
    world.followed.pop(500)()                                           # it was its last window
    world.go(webapps.NEW)
    world.go(webapps.BETWEEN)
    assert world.names() == [("stay", "chat1")]


def test_a_page_that_goes_while_somebody_has_it_is_seen_to_when_they_close_it(world):
    """It may have led on to another site, which has a process of its own: nothing is taken from anybody's hands."""
    k, number = two(world)
    world.order("kite-away/bring", view_id=number)
    k.views[number]["page"] = 8
    k.page_gone(number, 8)
    world.go(60)
    assert number in world.views
    world.by_person(number)
    world.go(webapps.NEW + webapps.BETWEEN)
    assert number not in world.views and world.names() == [("stay", "chat1")]


# ---- closing
def test_a_window_that_asks_before_it_goes_comes_to_the_person(world):
    k, number = two(world)
    world.asks_first.add(number)
    store.change("chat1", background="off")
    k.read()
    assert world.shown(True) == ["chat.example.org"]
    world.go(webapps.ANSWER)
    assert world.shown(False) == ["chat.example.org"]
    world.by_person(number)
    assert world.views == {}
    # and one that is to begin again with other settings does so when it has been closed
    store.change("chat1", background="always")
    k.read()
    world.go(webapps.BETWEEN)
    world.end("chat1", took=0)
    number = next(iter(world.views))
    world.asks_first.add(number)
    store.change("chat1", url="https://chat.example.org/other")
    k.read()
    world.go(webapps.ANSWER + 60)
    assert world.shown(False) == ["chat.example.org"] and world.names() == []
    world.close(number)
    world.go(webapps.LOST + webapps.BACK_OFF[0] + webapps.BETWEEN)
    assert world.names() == [("stay", "chat1")]


def test_cancelled_it_is_an_ordinary_connection_again(world):
    """"Leave app?", Cancel, and closed later: the next reason to end it counts as the first did."""
    k, number = two(world)
    world.asks_first.add(number)
    store.change("chat1", url="https://chat.example.org/other")
    k.read()
    world.go(webapps.ANSWER)
    assert world.shown(False) == ["chat.example.org"]
    world.asks_first.clear()
    world.keep.add(world.views[number]["app_id"])
    world.by_person(number)
    store.change("chat1", url="https://chat.example.org/third")
    k.read()
    assert world.views == {}


def test_what_somebody_has_used_is_not_paused_and_never_jumps_up(world):
    """It may have something typed in it, and would ask before it goes. One that nobody has touched is closed."""
    record(store, "chat2", background="always", saver="off", url="https://two.example.org/", created=NOON)
    k, number = two(world, saver="off")
    world.go(webapps.BETWEEN)
    world.end("chat2", took=0)
    world.asks_first.add(number)
    world.order("kite-away/bring", view_id=number)
    world.go(webapps.NEW)
    world.by_person(number)
    world.is_saving = True
    k.changed()
    world.go(600)
    assert world.shown(True) == ["chat.example.org"] and world.shown(False) == [] and store.state("chat1")["kept"]
    world.is_saving = False
    k.changed()
    world.go(webapps.BETWEEN)
    assert not store.state("chat1")["kept"] and world.names() == [("stay", "chat2")]
    world.end("chat2", took=0)
    store.change("chat1", background="off")                             # what a person switches off goes, and asks
    k.read()
    world.go(webapps.ANSWER)
    assert world.shown(False) == ["chat.example.org"]


def test_a_window_that_is_away_for_nobody_is_closed(world):
    k = keeper(world, {"id": "chat1"}, {"id": "chat2", "background": "times", "url": "https://two.example.org/"})
    late = world.map("chat1", away=True)                                # Brave stood still, and shows it now
    world.go(webapps.STRAY + 1)
    assert late not in world.views
    world.go(900)
    of_check = world.map("chat2", away=True)
    world.go(30)
    assert of_check in world.views                                      # a check has its window
    world.end("chat2", code=-9, result="killed")
    world.end("chat2", code=-9, result="killed")
    world.go(webapps.AGAIN + webapps.STRAY)
    assert world.views == {}
    k.stop()
    world.a_check = True                                                # and one that an earlier shell left behind
    left = world.map("chat1", away=True)
    again = webapps.Keeper(world)
    again.changed()
    again.read()
    world.go(webapps.STRAY)
    assert left in world.views                                          # (somebody has pressed Check now)
    world.a_check = False
    world.go(webapps.AGAIN)
    assert left not in world.views


# ---- persons
def test_an_app_of_another_person_is_left_alone(world):
    """Its window would make them the one that links open with."""
    keeper(world, {"id": "chat1", "background": "times", "brave": "Profile 1", "allowed": "default/Profile 1"},
           {"id": "chat2", "background": "always", "brave": "Profile 1", "allowed": "default/Profile 1", "url": "https://two.example.org/"},
           {"id": "chat3", "background": "times", "url": "https://three.example.org/"})
    world.others = {"Profile 1"}
    world.go(2000)
    assert {s[2] for s in world.started} == {"chat3"}
    world.end("chat3")
    number = world.map("chat2")                                         # a person opens it: theirs to decide
    world.crash()
    world.go(60)
    assert number not in world.views and {s[2] for s in world.started} == {"chat3"}
    world.others = set()
    world.go(3000)
    assert ("check", "chat1") in [s[1:] for s in world.started]


def test_who_has_just_come_is_known_a_little_later(world):
    """Brave writes down who is in use some seconds after their window has come."""
    world.people = True
    k = keeper(world, {"id": "chat1", "background": "times"})
    world.go(890)
    world.map("chat1", app_id="brave-browser")
    world.go(webapps.NEWCOMER - 1)
    assert world.started == []
    world.go(1 + webapps.SOON)
    assert world.names() == [("check", "chat1")]
    world.end("chat1")
    app = store.load("chat1")
    assert k.why_not(app) is None
    world.map("chat1", app_id="brave-browser")
    assert k.why_not(app) == rules.PERSON and k.why_not(dict(app, profile="work1", allowed="work1")) is None
    world.go(webapps.NEWCOMER)
    world.people = False
    world.map("chat1", app_id="brave-browser")                          # one person only: nothing to wait for
    assert k.why_not(app) is None


# ---- its browser goes
def three(world, **more):
    k = keeper(world, {"id": "chat1", "background": "always"}, {"id": "mail1", "url": "https://mail.example.org/", "name": "Mail"},
               {"id": "work1", "url": "https://work.example.org/", "name": "Work", "background": "always", **more})
    world.map("chat1", away=True)
    world.map("mail1")
    world.map("work1")
    assert world.started == []
    return k


@pytest.mark.parametrize("first", [True, False])
def test_after_a_crash_everything_is_back_where_it_was(world, first):
    three(world)
    for view in world.views.values():                                   # moved since it came: only its end says where to
        view["geometry"] = {"x": 300, "y": 40, "width": 500, "height": 400}
    world.crash(first=first)
    assert world.views == {}
    world.go(webapps.CRASH - 1)
    assert world.started == []
    world.go(1)
    assert [s[1:] for s in world.started] == [("open", "mail1"), ("open", "work1")]
    world.orders.clear()
    for ident in ("mail1", "work1"):
        world.end(ident, took=0)
    place = {"x": 300, "y": 40, "width": 500, "height": 400}
    assert [d["geometry"] for m, d in world.orders if m == "configure-view"] == [place, place]
    world.go(webapps.BETWEEN)
    world.end("chat1", took=0)
    assert world.shown(False) == ["mail.example.org", "work.example.org"] and world.shown(True) == ["chat.example.org"]
    assert world.told == [(None, "Brave stopped and was started again", "Mail and Work are open again. Chat is connected again.", 0)]
    world.go(9999)
    assert len(world.started) == 3 and len(world.told) == 1


def test_after_exit_only_the_connected_ones_come_back_and_nobody_says_a_word(world):
    three(world)
    world.crash(orderly=True)
    world.go(webapps.EXIT - 1)
    assert world.started == []
    world.go(1 + 2 * webapps.BETWEEN)
    assert sorted(s[1:] for s in world.started) == [("stay", "chat1"), ("stay", "work1")] and world.told == []


def test_ended_in_task_manager_nothing_comes_back_soon(world):
    three(world)
    world.hand = "ended"
    world.crash()
    world.go(webapps.ENDED - 1)
    assert world.started == [] and world.told == []
    world.go(20)
    assert len(world.started) == 2


def test_no_more_than_twice_in_ten_minutes(world):
    keeper(world, {"id": "mail1", "url": "https://mail.example.org/", "name": "Mail"}, {"id": "chat1", "background": "always"})
    world.map("mail1")
    for n in range(3):
        world.crash()
        world.go(webapps.CRASH)
        if n < 2:
            world.end("mail1", took=0)
    assert [s[1] for s in world.started].count("open") == 2
    assert world.told[-1][1] == "Brave keeps stopping"
    world.go(1000)
    assert [s[1] for s in world.started].count("open") == 2


def test_each_profile_by_itself(world):
    one = store.new_profile("Work")
    k = keeper(world, {"id": "chat1", "background": "always"}, {"id": "chat2", "background": "always", "profile": one["id"]})
    world.map("chat1", away=True)
    world.map("chat2", away=True, pid=600)
    assert k.view_of("chat2")["profile"] == one["id"]
    world.crash(600)
    world.go(webapps.CRASH + 2 * webapps.BETWEEN)
    assert [s[1:] for s in world.started] == [("stay", "chat2")]
    world.end("chat2", took=0)
    assert world.told == [(None, "The profile “Work” stopped and was started again", "Chat is connected again.", 0)]


def test_nothing_is_started_again_while_the_session_ends_or_without_a_browser(world):
    three(world)
    world.goes = True
    world.crash()
    world.go(webapps.CRASH + webapps.BETWEEN)
    assert world.started == []
    world.goes = False
    world.map("mail1", pid=501)
    world.age, world.has_browser = None, False                          # it was removed
    world.crash(501)
    world.go(200)
    assert world.started == []


def test_while_the_browser_is_being_updated_it_waits(world):
    three(world)
    world.age = 5
    world.crash()
    world.go(webapps.CRASH + 10)
    assert world.started == []
    world.age = 70
    world.go(webapps.FRESH)
    assert len(world.started) >= 2


def test_a_browser_that_starts_itself_again_shows_nobody_the_connected_ones(world):
    """"Relaunch" after an update opens the windows it had, the apps' among them."""
    three(world)
    world.orderly = True
    for number in list(world.views):
        world.close(number)
    world.followed.pop(500)()                                           # and the new one is there half a second later
    chat, mail = world.map("chat1", pid=600), world.map("mail1", pid=600)
    assert world.shown(True) == ["chat.example.org"] and world.shown(False) == ["mail.example.org"]
    world.go(webapps.EXIT + webapps.BETWEEN)
    assert {chat, mail} <= set(world.views)
    world.go(webapps.AGAIN)
    world.map("chat1", pid=600)                                         # (a pop-out of its page, a minute later, is seen)
    assert world.shown(False) == ["chat.example.org", "mail.example.org"]
    # but one that a person has asked for is theirs
    world.crash(600, orderly=True)
    world.opened.add("chat1")
    world.map("chat1", pid=601)
    assert world.shown(False) == ["chat.example.org"]


def test_a_put_away_window_is_put_away_once(world):
    """After a crash the connected app came back expected, unseen: what comes next is not the browser's doing."""
    k = three(world)
    world.crash()
    world.go(webapps.CRASH + webapps.BETWEEN)
    for ident in ("mail1", "work1"):
        world.end(ident, took=0)
    k.away_now = {world.number + 1}                                     # (which of the two lines is first, nobody knows)
    world.end("chat1", took=0)
    pop_out = world.map("chat1")
    assert not world.views[pop_out]["away"]


def after_a_crash(world):
    k = three(world)
    world.crash()
    world.go(webapps.CRASH)
    for ident in ("mail1", "work1"):
        world.end(ident, took=0)
    world.go(webapps.BETWEEN)
    world.end("chat1", took=0)
    world.go(30)
    return set(world.views)


@pytest.mark.parametrize("idents", [("chat1", "mail1", "work1"), ("mail1",)])
def test_restore_after_a_crash_opens_nothing_twice(world, idents):
    first = after_a_crash(world)
    first.add(world.map("mail1", app_id="brave-browser"))
    world.behind = "brave-browser" if len(idents) == 1 else ""          # its question is there, and was pressed
    for ident in idents:                                                # "Restore": all of them once more, at one moment
        world.map(ident)
    world.go(5)
    assert set(world.views) == first
    world.map("mail1")                                                  # it can be pressed once only
    world.go(60)
    assert len(world.views) == len(first) + 1


def test_a_call_in_a_window_of_its_own_is_never_closed(world):
    """A page's pop-outs have the app's id, and are called by their address while they load."""
    after_a_crash(world)
    for title in ("mail.example.org/call", "Call"):
        count = len(world.views)
        world.behind = "brave-mail.example.org__-Default"               # it was pressed in the app
        world.map("mail1", title=title)
        world.go(60)
        assert len(world.views) == count + 1
    count = len(world.views)
    world.map("mail1", app_id="brave-browser")
    world.map("mail1")                                                  # with a window of Brave's own somewhere
    world.go(60)
    assert len(world.views) == count + 2
    world.go(webapps.CRASHED)                                           # and the crash is over some time
    world.behind = "brave-browser"
    world.map("mail1")
    world.go(60)
    assert len(world.views) == count + 3


def test_minimised_it_comes_back_minimised(world):
    k = keeper(world, {"id": "mail1"})
    number = world.map("mail1")
    k.views[number]["minimized"] = world.views[number]["minimized"] = True
    world.crash()
    world.go(webapps.CRASH)
    world.end("mail1", took=0)
    assert ("set-minimized", {"view_id": next(iter(world.views)), "state": True}) in world.orders


def test_windows_that_come_hours_later_are_no_news_of_the_crash(world):
    keeper(world, {"id": "mail1"})
    world.map("mail1")
    world.crash()
    world.go(webapps.CRASH + webapps.AGAIN + 1)
    world.end("mail1", code=1)
    world.go(7200)
    world.map("mail1")
    assert world.told == []


def test_a_profile_that_was_cleared_is_connected_again_soon(world):
    keeper(world, {"id": "chat1", "background": "always"})
    world.map("chat1", away=True)
    world.hand = "again"
    world.crash()
    world.go(webapps.EXIT + webapps.BETWEEN)
    assert world.names() == [("stay", "chat1")]


def test_moved_it_is_connected_again_at_once(world):
    """Its window was closed for that a moment before the record says so."""
    k, number = two(world)
    world.close(number)
    store.change("chat1", profile=store.new_profile("Work")["id"])
    store.change("chat1", allowed=store.where(store.load("chat1")))
    k.read()
    world.go(webapps.BETWEEN)
    assert world.names() == [("stay", "chat1")]


def test_the_browsers_own_window_is_nobodys_business(world):
    """Closing it closes no app: only when the browser itself has gone does something happen."""
    k = three(world)
    k.unmapped({"id": 4711, "app_id": "brave-browser", "title": "x", "pid": 500, "geometry": None, "output": 1, "tiled": False})
    world.go(999)
    assert world.started == [] and len(world.views) == 3


# ---- its messages
def test_a_greeting_at_each_start_is_told_once(world):
    k = keeper(world, {"id": "chat1", "background": "times"})
    world.go(900)
    number = world.map("chat1", away=True)
    assert k.heard("chat1", ("", "Welcome back", "You have 3 new messages")) == "show"
    world.close(number)
    world.end("chat1")
    world.go(900)
    number = world.map("chat1", away=True)
    assert k.heard("chat1", ("", "Welcome back", "You have 3 new messages")) == "quiet"
    assert k.heard("chat1", ("", "Ann", "Hi")) == "show"
    world.close(number)
    world.map("chat1")                                                  # a person has it: nothing is kept quiet
    assert k.heard("chat1", ("", "Welcome back", "You have 3 new messages")) == "show"
    assert store.state("chat1")["proved"]


def test_a_site_cannot_cover_the_screen(world):
    k = keeper(world, {"id": "chat1"})
    world.map("chat1")
    assert [k.heard("chat1", ("", "n", str(n))) for n in range(25)].count("drop") == 5


def test_messages_are_counted_for_a_check(world):
    from kitewebapps import away
    k = keeper(world, {"id": "chat1", "background": "times"})
    k.heard("chat1", ("", "a", "b"))
    assert away.heard("chat1") == 0
    away._listen("chat1", True)
    k.heard("chat1", ("", "a", "b"))
    k.heard("chat1", ("", "a", "c"))
    assert away.heard("chat1") == 2
    away._listen("chat1", False)
    assert away.heard("chat1") == 0


def click(monkeypatch, k, ident="chat1"):
    monkeypatch.setattr(webapps, "_part", type("Part", (), {"keeper": k}))
    return webapps.clicked(ident)


def test_a_click_shows_the_app_at_once_when_nobody_else_can_have_sent_it(world, monkeypatch):
    k, number = two(world)
    assert click(monkeypatch, k) and world.shown(False) == ["chat.example.org"]
    world.orders.clear()
    click(monkeypatch, k)
    assert world.orders == [("focus-view", {"id": number})] and not click(monkeypatch, k, "gone1")


def test_a_click_with_brave_open_is_left_to_brave_first(world, monkeypatch):
    k, number = two(world)
    world.map("chat1", app_id="brave-browser")
    click(monkeypatch, k)
    assert world.shown(True) == ["chat.example.org"]
    world.asks(number)                                                  # its page asks for its window
    assert world.shown(False) == ["brave-browser"[6:], "chat.example.org"] and world.told == []
    world.by_person(number)
    world.asks(number, on=False)
    world.go(10)
    click(monkeypatch, k)                                               # a tab of Brave's comes to the front: it was that one's
    world.focus = (9, "Chat - Brave", "brave-browser")
    world.go(2)
    assert world.shown(True) == ["chat.example.org"]
    click(monkeypatch, k)                                               # and when nothing comes, the app does
    world.go(2)
    assert world.shown(True) == []


def test_a_click_brings_no_other_app_that_has_a_question(world, monkeypatch):
    record(store, "team1", background="always", url="https://team.example.org/", created=NOON)
    k, number = two(world)
    world.go(webapps.BETWEEN)
    world.end("team1", took=0)
    team = next(n for n in world.views if n != number)
    world.map("chat1", app_id="brave-browser")
    world.asks(team)
    click(monkeypatch, k)
    world.go(2)
    assert world.shown(True) == ["team.example.org"]
    world.asks(team, on=False)
    click(monkeypatch, k)
    world.asks(team)                                                    # nor one that asks just now
    assert world.shown(True) == ["team.example.org"]


def test_a_click_when_its_window_has_gone(world, monkeypatch):
    k, number = two(world)
    store.change("chat1", background="off")
    k.read()
    assert number not in world.views
    click(monkeypatch, k)
    world.focus = (2, "Chat", "x")
    world.go(2)
    assert len(world.started) == 1                                      # something has come
    world.focus = (3, "Chat - Brave", "brave-browser")
    click(monkeypatch, k)
    world.go(2)
    assert len(world.started) == 1                                      # the tab in front may have it
    world.focus = (4, "Files", "org.kiteos.Files")
    click(monkeypatch, k)
    world.go(2)
    assert world.started[-1][1:] == ("open", "chat1")


# ---- whose is it
def test_whose_window(tmp_path, monkeypatch):
    home(tmp_path, monkeypatch)
    assert webapps.known() == [] and webapps.of_window("brave-chat.example.org__-Default") is None
    record(store, "chat1")
    assert webapps.of_window("brave-chat.example.org__room_7-Default") == "kite-webapp-chat1"
    assert webapps.of_window("brave-browser") is None and webapps.of_window(None) is None
    store.remove("chat1")
    assert webapps.of_window("brave-chat.example.org__-Default") is None


@pytest.fixture
def messages(world, monkeypatch):
    """A profile with a chat, an office's mail and calendar, and more; whose(address, words) -> (id, sure, name) or None."""
    one = store.new_profile("Work")
    world.k = keeper(world, {"id": "chat1"}, {"id": "mail1", "url": "https://office.example.org/mail/", "name": "Mail"},
                     {"id": "cal01", "url": "https://office.example.org/calendar/", "name": "Calendar"}, {"id": "umlaut", "url": "https://xn--mller-kva.example/"},
                     {"id": "local", "url": "http://localhost:8000/"}, {"id": "chat2", "profile": one["id"]},
                     {"id": "gmail", "url": "https://gmail.example/", "profile": one["id"]})
    monkeypatch.setattr(webapps, "_part", type("Part", (), {"keeper": world.k}))

    def whose(address, words="", pid=500):
        found = webapps.of_message(pid, address, words)
        return found and (found[0]["id"], found[1], found[2])
    return whose


def test_a_message_is_the_apps_that_has_a_window(world, messages):
    assert messages("chat.example.org") is None                         # a tab of Brave's: the app has no window
    chat = world.map("chat1", away=True)
    assert messages("chat.example.org") == ("chat1", True, "Chat") and messages("chat.example.org", pid=77) is None
    assert messages("") is None                                         # Brave's own: "Download complete"
    world.map("umlaut")
    world.map("local")
    assert messages("müller.example")[0] == "umlaut" and messages("http://localhost:8000/")[0] == "local"
    for other in ("eu.chat.example.org", "example.org", "evil-chat.example.org", "localhost:9000", "localhost"):
        assert messages(other) is None, other                           # only the same host
    number = world.map("chat1", app_id="brave-browser")                 # Brave is open all day: likely the app's, not surely
    assert messages("chat.example.org") == ("chat1", False, "Chat") and messages("news.example.org") is None
    world.close(chat)
    assert messages("chat.example.org") == ("chat1", False, "Chat")     # its last ones are still on their way
    world.go(webapps.LOST + webapps.NEW)
    assert messages("chat.example.org") is None
    world.close(number)


def test_a_message_of_one_of_two_apps_of_a_site(world, messages):
    world.map("mail1", title="Inbox - Outlook")
    assert messages("office.example.org", "Lunch?") == ("mail1", True, "Mail")
    world.map("cal01", away=True, title="Week 53 - Outlook")
    assert messages("office.example.org", "New mail from Ann") == ("mail1", False, "Mail")       # a word of its address
    assert messages("office.example.org", "Calendar: Lunch in 15 minutes") == ("cal01", False, "Calendar")
    assert messages("office.example.org", "Outlook: new mail")[0] == "mail1"                      # (a word that both have says nothing)
    assert messages("office.example.org", "3 new in your inbox") == ("mail1", False, "Mail")     # of its window's title
    for doubtful in ("Lunch?", "", "Outlook", "The mail about the calendar"):
        assert messages("office.example.org", doubtful) == ("cal01", False, "office.example.org"), doubtful


def test_one_that_has_just_closed_counts_only_when_there_is_no_other(world, messages):
    mail, calendar = world.map("mail1"), world.map("cal01")
    world.close(calendar)
    assert messages("office.example.org", "Lunch?") == ("mail1", True, "Mail")
    world.go(1)
    world.close(mail)
    assert messages("office.example.org", "Lunch?")[0] == "mail1"       # the last that went


def test_a_profile_with_the_window_of_one_app_only(world, messages):
    world.map("gmail", pid=600)
    assert messages("mail.example", pid=600) == ("gmail", True, "Chat")                          # where its page was led on to
    number = world.map("gmail", pid=600, app_id="brave-browser")                                # "Open in Brave"
    assert messages("mail.example", pid=600) is None and messages("gmail.example", pid=600) == ("gmail", False, "Chat")
    world.close(number)
    world.map("chat2", pid=600)
    assert messages("mail.example", pid=600) is None and messages("chat.example.org", pid=600) == ("chat2", True, "Chat")


def test_a_message_in_doubt_is_counted_by_a_check_all_the_same(world, messages):
    """Nobody is told "3 unread" beside the message that said so."""
    from kitewebapps import away
    world.map("mail1", away=True)
    world.map("cal01")
    world.map("chat1", app_id="brave-browser")
    away._listen("mail1", True)
    assert messages("office.example.org")[1] is False and away.heard("mail1") == 1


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
