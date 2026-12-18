"""The root side of the KiteOS Android Subsystem, run through pkexec by
kite-androidd. Two programs, two polkit actions (org.kiteos.android.policy):

  kite-android-setup install MICROG          download the pinned images, check
                                             them, unpack, set Waydroid up
  kite-android-setup update                  the same for the installed variant
                                             (apps and data are kept)
  kite-android-setup erase                   the calling user's Android apps
                                             and data (images kept)
  kite-android-setup arm-on [LIBNDK|LIBHOUDINI]  ARM translation on: download
                                             the translator for this processor
                                             (or the one named), check each
                                             file, put it in Android (arm.py)
  kite-android-setup arm-file [NAME]         the same from an archive on stdin
                                             (the person's own copy; the
                                             agent opens it as that person)
  kite-android-setup arm-off                 ARM translation off: its files go
      (an administrator's password once: auth_admin_keep)

  kite-android-run prepare                   before Android starts: no shared
                                             folder left mounted
  kite-android-run share                     once Android runs: mount the
                                             calling user's shared folders
                                             into Android's storage
  kite-android-run release                   unmount them, stop Waydroid's
                                             container service
  kite-android-run android-id                the Android ID Google asks for
      (the person at the computer, no password: it touches only that
      person's own folders and Waydroid's service)

Progress goes to stdout as one JSON object per line, for the Android app:
{"step": "download", "what": "system", "done": N, "total": N}, ...;
{"error": "..."} on failure. Nothing here takes a path from its caller: the
user is PKEXEC_UID, the folders are that user's.
"""
import configparser
import hashlib
import json
import os
import pwd
import subprocess
import sys
import time
import urllib.request
import zipfile

from . import arm, gpu, paths, pins, shares, windows

USER_AGENT = "KiteOS-Android-Subsystem"
CHUNK = 1 << 20
# Unpacked images take about 2.3 times their zips (VMware test VM, LineageOS
# 20 Android only: 1.04 GB of zips, 2.39 GB of images); 2.5 leaves room. The
# zips are deleted after unpacking.
UNPACK_FACTOR = 2.5
# How long share() waits for Android to bind its storage after it is ready.
STORAGE_WAIT = 30
WAYDROID = os.environ.get("KITE_WAYDROID", "waydroid")
SYSTEMCTL = os.environ.get("KITE_SYSTEMCTL", "systemctl")
BINDFS = os.environ.get("KITE_BINDFS", "bindfs")
# What KiteOS sets in waydroid.cfg [properties]: each app in its own window
# (owner, 2026-12-09); Waydroid's own "freeze when the screen times out" off:
# kite-androidd freezes and stops Android itself, by the windows.
# multi_windows is Waydroid's own way of making windows: on only where the
# app windows' service cannot be used (windows.py). With the service it must
# be off: it draws no video in apps' windows.
MULTI_WINDOWS = "persist.waydroid.multi_windows"
PROPERTIES = {"persist.waydroid.suspend": "false"}
KITE_KEYS = set(PROPERTIES) | {MULTI_WINDOWS} | set(gpu.SOFTWARE_PROPS) | arm.KEYS
# Android's system user, who owns the windows' service's socket: the person
# with the same number can use it (the first account, as a rule).
ANDROID_SYSTEM_UID = 1000
# What microG asks for; everything else it asks the person itself.
MICROG = "com.google.android.gms"
MICROG_GRANTS = ("GET_ACCOUNTS", "POST_NOTIFICATIONS", "READ_PHONE_STATE", "ACCESS_COARSE_LOCATION")
# Morphe's own microG (pins MICROG_RE): what the apps Morphe patches use.
MICROG_RE = "app.revanced.android.gms"
# microG's own switches, on at set-up (owner, 2026-12-18): Google device
# registration and cloud messaging, which push messages and Google sign-in
# need. Set through each microG's settings provider (SettingsContract in
# GmsCore: authority PACKAGE.microg.settings, tables check-in and gcm).
MICROG_SWITCHES = (("check-in", "checkin_enable_service"), ("gcm", "gcm_enable_mcs_service"))
# Android's own settings the set-up changes (the agent restarts Android after
# this step, which is when they take effect). sound_effects_enabled 0: the UI's
# click sounds, whose SoundPool tracks system_server keeps open from the start,
# so Android's audio never stands by and plays silence into PipeWire all the
# time (measured in the VM 2026-12-18: audio service ~27 % of a core, PipeWire
# ~12 %; with it off, Android's output stands by and its stream goes away).
ANDROID_SETTINGS = (("system", "sound_effects_enabled", "0"),)
# What each download is called in a failure message.
WHAT_NAMES = {"system": "Android image", "vendor": "Android drivers image", "fdroid": "F-Droid app",
              "arm": "ARM translator", "microg_gms": "microG app", "microg_companion": "microG companion app",
              "microg_gsf": "microG framework app", "aurora": "Aurora Store app",
              "microg_re": "Morphe's microG app", "morphe": "Morphe app"}


def emit(**fields):
    sys.stdout.write(json.dumps(fields) + "\n")
    sys.stdout.flush()


class Failure(Exception):
    pass


class Paused(Exception):
    """The person closed the Android Subsystem's window during a download
    (kite-androidd made paths.pause_file): stop, keep the .part, carry on
    when the window opens again."""


PAUSED = 75          # exit status of a paused set-up (EX_TEMPFAIL)


def pause_wanted():
    raw = os.environ.get("PKEXEC_UID") or os.environ.get("SUDO_UID")
    return bool(raw and raw.isdigit() and os.path.lexists(paths.pause_file(int(raw))))


# ----------------------------------------------------------------- the user --

def caller():
    """(uid, gid, home) of the person who ran pkexec."""
    raw = os.environ.get("PKEXEC_UID") or os.environ.get("SUDO_UID")
    if raw is None or not raw.isdigit():
        raise Failure("Run this through pkexec (PKEXEC_UID is not set).")
    uid = int(raw)
    if uid == 0:
        raise Failure("Android is set up for a person, not for root.")
    pw = pwd.getpwuid(uid)
    return uid, pw.pw_gid, pw.pw_dir


# ---------------------------------------------------------------- downloads --

def free_bytes(folder):
    while folder and not os.path.exists(folder):
        folder = os.path.dirname(folder)
    st = os.statvfs(folder or "/")
    return st.f_bavail * st.f_frsize


def needed_bytes(want):
    total = want["system"]["size"] + want["vendor"]["size"]
    return int(total * (1 + UNPACK_FACTOR))


def sha256_of(path, what=None):
    h = hashlib.sha256()
    done, total = 0, os.path.getsize(path)
    with open(path, "rb") as f:
        while True:
            block = f.read(CHUNK)
            if not block:
                break
            h.update(block)
            done += len(block)
            if what and done % (64 * CHUNK) < CHUNK:
                emit(step="check", what=what, done=done, total=total)
    return h.hexdigest()


def download(item, dest, what, opener=None):
    """Fetch ITEM's url to DEST (resuming a .part left by an earlier try) and
    check its SHA-256. A file already there with the right checksum is kept."""
    if os.path.exists(dest) and sha256_of(dest) == item["sha256"]:
        emit(step="download", what=what, done=item["size"], total=item["size"])
        return dest
    part = dest + ".part"
    have = os.path.getsize(part) if os.path.exists(part) else 0
    if item["size"] and have > item["size"]:
        os.unlink(part)
        have = 0
    if not item["size"] or have < item["size"]:
        if pause_wanted():
            raise Paused()
        req = urllib.request.Request(item["url"], headers={"User-Agent": USER_AGENT})
        if have:
            req.add_header("Range", "bytes=%d-" % have)
        open_url = opener or urllib.request.urlopen
        with open_url(req, timeout=60) as resp:
            if have and getattr(resp, "status", 200) != 206:
                have = 0                      # the server sent the whole file
            with open(part, "ab" if have else "wb") as out:
                done = have
                while True:
                    block = resp.read(CHUNK)
                    if not block:
                        break
                    out.write(block)
                    done += len(block)
                    emit(step="download", what=what, done=done, total=item["size"] or done)
                    if pause_wanted():
                        raise Paused()
    emit(step="check", what=what, done=0, total=item["size"])
    if sha256_of(part, what) != item["sha256"]:
        os.unlink(part)
        raise Failure("The downloaded %s is damaged (its checksum is wrong). "
                      "Try again." % WHAT_NAMES.get(what, what))
    os.replace(part, dest)
    return dest


def unpack(zip_path, member, dest, what):
    """DEST <- MEMBER of ZIP_PATH, written beside it and renamed into place."""
    try:
        with zipfile.ZipFile(zip_path) as z:
            info = z.getinfo(member)
            if free_bytes(os.path.dirname(dest)) < info.file_size:
                raise Failure("Not enough free space to unpack the %s image (%s needed)."
                              % (what, size_words(info.file_size)))
            tmp = dest + ".part"
            done = 0
            with z.open(info) as src, open(tmp, "wb") as out:
                while True:
                    block = src.read(CHUNK)
                    if not block:
                        break
                    out.write(block)
                    done += len(block)
                    if done % (64 * CHUNK) < CHUNK:
                        emit(step="unpack", what=what, done=done, total=info.file_size)
            os.replace(tmp, dest)
    except (KeyError, zipfile.BadZipFile) as e:
        raise Failure("The %s image is not what Waydroid publishes (%s)." % (what, e))


def size_words(n):
    return "%.1f GB" % (n / 1e9) if n >= 1e9 else "%d MB" % max(1, n // 1000000)


# ------------------------------------------------------------------ Waydroid --

def run(cmd, check=True, **kw):
    r = subprocess.run(cmd, text=True, capture_output=True, **kw)
    if check and r.returncode != 0:
        raise Failure("%s failed: %s" % (" ".join(cmd[:3]), (r.stderr or r.stdout or "").strip()[-400:]))
    return r


def windows_for(uid):
    """Whether the person UID gets the app windows' service."""
    return windows.packaged() and uid == ANDROID_SYSTEM_UID


def sync_windows(on, overlay=None):
    """The service's files where Android sees them (Waydroid lays this
    folder over Android's /vendor), as the installed kite-android has them;
    gone when it is not used. Android must not be running."""
    vendor = os.path.join(overlay or os.path.join(paths.WAYDROID_WORK, "overlay"), "vendor")
    files = {os.path.join(vendor, "kite", name): os.path.join(paths.WINDOWS, name) for name in windows.FILES}
    rc = os.path.join(vendor, "etc", "init", windows.RC_NAME)
    if not on:
        for path in list(files) + [rc]:
            try:
                os.unlink(path)
            except OSError:
                pass
        for folder in (os.path.join(vendor, "kite"), os.path.dirname(rc), os.path.join(vendor, "etc")):
            try:
                os.rmdir(folder)
            except OSError:
                pass
        return
    for dest, src in files.items():
        with open(src, "rb") as f:
            put(dest, f.read())
    put(rc, windows.RC.encode("utf-8"))


def put(path, data, mode=0o644):
    """PATH holds DATA: written beside it and renamed, when it differs."""
    try:
        with open(path, "rb") as f:
            if f.read() == data:
                return
    except OSError:
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def configure(cfg_path=None, sys_root=None, app_windows=None):
    """KiteOS's settings in waydroid.cfg: the properties, and the graphics
    chip by detection. Our own keys are rewritten each time; anything else
    someone put there stays. APP_WINDOWS: whether the windows' service is
    used (None: whether this package has it)."""
    cfg_path = cfg_path or paths.waydroid_cfg()
    cfg = configparser.ConfigParser()
    cfg.read(cfg_path)
    for group in ("waydroid", "properties"):
        if not cfg.has_section(group):
            cfg.add_section(group)
    choice = gpu.choose(sys_root)
    for key in KITE_KEYS:
        cfg.remove_option("properties", key)
    own = windows.packaged() if app_windows is None else app_windows
    wanted = dict(PROPERTIES, **choice["properties"])
    wanted[MULTI_WINDOWS] = "false" if own else "true"
    translator = arm.installed()
    if translator:
        try:
            wanted.update(arm.properties(translator["name"]))
        except arm.Problem:
            pass
    for key, value in wanted.items():
        cfg.set("properties", key, value)
    if choice["drm_device"]:
        cfg.set("waydroid", "drm_device", choice["drm_device"])
    else:
        cfg.remove_option("waydroid", "drm_device")
    tmp = cfg_path + ".tmp"
    with open(tmp, "w") as f:
        cfg.write(f)
    os.replace(tmp, cfg_path)
    return choice


def stop_container():
    """Stop Waydroid's container service (and so any running Android)."""
    run([SYSTEMCTL, "stop", "waydroid-container.service"], check=False)


def install(variant, pin_file=None):
    pinned = pins.load(pin_file)
    want = pins.wanted(pinned, variant)
    os.makedirs(paths.CACHE_DIR, exist_ok=True)
    os.makedirs(paths.images_dir(), exist_ok=True)
    # Android only -> With microG, or apps that moved on alone: the same
    # images stay, only the apps are fetched (owner, 2026-12-18)
    keep = pins.same_images(pins.installed(), want) and all(
        os.path.isfile(os.path.join(paths.images_dir(), what + ".img")) for what in ("system", "vendor"))
    if keep:
        apps = pins.apps(pinned, variant)
        for app in apps:
            what = app["name"].lower()
            emit(step="download", what=what, done=0, total=app["size"])
            download(app, paths.app_file(app["name"]), what)
        configure()
        run([WAYDROID, "upgrade", "-o"])
        pins.save_installed(variant, want, apps=apps)
        emit(step="done", what="android", done=1, total=1)
        return
    need = needed_bytes(want)
    if free_bytes(paths.SYSTEM_DIR) < need:
        raise Failure("Android needs about %s of free space; this computer has %s."
                      % (size_words(need), size_words(free_bytes(paths.SYSTEM_DIR))))
    zips = {}
    for what in ("system", "vendor"):
        item = want[what]
        zips[what] = download(item, os.path.join(paths.CACHE_DIR, "%s-%s.zip" % (what, item["sha256"][:12])),
                              what)
    stop_container()
    for what in ("system", "vendor"):
        unpack(zips[what], what + ".img", os.path.join(paths.images_dir(), what + ".img"), what)
    for app in pins.apps(pinned, variant):
        what = app["name"].lower()
        emit(step="download", what=what, done=0, total=app["size"])
        download(app, paths.app_file(app["name"]), what)
    for path in zips.values():
        try:
            os.unlink(path)
        except OSError:
            pass
    link_images()
    emit(step="init", what="android", done=0, total=1)
    run([WAYDROID, "init", "-f"])
    configure()
    run([WAYDROID, "upgrade", "-o"])
    pins.save_installed(variant, want, apps=pins.apps(pinned, variant))
    emit(step="done", what="android", done=1, total=1)


def link_images():
    """Waydroid reads "preinstalled" images from /etc/waydroid-extra/images
    and then never downloads its own."""
    os.makedirs(os.path.dirname(paths.EXTRA_IMAGES), exist_ok=True)
    if os.path.islink(paths.EXTRA_IMAGES):
        if os.readlink(paths.EXTRA_IMAGES) == paths.images_dir():
            return
        os.unlink(paths.EXTRA_IMAGES)
    elif os.path.exists(paths.EXTRA_IMAGES):
        raise Failure("%s is in the way (it is not KiteOS's)." % paths.EXTRA_IMAGES)
    os.symlink(paths.images_dir(), paths.EXTRA_IMAGES)


def update():
    have = pins.installed()
    if not have:
        raise Failure("Android is not set up yet.")
    if have["variant"] not in pins.OFFERED:
        raise Failure("%s is no longer offered: change to With microG." % pins.VARIANT_NAMES[have["variant"]])
    install(have["variant"])


# --------------------------------------------------------- ARM translation --

def arm_on(name=None, stdin=None):
    """Install the translator NAME (or the one for this processor) from its
    pinned mirrors, or from the archive on STDIN (a binary file object), and
    switch Android's native bridge on. Android is stopped for it; it starts
    with the translator next time."""
    name = name or arm.choose()
    if not name:
        raise Failure("ARM translation works on Intel and AMD processors only, and this computer's "
                      "processor is neither.")
    pinned = pins.load(arm.PINS)
    tr = arm.translator(pinned, name)
    if not tr:
        raise Failure("This KiteOS release has no complete pin for %s." % name)
    try:
        files = arm.file_list(name)
    except arm.Problem as e:
        raise Failure(str(e))
    os.makedirs(paths.CACHE_DIR, exist_ok=True)
    zip_path = os.path.join(paths.CACHE_DIR, "arm-%s-%s.zip" % (name.lower(), tr["sha256"][:12]))
    if free_bytes(paths.CACHE_DIR) < tr["size"] * 4:
        raise Failure("ARM translation needs about %s of free space; this computer has %s."
                      % (size_words(tr["size"] * 4), size_words(free_bytes(paths.CACHE_DIR))))
    try:
        if stdin is not None:
            receive(stdin, zip_path)
        else:
            fetch_translator(tr, zip_path)
        stop_container()
        have = arm.installed()
        if have and have["name"] != name:
            arm.remove(arm.file_list(have["name"]), arm.overlay_dir())
        emit(step="unpack", what="arm", done=0, total=1)
        arm.extract(zip_path, files, arm.overlay_dir(),
                    lambda done, total: emit(step="unpack", what="arm", done=done, total=total))
    except arm.Problem as e:
        raise Failure(str(e))
    finally:
        for leftover in (zip_path, zip_path + ".part"):
            if stdin is not None or leftover == zip_path:
                try:
                    os.unlink(leftover)
                except OSError:
                    pass
    arm.save_installed(name, tr["sha256"])
    configure()
    run([WAYDROID, "upgrade", "-o"])
    emit(step="done", what="arm", done=1, total=1, name=name)


def fetch_translator(tr, zip_path):
    """Each pinned URL in turn (the same commit in other copies of the
    mirror) until one gives the archive with the pinned checksum."""
    tried = []
    for url in tr["urls"]:
        try:
            download(dict(tr, url=url), zip_path, "arm")
            return
        except (Failure, OSError, ValueError) as e:
            tried.append("%s: %s" % (url.split("/")[3] if url.count("/") > 3 else url, e))
    raise Failure("%s could not be downloaded from any of its %d sources (%s). If you have its archive, "
                  "use \"Use an archive file\" instead." % (tr["label"], len(tr["urls"]), "; ".join(tried)))


def receive(stdin, dest, limit=1 << 30):
    """The archive the agent passes on stdin -> DEST (at most LIMIT bytes).
    Its files are checked one by one when they are unpacked."""
    done = 0
    with open(dest, "wb") as out:
        while True:
            block = stdin.read(CHUNK)
            if not block:
                break
            done += len(block)
            if done > limit:
                raise Failure("That file is too big to be the translator's archive.")
            out.write(block)
            emit(step="receive", what="arm", done=done, total=0)
    if not done:
        raise Failure("No archive arrived.")


def arm_off():
    """Remove the translator's files and switch the native bridge off."""
    have = arm.installed()
    stop_container()
    if have:
        try:
            arm.remove(arm.file_list(have["name"]), arm.overlay_dir())
        except arm.Problem as e:
            raise Failure(str(e))
    arm.clear_installed()
    configure()
    run([WAYDROID, "upgrade", "-o"])
    emit(step="done", what="arm", done=1, total=1, name="")


# ------------------------------------------------------------ shared folders --

def mounts_below(folder, mountinfo="/proc/self/mountinfo"):
    """Mount points at or below FOLDER, deepest first."""
    out = []
    try:
        with open(mountinfo) as f:
            for row in f:
                point = row.split()[4].replace("\\040", " ")
                if point == folder or point.startswith(folder.rstrip("/") + "/"):
                    out.append(point)
    except OSError:
        pass
    return sorted(out, key=len, reverse=True)


def open_dir_nofollow(base, parts, make=None):
    """An O_PATH descriptor of BASE/PARTS... with no symbolic link anywhere
    below BASE (a link planted in Android's storage must never send a root
    mount elsewhere). MAKE=(uid, gid, mode) creates missing folders."""
    fd = os.open(base, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in parts:
            if part in ("", ".", "..") or "/" in part:
                raise Failure("bad folder name %r" % part)
            try:
                nxt = os.open(part, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            except FileNotFoundError:
                if not make:
                    raise
                os.mkdir(part, make[2], dir_fd=fd)
                os.chown(part, make[0], make[1], dir_fd=fd, follow_symlinks=False)
                nxt = os.open(part, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = nxt
    except BaseException:
        os.close(fd)
        raise
    return fd


def prepare(uid=None, gid=None, home=None):
    """Before Android starts: no shared folder may be mounted yet. Waydroid
    copies /data into the container with its mounts at start, and Android 13
    then reads its storage through a bind of /data/media that leaves such
    copies out (tried in the VM, 2026-12-09): folders mounted before the
    start are invisible to apps. share() mounts them once Android runs."""
    if uid is None:
        uid, gid, home = caller()
    unmount_shares(home)
    # the app windows as this package has them, after an update too
    if os.path.isfile(paths.waydroid_cfg()):
        own = windows_for(uid)
        sync_windows(own)
        configure(app_windows=own)
    emit(step="prepared")


def container_pid():
    r = run(["lxc-info", "-P", os.path.join(paths.WAYDROID_WORK, "lxc"), "-n", "waydroid", "-p", "-H"],
            check=False)
    pid = (r.stdout or "").strip()
    return pid if pid.isdigit() else None


def storage_up(pid):
    """Android has bound its storage (vold's pass-through mount)."""
    try:
        with open("/proc/%s/mountinfo" % pid) as f:
            return any("/mnt/pass_through/0/emulated" in row for row in f)
    except OSError:
        return False


def share(uid=None, gid=None, home=None, wait=STORAGE_WAIT):
    """While Android runs: mount the user's switched-on folders over
    Android's storage folders. A mount made on this side now reaches every
    Android app (the container's /data follows this side's mounts), once
    Android has bound its storage."""
    if uid is None:
        uid, gid, home = caller()
    pid = container_pid()
    if pid is None:
        raise Failure("Android is not running.")
    for _ in range(wait):
        if storage_up(pid):
            break
        time.sleep(1)
    unmount_shares(home)
    data = paths.waydroid_data(home)
    if not os.path.isdir(data):
        return []                             # Android's first start makes it
    settings = shares.load_settings(paths.settings_path(home))
    done = []
    media_uid = shares.ANDROID_MEDIA_UID
    for key, folder, android in shares.plan(home, settings):
        try:
            src = os.path.realpath(folder)
            st = os.stat(src)
            if st.st_uid != uid or not os.path.isdir(src):
                continue
            target = open_dir_nofollow(paths.waydroid_data(home), ["media", "0", android],
                                       make=(media_uid, media_uid, 0o770))
        except (OSError, Failure):
            continue
        try:
            r = subprocess.run([BINDFS, "-o", "allow_other,nonempty",
                                "--force-user=%d" % media_uid, "--force-group=%d" % media_uid,
                                "--create-for-user=%d" % uid, "--create-for-group=%d" % gid,
                                "--perms=ug+rwX", "--create-with-perms=u=rwD,go=rD",
                                "--chown-ignore", "--chgrp-ignore",
                                src, "/proc/self/fd/%d" % target], pass_fds=(target,),
                               capture_output=True, text=True)
            if r.returncode == 0:
                done.append(key)
        finally:
            os.close(target)
    emit(step="shared", folders=done)
    return done


def unmount_shares(home):
    media = paths.media_dir(home)
    for point in mounts_below(media):
        if point != media:
            subprocess.run(["umount", "-l", point], capture_output=True)


def release(uid=None, gid=None, home=None):
    if uid is None:
        uid, gid, home = caller()
    stop_container()
    unmount_shares(home)
    emit(step="released")


def erase(uid=None, gid=None, home=None):
    """The user's Android: apps, their data and Android's storage. The
    shared KiteOS folders are unmounted first and never followed (rm stays
    on Android's file system)."""
    if uid is None:
        uid, gid, home = caller()
    release(uid, gid, home)
    folder = os.path.join(paths.private_home(home), "waydroid")
    for point in mounts_below(folder):
        subprocess.run(["umount", "-l", point], capture_output=True)
    if os.path.isdir(folder) and not os.path.islink(folder):
        subprocess.run(["rm", "-rf", "--one-file-system", folder], check=False)
    emit(step="erased")


def android_id():
    """Google's "uncertified device" page asks for this number (GSF ID)."""
    r = run([WAYDROID, "shell", "--", "sh", "-c",
             "sqlite3 /data/data/com.google.android.gsf/databases/gservices.db "
             "\"select value from main where name = 'android_id';\""], check=False)
    value = (r.stdout or "").strip()
    emit(step="android-id", value=value if value.isdigit() else "")


def microg():
    """After microG is installed: the permissions it needs to be of use, and
    no battery limit on it (it is what receives push messages; Android as a
    whole is paused and stopped by kite-androidd all the same)."""
    for name in MICROG_GRANTS:
        run([WAYDROID, "shell", "--", "pm", "grant", MICROG, "android.permission." + name], check=False)
    run([WAYDROID, "shell", "--", "pm", "grant", MICROG_RE, "android.permission.POST_NOTIFICATIONS"], check=False)
    for pkg in (MICROG, MICROG_RE):
        run([WAYDROID, "shell", "--", "dumpsys", "deviceidle", "whitelist", "+" + pkg], check=False)
        for table, key in MICROG_SWITCHES:
            run([WAYDROID, "shell", "--", "content", "update", "--uri",
                 "content://%s.microg.settings/%s" % (pkg, table), "--bind", key + ":b:true"], check=False)
    for table, key, value in ANDROID_SETTINGS:
        run([WAYDROID, "shell", "--", "settings", "put", table, key, value], check=False)
    emit(step="microg")


# --------------------------------------------------------------------- main --

def main_setup(argv):
    os.umask(0o022)
    try:
        if argv[1:2] == ["install"] and len(argv) == 3 and argv[2] in pins.OFFERED:
            caller()
            install(argv[2])
        elif argv[1:] == ["update"]:
            caller()
            update()
        elif argv[1:] == ["erase"]:
            erase()
        elif argv[1:2] in (["arm-on"], ["arm-file"]) and len(argv) <= 3 and (
                len(argv) == 2 or argv[2] in arm.NAMES):
            caller()
            if not pins.installed():
                raise Failure("Android is not set up yet.")
            arm_on(argv[2] if len(argv) == 3 else None,
                   stdin=sys.stdin.buffer if argv[1] == "arm-file" else None)
        elif argv[1:] == ["arm-off"]:
            caller()
            arm_off()
        else:
            emit(error="usage: kite-android-setup install MICROG | update | erase | "
                       "arm-on [LIBNDK|LIBHOUDINI] | arm-file [NAME] | arm-off")
            return 2
    except Paused:
        emit(step="paused")
        return PAUSED
    except (Failure, ValueError, OSError) as e:
        emit(error=str(e))
        return 1
    return 0


def main_run(argv):
    os.umask(0o022)
    try:
        if argv[1:] == ["prepare"]:
            prepare()
        elif argv[1:] == ["share"]:
            share()
        elif argv[1:] == ["release"]:
            release()
        elif argv[1:] == ["android-id"]:
            caller()
            android_id()
        elif argv[1:] == ["microg"]:
            caller()
            microg()
        else:
            emit(error="usage: kite-android-run prepare | share | release | android-id | microg")
            return 2
    except (Failure, OSError) as e:
        emit(error=str(e))
        return 1
    return 0
