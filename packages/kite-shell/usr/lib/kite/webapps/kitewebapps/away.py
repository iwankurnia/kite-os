"""A web app's windows, and one that is put away: open, and on no screen
(the compositor's kite-away, docs/WEBAPPS-SHARED.md). That is how an app is
looked at in the background: its own window, away for a while (check), or for
as long as it is to stay connected (begin; the shell watches over it then,
kiteshell/webapps.py).

Its page is Brave's: its messages come from Brave itself, and nobody looks
into it. When a check is over is judged from outside (rules.Quiet).
"""
import os
import select
import signal
import socket
import subprocess
import time

from . import brave, rules, send, store

EXPECT, BRING, CLOSE, LIST, WATCH = ("kite-away/" + m for m in ("expect", "bring", "close", "list", "watch"))
VIEWS, FOCUS, SHUT, EVENTS = "window-rules/list-views", "window-rules/focus-view", "window-rules/close-view", "window-rules/events/watch"
COMES = 25                      # s until Brave must have shown the window
SHELL = os.environ.get("KITE_SHELL_DIR") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))), "shell")


class Gone(Exception):
    """The window, or the compositor, is not there (any more)."""


class Stopped(Exception):
    pass


# --------------------------------------------------------- the windows --
def call(method, **data):
    from kiteshell import wf
    try:
        return wf.call(method, data, timeout=5.0)
    except wf.Error as e:
        raise Gone(str(e))


def can():
    """Does the compositor put windows away? (After an update: from the next sign-in on.)"""
    try:
        call(LIST)
        return True
    except Gone:
        return False


def windows(app, known=None):
    """APP's windows, those that can be seen first: [{"id", "app_id", "title", "pid", "away"}]."""
    known = known or store.index(store.every_app())
    found = []
    try:
        found = [dict(v, away=True) for v in call(LIST).get("away", [])]
    except Gone:
        pass                                    # (an older compositor)
    there = {v["id"] for v in found}
    for v in call(VIEWS):
        # (one that is not mapped is only being made: whether it will be away is not said yet)
        if isinstance(v, dict) and v.get("role") == "toplevel" and v.get("mapped", True) and v.get("id") not in there:
            found.append({"id": v["id"], "app_id": v.get("app-id") or "", "title": v.get("title") or "", "pid": v.get("pid") or 0,
                          "away": v.get("away") is True})
    return sorted((v for v in found if (store.find(v.get("app_id"), known) or {}).get("id") == app["id"]), key=lambda v: v["away"])


def where(app):
    """"open", "away" or None."""
    try:
        there = windows(app)
    except Gone:
        return None
    return None if not there else "away" if there[0]["away"] else "open"


def bring(app):
    """Its window to the front, back from where it was put. False without one."""
    try:
        there = windows(app)
        if there:
            call(BRING, view_id=there[0]["id"]) if there[0]["away"] else call(FOCUS, id=there[0]["id"])
        return bool(there)
    except Gone:
        return False


def close_view(number):
    """Really close the window NUMBER, with its questions first: "Save as" of a download that a page began by itself is
    away with it, and would come up on the screen when it is left alone."""
    for _again in range(3):
        children = [v["id"] for v in call(VIEWS) if isinstance(v, dict) and v.get("parent") == number and v.get("role") == "toplevel"]
        if not children:
            break
        for child in children:
            call(CLOSE, view_id=child)
        time.sleep(0.3)
    try:
        call(CLOSE, view_id=number)
    except Gone:                                # (an older compositor)
        call(SHUT, id=number)


def close(app, only_away=False, wait=0.0):
    """Close its windows, really. False when one is still there after WAIT s (it asks something, mostly)."""
    try:
        for view in windows(app):
            if view["away"] or not only_away:
                close_view(view["id"])
        end = time.monotonic() + wait
        while wait and windows(app):
            if time.monotonic() > end:          # it asks something ("Leave site?"): a person has to see it
                bring(app)
                return False
            time.sleep(0.1)
    except Gone:
        pass
    return True


def start(app, url=None, *more):
    """Brave with a window of APP: a process of its own, or a message to the one that runs. It counts as Brave (or as a
    profile of ours), not as the one app, which is only the first in it: no limits, no lower priority."""
    app = with_person(app)
    brave.prepare(app["profile"])
    return run(brave.window_command(brave.find(), app, url) + list(more), app["profile"])


def with_person(app):
    """APP with a person that is there: the one it was added as may have been deleted in Brave."""
    if app["profile"] == store.DEFAULT and app["brave"] != "Default" and not os.path.isdir(os.path.join(brave.home(), app["brave"])):
        return store.change(app["id"], brave=brave.person_in_use()) or app
    return app


def run(argv, profile):
    scope = os.path.join(SHELL, "kite-run-app")
    if os.path.exists(scope):
        argv = [scope, "--id", "brave-browser" if profile == store.DEFAULT else "kite-webapps-" + profile, "--"] + argv
    quiet = subprocess.DEVNULL
    return subprocess.Popen(argv, stdin=quiet, stdout=quiet, stderr=quiet, start_new_session=True)


# ------------------------------------------------------ one that is away --
class Events:
    """What happens to windows meanwhile, without a desktop program's main loop."""

    def __init__(self):
        from kiteshell import wf
        self.wf, self.sockets = wf, []
        try:
            for method, data in ((EVENTS, {"events": ["view-mapped", "view-unmapped", "view-title-changed"]}), (WATCH, {})):
                s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                self.sockets.append(s)
                s.settimeout(5)
                s.connect(wf.socket_path() or "")
                wf._send(s, method, data)
                answer = wf._receive(s)
                if isinstance(answer, dict) and "error" in answer:
                    raise OSError(answer["error"])
        except (OSError, ValueError) as e:
            self.close()
            raise Gone(str(e))

    def wait(self, seconds, also):
        """Until something happens, at most SECONDS. ALSO: a descriptor that ends the wait too."""
        for s in select.select(self.sockets + [also], [], [], max(0, seconds))[0]:
            if s is not also:
                try:
                    self.wf._receive(s)
                except (OSError, ValueError) as e:
                    raise Gone(str(e))

    def close(self):
        for s in self.sockets:
            s.close()


def processor(pids):
    """Seconds of processor the processes PIDS have used."""
    total = 0
    for pid in pids:
        try:
            with open(os.path.join(brave.PROC, str(pid), "stat")) as f:
                total += sum(map(int, f.read().rsplit(")", 1)[1].split()[11:13]))
        except (OSError, ValueError, IndexError):
            pass
    return total / os.sysconf("SC_CLK_TCK")


def slowness():
    """How much slower than the laptop this was made on this computer adds up, from 1 (as fast, or faster) to 5: what is
    next to nothing there may be some percent of a Chromebook's processor. The best of some turns of 8 ms (there): one
    that shares its core with somebody busy takes longer."""
    best = 1.0
    for _turn in range(6):
        began, n = time.process_time(), 0
        for i in range(100_000):
            n += i
        best = min(best, time.process_time() - began)
    return min(5.0, max(1.0, best / 0.010))


class Window:
    """One window of APP that nobody sees."""

    YOUNG = 0.5                 # s of processor: a process that has used less until now has no page yet

    def __init__(self, app, clock=time.monotonic):
        self.app, self.clock, self.view, self.stopping = app, clock, None, False
        self.known = store.index(store.every_app())
        # Those with a page. Brave keeps an empty one ready, takes it for the next page and makes a new one.
        self.before = {p for p in brave.processes(app["profile"]) if processor([p]) >= self.YOUNG}
        self.wake_r, self.wake_w = os.pipe()
        self.events = Events()

    def stop(self, *_):
        self.stopping = True
        os.write(self.wake_w, b"x")

    def wait(self, seconds):
        self.events.wait(seconds, self.wake_r)
        if self.stopping:
            raise Stopped

    def look(self):
        """The app's windows now; the one that can be seen, if there is one, is what counts."""
        there = windows(self.app, self.known)
        self.view = there[0] if there else None
        return self.view

    def open(self):
        """The window is there. True when it is away, False when a person has it."""
        if self.look() is None:
            call(EXPECT, app_id=store.window_class(self.app), seconds=COMES)
            child = start(self.app)
            end = self.clock() + COMES
            while self.look() is None:
                child.poll()
                if self.clock() >= end:
                    raise Gone("no window came")
                self.wait(min(1.0, end - self.clock()))
        return self.view["away"]

    def used(self):
        """Seconds of processor of what began with the window: its page's processes, mostly. None when it shares those that
        were there, which nobody can tell apart. (Small helpers that were there count too: they do next to nothing.)"""
        new = [p for p in brave.processes(self.app["profile"]) if p not in self.before]
        return processor(new) if new else None

    def close(self):
        """It is away no more: a compositor that was busy may have missed the first time."""
        for _again in range(3):
            close(self.app, only_away=True)
            for _look in range(20):
                try:
                    if not any(v["away"] for v in windows(self.app, self.known)):
                        return
                except Gone:
                    return
                time.sleep(0.1)

    def end(self):
        self.events.close()
        os.close(self.wake_r)
        os.close(self.wake_w)


def heard_file(ident):
    return os.path.join(store.run_dir(), ident + ".heard")


def heard(ident):
    """How many messages of the app the desktop has had during this check (kiteshell/webapps.py writes them down)."""
    try:
        return os.path.getsize(heard_file(ident))
    except OSError:
        return 0


def _listen(ident, on):
    if on:
        store.write(heard_file(ident), " ")
        os.truncate(heard_file(ident), 0)
    else:
        try:
            os.unlink(heard_file(ident))
        except OSError:
            pass


def look(app, here):
    """A check in HERE, a Window: (result, title, messages)."""
    ident = app["id"]
    if not here.open():
        return rules.OPENED, "", 0
    quiet = rules.Quiet(here.clock(), app["close_after"], app["sooner"], slowness())        # the person's time counts from here
    messages = 0
    while True:
        left = quiet.left(here.clock())
        if left <= 0:
            break
        here.wait(min(left, quiet.EVERY))
        view = here.look()
        if view is None:
            raise Gone("the window has gone")
        if not view["away"]:                    # somebody has opened it: from now on it is theirs
            return rules.OPENED, "", 0
        if quiet.sooner:
            quiet.look(here.used(), here.clock())
        if heard(ident) > messages:
            messages = heard(ident)
            quiet.message(here.clock())
    title = here.view["title"]
    result = rules.title_says(title, app["url"])
    if result == rules.OK and quiet.cut_short():
        result = rules.LIMIT
    return result, title, heard(ident)


def check(app, window=Window):
    """One look at APP, from its start to its end; the state is written. Its result."""
    ident, started = app["id"], store.now()
    store.note(ident, running="check", started=started)
    result, title, messages, here = rules.BROKEN, "", 0, None
    ends = {sig: signal.getsignal(sig) for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)}

    def early(*_):
        raise Stopped
    try:
        for sig in ends:
            signal.signal(sig, early)
        _listen(ident, True)
        here = window(app)
        for sig in ends:
            signal.signal(sig, here.stop)
        result, title, messages = look(app, here)
    except Stopped:
        result = rules.OPENED
    except (Gone, OSError) as e:
        print("kite-webapp: %s: %s" % (ident, e), flush=True)
    finally:
        for sig in ends:
            signal.signal(sig, signal.SIG_IGN)
        if here is not None:
            here.close()                        # (the one that is away: a person's stays)
            here.end()
        _listen(ident, False)
        for sig, before in ends.items():
            signal.signal(sig, before)
    ended(app, result, title, messages, started)
    return result


def ended(app, result, title, messages, started):
    """Write a check down, and say what is to be said: how many are unread, when no message said it, and once when it
    has failed three times in a row."""
    ident = app["id"]
    state = store.state(ident)
    if result in (rules.OK, rules.LIMIT):
        count = rules.count_of(title)
        if count > state["count"] >= 0 and not messages:
            tell_count(app, state, count)
            messages = 1
        state.update(count=count, proved=state["proved"] or bool(messages or count))
    tell = False
    if result == rules.SIGNED_OUT and not state["proved"]:
        state.update(result=result, running="", failed=0)       # never signed in: nothing new
    else:
        state, tell = rules.after(state, result, started)
        if tell and result == rules.SIGNED_OUT:
            tell = rules.may_say_signed_out(state, app, started)
            state.update(told_out=started) if tell else state.update(told=False)       # (asked again at the next one)
    took = store.now() - started
    if result in (rules.OK, rules.LIMIT, rules.SIGNED_OUT):
        state["usual"] = rules.usual(state, took)
    if result != rules.OPENED:
        state.update(when=started, took=round(took, 1), messages=messages)
    state.pop("greeted")                        # (the shell's to write)
    store.note(ident, **state)
    if tell:
        from . import words
        send.notify(app, *words.failing(app, result))


def tell_count(app, state, count):
    """STATE with the notification's number in it."""
    if app["notifications"]:
        state["tag"] = send.notify(app, "%d unread" % count, replaces=int(state["tag"])) or state["tag"]


def begin(app, window=Window):
    """Stay connected: its window is there, away. True when it is."""
    here = None
    try:
        here = window(app)
        here.open()
        return True
    except (Gone, OSError) as e:
        print("kite-webapp: %s: %s" % (app["id"], e), flush=True)
        return False
    finally:
        if here is not None:
            here.end()
