"""What is said to a person about web apps, in one place."""
from . import fetch, rules, store

BACKGROUND = ((store.OFF, "Off"), (store.TIMES, "Now and then"), (store.ALWAYS, "Stay connected"))

EXPLAINED = {
    store.OFF: "Closed is closed: messages come only while its window is open.",
    store.TIMES: "KiteOS opens it for a moment where you do not see it, so that it can tell you what is new. Messages come a "
                 "little later.",
    store.ALWAYS: "Messages come at once, and it opens at once. When you close its window it goes on where you do not see it, "
                  "which takes memory and a little power all the time.",
}

OFTEN = "KiteOS opens it for a moment where you do not see it, so that it can tell you what is new."
HISTORY = "Each check is in Brave's history, and “Reopen closed tab” may open the app. Stay connected does without."
CONNECT_INSTEAD = ("%s takes %s for each check. To stay connected takes about as much power as looking so often, and its messages "
                   "come at once. It keeps its memory for that.")
CHATTY = 40                     # s: what takes so long has a chat's open connection


def about(seconds):
    """"about 6 minutes", "about 40 seconds"."""
    return "about %d seconds" % (round(seconds / 10) * 10 or 10) if seconds < 90 else "about " + minutes(round(seconds / 60))


def explained(app, usual, takes, mains, battery):
    """What the page says of a way to look: USUAL seconds a check of APP takes (0: not known); TAKES: a round of all apps;
    MAINS and BATTERY: how long it really is between two looks at APP."""
    if app["background"] != store.TIMES:
        return EXPLAINED[app["background"]]
    step, usual = rules.interval(app), rules.expected(app, usual)
    part = usual / max(step, battery)
    text = [OFTEN, "That takes little power, and messages come a little later." if part <= .05 else
            "One check takes %s, so it runs %s of the time." % (about(usual), "about a %s" % (
                "tenth" if part < .15 else "sixth" if part < .22 else "quarter"))]
    if battery > step * 1.2:
        real = "every %d minutes on battery" % round(battery / 60)
        if mains > step * 1.2:
            real += " and every %d on mains" % round(mains / 60)
        text.append("With these apps a check takes %s, so each is looked at about %s." % (about(takes), real))
    if app["profile"] == store.DEFAULT:
        text.append(HISTORY)
    return " ".join(text)


def better_connected(app, usual):
    """The hint for an app that is asked so often, and so long each time, that a connection costs less; or None."""
    if app["background"] == store.TIMES and usual >= CHATTY and usual / rules.interval(app) > .1:
        return CONNECT_INSTEAD % (app["name"], about(usual))
    return None


LOOK_UP = {
    fetch.ADDRESS: "This is not a web address. One looks like this: chat.example.org",
    fetch.UNREACHABLE: "This site cannot be reached. Look at the address and your connection.",
    fetch.UNSAFE: "This site has no safe connection that this computer trusts.",
    fetch.REFUSED: "The site does not say what it is called. Give the app a name yourself.",
    fetch.CIRCLES: "The site sends its visitors round in circles. It may still work as an app.",
    fetch.TOO_LARGE: "The site does not say what it is called. Give the app a name yourself.",
    fetch.NOT_A_PAGE: "This address is a file, not a page. It may still work as an app.",
}

REASON = {
    rules.WINDOW: "It is open.", rules.OFFLINE: "You are not connected.",
    rules.SIGN_IN: "The network wants you to sign in first.", rules.METERED: "Paused: this connection is paid by use.",
    rules.KEYRING: "Paused until your passwords are unlocked. Open the app once.",
    rules.SAVER: "Paused in Battery saver.", rules.NO_BROWSER: "Paused: there is no browser for it.",
    rules.NOT_BRAVE: "Paused: only Brave's windows are known to stay unseen, and it is not installed.",
    rules.NOT_SAID: "Waiting until you have said that it may send messages.",
    rules.ASKS: "It has a question for you. Open it.",
    rules.PERSON: "Paused: Brave is in use by another of its people. Choose a profile of its own for this app.",
    rules.NEW_SESSION: "KiteOS was updated. This works again after you have signed out and in.",
}


CONNECTED = "It is connected: messages come by themselves."


def asked(app, why, state):
    """(title, text) for somebody who asked for a check in Start or on the taskbar, when no message says it."""
    if why:
        return "%s was not looked at" % app["name"], why
    if state["result"] == rules.UNREACHABLE:
        return "%s cannot be reached" % app["name"], "Look at your connection, or try again later."
    if state["result"] == rules.SIGNED_OUT:
        return "%s asks for your sign-in" % app["name"], "Open it and sign in: then KiteOS can look for messages."
    if state["count"] > 0:
        return "%d unread in %s" % (state["count"], app["name"]), "As before: no new message came."
    if state["proved"] and state["result"] == rules.OK:
        return "Nothing new from %s" % app["name"], ""
    # Never anything heard from it: whether anybody is signed in there, or whether it tells at all, is not known.
    return "%s showed no message" % app["name"], "It was looked at for %s. If you are not signed in there, open it and do so." % seconds(state["took"])


def failing(app, result):
    """(title, text) after three checks in a row that came to nothing."""
    if result == rules.SIGNED_OUT:
        return "%s wants you to sign in again" % app["name"], "Until then it cannot look for messages in the background."
    return "%s cannot be reached" % app["name"], "It did not answer three times in a row. KiteOS keeps trying."


def minutes(n):
    return "%d minute%s" % (n, "" if n == 1 else "s")


def every(n):
    """In "every ...": 15 -> "15 minutes", 60 -> "hour"."""
    return "hour" if n == 60 else minutes(n)


def seconds(took):
    took = max(1, int(round(took)))
    whole, rest = divmod(took, 60)
    return " ".join(([minutes(whole)] if whole else []) + (["%d second%s" % (rest, "" if rest == 1 else "s")] if rest else []))


def last_check(state, clock):
    """"Last check 14:02, 25 seconds": the state's line; CLOCK(unix time) writes the time."""
    if not state["when"]:
        return "Not checked yet"
    if not state["result"]:                     # nothing was checked: its window was closed then
        return "Open until %s" % clock(state["when"])
    line = "Last check %s, %s" % (clock(state["when"]), seconds(state["took"]))
    if state["messages"]:
        line += ", %d message%s" % (state["messages"], "" if state["messages"] == 1 else "s")
    ends = {rules.UNREACHABLE: "the site could not be reached", rules.SIGNED_OUT: "it asked for your sign-in",
            rules.CUT: "it was cut off", rules.BROKEN: "it did not work", rules.ASKS: "it had a question for you", rules.LIMIT: "it took all its time"}
    return line + (". " + ends[state["result"]].capitalize() if state["result"] in ends else "")


def connected(state, clock):
    """The same for an app that stays connected."""
    if state["running"] != "stay":
        return "Not connected now" + (": its page has stopped. KiteOS opens it again." if state["result"] == rules.BROKEN else "")
    if state["result"] == rules.UNREACHABLE:
        return "The site does not answer since %s. KiteOS tries again when your connection changes." % clock(state["when"])
    if state["result"] == rules.SIGNED_OUT:
        return "Waiting for your sign-in: open the app"
    return "Connected since %s" % clock(state["when"] or state["started"])


# ------------------------------------------------------------ profiles --
DEFAULT_SAID = "Your Brave. Signed in there is signed in here."
FURTHER_SAID = "A Brave of its own, for a second account. What is signed in there counts for all its apps, and only there."
NEW_SAID = "A Brave of its own, for a second account. All apps in it share one sign-in. The first one takes more memory, each further one little."
COOKIES = "Clearing Brave's cookies signs you out here as well, also when Brave clears them by itself each time it is closed."


ALONE_SAID = "A Brave of its own, as each web app had at first. Choose Default to share your Brave's sign-ins and memory."


def said_of(profile_id, app=None):
    """What a profile is; of the page of APP, which may be alone in one that 2026.12.24 made for it."""
    if profile_id == store.DEFAULT:
        return DEFAULT_SAID
    one = store.profile(profile_id) if app is not None else None
    return ALONE_SAID if one and one["old"] and [a["id"] for a in store.in_profile(profile_id)] == [app["id"]] else FURTHER_SAID


def taken(other, profile_id):
    """An app of the same address is in that profile."""
    return "“%s” has this address in the profile “%s” already. For a second account choose another profile." % (
        other["name"], store.profile_name(profile_id))


CHOOSE = "At “Remember my decision” choose “forever”, then “Allow”."      # (in the order one meets it in Brave's question)
FIRST_OPEN = ("KiteOS looks into %s unseen only when it may send messages. Open it. When Brave asks whether it may show notifications: at "
              "“Remember my decision” choose “forever”, then “Allow”. (Some sites ask after the sign-in only, or in their settings.)")
THEN_SAY = "Did you choose “forever” and “Allow”?"
WAITS = "Waits for you: open it once"
STAYED = "Its window asks something. Answer it there, close the window, then try again."
SILENT = "Off: none are shown. While a window of Brave's own is open, they may still come in Brave's name."
KEPT = "Stays connected though it would be paused now: you have used it, and what you typed in it would be lost."


def name_for(name, url, profile, taken):
    """A name for a new app that no other has: with its PROFILE's name (None: Default) when that tells them apart, else
    with a word of its address ("Outlook (Calendar)"), else with a number."""
    from urllib.parse import unquote, urlsplit
    taken = {t.casefold() for t in taken}
    path = [clean for clean in (store.clean(unquote(p), 20) for p in urlsplit(url).path.split("/")) if len(clean) > 1 and not clean.isdigit()]
    tries = [name] + (["%s (%s)" % (name, profile)] if profile else []) + ["%s (%s)" % (name, p[:1].upper() + p[1:]) for p in reversed(path)]
    return next((t for t in tries + ["%s %d" % (name, n) for n in range(2, 99)] if t.casefold() not in taken), name)


def move(app, to, new=False):
    """(title, text, button) of the question before APP goes to the profile TO (NEW: the name of one that is not made
    yet)."""
    was = store.profile_name(app["profile"])
    there = "You sign in once more." if new else \
        "You are signed in when you are signed in there in Brave, else you sign in once more." if to == store.DEFAULT else \
        "You are signed in when another app has signed in to the same site there, else you sign in once more."
    return ("Move “%s” to “%s”?" % (app["name"], to if new else store.profile_name(to)),
            "Its window closes. %s What the site has stored in “%s” stays there, so you can move it back." % (there, was), "Move")


def asking(app, permission=False):
    """(title, text): its page asked something while nobody saw it. PERMISSION: it was Brave's own question, though a
    person had said that it is allowed."""
    if permission:
        return "%s asks for a permission" % app["name"], (
            "Open it to answer. Is it about notifications again, the last permission ended with its window. " + CHOOSE)
    return "%s has a question for you" % app["name"], "Open it to answer. Until then KiteOS does not look into it."


def stands_still(app):
    return "%s could not be opened" % app["name"], "Brave does not answer. Wait a moment, or end it in Task Manager."


def allow(app):
    """(title, text), once, when an app is opened for the first time: Brave asks, and only Brave knows the answer."""
    return "Messages from %s" % app["name"], "When Brave asks whether it may show notifications: " + CHOOSE[0].lower() + CHOOSE[1:]


# ------------------------------------------- how long a check may last --
SOONER = "This is judged from outside and can be wrong. If checks have missed messages, switch it off or give them longer."
OUT_OF_RANGE = "It can be from 15 seconds to 30 minutes."


def own_time(text):
    """What a person writes for a time ("45 s", "2 min", "1:30", "4 minutes"): seconds; ValueError with words when it is
    none, or too short or long. A bare number means minutes up to 30, else seconds."""
    import re
    text = " ".join(str(text or "").lower().replace(",", ".").split())
    found = re.fullmatch(r"(\d{1,6}(?:\.\d{1,3})?) ?(s|sec|secs|seconds?|m|min|mins|minutes?)?", text, re.ASCII)
    clock = re.fullmatch(r"(\d{1,2}):([0-5]\d)", text, re.ASCII)
    if clock:
        got = int(clock.group(1)) * 60 + int(clock.group(2))
    elif found:
        number, unit = float(found.group(1)), found.group(2) or ""
        got = round(number * 60 if unit.startswith("m") or not unit and number <= 30 else number)
    else:
        raise ValueError("Write a time like 45 seconds, 2 minutes or 1:30.")
    if not store.SHORTEST <= got <= store.LONGEST:
        raise ValueError(OUT_OF_RANGE)
    return got


# --------------------------------------------- when a browser has gone --
def brought_back(profile_id, opened, connected):
    """(title, text) after a browser that crashed was started again. OPENED, CONNECTED: the names of the apps."""
    who = "Brave" if profile_id == store.DEFAULT else "The profile “%s”" % store.profile_name(profile_id)
    text = []
    if opened:
        text.append("%s %s open again." % (names(opened), "is" if len(opened) == 1 else "are"))
    if connected:
        text.append("%s %s connected again." % (names(connected), "is" if len(connected) == 1 else "are"))
    return "%s stopped and was started again" % who, " ".join(text)


def given_up(profile_id):
    who = "Brave" if profile_id == store.DEFAULT else "The profile “%s”" % store.profile_name(profile_id)
    return "%s keeps stopping" % who, "KiteOS has started it again twice and leaves it now. Open your web apps from Start."


def names(some):
    return some[0] if len(some) == 1 else "%s and %s" % (", ".join(some[:-1]), some[-1])
