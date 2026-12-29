"""KiteOS's sounds for what happens: a notification, the battery running low,
the charger and USB devices going in and out, a screenshot, a photo (owner,
2026-12-30). No GTK, and nothing of GLib until a sound is played from a
program with a main loop.

    sounds.play("notification")          plays it, if it is wanted now
    sounds.preview("notify-chime")       plays a file whatever is switched off
    python3 -m kiteshell.sounds EVENT    the same as play(), for a script

The files are KiteOS's own (artwork/render-sounds.py, /usr/share/kite/sounds).
The choices are in shell.ini (Settings > Sound > System sounds):

    event_sounds         all of them (missing: on)
    notification_sound   drop, chime, wood, glow or none (missing: drop)
    sound_battery, sound_charger, sound_usb, sound_screenshot, sound_camera
                         one kind each (missing: on)

Do not disturb silences all of them but the "very low" battery warning. The
volume is the system's (role Notification), so mute silences them too. The
on-screen keyboard's tap, the sticky keys' ticks and the Clock's alarms are
not here: they have their own switches and rules.

Several at once make one sound: the same event is not played again within
GAP_S, and a notification is not played on top of another event's sound (the
charger's or the stick's own card comes up with it).

The sound card sleeps after a second of silence (snd_hda_intel power_save 1)
and waking it eats the start of a sound (measured for kiteshell/oskclick.py).
So a sound begins with LEAD_S of silence, unless a sound card is already
playing (/proc/asound says so): the samples go to one `pw-cat` as a file in
memory with that silence in front.

Costs: nothing while idle: no process, no timer, no watch. One sound is one
short pw-cat, and the sound card awake for as long as it lasts and a second.
"""
import glob
import json
import os
import shutil
import sys
import time
import wave

FOLDER = os.environ.get("KITE_SOUNDS", "/usr/share/kite/sounds")
PLAYER = os.environ.get("KITE_SOUND_PLAYER", "pw-cat")
MASTER = "event_sounds"
CHOICE = "notification_sound"
DEFAULT, NONE = "drop", "none"
NOTIFICATIONS = (("drop", "Drop"), ("chime", "Chime"), ("wood", "Wood"), ("glow", "Glow"))
NOTIFICATION = "notification"
CRITICAL = "battery-critical"
# event: (its switch in shell.ini, its file)
EVENTS = {
    NOTIFICATION: (None, None),                       # CHOICE says which
    "battery-low": ("sound_battery", "battery-low"),
    CRITICAL: ("sound_battery", CRITICAL),
    "power-plug": ("sound_charger", "power-plug"),
    "power-unplug": ("sound_charger", "power-unplug"),
    "device-added": ("sound_usb", "device-added"),
    "device-removed": ("sound_usb", "device-removed"),
    "screen-capture": ("sound_screenshot", "screen-capture"),
    "camera-shutter": ("sound_camera", "camera-shutter"),
}
# not one sound for each picture of a series held back: they answer a press
AT_ONCE = ("screen-capture", "camera-shutter")
GAP_S = 2.0
LEAD_S = 0.25

_last = {}                      # event: when it was last played (monotonic)


def log(text):
    print("kiteshell.sounds: %s" % text, file=sys.stderr, flush=True)


# ---------------------------------------------------------------- choices --
def is_on(values, key):
    """A switch of shell.ini's section VALUES; missing: on."""
    return str(values.get(key, "")).strip().lower() not in ("false", "0", "no", "off")


def notification_choice(values):
    """Which notification sound: an id of NOTIFICATIONS, or NONE."""
    chosen = str(values.get(CHOICE, "")).strip().lower()
    return chosen if chosen == NONE or chosen in dict(NOTIFICATIONS) else DEFAULT


def file_for(event, values):
    """The name of the file to play for EVENT with the choices VALUES, or None."""
    if event not in EVENTS or not is_on(values, MASTER):
        return None
    key, name = EVENTS[event]
    if event == NOTIFICATION:
        choice = notification_choice(values)
        return None if choice == NONE else "notify-" + choice
    return name if is_on(values, key) else None


def choices():
    try:
        from . import shellconf
        return shellconf.values()
    except Exception:                       # no choices to be read: as they come
        return {}


def do_not_disturb():
    """The shell's own state (kiteshell/notify.py keeps it in this file)."""
    path = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                        "kite", "notifications.json")
    try:
        with open(path, encoding="utf-8") as f:
            return bool(json.load(f).get("do-not-disturb", False))
    except (OSError, ValueError, AttributeError):
        return False


def too_soon(event, now, last):
    """Is EVENT at NOW part of what was heard a moment ago (LAST: event: when)?"""
    if event in AT_ONCE or event == CRITICAL:
        return False
    if event == NOTIFICATION:
        return any(now - when < GAP_S for when in last.values())
    return now - last.get(event, -GAP_S) < GAP_S


# ---------------------------------------------------------------- playing --
def path_awake(pattern="/proc/asound/card*/pcm*p/sub*/status"):
    """Is a sound card playing now (then nothing eats a sound's start)?"""
    for name in glob.glob(pattern):
        try:
            with open(name, encoding="ascii", errors="replace") as f:
                if "RUNNING" in f.readline():
                    return True
        except OSError:
            pass
    return False


def samples(path, lead=0.0):
    """PATH (16-bit WAV) as (raw samples with LEAD seconds of silence in front, rate, channels)."""
    with wave.open(path, "rb") as w:
        if w.getsampwidth() != 2:
            raise ValueError("not 16-bit")
        rate, channels = w.getframerate(), w.getnchannels()
        return b"\0" * (2 * channels * int(rate * lead)) + w.readframes(w.getnframes()), rate, channels


def prepare(name):
    """(command, file descriptor of its standard input) that plays the sound
    NAME, or None when there is nothing to play it with."""
    if not shutil.which(PLAYER):
        return None
    try:
        data, rate, channels = samples(os.path.join(FOLDER, name + ".wav"), 0.0 if path_awake() else LEAD_S)
        fd = os.memfd_create("kite-sound", os.MFD_CLOEXEC)
        with os.fdopen(os.dup(fd), "wb") as f:
            f.write(data)
        os.lseek(fd, 0, os.SEEK_SET)
    except (OSError, ValueError, EOFError, wave.Error) as e:
        log("%s: %s" % (name, e))
        return None
    return [PLAYER, "--playback", "--raw", "--format=s16", "--rate=%d" % rate, "--channels=%d" % channels,
            "--media-role=Notification", "-"], fd


def spawn(name):
    """Play the sound NAME beside this program. Whether it was started."""
    ready = prepare(name)
    if ready is None:
        return False
    argv, fd = ready
    from gi.repository import Gio, GLib
    try:
        launcher = Gio.SubprocessLauncher.new(Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE)
        launcher.take_stdin_fd(fd)              # closed with the launcher
        launcher.spawnv(argv)
    except GLib.Error as e:
        log("%s: %s" % (name, e.message))
        return False
    return True


def wanted(event, values=None, now=None):
    """The file to play for EVENT now, or None: switched off, Do not disturb,
    or part of what was just heard. What it answers counts as played."""
    name = file_for(event, choices() if values is None else values)
    if name is None or event != CRITICAL and do_not_disturb():
        return None
    now = time.monotonic() if now is None else now
    if too_soon(event, now, _last):
        return None
    _last[event] = now
    return name


def play(event):
    """The sound of EVENT, if it is wanted now. Never in the way of the
    caller: it does not wait, and does not raise."""
    try:
        name = wanted(event)
        return spawn(name) if name else False
    except Exception as e:                      # noqa: BLE001 - a sound must not stop what made it
        log("%s: %s: %s" % (event, type(e).__name__, e))
        return False


def preview(name):
    """Play a file by its name, for Settings: whatever is switched off."""
    try:
        return spawn(name)
    except Exception as e:                      # noqa: BLE001
        log("%s: %s" % (name, e))
        return False


def main(args):
    """For a script: this process becomes the player, so nothing waits for it."""
    if len(args) != 1 or args[0] not in EVENTS:
        print("usage: python3 -m kiteshell.sounds %s" % "|".join(EVENTS), file=sys.stderr)
        return 2
    name = wanted(args[0])
    ready = prepare(name) if name else None
    if ready is None:
        return 0
    argv, fd = ready
    os.dup2(fd, 0)
    os.execvp(argv[0], argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
