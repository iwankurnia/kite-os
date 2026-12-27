"""Web Apps: an app's window, brought to the front, put away for a check or for
good, and closed (kitewebapps/away.py, the program kite-webapp), with a
pretended compositor and a pretended Brave (webapps_compositor.py).

Everything here is in a further profile, whose folder is the test's own: a Brave
that somebody uses on this computer is never the one that is meant."""
import json
import os
import subprocess
import sys
import threading
import time

import pytest

pytest.importorskip("gi")
from webapps_common import KITE, PROGRAM, home, record  # noqa: E402
from webapps_compositor import Compositor, browser  # noqa: E402
from kitewebapps import away, brave, moment, rules, send, store  # noqa: E402

PROFILE = {"id": "work1a2b", "name": "Work", "old": False, "created": 1}


def app_in(ident="chat1", **more):
    return record(store, ident, profile=PROFILE["id"], **more)


@pytest.fixture
def world(tmp_path, monkeypatch):
    home(tmp_path, monkeypatch)
    store.save_profile(PROFILE)
    monkeypatch.setenv("WAYFIRE_SOCKET", str(tmp_path / "way.socket"))
    monkeypatch.setenv("KITE_WEBAPPS_BROWSER", browser(tmp_path))
    monkeypatch.setenv("BUSY", "0.1")
    monkeypatch.setattr(away, "SHELL", "/nowhere")          # (no scope: there is no user service manager here)
    monkeypatch.setattr(rules.Quiet, "LEAST", 1.0)
    monkeypatch.setattr(rules.Quiet, "IDLE_FOR", 0.5)
    monkeypatch.setattr(rules.Quiet, "EVERY", 0.1)
    told = []
    monkeypatch.setattr(send, "notify", lambda app, title, body="", **more: told.append((title, body)) or 41 + len(told))
    c = Compositor(str(tmp_path / "way.socket"))
    c.told = told
    yield c
    c.end()


def starts():
    try:
        with open(os.path.join(os.environ["HOME"], "starts")) as f:
            return [json.loads(line) for line in f]
    except OSError:
        return []


def soon(what, seconds=8):
    end = time.monotonic() + seconds
    while not what():
        assert time.monotonic() < end, "it did not happen"
        time.sleep(0.02)


def ended():
    """The pretended browser has gone."""
    return not os.path.lexists(os.path.join(store.profile_dir(PROFILE["id"]), "SingletonLock"))


def program(*argv):
    return subprocess.run([sys.executable, PROGRAM, *argv], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=30)


def test_a_check_opens_a_window_nobody_sees_and_closes_it(world):
    app = app_in(background="times")
    assert away.check(app) == rules.OK
    assert [m for m, _d in world.log if m.startswith("kite-away/") and m != "kite-away/watch"] == ["kite-away/expect", "kite-away/close"]
    assert world.views == {} and len(starts()) == 1 and starts()[0][-1] == "--app=https://chat.example.org/"
    state = store.state("chat1")
    assert state["result"] == rules.OK and state["running"] == "" and 1 <= state["took"] < 5 and state["when"]
    assert not os.path.exists(away.heard_file("chat1")) and world.told == []
    soon(ended)


def test_a_busy_page_gets_more_time_and_never_more_than_the_persons(world, monkeypatch):
    monkeypatch.setenv("BUSY", "2")
    assert away.check(app_in()) == rules.OK and 2.3 <= store.state("chat1")["took"] < 6
    soon(ended)
    monkeypatch.setenv("BUSY", "30")
    app = dict(app_in(), close_after=2)                     # (a record says 15 at least)
    before = time.monotonic()
    assert away.check(app) == rules.LIMIT and 2 <= time.monotonic() - before < 5
    soon(ended)
    monkeypatch.setenv("BUSY", "0")
    before = time.monotonic()
    assert away.check(dict(app, sooner=False)) == rules.OK and time.monotonic() - before >= 2       # the switch is off: all of it


def test_the_browser_that_runs_already_stays_as_it_was(world):
    away.start(app_in("mail1", url="https://mail.example.org/"))
    soon(world.mapped)
    before = brave.processes(PROFILE["id"])
    assert len(before) == 2 and away.check(app_in()) == rules.OK
    assert 1 <= store.state("chat1")["took"] < 3
    assert [v["app-id"] for v in world.views.values()] == ["brave-mail.example.org__-kite-work1a2b"] and brave.processes(PROFILE["id"]) == before


def test_a_page_in_the_process_that_was_kept_ready_is_seen_to_work(world, monkeypatch):
    """Brave has an empty process and gives it to the next page: the one that comes new is not the page's."""
    monkeypatch.setenv("BUSY", "0")
    away.start(app_in("mail1", url="https://mail.example.org/"))
    soon(world.mapped)
    spare = next(p for p, main in brave.processes(PROFILE["id"]).items() if not main)
    used = iter(range(1, 999))
    real = away.processor
    monkeypatch.setattr(away, "processor", lambda pids: real(pids) if list(pids) != [] and spare not in pids else 0.1 * next(used) if len(pids) > 1 else 0.05)
    app = dict(app_in(), close_after=3)
    assert away.check(app) == rules.LIMIT                               # it goes on working, in the process that was there
    monkeypatch.setattr(away, "processor", lambda pids: 9.0)            # one with a page that is busy: whose it is, nobody knows
    here = away.Window(app)
    assert here.used() is None
    here.end()


def test_a_question_of_the_page_goes_with_its_window(world):
    """Left alone it would come up on the screen."""
    world.question = True
    assert away.check(app_in()) == rules.OK
    assert [d["view_id"] for m, d in world.log if m == "kite-away/close"] == [900, 1] and world.views == {}


def test_a_compositor_that_missed_the_end_is_asked_again(world, monkeypatch):
    missed, real = [], world.close
    monkeypatch.setattr(world, "close", lambda number: real(number) if missed else missed.append(number))
    assert away.check(app_in()) == rules.OK and missed and world.views == {}


def test_unread_in_the_title_is_told_once_unless_a_message_said_it(world, monkeypatch):
    app = app_in(background="times")
    monkeypatch.setenv("TITLE", "(2) Chat")
    away.check(app)
    assert world.told == [("2 unread", "")] and store.state("chat1")["count"] == 2 and store.state("chat1")["tag"] == 42 and store.state("chat1")["proved"]
    soon(ended)
    away.check(app)
    assert len(world.told) == 1
    soon(ended)
    monkeypatch.setenv("TITLE", "(3) Chat")

    def message():
        soon(world.mapped)
        with open(away.heard_file("chat1"), "a") as f:      # (the shell does this, kiteshell/webapps.py)
            f.write(".")
    t = threading.Thread(target=message)
    t.start()
    away.check(app)
    t.join()
    assert len(world.told) == 1 and store.state("chat1")["messages"] == 1 and store.state("chat1")["count"] == 3
    soon(ended)
    monkeypatch.setenv("TITLE", "(4) Chat")
    away.check(dict(app, notifications=False))
    assert len(world.told) == 1


def test_opened_by_a_person_meanwhile_it_is_theirs(world):
    app = app_in(background="times", close_after=20, sooner=False)
    store.note("chat1", when=7, count=1)

    def person():
        soon(lambda: world.away)
        away.bring(app)
    t = threading.Thread(target=person)
    t.start()
    assert away.check(app) == rules.OPENED
    t.join()
    assert len(world.views) == 1 and not world.away
    assert (store.state("chat1")["when"], store.state("chat1")["count"], store.state("chat1")["running"]) == (7, 1, "")
    assert away.check(app) == rules.OPENED and len(starts()) == 1       # and while it is open there is nothing to look at


def test_a_browser_that_shows_nothing_or_goes(world, monkeypatch):
    monkeypatch.setenv("NO_WINDOW", "1")
    monkeypatch.setattr(away, "COMES", 1)
    app = app_in(background="times")
    assert away.check(app) == rules.BROKEN and store.state("chat1")["result"] == rules.BROKEN and store.state("chat1")["running"] == ""
    assert brave.end(PROFILE["id"])
    soon(ended)
    monkeypatch.delenv("NO_WINDOW")
    monkeypatch.setattr(away, "COMES", 10)

    def gone():
        soon(world.mapped)
        world.close(next(iter(world.views)))
    t = threading.Thread(target=gone)
    t.start()
    assert away.check(app) == rules.BROKEN
    t.join()


def test_a_page_that_asks_for_a_sign_in_is_told_once_of_an_app_that_had_one(world, monkeypatch):
    monkeypatch.setenv("TITLE", "Sign in to Chat")
    app = app_in(background="times")
    for _ in range(4):
        assert away.check(app) == rules.SIGNED_OUT
        soon(ended)
    assert world.told == []
    store.note("chat1", proved=True)
    for _ in range(5):
        away.check(app)
        soon(ended)
    assert [t for t, _b in world.told] == ["Chat wants you to sign in again"]


def test_a_check_that_is_asked_to_end_closes_its_window(world):
    app_in(background="times", close_after=60, sooner=False)
    code = "import sys; sys.path[:0]=%r; from kitewebapps import away, store; away.SHELL='/nowhere'; print(away.check(store.load('chat1')))" % ([os.path.join(KITE, p) for p in ("webapps", "shell")],)
    p = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
    soon(lambda: world.away)
    assert store.state("chat1")["running"] == "check"
    p.terminate()
    assert p.communicate(timeout=10)[0].strip() == rules.OPENED
    assert world.views == {} and store.state("chat1")["running"] == ""


def test_connected_is_its_window_away_and_a_second_time_does_nothing(world):
    app = app_in(background="always")
    assert away.begin(app) and away.where(app) == "away" and away.begin(app)
    assert len(starts()) == 1 and "--user-data-dir=" + store.profile_dir(PROFILE["id"]) in starts()[0]
    assert world.views[1]["app-id"] == "brave-chat.example.org__-kite-work1a2b"
    assert away.bring(app) and away.where(app) == "open"
    assert away.close(app, only_away=True) and away.where(app) == "open"
    assert away.close(app, wait=2) and away.where(app) is None


# ---- the program
def test_opening(world):
    app_in()
    assert program("open", "chat1").returncode == 0
    soon(world.mapped)
    assert program("open", "chat1").returncode == 0 and len(starts()) == 1      # its window comes to the front
    assert world.log[-1] == ("window-rules/focus-view", {"id": 1})
    assert program("open", "chat1", "https://evil.example/").returncode == 0 and len(starts()) == 1
    program("open", "chat1", "https://chat.example.org/room/7")                  # what an old message leads to
    soon(lambda: len(world.mapped()) == 2)
    assert starts()[1][-1] == "--app=https://chat.example.org/room/7" and store.state("chat1")["opened"]
    assert program("stop", "chat1").returncode == 0 and world.views == {} and store.state("chat1")["ended"]


def test_stopping_one_that_asks_first(world):
    app_in()
    program("open", "chat1")
    soon(world.mapped)
    world.stubborn = True
    assert program("stop", "chat1").returncode == 4 and len(world.views) == 1


def test_an_ordinary_window_of_a_profile(world):
    assert program("brave", PROFILE["id"]).returncode == 0
    soon(lambda: not ended())
    assert not any(a.startswith("--app") for a in starts()[0]) and "--user-data-dir=" + store.profile_dir(PROFILE["id"]) in starts()[0]
    assert brave.end(PROFILE["id"])
    soon(ended)
    assert program("brave", "gone1").returncode == 1


def test_what_it_answers(world, monkeypatch):
    for argv, code in ((("open", "../x"), 1), (("open", "gone1"), 1), (("closed", "gone1"), 0), (("dance", "chat1"), 2), ((), 2), (("--help",), 0)):
        assert program(*argv).returncode == code, argv
    app_in()
    monkeypatch.setenv("KITE_WEBAPPS_BROWSER", "/nowhere/brave")
    assert program("check", "chat1").returncode == 1


def test_a_compositor_from_before_the_update(world, monkeypatch):
    """Nothing is opened behind the person's back that could not be put away; opening goes on."""
    monkeypatch.setattr(world, "answer", lambda s, name, data, was=world.answer: {"error": "no such method"} if name.startswith("kite-away/") else was(s, name, data))
    app = app_in(background="times")
    monkeypatch.setattr(moment, "network", lambda: (True, False, False))
    monkeypatch.setattr(moment, "keyring_locked", lambda: False)
    assert rules.reason(app, moment.now(app), True) == rules.NEW_SESSION
    program("open", "chat1")
    soon(world.mapped)
    assert away.where(app) == "open" and away.bring(app) and away.close(app, wait=2)


def test_the_moment(world, monkeypatch):
    app = app_in()
    monkeypatch.setattr(moment, "network", lambda: (True, False, False))
    monkeypatch.setattr(moment, "keyring_locked", lambda: True)
    assert rules.reason(app, moment.now(app)) == rules.KEYRING
    away.start(app_in("mail1", url="https://mail.example.org/"))
    soon(world.mapped)
    assert rules.reason(app, moment.now(app)) is None                    # one that runs has its passwords
    away.start(app)
    soon(lambda: away.where(app) == "open")
    assert rules.reason(app, moment.now(app)) == rules.WINDOW


# ---- what the audit found (docs/lessons/audit-25-webapps.md)
@pytest.mark.parametrize("sign", ["asks", "popup"])
def test_a_page_that_asks_something_unseen_ends_the_check(world, sign):
    app = app_in(background="times", close_after=20, sooner=False)

    def page():
        soon(lambda: world.away)
        world.sign(1, **{sign: True})
    t = threading.Thread(target=page)
    t.start()
    before = time.monotonic()
    assert away.check(app) == rules.ASKS and time.monotonic() - before < 5
    t.join()
    title = "Chat has a question for you" if sign == "asks" else "Chat asks for a permission"
    assert world.views == {} and [t for t, _b in world.told] == [title] and store.state("chat1")["asks"]


def test_nothing_unseen_before_somebody_has_said_so(world):
    app_in(allowed="")
    assert program("check", "chat1", "--now").returncode == 3 and world.views == {} and starts() == []
    assert program("open", "chat1").returncode == 0
    soon(world.mapped)


def test_a_page_whose_process_has_gone_is_no_quiet_one(world, monkeypatch):
    monkeypatch.setattr(away.Window, "LOOKS", (0.1, 0.4))
    app = app_in(close_after=20, sooner=False)

    def out_of_memory():
        soon(world.mapped)
        time.sleep(1)
        monkeypatch.setattr(brave, "PROC", "/nowhere")
    t = threading.Thread(target=out_of_memory)
    t.start()
    assert away.check(app) == rules.BROKEN and store.state("chat1")["took"] < 10
    t.join()


def test_other_windows_that_come_and_go_are_no_work_of_the_page(world, monkeypatch):
    """Each of them wakes the check; a tick of the processor in a tenth of a second would look like work."""
    monkeypatch.setattr(rules.Quiet, "EVERY", 0.5)
    stop, looks = [], []
    real = rules.Quiet.look
    monkeypatch.setattr(rules.Quiet, "look", lambda self, used, when: (looks.append(when), real(self, used, when)))

    def others():
        while not stop:
            world.tell("window-rules/events/watch", {"event": "view-mapped", "view": {"id": 77}})
            time.sleep(0.02)
    t = threading.Thread(target=others)
    t.start()
    try:
        assert away.check(app_in()) == rules.OK
    finally:
        stop.append(1)
        t.join()
    assert looks and all(b - a >= 0.5 for a, b in zip(looks, looks[1:], strict=False))
    assert not any("title" in e for m, d in world.log if m == "window-rules/events/watch" for e in d["events"])


def test_a_window_that_comes_late_is_still_expected(world, monkeypatch):
    """Brave stood still: when it shows the window at last, nobody sees it."""
    monkeypatch.setenv("NO_WINDOW", "1")
    monkeypatch.setattr(away, "COMES", 1)
    app = app_in(background="times")
    assert away.check(app) == rules.BROKEN
    assert [d["seconds"] for m, d in world.log if m == "kite-away/expect"] == [away.EXPECTED] and away.EXPECTED > 10 * 25
    number = world.open(app_id=store.window_class(app), title="Chat", pid=1, leave=os.path.join(os.environ["HOME"], "x"))
    assert number in world.away
    away.close(app)
    # a person who opens the app after that gets a window, at the first click
    assert away.opening("chat1")[0] == ""
    away.call(away.EXPECT, app_id=store.window_class(app), seconds=away.EXPECTED)
    monkeypatch.delenv("NO_WINDOW")
    away.open_seen(app)
    soon(world.mapped)
    assert not world.away


def test_a_click_while_a_check_opens_the_window(world, monkeypatch):
    """The window that is coming is theirs; and when it does not come after all, another one does."""
    app = app_in()
    away.start(app_in("mail1", url="https://mail.example.org/"))
    soon(world.mapped)
    away.call(away.EXPECT, app_id=store.window_class(app), seconds=away.EXPECTED)
    away.is_opening("chat1", "unseen")
    count = len(starts())
    t = threading.Timer(0.7, lambda: away.start(app))
    t.start()
    away.open_seen(app)
    t.join()
    assert away.where(app) == "open" and len(starts()) == count + 1
    away.close(app, wait=2)
    away.is_opening("chat1", "unseen")
    monkeypatch.setattr(away, "SOON", 0.5)
    away.open_seen(app)
    soon(lambda: away.where(app) == "open")
    assert len(starts()) == count + 2


# ---- the person's Brave stands still
def still(monkeypatch, tmp_path):
    """A Brave that runs, and a start that waits for its answer, as Chromium's does before it takes the other for dead."""
    script = tmp_path / "stuck"
    script.write_text("#!/bin/bash\nsleep 60 &\necho $$ $! > %s\nwait\n" % (tmp_path / "stuck.pids"))
    script.chmod(0o755)
    monkeypatch.setenv("KITE_WEBAPPS_BROWSER", str(script))
    return lambda: [int(p) for p in (tmp_path / "stuck.pids").read_text().split()]


def test_a_start_that_nobody_answers_is_ended_long_before_it_ends_the_persons_brave(world, monkeypatch, tmp_path):
    away.start(app_in("mail1", url="https://mail.example.org/"))
    soon(world.mapped)
    there = brave.processes(PROFILE["id"])
    pids = still(monkeypatch, tmp_path)
    monkeypatch.setattr(away, "HANDS_OVER", 1)
    app = app_in(background="times")
    before = time.monotonic()
    assert away.check(app) == rules.BROKEN and time.monotonic() - before < 6 and store.state("chat1")["result"] == rules.BROKEN
    soon(lambda: not any(os.path.exists("/proc/%d" % p) and "Z" not in open("/proc/%d/stat" % p).read().rsplit(")", 1)[1][:3] for p in pids()))
    assert brave.processes(PROFILE["id"]) == there                      # the other one is as it was
    assert away.begin(app) is False
    with pytest.raises(away.Gone, match="does not answer"):
        away.open_seen(app)
    assert away.opening("chat1")[0] == "" and away.HANDS_OVER == 1


def test_ten_seconds_are_less_than_chromiums_twenty():
    assert away.HANDS_OVER <= 10


def test_a_start_that_is_the_browser_itself_is_left_alone(world, monkeypatch, tmp_path):
    """The one that ran ended just then, and ours has taken its place."""
    pids = still(monkeypatch, tmp_path)
    monkeypatch.setattr(away, "HANDS_OVER", 0.5)
    child = away.run([brave.find()], PROFILE["id"])
    soon(lambda: (tmp_path / "stuck.pids").exists() and len(pids()) == 2)
    monkeypatch.setattr(away, "_main", lambda _profile: pids()[1])
    away._hand_over(child, PROFILE["id"])
    assert child.poll() is None
    os.killpg(child.pid, 9)
    child.wait()


def test_one_that_is_known_to_stand_still_is_not_even_asked(world, monkeypatch):
    away.start(app_in("mail1", url="https://mail.example.org/"))
    soon(world.mapped)
    main = away._main(PROFILE["id"])
    assert away.answers(main)
    count = len(starts())
    monkeypatch.setattr(world, "hung", [{"pid": main}], raising=False)
    with pytest.raises(away.Gone):
        away.start(app_in())
    world.hung = []
    os.kill(main, 19)                                                   # (the pretended one, in this test's own folder)
    try:
        soon(lambda: not away.answers(main))
        with pytest.raises(away.Gone):
            away.start(app_in())
    finally:
        os.kill(main, 18)
    assert len(starts()) == count


def test_pressed_twice_it_opens_once(world):
    app_in()
    both = [subprocess.Popen([sys.executable, PROGRAM, "open", "chat1"], stdout=subprocess.DEVNULL) for _ in range(3)]
    for p in both:
        assert p.wait(20) == 0
    soon(world.mapped)
    time.sleep(1)
    assert len(starts()) == 1 and len(world.views) == 1


def test_checks_wait_for_their_turn(world):
    import fcntl
    away.start(app_in("mail1", url="https://mail.example.org/"))        # (that Brave runs, so nobody asks for the keyring)
    soon(world.mapped)
    app_in(background="times")
    os.makedirs(store.run_dir(), exist_ok=True)
    with open(os.path.join(store.run_dir(), "checks.lock"), "w") as turn:
        fcntl.flock(turn, fcntl.LOCK_EX)
        p = subprocess.Popen([sys.executable, PROGRAM, "check", "chat1", "--now"], stderr=subprocess.PIPE, text=True)
        time.sleep(2.5)
        assert p.poll() is None and len(world.views) == 1
        fcntl.flock(turn, fcntl.LOCK_UN)
        soon(lambda: world.away)
        p.terminate()
        p.communicate(timeout=15)
    assert not world.away

