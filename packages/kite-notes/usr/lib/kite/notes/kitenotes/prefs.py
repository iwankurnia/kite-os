"""KiteOS Notes settings of this computer (never synced): where the notes
folder is, Touch draws or Pen only, each tool's colour and width, and the
last notebook. ~/.config/kite/notes.json.

Touch draws / Pen only is kept per computer. It starts as Touch draws; the
first time a pen writes, Notes switches to Pen only by itself (owner,
2026-12-18: "automatically detect for pen"; with a note and Undo). Once the
person has pressed the button, only the button changes it (OneNote's "Draw
with Touch" is often reported to switch back by itself; this one never does)."""
import copy
import json
import os

PEN_COLOURS = ("#1b1b1f", "#1d3a8a", "#c62828", "#2e7d32", "#ef6c00", "#7b1fa2")
HIGHLIGHTER_COLOURS = ("#ffd600", "#7cf27c", "#ff80ab", "#80d8ff", "#ffab40")
TEXT_COLOURS = PEN_COLOURS
PEN_WIDTHS = (30, 50, 90)               # model units (0.30, 0.50, 0.90 mm)
HIGHLIGHTER_WIDTHS = (300, 500, 800)
ERASER_SIZES = (150, 350, 800)          # radius, model units

DEFAULTS = {
    "folder": None,                     # None: ~/Documents/Notes
    "mode": "touch",                    # "touch": a finger writes; "pen": a finger moves the page
    "mode_chosen": False,               # True once the person pressed the toggle: never switched for them again
    "tool": "pen",
    "pen": {"colour": PEN_COLOURS[1], "width": PEN_WIDTHS[1]},
    "highlighter": {"colour": HIGHLIGHTER_COLOURS[0], "width": HIGHLIGHTER_WIDTHS[1]},
    "eraser": {"mode": "stroke", "size": ERASER_SIZES[1]},
    "text": {"colour": TEXT_COLOURS[0], "size": 140, "bold": False},
    "sync": True,                       # commit and push when the folder is a git repository
    "last": None,                       # the notebook open when the app was closed
    "zoom": {},                         # notebook id -> zoom
}


def path():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "kite", "notes.json")


def default_folder():
    try:
        from gi.repository import GLib
        docs = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOCUMENTS)
    except Exception:                   # noqa: BLE001
        docs = None
    if not docs or os.path.realpath(docs) == os.path.realpath(os.path.expanduser("~")):
        docs = os.path.join(os.path.expanduser("~"), "Documents")
    return os.path.join(docs, "Notes")


def load():
    prefs = copy.deepcopy(DEFAULTS)
    try:
        with open(path(), encoding="utf-8") as f:
            saved = json.load(f)
    except (OSError, ValueError):
        saved = {}
    if isinstance(saved, dict):
        for key, value in saved.items():
            if key in prefs and isinstance(prefs[key], dict) and isinstance(value, dict):
                prefs[key].update(value)
            elif key in prefs:
                prefs[key] = value
    if prefs["mode"] not in ("touch", "pen"):
        prefs["mode"] = "touch"
    if prefs["tool"] not in ("pen", "highlighter", "eraser", "lasso", "text"):
        prefs["tool"] = "pen"
    if prefs["eraser"].get("mode") not in ("stroke", "partial"):
        prefs["eraser"]["mode"] = "stroke"
    return prefs


def save(prefs):
    target = path()
    os.makedirs(os.path.dirname(target), exist_ok=True)
    tmp = target + ".part"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(prefs, f, indent=2, sort_keys=True)
    os.replace(tmp, target)


def folder(prefs):
    return prefs.get("folder") or default_folder()
