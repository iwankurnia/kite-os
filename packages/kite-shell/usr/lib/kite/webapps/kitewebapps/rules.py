"""When a web app is looked at in the background, and when such a check is
over. Rules only: no clock of its own, no GTK, no browser, so the tests (and
KiteOS on the phone) use them as they are.

One waker for all apps, never two checks at once, a limit in time, and one
that was cut off is made again (the lessons of Firefox OS, docs/WEBAPPS.md).
"""
from . import store

SLACK = 60                      # s: a check that began a little after the moment does not push the next one a whole step on
SOON = 12                       # s after waking up or coming online: the network's names, the clock
MINIMUM, QUIET = 20, 10         # s a check takes at least, and how long nothing may have happened
WAITING = 10                    # s: a request that hangs so long is waiting for news (long polling), not loading
OFTEN, SMALL = 3, 2048          # the same address again and again with little in it: asking for news
FAILS = 3                       # so many in a row are told, once
REPEAT = 1                      # a check that was cut off is made again so often

# why there is no check now
WINDOW, OFFLINE, SIGN_IN, METERED, KEYRING, SAVER, NO_BROWSER = (
    "window", "offline", "sign-in", "metered", "keyring", "saver", "no-browser")
# how one ended
OK, LIMIT, UNREACHABLE, SIGNED_OUT, CUT, BROKEN, OPENED = (
    "ok", "limit", "unreachable", "signed-out", "cut", "broken", "opened")
BAD = (UNREACHABLE, SIGNED_OUT)


class Now:
    """What the desktop knows of the moment."""

    __slots__ = ("window", "online", "portal", "metered", "locked", "saving", "browser")

    def __init__(self, window=False, online=True, portal=False, metered=False, locked=False, saving=False, browser=True):
        self.window, self.online, self.portal, self.metered = window, online, portal, metered
        self.locked, self.saving, self.browser = locked, saving, browser


def reason(app, now, asked=False):
    """Why APP cannot be looked at NOW, or None. ASKED: a person pressed the button: then only what makes it impossible."""
    if not now.browser:
        return NO_BROWSER
    if now.window:
        return WINDOW
    if now.portal:
        return SIGN_IN
    if not now.online:
        return OFFLINE
    if now.locked:
        return KEYRING
    if asked:
        return None
    if now.metered and not app["metered"]:
        return METERED
    if now.saving and app["saver"] == "off":
        return SAVER
    return None


def interval(app, saving=False):
    """Seconds between two checks."""
    return app["every"] * 60 * (2 if saving else 1)


def due(app, state, saving=False):
    """(the earliest time of the next check, how much later it may still be): for kiteshell.checkin."""
    step = interval(app, saving)
    began = state["when"] or app["created"]
    return began + step - min(SLACK, step // 5), max(SLACK, step // 3) if step > 300 else SLACK


def is_due(app, state, when, saving=False):
    if app["background"] != store.TIMES:
        return False
    if state["when"] > when + 120:              # the clock was put back
        return True
    return due(app, state, saving)[0] <= when + 1


def after(state, result, when):
    """The state after a check that ended with RESULT, and whether the person is told now (three in a row, once)."""
    failed = state["failed"] + 1 if result in BAD else 0 if result in (OK, LIMIT) else state["failed"]
    tell = failed >= FAILS and not state["told"]
    told = state["told"] or tell if failed else False
    return dict(state, failed=failed, told=told, result=result, running=""), tell


# --------------------------------------------------------- is it quiet? --
class Quiet:
    """Has the page nothing more to do? Fed with its requests and messages; times in seconds, any clock.

    A page is quiet when for QUIET s no request began or ended and no message
    came. Requests that only ask for news do not count: one that hangs for
    WAITING s, an event stream, and a small answer from an address asked OFTEN
    times already."""

    def __init__(self, start, longest):
        self.start, self.last, self.end = start, start, start + longest
        self.open = {}                          # id -> (when, key)
        self.seen = {}                          # key -> how often its answer was small
        self.bytes = 0

    @staticmethod
    def key(method, url):
        return method + " " + url.split("#")[0].split("?")[0]

    def begin(self, ident, method, url, when, stream=False):
        if stream or url.startswith(("data:", "blob:")):
            return
        key = self.key(method, url)
        if len(self.open) < 5000:
            self.open[ident] = (when, key)
        if self.seen.get(key, 0) < OFTEN:
            self.last = when

    def done(self, ident, when, size=0):
        self.bytes += max(0, int(size))
        began = self.open.pop(ident, None)
        if began is None:
            return
        key = began[1]
        if size > SMALL:
            self.seen.pop(key, None)
        elif len(self.seen) < 5000:
            self.seen[key] = self.seen.get(key, 0) + 1
        if self.seen.get(key, 0) <= OFTEN and when - began[0] < WAITING:
            self.last = when

    def message(self, when):
        self.last = when

    def loading(self, when):
        return any(when - began < WAITING and self.seen.get(key, 0) < OFTEN for began, key in self.open.values())

    def left(self, when):
        """Seconds until it is worth asking again; 0: it is over."""
        if when >= self.end:
            return 0
        ready = max(self.start + MINIMUM, self.last + QUIET)
        for began, key in self.open.values():
            if when - began < WAITING and self.seen.get(key, 0) < OFTEN:
                ready = max(ready, began + WAITING)
        return max(0, min(ready, self.end) - when)


# ----------------------------------------------------------- messages --
class Messages:
    """What of a site's messages is passed on. A site may greet with the same words at each start ("You have 3 new
    messages"): the second time that goes to the list only. And no site can cover the screen with them."""

    MANY, PER = 20, 60              # so many in so many seconds
    GREETING = 20                   # s after the start

    def __init__(self, start, greeted=()):
        self.start, self.before, self.now, self.times = start, set(greeted), [], []

    def take(self, words, when):
        """"show", "quiet" or "drop" for a message whose words (tag, title, body) are WORDS."""
        self.times = [t for t in self.times if when - t < self.PER]
        if len(self.times) >= self.MANY:
            return "drop"
        self.times.append(when)
        key = fingerprint(words)
        if when - self.start <= self.GREETING:
            if key not in self.now:
                self.now.append(key)
            if key in self.before:
                return "quiet"
        return "show"

    def greeted(self):
        return self.now[-30:]


def fingerprint(words):
    import hashlib
    return hashlib.sha256("\0".join(map(str, words)).encode("utf-8", "replace")).hexdigest()[:16]


SIGN_IN_WORDS = ("login", "log-in", "log_in", "signin", "sign-in", "sign_in", "sso", "oauth", "oauth2", "accounts", "auth",
                 "authenticate", "authorize", "welcome", "anmelden")


def looks_signed_out(start, end):
    """Does a page that began at START and came to END ask who one is? By its address only."""
    from urllib.parse import urlsplit
    try:
        a, b = urlsplit(start), urlsplit(end)
    except ValueError:
        return False
    if a.path.rstrip("/") == b.path.rstrip("/") and a.hostname == b.hostname:
        return False
    first = (b.hostname or "").split(".")[0].lower()
    parts = [p.lower() for p in b.path.split("/") if p][:4]
    return first in ("login", "accounts", "account", "auth", "signin", "sso", "id") or any(
        p.split(".")[0].split(";")[0] in SIGN_IN_WORDS for p in parts)
