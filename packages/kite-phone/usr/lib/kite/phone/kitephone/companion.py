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

PACKAGE = "org.kiteos.phone.companion"
AUTHORITY = PACKAGE
CATALOG_URI = "content://%s/catalog" % AUTHORITY
APK = os.environ.get("KITE_PHONE_COMPANION", "/opt/kite-phone/current/kite-phone-companion.apk")
MIN_VERSION = 2       # 2: the keep-awake screen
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
