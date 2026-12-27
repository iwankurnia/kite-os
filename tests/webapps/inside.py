"""What tests/webapps/run does inside the desk: each line one thing that was
seen to be so with the real Brave. Exit status 1 when one was not."""
import json
import os
import signal
import subprocess
import sys
import time

sys.path[:0] = ["/usr/lib/kite/webapps", "/usr/lib/kite/shell", "/tests/shell"]
from kitewebapps import away, brave, store  # noqa: E402

PROGRAM = "/usr/lib/kite/webapps/kite-webapp"
FOLDER = "/tmp/webapps-site"
PORT = 8123
failed = []


def say(ok, words):
    print("  %s   %s" % ("ok  " if ok else "FAIL", words), flush=True)
    if not ok:
        failed.append(words)


def until(true, seconds=15):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        got = true()
        if got:
            return got
        time.sleep(0.05)
    return None


def windows():
    out = subprocess.run(["kite-wf", "call", "window-rules/list-views"], stdout=subprocess.PIPE, text=True).stdout
    return [v for v in json.loads(out or "[]") if v.get("role") == "toplevel" and v.get("mapped")]


def window_of(ident, seen=True):
    """The app's window that can be seen (or, not SEEN, the one that is away)."""
    known = store.index(store.every_app())
    return next((v for v in windows() if (store.find(v.get("app-id"), known) or {}).get("id") == ident and bool(v.get("away")) is not seen), None)


def is_away(ident):
    return window_of(ident, seen=False)


def close(view):
    subprocess.run(["kite-wf", "call", "window-rules/close-view", json.dumps({"id": view["id"]})], stdout=subprocess.DEVNULL)


def pages():
    """What the site's page said of itself, each time it was opened."""
    try:
        lines = open(FOLDER + "/log").read().split("\n")
    except OSError:
        return []
    return [json.loads(line.split(" page=", 1)[1]) for line in lines if " page=" in line]


def log():
    try:
        return open(FOLDER + "/log").read()
    except OSError:
        return ""


def notes():
    try:
        return json.load(open(os.path.expanduser("~/.local/state/kite/notification-list.json")))["notes"]
    except (OSError, ValueError, KeyError):
        return []


def write(words):
    with open(FOLDER + "/say.tmp", "w") as f:
        f.write(words)
    os.rename(FOLDER + "/say.tmp", FOLDER + "/say")


def app(ident, path="/", **more):
    """One of which it has been said that it may send messages."""
    one = store.tidy(dict({"name": "App " + ident, "url": "http://localhost:%d%s" % (PORT, path), "created": 1}, **more))
    return store.save(dict(one, id=ident, allowed=more.get("allowed", store.where(one))))


def run(*argv):
    return subprocess.Popen([PROGRAM] + list(argv), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def main(profile="default"):
    """The pid of the Brave of a profile, or None."""
    return next((pid for pid, first in brave.processes(profile).items() if first), None)


def allow(folder, name):
    """What a person does once, in Brave: the test's site may send messages."""
    path = os.path.join(folder, name, "Preferences")
    have = store.read_json(path)
    have.setdefault("profile", {}).setdefault("content_settings", {}).setdefault("exceptions", {})["notifications"] = {
        "http://localhost:%d,*" % PORT: {"setting": 1}}
    have.setdefault("brave", {})["enable_window_closing_confirm"] = False      # ("Close all tabs?", which has nothing to do with this)
    store.write(path, json.dumps(have))


def told(words):
    return next((n for n in notes() if n["summary"] == words), None)


def keys(*names):
    for state in (True, False):
        for name in names if state else reversed(names):
            subprocess.run(["kite-wf", "call", "stipc/feed_key", json.dumps({"key": name, "state": state})], stdout=subprocess.DEVNULL)


os.makedirs(FOLDER, exist_ok=True)
SITE = [sys.executable, "-B", "/tests/shell/webapps_site.py", str(PORT), FOLDER]
site = subprocess.Popen(SITE)
subprocess.run("printf pw | gnome-keyring-daemon --replace --unlock --components=secrets", shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1)
allow(brave.home(), "Default")
work = store.new_profile("Work")["id"]           # (nothing is allowed there by hand: KiteOS does it)


def typing(text):
    names = {":": ("KEY_LEFTSHIFT", "KEY_SEMICOLON"), "/": ("KEY_SLASH",), " ": ("KEY_SPACE",), "\n": ("KEY_ENTER",)}
    for c in text:
        keys(*names.get(c, ("KEY_" + c.upper(),)))
        time.sleep(0.02)


def to_front(view):
    subprocess.run(["kite-wf", "call", "window-rules/focus-view", json.dumps({"id": view["id"]})], stdout=subprocess.DEVNULL)
    time.sleep(0.5)


def press(view, x, y):
    g = view["geometry"]
    for call, more in (("move_cursor", {"x": float(g["x"] + x), "y": float(g["y"] + y)}), ("feed_button", {"combo": "BTN_LEFT", "mode": "full"})):
        subprocess.run(["kite-wf", "call", "stipc/" + call, json.dumps(more)], stdout=subprocess.DEVNULL)
        time.sleep(0.2)


def ordinary():
    return next((v for v in windows() if v["app-id"] == "brave-browser"), None)


def end_theirs():
    """All windows of the Brave that stands for the person's, and it."""
    for view in windows():
        if view["app-id"] == "brave-browser":
            close(view)
    if not until(lambda: main() is None, 8):
        os.kill(main(), signal.SIGTERM)
        until(lambda: main() is None, 8)


def brave_itself(path):
    subprocess.Popen(["brave-browser-stable", "http://localhost:%d%s" % (PORT, path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return until(ordinary, 40)


try:
    print("== windows")
    app("chat1", profile="default")
    app("room1", path="/room/7", profile="default")
    app("chat2", profile=work, allowed="")
    started = time.monotonic()
    run("open", "chat1")
    view = until(lambda: window_of("chat1"), 40)
    say(view and view["app-id"] == store.window_class(store.load("chat1")), "a window, with the app id we count on (%.1f s)" % (time.monotonic() - started))
    say([v for v in windows() if v["app-id"] == "brave-browser"] == [], "no window of Brave's own beside it")
    started = time.monotonic()
    run("open", "room1")
    say(until(lambda: window_of("room1")), "another app in the same profile after %.1f s" % (time.monotonic() - started))
    run("open", "chat2")
    say(until(lambda: window_of("chat2"), 40), "the same address in another profile is told apart")
    say(window_of("chat1")["pid"] == window_of("room1")["pid"] != window_of("chat2")["pid"], "one process for each profile")
    until(lambda: len(pages()) >= 2, 60)
    seen = pages()[0]
    say(seen["perm"] == "granted" and seen["vis"] == "visible", "the page is a page like any other")
    say(store.may_send(store.load("chat2")) and all(p["perm"] == "granted" for p in pages()), "in a further profile the site may send without being asked")
    subprocess.run([PROGRAM, "stop", "chat2"])
    subprocess.run([PROGRAM, "stop", "room1"])  # (two apps of one address in one Brave: nobody could tell whose it is)
    write("From a window")
    note = until(lambda: told("From a window"))
    say(note and note["app_name"] == "App chat1" and note["desktop_entry"] == "kite-webapp-chat1" and note["body"] == "through the worker",
        "a window's message has the app's name: %r" % ({k: note[k] for k in ("app_name", "body")} if note else None))
    run("open", "chat1").wait(10)
    say(len([v for v in windows() if v["app-id"] == view["app-id"]]) == 1, "opened again it comes to the front, no second one")
    app("lead1", path="/lead-on", profile="default")
    run("open", "lead1")
    say(until(lambda: (window_of("lead1") or {}).get("title") == "Sign in"), "a site that leads on to another host keeps its window")
    subprocess.run([PROGRAM, "stop", "lead1"])

    # Back and Reload at the left of the title bar (the compositor's kite-decor)
    def click(x, y):
        g = window_of("backs1")["geometry"]
        for call, more in (("move_cursor", {"x": g["x"] + x, "y": g["y"] + y}),
                           ("feed_button", {"combo": "BTN_LEFT", "mode": "full"})):
            subprocess.run(["kite-wf", "call", "stipc/" + call, json.dumps(more)], stdout=subprocess.DEVNULL)
            time.sleep(0.2)
    app("backs1", path="/backs", profile="default")
    run("open", "backs1")
    say(until(lambda: window_of("backs1") and "shownone=" in log(), 25), "a page")
    time.sleep(2)                               # (Brave takes no click in a window's first moments)
    click(300.0, 300.0)
    say(until(lambda: "showntwo=" in log()), "a click leads on")
    count = log().count("showntwo=")
    click(46 + 23.0, 15.0)
    say(until(lambda: log().count("showntwo=") > count), "Reload on the title bar loads the page anew")
    count = log().count("shownone=")
    click(23.0, 15.0)
    say(until(lambda: log().count("shownone=") > count), "Back on the title bar goes to the page before")
    run("stop", "backs1").wait(10)

    print("== the browser's own window, a crash, an end")
    before = main()
    subprocess.Popen(["brave-browser-stable", "http://localhost:%d/latin" % PORT], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    theirs = until(lambda: next((v for v in windows() if v["app-id"] == "brave-browser"), None))
    say(theirs and main() == before, "Brave's own window is one more of the same process")
    write("With Brave open")
    note = until(lambda: told("With Brave open"))
    say(note and note["app_name"] == "App chat1" and note["body"] == "through the worker", "an app's message has its name with Brave open, too")
    store.change("chat1", notifications=False)
    write("Silent, with Brave open")
    note = until(lambda: told("Silent, with Brave open"))
    say(note and note["app_name"] == "Brave", "a silent app's may be a tab's: shown, as Brave's")
    time.sleep(2)
    close(theirs)
    say(until(lambda: not any(v["app-id"] == "brave-browser" for v in windows())) and window_of("chat1") and main() == before, "closing it closes no app")
    write("Silent and sure")
    until(lambda: told("Silent and sure"), 4)
    say(not told("Silent and sure"), "and without a window of Brave's it is silent")
    store.change("chat1", notifications=True)
    place = {"x": 200, "y": 60, "width": 700, "height": 500}
    subprocess.run(["kite-wf", "call", "window-rules/configure-view", json.dumps({"id": window_of("chat1")["id"], "geometry": place})], stdout=subprocess.DEVNULL)
    time.sleep(1)
    place = window_of("chat1")["geometry"]
    for turn in (1, 2, 3):
        os.kill(main(), signal.SIGKILL)
        until(lambda: not window_of("chat1"), 5)
        started = time.monotonic()
        back = until(lambda: window_of("chat1"), 20 if turn < 3 else 12)
        if turn == 1:
            time.sleep(2)
            say(back and window_of("chat1")["geometry"] == place, "killed, it is back at its place after %.1f s: %s, was %s" % (
                time.monotonic() - started - 2, window_of("chat1") and window_of("chat1")["geometry"], place))
            say(told("Brave stopped and was started again"), "and that is said")
        elif turn == 3:
            say(not back and told("Brave keeps stopping"), "the third time in ten minutes it stays closed, and that is said")
    run("open", "chat1")
    view = until(lambda: window_of("chat1"), 40)
    time.sleep(2)
    subprocess.Popen(["brave-browser-stable"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    until(lambda: any(v["app-id"] == "brave-browser" for v in windows()))
    time.sleep(3)
    keys("KEY_LEFTALT", "KEY_F")
    time.sleep(1)
    keys("KEY_X")
    say(until(lambda: main() is None, 10), "Brave's menu, Exit")
    say(brave.ended_in_order("default", view["pid"]), "it leaves no lock behind, by which a crash is known")
    say(not until(lambda: window_of("chat1"), 8), "and the windows do not jump up again")

    print("== a check")

    def checked(ident, path, folder="default", **more):
        """One check of that page from its start to its end: (its state, what it sent)."""
        app(ident, path, profile=folder, **more)
        before = {n["id"] for n in notes()}
        subprocess.run([PROGRAM, "check", ident, "--now"], timeout=240, stdout=subprocess.DEVNULL)
        time.sleep(1)
        return store.state(ident), [n["summary"] for n in notes() if n["id"] not in before]
    before = len(pages())
    check = run("check", "chat1", "--now")
    page = until(lambda: len(pages()) > before and pages()[-1], 40)
    say(is_away("chat1") and not window_of("chat1") and [v for v in windows() if not v.get("away")] == [], "its window is away, and nothing can be seen")
    say(page and page["agent"] == seen["agent"] and page["seen"].startswith("x") and page["cookie"] and not page["focus"], "the page has what the window stored (it believes to be %s)" % (
        page and page["vis"]))
    write("From a check")
    note = until(lambda: told("From a check"))
    say(note and note["app_name"] == "App chat1", "a message during it")
    code = check.wait(120)
    state = store.state("chat1")
    say(code == 0 and state["result"] == "ok" and state["messages"] >= 1 and 38 < state["took"] < 100, "it ends by itself (%s s, %d messages)" % (
        state["took"], state["messages"]))
    say(until(lambda: main() is None, 10), "and Brave, which had not been running, with it")
    say(told("From a check"), "the message is still in the list")
    subprocess.Popen(["brave-browser-stable", "http://localhost:%d/latin" % PORT], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    until(lambda: any(v["app-id"] == "brave-browser" for v in windows()), 40)
    time.sleep(3)
    before = main()
    state, sent = checked("count1", "/count")
    say(sent == ["3 unread"] and state["took"] < 60 and main() == before, "in a Brave that runs already: a bare number is told (%s s)" % state["took"])
    state, sent = checked("sock1", "/socket-page")
    say(sent == ["Over the socket"], "a message after 26 s over a socket comes (%s s)" % state["took"])
    state, sent = checked("half1", "/half")
    say(sorted(sent) == ["Half", "Second"], "half an emoji in a message costs neither it nor the next: %s" % sent)
    state, sent = checked("busy1", "/never", close_after=60)
    say(58 < state["took"] < 70, "a page that never rests is closed after the person's time (%s s, %s)" % (state["took"], state["result"]))
    state, sent = checked("short1", "/inside", close_after=15)
    say(14 < state["took"] < 22, "the shortest time (%s s)" % state["took"])
    state, _sent = checked("name1", "/login")
    say(state["result"] == "signed-out", "a page that asks for a sign-in")
    app("gone1", profile="default", close_after=15)
    store.change("gone1", url="http://localhost:9/gone")
    subprocess.run([PROGRAM, "check", "gone1", "--now"], timeout=60)
    say(store.state("gone1")["result"] == "unreachable", "one that is not there: said so")
    state, _sent = checked("title1", "/untitled", close_after=15)
    say(state["result"] == "ok", "a page without a title is not taken for one that is not there")

    print("== a question that nobody sees")
    app("asks1", "/ask", profile="default", close_after=60, sooner=False)
    started = time.monotonic()
    subprocess.run([PROGRAM, "check", "asks1", "--now"], timeout=90, stdout=subprocess.DEVNULL)
    say(store.state("asks1")["result"] == "asks" and time.monotonic() - started < 25, "a check ends when its page asks for a permission (%.0f s)" % (
        time.monotonic() - started))
    say(until(lambda: told("App asks1 asks for a permission"), 5), "it is told")
    said = subprocess.run([PROGRAM, "check", "asks1", "--now"], stderr=subprocess.PIPE, text=True, timeout=30)
    say(said.returncode == 3 and "question" in said.stderr, "and not looked at again before somebody has opened it")
    run("open", "asks1")
    until(lambda: window_of("asks1"))
    say(until(lambda: store.state("asks1")["asks"] == 0, 8), "opened: that is over")
    subprocess.run([PROGRAM, "stop", "asks1"])
    app("alert1", "/alert", profile="default", close_after=60, sooner=False)
    subprocess.run([PROGRAM, "check", "alert1", "--now"], timeout=90, stdout=subprocess.DEVNULL)
    say(store.state("alert1")["result"] == "asks" and window_of("alert1") is None and not is_away("alert1"), "an alert too, and nothing came up on the screen")

    print("== a site that takes liberties")
    time.sleep(4)                               # (the app before it, of the same address, has gone for good)
    before = {d: sorted(os.listdir(os.path.expanduser("~/" + d))) for d in ("Desktop", "") if os.path.isdir(os.path.expanduser("~/" + d))}
    count, count_notes, front = len(windows()), len(notes()), [v["id"] for v in windows() if v.get("activated")]
    check = run("check", "bad01", "--now") if app("bad01", "/naughty", profile="default", close_after=30, sooner=False) else None
    seen_any = []
    until(lambda: seen_any.extend(v["app-id"] for v in windows() if not v.get("away") and v["app-id"] != "brave-browser") or check.poll() is not None, 60)
    say(seen_any == [], "no window of it comes up: %s" % sorted(set(seen_any)))
    say(len(windows()) == count and [v["id"] for v in windows() if v.get("activated")] == front, "nor stays, and nothing took the focus")
    say(all(sorted(os.listdir(os.path.expanduser("~/" + d))) == was for d, was in before.items()), "it saved nothing on the desktop or in the home")
    spam = [n["app_name"] for n in notes()[:120] if n["summary"].startswith("Spam")]
    say(len(notes()) - count_notes >= 100 and spam[0] == "App bad01" and set(spam) <= {"App bad01", "Brave"},
        "its messages have its name (%d of %d: what it said before its window was there is Brave's), and none is kept back "
        "while a window of Brave's own is open" % (spam.count("App bad01"), len(spam)))
    say(store.state("bad01")["result"] == "asks", "it asked something, and that ended it")
    close(next(v for v in windows() if v["app-id"] == "brave-browser"))
    say(until(lambda: main() is None, 10), "Brave ends with its last window")

    print("== connected")
    app("chat1", background="always", profile=work)            # the shell sees the file and connects by itself
    say(until(lambda: is_away("chat1") and store.state("chat1")["running"] == "stay", 60), "the shell opens it, away")
    until(lambda: len(pages()) and False, 3)
    write("While connected")
    started = time.monotonic()
    say(until(lambda: told("While connected"), 8), "a message after %.1f s" % (time.monotonic() - started))
    number, before = is_away("chat1")["id"], main(work)
    started = time.monotonic()
    run("open", "chat1")
    say(until(lambda: window_of("chat1")) and window_of("chat1")["id"] == number, "the same window, after %.2f s" % (time.monotonic() - started))
    time.sleep(2)
    close(window_of("chat1"))
    say(until(lambda: is_away("chat1")) and main(work) == before, "closed, it goes on")
    first = is_away("chat1")["id"]
    time.sleep(9)
    pages_of = brave.renderers(work)
    page = max(pages_of, key=pages_of.get)
    os.kill(page, signal.SIGKILL)               # what goes first when memory runs short
    started = time.monotonic()
    say(until(lambda: (is_away("chat1") or {"id": first})["id"] != first, 30),
        "the process of its page killed: the window is made anew (%.1f s)" % (time.monotonic() - started))
    write("After that")
    say(until(lambda: told("After that"), 15), "and messages come again")
    before = main(work)
    os.kill(before, signal.SIGKILL)
    started = time.monotonic()
    say(until(lambda: is_away("chat1") and main(work) != before, 40), "after a crash it is back, away (%.1f s)" % (time.monotonic() - started))
    app("chat1", background="off", profile=work)
    say(until(lambda: not is_away("chat1") and main(work) is None, 15), "switched off, it closes, and Brave with it")
    app("blink1", "/blink", background="always", profile="default")
    app("renew1", "/renew", background="always", profile=work)
    store.note("renew1", proved=True)
    before = {n["id"] for n in notes()}

    def from_(ident):
        return [n["summary"] for n in reversed(notes()) if n["id"] not in before and n["desktop_entry"] == "kite-webapp-" + ident]
    say(until(lambda: from_("blink1") == ["3 unread"], 60), "a number that a script puts into the title")
    say(until(lambda: from_("renew1") == ["App renew1 wants you to sign in again"], 60), "a lost sign-in is told")
    more = until(lambda: from_("blink1") != ["3 unread"], 60)
    time.sleep(15)
    say(more and from_("blink1")[-1:] == ["4 unread"] and len(from_("blink1")) <= 2 and len(from_("renew1")) == 1,
        "a title that blinks counts once, a sign-in that renews itself too: %s %s" % (from_("blink1"), from_("renew1")))
    os.kill(main(work), signal.SIGKILL)
    before = main()
    say(until(lambda: told("The profile “Work” stopped and was started again"), 30) and main() == before, "a crash of one profile does not touch the other")
    for ident in ("blink1", "renew1"):
        store.remove(ident)
    say(until(lambda: main() is None and main(work) is None, 15), "removed, their windows go")

    print("== a permission")
    app("perm1", "/permission", profile="default", allowed="")
    run("open", "perm1")
    view = until(lambda: window_of("perm1"), 40)
    until(lambda: "asked=" in log(), 20)
    time.sleep(3)
    press(view, 298, 164)                       # "Remember my decision", its list: forever is the last of four
    time.sleep(0.5)
    press(view, 298, 291)
    time.sleep(0.5)
    press(view, 347, 214)                       # Allow
    say(until(lambda: "answer=granted" in log(), 5), "Brave's question has its places where the page's words say")
    subprocess.run([PROGRAM, "stop", "perm1"])
    until(lambda: main() is None, 10)
    time.sleep(35)
    count = log().count("before=granted")
    store.change("perm1", allowed="default/Default", close_after=15)
    subprocess.run([PROGRAM, "check", "perm1", "--now"], timeout=60)
    say(log().count("before=granted") == count + 1 and store.state("perm1")["result"] != "asks", "forever: half a minute after its window has gone it still may")

    print("== a Brave that stands still")
    theirs = brave_itself("/latin")
    time.sleep(3)
    before = main()
    os.kill(before, signal.SIGSTOP)             # (one that the compositor has not noticed yet stands still like this one)
    real, away.answers = away.answers, lambda _pid: True
    app("late1", "/inside", profile="default", close_after=15)
    started = time.monotonic()
    try:
        away.start(store.load("late1"))
        gave_up = False
    except away.Gone:
        gave_up = True
    away.answers = real
    say(gave_up and 9 < time.monotonic() - started < 14, "a start that nobody answers is ended after %.0f s" % (time.monotonic() - started))
    time.sleep(14)
    say(os.path.exists("/proc/%d" % before) and main() == before, "and the person's Brave is there after Chromium's 20 s")
    started = time.monotonic()
    code = subprocess.run([PROGRAM, "check", "late1", "--now"], timeout=60, stderr=subprocess.DEVNULL).returncode
    say(code == 4 and time.monotonic() - started < 5, "one that is seen to stand still is not asked at all")
    os.kill(before, signal.SIGCONT)
    say(until(lambda: any(v["id"] == theirs["id"] for v in windows())) and main() == before, "it goes on with its window")
    time.sleep(8)
    for view in windows():
        if view["app-id"].startswith("brave-localhost"):
            close(view)

    print("== opened after a check that gave up")
    if not ordinary():
        brave_itself("/latin")
        time.sleep(3)
    app("late1", "/inside", profile="default", close_after=15)
    pid = main()
    code = subprocess.run([sys.executable, "-B", "-c", "import sys; sys.path[:0]=%r; from kitewebapps import away, store; away.COMES = 1; "
                           "away.start = lambda _app: type('P', (), {'poll': lambda _s: None})(); print(away.check(store.load('late1')))" % (sys.path[:2],)], stdout=subprocess.PIPE, text=True, timeout=60).stdout.split()[-1]
    time.sleep(3)
    started = time.monotonic()
    run("open", "late1")
    say(code == "broken" and until(lambda: window_of("late1"), 8) and main() == pid, "the first click opens it (%s, then %.1f s)" % (code, time.monotonic() - started))
    subprocess.run([PROGRAM, "stop", "late1"])

    print("== Relaunch")
    if not ordinary():
        brave_itself("/latin")
        time.sleep(3)
    app("keep1", "/room/9", background="always", profile="default")
    say(until(lambda: is_away("keep1"), 60), "connected")
    time.sleep(3)
    seen_any = []
    for turn in range(2):
        before = main()
        to_front(ordinary())
        for _question in range(3):              # (what it asks after the crashes before, one after the other)
            keys("KEY_ESC")
            time.sleep(0.5)
        keys("KEY_LEFTCTRL", "KEY_L")
        time.sleep(0.4)
        typing("brave://restart\n")
        until(lambda: main() not in (None, before), 25)
        until(lambda: window_of("keep1") or is_away("keep1"), 25)
        time.sleep(4)
        seen_any.append((main() != before, bool(is_away("keep1")), bool(window_of("keep1"))))
        until(ordinary, 10)
        time.sleep(4)
    say(seen_any == [(True, True, False)] * 2, "started again by itself, twice, the connected app is away each time: %s" % seen_any)
    store.remove("keep1")
    until(lambda: not is_away("keep1"), 10)
    end_theirs()

    print("== pop-outs after a crash")
    crash = store.new_profile("Crash")["id"]
    app("pop01", "/pop", profile=crash)
    run("open", "pop01")
    until(lambda: window_of("pop01"), 40)
    time.sleep(3)
    os.kill(main(crash), signal.SIGSEGV)
    until(lambda: not window_of("pop01"), 5)
    until(lambda: window_of("pop01"), 30)
    time.sleep(2)
    subprocess.run([PROGRAM, "brave", crash, "http://localhost:%d/latin" % PORT])
    until(ordinary, 20)
    time.sleep(8)
    stay = []
    for turn in range(2):
        own = min((v for v in windows() if "__pop-" in v["app-id"]), key=lambda v: v["id"])
        to_front(own)
        had = {v["id"] for v in windows()}
        press(own, 200, 300)
        new = until(lambda: next((v for v in windows() if v["id"] not in had), None), 8)
        time.sleep(6)
        stay.append(bool(new) and any(v["id"] == new["id"] for v in windows()))
    say(stay == [True, True], "a page's own windows stay, the first after a crash too: %s" % stay)
    for view in windows():
        if "__pop-" in view["app-id"] or view["app-id"] == "brave-browser":
            close(view)
    until(lambda: main(crash) is None, 15)

    print("== typed in, and Battery saver begins")
    app("draft1", "/draft", background="always", saver="off", profile="default")
    app("idle1", "/inside", background="always", saver="off", profile="default")
    say(until(lambda: is_away("draft1") and is_away("idle1"), 90), "two are connected")
    run("open", "draft1").wait(10)
    view = until(lambda: window_of("draft1"))
    time.sleep(2)
    press(view, 200, 200)
    typing("hello")
    time.sleep(1)
    close(view)
    until(lambda: is_away("draft1"))
    with open("/run/kite/power", "w") as f:
        f.write("saving\n")
    say(until(lambda: not is_away("idle1"), 15), "the one that nobody has used is closed")
    time.sleep(6)
    say(is_away("draft1") and not window_of("draft1") and store.state("draft1")["kept"], "the one with something typed in it stays, and does not come up")
    with open("/run/kite/power", "w") as f:
        f.write("ac\n")
    say(until(lambda: is_away("idle1") and not store.state("draft1")["kept"], 30), "and afterwards both are there")
    store.change("draft1", background="off")
    say(until(lambda: window_of("draft1"), 15), "switched off by the person, it comes up with its question")
    store.remove("idle1")
    keys("KEY_ENTER")
    time.sleep(1)
    if main():
        os.kill(main(), signal.SIGTERM)
    until(lambda: main() is None, 10)

    print("== somebody else in Brave")
    subprocess.Popen(["brave-browser-stable", "--profile-directory=Profile 1", "--no-first-run", "http://localhost:%d/latin" % PORT],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    until(lambda: any(v["app-id"] == "brave-browser" for v in windows()), 40)
    say(until(lambda: brave.person_in_use() == "Profile 1", 40), "another person of the same Brave is in use")
    app("other1", "/inside", profile="default", close_after=15)
    said = subprocess.run([PROGRAM, "check", "other1", "--now"], stderr=subprocess.PIPE, text=True, timeout=60)
    say(said.returncode == 3 and "another of its people" in said.stderr and brave.person_in_use() == "Profile 1", "no check makes the first one the one in use")
    for view in windows():
        if view["app-id"] == "brave-browser":
            close(view)
    until(lambda: main() is None, 15)

    print("== what 2026.12.24 made")
    old = os.path.join(store.data_dir("old01"), "profile")
    allow(old, "kite-webapp-old01")
    first = subprocess.Popen(["brave-browser-stable", "--user-data-dir=" + old, "--profile-directory=kite-webapp-old01", "--no-first-run",
                              "--app=http://localhost:%d/" % PORT], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    count = len(pages())
    until(lambda: len(pages()) > count, 40)
    time.sleep(2)
    close(next(v for v in windows() if v["app-id"].endswith("-kite-webapp-old01")))
    first.wait(20)
    store.write(os.path.join(store.config_dir(), "old01.json"), json.dumps({"name": "Old", "url": "http://localhost:%d/" % PORT, "created": 1, "longest": 3}))
    count = len(pages())
    run("open", "old01")
    say(until(lambda: window_of("old01"), 40) and until(lambda: len(pages()) > count) and pages()[-1]["cookie"].startswith("c"), "it opens with what the site had stored")
    say([p["name"] for p in store.profiles()] == ["Crash", "Old", "Work"], "in a profile with its name")
    subprocess.run([PROGRAM, "stop", "old01"])

    print("== the keyring")
    until(lambda: main() is None, 10)
    subprocess.run(["busctl", "--user", "call", "org.freedesktop.secrets", "/org/freedesktop/secrets", "org.freedesktop.Secret.Service", "Lock", "ao", "1",
                    "/org/freedesktop/secrets/collection/login"], stdout=subprocess.DEVNULL)
    said = subprocess.run([PROGRAM, "check", "chat1", "--now"], stderr=subprocess.PIPE, text=True, timeout=30)
    time.sleep(2)
    say(said.returncode == 3 and "passwords" in said.stderr and not any("gcr" in v["app-id"] for v in windows()), "locked: no check and no question")
except (away.Gone, OSError, TypeError) as e:
    say(False, "%s: %s" % (type(e).__name__, e))
finally:
    for ident in store.ids():
        subprocess.run([PROGRAM, "stop", ident])
    site.terminate()
print("%d failed" % len(failed) if failed else "all of it")
sys.exit(bool(failed))
