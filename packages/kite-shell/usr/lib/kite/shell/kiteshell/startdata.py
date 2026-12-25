"""KiteOS Start's data: the arrangement in ~/.config/kite/start.json, folders,
pins, the alphabet, search and drag and drop. No GTK, no screen: tested by
tests/shell/test_start_*.py.

start.json (an older KiteOS reads it too and leaves out what it does not know):

    order     what the drawer up to 2.1.93 showed, in its order; kept up to
              date for it, and it says which apps are in no folder
    folders   {name: [desktop ids]}
    known     every app ever placed (a new one goes in its folder once)
    recent    the apps opened last, newest first
    pinned    what stands first in Start: desktop ids and "folder:NAME"
    foot      what the foot shows (kiteshell/startfoot.py)
    commands  the commands last run with ">" (kiteshell/startcommands.py)
"""
import datetime
import json
import os
import re
import time
import unicodedata

CONFIG = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                      "kite", "start.json")
COLUMNS = 5             # cards in a row of Pinned & Recent
PINS = 2 * COLUMNS      # the most that can be pinned
# The folder of settings tools is not called "Settings": the Settings app
# sits beside it with that name (A2-12). Folders made by 2.0's first builds
# under the old name are renamed (sync_config).
SETTINGS_FOLDER = "More settings"
OLD_SETTINGS_FOLDER = "Settings"
FOLDERS = (SETTINGS_FOLDER, "System")     # first-run folders, in this order
# nm-connection-editor ("Advanced Network Configuration") opens from
# Settings > Network > Advanced instead (owner, 2026-12-21); a saved
# arrangement drops it from its folder by itself (sync_config).
HIDDEN_EXEC = {"picom", "xfce4-session-logout", "xfce4-appfinder", "kite-start", "kite-shell",
               "kite-lock", "kite-greeter", "kite-session", "nm-connection-editor"}
SETTINGS_EXEC = {"kite-bluetooth"}         # system-category apps that are really settings
# First run: KiteOS's favourites, installed ones only. Each entry is a list
# of desktop ids; the first one installed is taken (ours, or the XFCE app it
# replaces while ours is not there).
DEFAULT_FAVOURITES = (
    ("kite-install",),
    ("brave-browser",),
    ("onlyoffice-desktopeditors",),
    ("code", "com.microsoft.VSCode"),
    ("kite-files", "thunar"),
    ("kite-terminal", "xfce4-terminal"),
    ("kite-text", "org.xfce.mousepad", "mousepad"),
    ("kite-preview", "org.xfce.ristretto", "ristretto"),       # Preview: pictures and PDFs
    ("kite-apps",),
    ("kite-settings",),
)
RECENT_KEEP = 10


# ----------------------------------------------------------------- model --


def classify(app):
    """'hidden', 'settings', 'system', 'phone' (an app on your phone, from
    KiteOS Phone: its own section) or 'app' (yours: stays loose)."""
    cats = set(app["categories"])
    if PHONE_CATEGORY in cats:
        return "phone"
    exe = os.path.basename(app.get("exec") or "")
    if exe in HIDDEN_EXEC or "Screensaver" in cats:
        return "hidden"
    if "PackageManager" in cats:
        return "app"                       # App Centre is how you get apps
    if exe in SETTINGS_EXEC or cats & {"Settings", "X-XFCE-SettingsDialog", "DesktopSettings", "HardwareSettings"}:
        return "settings"
    if cats & {"Development", "IDE", "WebBrowser", "Office", "Player", "Graphics", "Game"}:
        return "app"
    # Only the system's own tools; Utility, TextEditor and Archiving apps
    # (Calculator, password managers, archive managers, note apps) stay
    # loose, as in Windows' All apps (A2-11).
    if cats & {"System", "Monitor", "TerminalEmulator", "Core", "Mixer"}:
        return "system"
    return "app"


PHONE_CATEGORY = "X-KiteOS-Phone"


def phone_sections(apps):
    """KiteOS Phone's apps, a section per phone, under All apps (as macOS
    puts iPhone apps apart): [(title, [desktop ids])], each by name. Not
    in All apps, folders or your arrangement: the phone decides what is
    there, and they come and go with it."""
    phones = {}
    for a in apps:
        if classify(a) != "phone":
            continue
        key = a.get("phone") or ""
        phones.setdefault(key, {"name": a.get("phone_name") or "", "apps": []})["apps"].append(a)
    out = []
    for key in sorted(phones, key=lambda k: natural_key(phones[k]["name"] or k)):
        name = phones[key]["name"]
        title = "Apps on %s" % name if name else "Phone apps"
        ids = [a["id"] for a in sorted(phones[key]["apps"], key=lambda a: natural_key(a["name"]))]
        out.append((title, ids))
    return out


def visible(apps):
    return [a for a in apps if classify(a) != "hidden"]


def fkey(name):
    return "folder:" + name


def load_config(path=None):
    try:
        with open(path or CONFIG) as f:
            data = json.load(f)
        if isinstance(data.get("order"), list) and isinstance(data.get("folders"), dict):
            return data
    except (OSError, ValueError, AttributeError):
        pass
    return None


def save_config(data, path=None):
    path = path or CONFIG
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)


def default_favourites(installed):
    """KiteOS's first-run favourites that are INSTALLED (desktop ids), in order."""
    out = []
    for choices in DEFAULT_FAVOURITES:
        for name in choices:
            if name + ".desktop" in installed:
                out.append(name + ".desktop")
                break
    return out


def sync_config(cfg, apps, favourites=None):
    """Bring the arrangement up to date with the installed apps: new apps are
    placed (settings and system ones in their folder, the rest at the end),
    removed ones dropped, one-app folders dissolved. Never re-sorts.
    First run: FAVOURITES (else KiteOS's defaults) come first, then your
    other apps, then the Settings and System folders; a favourite that is a
    settings or system app is only in All apps, not also in its folder."""
    shown = [a for a in visible(apps) if classify(a) != "phone"]
    ids = [a["id"] for a in shown]
    kind = {a["id"]: classify(a) for a in shown}
    if cfg is None:
        have = set(ids)
        if favourites is None:
            favourites = default_favourites(have)
        first = []
        for f in favourites:
            if f in have and f not in first:
                first.append(f)
        loose = sorted((a for a in shown if kind[a["id"]] == "app" and a["id"] not in first),
                       key=lambda a: a["name"].lower())
        folders = {}
        for name, k in zip(FOLDERS, ("settings", "system")):
            members = sorted((a for a in shown if kind[a["id"]] == k and a["id"] not in first),
                             key=lambda a: a["name"].lower())
            if members:
                folders[name] = [a["id"] for a in members]
        cfg = {"order": first + [a["id"] for a in loose] + [fkey(n) for n in folders],
               "folders": folders, "known": ids, "recent": [], "pinned": []}
        return tidy(cfg)
    cfg = with_pins(cfg)
    order = list(cfg.get("order", []))
    folders = {n: list(v) for n, v in cfg.get("folders", {}).items()}
    pinned = list(cfg["pinned"])
    if OLD_SETTINGS_FOLDER in folders and SETTINGS_FOLDER not in folders:
        folders[SETTINGS_FOLDER] = folders.pop(OLD_SETTINGS_FOLDER)
        order = [fkey(SETTINGS_FOLDER) if k == fkey(OLD_SETTINGS_FOLDER) else k for k in order]
    known = set(cfg.get("known", []))
    placed = {i for v in folders.values() for i in v} | {k for k in order if not k.startswith("folder:")}
    for i in ids:
        if i in placed:
            continue
        target = {"settings": SETTINGS_FOLDER, "system": "System"}.get(kind[i]) if i not in known else None
        if target and target in folders:
            folders[target].append(i)
        else:
            order.append(i)
    live = set(ids)
    order = [k for k in order if (k.startswith("folder:") and k[7:] in folders) or k in live]
    folders = {n: [i for i in v if i in live] for n, v in folders.items()}
    for n in folders:
        if fkey(n) not in order:
            order.append(fkey(n))
    # An app that is away for a moment (an update, a phone) keeps its pin.
    pinned = [k for k in pinned if not k.startswith("folder:") or k[7:] in folders]
    return tidy(dict(cfg, order=order, folders=folders, known=sorted(known | live), pinned=pinned,
                     recent=[i for i in cfg.get("recent", []) if i in live]))


def with_pins(cfg):
    """CFG with its list of pins. The first time: the folders the person made
    are pinned, as they stood among the apps before; nothing else."""
    pins = cfg.get("pinned")
    if isinstance(pins, list):
        clean = [k for n, k in enumerate(pins) if isinstance(k, str) and k and k not in pins[:n]]
        return cfg if clean == pins else dict(cfg, pinned=clean)
    own = [k for k in cfg.get("order", []) if k.startswith("folder:") and k[7:] in cfg.get("folders", {})
           and k[7:] not in FOLDERS + (OLD_SETTINGS_FOLDER,)]
    return dict(cfg, pinned=own[:PINS])


def tidy(cfg):
    """A folder with one app left becomes that app, in the folder's place;
    an empty one goes. Its pin becomes that app's."""
    order, folders = list(cfg["order"]), dict(cfg["folders"])
    pinned = list(cfg.get("pinned", []))
    for name in list(folders):
        members = folders[name]
        if len(members) >= 2:
            continue
        pos = order.index(fkey(name)) if fkey(name) in order else len(order)
        if fkey(name) in order:
            order.remove(fkey(name))
        if members and members[0] not in order:
            order.insert(pos, members[0])
        if fkey(name) in pinned:
            at = pinned.index(fkey(name))
            pinned[at:at + 1] = [i for i in members if i not in pinned]
        del folders[name]
    return _with(cfg, order, folders, pinned)


def _with(cfg, order, folders, pinned):
    cfg = dict(cfg, order=order, folders=folders)
    if "pinned" in cfg or pinned:
        cfg["pinned"] = pinned
    return cfg


def move_item(seq, key, target, after):
    """KEY moved next to TARGET (before it, or AFTER it)."""
    out = [k for k in seq if k != key]
    if target not in out:
        return out + [key]
    pos = out.index(target) + (1 if after else 0)
    return out[:pos] + [key] + out[pos:]


def new_folder_name(folders, base="Folder"):
    if base not in folders:
        return base
    n = 2
    while "%s %d" % (base, n) in folders:
        n += 1
    return "%s %d" % (base, n)


def make_folder(cfg, app_id, target_id):
    """APP_ID dropped on TARGET_ID: a new folder with both, where the target
    was (among the pins too)."""
    folders = {n: [i for i in v if i not in (app_id, target_id)] for n, v in cfg["folders"].items()}
    name = new_folder_name(folders)
    order = [k for k in cfg["order"] if k != app_id]
    pos = order.index(target_id) if target_id in order else len(order)
    order = [k for k in order if k != target_id]
    order.insert(pos, fkey(name))
    folders[name] = [target_id, app_id]
    pinned = [fkey(name) if k == target_id else k for k in cfg.get("pinned", []) if k != app_id]
    return tidy(_with(cfg, order, folders, pinned))


def add_to_folder(cfg, name, app_id):
    folders = {n: [i for i in v if i != app_id] for n, v in cfg["folders"].items()}
    order = [k for k in cfg["order"] if k != app_id]
    folders.setdefault(name, []).append(app_id)
    if fkey(name) not in order:
        order.append(fkey(name))
    return tidy(_with(cfg, order, folders, cfg.get("pinned", [])))


def remove_from_folder(cfg, name, app_id):
    """The app leaves the folder and goes right after it in the drawer."""
    folders = dict(cfg["folders"])
    folders[name] = [i for i in folders.get(name, []) if i != app_id]
    order = list(cfg["order"])
    if app_id not in order:              # already loose as well: no second copy
        pos = order.index(fkey(name)) + 1 if fkey(name) in order else len(order)
        order.insert(pos, app_id)
    return tidy(dict(cfg, order=order, folders=folders))


def rename_folder(cfg, old, new):
    """The folder OLD called NEW; unchanged when NEW is empty or taken."""
    new = (new or "").strip()
    if old not in cfg["folders"] or not new or new == old or new in cfg["folders"]:
        return cfg
    folders = {(new if n == old else n): v for n, v in cfg["folders"].items()}
    def renamed(keys):
        return [fkey(new) if k == fkey(old) else k for k in keys]
    return _with(cfg, renamed(cfg["order"]), folders, renamed(cfg.get("pinned", [])))


def unfold(cfg, name):
    """The folder goes; its apps take its place in All apps."""
    order = list(cfg["order"])
    pos = order.index(fkey(name)) if fkey(name) in order else len(order)
    order[pos:pos + 1] = [i for i in cfg["folders"].get(name, []) if i not in order]
    folders = {n: v for n, v in cfg["folders"].items() if n != name}
    return _with(cfg, order, folders, [k for k in cfg.get("pinned", []) if k != fkey(name)])


def place_in_folder(cfg, src, name, live):
    """SRC was dropped in the folder NAME, whose order is now LIVE (SRC at its
    new place); it leaves the folder it came from."""
    order = [k for k in cfg["order"] if k != src]
    folders = {n: [i for i in v if i != src or n == name] for n, v in cfg["folders"].items()}
    members = set(folders.get(name, [])) | {src}
    folders[name] = [i for i in live if i in members]
    return tidy(dict(cfg, order=order, folders=folders))


def folder_of(cfg, app_id):
    """The folder APP_ID is in, or None."""
    return next((n for n, v in cfg["folders"].items() if app_id in v), None)


def record_use(cfg, app_id):
    """APP_ID was just opened: first in the recently used list."""
    recent = [app_id] + [i for i in cfg.get("recent", []) if i != app_id]
    return dict(cfg, recent=recent[:RECENT_KEEP])


# ------------------------------------------------------------ Pinned & Recent --
def shown_pins(cfg, have):
    """The pins that can be shown: apps in HAVE and folders there are."""
    return [k for k in cfg.get("pinned", []) if (k[7:] in cfg["folders"] if k.startswith("folder:") else k in have)][:PINS]


def pin_room(cfg, have):
    return len(shown_pins(cfg, have)) < PINS


def opening(cfg, have, favourites=()):
    """Pinned & Recent: [(kind, key, pinned)]. The pins first, in the person's
    order; the apps used last fill the row, and KiteOS's FAVOURITES what a
    new account leaves empty."""
    pins = shown_pins(cfg, have)
    room = max(1, -(-len(pins) // COLUMNS)) * COLUMNS
    out = [("folder", k[7:], True) if k.startswith("folder:") else ("app", k, True) for k in pins]
    for key in list(cfg.get("recent", [])) + list(favourites):
        if len(out) >= room:
            break
        if key in have and key not in {k for _kind, k, _p in out}:
            out.append(("app", key, False))
    return out


def pin(cfg, key, live=None):
    """KEY pinned: last, or where LIVE (the row's keys as a drag left them,
    the apps used last among them) has it."""
    pins = list(cfg.get("pinned", []))
    if live is None:
        return cfg if key in pins else dict(cfg, pinned=pins + [key])
    shown = [k for k in live if k in pins or k == key]
    return dict(cfg, pinned=shown + [k for k in pins if k not in shown])


def unpin(cfg, key):
    return dict(cfg, pinned=[k for k in cfg.get("pinned", []) if k != key])


# ------------------------------------------------------------------- All Apps --
INDEX = "ABCDEFGHIJKLMNOPQRSTUVWXYZ#"
_PLAIN = str.maketrans({"ł": "l", "ø": "o", "đ": "d", "ð": "d", "ß": "s", "æ": "a", "œ": "o", "ı": "i"})


def fold(text):
    """Lower case, without accents."""
    text = unicodedata.normalize("NFKD", (text or "").casefold())
    return "".join(c for c in text if not unicodedata.combining(c)).translate(_PLAIN)


def letter(name):
    """The letter an app stands under; "#" for digits, signs and other scripts."""
    first = fold(name).strip()[:1]
    return first.upper() if "a" <= first <= "z" else "#"


def alphabet(cfg, apps):
    """All Apps: [(letter, [(kind, key, name)])]. Every app but the phone's,
    pinned ones too; the apps of a folder stand in the folder, unless it is
    pinned: then it has its card above, and its apps their own rows here."""
    pinned = set(cfg.get("pinned", []))
    folders = {n: v for n, v in cfg["folders"].items() if fkey(n) not in pinned}
    inside = {i for v in folders.values() for i in v}
    rows = [("app", a["id"], a["name"]) for a in apps if classify(a) != "phone" and a["id"] not in inside]
    rows += [("folder", n, n) for n in folders]
    rows.sort(key=lambda r: (letter(r[2]) == "#", natural_key(fold(r[2])), r[1]))
    out = []
    for row in rows:
        if not out or out[-1][0] != letter(row[2]):
            out.append((letter(row[2]), []))
        out[-1][1].append(row)
    return out


HEAD_H, ROW_H = 27, 33          # px at 100 % text, to weigh the columns against each other
SPLIT_FROM = 8                  # rows a letter must save to be split over both columns


def columns(groups):
    """The letters in two columns, about as high: ([line], [line]) with a line
    ("letter", X) or an app's row. A letter stays whole unless that leaves the
    columns very uneven (sixty apps with one letter)."""
    best = None
    total = sum(HEAD_H + ROW_H * len(rows) for _l, rows in groups)
    done = 0
    for g, (_letter, rows) in enumerate(groups):
        for n in range(len(rows) + 1):
            if n == 0 and g == 0:
                continue
            if n == len(rows) and g + 1 < len(groups):
                continue                    # the next letter's n == 0
            left = done + (HEAD_H + ROW_H * n if n else 0)
            right = total - left + (HEAD_H if 0 < n < len(rows) else 0)
            cost = max(left, right) + (SPLIT_FROM * ROW_H if 0 < n < len(rows) else 0)
            if best is None or cost < best[0]:
                best = (cost, g, n)
        done += HEAD_H + ROW_H * len(rows)
    if best is None:
        return [], []
    _cost, at, n = best

    def lines(part):
        return [line for name, rows in part if rows for line in [("letter", name)] + list(rows)]
    return (lines(groups[:at] + ([(groups[at][0], groups[at][1][:n])] if n else [])),
            lines([(groups[at][0], groups[at][1][n:])] + groups[at + 1:]))


def halves(items):
    """ITEMS in two columns without letters (a phone's apps)."""
    half = -(-len(items) // 2)
    return list(items[:half]), list(items[half:])


def unfolded(columns_, anchor=None, pane=0):
    """Where the lines of the two columns stand. COLUMNS_: ([heights], [heights]);
    ANCHOR: (column, line) of the row a folder PANE px high unfolds under, over
    both columns. Returns ([tops], [tops], the pane's top, the whole height):
    what lies under that row moves down."""
    tops = []
    for heights in columns_:
        y, col = 0, []
        for h in heights:
            col.append(y)
            y += h
        tops.append(col)
    ends = [t[-1] + h[-1] if t else 0 for t, h in zip(tops, columns_)]
    if anchor is None:
        return tops[0], tops[1], 0, max(ends)
    col, line = anchor
    at = tops[col][line] + columns_[col][line]
    top = at
    other = 1 - col
    for t, h in zip(tops[other], columns_[other]):      # a line beside the row that ends a little lower stays
        if t < at < t + h:
            top = max(top, t + h) if t + h - at <= h // 2 else top
    height = top + pane
    for c in (0, 1):
        moved = None
        for n, t in enumerate(tops[c]):
            if t + columns_[c][n] > top and moved is None:
                moved = top + pane - t
            if moved is not None:
                tops[c][n] = t + moved
        if tops[c]:
            height = max(height, tops[c][-1] + columns_[c][-1])
    return tops[0], tops[1], top, height


# ------------------------------------------------------------------- the keys --
def nearest(rects, current, way):
    """The arrow keys: which of RECTS [(x, y, width, height)] lies next to
    CURRENT (an index) on the WAY "up", "down", "left" or "right"; None at the
    edge. Up and down stay in the column, left and right in the line."""
    x, y, w, h = rects[current]
    best = None
    for n, (x2, y2, w2, h2) in enumerate(rects):
        if n == current:
            continue
        if way in ("up", "down"):
            gap = y2 - (y + h) if way == "down" else y - (y2 + h2)
            if gap < -4 or x2 >= x + w or x2 + w2 <= x:
                continue
            key = (gap, abs(x2 - x))
        else:
            gap = x2 - (x + w) if way == "right" else x - (x2 + w2)
            off = abs((y2 + h2 / 2.0) - (y + h / 2.0))
            if gap < -4 or off > max(h, h2):
                continue
            key = (off, gap)
        if best is None or key < best[0]:
            best = (key, n)
    return best[1] if best else None


def alt_letters(titles, taken=""):
    """A letter for Alt for each of TITLES, no two alike: the first letter of
    one of its words, else any of its letters, else a free one; "" when all
    are gone."""
    used, out = set(taken.lower()), []
    for title in titles:
        words = re.findall(r"[a-z]+", fold(title))
        choice = next((c for c in [w[0] for w in words] + list("".join(words)) + list("abcdefghijklmnopqrstuvwxyz")
                       if c not in used), "")
        used.add(choice)
        out.append(choice.upper())
    return out


# --------------------------------------------------------------- the shortcuts --
def _program(command):
    """The program a compositor command or a launcher starts, and whether it
    has words after it that make it something else than the app itself."""
    words = [w for w in (command or "").split() if not re.fullmatch(r"%[a-zA-Z]", w)]
    if words and os.path.basename(words[0]) == "kite-run-app":
        words = words[words.index("--") + 1:] if "--" in words else words[1:]
    return (os.path.basename(words[0]), words[1:]) if words else ("", [])


def app_shortcuts(ini_text, apps):
    """{desktop id: "Super+E"} for the keys that open an app: KiteOS's own and
    those made in Settings > Keyboard, from the compositor's settings file.
    APPS: dicts with "id" and "command" (the launcher's Exec line)."""
    from kitesettings import xkb
    commands = xkb.parse_ini(ini_text).get("command", {})
    by_command = {}
    for a in apps:
        by_command.setdefault(repr(_program(a.get("command") or a.get("exec"))), a["id"])
    out = {}
    for key, binding in commands.items():
        for prefix in xkb.BINDINGS:
            if key.startswith(prefix):
                target = by_command.get(repr(_program(commands.get("command_" + key[len(prefix):], ""))))
                words = xkb.key_words(binding).split(" or ")[0].replace(" + ", "+")
                if target and words:
                    out.setdefault(target, words)
                break
    return out


def start_key(ini_text):
    """The key that opens Start, in words ("Super"); "" when there is none."""
    from kitesettings import xkb
    commands = xkb.parse_ini(ini_text).get("command", {})
    for name in ("binding_start_tap", "binding_start", "binding_run"):
        words = xkb.key_words(commands.get(name, "")).split(" or ")[0].replace(" + ", "+")
        if words:
            return words
    return ""


# -------------------------------------------------------------- times and sizes --
def ago(mtime, now=None):
    """When a file changed, short: "Just now", "5 min ago", "2h ago",
    "Yesterday", "3 days ago", "12 Dec", "Dec 2025"."""
    if not mtime:
        return ""
    now = time.time() if now is None else now
    gone = now - mtime
    then, today = time.localtime(mtime), time.localtime(now)
    if gone < 60:
        return "Just now"
    if gone < 3600:
        return "%d min ago" % (gone // 60)
    days = (datetime.date(*today[:3]) - datetime.date(*then[:3])).days
    if days == 0 or gone < 6 * 3600:
        return "%dh ago" % (gone // 3600)
    if days == 1:
        return "Yesterday"
    if days < 7:
        return "%d days ago" % days
    if then[0] == today[0]:
        return "%d %s" % (then[2], time.strftime("%b", then))
    return time.strftime("%b %Y", then)


def cpu_ticks(text):
    """(busy, all) of /proc/stat's first line, as Task Manager counts them."""
    n = [int(x) for x in text.split("\n", 1)[0].split()[1:9]]
    return (sum(n) - n[3] - n[4], sum(n)) if len(n) >= 5 else (0, 0)


def cpu_share(before, after):
    """Per cent between two cpu_ticks; None when no time has gone by."""
    if before is None or after is None or after[1] <= before[1]:
        return None
    return max(0, min(100, int(round(100.0 * (after[0] - before[0]) / (after[1] - before[1])))))


def memory_share(text):
    """Per cent of the memory in use, from /proc/meminfo; None when unreadable."""
    found = {m.group(1): int(m.group(2)) for m in re.finditer(r"(?m)^(MemTotal|MemAvailable):\s+(\d+)", text)}
    if not found.get("MemTotal") or "MemAvailable" not in found:
        return None
    return int(round(100.0 * (found["MemTotal"] - found["MemAvailable"]) / found["MemTotal"]))


FOOT = ("desktop", "downloads", "usage")
FOOT_DEFAULT = ("desktop", "usage")


def foot(cfg):
    """What the foot shows between the name and the buttons, in FOOT's order."""
    chosen = cfg.get("foot")
    return [n for n in FOOT if n in (chosen if isinstance(chosen, list) else FOOT_DEFAULT)]


def foot_with(cfg, name, on):
    return dict(cfg, foot=[n for n in FOOT if (on if n == name else n in foot(cfg))])


# ---------------------------------------------------------------- notifications --
def note_key(text):
    """A desktop id or a notification's desktop-entry as one key: lower
    case, no ".desktop"."""
    text = (text or "").strip().lower()
    return text[:-len(".desktop")] if text.endswith(".desktop") else text


def note_counts(history, apps):
    """{app id: how many unread notifications it has in the list} (owner,
    2026-12-15: a badge on the apps that have notifications). HISTORY is
    notify.history(); APPS are dicts with "id" and "name". A notification
    names its app by desktop entry (a phone app's is its phone.<id>.<package>
    launcher); one without, or with an unknown one, by the app's name. One
    that was read (opened, or marked as read) stays in the list but is not
    counted."""
    from .notify import is_unread
    by_entry = {note_key(a["id"]): a["id"] for a in apps}
    by_name = {}
    for a in apps:
        name = (a.get("name") or "").strip().casefold()
        if name:
            by_name.setdefault(name, a["id"])
    counts = {}
    for rec in filter(is_unread, history):
        aid = by_entry.get(note_key(rec.get("desktop_entry"))) \
            or by_name.get((rec.get("app_name") or "").strip().casefold())
        if aid:
            counts[aid] = counts.get(aid, 0) + 1
    return counts


def badge_text(count):
    """A tile's badge: "" for none, "1".."9", "9+" (as the bell's)."""
    return "" if count <= 0 else ("9+" if count > 9 else str(count))


def natural_key(text):
    """"App 8" before "App 18" before "App 108" (A2-22): digits compare as
    numbers."""
    return [(0, int(part), "") if n % 2 else (1, 0, part)
            for n, part in enumerate(re.split(r"(\d+)", text)) if part]


def search(apps, query, settings_ids):
    """(best matches, settings) for QUERY: name starts with it, then a word of
    the name does, then the name contains it, then keywords or command."""
    q = query.strip().lower()
    if not q:
        return [], []
    ranked = []
    for a in apps:
        name = a["name"].lower()
        if name.startswith(q):
            rank = 0
        elif any(w.startswith(q) for w in name.replace("-", " ").split()):
            rank = 1
        elif q in name:
            rank = 2
        elif q in " ".join([a.get("generic", ""), " ".join(a.get("keywords", [])), a.get("exec", "")]).lower():
            rank = 3
        else:
            continue
        ranked.append((rank, natural_key(name), a["id"]))
    ids = [i for _, _, i in sorted(ranked)]
    return [i for i in ids if i not in settings_ids], [i for i in ids if i in settings_ids]


def drop_zone(x, width, into_allowed):
    """Where over a tile WIDTH wide a drag at X lands: 'before', 'into' (the
    middle: make or fill a folder) or 'after'."""
    w = width or 1
    if not into_allowed:
        return "before" if x < w / 2 else "after"
    return "before" if x < w * 0.3 else ("after" if x > w * 0.7 else "into")


FOLDER_COLUMNS = 4      # an open folder is at most this many apps across ...
FOLDER_ROWS = 2         # ... and this many rows; past that, pages of that size (owner's picture, 2026-12-25)


def folder_grid(count, columns=FOLDER_COLUMNS, rows=FOLDER_ROWS):
    """An open folder's size for COUNT apps: (columns, rows, paged). It
    grows a row at a time: 1 to 4 apps are one row of that many, 5 to 8 are
    2 rows of 4. Past COLUMNS x ROWS it stays that size and turns pages of
    COLUMNS x ROWS (folder_pages). An empty folder is one cell."""
    count = max(1, count)
    need = -(-count // columns)
    return min(count, columns), min(need, rows), need > rows


def folder_pages(count, columns=FOLDER_COLUMNS, rows_per_page=FOLDER_ROWS):
    """A paged folder of COUNT apps: (pages, empty rows to add at the end so
    that the last page, too, starts at a whole page). ROWS_PER_PAGE is less
    than FOLDER_ROWS only when the drawer is too short for them all (large
    text, a small screen)."""
    columns, rows_per_page = max(1, columns), max(1, rows_per_page)
    rows = max(1, -(-count // columns))
    pages = -(-rows // rows_per_page)
    return pages, pages * rows_per_page - rows


def page_of(index, columns=FOLDER_COLUMNS, rows_per_page=FOLDER_ROWS):
    """The page the app at INDEX (0-based, in the folder's order) is on."""
    return max(0, index) // (max(1, columns) * max(1, rows_per_page))


def wheel_flip(total, delta, locked, step=1.0):
    """Smooth scrolling (a touchpad, a smooth wheel) turns one page per
    gesture: TOTAL is what this gesture has scrolled so far, DELTA the new
    event's. Returns (total, flip, locked): FLIP is -1, 0 or 1 pages, and
    once a page has turned the rest of the gesture is LOCKED (ignored)."""
    if locked:
        return 0.0, 0, True
    total += delta
    if abs(total) >= step:
        return 0.0, (1 if total > 0 else -1), True
    return total, 0, False
