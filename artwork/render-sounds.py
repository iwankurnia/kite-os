#!/usr/bin/env python3
"""Make KiteOS's sticky keys sounds (packages/kite-shell/usr/share/kite/sounds):
short soft ticks, made here from sine waves (nothing copied from anywhere).

    sticky-latch.wav    a modifier latches: one high tick
    sticky-lock.wav     it locks (pressed twice): two rising ticks
    sticky-unlock.wav   it is let go (third press), or sticky keys go off: one low tick

16-bit mono WAV at 22 050 Hz, a few KB each; PipeWire's pw-play (and paplay,
aplay) play them as they are. The output is the same every run.

    python3 artwork/render-sounds.py [OUT_DIR]
"""
import math
import os
import struct
import sys
import wave

RATE = 22050
LEVEL = 0.32           # well under full scale: a tick, not a beep


def tick(freq, ms=55):
    """A sine with a 3 ms rise and an exponential fall, plus a quiet octave
    for a little body."""
    n = int(RATE * ms / 1000)
    out = []
    for i in range(n):
        t = i / RATE
        rise = min(1.0, t / 0.003)
        fall = math.exp(-t / (ms / 1000 / 4.5))
        v = math.sin(2 * math.pi * freq * t) + 0.25 * math.sin(4 * math.pi * freq * t)
        out.append(LEVEL * rise * fall * v / 1.25)
    return out


def silence(ms):
    return [0.0] * int(RATE * ms / 1000)


SOUNDS = {
    "sticky-latch.wav": tick(1320),
    "sticky-lock.wav": tick(1175) + silence(30) + tick(1568),
    "sticky-unlock.wav": tick(660, 70),
}


def write(path, samples):
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1.0, min(1.0, s)) * 32767)) for s in samples))


def main(argv):
    here = os.path.dirname(os.path.abspath(__file__))
    out = argv[1] if len(argv) > 1 else os.path.join(here, "..", "packages", "kite-shell", "usr", "share",
                                                     "kite", "sounds")
    os.makedirs(out, exist_ok=True)
    for name, samples in SOUNDS.items():
        write(os.path.join(out, name), samples)
        print(os.path.join(out, name))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
