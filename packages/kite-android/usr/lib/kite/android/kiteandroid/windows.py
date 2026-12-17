"""Android apps in KiteOS windows of their own (2026-12-18).

Waydroid itself shows one Android screen: its "multi-window" mode draws
phone-shaped windows with Android's title bar and leaves video areas empty,
its other mode has no title bar. So a service inside Android
(waydroid-app-displays with KiteOS's patch, scripts/build-android-windows.sh)
gives every app an Android display and a Wayland window of its own: KiteOS's
title bar, the app's tablet or phone layout by the window's size, Android's
own pictures handed to the compositor (nothing is encoded).

  /usr/lib/kite/android/windows/      the service's two files, in the package
  overlay/vendor/kite, .../etc/init   where Android sees them (helper.py)
  /data/kite-android/control.sock     where it takes commands: one line each,
                                      "launch PACKAGE [action=A data=URI] -- TITLE"

A package built without the two files, a computer whose graphics the service
cannot share and a person whose user number is not 1000 (Android's system
user, who owns the socket) get Waydroid's own windows.
"""
import os
import re
import socket
import time

from . import paths

FILES = ("appdisplay.jar", "libappdisplay.so")
RC_NAME = "kite-android-windows.rc"
# How long the service may take to listen once Android says it is ready.
START_WAIT = 12.0
ACTION_RE = re.compile(r"^[A-Za-z0-9_.]{1,200}$")

# Android's init copies the library to /data at every start: a library may
# be loaded from there and not from /vendor/kite. Root owns the copy.
RC = """\
# KiteOS: shows Android apps in KiteOS windows (kite-android)
service kite_android_windows /system/bin/app_process /system/bin --nice-name=kite-android-windows waydroid.appdisplay.Main
    user system
    group system graphics input inet
    setenv CLASSPATH /vendor/kite/appdisplay.jar
    disabled
    oneshot

on post-fs-data
    mkdir /data/kite-android 0755 system system
    copy /vendor/kite/libappdisplay.so /data/kite-android/libappdisplay.so
    chown root root /data/kite-android/libappdisplay.so
    chmod 0644 /data/kite-android/libappdisplay.so

on property:sys.boot_completed=1
    start kite_android_windows
"""


def packaged(folder=None):
    """True when this kite-android carries the service."""
    folder = folder or paths.WINDOWS
    return all(os.path.isfile(os.path.join(folder, name)) for name in FILES)


def socket_path(home_dir=None):
    return os.path.join(paths.waydroid_data(home_dir), "kite-android", "control.sock")


def launch_line(pkg, title="", action="", data=""):
    """The command that opens PKG's window (or brings what it shows up to
    date when it is open). The title comes last: it may hold spaces."""
    words = ["launch", pkg]
    if action:
        if not ACTION_RE.fullmatch(action):
            raise ValueError("bad action %r" % action)
        words.append("action=" + action)
        if data:
            if len(data) > 2000 or not all(32 < ord(c) < 127 for c in data):
                raise ValueError("bad address")
            words.append("data=" + data)
    title = re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f]", " ", title or "")).strip()[:80]
    if title:
        words += ["--", title]
    return " ".join(words)


def request(line, path=None, timeout=5.0):
    """Send LINE to the service; its answer. OSError when nobody listens."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        s.connect(path or socket_path())
        s.sendall(line.encode("utf-8") + b"\n")
        answer = b""
        while True:
            block = s.recv(65536)
            if not block:
                break
            answer += block
            if len(answer) > 1 << 20:
                break
    return answer.decode("utf-8", "replace").strip()


def open_app(line, path=None, wait=START_WAIT, sleep=time.sleep, clock=time.monotonic):
    """Send a launch LINE, waiting for a service that is still starting.
    (True, "") when the window opens, (False, why) when the service says no,
    (None, why) when there is no service: Waydroid's own window is left.
    Blocks: the agent calls it on a thread."""
    until = clock() + wait
    while True:
        try:
            answer = request(line, path)
        except OSError as e:
            if clock() >= until:
                return None, str(e)
            sleep(0.25)
            continue
        if answer.startswith("ok"):
            return True, ""
        return False, answer[len("error"):].strip() if answer.startswith("error") else answer
