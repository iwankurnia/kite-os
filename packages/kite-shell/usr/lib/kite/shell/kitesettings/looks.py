"""What Appearance and Apps choose from: wallpapers, icon themes, the apps
that can open a kind of file. No GTK here (Gio is used for the apps).
"""
import os

from . import util

PICTURES = (".jpg", ".jpeg", ".png", ".webp")
TEXT_SIZES = ((0.9, "Small"), (1.0, "Normal"), (1.1, "Large"), (1.25, "Larger"), (1.5, "Largest"))
CURSOR_SIZES = ((24, "Normal"), (32, "Large"), (48, "Larger"), (64, "Largest"))
PREFERRED_ICONS = ("KiteOS", "Papirus-Light", "Papirus", "Papirus-Dark")
HIDDEN_ICONS = {"hicolor", "default", "locolor", "HighContrast", "ContrastHigh"}


def backgrounds_dir():
    return os.environ.get("KITE_BACKGROUNDS", "/usr/share/backgrounds/kite")


def wallpapers(folder=None):
    """[(path, name)] of KiteOS's wallpapers: the pictures of the folder
    without the login screen's own ("login-*"), by name."""
    folder = folder or backgrounds_dir()
    try:
        names = sorted(os.listdir(folder), key=str.lower)
    except OSError:
        return []
    out = []
    for name in names:
        stem, ext = os.path.splitext(name)
        if ext.lower() in PICTURES and not stem.startswith("login-"):
            out.append((os.path.join(folder, name), stem.replace("-", " ").replace("_", " ").capitalize()))
    return out


def nearest(choices, value):
    """The choice (first item of each pair) closest to VALUE."""
    return min((c for c, _ in choices), key=lambda c: abs(c - value))


def icon_dirs():
    data = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    system = (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
    dirs = [os.path.expanduser("~/.icons"), os.path.join(data, "icons")]
    dirs += [os.path.join(d, "icons") for d in system if d]
    seen, out = set(), []
    for d in dirs:
        if d not in seen:
            seen.add(d)
            out.append(d)
    return out


def read_index(path):
    """The [Icon Theme] keys of an index.theme file."""
    keys, inside = {}, False
    for line in util.read_text(path).splitlines():
        line = line.strip()
        if line.startswith("["):
            if inside:
                break
            inside = line == "[Icon Theme]"
        elif inside and "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            keys[k.strip()] = v.strip()
    return keys


def icon_themes(dirs=None):
    """[(id, name)] of the icon themes that hold app icons (not the ones
    that are only mouse pointers): KiteOS's and Papirus first, then by name."""
    found = {}
    for folder in dirs or icon_dirs():
        try:
            names = os.listdir(folder)
        except OSError:
            continue
        for name in names:
            if name in found or name in HIDDEN_ICONS:
                continue
            index = read_index(os.path.join(folder, name, "index.theme"))
            if not index.get("Directories") or index.get("Hidden", "false").lower() == "true":
                continue
            found[name] = index.get("Name") or name
    order = {name: i for i, name in enumerate(PREFERRED_ICONS)}
    return sorted(found.items(), key=lambda item: (order.get(item[0], len(order)), item[1].lower()))


# -------------------------------------------------------------- default apps --
# (key, title, the kind that decides which apps are offered, every kind set)
DEFAULT_APPS = (
    ("browser", "Web browser", "x-scheme-handler/http",
     ("x-scheme-handler/http", "x-scheme-handler/https", "text/html", "application/xhtml+xml")),
    ("mail", "Email", "x-scheme-handler/mailto", ("x-scheme-handler/mailto",)),
    ("files", "File manager", "inode/directory", ("inode/directory",)),
    ("text", "Text editor", "text/plain", ("text/plain",)),
    ("images", "Image viewer", "image/jpeg",
     ("image/jpeg", "image/png", "image/gif", "image/webp", "image/bmp", "image/svg+xml", "image/tiff")),
    ("video", "Video player", "video/mp4",
     ("video/mp4", "video/x-matroska", "video/webm", "video/quicktime", "video/x-msvideo", "video/mpeg",
      "video/ogg")),
    ("music", "Music player", "audio/mpeg",
     ("audio/mpeg", "audio/flac", "audio/ogg", "audio/x-wav", "audio/mp4", "audio/aac", "audio/x-vorbis+ogg",
      "audio/opus")),
)


def apps_for(kind):
    """([(desktop id, name)], id of the default or None) for a kind of file."""
    from gi.repository import Gio
    apps = []
    for app in Gio.AppInfo.get_all_for_type(kind):
        if app.get_id() and app.should_show() and app.get_id() not in [a[0] for a in apps]:
            apps.append((app.get_id(), app.get_display_name() or app.get_name()))
    default = Gio.AppInfo.get_default_for_type(kind, kind.startswith("x-scheme-handler/"))
    default_id = default.get_id() if default is not None else None
    if default_id and default_id not in [a[0] for a in apps]:
        apps.insert(0, (default_id, default.get_display_name() or default.get_name()))
    return sorted(apps, key=lambda a: a[1].lower()), default_id


def set_default_app(desktop_id, kinds):
    """Make an app the one that opens every kind in KINDS; the kinds it
    could not be set for are returned."""
    from gi.repository import Gio, GLib
    app = Gio.DesktopAppInfo.new(desktop_id)
    failed = []
    if app is None:
        return list(kinds)
    for kind in kinds:
        try:
            app.set_as_default_for_type(kind)
        except GLib.Error:
            failed.append(kind)
    return failed
