"""The KiteOS companion app on the phone (repo iwankurnia/kite-phone-companion).

Android only tells adb the package names and labels of apps; the icons need
an app on the phone. The companion has no internet permission and nothing
running when it is not in use. Only adb's shell may use it (it asks for
android.permission.DUMP, which ordinary apps cannot hold). It has a content
provider with two files:

  content://org.kiteos.phone.companion/catalog    JSON: {"version": 1, "apps":
        [{"package", "label", "system", "icon_hash"}]}
  content://org.kiteos.phone.companion/icon/<package>   128 px PNG

`adb exec-out content read --uri ...` copies them out. Without the companion
the app list comes from `scrcpy --list-apps` and every app gets the
generic phone icon.

Since version 2 it also has the keep-awake screen (AwakeActivity): a black
screen over the lock screen that keeps the phone from sleeping while its
apps are open here (a sleeping phone switches every display off and the
windows go black). See awake_args.
"""
import json
import os
import re
import shlex

PACKAGE = "org.kiteos.phone.companion"
AUTHORITY = PACKAGE
CATALOG_URI = "content://%s/catalog" % AUTHORITY
# companion 5+: {"auto_connect": true|false}, whether the KiteOS tile is on
STATE_URI = "content://%s/state" % AUTHORITY
APK = os.environ.get("KITE_PHONE_COMPANION", "/usr/lib/kite/phone/tools/kite-phone-companion.apk")
MIN_VERSION = 26      # 26 (1.0.26): the wallpaper, MIRROR; 25: the KiteOS lock, icon bundles, debugging on demand
# Auto-connect (companion 4+, the "KiteOS" Quick Settings tile): the companion
# switches Wireless debugging on whenever the phone joins Wi-Fi. That needs
# WRITE_SECURE_SETTINGS, which no app can ask for; the computer grants it
# over adb once the phone is paired. The companion writes no other setting.
GRANT = "android.permission.WRITE_SECURE_SETTINGS"


def read_state(data):
    """The state file -> {"auto_connect", "lock", "usb_on_demand"}, all
    False for anything unexpected (an older companion has no state, no lock,
    or switches no USB debugging itself: 1.0.24 and later do, on with a
    computer's cable and off without)."""
    try:
        state = json.loads(data.decode("utf-8") if isinstance(data, bytes) else data)
    except (ValueError, UnicodeDecodeError, AttributeError):
        state = None
    if not isinstance(state, dict):
        state = {}
    return {"auto_connect": state.get("auto_connect") is True, "lock": state.get("lock") is True,
            "usb_on_demand": state.get("usb_on_demand") is True}


def parse_state(data):
    """Is auto-connect on (the KiteOS tile)?"""
    return read_state(data)["auto_connect"]


# Companion 9+: its accessibility service (KiteService) keeps a connected
# phone from sleeping or locking by itself and shows the KiteOS lock after a
# quiet spell. The computer only says it is connected, renewed every
# LINK_RENEW s and lapsing LINK_FOR s after the last word.
SETUP_ACTIVITY = PACKAGE + "/.SetupActivity"


def connected_args(seconds, name, streaming=False):
    """`adb shell` words: this computer (NAME) is connected for SECONDS;
    STREAMING: it shows the phone's apps now (companion 17+: Wi-Fi power
    saving off meanwhile)."""
    return ["am", "broadcast", "-a", PACKAGE + ".CONNECTED", "-p", PACKAGE,
            "--ei", "for", str(int(seconds)), "--es", "name", shlex.quote(name or "KiteOS"),
            "--ez", "streaming", "true" if streaming else "false"]


def disconnected_args():
    return ["am", "broadcast", "-a", PACKAGE + ".DISCONNECTED", "-p", PACKAGE]


def setup_args():
    """Open the companion's setup on the phone (after a first pairing)."""
    return ["am", "start", "-n", SETUP_ACTIVITY]


def grant_args():
    """The adb shell command that lets the companion switch Wireless debugging."""
    return ["pm", "grant", PACKAGE, GRANT]


def wallpaper_grant_args():
    """Lets the companion read the wallpaper (Android 14+: only with "all
    files" access, an app op; companion 1.0.26+ asks for nothing else with it)."""
    return ["appops", "set", PACKAGE, "MANAGE_EXTERNAL_STORAGE", "allow"]


WALLPAPER_URI = "content://%s/wallpaper" % AUTHORITY
MAX_WALLPAPER = 2 * 1024 * 1024


def good_jpeg(data):
    return isinstance(data, bytes) and data[:3] == b"\xff\xd8\xff" and len(data) <= MAX_WALLPAPER


def mirror_args(on):
    """Companion 1.0.26+: the computer mirrors the phone's own screen (ON):
    the KiteOS lock closes and stays away; off: it shows again at once."""
    return ["am", "broadcast", "-a", PACKAGE + ".MIRROR", "-p", PACKAGE,
            "--ez", "on", "true" if on else "false"]
AWAKE_ACTIVITY = PACKAGE + "/.AwakeActivity"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
MAX_ICON = 512 * 1024


def awake_args(what, seconds=300):
    """The `adb shell` command for the keep-awake screen: "start" opens it
    (or renews it if open) for `seconds`; "renew" and "stop" are broadcasts,
    so they never open it again once it was closed (Back on the phone, or
    its time ran out). Unknown `what` -> None."""
    if what == "start":
        return ["am", "start", "--display", "0", "-n", AWAKE_ACTIVITY, "--ei", "for", str(int(seconds))]
    if what in ("renew", "stop"):
        return ["am", "broadcast", "-a", "%s.%s" % (PACKAGE, what.upper()), "-p", PACKAGE,
                "--ei", "for", str(int(seconds))]
    return None


def icon_uri(package):
    return "content://%s/icon/%s" % (AUTHORITY, package)


ICONS_AT_ONCE = 40      # icons in one read (companion 1.0.23 and later); the companion takes up to 60


def icons_uri(packages):
    """Several icons in one read: a round trip each took minutes over Wi-Fi."""
    return "content://%s/icons/%s" % (AUTHORITY, "+".join(packages))


def parse_icon_bundle(data):
    """The icons read's bytes -> {package: png}: for each, the name's length
    (4 bytes, big-endian), the name, the PNG's length, the PNG. Whatever is
    not that (an older companion's error text, a cut-off read) ends it."""
    out = {}
    if not isinstance(data, bytes):
        return out
    i = 0
    while i + 4 <= len(data):
        n = int.from_bytes(data[i:i + 4], "big")
        if not 0 < n <= 255 or i + 4 + n + 4 > len(data):
            break
        try:
            name = data[i + 4:i + 4 + n].decode("ascii")
        except UnicodeDecodeError:
            break
        i += 4 + n
        size = int.from_bytes(data[i:i + 4], "big")
        if size > MAX_ICON or i + 4 + size > len(data):
            break
        png = data[i + 4:i + 4 + size]
        i += 4 + size
        if good_png(png):
            out[name] = png
    return out


def parse_version(text):
    """`pm list packages --show-versioncode PACKAGE` -> versionCode or 0."""
    for line in text.splitlines():
        m = re.match(r"^package:(\S+)\s+versionCode:(\d+)", line.strip())
        if m and m.group(1) == PACKAGE:
            return int(m.group(2))
    return 0


def parse_catalog(data):
    """The catalog's bytes -> [{package, label, system, icon_hash}] or None
    when it is not the companion's JSON (an old companion, an error text)."""
    try:
        doc = json.loads(data.decode("utf-8") if isinstance(data, bytes) else data)
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(doc, dict) or not isinstance(doc.get("apps"), list):
        return None
    out = []
    for a in doc["apps"]:
        if isinstance(a, dict) and isinstance(a.get("package"), str):
            out.append({"package": a["package"], "label": str(a.get("label") or ""),
                        "system": bool(a.get("system")), "icon_hash": str(a.get("icon_hash") or "")})
    return out


def good_png(data):
    return isinstance(data, bytes) and data.startswith(PNG_MAGIC) and len(data) <= MAX_ICON
