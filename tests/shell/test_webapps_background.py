"""Web Apps: a check, staying connected, and the window taking over
(kitewebapps/background.py, pipe.py, kite-webapp), with a pretended Brave
(webapps_brave.py). The real one: tests/webapps."""
import json
import os
import signal
import subprocess
import sys
import threading
import time

import pytest

pytest.importorskip("gi")
from webapps_common import BRAVE, PROGRAM, home, record  # noqa: E402
from kitewebapps import brave as browser  # noqa: E402
from kitewebapps import background, lock, moment, pipe, rules, store  # noqa: E402


class Sender:
    """Instead of the desktop."""

    def __init__(self):
        self.sent, self.closed = [], []

    def notify(self, app, title, body="", **more):
        self.sent.append(dict(more, app=app["id"], title=title, body=body))
        return len(self.sent) + 100

    def close(self, number):
        self.closed.append(number)

    def picture(self, _raw):
        return None


@pytest.fixture
def brave(tmp_path, monkeypatch):
    home(tmp_path, monkeypatch)
    monkeypatch.setenv("KITE_WEBAPPS_BROWSER", BRAVE)
    monkeypatch.setenv("FAKE_BRAVE_LOG", str(tmp_path / "brave.log"))
    monkeypatch.setattr(rules, "MINIMUM", 0.5)
    monkeypatch.setattr(rules, "QUIET", 0.4)
    log = tmp_path / "brave.log"
    return lambda: [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


def check(path, sender=None, longest=5, **more):
    app = record(store, url="http://chat.example.org" + path, **more)
    sender = sender or Sender()
    old = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP, signal.SIGUSR1)}
    try:
        result = background.run(app, BRAVE, "check", longest, page=lambda a, b, n: background.Page(a, b, n, sender=sender))
    finally:
        for sig, handler in old.items():
            signal.signal(sig, handler)
    return result, store.state("chat1"), sender


def asked(log, method):
    return [e["params"] for e in log if e.get("method") == method]


def test_a_quiet_page_ends_the_check_and_brave_ends_in_order(brave):
    started = time.monotonic()
    result, state, _sender = check("/quiet")
    assert result == rules.OK and time.monotonic() - started < 4
    assert state["result"] == "ok" and state["bytes"] == 5000 and state["running"] == "" and state["took"] >= 0.5
    log = brave()
    assert log[-1]["what"] == "closed"
    assert [p["behavior"] for p in asked(log, "Browser.setDownloadBehavior")] == ["deny"]
    refused = {p["permission"]["name"]: p["setting"] for p in asked(log, "Browser.setPermission")}
    assert refused["audioCapture"] == refused["videoCapture"] == refused["geolocation"] == "denied"
    agent = asked(log, "Emulation.setUserAgentOverride")[0]
    assert "Headless" not in agent["userAgent"] and agent["userAgentMetadata"]["brands"]


def test_messages_become_kiteos_own(brave):
    _result, state, sender = check("/messages")
    first, second = sender.sent
    assert (first["title"], first["body"], first["url"]) == ("Ann", "hello <b>there</b> & co", "http://chat.example.org/room/1")
    assert second["url"] == "" and second["picture"] is None        # another site's address, and no picture
    assert state["messages"] == 2 and state["tags"] == {"ann": 101}
    again = Sender()
    check("/messages", again)
    assert again.sent[0]["replaces"] == 101 and [s["quiet"] for s in again.sent] == [True, True]      # it greets the same way each time


def test_notifications_off_is_off(brave):
    _result, _state, sender = check("/messages", notifications=False)
    assert sender.sent == []


def test_a_page_that_never_rests_is_ended_after_its_time(brave):
    started = time.monotonic()
    result, state, _sender = check("/busy", longest=2)
    assert result == rules.LIMIT and 2 <= time.monotonic() - started < 6 and state["result"] == "limit" and state["bytes"] > 20000


def test_what_cannot_be_reached_is_told_the_third_time(brave, monkeypatch):
    told = []
    monkeypatch.setattr(background.send, "notify", lambda app, title, text="": told.append(title))
    for n in range(4):
        result, state, _sender = check("/gone")
        assert result == rules.UNREACHABLE and state["failed"] == n + 1
    assert told == ["Chat cannot be reached"]


def test_a_sign_in_page_counts_only_after_one_was_signed_in(brave):
    result, state, _sender = check("/signin")
    assert result == rules.SIGNED_OUT and state["failed"] == 0
    check("/quiet")
    result, state, _sender = check("/signin")
    assert result == rules.SIGNED_OUT and state["failed"] == 1


def test_no_window_no_download_no_question(brave):
    check("/popup")
    log = brave()
    assert asked(log, "Target.closeTarget") == [{"targetId": "T9"}]     # the window the site opened by itself
    assert asked(log, "Page.handleJavaScriptDialog") == [{"accept": False}]
    worker = [e["method"] for e in log if e.get("session") == "S5"]
    assert worker.index("Debugger.setInstrumentationBreakpoint") < worker.index("Runtime.runIfWaitingForDebugger") < \
        worker.index("Runtime.evaluate") < worker.index("Debugger.disable")     # taken over before the worker's first line


def test_a_crash_and_a_hang_come_to_an_end(brave, monkeypatch):
    assert check("/crash")[0] == rules.BROKEN
    monkeypatch.setattr(background, "LOADING", 0.5)
    assert check("/hang")[0] == rules.UNREACHABLE


def test_a_brave_that_does_not_end_is_ended(brave, monkeypatch):
    monkeypatch.setenv("FAKE_BRAVE_DEAF", "1")
    real = pipe.Browser.close
    monkeypatch.setattr(pipe.Browser, "close", lambda self, timeout=6: real(self, 0.3))
    check("/quiet")
    pid = brave()[-1]["pid"]
    assert not os.path.exists("/proc/%d" % pid)


def test_the_pipe_reaches_nobody_else(brave):
    """Brave gets descriptors 3 and 4 and nothing else of ours."""
    r, w = os.pipe()
    os.set_inheritable(w, True)
    try:
        b = pipe.Browser([sys.executable, "-c", "import os; os.write(4, repr(sorted(map(int, os.listdir('/proc/self/fd')))).encode() + b'\\0')"])
        got = b""
        while b"\0" not in got:
            got += os.read(b.r, 100)
        b.end(2)
    finally:
        os.close(r)
        os.close(w)
    assert json.loads(got[:-1])[:5] == [0, 1, 2, 3, 4] and len(json.loads(got[:-1])) <= 6    # (and the folder it reads)


def test_too_much_at_once_ends_it(brave, monkeypatch):
    monkeypatch.setattr(pipe, "BIGGEST", 1000)
    b = pipe.Browser([sys.executable, "-c", "import os,time; os.write(4, b'x' * 5000); time.sleep(20)"])
    with pytest.raises(pipe.Gone):
        for _ in range(50):
            b.step(0.2)
    b.end()
    assert b.process.returncode is not None


def test_limits_by_the_computers_memory():
    assert background.limits(4 << 30) == 1 << 30 and background.limits(2 << 30) == 700 << 20 and background.limits(64 << 30) == 2 << 30


# ---- the program itself, on a bus of its own without a keyring
@pytest.fixture
def program(brave, tmp_path):
    if subprocess.run(["which", "dbus-daemon"], stdout=subprocess.DEVNULL).returncode:
        pytest.skip("no dbus-daemon")
    conf = tmp_path / "bus.conf"
    conf.write_text('<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN" '
                    '"http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd"><busconfig><type>session</type><listen>unix:path=%s</listen>'
                    '<policy context="default"><allow send_destination="*" eavesdrop="true"/><allow eavesdrop="true"/><allow own="*"/></policy></busconfig>' % (tmp_path / "bus"))
    bus = subprocess.Popen(["dbus-daemon", "--config-file=%s" % conf, "--nofork", "--nopidfile"])
    end = time.monotonic() + 5
    while not (tmp_path / "bus").exists() and time.monotonic() < end:
        time.sleep(0.02)
    env = dict(os.environ, DBUS_SESSION_BUS_ADDRESS="unix:path=%s" % (tmp_path / "bus"), DBUS_SYSTEM_BUS_ADDRESS="unix:path=/nonexistent")
    started = []

    def run(*argv, wait=True, **more):
        p = subprocess.Popen([PROGRAM] + list(argv), env=dict(env, **more), stderr=subprocess.PIPE, text=True, start_new_session=True)
        started.append(p)
        if wait:
            _out, said = p.communicate(timeout=30)
            return p.returncode, said
        return p
    yield run
    for p in started:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        p.wait()
    subprocess.run(["pkill", "-9", "-f", str(tmp_path)])
    bus.kill()
    bus.wait()


def until(true, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if true():
            return True
        time.sleep(0.02)
    return False


def test_the_window_takes_over_from_the_background_and_gives_back(program, brave):
    record(store, url="http://chat.example.org/quiet", background="always")
    stays = program("stay", "chat1", wait=False)
    assert until(lambda: store.state("chat1")["running"] == "stay")
    started = time.monotonic()
    window = program("open", "chat1", wait=False)
    assert until(lambda: any(e["what"] == "start" and not e["headless"] for e in brave()))
    assert time.monotonic() - started < 3
    assert (stays.wait(5), stays.stderr.read()) == (0, "") and lock.holder("chat1") == "window"
    order = [(e["what"], e.get("headless")) for e in brave() if e["what"] in ("start", "closed")]
    assert order[-2:] == [("closed", None), ("start", False)]           # the one has written everything down before the other begins
    assert os.path.exists(os.path.join(store.run_dir(), "chat1.window"))
    assert program("check", "chat1", "--now") == (3, "It is open.\n")
    assert program("stop", "chat1")[0] == 0
    assert window.wait(5) == 0 and not os.path.exists(os.path.join(store.run_dir(), "chat1.window")) and lock.holder("chat1") is None


def test_both_at_once_is_one_browser(program, brave):
    record(store, url="http://chat.example.org/quiet")
    many = [program("open" if n % 2 else "stay", "chat1", wait=False) for n in range(6)]
    assert until(lambda: lock.holder("chat1") == "window" and any(e["what"] == "start" and not e["headless"] for e in brave()))
    time.sleep(1.5)
    running = set()
    for e in brave():
        if e["what"] == "start" and "/chat1/profile" in str(e["args"]):
            running.add(e["pid"])
    alive = [pid for pid in running if os.path.exists("/proc/%d" % pid) and " Z " not in open("/proc/%d/stat" % pid).read()]
    assert len(alive) == 1, many


def test_a_background_that_does_not_let_go_is_made_to(program, brave):
    record(store, url="http://chat.example.org/quiet")
    browser.learn(BRAVE)
    stays = program("stay", "chat1", wait=False, FAKE_BRAVE_DEAF="1")
    assert until(lambda: store.state("chat1")["running"] == "stay")
    os.kill(stays.pid, signal.SIGSTOP)                                  # it hangs
    program("open", "chat1", wait=False)
    assert until(lambda: lock.holder("chat1") == "window", 15)
    hidden = [e["pid"] for e in brave() if e["what"] == "start" and e["headless"]][-1]
    assert until(lambda: not os.path.exists("/proc/%d" % hidden))


def test_a_message_at_another_sites_address_opens_the_app(program, brave):
    record(store, url="http://chat.example.org/quiet")
    program("open", "chat1", "https://elsewhere.example/steal", wait=False)
    assert until(lambda: any(e["what"] == "start" for e in brave()))
    assert brave()[-1]["args"][-1] == "--app=http://chat.example.org/quiet"
    program("stop", "chat1")
    program("open", "chat1", "http://chat.example.org/room/7", wait=False)
    assert until(lambda: brave()[-1]["what"] == "start")
    assert brave()[-1]["args"][-1] == "--app=http://chat.example.org/room/7"


def test_what_the_program_refuses(program):
    assert program("check", "../../x")[0] == 1 and program("open", "nosuch1")[0] == 1 and program("dance", "chat1")[0] == 2
    record(store)
    assert program("check", "chat1", KITE_WEBAPPS_BROWSER="/nonexistent")[0] == 1


# ---- the moment
class Bus:
    def __init__(self, **answers):
        self.answers = answers

    def call_sync(self, _name, _path, _interface, method, _params, _type, _flags, _ms, _none):
        from gi.repository import GLib
        got = self.answers.get(method)
        if got is None:
            raise GLib.Error("nobody")
        return GLib.Variant(*got)


def test_the_keyring_is_never_asked_for(monkeypatch):
    has, no = ("(b)", (True,)), ("(b)", (False,))
    names = ("(as)", (["org.freedesktop.secrets"],))
    assert moment.keyring_locked(Bus(NameHasOwner=no, ListActivatableNames=("(as)", ([],)))) is False       # no keyring here at all
    assert moment.keyring_locked(Bus(NameHasOwner=no, ListActivatableNames=names, ReadAlias=("(o)", ("/",)))) is True      # none made yet
    ring = ("(o)", ("/org/x",))
    from gi.repository import GLib
    assert moment.keyring_locked(Bus(NameHasOwner=has, ReadAlias=ring, Get=("(v)", (GLib.Variant("b", True),)))) is True
    assert moment.keyring_locked(Bus(NameHasOwner=has, ReadAlias=ring, Get=("(v)", (GLib.Variant("b", False),)))) is False
    assert moment.keyring_locked(Bus()) is True                         # nobody answers: rather not


def test_what_networkmanager_says():
    assert moment.from_properties({"State": 70, "Connectivity": 4, "Metered": 4}) == (True, False, False)
    assert moment.from_properties({"State": 20, "Connectivity": 1, "Metered": 0}) == (False, False, False)
    assert moment.from_properties({"State": 60, "Connectivity": 2, "Metered": 1}) == (True, True, True)
    assert moment.from_properties({"State": 70, "Metered": 3})[2] is True and moment.from_properties({}) == (True, False, False)


def test_a_stop_in_the_middle_is_no_failure(brave):
    app = record(store, url="http://chat.example.org/busy")
    threading.Timer(0.8, lambda: os.kill(os.getpid(), signal.SIGTERM)).start()
    old = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP, signal.SIGUSR1)}
    try:
        result = background.run(app, BRAVE, "check", 20, page=lambda a, b, n: background.Page(a, b, n, sender=Sender()))
    finally:
        for sig, handler in old.items():
            signal.signal(sig, handler)
    assert result == rules.OPENED and store.state("chat1")["when"] == 0 and store.state("chat1")["running"] == ""


def test_never_two_browsers_on_one_profile(program, brave):
    """kite-webapp is killed, its browser lives on: the next one waits until that has ended."""
    record(store, url="http://chat.example.org/quiet")
    window = program("open", "chat1", wait=False)
    assert until(lambda: any(e["what"] == "start" for e in brave()) and browser.left_over("chat1"))
    first = browser.left_over("chat1")
    os.kill(window.pid, signal.SIGKILL)                 # the waiting sh only
    window.wait()
    assert lock.holder("chat1") is None and os.path.exists("/proc/%d" % first)
    program("check", "chat1", "--now", wait=False)
    assert until(lambda: any(e["what"] == "start" and e["headless"] and "/chat1/profile" in str(e["args"]) for e in brave()))
    whats = [(e["what"], e["pid"]) for e in brave() if e["what"] in ("start", "window gone")]
    assert ("window gone", first) in whats and not browser.left_over("chat1")


def test_who_asked_hears_that_there_is_nothing(program, brave):
    from kitewebapps import words
    app = record(store)
    state = dict(store.STATE)
    assert words.asked(app, "", state)[0] == "Nothing new from Chat"
    assert words.asked(app, words.REASON["offline"], state) == ("Chat was not looked at", "You are not connected.")
    assert "sign-in" in words.asked(app, "", dict(state, result="signed-out"))[0]


def test_told_to_end_while_a_site_does_not_answer(program, brave):
    """The window is wanted while the page still loads: at once, not after LOADING."""
    record(store, url="http://chat.example.org/hang")
    check = program("check", "chat1", "--now", wait=False)
    assert until(lambda: asked(brave(), "Page.navigate"))
    started = time.monotonic()
    program("open", "chat1", wait=False)
    assert until(lambda: any(e["what"] == "start" and not e["headless"] for e in brave()))
    assert time.monotonic() - started < 3 and check.wait(5) == 0
    assert any(e["what"] == "closed" for e in brave())                  # in order, not killed
