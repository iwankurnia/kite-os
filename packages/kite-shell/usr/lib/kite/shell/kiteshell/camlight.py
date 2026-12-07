#!/usr/bin/python3
"""How bright the room is, read from the front camera, for computers without
an ambient light sensor (kiteshell.autobright).

Run as a program it opens the colour camera for a moment, fixes the exposure,
aims the picture at mid grey and prints the light as a log2 value:
light = log2(mean / exposure seconds), mean of the luma 0..1. A lit room reads
about 4 to 6; a dark one below 0. Cameras differ, which is what Settings >
Display > Calibrate is for. The camera's own settings are put back afterwards.

Exit status: 0 printed a value, 1 no usable camera, 3 the camera is busy
(another app has it: it is never disturbed).

Uses v4l2-ctl (v4l-utils, on the ISO). Nothing runs in between measurements:
autobright starts this only at sign-in, unlock, wake and "Measure now".
"""

import math
import os
import re
import subprocess
import sys

WIDTH, HEIGHT = 320, 240
AIM = 110               # luma 0..255 the exposure aims at
GOOD = (40, 200)        # a frame in this range is measured as it is
TRIES = 4
SKIP = 3                # frames dropped after a change, so it has settled
IR_WORDS = re.compile(r"(^|[^a-z])(ir|infrared)([^a-z]|$)", re.I)


def log(text):
    print("camlight: %s" % text, file=sys.stderr, flush=True)


def find_camera(root=None):
    """/dev/videoN of the first colour camera, or None. From sysfs: the first
    node (index 0) of each camera, infrared cameras (Windows Hello) left out."""
    base = os.path.join(root or os.environ.get("KITE_SYS", "/sys"), "class", "video4linux")
    try:
        names = sorted(os.listdir(base), key=lambda n: int(re.sub(r"\D", "", n) or 0))
    except OSError:
        return None
    for name in names:
        if not name.startswith("video"):
            continue
        folder = os.path.join(base, name)
        try:
            with open(os.path.join(folder, "index"), encoding="utf-8") as f:
                if f.read().strip() != "0":
                    continue
        except OSError:
            pass
        try:
            with open(os.path.join(folder, "name"), encoding="utf-8", errors="replace") as f:
                label = f.read().strip()
        except OSError:
            label = ""
        if IR_WORDS.search(label):
            continue
        return "/dev/" + name
    return None


CTRL = re.compile(r"^\s*(\w+)\s+0x[0-9a-f]+\s+\((\w+)\)\s*:\s*(.*)$")


def parse_ctrls(text):
    """`v4l2-ctl --list-ctrls` -> {name: {min, max, value, ...}}."""
    out = {}
    for line in text.splitlines():
        m = CTRL.match(line)
        if not m:
            continue
        fields = dict(re.findall(r"(\w+)=(-?\d+)", m.group(3)))
        out[m.group(1)] = {k: int(v) for k, v in fields.items()}
    return out


def luma_mean(frame):
    """Mean luma (0..255) of a YUYV frame: every other byte."""
    luma = frame[0::2]
    return sum(luma) / len(luma) if luma else 0.0


def light_value(mean, exposure):
    """log2(mean 0..1 / seconds); EXPOSURE in V4L2's 100 µs units."""
    return math.log2(max(mean, 0.5) / 255.0 / (max(exposure, 1) * 1e-4))


def next_exposure(exposure, mean, low, high):
    """The exposure that should bring MEAN to AIM, within LOW..HIGH."""
    factor = AIM / max(mean, 1.0)
    factor = min(8.0, max(0.125, factor))
    return int(min(high, max(low, round(exposure * factor))))


def is_good(mean):
    return GOOD[0] <= mean <= GOOD[1]


# ------------------------------------------------------------ the camera --
def run(args, binary=False):
    return subprocess.run(["v4l2-ctl"] + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          timeout=10, check=False, text=not binary)


def set_ctrl(dev, name, value):
    run(["-d", dev, "--set-ctrl=%s=%d" % (name, value)])


def grab(dev, skip):
    """The last frame as bytes, or None (busy, or no YUYV)."""
    fmt = run(["-d", dev, "--set-fmt-video=width=%d,height=%d,pixelformat=YUYV" % (WIDTH, HEIGHT),
               "--get-fmt-video"])
    if fmt.returncode != 0 or "YUYV" not in fmt.stdout:
        return None
    w = re.search(r"Width/Height\s*:\s*(\d+)/(\d+)", fmt.stdout)
    size = int(w.group(1)) * int(w.group(2)) * 2 if w else WIDTH * HEIGHT * 2
    got = run(["-d", dev, "--stream-mmap=2", "--stream-skip=%d" % skip, "--stream-count=1",
               "--stream-to=-"], binary=True)
    if got.returncode != 0 or len(got.stdout) < size:
        return None
    return got.stdout[-size:]


def measure(dev):
    """The light value, or raises LookupError (busy or unusable)."""
    ctrls = parse_ctrls(run(["-d", dev, "--list-ctrls"]).stdout)
    exp = ctrls.get("exposure_time_absolute") or ctrls.get("exposure_absolute")
    auto = ctrls.get("auto_exposure") or ctrls.get("exposure_auto")
    first = grab(dev, 1)            # fails at once if another app streams
    if first is None:
        raise LookupError("busy")
    if exp is None or auto is None:
        # No fixed exposure here: the auto-exposed picture's mean alone
        # would read every room as mid grey, so it is no measure of light.
        raise LookupError("this camera's exposure cannot be set")
    exp_name = "exposure_time_absolute" if "exposure_time_absolute" in ctrls else "exposure_absolute"
    auto_name = "auto_exposure" if "auto_exposure" in ctrls else "exposure_auto"
    saved = (auto["value"], exp["value"])
    exposure = max(exp["min"], min(exp["max"], exp["value"] or 100))
    try:
        set_ctrl(dev, auto_name, 1)                 # manual
        mean = 0.0
        for _ in range(TRIES):
            set_ctrl(dev, exp_name, exposure)
            frame = grab(dev, SKIP)
            if frame is None:
                raise LookupError("busy")
            mean = luma_mean(frame)
            if is_good(mean):
                break
            better = next_exposure(exposure, mean, exp["min"], exp["max"])
            if better == exposure:
                break                               # at the end of its range
            exposure = better
        return light_value(mean, exposure)
    finally:
        set_ctrl(dev, auto_name, saved[0])
        set_ctrl(dev, exp_name, saved[1])


def main(_argv):
    dev = find_camera()
    if dev is None:
        log("no colour camera")
        return 1
    try:
        print("%.3f" % measure(dev), flush=True)
    except LookupError as e:
        log("%s: %s" % (dev, e))
        return 3
    except (OSError, subprocess.SubprocessError) as e:
        log("%s: %s" % (dev, e))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
