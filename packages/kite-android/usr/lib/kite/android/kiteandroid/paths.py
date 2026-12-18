"""Where the KiteOS Android Subsystem keeps things.

The system (root, kite-android-setup):
  /var/lib/kite/android/images/{system,vendor}.img   the Android images in use
  /var/lib/kite/android/installed.json               which pinned images they are
  /var/lib/kite/android/fdroid.apk                   F-Droid, installed at first start
  /var/lib/kite/android/microg-*.apk, aurora.apk     the same for With microG
  /etc/waydroid-extra/images -> /var/lib/kite/android/images   (Waydroid's
                                                     "preinstalled images": it
                                                     never downloads its own)
  /var/cache/kite/android/                           downloads while setting up
  /var/lib/waydroid/                                 Waydroid's own (config, rootfs)

Each user (their own files; Android's own files inside are Android's ids):
  ~/.local/share/kite/android/                       the XDG_DATA_HOME Waydroid's
                                                     session is started with, so
  ~/.local/share/kite/android/waydroid/data/         Android's /data (apps, files)
  ~/.local/share/kite/android/applications/          Waydroid's launchers (never
                                                     shown: kite-androidd turns
                                                     them into KiteOS ones)
  ~/.local/share/applications/waydroid.<pkg>.desktop the KiteOS launchers
  ~/.config/kite/android.json                        settings (shared folders, a paused set-up)
  $XDG_RUNTIME_DIR/kite-android/setup-pause          the window closed: pause the download
"""
import os

SYSTEM_DIR = os.environ.get("KITE_ANDROID_SYSTEM", "/var/lib/kite/android")
CACHE_DIR = os.environ.get("KITE_ANDROID_CACHE", "/var/cache/kite/android")
WAYDROID_WORK = os.environ.get("KITE_WAYDROID_WORK", "/var/lib/waydroid")
EXTRA_IMAGES = os.environ.get("KITE_WAYDROID_EXTRA", "/etc/waydroid-extra/images")
PINS = os.environ.get("KITE_ANDROID_PINS", "/usr/share/kite/android/images.conf")
LIB = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
SHIM = os.path.join(LIB, "pyshim")
# The app windows' service, when this package was built with it (windows.py).
WINDOWS = os.environ.get("KITE_ANDROID_WINDOWS", os.path.join(LIB, "windows"))
SETUP = os.path.join(LIB, "kite-android-setup")
RUN = os.path.join(LIB, "kite-android-run")
SPLASH = os.path.join(LIB, "kite-android-splash")


def pause_file(uid=None):
    """Made by the person's kite-androidd when the Android Subsystem's window
    closes during a set-up; kite-android-setup (root) only looks whether it is
    there, and pauses its download (helper.Paused)."""
    if uid is None:
        base = os.environ.get("XDG_RUNTIME_DIR") or "/run/user/%d" % os.getuid()
    else:
        base = "/run/user/%d" % uid
    return os.environ.get("KITE_ANDROID_PAUSE") or os.path.join(base, "kite-android", "setup-pause")


def images_dir():
    return os.path.join(SYSTEM_DIR, "images")


def installed_file():
    return os.path.join(SYSTEM_DIR, "installed.json")


def fdroid_apk():
    return os.path.join(SYSTEM_DIR, "fdroid.apk")


def app_file(name):
    """An app a set-up installs at Android's first start (pins.APPS)."""
    return fdroid_apk() if name == "FDROID" else os.path.join(SYSTEM_DIR, name.lower().replace("_", "-") + ".apk")


def waydroid_cfg():
    return os.path.join(WAYDROID_WORK, "waydroid.cfg")


def home():
    return os.path.expanduser("~")


def data_home(home_dir=None):
    """The user's own XDG data folder (~/.local/share)."""
    if home_dir is None:
        base = os.environ.get("XDG_DATA_HOME")
        if base:
            return base
        home_dir = home()
    return os.path.join(home_dir, ".local", "share")


def private_home(home_dir=None):
    """The XDG_DATA_HOME Waydroid's session is started with."""
    return os.path.join(data_home(home_dir), "kite", "android")


def waydroid_data(home_dir=None):
    """Android's /data for this user."""
    return os.path.join(private_home(home_dir), "waydroid", "data")


def media_dir(home_dir=None):
    """Android's shared storage (/sdcard) for this user."""
    return os.path.join(waydroid_data(home_dir), "media", "0")


def private_apps(home_dir=None):
    return os.path.join(private_home(home_dir), "applications")


def icons_dir(home_dir=None):
    return os.path.join(waydroid_data(home_dir), "icons")


def apps_dir(home_dir=None):
    """Where KiteOS (Start, the taskbar) reads launchers."""
    return os.path.join(data_home(home_dir), "applications")


def settings_path(home_dir=None):
    if home_dir is None:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(home(), ".config")
    else:
        base = os.path.join(home_dir, ".config")
    return os.path.join(base, "kite", "android.json")
