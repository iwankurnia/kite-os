"""When Android runs, by the windows (owner, 2026-12-09: "freeze, then
stop"; battery first).

  Android starts only when an Android app is opened (from Start, the taskbar,
  an .apk, the Android app).
  FREEZE_AFTER seconds after its last window closes Android is frozen: the
  cgroup freezer, no CPU at all, its memory kept; opening an app again
  thaws it at once.
  STOP_AFTER seconds frozen (STOP_AFTER_SAVING in Battery saver) it stops
  for good and frees its memory (about 1 GB); the next app is a cold start.

So Android apps never run, sync or notify in the background: that is the
cost of the battery rule, chosen on purpose.
"""
import json
import os
import subprocess

POWER_FILE = os.environ.get("KITE_POWER_FILE", "/run/kite/power")
MODES = ("saving", "balanced", "ac", "full")
FREEZE_AFTER = int(os.environ.get("KITE_ANDROID_FREEZE_AFTER", "10"))
STOP_AFTER = int(os.environ.get("KITE_ANDROID_STOP_AFTER", "300"))
STOP_AFTER_SAVING = 60
# An app being opened has this long to show its window before Android may be
# frozen for having none (a cold app on a slow computer).
LAUNCH_GRACE = 45
# Android's first start after setup unpacks and optimises its apps: minutes on
# a Celeron. Later starts take 15-30 s.
READY_TIMEOUT = int(os.environ.get("KITE_ANDROID_READY_TIMEOUT", "420"))
# The agent itself ends after this long with Android stopped and nobody asking.
IDLE_EXIT = int(os.environ.get("KITE_ANDROID_IDLE", "120"))
FULL_UI_APP_ID = "Waydroid"
APP_PREFIX = "waydroid."


def power_mode(path=None):
    try:
        with open(path or POWER_FILE, encoding="utf-8") as f:
            mode = f.read().strip()
    except OSError:
        return "balanced"
    return mode if mode in MODES else "balanced"


def stop_after(mode=None):
    return STOP_AFTER_SAVING if (mode or power_mode()) == "saving" else STOP_AFTER


def is_android(app_id):
    """An Android app's window (waydroid.<package>) or the full Android
    screen (Waydroid)."""
    return bool(app_id) and (app_id == FULL_UI_APP_ID or app_id.startswith(APP_PREFIX))


def package_of(app_id):
    return app_id[len(APP_PREFIX):] if app_id and app_id.startswith(APP_PREFIX) else None


def android_windows(views, ignore_pids=()):
    """The compositor's views that are Android's (splash windows, which wear
    the app's id while Android starts, are left out by their pid)."""
    ignore = {str(p) for p in ignore_pids}
    return [v for v in views if is_android(v.get("app-id")) and str(v.get("pid")) not in ignore
            and v.get("role", "toplevel") == "toplevel"]


def next_step(state, windows, launching):
    """What to do about the windows now: "thaw", "arm-freeze", "cancel" or
    None. STATE is the agent's (running, frozen, ...), WINDOWS how many
    Android windows are open, LAUNCHING whether an app is being opened."""
    if windows or launching:
        return "thaw" if state == "frozen" else "cancel"
    if state == "running":
        return "arm-freeze"
    return None


def parse_outputs(text):
    """wlr-randr --json -> the largest scale of the screens in use."""
    try:
        outs = json.loads(text)
    except ValueError:
        return 1.0
    scale = 1.0
    for o in outs if isinstance(outs, list) else []:
        if isinstance(o, dict) and o.get("enabled"):
            try:
                scale = max(scale, float(o.get("scale") or 1.0))
            except (TypeError, ValueError):
                pass
    return scale


def screen_scale():
    try:
        p = subprocess.run(["wlr-randr", "--json"], capture_output=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return 1.0
    return parse_outputs(p.stdout.decode("utf-8", "replace")) if p.returncode == 0 else 1.0


def grid_unit(scale):
    """Waydroid's GRID_UNIT_PX (its density is 20 x that): one Android dp a
    point of the screen, 160 dpi at 100 %, 200 at 125 % (as KiteOS Phone,
    owner 2026-12-08: "go back to laptop pixel")."""
    scale = min(max(float(scale or 1.0), 1.0), 4.0)
    return max(8, int(round(8 * scale)))
