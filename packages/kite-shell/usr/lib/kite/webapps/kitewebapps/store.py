"""The web apps' records, the profiles they are in, and where everything of theirs lies. No GTK, no browser.

    ~/.config/kite/webapps/ID.json          what the person chose (DEFAULTS)
    ~/.config/kite/webapps/profiles/ID.json a further profile: its name
    ~/.local/share/kite/webapps/ID/         icon-*.png
    ~/.local/share/kite/webapps/profiles/ID/        a further profile's folder: a Brave of its own (signed in, 0700)
    ~/.cache/kite/webapps/ID/               its cache (ID: the profile's)
    ~/.local/state/kite/webapps/ID.json     the last check
    ~/.local/share/applications/kite-webapp-ID.desktop
    $XDG_RUNTIME_DIR/kite/webapps/          ID.window ("open", "away"), ID.heard (messages while it is looked at)

Each app is in one profile: DEFAULT is the person's own Brave, each other one a
Brave process with a folder of its own that all its apps share. In 2026.12.24
each app had a folder to itself, ID/profile: that is a profile with the app's
name now, where it lies (its record says "old").

An ID is letters and digits only: it is the one thing of an app or a profile
that gets into a command line and a file name. Whose a window is says its app
id, which Chromium makes of the address it began with and its profile's folder:
"brave-chat.example.org__room_7-kite-work1a2b" (window_class, find).
"""
import json
import os
import re
import secrets
import shutil
import tempfile
import time
import unicodedata

PREFIX = "kite-webapp-"
PROGRAM = "/usr/lib/kite/webapps/kite-webapp"
ID = re.compile(r"[a-z0-9]{4,24}")
FOLDER = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,60}")
BROWSERS = re.compile(r"(?:brave|chrome|chromium|msedge|vivaldi)-", re.I)

DEFAULT = "default"                     # the profile that is the person's own Brave
OFF, TIMES, ALWAYS = "off", "times", "always"
EVERY = (5, 15, 30, 60)                 # minutes between checks
CLOSE_AFTER = (30, 60, 120, 180, 300, 600)      # seconds after which a check is closed: offered; any other from ... to
SHORTEST, LONGEST, USUAL_TIME = 15, 1800, 180
SAVER = ("", "rare", "off")             # in Battery saver: as suits it (rules.saver), twice as rare, or not at all
DEFAULTS = {
    "name": "", "url": "", "scope": "", "colour": "", "created": 0,
    "icon": "", "icon_kind": "letter",  # a file of ours or a name of the theme's; theme, site, own, letter
    "profile": DEFAULT,                 # (a record of 2026.12.24 does not say: one of its own, see load())
    "allowed": "",                      # where a person has said that it may send messages (where()): nothing unseen before
    "brave": "Default",                 # the person's own Brave has several persons, perhaps: the one it was added as
    "background": OFF, "every": 15, "close_after": USUAL_TIME, "sooner": True, "saver": "", "metered": False,
    "notifications": True, "looked_up": True,
}
_CHOICES = {"background": (OFF, TIMES, ALWAYS), "every": EVERY, "saver": SAVER,
            "icon_kind": ("theme", "site", "own", "letter")}


def _base(variable, *default):
    return os.environ.get(variable) or os.path.join(os.path.expanduser("~"), *default)


def config_dir():
    return os.path.join(_base("XDG_CONFIG_HOME", ".config"), "kite", "webapps")


def data_dir(ident=""):
    return os.path.join(_base("XDG_DATA_HOME", ".local", "share"), "kite", "webapps", ident).rstrip("/")


def cache_dir(ident=""):
    return os.path.join(_base("XDG_CACHE_HOME", ".cache"), "kite", "webapps", ident).rstrip("/")


def state_dir():
    return os.path.join(_base("XDG_STATE_HOME", ".local", "state"), "kite", "webapps")


def run_dir():
    return os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/run/user/%d" % os.getuid(), "kite", "webapps")


def launcher_path(ident):
    return os.path.join(_base("XDG_DATA_HOME", ".local", "share"), "applications", PREFIX + ident + ".desktop")


def is_id(text):
    return isinstance(text, str) and ID.fullmatch(text) is not None


# --------------------------------------------------------------- words --
def _can_be_seen(c):
    """Not a control or direction sign, nor half a character. What this Python does not know yet (the emoji of the next
    Unicode) can be seen, and so can what flags are made of (England's: tags after a black flag)."""
    kind, n = unicodedata.category(c), ord(c)
    return kind[0] != "C" or kind == "Cn" and n & 0xFFFE != 0xFFFE and not 0xFDD0 <= n <= 0xFDEF or \
        c in "\u200c\u200d" or 0xE0020 <= n <= 0xE007F


def clean(text, most=200):
    """TEXT from a stranger as one line: no control or direction signs, no line breaks."""
    text = "".join(" " if c.isspace() else c for c in str(text or "")[:most * 20] if c.isspace() or _can_be_seen(c))
    text = " ".join(text.split())
    return text if len(text) <= most else text[:most - 1].rstrip() + "…"


def whole(text):
    """TEXT from a stranger as it may go anywhere (a file, the bus, the screen), line breaks and all: half a character
    (sites cut previews by length, and an emoji in two) becomes a sign for it, control signs and those that turn the
    direction of what follows go."""
    text = str(text or "").encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
    return "".join(c for c in text if c in "\n\t" or not (c < " " or "\x7f" <= c < "\xa0" or c in "\u202d\u202e\ufeff"))


def new_id(name, taken=()):
    """"WhatsApp Web" -> "whatsapp3f2a": to be recognised in a list of folders."""
    base = unicodedata.normalize("NFKD", (name or "").split(" ")[0]).encode("ascii", "ignore").decode().lower()
    base = re.sub(r"[^a-z0-9]", "", base)[:16] or "app"
    while True:
        ident = base + secrets.token_hex(2)
        if ident not in taken and not os.path.exists(data_dir(ident)):
            return ident


# --------------------------------------------------------------- files --
def write(path, text, mode=0o600):
    """TEXT to PATH, whole or not at all, and only when it is another one. True when it was written."""
    text = text.encode("utf-8", "replace").decode("utf-8")      # half a character must not keep the rest from being written
    try:
        with open(path, encoding="utf-8") as f:
            if f.read() == text:
                return False
    except (OSError, ValueError):
        pass
    folder = os.path.dirname(path)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".kite-", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return True


def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def tidy(record):
    """RECORD with every key there and nothing in it that could not be."""
    out = dict(DEFAULTS)
    if "close_after" not in record and record.get("longest") in (1, 3, 5) and not isinstance(record["longest"], bool):
        record = dict(record, close_after=record["longest"] * 60)       # (2026.12.24 had minutes)
    for key, default in DEFAULTS.items():
        value = record.get(key, default)
        if key in _CHOICES:
            out[key] = value if value in _CHOICES[key] and type(value) is type(default) else default
        elif type(value) is type(default) or (isinstance(default, int) and not isinstance(default, bool)
                                              and isinstance(value, (int, float)) and not isinstance(value, bool)):
            out[key] = value
    out["name"] = clean(out["name"], 60) or "Web app"
    out["url"] = web_address(out["url"]) or ""
    if type(record.get("close_after", 0)) is not int or not SHORTEST <= out["close_after"] <= LONGEST:
        out["close_after"] = USUAL_TIME
    if not is_id(out["profile"]):
        out["profile"] = DEFAULT
    if not FOLDER.fullmatch(out["brave"]):
        out["brave"] = "Default"
    return out


def web_address(text):
    """TEXT when it is a whole http(s) address with a host in it and nothing hidden, else None."""
    from urllib.parse import urlsplit
    text = str(text or "")
    if not re.fullmatch(r"https?://[^\s\x00-\x20\x7f\"<>\\^`{|}]{1,4000}", text, re.I):
        return None
    try:
        parts = urlsplit(text)
        host, _port = parts.hostname, parts.port
    except ValueError:
        return None
    if not host or parts.username is not None or parts.password is not None or not re.fullmatch(r"[^\s/?#@%]+", host):
        return None
    return text


def load(ident):
    """The app's record, with its "id"; None when there is none that can be used."""
    if not is_id(ident):
        return None
    record = read_json(os.path.join(config_dir(), ident + ".json"))
    if not record:
        return None
    if "profile" not in record:
        record["profile"] = ident           # (2026.12.24: each had its own; migrate() writes it down)
    record = tidy(record)
    return dict(record, id=ident) if record["url"] else None


def ids():
    try:
        names = os.listdir(config_dir())
    except OSError:
        return []
    return sorted(n[:-5] for n in names if n.endswith(".json") and is_id(n[:-5]))


def every_app():
    """All records, by name."""
    return sorted(filter(None, map(load, ids())), key=lambda a: (a["name"].casefold(), a["id"]))


def save(app):
    """APP's record, and its launcher."""
    record = tidy(app)
    write(os.path.join(config_dir(), app["id"] + ".json"),
          json.dumps(record, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
    write_launcher(dict(record, id=app["id"]))
    return dict(record, id=app["id"])


def change(ident, **what):
    app = load(ident)
    return save(dict(app, **what)) if app else None


# ------------------------------------------------------------- profiles --
def _profile_file(ident):
    return os.path.join(config_dir(), "profiles", ident + ".json")


def profile(ident):
    """{"id", "name", "old", "created"} of a further profile; None when there is none (and for DEFAULT)."""
    if not is_id(ident) or ident == DEFAULT:
        return None
    have = read_json(_profile_file(ident))
    if not have:
        old = read_json(os.path.join(config_dir(), ident + ".json"))
        if not old or "profile" in old:
            return None
        have = {"name": old.get("name"), "old": True, "created": old.get("created")}
    created = have.get("created")
    return {"id": ident, "name": clean(have.get("name"), 40) or "Profile", "old": have.get("old") is True,
            "created": int(created) if isinstance(created, (int, float)) else 0}


def profiles():
    """The further ones, by name."""
    try:
        names = os.listdir(os.path.join(config_dir(), "profiles"))
    except OSError:
        names = []
    found = {n[:-5] for n in names if n.endswith(".json")} | {a["profile"] for a in every_app()}
    return sorted(filter(None, map(profile, found)), key=lambda p: (p["name"].casefold(), p["id"]))


def profile_name(ident):
    return "Default" if ident == DEFAULT else (profile(ident) or {"name": "Profile"})["name"]


def _free_name(name, but=""):
    """NAME, or "NAME 2": no two profiles are called the same, and none "Default"."""
    taken = {p["name"].casefold() for p in profiles() if p["id"] != but} | {"default"}
    name, n = clean(name, 40) or "Profile", 1
    out = name
    while out.casefold() in taken:
        n += 1
        out = "%s %d" % (name[:36], n)
    return out


def save_profile(one):
    write(_profile_file(one["id"]), json.dumps({k: one[k] for k in ("name", "old", "created")}, ensure_ascii=False, sort_keys=True) + "\n")
    return one


def new_profile(name):
    name = _free_name(name)
    return save_profile({"id": new_id(name, [p["id"] for p in profiles()] + [DEFAULT]), "name": name, "old": False, "created": int(now())})


def rename_profile(ident, name):
    one = profile(ident)
    if one is not None and clean(name, 40):
        save_profile(dict(one, name=_free_name(name, but=ident)))


def profile_dir(ident):
    """The folder of a further profile."""
    one = profile(ident)
    return os.path.join(data_dir(ident), "profile") if one and one["old"] else data_dir(os.path.join("profiles", ident))


def profile_folder(ident):
    """What the profile is called in its folder: the end of its windows' app ids."""
    one = profile(ident)
    return (PREFIX if one and one["old"] else "kite-") + ident


def in_profile(ident, apps=None):
    return [a for a in (every_app() if apps is None else apps) if a["profile"] == ident]


def migrate():
    """What 2026.12.24 made: each app's folder becomes a profile with the app's name. Again and again does no harm. The
    ids of those apps."""
    moved = []
    for ident in ids():
        record = read_json(os.path.join(config_dir(), ident + ".json"))
        if not record or "profile" in record:
            continue
        app = load(ident)
        if app is None:
            continue
        one = profile(ident)
        save_profile(dict(one, name=_free_name(app["name"], but=ident)))
        save(dict(app, allowed=where(app)))     # (KiteOS had allowed it itself, in the app's own folder)
        note(ident, opened=True)
        moved.append(ident)
    return moved


# ------------------------------------------------------------- launcher --
def _value(text):
    """TEXT as a value in a .desktop file."""
    return text.replace("\\", "\\\\").replace("\n", " ").replace("\t", " ").replace("\r", " ")


def where(app):
    """The profile, and the person in it, that a site's permissions are kept for."""
    return app["profile"] + ("/" + app["brave"] if app["profile"] == DEFAULT else "")


def may_send(app):
    """Has a person said, where the app is now, that it may send messages? Before that no window of it is opened unseen: a
    site asks for it by itself, nobody answers, and after the fourth time Brave refuses it for a week."""
    return app["allowed"] == where(app)


def _place(url):
    """(host, path) as Chromium writes them into a window's app id. No port: two sites of one host look the same."""
    from urllib.parse import quote, urlsplit
    parts = urlsplit(url)
    path = quote(parts.path or "/", safe="%/:@!$&'()*+,;=~-._\"<>?|\\")
    return (parts.hostname or "").lower(), re.sub(r'[\x00-\x1f"*/:<>?\\|]', "_", path)


def folder_of(app):
    """The folder of APP's profile within its Brave."""
    return app["brave"] if app["profile"] == DEFAULT else profile_folder(app["profile"])


def window_class(app, url=None):
    """The app id of a window that Brave opens for APP with --app=URL. It stays when the site leads on elsewhere."""
    from . import brave
    host, path = _place(url or app["url"])
    return "%s-%s_%s-%s" % (brave.prefix(), host, path, folder_of(app).replace(" ", "_"))


def index(apps):
    """APPS as find() wants them: [(app, host, path, the end of the app id)]."""
    return [(a,) + _place(a["url"]) + ("-" + folder_of(a).replace(" ", "_").lower(),) for a in apps]


def find(app_id, known):
    """The app a window with this app id belongs to, or None. KNOWN: index()'s. The same host and profile, and the longest
    path that the window's begins with; else any of that host. Brave's ordinary windows and the apps it has installed
    itself ("brave-<32 letters>-Default") belong to nobody."""
    head = BROWSERS.match(app_id or "")
    if head is None:
        return None
    rest, best, most = app_id[head.end():], None, -1
    for app, host, path, tail in known:
        if not rest.lower().endswith(tail) or not rest.lower().startswith(host + "__"):
            continue
        there = rest[len(host) + 1:len(rest) - len(tail)].casefold()
        path = path.casefold()
        within = there == path or there.startswith(path) and (path.endswith("_") or there[len(path)] == "_")
        length = len(path) if within else 0
        if length > most:
            best, most = app, length
    return best


def same_place(url, profile_id, apps, but=""):
    """The one of APPS that has the host and path of URL in that profile already (BUT: not that one): the windows of two
    such could not be told apart, nor their sign-ins."""
    return next((a for a in apps if a["profile"] == profile_id and a["id"] != but and _place(a["url"]) == _place(url)), None)


def icon_of(app):
    """What a launcher (or an image) shows for APP: a name of the theme's, or a file that is there."""
    icon = app.get("icon") or ""
    if app.get("icon_kind") == "theme" and re.fullmatch(r"[A-Za-z0-9._-]{1,100}", icon):
        return icon
    path = os.path.join(data_dir(app["id"]), os.path.basename(icon))
    return path if icon and os.path.isfile(path) else "kite-webapps"


def launcher(app):
    """The .desktop file. Of what the site said only the name is in it, as one line of words."""
    ident = app["id"]
    if not is_id(ident):
        raise ValueError("not an app's id")
    host = app["url"].split("/")[2]
    lines = ["[Desktop Entry]", "Type=Application", "Version=1.0",
             "Name=" + _value(clean(app["name"], 60)),
             "GenericName=Web app", "Comment=" + _value("Web app: " + clean(host, 100)),
             "Exec=%s open %s %%u" % (PROGRAM, ident), "Icon=" + _value(icon_of(app)), "Terminal=false",
             "StartupWMClass=" + _value(window_class(app)), "StartupNotify=true", "Categories=Network;",
             "Keywords=web app;website;%s;" % _value(clean(host, 100)).replace(";", ""),
             "X-Kite-WebApp=" + ident, "Actions=check;settings;", "",
             "[Desktop Action check]", "Name=Check for messages now", "Exec=%s check %s --now --tell" % (PROGRAM, ident), "",
             "[Desktop Action settings]", "Name=App settings", "Exec=/usr/bin/kite-webapps --app " + ident, ""]
    return "\n".join(lines)


def write_launcher(app):
    write(launcher_path(app["id"]), launcher(app), 0o644)


# ------------------------------------------------------------- the state --
STATE = {"when": 0, "took": 0, "result": "", "messages": 0, "failed": 0, "told": False,
         "running": "", "started": 0, "greeted": [],
         "count": 0,            # how many unread its title showed last; -1: nobody knows
         "tag": 0,              # the number of the notification "3 unread", which the next one takes the place of
         "usual": 0,            # s that a check of it takes, mostly
         "opened": False,       # its window has been opened once: where to allow messages has been said
         "asks": 0,             # when its page asked something that nobody saw: no window unseen before a person has opened it
         "kept": False,         # connected though it would be paused: somebody has used its window
         "told_out": 0,         # when it was said last that it wants a sign-in
         "ended": 0,            # when a person ended it (Start, Task Manager)
         "proved": False}       # a message or a count has come from it before: it can tell when there is something


def state(ident):
    found = read_json(os.path.join(state_dir(), ident + ".json")) if is_id(ident) else {}
    return {k: found[k] if type(found.get(k)) is type(v) or (isinstance(v, int) and not isinstance(v, bool) and
                                                            type(found.get(k)) in (int, float)) else
            (dict(v) if isinstance(v, dict) else list(v) if isinstance(v, list) else v) for k, v in STATE.items()}


def note(ident, **what):
    """Change a part of the state."""
    now = dict(state(ident), **what)
    try:
        write(os.path.join(state_dir(), ident + ".json"), json.dumps(now, ensure_ascii=False) + "\n")
    except OSError:
        pass                            # (a full disk: the check itself was still made)
    return now


# --------------------------------------------------------------- the end --
def _unlink(*paths):
    for path in paths:
        try:
            os.unlink(path)
        except OSError:
            pass


def remove(ident):
    """The app. The record goes first: from then on nothing starts it. Its sign-in is its profile's and stays."""
    if not is_id(ident):
        return
    one = profile(ident)
    if one is not None and one["old"]:
        save_profile(one)                       # (its folder is a profile, and stays one)
    _unlink(os.path.join(config_dir(), ident + ".json"), launcher_path(ident), os.path.join(state_dir(), ident + ".json"))
    folder = data_dir(ident)
    try:
        _unlink(*[os.path.join(folder, n) for n in os.listdir(folder) if n.startswith("icon-")])
        os.rmdir(folder)                        # (with a profile in it, it stays)
    except OSError:
        pass
    _unlink(*[os.path.join(run_dir(), "%s.%s" % (ident, part)) for part in ("window", "title", "lock", "heard", "opening")])


def forget_profile(ident):
    """What the sites have stored in it goes: signed out, as on the first day. OSError when something is left. (A folder
    that is a link: the link goes. What it leads to is somebody's, and stays.)"""
    if profile(ident) is None:
        return
    for folder in (profile_dir(ident), cache_dir(ident)):
        if os.path.islink(folder):
            os.unlink(folder)
        else:
            shutil.rmtree(folder, ignore_errors=True)
    if os.path.lexists(profile_dir(ident)):
        raise OSError("Some of it could not be deleted: %s" % profile_dir(ident))


def remove_profile(ident):
    """A further profile, with all that is signed in there. Its apps have been moved or removed before."""
    if profile(ident) is None or in_profile(ident):
        return
    forget_profile(ident)                       # (its record stays when something of it does)
    _unlink(_profile_file(ident))
    try:
        os.rmdir(data_dir(ident))
    except OSError:
        pass


def size_of(ident):
    """Bytes a further profile takes (walks the folder: on a thread)."""
    total = 0
    for top in (profile_dir(ident), cache_dir(ident)):
        for folder, _dirs, files in os.walk(top):
            for name in files:
                try:
                    total += os.lstat(os.path.join(folder, name)).st_blocks * 512
                except OSError:
                    pass
    return total


def now():
    return time.time()
