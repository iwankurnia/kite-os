#!/usr/bin/env python3
"""Make KiteOS's sounds (packages/kite-shell/usr/share/kite/sounds): short
soft ticks and Clock's alarm tones, made here from sine waves (nothing
copied from anywhere).

    sticky-latch.wav    a modifier latches: one high tick
    sticky-lock.wav     it locks (pressed twice): two rising ticks
    sticky-unlock.wav   it is let go (third press), or sticky keys go off: one low tick
    osk-key.wav         a key of the on-screen keyboard is pressed: a short soft tap
    alarm-chimes.wav    Clock's alarms and timers (played again and again until
    alarm-xylophone.wav they are answered): a phrase of about two seconds and
    alarm-ascending.wav a rest, as Windows' Clock has Chimes, Xylophone, Ascending
    notify-*.wav        a notification came up (one of four, Settings > Sound > System sounds)
    battery-*.wav       the battery is low, or very low
    power-*.wav         the charger went in (two notes up) or came out (down)
    device-*.wav        a USB device went in (up) or came out (down)
    screen-capture.wav  a screenshot was taken: a small shutter, light and quick
    camera-shutter.wav  a photo was taken: the mirror goes up, the works turn, the shutter closes

The sounds of kiteshell/sounds.py are one family: short, soft, quieter than an
alarm; what comes goes up, what goes away goes down.

16-bit mono WAV at 22 050 Hz, a few KB each; PipeWire's pw-play (and paplay,
aplay) play them as they are. The output is the same every run.

    python3 artwork/render-sounds.py [OUT_DIR]
"""
import math
import os
import random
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


def tap(ms=30):
    """A key press: a quick high tick over a little low body, quieter than
    the sticky keys' ticks (it sounds at every key)."""
    n = int(RATE * ms / 1000)
    out = []
    for i in range(n):
        t = i / RATE
        rise = min(1.0, t / 0.001)
        high = math.sin(2 * math.pi * 2300 * t) * math.exp(-t / 0.004)
        low = math.sin(2 * math.pi * 190 * t) * math.exp(-t / 0.010)
        out.append(0.11 * rise * (0.6 * high + 0.8 * low))      # 0.22 until 2026-12-10: the owner asked for 50 %
    return out


def silence(ms):
    return [0.0] * int(RATE * ms / 1000)


def note(name):
    """A note's frequency: 'A4' is 440 Hz."""
    steps = {"C": -9, "D": -7, "E": -5, "F": -4, "G": -2, "A": 0, "B": 2}[name[0]]
    sharp = 1 if "#" in name else 0
    octave = int(name[-1])
    return 440.0 * 2 ** ((steps + sharp + 12 * (octave - 4)) / 12)


def phrase(notes, length_ms, voice, peak=0.5):
    """NOTES [(start ms, note name, loudness)] played by VOICE(freq, t) over
    LENGTH_MS, mixed and brought to PEAK."""
    n = int(RATE * length_ms / 1000)
    out = [0.0] * n
    for start, name, loud in notes:
        freq = note(name)
        first = int(RATE * start / 1000)
        for i in range(first, n):
            t = (i - first) / RATE
            v = voice(freq, t)
            if v is None:
                break
            out[i] += loud * v
    top = max(abs(v) for v in out) or 1.0
    return [peak * v / top for v in out]


def bell(freq, t):
    """A small bell: a few partials, the higher ones dying sooner."""
    if t > 2.0:
        return None
    rise = min(1.0, t / 0.002)
    v = 0.0
    for ratio, amp, decay in ((1.0, 1.0, 0.55), (2.0, 0.45, 0.35), (2.76, 0.30, 0.22), (5.40, 0.12, 0.10)):
        v += amp * math.exp(-t / decay) * math.sin(2 * math.pi * freq * ratio * t)
    return rise * v


def mallet(freq, t):
    """A wooden bar: the note and its fourth partial, short."""
    if t > 0.6:
        return None
    rise = min(1.0, t / 0.0015)
    return rise * (math.exp(-t / 0.11) * math.sin(2 * math.pi * freq * t)
                   + 0.25 * math.exp(-t / 0.03) * math.sin(2 * math.pi * freq * 3.93 * t))


def soft(freq, t):
    """A soft round tone that swells in and fades."""
    if t > 0.9:
        return None
    swell = min(1.0, t / 0.04)
    return swell * math.exp(-t / 0.28) * (math.sin(2 * math.pi * freq * t)
                                          + 0.18 * math.sin(4 * math.pi * freq * t))


def ended(samples, ms=25):
    """SAMPLES with their last MS faded out: no click where a tone is cut."""
    n = min(len(samples), int(RATE * ms / 1000))
    return samples[:-n] + [v * (n - i) / n for i, v in enumerate(samples[-n:])]


def glass(freq, t):
    """A light bell for the short sounds: rounder than bell(), and gone sooner."""
    if t > 1.0:
        return None
    rise = min(1.0, t / 0.004)
    return rise * (math.exp(-t / 0.20) * math.sin(2 * math.pi * freq * t)
                   + 0.28 * math.exp(-t / 0.11) * math.sin(4 * math.pi * freq * t)
                   + 0.08 * math.exp(-t / 0.04) * math.sin(2 * math.pi * freq * 5.4 * t))


def event(notes, length_ms, voice, peak=0.26):
    return ended(phrase(notes, length_ms, voice, peak))


# A knock of a camera's small metal parts: (Hz, loudness, seconds to die)
METAL = ((1480, 0.50, 0.0070), (2350, 0.55, 0.0050), (3420, 0.45, 0.0036), (5150, 0.30, 0.0024))


def shutter(knocks, length_ms, peak):
    """A camera's shutter (owner, 2026-12-30: the plain clicks before did not sound like one). KNOCKS is
    [(start ms, pitch, body, loudness)]. Metal parts never meet once: each knock is three blows within 9 ms,
    of a burst of hiss, the metal's own tones (METAL, times PITCH) and BODY, the thud of the case. Then the
    camera's hollow inside: three short echoes."""
    noise = random.Random(7)                # the same noise every run
    n = int(RATE * length_ms / 1000)
    dry = [0.0] * n
    for start, pitch, body, loud in knocks:
        for later, share in ((0.0, 1.0), (3.4, 0.55), (8.7, 0.30)):
            first, before = int(RATE * (start + later) / 1000), 0.0
            for i in range(first, min(n, first + int(RATE * 0.08))):
                t = (i - first) / RATE
                white = noise.uniform(-1, 1)
                hiss, before = white - 0.7 * before, white          # without its low part
                v = 0.95 * hiss * math.exp(-t / 0.0042)
                v += sum(amp * math.exp(-t / die) * math.sin(2 * math.pi * hz * pitch * t) for hz, amp, die in METAL)
                v += body * math.exp(-t / 0.016) * math.sin(2 * math.pi * 185 * t)
                dry[i] += loud * share * min(1.0, t / 0.0004) * v
    out = list(dry)
    for ms, share in ((6.1, 0.22), (11.3, 0.14), (18.9, 0.08)):
        back = int(RATE * ms / 1000)
        for i in range(back, n):
            out[i] += share * dry[i - back]
    top = max(abs(v) for v in out) or 1.0
    return ended([peak * v / top for v in out], 25)


def chimes():
    return phrase([(0, "E5", 1.0), (180, "G#5", 0.9), (360, "B5", 0.85), (540, "E6", 0.8)], 2400, bell)


def xylophone():
    return phrase([(0, "C6", 1.0), (130, "E6", 0.9), (260, "G6", 0.9), (390, "E6", 0.8), (520, "C6", 0.8),
                   (780, "G6", 0.9), (910, "C7", 0.8)], 2200, mallet)


def ascending():
    return phrase([(0, "C5", 0.8), (200, "D5", 0.85), (400, "E5", 0.9), (600, "G5", 0.95), (800, "C6", 1.0)],
                  2300, soft)


SOUNDS = {
    "sticky-latch.wav": tick(1320),
    "sticky-lock.wav": tick(1175) + silence(30) + tick(1568),
    "sticky-unlock.wav": tick(660, 70),
    "osk-key.wav": tap(),
    "alarm-chimes.wav": chimes(),
    "alarm-xylophone.wav": xylophone(),
    "alarm-ascending.wav": ascending(),
    "notify-drop.wav": event([(0, "A5", 0.8), (95, "D6", 1.0)], 800, glass),
    "notify-chime.wav": event([(0, "G5", 1.0), (0, "D6", 0.6), (150, "B5", 0.8)], 1100, bell, 0.24),
    "notify-wood.wav": event([(0, "C6", 0.9), (90, "G6", 1.0)], 450, mallet, 0.30),
    "notify-glow.wav": event([(0, "E5", 1.0), (70, "B5", 0.7)], 900, soft, 0.28),
    "battery-low.wav": event([(0, "E5", 1.0), (190, "C5", 0.95)], 900, glass, 0.30),
    "battery-critical.wav": event([(0, "G5", 1.0), (170, "E5", 1.0), (340, "C5", 1.0),
                                   (700, "G5", 1.0), (870, "E5", 1.0), (1040, "C5", 1.0)], 1700, glass, 0.38),
    "power-plug.wav": event([(0, "C5", 0.8), (110, "G5", 1.0)], 700, soft),
    "power-unplug.wav": event([(0, "G5", 0.9), (110, "C5", 0.9)], 650, soft, 0.24),
    "device-added.wav": event([(0, "A5", 0.8), (85, "E6", 1.0)], 400, mallet),
    "device-removed.wav": event([(0, "E6", 0.8), (85, "A5", 1.0)], 400, mallet, 0.24),
    "screen-capture.wav": shutter([(0, 1.25, 0.12, 0.75), (58, 1.45, 0.05, 1.0)], 170, 0.36),
    "camera-shutter.wav": shutter([(0, 0.95, 0.60, 1.0), (34, 1.5, 0.0, 0.10), (52, 1.6, 0.0, 0.08), (71, 1.4, 0.0, 0.10),
                                   (112, 1.15, 0.30, 0.90)], 300, 0.42),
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
