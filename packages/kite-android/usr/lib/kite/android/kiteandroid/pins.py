"""The pinned Android images (/usr/share/kite/android/images.conf) and which
of them this computer has (/var/lib/kite/android/installed.json)."""
import json
import os
import re

from . import paths

VARIANTS = ("VANILLA", "GAPPS")
# What the person sees for each variant (owner, 2026-12-09: both, chosen at
# setup, "Android only" first).
VARIANT_NAMES = {"VANILLA": "Android only", "GAPPS": "With Google Play"}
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
    system, vendor = item(pins, "SYSTEM_" + variant), item(pins, "VENDOR")
    if not system or not vendor:
        raise ValueError("images.conf has no complete pin for %s" % variant)
    return {"system": system, "vendor": vendor}


def download_size(pins, variant):
    try:
        w = wanted(pins, variant)
    except ValueError:
        return 0
    return w["system"]["size"] + w["vendor"]["size"]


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
    return (w["system"]["sha256"], w["vendor"]["sha256"]) != (have.get("system"), have.get("vendor"))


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


def save_installed(variant, want, path=None):
    data = {"variant": variant, "system": want["system"]["sha256"], "vendor": want["vendor"]["sha256"],
            "date": want["system"]["date"]}
    path = path or paths.installed_file()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(tmp, path)
    return data
