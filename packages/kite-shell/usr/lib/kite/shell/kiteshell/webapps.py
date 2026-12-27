"""Web apps in the background: when each is looked at, which stay connected,
and what happens when their browser goes. Part of kite-shell; the settings are
made in the window Web Apps (/usr/lib/kite/webapps, docs/WEBAPPS.md).

An app is looked at in its own window, which the compositor keeps off every
screen (kite-away): `kite-webapp check ID` opens it for a while, `kite-webapp
stay ID` opens it for good. The compositor tells which windows come, go and are
away; nothing is asked at intervals.

One waker for all apps: a single shared check-in (checkin.py) for the next
moment, when whatever is due is looked at, one after the other, never two at
once. After a round nothing runs for at least as long as it took, on battery
three times as long. A check that was cut off (memory ran short) is made again,
once. Nothing while offline, behind a network's sign-in page, on a connection
paid by use (unless the app may), in Battery saver for apps that shall not, or
while the app's window is open; after waking up and coming online soon, once.
It never wakes a sleeping computer and never keeps one awake.

An app whose page asks something unseen (a permission, a dialog) is left alone
until a person has opened it; its icon on the taskbar asks for attention. When
only the process of its page has gone, the window is made anew.

A browser that crashed comes back with the windows of the apps it had, at most
twice in ten minutes; after one that was ended only the connected apps do, away.

Costs: without a web app one file monitor; with one, two quiet connections to
the compositor; the titles of windows are listened to while an app is connected.

Also here, for the taskbar, Start, Task Manager and the notifications: whose
window or message is this (of_window, of_message).
"""
import os
import re
import sys
import time

LIB = os.environ.get("KITE_WEBAPPS_LIB") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))), "webapps")
SOON = 12                       # s after coming online or waking up
BETWEEN = 4                     # s between two connections that begin
SIGNED_IN = 25                  # s after the sign-in before the first: the desktop comes first
BACK_OFF = (10, 60, 600, 1800)  # s before a connection that broke is tried again
ENDED = 1800                    # s: a person ended it: not back at once
LOST = 2                        # s after its window has gone: has the whole browser?
CRASH, EXIT = 2, 20             # s before what was there comes back: after a crash; the connected ones, after an end in order
FRESH = 60                      # s: a browser whose program is younger is just being updated
SETTLE = 5                      # s after a title has changed: some blink
OUT = 15                        # s a page has to want a sign-in before it is said
NEWCOMER = 30                   # s
SAID = 15                       # s: a message that came so shortly before says what the number in the title says
NEW = 1                         # s: a window that is put away so soon was opened that way, not closed by a person
ASKED = 3                       # s after somebody has clicked a message of the browser: its window may ask to be seen
PAGE = 3, 8                     # s after a window has come: which process has its page is seen by what has worked since
ANSWER = 3                      # s after a window was closed: is it still there, it asks whether to leave the page
STRAY = 6                       # s: a window that is away for nobody (a check that was killed, a window that came late)
CRASHED = 600                   # s after a crash in which somebody may press "Restore"
AGAIN = 60                      # s after a browser has gone: windows that a new one opens by itself are the old ones
TOGETHER = 3                    # s: "Restore" opens the windows of all apps at once
CLICK = 1200                    # ms the browser gets to do something with a click on a message
STEADY = 600                    # s: one that stood so long had not broken at once
LATE = 180                      # s: a check that is so late means the computer slept
JUST = 2                        # s: a connection that is only starting has no ears yet, and sees for itself how it is
UNLOCKED = 3                    # s after the keyring was opened

def log(text):
    print("kiteshell.webapps: %s" % text, flush=True)


def engine():
    """The modules of /usr/lib/kite/webapps this needs (they need no GTK)."""
    if LIB not in sys.path:
        sys.path.append(LIB)
    from kitewebapps import rules, store
    return rules, store


def is_any():
    """Is there a web app at all? One folder is read."""
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    try:
        return any(n.endswith(".json") for n in os.listdir(os.path.join(base, "kite", "webapps")))
    except OSError:
        return False


_index = (None, [])


def known():
    """store.index() of all apps, read again when a record has changed (one look at a folder)."""
    global _index
    store = engine()[1]
    try:
        stamp = os.stat(store.config_dir()).st_mtime_ns
    except OSError:
        return []
    if _index[0] != (store.config_dir(), stamp):
        found = store.index(store.every_app())
        # (a folder's time goes in steps of some milliseconds: another change may follow within the same one)
        _index = (store.config_dir(), stamp) if time.time_ns() - stamp > 50_000_000 else None, found
    return _index[1]


def of_window(app_id):
    """The desktop id ("kite-webapp-ID") of a web app's window by the window's app id, or None."""
    if not app_id or "__" not in app_id:
        return None
    app = engine()[1].find(app_id, known())
    return "kite-webapp-" + app["id"] if app else None


def _host(address):
    """A site's address as a browser writes it, as a URL has it: "http://müller.example/" -> "xn--mller-kva.example"."""
    address = re.sub(r"^https?://", "", address.strip().lower()).rstrip("/")
    try:
        return address if address.isascii() else address.encode("idna").decode()
    except UnicodeError:
        return address


def fitting(apps, titles, words):
    """The one of APPS, all of one site, that a message with these WORDS is from: a word of its address or of its window's
    title (TITLES: id -> title) that the others do not have is in it ("mail", "calendar"). None when that says nothing."""
    from urllib.parse import unquote, urlsplit

    def marks(app):
        return set(re.findall(r"[^\W\d_]{4,}", (unquote(urlsplit(app["url"]).path) + " " + titles.get(app["id"], "")).casefold()))
    mine, said = {a["id"]: marks(a) for a in apps}, set(re.findall(r"[^\W\d_]{4,}", words.casefold()))
    fit = [a for a in apps if said & mine[a["id"]].difference(*[mine[o["id"]] for o in apps if o is not a])]
    return fit[0] if len(fit) == 1 else None


def senders(windows, address, words=""):
    """Whose message is it, for the site ADDRESS, from a browser with these WINDOWS [(app id, title)]? (the app or None, is
    it SURE, all it may be from). A tab of an ordinary window at the same address looks the same from outside, and so does
    a second app of the site: then the app is likely, not sure, and nothing may be kept from the person for it."""
    find, host = engine()[1].find, _host(address)
    if not host:
        return None, False, []                  # (the browser's own: a download is ready)
    apps, titles, ordinary = {}, {}, False
    for app_id, title in windows:
        app = find(app_id, known())
        if app is None:
            ordinary = True
        else:
            apps[app["id"]], titles[app["id"]] = app, title
    same = [a for a in apps.values() if a["url"].split("/")[2].lower() == host]
    if len(same) > 1:
        return fitting(same, titles, words), False, same
    if same:
        return same[0], not ordinary, same
    if len(apps) == 1 and not ordinary:         # where its page was led on to
        return next(iter(apps.values())), True, []
    return None, False, []


def of_message(pid, address, words=""):
    """What a message of the browser PID for the site ADDRESS is shown as: (the app, is it surely its, the name it has when
    it may be from several), or None: it stays the browser's."""
    if not is_any() or _part is None or _part.keeper is None:
        return None
    there = _part.keeper.world.windows_of(pid)
    app, sure, same = senders(there, address, words)
    for gone in _part.keeper.just_gone(pid) if not same else ():
        found = senders([gone], address)
        if found[2]:                            # its last ones are still on their way
            app, sure, same = found[0], senders(there + [gone], address)[1], found[2]
            break
    if not sure:
        for other in same:                      # (a check that is made just now hears that there was one)
            _part.keeper.count(other["id"])
    if app is None and same:
        return min(same, key=lambda a: a["id"]), False, _host(address)
    return (app, sure, app["name"]) if app else None


def asking():
    """The desktop ids of the apps whose page has a question (kiteshell/taskbar.py)."""
    return {"kite-webapp-" + i + ".desktop" for i in _part.keeper.asking} if _part is not None and _part.keeper is not None else set()


on_asking = []                  # called when that has changed


def browser_clicked():
    """A message of a browser that is no app's was clicked: its page may ask for its window now."""
    if _part is not None and _part.keeper is not None:
        _part.keeper.browser_clicked()


def heard(app, words):
    """A message that is surely APP's has come (kiteshell/notify.py): "show", "quiet" (to the list only) or "drop"."""
    return _part.keeper.heard(app["id"], words) if _part is not None and _part.keeper is not None else "show"


def clicked(ident):
    """A message of the app was clicked and its browser told. False when there is no such app."""
    keeper = _part.keeper if _part is not None else None
    if keeper is None or ident not in keeper.every:
        return False
    keeper.clicked(ident)
    return True


class Real:
    """What Keeper asks of the world; the tests have their own."""

    def __init__(self, status=None):
        from . import checkin
        self.status, self.scheduler = status, checkin.default()
        self.keeper, self.watches, self.titles = None, [], None

    def now(self):
        """The time of day: only to know how old something is that was written down."""
        return time.time()

    def steady(self):
        """Seconds that nobody can set, and that go on while the computer sleeps."""
        return time.clock_gettime(time.CLOCK_BOOTTIME)

    def soon_after(self, seconds, window, callback):
        return self.scheduler.after(seconds, window, callback, name="web apps")

    def cancel(self, job):
        self.scheduler.cancel(job)

    def after(self, seconds, callback):
        from gi.repository import GLib
        return GLib.timeout_add_seconds(max(1, int(seconds)), lambda: (callback(), False)[1])

    def forget(self, timer):
        from gi.repository import GLib
        GLib.source_remove(timer)

    def start(self, argv, done):
        """Run ARGV; DONE(exit status, negative for a signal). Its pid, or 0."""
        from gi.repository import GLib
        try:
            pid = GLib.spawn_async(argv, flags=GLib.SpawnFlags.DO_NOT_REAP_CHILD)[0]
        except GLib.Error as e:
            log(e.message)
            return 0

        def over(_pid, status):
            try:
                code = os.waitstatus_to_exitcode(status)
            except ValueError:
                code = -1
            GLib.spawn_close_pid(_pid)
            done(code)
        GLib.child_watch_add(GLib.PRIORITY_DEFAULT, pid, over)
        return pid

    def follow(self, pid, done):
        """DONE() when the process PID has ended."""
        from gi.repository import GLib
        try:
            fd = os.pidfd_open(pid)
        except OSError:
            return False

        def gone(*_):
            os.close(fd)
            done()
            return False
        GLib.io_add_watch(fd, GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN, gone)
        return True

    # ---- the compositor
    def watch(self, keeper):
        """KEEPER hears of windows from now on. False when this compositor cannot put any away (after an update)."""
        from . import wf
        self.keeper = keeper
        able = wf.methods() >= {"kite-away/list", "kite-away/watch"}
        self.watches = [wf.Watch(self.event, ["view-app-id-changed", "view-mapped", "view-unmapped"], again=self.look)]
        if able:
            self.watches.append(wf.Watch(self.event, method="kite-away/watch", again=self.look))
        self.able = able
        self.look()
        return able

    def look(self):
        """How it is now: at the start, and after a connection that was cut."""
        from . import wf
        away, keep = [], []
        try:
            if self.able:
                answer = wf.call("kite-away/list")
                away, keep = answer.get("away") or [], answer.get("keep") or []
            views = [v for v in wf.call("window-rules/list-views") if isinstance(v, dict) and v.get("role") == "toplevel" and v.get("mapped", True)]
        except (wf.Error, AttributeError, TypeError) as e:
            log(e)
            return
        there = {v["id"] for v in away}
        self.keeper.seen([self.view(v) for v in views if v["id"] not in there], [self.view(v) for v in away], keep)

    @staticmethod
    def view(v):
        return {"id": v.get("id"), "app_id": v.get("app_id") or v.get("app-id") or "", "title": v.get("title") or "",
                "pid": v.get("pid") or 0, "geometry": v.get("geometry"), "output": v.get("output-id"),
                "tiled": bool(v.get("tiled-edges")) or bool(v.get("fullscreen")), "minimized": bool(v.get("minimized")),
                "asks": bool(v.get("asks") or v.get("popup")), "permission": bool(v.get("popup")) and not v.get("asks")}

    def event(self, event):
        kind, v = event.get("event"), event.get("view") or {}
        if kind == "kite-away/changed":
            self.keeper.changed_away([self.view(a) for a in event.get("away") or []])
        elif v.get("role") == "toplevel" or kind != "view-mapped":
            {"view-app-id-changed": self.keeper.is_being_made, "view-mapped": self.keeper.mapped, "view-unmapped": self.keeper.unmapped,
             "view-title-changed": self.keeper.titled}.get(kind, lambda _v: None)(self.view(v))

    def hear_titles(self, on):
        from . import wf
        if on and self.titles is None:
            self.titles = wf.Watch(self.event, ["view-title-changed"])
        elif not on and self.titles is not None:
            self.titles.close()
            self.titles = None

    def in_front_before(self, number):
        """The app id of the window that had the keyboard before the window NUMBER came, or ""."""
        from . import wf
        try:
            others = [v for v in wf.views() if v["id"] != number]
        except (wf.Error, AttributeError, KeyError, TypeError):
            return ""
        return (others[0].get("app-id") or "") if others else ""

    def order(self, method, **data):
        from . import wf
        if method == "kite-away/close":         # its questions first (kitewebapps/away.py, close_view())
            from gi.repository import GLib
            try:
                children = [v["id"] for v in wf.call("window-rules/list-views") if v.get("parent") == data["view_id"] and v.get("role") == "toplevel"]
            except (wf.Error, AttributeError, TypeError):
                children = []
            for child in children:
                wf.order(method, {"view_id": child})
            if children:
                GLib.timeout_add(500, lambda: wf.order(method, data) and False)
                return
        wf.order(method, data)

    def windows_of(self, pid):
        """[(app id, title)] of all windows of the program PID, away or not, those too that are only being made: a page may
        have something to say before its window has its first picture."""
        from . import wf
        try:
            return [(v.get("app-id") or "", v.get("title") or "") for v in wf.call("window-rules/list-views")
                    if isinstance(v, dict) and v.get("role") == "toplevel" and v.get("pid") == pid]
        except (wf.Error, AttributeError, TypeError):
            return [("", "")]                   # (not known: the message stays the browser's)

    def front(self):
        """What is in front: to see whether anything has happened."""
        from . import wf
        try:
            v = wf.call("window-rules/get-focused-view").get("info") or {}
        except (wf.Error, AttributeError):
            return None
        return v.get("id"), v.get("title"), v.get("app-id")

    def unwatch(self):
        self.hear_titles(False)
        for watch in self.watches:
            watch.close()
        self.watches = []

    # ---- the browser
    def in_order(self, profile, pid):
        from kitewebapps import brave
        return brave.ended_in_order(profile, pid)

    def by_hand(self, pid):
        """Has a person ended it in Task Manager (kite-tasks writes that down)? "again": to clear its data or the like, and
        what was connected may be so again. "" when nobody has."""
        path = os.path.join(engine()[1].run_dir(), "%d.ended" % pid)
        try:
            with open(path) as f:
                words = f.read(20).strip()
            os.unlink(path)
            return words or "ended"
        except OSError:
            return ""

    def renderers(self, profile):
        from kitewebapps import brave
        return brave.renderers(profile)

    def asked_for(self, ident):
        """Has somebody just asked for the window of the app that has come? (kitewebapps/away.py writes it down.)"""
        from kitewebapps import away
        who, since = away.opening(ident)
        if who == "person":
            away.is_opening(ident, "")
        return who == "person" and since < AGAIN

    def checking(self):
        """Is a check being made, by whoever?"""
        import fcntl
        try:
            with open(os.path.join(engine()[1].run_dir(), "checks.lock")) as f:
                fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
            return False
        except BlockingIOError:
            return True
        except OSError:
            return False

    def is_brave(self):
        from kitewebapps import brave
        return brave.prefix() == "brave"

    def several(self):
        from kitewebapps import brave
        return brave.several()

    def in_use(self, app):
        from kitewebapps import brave
        return brave.is_in_use(app)

    def fresh(self):
        """Seconds since the browser's program was written: it is being updated, perhaps. None: there is none."""
        from kitewebapps import brave
        path = brave.find()
        if path is None:
            return None
        real = "/opt/brave.com/brave/brave"
        try:
            return max(0, self.now() - os.stat(real if "brave" in os.path.basename(path) and os.path.exists(real) else os.path.realpath(path)).st_ctime)
        except OSError:
            return None

    def leaving(self):
        """Is the computer being switched off, or the session ending?"""
        from gi.repository import Gio, GLib
        try:
            answer = Gio.bus_get_sync(Gio.BusType.SYSTEM, None).call_sync(
                "org.freedesktop.login1", "/org/freedesktop/login1", "org.freedesktop.DBus.Properties", "Get",
                GLib.Variant("(ss)", ("org.freedesktop.login1.Manager", "PreparingForShutdown")), None, Gio.DBusCallFlags.NO_AUTO_START, 1000, None)
            return bool(answer.unpack()[0])
        except GLib.Error:
            return False

    def tell(self, app, title, body="", replaces=0, done=None):
        """A notification of APP's (None: of Web Apps). DONE(its number)."""
        from kitewebapps import send
        send.notify(app, title, body, replaces=replaces, later=done or (lambda _n: None))

    def network(self):
        """(online, behind a sign-in page, metered), from what the shell knows already."""
        client = getattr(self.status, "client", None)
        if client is None:
            return True, False, False
        engine()
        from kitewebapps import moment
        try:
            return moment.from_properties({"State": int(client.get_state()), "Connectivity": int(client.get_connectivity()),
                                           "Metered": int(client.get_metered())})
        except (AttributeError, TypeError, ValueError):
            return True, False, False

    def saving(self):
        from . import checkin
        return checkin.read_power_state() == "saving"

    def on_battery(self):
        from . import checkin
        return checkin.read_power_state() in ("saving", "balanced")

    def browser(self):
        from kitewebapps import brave
        return brave.find() is not None


class Connection:
    """One app that stays connected: its window is there, away or open."""

    __slots__ = ("starting", "since", "broke", "timer", "record", "known", "ours", "count", "result", "settling", "out", "closed")

    def __init__(self):
        self.starting, self.since, self.broke, self.timer, self.record = 0, 0, 0, 0, None
        self.known = None               # with which settings it was last connected, or was to be
        self.ours = False               # its window goes because we asked it to
        self.count, self.result, self.settling = None, None, 0
        self.closed = -999              # when we closed its window (steady)
        self.out = None                 # since when its page wants a sign-in (steady)


class Keeper:
    def __init__(self, world, early=False):
        """EARLY: the session has just begun."""
        self.world, self.early = world, early
        self.rules, self.store = engine()
        self.every, self.apps = {}, {}  # id -> record: all; those that do something in the background
        self.job = None                 # the next moment
        self.moment = 0
        self.queue, self.running, self.again = [], None, {}
        self.soon = 0                   # the timer of SOON
        self.looked = {}                # id -> (what its state says, when the round of its last check began, steady)
        self.not_before = {}            # id -> until when (steady), and why
        self.round = 0                  # when the round began
        self.began = False
        self.rested = None              # (when the last one was over, how long it took)
        self.connections = {}           # id -> Connection
        self.beginning = 0              # the timer between two connections
        self.online = self.known = None
        self.ended = False
        self.views = {}                 # id -> a window of an app: Real.view()'s, with "ident", "away", "profile"
        self.recent = []                # [(when, view)]: that have just gone
        self.coming = {}                # id of a window that is being made -> the processes at that moment
        self.gone_ids = set()           # numbers of windows that have closed: what is away is told on a line of its own, and
        #                                 may come later than that. No number comes twice
        self.away_now = set()           # the ids of all windows that are away
        self.kept = set()               # the app ids whose windows go away when they are closed
        self.browsers = set()           # the pids that are followed
        self.comebacks = {}             # profile -> rules.Comebacks
        self.places = {}                # id -> where its window was
        self.returning = {}             # profile -> [names of those that open, that connect, ids that are waited for]
        self.timers = set()
        self.heard_at, self.messages = {}, {}
        self.asking = set()             # ids of apps whose page has a question
        self.clicked_for = None
        self.clicked_at = -999          # when a message of the browser's own was clicked
        self.was_away = {}              # id -> until when a window of it that comes by itself is one that was away
        self.crashed = {}               # profile -> its browser crashed: "Restore" may open the windows once more
        self.newcomer = -999            # when the last of them came, in a Brave with several people
        self.ordinary = set()           # the pids of browsers that have shown a window of their own
        self.remade = {}                # id -> rules.Comebacks, of pages that ended
        self.able = self.world.watch(self)

    def after(self, seconds, callback):
        """A timer that ends with the shell."""
        def now():
            self.timers.discard(timer[0])
            callback()
        timer = [0]
        timer[0] = self.world.after(seconds, now)
        self.timers.add(timer[0])
        return timer[0]

    # ---- the apps ----
    def read(self):
        """The records have changed (or the shell has started)."""
        if self.ended:
            return
        self.every = {i: a for i, a in ((i, self.store.load(i)) for i in self.store.ids()) if a}
        self.apps = {i: a for i, a in self.every.items() if a["background"] != self.store.OFF}
        for ident in list(self.connections):
            link, app = self.connections[ident], self.apps.get(ident)
            if app is None or app["background"] != self.store.ALWAYS:
                self.drop(ident)
            elif link.known is not None and link.known != self.matters(app):
                link.known = link.record = None         # begins again with the new settings when its window has gone
                self.calm(link)
                self.end(ident)
        self.queue = [i for i in self.queue if i in self.apps]
        self.not_before = {i: w for i, w in self.not_before.items() if i in self.apps}
        self.looked = {i: w for i, w in self.looked.items() if i in self.apps}
        if self.known is None and self.apps:            # how it is now: changed() tells what is news by it
            self.known = self.world.network(), self.world.saving()
            self.online = self.known[0][0] and not self.known[0][1]
        self.look_at_questions()
        self.plan()
        self.connect()

    def look_at_questions(self):
        now = {i for i in self.every if self.store.state(i)["asks"]}
        if now != self.asking:
            self.asking = now
            for tell in list(on_asking):
                tell()

    @staticmethod
    def matters(app):
        """What a connection has to begin again for."""
        return app["url"], app["profile"], app["brave"]

    def of(self, background):
        return [a for a in self.apps.values() if a["background"] == background]

    def why_not(self, app):
        online, portal, metered = self.world.network()
        view = self.view_of(app["id"])
        return self.rules.reason(app, self.rules.Now(
            window=view is not None and not view["away"], online=online, portal=portal, metered=metered,
            saving=self.world.saving(), browser=self.world.browser(), able=self.able, is_brave=self.world.is_brave(),
            person=self.world.in_use(app) and (app["profile"] != self.store.DEFAULT or self.world.steady() - self.newcomer >= NEWCOMER), asks=app["id"] in self.asking))

    # ---- the windows ----
    def view_of(self, ident):
        """The app's window, one that can be seen first; None without any."""
        there = [v for v in self.views.values() if v["ident"] == ident]
        return min(there, key=lambda v: v["away"]) if there else None

    def seen(self, views, away, keep):
        """All that are there: at the start, and after a connection to the compositor that was cut."""
        self.away_now = {v["id"] for v in away}
        self.kept = {k for k in keep if self.store.find(k, known())}
        there = {v["id"] for v in views} | self.away_now
        for number in [n for n in self.views if n not in there]:
            self.unmapped(dict(self.views[number]))
        for view in views + away:
            if view["id"] in self.views:
                self.views[view["id"]].update(title=view["title"], away=view["id"] in self.away_now, asks=view["asks"])
            else:
                self.mapped(view, news=False)
        if any(v["away"] and v["ident"] not in self.connections for v in self.views.values()):
            self.after(STRAY, self.strays)

    def is_being_made(self, view):
        """A window has said whose it is; its first picture takes a while. Its page has done nothing yet, so this is the time
        to see which processes there are, to know its own later."""
        app = self.store.find(view["app_id"], known())
        if app is not None and view["id"] not in self.views and not self.ended:
            self.coming = {view["id"]: self.world.renderers(app["profile"])}

    def mapped(self, view, news=True):
        """A window has come. (Not NEWS: it was there before this shell.)"""
        app = self.store.find(view["app_id"], known())
        if app is None and view["app_id"].startswith("brave-browser"):
            self.ordinary.add(view["pid"])
            if news and self.world.several():   # (whose it is, Brave writes down some seconds later)
                self.newcomer = self.world.steady()
                self.after(NEWCOMER, self.free)
        if app is None or view["id"] in self.views or self.ended:
            return
        ident, now = app["id"], self.world.steady()
        self.views[view["id"]] = view = dict(view, ident=ident, away=view["id"] in self.away_now, profile=app["profile"], since=now,
                                             news=news, asked=False, behind="", used=False, page=0, before=None)
        if view["pid"] and view["pid"] not in self.browsers and self.world.follow(
                view["pid"], lambda p=view["pid"]: self.has_ended(p)):
            self.browsers.add(view["pid"])
        self.messages[ident] = self.rules.Messages(now, self.store.state(ident)["greeted"])
        if news:
            view["asked"] = self.world.asked_for(ident)
            if view["away"] or view["asked"]:
                self.was_away.pop(ident, None)
            if not view["away"] and self.was_away.get(ident, 0) > now and not view["asked"]:
                del self.was_away[ident]        # the browser has opened again what it had: nobody has asked to see it
                self.world.order("kite-away/put", view_id=view["id"])
                self.after(STRAY, self.strays)
            if self.crashed.get(app["profile"]):
                view["behind"] = self.world.in_front_before(view["id"])
                self.after(1, lambda: self.double(view["id"]))
            view["before"] = self.coming.pop(view["id"], None) or self.world.renderers(app["profile"])
            self.after(PAGE[0], lambda: self.look_at_pages(view["id"]))
        place = self.places.pop(ident, None)
        if place and not view["away"]:
            if not place["tiled"] and place["geometry"]:
                self.world.order("window-rules/configure-view", id=view["id"], geometry=place["geometry"],
                                 **({"output_id": place["output"]} if place["output"] is not None else {}))
            if place["minimized"]:
                self.world.order("wm-actions/set-minimized", view_id=view["id"], state=True)
        back = self.returning.get(app["profile"])
        if back and ident in back[2]:
            del self.returning[app["profile"]]
            from kitewebapps import words
            self.world.tell(None, *words.brought_back(app["profile"], back[0], back[1]))
        if not view["away"]:
            self.after(NEW, lambda: self.seen_by_somebody(view["id"]))
        self.said_where(ident)
        self.connect()

    def seen_by_somebody(self, number):
        """A window that can be seen: its question is where a person can answer it."""
        view = self.views.get(number)
        if view is not None and not view["away"]:
            view["used"] = True
        if view is not None and not view["away"] and view["ident"] in self.asking:
            self.store.note(view["ident"], asks=0)
            self.look_at_questions()
            self.free()

    def double(self, number):
        """After a crash the browser asks in its first own window whether to restore what it had. The apps' windows are
        there already then, and come once more, all at one moment: the older one of each stays. A page's pop-outs (a call, a
        message being written) have the app's id too, and nobody may close them: a single window is Restore's only when it
        came while a window of the browser's own was in front, as its question is."""
        view = self.views.get(number)
        if view is None or view["pid"] not in self.ordinary or not self.crashed.get(view["profile"]) or \
                self.world.steady() - self.crashed[view["profile"]] > CRASHED:
            return

        def is_double(v):
            return v["news"] and not v["asked"] and v["pid"] == view["pid"] and abs(v["since"] - view["since"]) < TOGETHER and any(
                o["ident"] == v["ident"] and o["app_id"] == v["app_id"] and o["since"] < v["since"] - TOGETHER for o in self.views.values())
        found = [v for v in self.views.values() if is_double(v)]
        if len({v["ident"] for v in found}) > 1 or found == [view] and view["behind"].startswith("brave-browser"):
            self.crashed[view["profile"]] = 0
            for v in found:
                self.close_view(v["id"])

    # ---- the process of its page ----
    def look_at_pages(self, number):
        view = self.views.get(number)
        if view is not None and view["before"] is not None:
            first = self.world.renderers(view["profile"])
            self.after(PAGE[1] - PAGE[0], lambda: self.find_page(number, first))

    def find_page(self, number, first):
        from kitewebapps import brave
        view = self.views.get(number)
        if view is None or view["before"] is None:
            return
        pid, gone = brave.page_after(view["before"], first, self.world.renderers(view["profile"]))
        view["before"] = None
        if gone:
            view["page"] = -1
            self.page_gone(number, -1)
        elif pid and self.world.follow(pid, lambda: self.page_gone(number, pid)):
            view["page"] = pid

    def page_gone(self, number, pid):
        """The process that had the page has ended, and the window is still there: memory ran short, it crashed. Or the
        page led on to another site while somebody used it, which has a process of its own."""
        view = self.views.get(number)
        if self.ended or view is None or view["page"] != pid:
            return
        view["page"] = 0
        if view["away"]:
            self.after(NEW, lambda: self.make_anew(number))     # (its browser is going, perhaps: died())
        else:
            view["lost"] = True                 # not known whether it lives: seen to when nobody uses it any more

    def make_anew(self, number):
        view = self.views.get(number)
        if view is None or not view["away"]:
            return
        ident = view["ident"]
        link = self.connections.get(ident)
        if link is None:
            return                              # (a check sees it itself)
        again = self.remade.setdefault(ident, self.rules.Comebacks()).may(self.world.steady())
        self.store.note(ident, running="", result=self.rules.BROKEN, when=self.world.now())
        self.end(ident)
        if not again:
            self.wait(ident, ENDED)

    def strays(self):
        """Windows that are away for nobody: of a check that was killed, or that came long after somebody wanted them."""
        there = [v for v in self.views.values() if v["away"] and v["ident"] not in self.connections]
        if self.ended or not there:
            return
        if self.running or self.world.checking():
            self.after(AGAIN, self.strays)
            return
        for view in there:
            if self.world.steady() - view["since"] >= STRAY - 1:
                self.close_view(view["id"])

    def unmapped(self, view):
        now = self.world.steady()
        self.recent = [(t, v) for t, v in self.recent if now - t < LOST + NEW]
        was = self.views.pop(view["id"], None)
        if was is None:
            return
        self.gone_ids.add(view["id"])
        if view.get("geometry") and view.get("output") is not None:
            was.update(geometry=view["geometry"], output=view["output"], tiled=view["tiled"])
        self.recent.append((now, was))
        if not was["away"]:
            self.left(was)
        elif was["ident"] not in self.connections:
            self.after(LOST, self.look_at_questions)        # (a check that somebody asked for, by hand)
        self.said_where(was["ident"])
        self.gone(was["ident"])

    def changed_away(self, away):
        """The compositor says which windows are away now."""
        away = [v for v in away if v["id"] not in self.gone_ids]
        self.away_now = {v["id"] for v in away}
        for view in away:
            if view["id"] not in self.views:
                self.mapped(view)
        self.questions({v["id"]: v["permission"] for v in away if v["asks"]})
        for number, view in list(self.views.items()):
            is_away = number in self.away_now
            if is_away == view["away"]:
                continue
            view["away"] = is_away
            title = next((v["title"] for v in away if v["id"] == number), view["title"])
            view["title"] = title
            if is_away and self.world.steady() - view["since"] > NEW:
                self.left(view)                 # a person has closed it, and it goes on
                if view.pop("lost", False):
                    self.after(NEW, lambda n=number: self.make_anew(n))
            elif is_away:
                self.after(STRAY, self.strays)
            else:
                self.seen_by_somebody(number)
            self.said_where(view["ident"])
            self.connect()
            self.settle(view["ident"])

    def browser_clicked(self, ident=None):
        """A message was clicked, of the app IDENT (None: of nobody known): its page may ask for its window now."""
        self.clicked_at, self.clicked_for = self.world.steady(), ident
        waiting = [n for n, v in self.views.items() if v["away"] and v["asks"] and ident in (None, v["ident"])]
        if len(waiting) == 1:                   # it had asked before, and does not say so twice
            self.world.order("kite-away/bring", view_id=waiting[0])

    def questions(self, asking):
        """ASKING: the windows that are away and wait for an answer, and whether to Brave's own question. Of a connected app it is told, once; a check sees it
        itself, and ends."""
        for number, view in list(self.views.items()):
            asks, view["asks"] = view["asks"], number in asking
            if not view["asks"] or asks:
                continue
            if self.world.steady() - self.clicked_at < ASKED and self.clicked_for in (None, view["ident"]):
                self.world.order("kite-away/bring", view_id=number)     # its message was clicked: here it is
            elif view["ident"] in self.connections and view["ident"] not in self.asking:
                from kitewebapps import words
                self.store.note(view["ident"], asks=self.world.now())
                self.look_at_questions()
                self.world.tell(self.every[view["ident"]], *words.asking(self.every[view["ident"]], asking[number]))

    def titled(self, view):
        have = self.views.get(view["id"])
        if have is None:
            return
        have["title"] = view["title"]
        link = self.connections.get(have["ident"])
        if link is not None:
            self.settle_soon(have["ident"], link)

    def settle_soon(self, ident, link, seconds=SETTLE):
        if not link.settling:
            def now():
                link.settling = 0
                self.settle(ident)
            link.settling = self.after(seconds, now)

    def left(self, view):
        """A person has closed the window VIEW: its last title says what they have left unread."""
        count = self.rules.count_of(view["title"])
        link = self.connections.get(view["ident"])
        if link is not None:
            link.count = self.rules.Count(count)
            if self.rules.title_says(view["title"], self.every[view["ident"]]["url"]) == self.rules.SIGNED_OUT:
                self.store.note(view["ident"], told_out=self.world.now())       # they have just seen that themselves
        self.store.note(view["ident"], count=count, when=self.world.now(), took=0, messages=0, result="", failed=0, told=False, running="")

    def said_where(self, ident):
        """For the window Web Apps: where the app's window is."""
        view = self.view_of(ident)
        path = os.path.join(self.store.run_dir(), ident + ".window")
        try:
            if view is None:
                os.unlink(path)
            else:
                self.store.write(path, "away" if view["away"] else "open")
        except OSError:
            pass

    def clicked(self, ident):
        """The browser brings what the message is from: a tab, a window; one that is away asks to be seen, and is brought
        (questions()). When nothing has come, the app's window does; without one the app is opened, unless a window of the
        browser's own was in front already and may have shown it."""
        view = self.view_of(ident)
        if view is not None and self.is_alone(view):
            self.show(view)                     # nobody else can have sent it: at once
            return
        front = self.world.front()
        self.browser_clicked(ident)

        def then():
            now, there = self.world.front(), self.view_of(ident)
            if now != front:
                return
            if there is not None:
                self.show(there)
            elif not (now and (now[2] or "").startswith("brave-browser")):
                self.world.start([self.store.PROGRAM, "open", ident], lambda _code: None)
        self.after(CLICK / 1000, then)

    def just_gone(self, pid):
        """[(app id, title)] of the apps' windows of the browser PID that closed a moment ago, the last one first."""
        now = self.world.steady()
        return [(v["app_id"], v["title"]) for t, v in reversed(self.recent) if v["pid"] == pid and now - t < LOST + NEW]

    def is_alone(self, view):
        """Has its browser windows of this app only, or at least of no other that could show the same site?"""
        address = self.every[view["ident"]]["url"].split("/")[2] if view["ident"] in self.every else ""
        return senders(self.world.windows_of(view["pid"]), address)[1]

    def show(self, view):
        if view["away"]:
            self.world.order("kite-away/bring", view_id=view["id"])
        else:
            self.world.order("window-rules/focus-view", id=view["id"])

    # ---- its messages ----
    def count(self, ident):
        """There was a message that is this app's, or may be: nobody need be told of the number in its title."""
        self.heard_at[ident] = self.world.steady()
        from kitewebapps import away
        if os.path.exists(away.heard_file(ident)):          # a check of it is counting
            with open(away.heard_file(ident), "a") as f:
                f.write(".")

    def heard(self, ident, words):
        if ident not in self.every:
            return "show"
        now, view = self.world.steady(), self.view_of(ident)
        state = self.store.state(ident)
        if not state["proved"]:
            self.store.note(ident, proved=True)
        if not self.store.may_send(self.every[ident]):      # it does: nobody has to come back to say so
            self.store.change(ident, allowed=self.store.where(self.every[ident]))
        self.count(ident)
        take = self.messages.setdefault(ident, self.rules.Messages(now - self.rules.Messages.GREETING - 1))
        what = take.take(words, now)
        if view is not None and view["away"] and take.greeted():
            if take.greeted() != state["greeted"]:
                self.store.note(ident, greeted=take.greeted())
            return what
        return "drop" if what == "drop" else "show"         # (nothing is kept quiet that a person waits for)

    # ---- the browser has gone ----
    def has_ended(self, pid):
        """The browser PID has ended this moment. One that starts itself again ("Relaunch") shows its windows within half a
        second: which of them were away has to be known then. What they were last comes from the compositor a moment later."""
        now = self.world.steady()
        self.was_away = {i: t for i, t in self.was_away.items() if t > now}
        self.was_away.update({v["ident"]: now + AGAIN for v in list(self.views.values()) + [v for t, v in self.recent if now - t < LOST + NEW]
                              if v["pid"] == pid and v["away"]})
        self.after(NEW, lambda: self.died(pid))

    def died(self, pid):
        """The browser with the pid PID has ended, with all its windows."""
        self.browsers.discard(pid)
        if self.ended:
            return
        now = self.world.steady()
        lost = [v for v in self.views.values() if v["pid"] == pid] + [v for t, v in self.recent if v["pid"] == pid and now - t < LOST + NEW]
        self.recent = [(t, v) for t, v in self.recent if v["pid"] != pid]
        for view in lost:
            self.gone_ids.add(view["id"])
            if self.views.pop(view["id"], None) is not None and not view["away"]:
                self.left(view)
        if not lost:
            return
        profile, by_hand = lost[0]["profile"], self.world.by_hand(pid)
        crashed = not by_hand and not self.world.in_order(profile, pid)
        self.crashed[profile] = now if crashed else 0
        self.ordinary.discard(pid)
        opened = list({v["ident"]: v for v in lost if not v["away"] and v["ident"] in self.every}.values())
        connected = [a["id"] for a in self.of(self.store.ALWAYS) if a["profile"] == profile and a["id"] in self.connections]
        for ident in {v["ident"] for v in lost}:
            self.said_where(ident)
        if not crashed:                         # a person has ended it: only the connections come back, not at once
            for ident in connected:
                if now - self.connections[ident].closed > LOST + 1:
                    self.wait(ident, ENDED if by_hand == "ended" else EXIT)
            self.connect()                      # (and with the last window we closed ourselves it ended too: at once)
            return
        if not opened and not connected:
            return
        if not self.comebacks.setdefault(profile, self.rules.Comebacks()).may(now):
            for ident in connected:
                self.wait(ident, ENDED)
            from kitewebapps import words
            self.world.tell(None, *words.given_up(profile))
            return
        for ident in connected:                 # (the timer of come_back() does it)
            self.wait(ident, ENDED)
        self.after(CRASH, lambda: self.come_back(profile, opened, connected))

    def come_back(self, profile, opened, connected, again=True):
        """After a crash: the windows that were open are open again, where they were, the others away."""
        fresh = self.world.fresh()
        if self.ended or fresh is None or self.world.leaving():
            return
        if fresh < FRESH:                       # it is being updated: when that is over
            if again:
                self.after(FRESH, lambda: self.come_back(profile, opened, connected, again=False))
            return
        # (one of another person of the browser's is not opened: links would open with that person from then on)
        opened = [v for v in opened if v["ident"] in self.every and self.view_of(v["ident"]) is None and self.world.in_use(self.every[v["ident"]])]
        ids = [v["ident"] for v in opened]
        others = [i for i in connected if i not in ids and i in self.connections]
        if ids or others:
            self.after(AGAIN, lambda: self.returning.pop(profile, None))        # (what came of it later is no news of the crash)
            self.returning[profile] = ([self.every[i]["name"] for i in ids], [self.every[i]["name"] for i in others], ids or others)
        for view in opened:
            self.places[view["ident"]] = view
            self.world.start([self.store.PROGRAM, "open", view["ident"]], lambda _code: None)
        for ident in connected:
            if ident in others:
                self.calm(self.connections[ident])
            elif ident in self.connections:     # (opened just now: that will do)
                self.wait(ident, FRESH)
        self.connect()

    # ---- now and then ----
    def plan(self):
        """The one moment for whichever app is next."""
        if self.job is not None:
            self.world.cancel(self.job)
            self.job = None
        if self.ended or self.running or self.queue:
            return
        saving, now = self.world.saving(), self.world.steady()
        times = []
        for app in self.of(self.store.TIMES):
            wait, window = self.rules.due(app, self.age(app), saving)
            times.append((max(wait, self.blocked(app["id"]) - now, self.rest()), window))
        if times:
            wait, window = min(times, key=lambda t: t[0] + t[1])
            self.moment = now + wait + window
            self.job = self.world.soon_after(wait, window, self.look)

    def age(self, app):
        """Seconds since the round of APP's last check began. The state on the disk says a time of day, and that may be
        one that is yet to come (the clock was wrong then, or was put back): from now on, then."""
        when = self.store.state(app["id"])["when"] or app["created"]
        if self.looked.get(app["id"], (None, 0))[0] != when:
            self.looked[app["id"]] = when, self.world.steady() - max(0, self.world.now() - when)
        return self.world.steady() - self.looked[app["id"]][1]

    def rest(self):
        """Seconds that nothing is looked at yet, whatever is due: a round is followed by a rest that goes by how long it
        took."""
        if self.rested is None:
            return 0
        over, took = self.rested
        return max(0, over + self.rules.rest(took, self.world.on_battery()) - self.world.steady())

    def blocked(self, ident):
        return self.not_before.get(ident, (0, ""))[0]

    def due(self):
        """Those whose time has come, the one that has waited longest first."""
        now, saving = self.world.steady(), self.world.saving()
        ages = {a["id"]: self.age(a) for a in self.of(self.store.TIMES)}
        return sorted((a for a in self.of(self.store.TIMES) if self.rules.is_due(a, ages[a["id"]], saving) and self.blocked(a["id"]) <= now),
                      key=lambda a: -ages[a["id"]])

    def look(self):
        """Its moment has come (checkin's job; False: it is set again by plan())."""
        self.job = None
        if self.moment and self.world.steady() - self.moment > LATE:
            self.later()                        # just woken up: the network is not there yet, whatever it says
        else:
            self.go()
        return False

    def later(self):
        self.moment = 0
        if not self.soon and not self.ended:
            self.soon = self.world.after(SOON, self.go)

    def go(self):
        self.soon = 0
        if self.ended or self.running or self.queue:
            return
        if self.rest():
            self.plan()                         # (the network is back, say: in the middle of the rest)
            return
        for app in self.due():
            why = self.why_not(app)
            if why is None:
                self.queue.append(app["id"])
            else:
                self.put_off(app, why)          # (changed() forgets it when that is over)
        self.again, self.round = {}, self.world.steady()
        self.began = bool(self.queue)
        self.next()

    def put_off(self, app, why=""):
        """Not now: at its next moment."""
        self.not_before[app["id"]] = self.world.steady() + self.rules.interval(app) - self.rules.SLACK, why

    def next(self):
        self.running = None
        while self.queue and not self.ended:
            ident = self.queue.pop(0)
            if ident not in self.apps:
                continue
            if self.world.start([self.store.PROGRAM, "check", ident], lambda code, i=ident: self.over(i, code)):
                self.running = ident
                return
            self.put_off(self.apps[ident])
        if self.began:                          # a round is over
            now, self.began = self.world.steady(), False
            self.rested = now, now - self.round
        self.plan()

    def over(self, ident, code):
        app = self.apps.get(ident)
        if app is not None and not self.ended:
            state = self.store.state(ident)
            if state["running"] == "check":     # it could not say how it ended: it was cut off
                self.store.note(ident, running="", result=self.rules.CUT)
                self.after(STRAY, self.strays)
                if self.again.get(ident, 0) < self.rules.REPEAT:
                    self.again[ident] = self.again.get(ident, 0) + 1
                    self.queue.append(ident)
                else:
                    self.put_off(app)
            elif state["result"] == self.rules.ASKS:
                self.look_at_questions()
            elif state["result"] == self.rules.BROKEN and self.again.get(ident, 0) < self.rules.REPEAT:
                self.again[ident] = self.again.get(ident, 0) + 1        # its page ended, or no window came
                self.queue.append(ident)
            elif code == 3:                     # the keyring is locked, mostly: unlocked() forgets it
                self.put_off(app, self.rules.KEYRING)
            else:
                # The whole round counts from its beginning: the next one is one waking up again, not one for each app.
                self.looked[ident] = state["when"] or app["created"], self.round
        self.next()

    # ---- the world has changed ----
    def changed(self):
        """The network, the charger ... (quick.Status tells)."""
        if self.ended or not self.apps:
            return
        known_now = self.world.network(), self.world.saving()
        if known_now == self.known:
            return                              # (the volume, the battery's level)
        self.known = known_now
        online, portal, _metered = known_now[0]
        online = online and not portal
        was, self.online = self.online, online
        if online and was is False:
            self.try_unreachable()
        self.free(back=online and was is False)
        self.connect()

    def try_unreachable(self):
        """The connection is back: a connected page that could not be loaded is opened anew (one that was loaded sees for
        itself that it is online again)."""
        for ident, link in self.connections.items():
            view = self.view_of(ident)
            if view is not None and view["away"] and link.result == self.rules.UNREACHABLE:
                self.end(ident)

    def free(self, *also, back=False):
        """What was put off for a reason that is over is looked at soon; a connection that waited to be tried again too.
        ALSO: reasons that are over and that why_not() does not know."""
        over = [i for i, (_until, why) in self.not_before.items() if i in self.apps and why and
                (why in also or why != self.rules.KEYRING and self.why_not(self.apps[i]) != why)]
        for ident in over:
            del self.not_before[ident]
        if over or back or self.due():          # (after Battery saver the step is shorter again)
            self.later()
        else:
            self.plan()
        if back or also:
            for link in self.connections.values():
                self.calm(link)

    def unlocked(self):
        """The keyring has been opened (or something else about it has changed)."""
        if any(why == self.rules.KEYRING for _until, why in self.not_before.values()) or \
                any(link.timer for link in self.connections.values()):
            self.free(self.rules.KEYRING)
            self.connect()

    def woke(self):
        """The computer has slept: what waited is tried soon."""
        if self.ended or not self.apps:
            return
        if self.online:
            self.try_unreachable()
        for link in self.connections.values():
            self.calm(link)
        self.connect()

    # ---- connected ----
    def connect(self):
        """Begin the next connection that should stand and does not, and end those that should not."""
        if self.ended:
            return
        wanted, keep, paused = None, set(), (self.rules.METERED, self.rules.SAVER, self.rules.NO_BROWSER, self.rules.NOT_BRAVE)
        for app in self.of(self.store.ALWAYS):
            link = self.connections.setdefault(app["id"], Connection())
            why, view = self.why_not(app), self.view_of(app["id"])
            if self.able and why not in paused and self.store.may_send(app):
                keep.add(self.store.window_class(app))
            if view is not None:
                if link.record is None and not link.ours:
                    link.record = link.known = self.matters(app)
                    link.since = self.world.steady()
                    self.settle(app["id"])
                # (one that somebody has used may have something typed in it: it would ask before it goes, and come up)
                kept = why in (self.rules.METERED, self.rules.SAVER) and view["away"] and view["used"]
                if kept != self.store.state(app["id"])["kept"]:
                    self.store.note(app["id"], kept=kept)
                if why in paused and not kept:
                    self.end(app["id"])
                continue
            if why is None and not link.timer and not link.starting and wanted is None:
                wanted = app
        for app_id in keep - self.kept:
            self.world.order("kite-away/keep", app_id=app_id, on=True)
        for app_id in self.kept - keep:
            self.world.order("kite-away/keep", app_id=app_id, on=False)
        self.kept = keep
        self.world.hear_titles(any(self.view_of(i) for i in self.connections))
        if wanted is not None and not self.beginning:
            self.beginning = self.world.after(SIGNED_IN if self.early else BETWEEN, lambda: self.begin(wanted["id"]))
            self.early = False

    def begin(self, ident):
        self.beginning = 0
        app, link = self.apps.get(ident), self.connections.get(ident)
        if self.ended:
            return
        if app is None or link is None or link.starting or link.timer or self.view_of(ident) is not None or self.why_not(app) is not None:
            self.connect()                      # another one's turn
            return
        link.since, link.ours, link.result = self.world.steady(), False, None
        link.starting = self.world.start([self.store.PROGRAM, "stay", ident], lambda code: self.started(ident, code))
        if not link.starting:
            self.started(ident, 4)
        else:
            self.connect()                      # the next one, in a moment

    def started(self, ident, code):
        """`stay` is over: the window is there, or it is not (3: not now)."""
        link = self.connections.get(ident)
        if link is None:
            return
        link.starting = 0
        if code == 0:
            self.connect()                      # (its window has been told of, or is in a moment)
        else:
            self.broke(ident, code)

    def broke(self, ident, code=4):
        link = self.connections.get(ident)
        if link is None or self.ended:
            return
        link.broke = 0 if self.world.steady() - link.since > STEADY else link.broke
        wait = BACK_OFF[2] if code == 3 else BACK_OFF[min(link.broke, len(BACK_OFF) - 1)]
        link.broke += 1
        self.wait(ident, wait)
        self.connect()

    def wait(self, ident, seconds):
        """The connection is not begun again before that."""
        link = self.connections[ident]
        self.calm(link)

        def over():
            link.timer = 0
            self.connect()
        link.timer = self.world.after(seconds, over)

    def gone(self, ident):
        """A window of the app has gone. Why, is known in a moment: its browser with it, or not (died())."""
        link = self.connections.get(ident)
        if link is None or self.view_of(ident) is not None:
            if ident in self.apps:
                self.plan()
            return
        state = self.store.state(ident)
        if state["running"] == "stay":
            self.store.note(ident, running="")
        ours, link.ours, link.record = link.ours, False, None
        if ours:
            self.connect()                      # (as soon as nothing stands in its way: changed() asks again)
            return
        if not link.timer:
            def then():
                link.timer = 0
                if self.view_of(ident) is None:
                    asked = 0 <= self.world.now() - self.store.state(ident)["ended"] < 60
                    self.wait(ident, ENDED) if asked else self.broke(ident)
            link.timer = self.world.after(LOST, then)

    def settle(self, ident):
        """What the window of a connected app says by its title: is the site there, does it want a sign-in, are there more
        unread than before?"""
        link, app, view = self.connections.get(ident), self.apps.get(ident), self.view_of(ident)
        if link is None or app is None or view is None or self.ended:
            return
        now, title, state = self.world.now(), view["title"], self.store.state(ident)
        result = self.rules.title_says(title, app["url"])
        if view["away"]:
            if link.count is None:
                link.count = self.rules.Count(state["count"])
            count = link.count.title(title, self.world.steady())
            if count and self.world.steady() - self.heard_at.get(ident, -SAID) >= SAID and app["notifications"]:
                self.world.tell(app, "%d unread" % count, replaces=int(state["tag"]),
                                done=lambda number: self.store.note(ident, tag=number or state["tag"]))
            if link.count.known > 0 and not state["proved"] or link.count.known != state["count"]:
                state = self.store.note(ident, count=max(0, link.count.known), proved=state["proved"] or link.count.known > 0)
        if result != self.rules.SIGNED_OUT:
            link.out = None
        elif link.out is None:                  # many a sign-in goes on by itself: said only when it stays
            link.out = self.world.steady()
            self.settle_soon(ident, link, OUT)
        elif view["away"] and self.world.steady() - link.out >= OUT and self.rules.may_say_signed_out(state, app, now):
            from kitewebapps import words
            self.world.tell(app, *words.failing(app, result))
            state = self.store.note(ident, told_out=now)
        if result != link.result or state["running"] != "stay":
            link.result = result                # WHEN: since when it is so
            self.store.note(ident, running="stay", result=result, when=now, started=state["started"] or now, failed=0)

    def close_view(self, number):
        """Really close it. One that is there after some seconds asks whether to leave its page: a person has to see that."""
        self.world.order("kite-away/close", view_id=number)

        def still_there():
            view = self.views.get(number)
            if view is None or not view["away"]:
                return
            link = self.connections.get(view["ident"])
            if link is not None:
                link.ours = False               # it is a person's window now, closed when they say so
            self.world.order("kite-away/bring", view_id=number)
        self.after(ANSWER, still_there)

    def close_away(self, ident):
        for view in [v for v in self.views.values() if v["ident"] == ident and v["away"]]:
            self.close_view(view["id"])

    def end(self, ident):
        """Its window goes, when nobody sees it; not a person's doing."""
        view, link = self.view_of(ident), self.connections[ident]
        if view is not None and view["away"] and not link.ours:
            link.ours, link.closed = True, self.world.steady()
            self.close_away(ident)

    def calm(self, link):
        if link.timer:
            self.world.forget(link.timer)
            link.timer = 0

    def drop(self, ident):
        """It is not to stay connected any more."""
        link = self.connections.pop(ident)
        self.calm(link)
        if ident in self.every and self.store.state(ident)["running"] == "stay":
            self.store.note(ident, running="")
        self.close_away(ident)

    def stop(self):
        """The shell ends. The windows stay, a check that runs may finish; the next shell finds them."""
        self.ended = True
        if self.job is not None:
            self.world.cancel(self.job)
        waiting = [link.timer for link in self.connections.values()]
        for timer in {self.soon, self.beginning, *waiting, *self.timers} - {0}:
            self.world.forget(timer)
        self.world.unwatch()


# -------------------------------------------------------- in the shell --
_part = None


class Part:
    """The Keeper, once an app wants it, and the folders that say so."""

    def __init__(self, status):
        self.status, self.keeper, self.monitors, self.due, self.early = status, None, [], 0, True
        self.heard, self.keyring = [], 0
        self.store = engine()[1]
        self.watch(self.store.config_dir(), self.records)
        self.records()

    def watch(self, folder, callback):
        """CALLBACK when a record in FOLDER has changed."""
        from gi.repository import Gio, GLib
        try:
            os.makedirs(folder, mode=0o700, exist_ok=True)
            monitor = Gio.File.new_for_path(folder).monitor_directory(Gio.FileMonitorFlags.NONE, None)
        except (OSError, GLib.Error) as e:
            log(e)
            return
        done = (Gio.FileMonitorEvent.CHANGES_DONE_HINT, Gio.FileMonitorEvent.DELETED, Gio.FileMonitorEvent.CREATED,
                Gio.FileMonitorEvent.RENAMED)
        monitor.connect("changed", lambda _m, file, _o, event: event in done and
                        file.get_basename().endswith(".json") and callback())
        self.monitors.append(monitor)

    def watch_power(self):
        """Battery saver switched on or off by hand: no charger says so."""
        from gi.repository import Gio, GLib

        from . import checkin
        if not os.path.isdir(os.path.dirname(checkin.POWER_STATE)):
            return
        try:
            monitor = Gio.File.new_for_path(checkin.POWER_STATE).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
        except GLib.Error as e:
            log(e.message)
            return
        monitor.connect("changed", lambda *_a: self.keeper is not None and self.keeper.changed())
        self.monitors.append(monitor)

    def listen(self):
        """Waking up (logind), and the keyring that is opened (it starts nothing: signals only)."""
        from gi.repository import Gio, GLib
        none = Gio.DBusSignalFlags.NONE
        for kind, name, interface, signal, heard in (
                (Gio.BusType.SYSTEM, "org.freedesktop.login1", "org.freedesktop.login1.Manager", "PrepareForSleep", self.on_sleep),
                (Gio.BusType.SESSION, "org.freedesktop.secrets", "org.freedesktop.Secret.Service", "CollectionChanged", self.on_keyring),
                (Gio.BusType.SESSION, "org.freedesktop.secrets", "org.freedesktop.DBus.Properties", "PropertiesChanged", self.on_keyring)):
            try:
                bus = Gio.bus_get_sync(kind, None)
                self.heard.append((bus, bus.signal_subscribe(name, interface, signal, None, None, none, heard)))
            except GLib.Error as e:
                log(e.message)

    def on_sleep(self, _bus, _sender, _path, _interface, _signal, params, *_data):
        if not params.unpack()[0]:
            from gi.repository import GLib
            GLib.timeout_add_seconds(SOON, lambda: (self.keeper.woke(), False)[1])

    def on_keyring(self, *_args):
        from gi.repository import GLib
        if not self.keyring:                    # (several signals for one opening)
            def now():
                self.keyring = 0
                self.keeper.unlocked()
                return False
            self.keyring = GLib.timeout_add_seconds(UNLOCKED, now)

    def records(self):
        """Read them again, a moment after the last change."""
        from gi.repository import GLib
        if not self.due:
            self.due = GLib.timeout_add(300, self.read)

    def tidy_pins(self):
        """The taskbar's pins of web apps that were removed go too."""
        from . import taskbar
        pins = taskbar.load_pins() or []
        there = {self.store.PREFIX + i + ".desktop" for i in self.store.ids()}
        left = [p for p in pins if not p.startswith(self.store.PREFIX) or p in there]
        if left != pins:
            try:
                taskbar.save_pins(left)
            except OSError as e:
                log(e)

    def read(self):
        self.due = 0
        self.tidy_pins()
        if self.keeper is None:
            early, self.early = self.early, False
            if not self.store.ids():
                return False
            from kitewebapps import brave
            brave.migrate()
            self.keeper = Keeper(Real(self.status), early)
            self.watch_power()
            self.listen()
            if self.status is not None:
                self.status.listen(self.keeper.changed)
            self.keeper.changed()
        self.keeper.read()
        return False

    def stop(self):
        from gi.repository import GLib
        if self.due:
            GLib.source_remove(self.due)
            self.due = 0
        if self.keyring:
            GLib.source_remove(self.keyring)
        for bus, number in self.heard:
            bus.signal_unsubscribe(number)
        for monitor in self.monitors:
            monitor.cancel()
        if self.keeper is not None:
            if self.status is not None:
                self.status.unlisten(self.keeper.changed)
            self.keeper.stop()


def start(_app):
    global _part
    from . import quick
    _part = Part(quick.status())
    return _part


def stop(_app):
    if _part is not None:
        _part.stop()
