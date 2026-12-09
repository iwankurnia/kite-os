"""KiteOS folders Android apps can see (owner, 2026-12-09: Download,
Pictures, Documents, Music and Videos by default, each one a switch to change
later).

Each shared folder is mounted with bindfs over the matching folder of
Android's storage (/sdcard/Download, ...) once Android runs, and unmounted
when it stops: Android sees the files as its own (media_rw), and what an
Android app saves there is the person's own file on the KiteOS side. A change
of the switches applies at once (helper.share explains the timing).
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


def shared(settings):
    """{key: on} for every folder; all on unless switched off."""
    chosen = settings.get("shares") if isinstance(settings.get("shares"), dict) else {}
    return {key: bool(chosen.get(key, True)) for key in KEYS}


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


def plan(home_dir, settings):
    """[(key, KiteOS folder, Android folder name)] for the switched-on
    folders. Only folders inside the home folder are ever offered."""
    dirs = user_dirs(home_dir)
    on = shared(settings)
    out = []
    home_real = os.path.realpath(home_dir)
    for key, xdg, _default, android, _label in FOLDERS:
        if not on[key]:
            continue
        folder = dirs[xdg]
        real = os.path.realpath(folder)
        if not real.startswith(home_real + os.sep):
            continue
        out.append((key, folder, android))
    return out


def rows(home_dir=None, settings=None):
    """For the Android app: [(key, label, KiteOS folder, Android folder, on)]."""
    home_dir = home_dir or paths.home()
    dirs = user_dirs(home_dir)
    on = shared(settings if settings is not None else load_settings())
    return [(key, label, dirs[xdg], android, on[key]) for key, xdg, _d, android, label in FOLDERS]
