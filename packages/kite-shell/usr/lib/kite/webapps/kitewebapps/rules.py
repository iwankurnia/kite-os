"""When a web app is looked at in the background, and when such a check is
over. Rules only: no clock of its own, no GTK, no browser, so the tests (and
KiteOS on the phone) use them as they are.

One waker for all apps, never two checks at once, a limit in time, and one
that was cut off is made again (the lessons of Firefox OS, docs/WEBAPPS.md).
"""
from . import store

SLACK = 60                      # s: a check that began a little after the moment does not push the next one a whole step on
SOON = 12                       # s after waking up or coming online: the network's names, the clock
FAILS = 3                       # so many in a row are told, once
REPEAT = 1                      # a check that was cut off is made again so often

# why there is no check now
WINDOW, OFFLINE, SIGN_IN, METERED, KEYRING, SAVER, NO_BROWSER, NEW_SESSION, NOT_BRAVE, NOT_SAID, ASKS, PERSON = (
    "window", "offline", "sign-in", "metered", "keyring", "saver", "no-browser", "new-session",
    "not-brave", "not-said", "asks", "person")
# how one ended
OK, LIMIT, UNREACHABLE, SIGNED_OUT, CUT, BROKEN, OPENED = (
    "ok", "limit", "unreachable", "signed-out", "cut", "broken", "opened")                      # (and ASKS)
BAD = (UNREACHABLE, SIGNED_OUT)


class Now:
    """What the desktop knows of the moment."""

    __slots__ = ("window", "online", "portal", "metered", "locked", "saving", "browser", "able", "is_brave", "person", "asks")

    def __init__(self, window=False, online=True, portal=False, metered=False, locked=False, saving=False, browser=True, able=True,
                 is_brave=True, person=True, asks=False):
        self.is_brave = is_brave        # whose windows are known to go away unseen; another Chromium's were never tried
        self.person = person            # the app's person of the person's own Brave is the one in use there
        self.asks = asks                # its page has a question
        self.able = able                # the compositor can put windows away (after an update: from the next sign-in on)
        self.window, self.online, self.portal, self.metered = window, online, portal, metered
        self.locked, self.saving, self.browser = locked, saving, browser


def reason(app, now, asked=False):
    """Why APP cannot be looked at NOW, or None. ASKED: a person pressed the button: then only what makes it impossible."""
    if not now.browser:
        return NO_BROWSER
    if not now.is_brave:
        return NOT_BRAVE
    if not now.able:
        return NEW_SESSION
    if now.window:
        return WINDOW
    if now.asks:
        return ASKS
    if not store.may_send(app):
        return NOT_SAID
    if not now.person:                          # (its window would make that person the one links open with)
        return PERSON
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
    if now.saving and saver(app) == "off":
        return SAVER
    return None


def interval(app, saving=False):
    """Seconds between two checks."""
    return app["every"] * 60 * (2 if saving else 1)


def saver(app):
    """What APP does in Battery saver: as the person chose, else what suits it (a connection costs all the time)."""
    return app["saver"] or ("off" if app["background"] == store.ALWAYS else "rare")


def due(app, age, saving=False):
    """(seconds until the earliest time of the next check, how much later it may still be), for kiteshell.checkin, AGE
    seconds after the round of the last one began. Ages, no times of day: a clock may be set."""
    step = interval(app, saving)
    return max(0, step - min(SLACK, step // 5) - max(0, age)), max(SLACK, step // 3) if step > 300 else SLACK


def is_due(app, age, saving=False):
    return app["background"] == store.TIMES and due(app, age, saving)[0] <= 1


USUAL = 45                      # s a check is taken to last before one has been made
REST_MAINS, REST_BATTERY = 1, 3 # rounds rest at least so many times as long as the last one took


def rest(took, on_battery):
    """Seconds without a browser after a round that took TOOK: on battery one runs a quarter of the time at most."""
    return took * (REST_BATTERY if on_battery else REST_MAINS)


def usual(state, took):
    """What a check of the app takes, with one more that took TOOK."""
    return round((state["usual"] * 2 + took) / 3 if state["usual"] else took, 1)


def expected(app, used):
    """What a check of APP will take, USED being what they took mostly (0: none was made): the whole of the person's time
    when it is not to end sooner, never more than that."""
    return app["close_after"] if not app["sooner"] else min(app["close_after"], used or USUAL)


def pace(app, others, on_battery):
    """(how long a round takes, how long it really is between two looks at APP), in seconds. OTHERS: [(app, usual)] of
    all apps that are looked at now and then, APP among them."""
    sizes = [(interval(a), expected(a, u)) for a, u in others if a["background"] == store.TIMES]
    own = interval(app)
    if not sizes:
        return expected(app, 0), own
    cycle = min(step for step, _u in sizes)
    for _again in range(50):                    # in each turn of the fastest, the others are there as often as they come due
        took = sum(u * min(1.0, cycle / step) for step, u in sizes)
        longer = max(cycle, took + rest(took, on_battery))
        if longer - cycle < 1:
            break
        cycle = longer
    return took, max(own, cycle)


def may_say_signed_out(state, app, when):
    """Is "wants you to sign in again" true, and news? Only of an app where somebody is known to have been signed in, not
    in its first minutes, and once a day at most."""
    today = state["told_out"] and 0 <= when - state["told_out"] < 86400
    return bool(state["proved"] and when - app["created"] > 300 and not today)


def after(state, result, when):
    """The state after a check that ended with RESULT, and whether the person is told now (three in a row, once)."""
    failed = state["failed"] + 1 if result in BAD else 0 if result in (OK, LIMIT) else state["failed"]
    tell = failed >= FAILS and not state["told"]
    told = state["told"] or tell if failed else False
    return dict(state, failed=failed, told=told, result=result, running=""), tell


# --------------------------------------------------------- is it quiet? --
class Quiet:
    """Is a check over? Nobody may look into a page of the person's own Brave (Chromium allows no debugging there), so it is
    judged by what can be seen from outside: the processor time of the processes that came with the page's window, and its
    messages. A guess. LEAST s in any case: so long a chat may take to connect and bring what is new. END is hard."""

    LEAST, IDLE_FOR = 40, 10                    # s
    EVERY, IDLE = 2.0, 0.02                     # s between two looks; the part of a processor below which it rests

    def __init__(self, start, longest, sooner=True, slowness=1.0):
        self.start, self.end, self.last, self.sooner = start, start + longest, start, sooner
        self.used, self.seen, self.idle = None, start, self.IDLE * slowness

    def look(self, used, when):
        """USED: seconds of processor its processes have used up to now; None when they cannot be told from others."""
        if used is not None and self.used is not None and when > self.seen and (used - self.used) / (when - self.seen) > self.idle:
            self.last = when
        self.used, self.seen = used, when

    def message(self, when):
        self.last = when

    def cut_short(self):
        """Was it still at work when its time was over?"""
        return self.sooner and self.last > max(self.start, self.end - self.IDLE_FOR)

    def left(self, when):
        """Seconds until it is over (0: now), as far as can be said."""
        if not self.sooner:
            return max(0, self.end - when)
        return max(0, min(self.end, max(self.start + self.LEAST, self.last + self.IDLE_FOR)) - when)


class Count:
    """The number in the title of a window that is put away, over time: news when there are more than before; a title that
    blinks ("(1) Chat", "Ann wrote") is one, fewer count after a minute."""

    def __init__(self, known=0):
        self.known, self.fewer, self.since = known, None, 0.0

    def title(self, title, when):
        """The number to tell of, or 0."""
        now = count_of(title)
        if self.fewer is not None and when - self.since > 60:
            self.known, self.fewer = self.fewer, None
        if self.known < 0:
            self.known = now
        elif now > self.known:
            self.known, self.fewer = now, None
            return now
        elif now < self.known:
            if self.fewer is None:
                self.since = when
            self.fewer = now
        else:
            self.fewer = None
        return 0


SIGN_IN_TITLE = ("sign in", "log in", "login", "sign-in", "log-in", "anmelden", "masuk")


def title_says(title, url):
    """What a window's title gives away of its page, when that is all there is: SIGNED_OUT ("Sign in to your account"),
    UNREACHABLE (Brave's own page for a site it cannot reach is called by the host), or OK. A guess."""
    from urllib.parse import urlsplit
    title = (title or "").strip().lower()
    if title.startswith(SIGN_IN_TITLE):
        return SIGNED_OUT
    if title and title == (urlsplit(url).hostname or "").lower():
        return UNREACHABLE
    return OK


# ----------------------------------------------- the browser has gone --
class Comebacks:
    """How often a browser that crashed is started again by itself: at most MOST times in WITHIN s."""

    MOST, WITHIN = 2, 600

    def __init__(self):
        self.times = []

    def may(self, when):
        self.times = [t for t in self.times if 0 <= when - t < self.WITHIN]
        if len(self.times) >= self.MOST:
            return False
        self.times.append(when)
        return True


# --------------------------------------------------------- is it there? --
def count_of(title):
    """How many unread a title names at its beginning: "(3) Chat", "Inbox (12) - Mail"; 0 without one. A year is none."""
    import re
    title = (title or "").strip()[:80]
    found = re.match(r"\((\d{1,4})\+?\)", title) or re.match(r"[^\W\d]+ \((\d{1,4})\+?\)\s*[-–—|·•]", title)
    count = int(found.group(1)) if found else 0
    return 0 if 1900 <= count < 2100 else count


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
