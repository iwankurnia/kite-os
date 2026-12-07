"""One phone app in one KiteOS window: how scrcpy is started for it.

Each app gets its own virtual display on the phone (scrcpy --new-display
--start-app), sized like a phone screen (360 dp wide) and resized with the
window (--flex-display). The window's Wayland app id is phone.<id>.<package>
(SDL_APP_ID), and a .desktop file of the same name gives the taskbar and
Start the app's name and icon.

The display is a phone's 360 x 640 dp at the screen's own scale (160 dpi at
scale 1, 320 at 2), so text and buttons are the size of KiteOS's own; a
screen too short for 640 gets a shorter one. Android's own navigation bar
and taskbar are left off the display (right-click is Back).

Battery: the stream is decoded on the computer (scrcpy 5 uses the graphics
chip where it can). Frame rate and bit rate follow the power mode in
/run/kite/power, read when the app is opened:
  ac / full   60 fps, 8 Mbit/s
  balanced    30 fps, 4 Mbit/s
  saving      15 fps, 2 Mbit/s
"""
import json
import subprocess
import os
import re

from . import adb as adbmod
from . import registry

POWER_FILE = os.environ.get("KITE_POWER_FILE", "/run/kite/power")

PROFILES = {
    "full": (60, "8M"),
    "ac": (60, "8M"),
    "balanced": (30, "4M"),
    "saving": (15, "2M"),
}
PHONE_DP = (360, 640)
TITLE_ROOM = 90            # title bar, taskbar and a margin, in screen points


def display_size(scale=1.0, room=None):
    """--new-display's WIDTHxHEIGHT/DPI: 360 x 640 dp at SCALE, shorter when
    ROOM (the screen's free height, in points) cannot fit it."""
    scale = min(max(float(scale or 1.0), 1.0), 4.0)
    w, h = PHONE_DP
    if room:
        h = max(400, min(h, int(room) - TITLE_ROOM))
    return "%dx%d/%d" % (round(w * scale), round(h * scale), round(160 * scale))


def parse_outputs(text):
    """`wlr-randr --json` -> (largest scale, smallest height in points) of
    the screens that are on, or (1.0, None)."""
    try:
        outs = json.loads(text)
    except ValueError:
        return 1.0, None
    scale, room = 1.0, None
    for o in outs if isinstance(outs, list) else []:
        if not isinstance(o, dict) or not o.get("enabled"):
            continue
        s = float(o.get("scale") or 1.0)
        scale = max(scale, s)
        mode = next((m for m in o.get("modes", []) if m.get("current")), None)
        if mode and mode.get("height"):
            h = mode["height"] / s
            if o.get("transform") in ("90", "270", "flipped-90", "flipped-270"):
                h = mode["width"] / s
            room = h if room is None else min(room, h)
    return scale, room


def screen():
    try:
        p = subprocess.run(["wlr-randr", "--json"], capture_output=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return 1.0, None
    return parse_outputs(p.stdout.decode("utf-8", "replace")) if p.returncode == 0 else (1.0, None)
# A launch that ends this soon with an error is tried once more, with the app
# stopped first ("+package"): a virtual display that came up empty (the app
# was already running on the phone's own screen) is the usual cause.
QUICK_FAIL = 8.0


def power_mode(path=None):
    try:
        with open(path or POWER_FILE, encoding="utf-8") as f:
            mode = f.read().strip()
    except OSError:
        return "balanced"
    return mode if mode in PROFILES else "balanced"


def app_id(phone_id, package):
    return "phone.%s.%s" % (phone_id, package)


def scrcpy_args(serial, package, label, mode="balanced", audio=True, restart=False, size=None,
                screen_off=False):
    fps, rate = PROFILES.get(mode, PROFILES["balanced"])
    size = size or display_size()
    start = ("+" if restart else "") + package
    args = [
        "--serial=" + serial,
        "--new-display=" + size,
        "--flex-display",
        "--no-vd-system-decorations",
        # Typing: letters go to the phone as text, other keys (Enter, arrows,
        # Ctrl+C) as key events. Text is what KiteOS's on-screen keyboard
        # sends, so this works with it as well as with a real keyboard (the
        # "uhid" physical-keyboard mode only passes key positions and drops
        # the on-screen keyboard's text). The phone's own on-screen keyboard is
        # hidden: the laptop's keyboard, or KiteOS's, does the typing.
        "--keyboard=sdk",
        "--prefer-text",
        "--display-ime-policy=hide",
        "--start-app=" + start,
        "--window-title=" + (registry.clean_text(label) or package),
        "--max-fps=%d" % fps,
        "--video-bit-rate=" + rate,
        "--no-terminal-title",
    ]
    if not audio:
        args.append("--no-audio")
    if screen_off:
        # The phone's own screen goes dark while its apps show here; the
        # phone stays awake (the companion's keep-awake screen, which this
        # turns dark with everything else on the phone's own screen).
        args.append("--turn-screen-off")
    return args


# Settings, in ~/.config/kite/phone.json. screen_off: the phone's own screen
# is dark while its apps are open here. sound: the phone's sound plays here.
DEFAULTS = {"screen_off": False, "sound": True}


def settings_path():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "kite", "phone.json")


def load_settings(path=None):
    out = dict(DEFAULTS)
    try:
        with open(path or settings_path(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return out
    if isinstance(data, dict):
        for k, v in DEFAULTS.items():
            if isinstance(data.get(k), type(v)):
                out[k] = data[k]
    return out


def save_settings(values, path=None):
    out = load_settings(path)
    for k, v in values.items():
        if k in DEFAULTS and isinstance(v, type(DEFAULTS[k])):
            out[k] = v
    registry.save_json(path or settings_path(), out)
    return out


# The phone's user state: RUNNING_LOCKED after a restart until the first
# unlock (no ordinary app runs then), RUNNING_UNLOCKED after.
USER_STATE_COMMAND = "am get-started-user-state $(am get-current-user)"


# Graphics drivers whose buffer sharing breaks scrcpy's window: on VMware's
# vmwgfx, Wayfire refuses the window's buffers ("importing the supplied
# dmabufs failed") and closes it; drawing with Mesa's software OpenGL works
# (tried 2026-12-07). Real graphics chips are left alone.
SOFTWARE_GL_DRIVERS = {"vmwgfx"}
SYS = os.environ.get("KITE_SYS", "/sys")


def gpu_drivers(sys_root=None):
    """The kernel drivers of the computer's graphics devices (/sys/class/drm)."""
    folder = os.path.join(sys_root or SYS, "class", "drm")
    out = set()
    try:
        names = os.listdir(folder)
    except OSError:
        return out
    for name in names:
        if re.fullmatch(r"card\d+", name):
            link = os.path.join(folder, name, "device", "driver")
            if os.path.islink(link):
                out.add(os.path.basename(os.readlink(link)))
    return out


def scrcpy_env(base, phone_id, package, adb_path, server_path=None, drivers=None):
    env = adbmod.own_server(base)
    if (gpu_drivers() if drivers is None else drivers) & SOFTWARE_GL_DRIVERS:
        env["LIBGL_ALWAYS_SOFTWARE"] = "1"
    env["SDL_APP_ID"] = app_id(phone_id, package)
    env["ADB"] = adb_path
    if server_path:
        env["SCRCPY_SERVER_PATH"] = server_path
    if env.get("WAYLAND_DISPLAY"):
        env["SDL_VIDEO_DRIVER"] = "wayland"
    return env


def desktop_entry(phone_id, package, label, phone_name, icon=None):
    """The .desktop text for one phone app. Exec opens it through phonectl,
    so Start and taskbar pins work after a restart too. Start puts it in a
    section of its own, "Apps on <phone>" (the X-KiteOS-Phone keys), not in
    All apps. TryExec hides it everywhere once KiteOS Phone is taken off."""
    label = registry.clean_text(label) or package
    phone_name = registry.clean_text(phone_name) or "Phone"
    lines = [
        "[Desktop Entry]",
        "Type=Application",
        "Name=%s" % label,
        "Comment=%s on %s" % (label, phone_name),
        "TryExec=phonectl",
        "Exec=phonectl launch %s %s" % (phone_id, package),
        "Icon=%s" % (icon or "phone"),
        "StartupWMClass=%s" % app_id(phone_id, package),
        "Categories=X-KiteOS-Phone;",
        "Terminal=false",
        "X-KiteOS-Phone=%s" % phone_id,
        "X-KiteOS-Phone-Name=%s" % phone_name,
        "",
    ]
    return "\n".join(lines)


def desktop_path(phone_id, package):
    return os.path.join(registry.apps_dir(), app_id(phone_id, package) + ".desktop")


def write_desktop(phone_id, package, label, phone_name):
    return _write_desktop(phone_id, package, label, phone_name)[0]


def _write_desktop(phone_id, package, label, phone_name):
    """-> (path, whether the file was written)."""
    if not (registry.valid_id(phone_id) and registry.valid_package(package)):
        raise ValueError("bad phone or package name")
    icon = os.path.join(registry.icons_dir(phone_id), package + ".png")
    text = desktop_entry(phone_id, package, label, phone_name, icon if os.path.isfile(icon) else None)
    path = desktop_path(phone_id, package)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        with open(path, encoding="utf-8") as f:
            if f.read() == text:
                return path, False
    except OSError:
        pass
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)
    return path, True


def sync_launchers(phone_id, apps, phone_name):
    """A launcher for every app on the phone (Start lists them all, as macOS
    lists iPhone apps), and none for an app that is gone from it. Only
    files that change are written, so Start re-reads little. With no apps
    every launcher of the phone goes (the phone is away: Start shows a
    phone's apps only while it is connected). -> (written, removed) counts."""
    if not registry.valid_id(phone_id):
        raise ValueError("bad phone name")
    want = {a["package"]: a for a in apps if registry.valid_package(a.get("package"))}
    written = removed = 0
    for pkg, a in want.items():
        if _write_desktop(phone_id, pkg, a.get("label") or pkg, phone_name)[1]:
            written += 1
    prefix = "phone.%s." % phone_id
    folder = registry.apps_dir()
    if os.path.isdir(folder):
        for name in os.listdir(folder):
            if name.startswith(prefix) and name.endswith(".desktop") and name[len(prefix):-8] not in want:
                os.unlink(os.path.join(folder, name))
                removed += 1
    return written, removed


LIST_RE = re.compile(r"^\s*([-*])\s+(.*?)\s{2,}([A-Za-z][\w.]*)\s*$")


def parse_list_apps(text):
    """`scrcpy --list-apps`: " * Label   package" (system app) or " - Label   package"."""
    out = []
    for line in text.splitlines():
        m = LIST_RE.match(line)
        if m and registry.valid_package(m.group(3)):
            out.append({"package": m.group(3), "label": m.group(2).strip(), "system": m.group(1) == "*"})
    return out


ERROR_RE = re.compile(r"ERROR:\s*(.*)")


def failure_reason(log):
    """The words to show when a phone app would not open, from scrcpy's log."""
    low = log.lower()
    if "device" in low and ("not found" in low or "disconnected" in low or "offline" in low
                            or "could not find any adb device" in low):
        return "The phone is not connected."
    if "unauthorized" in low:
        return "The phone has not allowed this computer yet. Check the phone's screen."
    if "new-display" in low and ("not supported" in low or "android 10" in low):
        return "This phone cannot open apps in their own window (Android 10 or newer is needed)."
    if "start-app" in low and "android 11" in low:
        return "This phone cannot open apps from here (Android 11 or newer is needed)."
    errors = ERROR_RE.findall(log)
    if errors:
        return registry.clean_text(errors[-1], 160)
    return "The app could not be opened."
