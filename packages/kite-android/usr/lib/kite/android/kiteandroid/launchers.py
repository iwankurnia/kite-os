"""Android apps in Start and on the taskbar.

Waydroid's session writes a launcher per Android app (waydroid.<pkg>.desktop,
"waydroid app launch <pkg>") whenever Android starts and whenever an app is
installed or removed. KiteOS starts the session with its own XDG_DATA_HOME, so
those files land in ~/.local/share/kite/android/applications and are never
shown; this module turns each into a KiteOS launcher with the same name in
~/.local/share/applications: it opens the app through kite-androidd (which
starts Android when it is not running), and its name matches the app's
window (app id waydroid.<pkg>), so the taskbar puts the window on the
launcher's button. The launchers stay while Android is stopped: that is the
point of them.
"""
import os
import re

from . import paths

PKG_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+$")
PREFIX, SUFFIX = "waydroid.", ".desktop"
MARK = "X-KiteOS-Android"
ANDROIDCTL = "androidctl"


def valid_package(pkg):
    return bool(pkg) and len(pkg) <= 200 and bool(PKG_RE.fullmatch(pkg))


def package_of(filename):
    """"waydroid.org.fdroid.fdroid.desktop" -> "org.fdroid.fdroid", else None."""
    if not (filename.startswith(PREFIX) and filename.endswith(SUFFIX)):
        return None
    pkg = filename[len(PREFIX):-len(SUFFIX)]
    return pkg if valid_package(pkg) else None


def clean_text(text, limit=80):
    text = re.sub(r"[\x00-\x1f\x7f]", " ", text or "")
    return re.sub(r"\s+", " ", text).strip()[:limit]


def read_entry(path):
    """The [Desktop Entry] keys of a .desktop file (other groups skipped)."""
    out, group = {}, None
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for raw in f:
                row = raw.rstrip("\n")
                if row.startswith("["):
                    group = row.strip()
                    continue
                if group != "[Desktop Entry]" or "=" not in row or row.startswith("#"):
                    continue
                key, _, value = row.partition("=")
                out[key.strip()] = value.strip()
    except OSError:
        return None
    return out


def app_from(path, icons=None):
    """{pkg, name, icon, hidden} from one of Waydroid's launchers, or None."""
    pkg = package_of(os.path.basename(path))
    entry = read_entry(path) if pkg else None
    if not entry:
        return None
    name = clean_text(entry.get("Name", "")) or pkg
    icon = entry.get("Icon", "")
    want = os.path.join(icons or paths.icons_dir(), pkg + ".png")
    # only Waydroid's own icon file for this package, nothing else on disk
    if icon != want or not os.path.isfile(want):
        icon = want if os.path.isfile(want) else "waydroid"
    hidden = entry.get("NoDisplay", "").lower() == "true"
    return {"pkg": pkg, "name": name, "icon": icon, "hidden": hidden}


def render(app):
    """The KiteOS launcher's text for APP."""
    pkg = app["pkg"]
    rows = [
        "[Desktop Entry]",
        "Type=Application",
        "Name=" + app["name"],
        "Comment=Android app",
        "Exec=%s open %s" % (ANDROIDCTL, pkg),
        "Icon=" + app["icon"],
        "StartupWMClass=" + PREFIX + pkg,
        "Categories=X-KiteOS-Android;",
        "Terminal=false",
        "Actions=info;",
        MARK + "=true",
    ]
    if app.get("hidden"):
        rows.append("NoDisplay=true")
    rows += ["", "[Desktop Action info]", "Name=App info", "Exec=%s info %s" % (ANDROIDCTL, pkg), ""]
    return "\n".join(rows)


def ours(path):
    entry = read_entry(path)
    return bool(entry) and entry.get(MARK) == "true"


def list_apps(private=None, icons=None):
    """Every Android app Waydroid has a launcher for, by name."""
    private = private or paths.private_apps()
    try:
        names = os.listdir(private)
    except OSError:
        return []
    apps = [a for a in (app_from(os.path.join(private, n), icons) for n in names) if a]
    return sorted(apps, key=lambda a: (a["name"].lower(), a["pkg"]))


def sync(private=None, target=None, icons=None):
    """Make ~/.local/share/applications match Waydroid's launchers: write or
    rewrite ours, remove ours whose app is gone. Never touches a file that is
    not ours. Returns (written, removed) package lists."""
    target = target or paths.apps_dir()
    apps = {a["pkg"]: a for a in list_apps(private, icons)}
    written, removed = [], []
    os.makedirs(target, exist_ok=True)
    for pkg, app in apps.items():
        path = os.path.join(target, PREFIX + pkg + SUFFIX)
        text = render(app)
        if os.path.exists(path) and not ours(path):
            continue                          # someone's own launcher: leave it
        try:
            with open(path, encoding="utf-8") as f:
                if f.read() == text:
                    continue
        except OSError:
            pass
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
        written.append(pkg)
    try:
        names = os.listdir(target)
    except OSError:
        names = []
    for name in names:
        pkg = package_of(name)
        if pkg and pkg not in apps and ours(os.path.join(target, name)):
            try:
                os.unlink(os.path.join(target, name))
                removed.append(pkg)
            except OSError:
                pass
    return written, removed


def remove_all(target=None):
    """Take every KiteOS Android launcher away (Erase apps and data)."""
    target = target or paths.apps_dir()
    try:
        names = os.listdir(target)
    except OSError:
        return
    for name in names:
        if package_of(name) and ours(os.path.join(target, name)):
            try:
                os.unlink(os.path.join(target, name))
            except OSError:
                pass
