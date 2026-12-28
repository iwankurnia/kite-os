"""The picture of the day (the KiteOS extra kite-daily-picture): where its
files are and what they say. No GTK, no network. The shell, Settings, the lock
screen and the extra's own program read them here.

    shell.ini [kite-shell] daily_picture    "true": switched on (Settings > Appearance)
    ~/.local/share/kite/daily/
        ID.jpg          the pictures: those of the last eight days that were shown
        feed.json       written by kite-daily-picture: {"pictures": [{"id", "title", "place", "credit", "link",
                        "began"}], the newest first; "next": when to look again (unix time)}
        state.json      written by the shell: {"shown": ID of the picture on the desktop, "newest": the newest one
                        when it was put up, "before": the wallpaper that was there when it was
                        switched on,
                        "hidden": IDs the person does not want to see}

One writer for each file, so neither can lose what the other wrote.
"""
import json
import os
import re
import tempfile

KEY = "daily_picture"
PROGRAM = os.environ.get("KITE_DAILY_PICTURE", "/usr/lib/kite/daily/kite-daily-picture")
ID = re.compile(r"[A-Za-z0-9_-]{1,120}")
HIDDEN_KEPT = 200                       # (Bing's pictures come back after a year or more)
WORDS = ("title", "place", "credit", "link")


def installed():
    return os.access(PROGRAM, os.X_OK)


def is_id(value):
    return isinstance(value, str) and ID.fullmatch(value) is not None


def folder():
    base = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "kite", "daily")


def picture_path(ident):
    return os.path.join(folder(), ident + ".jpg")


def ident_of(path):
    """The ID of the picture of the day that PATH is, or None for any other file."""
    if not isinstance(path, str) or os.path.dirname(path) != folder() or not path.endswith(".jpg"):
        return None
    ident = os.path.basename(path)[:-4]
    return ident if is_id(ident) else None


def is_ours(path):
    """PATH is a picture of the day, or was one: of an account whose home was elsewhere (a backup put back)."""
    return ident_of(path) is not None or (
        isinstance(path, str) and path.endswith(".jpg") and is_id(os.path.basename(path)[:-4]) and
        os.path.dirname(path).endswith("/kite/daily") and not os.path.exists(path))


# ---------------------------------------------------------------- the files --
def _read(name):
    try:
        with open(os.path.join(folder(), name), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def _write(name, data):
    os.makedirs(folder(), mode=0o700, exist_ok=True)
    fd, new = tempfile.mkstemp(prefix="." + name, dir=folder())
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1, ensure_ascii=False)
        os.replace(new, os.path.join(folder(), name))
    except BaseException:
        os.unlink(new)
        raise


def read_feed():
    """(the pictures, when to look again); ([], 0) before the first look or when the file is damaged."""
    data = _read("feed.json")
    listed = data.get("pictures")
    found = []
    for one in listed if isinstance(listed, list) else []:
        if isinstance(one, dict) and is_id(one.get("id")):
            found.append(dict({w: one[w] if isinstance(one.get(w), str) else "" for w in WORDS}, id=one["id"]))
    after = data.get("next")
    return found, after if type(after) in (int, float) and 0 <= after < 1 << 40 else 0


def write_feed(found, after):
    _write("feed.json", {"pictures": found, "next": after})


def read():
    data = _read("state.json")
    hidden = data.get("hidden")
    return {"shown": data["shown"] if is_id(data.get("shown")) else None,
            "newest": data["newest"] if is_id(data.get("newest")) else None,
            "before": data["before"] if isinstance(data.get("before"), str) else None,
            "hidden": [i for i in hidden if is_id(i)] if isinstance(hidden, list) else []}


def write(state):
    _write("state.json", dict(state, hidden=state["hidden"][-HIDDEN_KEPT:]))


# ------------------------------------------------------------- which picture --
def wanted(found, state):
    return [p for p in found if p["id"] not in state["hidden"]]


def first(found, state):
    """The newest picture that the person has not sent away, or None."""
    return next(iter(wanted(found, state)), None)


def choose(found, state):
    """The picture that should be up: a new one when there is one, else the one that is (an older one that was asked
    for with Next picture stays until tomorrow's)."""
    newest = first(found, state)
    if newest is None:
        return None
    if state["shown"] and newest["id"] == state["newest"]:
        for one in wanted(found, state):
            if one["id"] == state["shown"]:
                return one
    return newest


def after(found, state):
    """The one after the picture that is up: a day older, and from the oldest to the newest again. None: no other."""
    row = [p["id"] for p in wanted(found, state)]
    if state["shown"] in row:
        at = row.index(state["shown"]) + 1
        row = row[at:] + row[:at - 1]
    elif state["shown"] in [p["id"] for p in found]:            # (it has just been sent away: the one after its place)
        ids = [p["id"] for p in found]
        at = ids.index(state["shown"])
        row = [i for i in ids[at + 1:] + ids[:at] if i in row]
    return next((p for p in found if row and p["id"] == row[0]), None)


# ----------------------------------------------------------------- its words --
def about(path):
    """The feed's words about the picture PATH, or None when it is no picture of the day."""
    ident = ident_of(path)
    if ident is None:
        return None
    return next((p for p in read_feed()[0] if p["id"] == ident), None)


def lines(one, between=" · "):
    """(what it is called, where it is and who took it) to show: either may be empty."""
    if not one:
        return "", ""
    return one["title"], between.join(w for w in (one["place"], one["credit"]) if w)
