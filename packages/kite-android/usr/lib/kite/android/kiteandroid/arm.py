"""ARM translation: Android apps built only for phones' ARM processors run
through a translator ("native bridge") inside Android. Off by default; the
person switches it on in the Android Subsystem (owner, 2026-12-09).

What KiteOS does, from the audit of 2026-12-09 (docs/android/ARM.md):
- It ships no translator (neither may be passed on, see arm.conf). One is
  downloaded on this computer when ARM translation is switched on, from a
  pinned commit of a community mirror, and every file that goes into
  Android is checked against the SHA-256 list for this release
  (/usr/share/kite/android/arm/<name>.sha256).
- By processor: Google's libndk_translation on AMD, Intel's libhoudini on
  Intel; neither elsewhere.
- Only the translator and Android's ARM libraries go in, below Android's
  /system through Waydroid's overlay. Not the translators' binfmt_misc
  entries or the start-up files that register them: Waydroid's container
  shares the kernel's binfmt_misc table with KiteOS, so they would land on
  KiteOS itself and stay after Android stops. Apps' ARM libraries (the usual
  case) need none of it; an app that starts an ARM program of its own does.
- Android's properties for the native bridge go in waydroid.cfg next to
  KiteOS's other ones (helper.configure), so a change of Android image or
  Waydroid's own `init -f` keeps them.

State: /var/lib/kite/android/arm.json {"name", "sha256"} once installed.
"""
import hashlib
import json
import os
import re
import zipfile

from . import paths, pins

PINS = os.environ.get("KITE_ANDROID_ARM_PINS", "/usr/share/kite/android/arm.conf")
LISTS = os.environ.get("KITE_ANDROID_ARM_LISTS", "/usr/share/kite/android/arm")
CPUINFO = os.environ.get("KITE_CPUINFO", "/proc/cpuinfo")
NAMES = ("LIBNDK", "LIBHOUDINI")
BY_VENDOR = {"AuthenticAMD": "LIBNDK", "GenuineIntel": "LIBHOUDINI"}
CHUNK = 1 << 20
# A file in a list: below lib/, lib64/, bin/ or etc/, plain names only.
REL_RE = re.compile(r"^(lib|lib64|bin|etc)(/[A-Za-z0-9@._+-]+)+$")

# What Android needs to load the translator into an app that has only ARM
# libraries (the same as the translators' own Android build files, without
# the ".exec" ones that only switch binfmt_misc on).
COMMON_PROPS = {
    "ro.product.cpu.abilist": "x86_64,x86,arm64-v8a,armeabi-v7a,armeabi",
    "ro.product.cpu.abilist32": "x86,armeabi-v7a,armeabi",
    "ro.product.cpu.abilist64": "x86_64,arm64-v8a",
    "ro.dalvik.vm.isa.arm": "x86",
    "ro.dalvik.vm.isa.arm64": "x86_64",
}
EXTRA_PROPS = {"LIBNDK": {"ro.ndk_translation.version": "0.2.3"}, "LIBHOUDINI": {}}
KEYS = set(COMMON_PROPS) | {"ro.dalvik.vm.native.bridge"} | {k for v in EXTRA_PROPS.values() for k in v}


class Problem(Exception):
    pass


def overlay_dir():
    """Where Waydroid lays files over Android's /system."""
    return os.path.join(paths.WAYDROID_WORK, "overlay", "system")


def state_file():
    return os.path.join(paths.SYSTEM_DIR, "arm.json")


def choose(cpuinfo=None):
    """LIBNDK on AMD, LIBHOUDINI on Intel, None on anything else."""
    try:
        with open(cpuinfo or CPUINFO, encoding="utf-8", errors="replace") as f:
            for line in f:
                key, _, value = line.partition(":")
                if key.strip() == "vendor_id":
                    return BY_VENDOR.get(value.strip())
    except OSError:
        pass
    return None


def translator(pinned, name):
    """{name, label, for, lib, size, sha256, source, urls} or None when the
    pin is missing or not a real checksum."""
    if name not in NAMES:
        return None
    sha = pinned.get(name + "_SHA256", "").lower()
    urls = [pinned[k] for k in sorted(k for k in pinned if re.fullmatch(name + r"_URL\d+", k))]
    urls = [u for u in urls if u.startswith("https://")]
    lib = pinned.get(name + "_LIB", "")
    if not pins.SHA_RE.fullmatch(sha) or not urls or not lib.endswith(".so"):
        return None
    try:
        size = int(pinned.get(name + "_SIZE", "0"))
    except ValueError:
        size = 0
    return {"name": name, "label": pinned.get(name + "_NAME", name), "for": pinned.get(name + "_FOR", ""),
            "lib": lib, "size": size, "sha256": sha, "source": pinned.get(name + "_SOURCE", ""),
            "urls": urls}


def list_path(name):
    return os.path.join(LISTS, name.lower() + ".sha256")


def file_list(name, path=None):
    """[(sha256, relative path)] of the files NAME installs."""
    out = []
    try:
        with open(path or list_path(name), encoding="utf-8") as f:
            for raw in f:
                row = raw.strip()
                if not row or row.startswith("#"):
                    continue
                sha, _, rel = row.partition("  ")
                if not pins.SHA_RE.fullmatch(sha) or not REL_RE.fullmatch(rel) or "/../" in "/%s/" % rel:
                    raise Problem("The list of %s's files is damaged (%s)." % (name, row[:80]))
                out.append((sha, rel))
    except OSError as e:
        raise Problem("The list of %s's files is missing (%s)." % (name, e))
    if not out:
        raise Problem("The list of %s's files is empty." % name)
    return out


def unpacked_size(zip_path, files):
    """Bytes the listed files take once unpacked (from the zip's index)."""
    members = members_by_rel(zip_path)
    return sum(members[rel].file_size for _sha, rel in files if rel in members)


def members_by_rel(zip_path_or_zip):
    """{path below prebuilts/: ZipInfo} for an archive of the mirror's
    repository (one top folder, the files below <top>/prebuilts/)."""
    z = zip_path_or_zip if isinstance(zip_path_or_zip, zipfile.ZipFile) else zipfile.ZipFile(zip_path_or_zip)
    out = {}
    for info in z.infolist():
        parts = info.filename.split("/")
        if len(parts) > 2 and parts[1] == "prebuilts" and not info.is_dir():
            out.setdefault("/".join(parts[2:]), info)
    return out


def inside(root, rel):
    """ROOT/REL, refused when it would end up outside ROOT."""
    path = os.path.normpath(os.path.join(root, rel))
    if not path.startswith(os.path.normpath(root) + os.sep):
        raise Problem("%s is outside Android's /system." % rel)
    return path


def extract(zip_path, files, root, progress=None):
    """Write the listed files below ROOT, each checked against its SHA-256
    while it is written; nothing is put in place until every one is right."""
    try:
        z = zipfile.ZipFile(zip_path)
    except (OSError, zipfile.BadZipFile) as e:
        raise Problem("The translator's archive cannot be opened (%s)." % e)
    with z:
        members = members_by_rel(z)
        missing = [rel for _sha, rel in files if rel not in members]
        if missing:
            raise Problem("The archive is not this translator: %d of its files are missing (%s, ...)."
                          % (len(missing), missing[0]))
        total = sum(members[rel].file_size for _sha, rel in files)
        done, written = 0, []
        try:
            for sha, rel in files:
                dest = inside(root, rel)
                make_dirs(root, os.path.dirname(dest))
                part = dest + ".kite-part"
                h = hashlib.sha256()
                with z.open(members[rel]) as src, open(part, "wb") as out:
                    written.append(part)
                    while True:
                        block = src.read(CHUNK)
                        if not block:
                            break
                        h.update(block)
                        out.write(block)
                        done += len(block)
                if h.hexdigest() != sha:
                    raise Problem("%s in the archive is not the file KiteOS checked (its checksum is wrong)."
                                  % rel)
                os.chmod(part, 0o755 if rel.startswith("bin/") else 0o644)
                if progress:
                    progress(done, total)
            for (_sha, rel), part in zip(files, written):
                os.replace(part, inside(root, rel))
            written = []
        finally:
            for part in written:
                try:
                    os.unlink(part)
                except OSError:
                    pass
    return total


def make_dirs(root, folder):
    """FOLDER (below ROOT) and its parents, 0755, never through a link."""
    rel = os.path.relpath(folder, root)
    path = root
    os.makedirs(root, mode=0o755, exist_ok=True)
    for part in [] if rel == "." else rel.split(os.sep):
        path = os.path.join(path, part)
        if os.path.islink(path):
            raise Problem("%s is a link; KiteOS does not follow it." % path)
        if not os.path.isdir(path):
            os.mkdir(path, 0o755)


def remove(files, root):
    """Delete the listed files below ROOT and the folders they leave empty."""
    folders = set()
    for _sha, rel in files:
        path = inside(root, rel)
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass
        folder = os.path.dirname(path)
        while folder != os.path.normpath(root) and folder.startswith(os.path.normpath(root) + os.sep):
            folders.add(folder)
            folder = os.path.dirname(folder)
    for folder in sorted(folders, key=len, reverse=True):
        try:
            os.rmdir(folder)
        except OSError:
            pass


def properties(name, pinned=None):
    """waydroid.cfg [properties] for NAME."""
    tr = translator(pinned if pinned is not None else pins.load(PINS), name)
    if not tr:
        raise Problem("This KiteOS release has no complete pin for %s." % name)
    return dict(COMMON_PROPS, **EXTRA_PROPS.get(name, {}), **{"ro.dalvik.vm.native.bridge": tr["lib"]})


def installed(path=None):
    """{"name", "sha256"} when a translator is installed, else None."""
    try:
        with open(path or state_file(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("name") not in NAMES:
        return None
    return data


def save_installed(name, sha256, path=None):
    path = path or state_file()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"name": name, "sha256": sha256}, f)
    os.replace(tmp, path)


def clear_installed(path=None):
    try:
        os.unlink(path or state_file())
    except FileNotFoundError:
        pass
