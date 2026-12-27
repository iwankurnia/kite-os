"""Web Apps: when a check runs, when it is over, what of its messages is told
(kitewebapps/rules.py, words.py). Nothing but logic."""
import webapps_common  # noqa: F401
from kitewebapps import rules as R
from kitewebapps import store, words
from kiteshell import checkin

NOON = 1_800_000_000                    # on the shared grid (a multiple of 3600)


def app(**more):
    return dict(store.DEFAULTS, id="chat1", name="Chat", url="https://chat.example.org/", background=store.TIMES, created=NOON - 9999, **more)


def state(**more):
    return dict(store.STATE, **more)


def test_what_stands_in_the_way():
    now = R.Now
    assert R.reason(app(), now()) is None
    for moment, why in ((now(browser=False), R.NO_BROWSER), (now(window=True), R.WINDOW), (now(portal=True), R.SIGN_IN), (now(online=False), R.OFFLINE),
                        (now(locked=True), R.KEYRING), (now(metered=True), R.METERED)):
        assert R.reason(app(), moment) == why and words.REASON[why]
    assert R.reason(app(metered=True), now(metered=True)) is None
    assert R.reason(app(), now(saving=True)) is None and R.reason(app(saver="off"), now(saving=True)) == R.SAVER
    # a person who presses Check now has decided about the money and the battery, not about what is impossible
    assert R.reason(app(saver="off"), now(metered=True, saving=True), asked=True) is None
    assert R.reason(app(), now(locked=True), asked=True) == R.KEYRING and R.reason(app(), now(window=True), asked=True) == R.WINDOW


def test_checks_share_the_moments_of_the_rest_of_the_desktop():
    for minutes in (15, 30, 60):
        a = app(every=minutes)
        when, window = R.due(a, state(when=NOON + 3))               # the last one began a little late
        assert checkin.snap(when, window) == NOON + minutes * 60, minutes       # and the next is on the grid again
        two = R.due(a, state(when=NOON - 200))                      # another app, begun earlier
        assert checkin.snap(*two) in (NOON + minutes * 60, two[0] + two[1])
    when, window = R.due(app(every=5), state(when=NOON))
    assert NOON + 240 <= checkin.snap(when, window) <= NOON + 300


def test_battery_saver_is_twice_as_rare():
    assert R.interval(app(every=15), True) == 1800 and R.interval(app(every=15)) == 900
    a, s = app(every=15), state(when=NOON)
    assert R.is_due(a, s, NOON + 900) and not R.is_due(a, s, NOON + 900, saving=True) and R.is_due(a, s, NOON + 1800, saving=True)
    assert not R.is_due(dict(a, background=store.ALWAYS), s, NOON + 9999) and not R.is_due(dict(a, background=store.OFF), s, NOON + 9999)


def test_a_clock_put_back_does_not_stop_the_checks():
    assert R.is_due(app(), state(when=NOON + 86400), NOON)


def test_three_in_a_row_are_told_once():
    s, told = state(), []
    for result in (R.UNREACHABLE, R.UNREACHABLE, R.CUT, R.OPENED, R.UNREACHABLE, R.UNREACHABLE, R.SIGNED_OUT):
        s, tell = R.after(s, result, NOON)
        told.append(tell)
    assert told == [False, False, False, False, True, False, False]
    s, tell = R.after(s, R.OK, NOON)
    assert not tell and s["failed"] == 0 and not s["told"]
    title, text = words.failing(app(), R.SIGNED_OUT)
    assert title == "Chat wants you to sign in again" and text


# ---- quiet
def quiet(longest=180):
    return R.Quiet(0.0, longest)


def test_a_page_that_loads_and_is_done():
    q = quiet()
    q.begin(1, "GET", "https://a/", 0.1)
    q.done(1, 2.0, 30_000)
    assert q.left(2.0) == R.MINIMUM - 2.0                           # twenty seconds at least
    q.begin(2, "GET", "https://a/list", 15.0)
    q.done(2, 16.0, 50_000)
    assert q.left(20.0) == 6.0 and q.left(26.0) == 0 and q.bytes == 80_000


def test_a_message_gives_it_more_time():
    q = quiet()
    q.message(19.0)
    assert q.left(20.0) == 9.0


def test_what_only_waits_for_news_does_not_count():
    q = quiet()
    q.begin("stream", "GET", "https://a/events", 1.0, stream=True)
    q.begin("poll", "GET", "https://a/wait?after=7", 1.0)              # an answer that is held back until there is news
    assert q.loading(5.0) and not q.loading(R.WAITING + 1.1)
    assert q.left(20.0) == 0
    for n in range(40):                                             # every second the same small question
        q.begin(n, "GET", "https://a/new?t=%d" % n, float(n))
        q.done(n, n + 0.05, 40)
        if q.left(n + 0.1) == 0:
            break
    assert n <= 22


def test_a_page_that_never_gets_quiet_is_ended():
    q, t = quiet(60), 0.0
    while q.left(t) > 0:
        q.begin(t, "GET", "https://a/%s" % t, t)
        q.done(t, t + 0.1, 9000)
        t += 0.5
        assert t < 61
    assert t >= 60
    q = quiet(60)                                                   # nor does one that hangs hold it for ever
    q.begin(1, "GET", "https://a/", 0.0)
    assert 0 < q.left(5.0) <= 15 and q.left(21.0) == 0


def test_the_same_address_with_much_in_it_counts():
    """One address for everything (GraphQL): what is large is not a question for news."""
    q = quiet()
    for n in range(12):
        q.begin(n, "POST", "https://a/graphql", n * 2.0)
        q.done(n, n * 2.0 + 0.5, 60_000)
    assert q.left(23.0) > 5


# ---- messages
def test_a_greeting_that_comes_every_time_is_quiet_the_second_time():
    m = R.Messages(0.0)
    assert m.take(("", "3 new messages", ""), 2.0) == "show"
    again = R.Messages(1000.0, m.greeted())
    assert again.take(("", "3 new messages", ""), 1002.0) == "quiet"
    assert again.take(("", "4 new messages", ""), 1003.0) == "show"
    assert again.take(("", "3 new messages", ""), 1100.0) == "show"       # said later: that is a message
    third = R.Messages(2000.0, again.greeted())
    assert third.take(("", "3 new messages", ""), 2001.0) == "quiet"       # it goes on greeting


def test_no_site_can_cover_the_screen():
    m = R.Messages(0.0)
    got = [m.take(("", "Spam %d" % n, ""), 1.0 + n / 100) for n in range(500)]
    assert got.count("show") == R.Messages.MANY and m.take(("", "later", ""), 90.0) == "show" and len(m.greeted()) <= 30


def test_does_it_ask_who_one_is():
    start = "https://chat.example.org/inbox"
    for end in ("https://chat.example.org/login?next=/inbox", "https://accounts.google.com/v3/x", "https://login.microsoftonline.com/common/oauth2",
                "https://chat.example.org/users/sign_in", "https://chat.example.org/auth/realms"):
        assert R.looks_signed_out(start, end), end
    assert not R.looks_signed_out("https://bank.example/", "https://bank.example/accounts/overview")
    for end in (start, start + "/", "https://chat.example.org/inbox/7", "https://chat.example.org/t/author/login-problems", "about:blank"):
        assert not R.looks_signed_out(start, end), end
    assert not R.looks_signed_out("https://a.example/login", "https://a.example/login")


# ---- words
def test_the_last_checks_line():
    def clock(_when):
        return "14:02"
    assert words.last_check(state(), clock) == "Not checked yet"
    assert words.last_check(state(when=5), clock) == "Open until 14:02"
    assert words.last_check(state(when=5, took=25.4, bytes=1_230_000, result=R.OK), clock) == "Last check 14:02, 25 seconds, 1.2 MB"
    assert words.last_check(state(when=5, took=1, bytes=300, messages=1, result=R.OK), clock) == "Last check 14:02, 1 second, 1 KB, 1 message"
    assert words.last_check(state(when=5, took=180, result=R.LIMIT), clock) == "Last check 14:02, 3 minutes. It took all its time"
    assert words.every(60) == "hour" and words.every(5) == "5 minutes" and words.seconds(61) == "1 minute 1 second"
