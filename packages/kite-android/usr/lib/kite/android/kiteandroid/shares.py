"""KiteOS folders Android apps can see. Every folder in the home folder is
listed with its own switch (owner, 2026-12-09); Downloads, Pictures,
Documents and Music are shared until switched off, every other folder (Videos
included) only once switched on.

Each shared folder is mounted with bindfs over the matching folder of
Android's storage (/sdcard/Download, ...) once Android runs, and unmounted
when it stops: Android sees the files as its own (media_rw), and what an
Android app saves there is the person's own file on the KiteOS side. A change
of the switches applies at once (helper.share explains the timing).

The usual folders go to Android's own folders of the same kind (Videos to
Movies); any other folder goes to a folder of its own name at the top of
Android's storage. Android's storage does not tell capitals from small
letters, and its own folders (Android, DCIM, ...) must never be covered, so a
name that would land on one of them gets " (KiteOS)" added.
"""
import json
import os
import re
import tempfile

from . import paths

# (key, XDG user-dirs name, KiteOS default folder, Android folder, label)
FOLDERS = (
    ("download", "DOWNLOAD", "Downloads", "Download", "Downloads"),
    ("pictures", "PICTURES", "Pictures", "Pictures", "Pictures"),
    ("documents", "DOCUMENTS", "Documents", "Documents", "Documents"),
    ("music", "MUSIC", "Music", "Music", "Music"),
    ("videos", "VIDEOS", "Videos", "Movies", "Videos"),
)
KEYS = tuple(f[0] for f in FOLDERS)
SHARED_BY_DEFAULT = ("download", "pictures", "documents", "music")
OTHER = "home/"                # key of any other folder: home/<its name>
# Android's own folders at the top of its storage: never mounted over
ANDROID_OWN = ("Android", "DCIM", "Alarms", "Audiobooks", "Notifications", "Podcasts", "Recordings",
               "Ringtones", "Movies", "Download", "Pictures", "Documents", "Music")
ANDROID_MEDIA_UID = 1023       # media_rw: owns Android's shared storage


def load_settings(path=None):
    try:
        with open(path or paths.settings_path(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    return data if isinstance(data, dict) else {}


def save_settings(data, path=None):
    path = path or paths.settings_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".android.")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)


def user_dirs(home_dir):
    """The person's XDG user folders (~/.config/user-dirs.dirs), e.g.
    {"PICTURES": "/home/kite/Pictures"}; a folder not named there is the
    usual one under the home folder."""
    out = {xdg: os.path.join(home_dir, default) for _k, xdg, default, _a, _l in FOLDERS}
    try:
        with open(os.path.join(home_dir, ".config", "user-dirs.dirs"), encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return out
    for m in re.finditer(r'^XDG_([A-Z]+)_DIR="([^"\n]*)"', text, re.M):
        name, value = m.group(1), m.group(2)
        if name not in out:
            continue
        value = value.replace("$HOME", home_dir)
        if not value.startswith("/"):
            continue
        # user-dirs.dirs names $HOME itself for a folder that is turned off
        if os.path.normpath(value) != os.path.normpath(home_dir):
            out[name] = os.path.normpath(value)
    return out


def usable_name(name):
    """A folder name that can be offered: not hidden, and nothing that
    Android's storage or the mount table would spell differently."""
    return (bool(name) and not name.startswith(".") and "\\" not in name
            and not any(ord(c) < 32 or ord(c) == 127 for c in name))


def folders(home_dir):
    """Every folder that can be shared: [(key, label, KiteOS folder,
    Android folder, shared by default)]. The usual folders first, in their
    usual order, then every other folder in the home folder from A to Z."""
    dirs = user_dirs(home_dir)
    out = [(key, label, dirs[xdg], android, key in SHARED_BY_DEFAULT)
           for key, xdg, _default, android, label in FOLDERS]
    taken = {os.path.realpath(d) for d in dirs.values()}
    used = {n.casefold() for n in ANDROID_OWN}
    try:
        entries = list(os.scandir(home_dir))
    except OSError:
        entries = []
    for entry in sorted(entries, key=lambda e: (e.name.casefold(), e.name)):
        try:
            if not entry.is_dir(follow_symlinks=False) or not usable_name(entry.name):
                continue
        except OSError:
            continue
        if os.path.realpath(entry.path) in taken:
            continue
        android, n = entry.name, 1
        while android.casefold() in used:
            n += 1
            android = "%s (KiteOS)" % entry.name if n == 2 else "%s (KiteOS %d)" % (entry.name, n - 1)
        used.add(android.casefold())
        out.append((OTHER + entry.name, entry.name, entry.path, android, False))
    return out


def shared(settings, entries):
    """{key: on} for ENTRIES (from folders()): what the person chose, else
    the default."""
    chosen = settings.get("shares") if isinstance(settings.get("shares"), dict) else {}
    return {key: bool(chosen.get(key, default)) for key, _l, _f, _a, default in entries}


def plan(home_dir, settings):
    """[(key, KiteOS folder, Android folder name)] for the switched-on
    folders. Only folders inside the home folder are ever shared."""
    entries = folders(home_dir)
    on = shared(settings, entries)
    out = []
    home_real = os.path.realpath(home_dir)
    for key, _label, folder, android, _default in entries:
        if not on[key]:
            continue
        real = os.path.realpath(folder)
        if not real.startswith(home_real + os.sep):
            continue
        out.append((key, folder, android))
    return out


def rows(home_dir=None, settings=None):
    """For the Android app: [(key, label, KiteOS folder, Android folder, on)]."""
    home_dir = home_dir or paths.home()
    entries = folders(home_dir)
    on = shared(settings if settings is not None else load_settings(), entries)
    return [(key, label, folder, android, on[key]) for key, label, folder, android, _d in entries]
