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

    def asked_for(self, ident):
        found = ident in self.opened
        self.opened.discard(ident)
        return found

    def renderers(self, _profile):
        self.scans += 1
        return dict(self.pages)

    def app_ids(self, pid):
        return [v["app_id"] for v in self.views.values() if v["pid"] == pid]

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
                "geometry": {"x": 10, "y": 20, "width": 800, "height": 600}, "output": 1, "tiled": False, "minimized": False, "asks": False}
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

    def asks(self, number, on=True):
        self.views[number]["asks"] = on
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
             "minimized": False, "asks": False}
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
    world.crash(first=first)
    assert world.views == {}
    world.go(webapps.CRASH - 1)
    assert world.started == []
    world.go(1)
    assert [s[1:] for s in world.started] == [("open", "mail1"), ("open", "work1")]
    world.orders.clear()
    for ident in ("mail1", "work1"):
        world.end(ident, took=0)
    place = {"x": 10, "y": 20, "width": 800, "height": 600}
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


def test_a_click_on_a_message(world, monkeypatch):
    k, number = two(world)
    monkeypatch.setattr(webapps, "_part", type("Part", (), {"keeper": k}))
    assert webapps.clicked("chat1") and world.shown(False) == ["chat.example.org"]
    world.orders.clear()
    webapps.clicked("chat1")
    assert world.orders == [("focus-view", {"id": number})]
    assert not webapps.clicked("gone1")
    # its window has gone: the browser shows it otherwise, or the app is opened
    store.change("chat1", background="off")
    k.read()
    world.close(number)
    webapps.clicked("chat1")
    world.focus = (2, "Chat", "x")
    world.go(2)
    assert len(world.started) == 1
    webapps.clicked("chat1")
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


def test_whose_message(tmp_path, monkeypatch):
    from kitewebapps import brave
    home(tmp_path, monkeypatch)
    monkeypatch.setattr(brave, "PROC", str(tmp_path / "proc"))
    one, old = store.new_profile("Work"), {"id": "solo1", "name": "Solo", "old": True, "created": 1}
    store.save_profile(old)
    for pid, words in ((1, "/opt/brave.com/brave/brave --enable-features=X"),
                       (2, "/opt/brave.com/brave/brave --user-data-dir=%s --app=x" % store.profile_dir(one["id"])),
                       (3, "/opt/brave.com/brave/brave --user-data-dir=/tmp/other --app=x"),
                       (4, "/opt/brave.com/brave/brave --user-data-dir=%s --app=x" % store.profile_dir("solo1"))):
        (tmp_path / "proc" / str(pid)).mkdir(parents=True)
        (tmp_path / "proc" / str(pid) / "cmdline").write_text(words)
    record(store, "chat1")
    record(store, "chat2", profile=one["id"])
    record(store, "local", url="http://localhost:8000/", name="Local")
    record(store, "other", url="http://localhost:9000/", name="Other")
    record(store, "umlaut", url="https://xn--mller-kva.example/", name="M")
    record(store, "solo1", url="https://gmail.example/", profile="solo1")

    def whose(pid, address):
        return (webapps.of_message(pid, address) or {"id": None})["id"]
    assert whose(1, "chat.example.org") == "chat1" and whose(2, "chat.example.org") == "chat2"
    assert whose(1, "localhost:9000") == "other" and whose(1, "http://localhost:8000") == "local"
    assert whose(1, "müller.example") == "umlaut"
    assert whose(1, "eu.chat.example.org") == "chat1" and whose(1, "example.org") == "chat1"      # one is the other's part
    for address in ("evil-chat.example.org", "chat.example.org.evil.net", "other.net", "", "org"):
        assert whose(1, address) is None, address
    assert whose(3, "chat.example.org") is None and whose(99, "chat.example.org") is None
    assert whose(4, "mail.other.example") == "solo1" and whose(2, "other.net") == "chat2"         # alone in its profile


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
