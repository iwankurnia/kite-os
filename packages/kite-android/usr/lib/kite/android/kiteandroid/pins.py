"""The pinned Android images (/usr/share/kite/android/images.conf) and which
of them this computer has (/var/lib/kite/android/installed.json)."""
import json
import os
import re

from . import paths

# Every variant a computer may have been set up with (1.0 to 1.2: chosen at
# setup), and the one KiteOS offers now: With microG only (owner, 2026-12-18:
# "only offers micro g version"). A computer set up with another moves to it
# (the agent's migrate_old).
VARIANTS = ("VANILLA", "MICROG", "GAPPS")
OFFERED = ("MICROG",)
VARIANT_NAMES = {"VANILLA": "Android only", "MICROG": "With microG", "GAPPS": "With Google Play"}
# The Android image a variant runs on. microG needs no image of its own:
# LineageOS lets it (and only it) stand in for Google's services.
IMAGE = {"VANILLA": "VANILLA", "MICROG": "VANILLA", "GAPPS": "GAPPS"}
# The apps a variant's Android is given, in this order. With microG: microG
# itself, Aurora Store, and Morphe (owner, 2026-12-18) with Morphe's own
# microG, which the apps Morphe patches (YouTube, YouTube Music) need.
APPS = {"VANILLA": ("FDROID",),
        "MICROG": ("MICROG_GMS", "MICROG_COMPANION", "MICROG_GSF", "AURORA", "MICROG_RE", "MORPHE"),
        "GAPPS": ()}
SHA_RE = re.compile(r"^[0-9a-f]{64}$")


def load(path=None):
    """KEY=VALUE lines -> dict (comments and blank lines skipped)."""
    out = {}
    try:
        with open(path or paths.PINS, encoding="utf-8") as f:
            for raw in f:
                row = raw.strip()
                if not row or row.startswith("#") or "=" not in row:
                    continue
                key, _, value = row.partition("=")
                out[key.strip()] = value.strip()
    except OSError:
        pass
    return out


def item(pins, name):
    """One download: {url, size, sha256, date} for SYSTEM_VANILLA,
    SYSTEM_GAPPS, VENDOR or FDROID; None when the pin is missing or not a
    real checksum (an F-Droid pin still PENDING)."""
    url = pins.get(name + "_URL", "")
    sha = pins.get(name + "_SHA256", "").lower()
    if not url.startswith("https://") or not SHA_RE.fullmatch(sha):
        return None
    try:
        size = int(pins.get(name + "_SIZE", "0"))
    except ValueError:
        size = 0
    return {"name": name, "url": url, "size": size, "sha256": sha, "date": pins.get(name + "_DATE", "")}


def wanted(pins, variant):
    """What a setup of VARIANT installs: {"system": item, "vendor": item}."""
    if variant not in VARIANTS:
        raise ValueError("unknown variant %r" % variant)
    system, vendor = item(pins, "SYSTEM_" + IMAGE[variant]), item(pins, "VENDOR")
    if not system or not vendor:
        raise ValueError("images.conf has no complete pin for %s" % variant)
    return {"system": system, "vendor": vendor}


def apps(pins, variant):
    """The pinned apps VARIANT's first start installs (a pin that is missing
    is left out)."""
    return [i for i in (item(pins, name) for name in APPS.get(variant, ())) if i]


def erases(have, variant):
    """Whether going from HAVE to VARIANT starts Android as new. Only adding
    microG to Android only does not: the image stays the same, and nothing
    has to be taken out."""
    if not have or have["variant"] == variant:
        return False
    return not (have["variant"] == "VANILLA" and variant == "MICROG")


def download_size(pins, variant):
    try:
        w = wanted(pins, variant)
    except ValueError:
        return 0
    return w["system"]["size"] + w["vendor"]["size"] + sum(a["size"] for a in apps(pins, variant))


def installed(path=None):
    """{"variant", "system", "vendor", "date"} as set up, or None."""
    try:
        with open(path or paths.installed_file(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("variant") not in VARIANTS:
        return None
    return data


def update_available(pins, have):
    """True when the pinned images for the installed variant are not the ones
    installed (a newer KiteOS release moved the pin)."""
    if not have:
        return False
    try:
        w = wanted(pins, have["variant"])
    except ValueError:
        return False
    if not same_images(have, w):
        return True
    # the set-up's own apps (F-Droid, microG, Aurora Store), when this
    # computer recorded them (1.2.0 and later)
    if isinstance(have.get("apps"), dict):
        return have["apps"] != {a["name"]: a["sha256"] for a in apps(pins, have["variant"])}
    return False


def due_apps(have, record, first):
    """Which of the set-up's own apps (APPS) go into this person's Android
    now: [(name, sha256)], in order. HAVE is installed.json, RECORD what
    this person's Android was given before ({name: sha256}). At Android's
    first start every one; later each one this Android has no record of (a
    newly pinned app, a move to With microG, another account's Android) and
    each one whose pinned file changed."""
    if not have:
        return []
    shas = have.get("apps") if isinstance(have.get("apps"), dict) else {}
    out = []
    for name in APPS.get(have.get("variant"), ()):
        sha = shas.get(name, "")
        if first or (sha and record.get(name) != sha):
            out.append((name, sha))
    return out


def same_images(have, want):
    """Whether HAVE (installed.json) has WANT's two images."""
    return bool(have) and (want["system"]["sha256"], want["vendor"]["sha256"]) == (have.get("system"),
                                                                                 have.get("vendor"))


def store_of(variant, packages):
    """The app store a market: link opens in: the first of the variant's own
    that is installed (microG's companion answers such links too, and is no
    store)."""
    order = {"GAPPS": ("com.android.vending", "com.aurora.store", "org.fdroid.fdroid")}.get(
        variant, ("com.aurora.store", "org.fdroid.fdroid"))
    return next((p for p in order if p in packages), None)


def describe(pins, have):
    """"Android 13 (LineageOS 20), Android only, 27 September 2026"."""
    if not have:
        return ""
    words = [pins.get("ANDROID_NAME", "Android"), VARIANT_NAMES.get(have["variant"], have["variant"])]
    date = have.get("date") or ""
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", date)
    if m:
        months = ("January", "February", "March", "April", "May", "June", "July", "August",
                  "September", "October", "November", "December")
        words.append("%d %s %s" % (int(m.group(3)), months[int(m.group(2)) - 1], m.group(1)))
    return ", ".join(words)


def save_installed(variant, want, path=None, apps=None):
    data = {"variant": variant, "system": want["system"]["sha256"], "vendor": want["vendor"]["sha256"],
            "date": want["system"]["date"], "apps": {a["name"]: a["sha256"] for a in apps or ()}}
    path = path or paths.installed_file()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(tmp, path)
    return data
