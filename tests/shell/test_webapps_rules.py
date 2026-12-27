"""Web Apps: when a check runs, when it is over, what of its messages is told
(kitewebapps/rules.py, words.py). Nothing but logic."""
import webapps_common  # noqa: F401
from kitewebapps import rules as R
from kitewebapps import store, words
from kiteshell import checkin

NOON = 1_800_000_000                    # on the shared grid (a multiple of 3600)


def app(**more):
    return dict(store.DEFAULTS, id="chat1", name="Chat", url="https://chat.example.org/", background=store.TIMES, created=NOON - 9999, allowed="default/Default", **more)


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
    # what nobody may do unseen, not even for a person who asks for it
    for moment, why in ((now(is_brave=False), R.NOT_BRAVE), (now(able=False), R.NEW_SESSION), (now(asks=True), R.ASKS), (now(person=False), R.PERSON)):
        assert R.reason(app(), moment) == R.reason(app(), moment, asked=True) == why and words.REASON[why]
    silent = dict(app(), allowed="")
    assert R.reason(silent, now()) == R.reason(silent, now(), asked=True) == R.NOT_SAID and words.REASON[R.NOT_SAID]
    assert R.reason(dict(app(), brave="Profile 1"), now()) == R.reason(dict(app(), profile="work1"), now()) == R.NOT_SAID    # said elsewhere
    assert R.reason(silent, now(window=True)) == R.WINDOW
    # a person who presses Check now has decided about the money and the battery, not about what is impossible
    assert R.reason(app(saver="off"), now(metered=True, saving=True), asked=True) is None
    assert R.reason(app(), now(locked=True), asked=True) == R.KEYRING and R.reason(app(), now(window=True), asked=True) == R.WINDOW


def moment(a, age):
    """When APP is looked at, its last round having begun AGE s before NOON."""
    wait, window = R.due(a, age)
    return checkin.snap(NOON + wait, window)


def test_checks_share_the_moments_of_the_rest_of_the_desktop():
    for minutes in (15, 30, 60):
        a = app(every=minutes)
        assert moment(a, -3) == NOON + minutes * 60, minutes        # the last one began a little late: on the grid again
        wait, window = R.due(a, 200)
        assert moment(a, 200) in (NOON + minutes * 60, NOON + wait + window)
    assert NOON + 240 <= moment(app(every=5), 0) <= NOON + 300
    assert R.due(app(every=5), 99999)[0] == 0


def test_battery_saver_is_twice_as_rare_and_a_connection_ends():
    assert R.interval(app(every=15), True) == 1800 and R.interval(app(every=15)) == 900
    a = app(every=15)
    assert R.is_due(a, 900) and not R.is_due(a, 900, saving=True) and R.is_due(a, 1800, saving=True)
    assert not R.is_due(dict(a, background=store.ALWAYS), 9999) and not R.is_due(dict(a, background=store.OFF), 9999)
    # nobody has chosen: what suits each way; chosen: that
    always = dict(a, background=store.ALWAYS)
    assert R.reason(always, R.Now(saving=True)) == R.SAVER and R.reason(a, R.Now(saving=True)) is None
    assert R.reason(dict(always, saver="rare"), R.Now(saving=True)) is None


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


# ---- is a check over? (judged from outside)
def test_a_check_has_its_least_time_and_ends_when_nothing_works_any_more():
    q = R.Quiet(0.0, 180)
    used = 0.0
    for t in range(0, 100, 2):
        used += 1.0 if t < 60 else 0.001                            # it works for a minute
        q.look(used, float(t))
        if q.left(float(t)) == 0:
            break
    assert 66 <= t <= 70
    for slowness, over in ((1.0, False), (4.0, True)):              # 5 % of a slow processor is little
        q = R.Quiet(0.0, 180, slowness=slowness)
        for t in range(0, 62, 2):
            q.look(t * 0.05, float(t))
        assert (q.left(60.0) == 0) is over
    q = R.Quiet(0.0, 180)                                           # its processes cannot be told from others
    q.look(None, 10.0)
    assert q.left(10.0) == R.Quiet.LEAST - 10 and q.left(40.0) == 0
    q.message(39.0)                                                 # a message: more may follow
    assert q.left(40.0) == 9.0


def test_the_persons_time_is_a_hard_limit():
    for longest in (store.SHORTEST, 30, 180, store.LONGEST):
        q = R.Quiet(100.0, longest)
        t = used = 0
        while q.left(100.0 + t) > 0:                                # a page that never rests
            t, used = t + 1, used + 1
            q.look(float(used), 100.0 + t)
            q.message(100.0 + t)
        assert t == longest and q.cut_short()
    q = R.Quiet(0.0, 300, sooner=False)                             # and with the switch off it is the whole of it
    assert q.left(1.0) == 299 and q.left(299.0) == 1 and q.left(300.0) == 0
    assert not q.cut_short()
    q = R.Quiet(0.0, 15)                                            # a short time is no sign of a busy page
    q.look(1.0, 2.0)
    q.look(2.0, 4.0)
    assert q.left(15.0) == 0 and not q.cut_short()


def test_a_rest_goes_by_the_round():
    assert R.rest(100, False) == 100 and R.rest(100, True) == 300
    a = app(every=5)
    others = [(dict(a, id=str(n)), 70) for n in range(4)]
    assert R.pace(a, others[:1], False) == (70, 300)                    # one chat: as chosen
    took, real = R.pace(a, others, True)
    assert took == 280 and 1115 <= real <= 1125                         # four: a quarter of the time on battery
    assert 555 <= R.pace(a, others, False)[1] <= 565
    slow = [(a, 70)] + [(dict(app(every=60), id="x"), 70)] * 2                # what is asked rarely takes little of it
    assert R.pace(a, slow, True)[1] < 340 and R.pace(slow[1][0], slow, True)[1] == 3600
    assert R.pace(a, [], True) == (R.USUAL, 300)
    # with the switch off a check takes the whole time, whatever it took before; never more than that with it on
    whole = dict(a, sooner=False, close_after=300)
    assert R.pace(whole, [(whole, 20)], False) == (300, 600) and R.pace(whole, [(whole, 20)], True)[1] == 1200
    assert R.expected(dict(a, close_after=30), 70) == 30 and R.expected(dict(a, close_after=30), 0) == 30


def test_the_page_counts_with_the_chosen_time():
    a = dict(app(every=5), sooner=False, close_after=300)
    text = words.explained(a, 20, 300, 600, 1200)
    assert "about 5 minutes" in text and "every 20 minutes on battery" in text


def test_the_page_says_what_comes_of_it():
    a = app(every=5)
    few = words.explained(app(every=15), 21, 21, 900, 900)
    assert "little power" in few and "With these apps" not in few
    much = words.explained(a, 70, 280, 560, 1120)
    assert "With these apps a check takes about 5 minutes, so each is looked at about every 19 minutes on battery and every 9 on mains." in much
    assert "little power" not in words.explained(a, 70, 70, 300, 300) and "about a quarter of the time" in words.explained(a, 70, 70, 300, 300)
    assert "power" in words.better_connected(a, 70) and "memory" in words.better_connected(a, 70)
    assert words.better_connected(app(every=15), 70) is None and words.better_connected(a, 21) is None
    assert R.usual(state(), 60) == 60 and R.usual(state(usual=60), 90) == 70


def test_the_number_in_a_title():
    for title, count in (("(3) Chat", 3), ("(12+) WhatsApp", 12), ("Inbox (4) - a@example.org - Mail", 4), ("Chat", 0), ("", 0), (None, 0),
                         ("Report (2024) - Archive", 0), ("Episode (3)", 0), ("About (12) monkeys", 0), ("(x) Chat", 0), ("((3)) Chat", 0)):
        assert R.count_of(title) == count, title


def test_a_number_that_rises_is_news_and_one_that_blinks_is_not():
    c = R.Count(2)
    assert [c.title(t, n) for n, t in enumerate(("(2) Chat", "(3) Chat", "Ann wrote", "(3) Chat", "Ann wrote", "(4) Chat"))] == [0, 3, 0, 0, 0, 4]
    assert c.title("Chat", 10) == 0 and c.title("(1) Chat", 20) == 0 and c.title("(1) Chat", 71) == 0
    assert c.title("(2) Chat", 72) == 2                                 # read a minute ago: this one is new
    c = R.Count(-1)                                                     # nobody knows what there was
    assert c.title("(5) Chat", 0) == 0 and c.title("(6) Chat", 1) == 6


def test_what_a_title_gives_away():
    url = "https://chat.example.org/inbox"
    for title in ("Sign in to your account", "Log in | Chat", "Login - Chat", "Sign In"):
        assert R.title_says(title, url) == R.SIGNED_OUT, title
    for title in ("Chat", "(2) Inbox", "", None, "How to sign in", "chat.example.org_/inbox"):
        assert R.title_says(title, url) == R.OK, title
    assert R.title_says("chat.example.org", url) == R.UNREACHABLE


def test_no_loop_of_coming_back():
    c = R.Comebacks()
    assert [c.may(t) for t in (0, 100, 200, 599, 601, 699, 701)] == [True, True, False, False, True, False, True]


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


def test_nothing_new_is_said_only_of_a_site_that_can_tell():
    a = app()
    assert words.asked(a, "", state(result=R.OK, proved=True, took=40))[0] == "Nothing new from Chat"
    title, text = words.asked(a, "", state(result=R.OK, took=40))
    assert title == "Chat showed no message" and "signed in" in text
    assert words.asked(a, "", state(result=R.LIMIT, proved=True, took=180))[0] == "Chat showed no message"
    assert words.asked(a, "", state(result=R.OK, proved=True, count=3))[0] == "3 unread in Chat"
    assert "sign-in" in words.asked(a, "", state(result=R.SIGNED_OUT, proved=True))[0]


def test_a_connections_line():
    def clock(when):
        return "%d:00" % when
    line = state(running="stay", started=3, when=5, result=R.OK)
    assert words.connected(line, clock) == "Connected since 5:00" and words.connected(state(), clock) == "Not connected now"
    for result in (R.UNREACHABLE, R.SIGNED_OUT):
        assert "Connected" not in words.connected(dict(line, result=result), clock)


# ---- words
def test_the_last_checks_line():
    def clock(_when):
        return "14:02"
    assert words.last_check(state(), clock) == "Not checked yet"
    assert words.last_check(state(when=5), clock) == "Open until 14:02"
    assert words.last_check(state(when=5, took=25.4, result=R.OK), clock) == "Last check 14:02, 25 seconds"
    assert words.last_check(state(when=5, took=1, messages=1, result=R.OK), clock) == "Last check 14:02, 1 second, 1 message"
    assert words.last_check(state(when=5, took=180, result=R.LIMIT), clock) == "Last check 14:02, 3 minutes. It took all its time"
    assert words.every(60) == "hour" and words.every(5) == "5 minutes" and words.seconds(61) == "1 minute 1 second"


def test_a_time_of_ones_own():
    import pytest
    for text, seconds in (("45 seconds", 45), ("45s", 45), ("2 min", 120), ("2", 120), ("1:30", 90), ("1.5 minutes", 90), ("1,5 min", 90), ("90", 90),
                          ("15 s", 15), ("30 minutes", 1800), ("30", 1800), ("1800 s", 1800), ("0:15", 15), ("  3   Minutes ", 180)):
        assert words.own_time(text) == seconds, text
    for text in ("14 s", "31 min", "0", "1801 seconds", "0:14", "30:01", "999999", "0.1"):
        with pytest.raises(ValueError, match="15 seconds to 30 minutes"):
            words.own_time(text)
    for text in ("", None, "soon", "-5", "1:75", "5 hours", "1e3", "٣ min", "nan", "1 2"):
        with pytest.raises(ValueError, match="like 45 seconds"):
            words.own_time(text)
    for seconds in store.CLOSE_AFTER:
        assert words.own_time(words.seconds(seconds)) == seconds        # what is offered can be typed


def test_a_name_that_no_other_app_has():
    name = words.name_for
    assert name("Outlook", "https://o.example/mail/", None, []) == "Outlook"
    assert name("Outlook", "https://o.example/calendar/", None, ["outlook"]) == "Outlook (Calendar)"
    assert name("Outlook", "https://o.example/mail/0/", "Work", ["Outlook"]) == "Outlook (Work)"
    assert name("Outlook", "https://o.example/mail/0/", "Work", ["Outlook", "Outlook (Work)"]) == "Outlook (Mail)"
    assert name("Chat", "https://o.example/", None, ["Chat", "Chat 2"]) == "Chat 3"


def test_the_history_is_spoken_of_where_it_is_the_persons():
    assert "history" in words.explained(app(every=15), 41, 41, 900, 900)
    assert "history" not in words.explained(dict(app(every=15), profile="work1"), 41, 41, 900, 900)
