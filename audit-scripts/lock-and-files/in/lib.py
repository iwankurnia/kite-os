import os, sys, time, json, signal, subprocess, random
sys.path.insert(0, "/usr/lib/kite/shell")
from kiteshell import wf
def procs():
    out = {}
    for p in os.listdir("/proc"):
        if p.isdigit():
            try:
                a = open("/proc/%s/cmdline" % p, "rb").read().split(b"\0")
                st = open("/proc/%s/stat" % p).read().rsplit(")", 1)[1].split()[0]
            except OSError: continue
            if st == "Z" or len(a) < 2: continue
            if a[1].endswith(b"/kite-lock"):
                out[int(p)] = (a[2].decode() if len(a) > 2 and a[2] else "call")
    return out
def kinds(k): return [p for p, w in procs().items() if w == k]
def snap():
    r = subprocess.run(["grim", "-g", "300,722 760x44", "-s", "0.5", "-t", "ppm", "-"], capture_output=True, timeout=20)
    d = r.stdout
    if not d: raise RuntimeError("no picture: "+r.stderr.decode()[:200])
    return d.split(b"\n", 3)[-1]
def diff(a, b):
    n = min(len(a), len(b))
    return sum(abs(a[i] - b[i]) for i in range(0, n, 7)) / max(1, len(range(0, n, 7)))
REF = "/tmp/ref.bin"
def openp(): return diff(snap(), open(REF, "rb").read()) < 6
def ref(): open(REF, "wb").write(snap())
def key(code, s=None):
    if s is None:
        wf.call("stipc/feed_key", {"key": code, "state": True}); time.sleep(.01); wf.call("stipc/feed_key", {"key": code, "state": False}); time.sleep(.01)
    else: wf.call("stipc/feed_key", {"key": code, "state": s})
def typ(t):
    for c in t: key("KEY_" + c.upper())
def noted(): return os.path.exists(os.environ["XDG_RUNTIME_DIR"] + "/kite/locked")
def unlock(word="secret", limit=12):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        typ(word); key("KEY_ENTER")
        t = time.monotonic() + 2.5
        while time.monotonic() < t:
            if not noted() and not kinds("--screen"):
                time.sleep(.5); return True
            time.sleep(.05)
        key("KEY_ESC"); time.sleep(.3)
    return False
def waitfor(f, limit, step=.03):
    t = time.monotonic()
    while time.monotonic() - t < limit:
        if f(): return time.monotonic() - t
        time.sleep(step)
    return None
def state():
    return dict(open=openp(), noted=noted(), procs=sorted(procs().values()))

def hold():
    """no idling while tests run"""
    from gi.repository import Gio, GLib
    global _bus
    _bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    print("hold", _bus.call_sync("org.kiteos.Power1", "/org/kiteos/Power1", "org.kiteos.Power1", "KeepScreenOn", GLib.Variant("(ss)", ("audit", "test")), None, 0, 5000, None))
