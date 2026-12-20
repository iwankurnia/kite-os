"""Settings > Search: what the page reads and changes, without GTK.

Where each choice lives (LocalSearch 3.8, Debian's tracker-extract):

    Index files for search   shell.ini search_index (kiteshell/indexer.py
                             starts or ends the indexer when it changes)
    Find my files            GSettings org.freedesktop.Tracker3.Miner.Files
                             index-recursive-directories / -single-directories:
                             Classic = KiteOS's default (the libraries, see
                             60_kite-search.gschema.override), Enhanced = the
                             whole home folder
    Search inside files      GSettings org.freedesktop.Tracker3.Extract
                             max-bytes: 0 reads no text (names only)
    Excluded folders         a `.trackerignore` file in each folder (the
                             indexer leaves out a folder holding one; checked
                             on 3.8.2: an absolute path in ignored-directories
                             is NOT honoured), listed in
                             ~/.config/kite/search-excluded so the page can
                             show and remove them
    Rebuild the index        `localsearch reset -s` (ends the indexer and
                             deletes its database), then the indexer is
                             started again

The indexer follows its GSettings at once. Two changes need a nudge, found
on 3.8.2: a folder taken off the excluded list, and Enhanced (the home
folder, until then indexed without its subfolders), are only looked at
again after IndexLocation (org.freedesktop.Tracker3.Miner.Files.Index on
org.freedesktop.LocalSearch3.Control) for that folder.
"""
import os

from . import util

MINER_SCHEMA = "org.freedesktop.Tracker3.Miner.Files"
EXTRACT_SCHEMA = "org.freedesktop.Tracker3.Extract"
SERVICE = "org.freedesktop.LocalSearch3"
CONTROL = "org.freedesktop.LocalSearch3.Control"
INDEX_PATH = "/org/freedesktop/Tracker3/Miner/Files/Index"
INDEX_IFACE = "org.freedesktop.Tracker3.Miner.Files.Index"
MINER_PATH = "/org/freedesktop/Tracker3/Miner/Files"
MINER_IFACE = "org.freedesktop.Tracker3.Miner"
ENABLED_KEY = "search_index"
MARKER = ".trackerignore"
MARKER_TEXT = "# Left out of search by KiteOS (Settings > Search). Remove it there.\n"
ENHANCED = (["$HOME"], [])
CONTENT_BYTES = 1048576            # the gschema override's max-bytes
PAUSE_REASON = "Battery saver"     # kiteshell/indexer.py's pause
MODES = (("classic", "Classic"), ("enhanced", "Enhanced"))
MODE_NOTES = {
    "classic": "Desktop, Documents, Downloads, Music, Pictures, Videos and the files in your home folder",
    "enhanced": "Your whole home folder, with every folder in it",
}


def schemas():
    """{schema id: True} for the indexer's settings this computer has."""
    from gi.repository import Gio
    source = Gio.SettingsSchemaSource.get_default()
    return {s: source is not None and source.lookup(s, True) is not None for s in (MINER_SCHEMA, EXTRACT_SCHEMA)}


def installed():
    return all(schemas().values())


def enabled(values):
    """The switch, from shell.ini's [kite-shell] VALUES (on unless set off)."""
    value = (values or {}).get(ENABLED_KEY)
    return True if value in (None, "") else str(value).strip().lower() in ("true", "1", "yes", "on")


def home():
    return os.path.normpath(os.path.expanduser("~"))


def mode_of(recursive, single=()):
    """'enhanced' when the whole home folder is indexed with its folders,
    else 'classic'."""
    h = home()
    for d in recursive or ():
        if d in ("$HOME", "~") or os.path.normpath(os.path.expanduser(d)) == h:
            return "enhanced"
    return "classic"


# ------------------------------------------------------- excluded folders --
def excluded_path():
    return os.path.join(util.config_dir(), "search-excluded")


def read_excluded():
    out = []
    for line in util.read_text(excluded_path()).splitlines():
        line = line.strip()
        if line and not line.startswith("#") and line not in out:
            out.append(line)
    return out


def write_excluded(paths):
    text = "# Folders Settings > Search leaves out of search (each holds a %s file)\n" % MARKER
    util.write_atomic(excluded_path(), text + "".join(p + "\n" for p in paths))


def exclude(folder):
    """Leave FOLDER out: put the marker in it and list it. The new list;
    OSError when the folder cannot take the marker (read-only, gone)."""
    folder = os.path.normpath(folder)
    marker = os.path.join(folder, MARKER)
    if not os.path.isdir(folder):
        raise OSError("%s is not a folder" % folder)
    if not os.path.exists(marker):
        with open(marker, "w", encoding="utf-8") as f:
            f.write(MARKER_TEXT)
    paths = read_excluded()
    if folder not in paths:
        paths.append(folder)
        write_excluded(paths)
    return paths


def include(folder):
    """Take FOLDER off the list and out of hiding: its marker goes when it
    is ours (a marker the person made by hand stays). The new list."""
    folder = os.path.normpath(folder)
    marker = os.path.join(folder, MARKER)
    try:
        with open(marker, encoding="utf-8") as f:
            ours = f.read() in ("", MARKER_TEXT)
        if ours:
            os.remove(marker)
    except OSError:
        pass
    paths = [p for p in read_excluded() if p != folder]
    write_excluded(paths)
    return paths


def label_for(folder):
    """A folder as the list shows it: ~ for the home folder."""
    h = home()
    if folder == h:
        return "Home"
    if folder.startswith(h + os.sep):
        return "~" + folder[len(h):]
    return folder


# ----------------------------------------------------------------- status --
def status_text(installed_, enabled_, running, status=None, progress=None, reasons=(), count=None):
    """(title, detail) for the status row."""
    if not installed_:
        return ("Not installed", "Start finds apps and settings only. The indexer comes with the "
                                 "tracker-extract package.")
    if not enabled_:
        return ("Off", "Start finds apps and settings only")
    if not running:
        return ("Starting", "The indexer starts shortly after you sign in")
    items = "" if count is None else ("1 item" if count == 1 else "{:,} items".format(count))
    if reasons:
        if PAUSE_REASON in reasons:
            return ("Paused in Battery saver", items or None)
        return ("Paused", ", ".join(r for r in reasons if r) or None)
    if status in (None, "", "Idle"):
        return ("Up to date", items or None)
    percent = "" if progress is None else " (%d%%)" % round(max(0.0, min(1.0, progress)) * 100)
    return ("Indexing" + percent, items or None)


def rebuild_argv():
    return ["localsearch", "reset", "-s"]
