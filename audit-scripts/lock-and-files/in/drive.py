"""Random input and requests while a crowd of programs does what it likes: drive.py SEED SECONDS
(ONEOUT=1: no other screens). Ends with 1 when the compositor has gone, and says what it was asked last."""
import json, os, random, socket, struct, subprocess, sys, time
W, H = 1280, 800
class Ipc:
    def __init__(self):
        self.s = socket.socket(socket.AF_UNIX); self.s.settimeout(60); self.s.connect(os.environ["WAYFIRE_SOCKET"])
    def rd(self, n):
        b = b""
        while len(b) < n:
            p = self.s.recv(n - len(b))
            if not p: raise EOFError("the compositor has gone")
            b += p
        return b
    def ask(self, method, **data):
        m = json.dumps({"method": method, "data": data}).encode()
        self.s.sendall(struct.pack("=I", len(m)) + m)
        while True:
            r = json.loads(self.rd(struct.unpack("=I", self.rd(4))[0]))
            if "event" not in r: return r
seed, seconds = int(sys.argv[1]), float(sys.argv[2])
r = random.Random(seed)
i = Ipc()
watch = Ipc(); watch.ask("window-rules/events/watch")
KEYS = "LEFTMETA LEFTALT TAB ESC ENTER LEFT RIGHT UP DOWN A B F4 F11 LEFTSHIFT LEFTCTRL SPACE D".split()
plugins = i.ask("wayfire/get-config-option", option="core/plugins")["value"]
held, extra, last, locks = set(), [], [], None
end, n = time.time() + seconds, 0
def views(): return [v for v in i.ask("window-rules/list-views") if v.get("app-id") != "nil"]
vs = []
while time.time() < end:
    n += 1
    k = r.randrange(41)
    if n % 7 == 0 or not vs: vs = views() or [{"id": 1}]
    v = r.choice(vs)["id"]
    if k < 5: q = ("stipc/move_cursor", dict(x=r.randrange(W), y=r.randrange(H)))
    elif k < 9: q = ("stipc/feed_button", dict(combo=r.choice(["BTN_LEFT", "BTN_LEFT", "BTN_RIGHT"]), mode=r.choice(["press", "release", "full", "full"])))
    elif k < 12:
        key = r.choice(sorted(held)) if held and r.random() < .6 else r.choice(KEYS)
        q = ("stipc/feed_key", dict(key="KEY_" + key, state=key not in held)); held ^= {key}
    elif k == 12: q = ("stipc/touch", dict(finger=r.randrange(3), x=r.randrange(W), y=r.randrange(H)))
    elif k == 13: q = ("stipc/touch_release", dict(finger=r.randrange(3)))
    elif k == 14: q = ("kite-overview/" + r.choice(["open", "open", "close", "add", "close-selected", "activate"]), {})
    elif k == 15: q = r.choice([("kite-overview/step", dict(by=r.choice([-1, 1]))), ("kite-overview/desktops", dict(names=[""] * r.randrange(1, 5)))])
    elif k == 16: q = ("kite-switcher/" + r.choice(["next", "next", "prev", "commit", "cancel"]), {})
    elif k == 17: q = ("kite-peek/show", dict(view_ids=[x["id"] for x in r.sample(vs, min(len(vs), r.randrange(1, 6)))], anchor=dict(x=r.randrange(W), y=752, width=40, height=48)))
    elif k == 18: q = ("kite-peek/hide", {})
    elif k == 19: q = ("wm-actions/" + r.choice(["set-minimized", "set-fullscreen", "set-sticky", "set-always-on-top", "send-to-back"]), dict(view_id=v, state=r.random() < .5))
    elif k == 20: q = ("window-rules/configure-view", dict(id=v, geometry=dict(x=r.randrange(-200, W), y=r.randrange(-50, H), width=r.randrange(1, W), height=r.randrange(1, H))))
    elif k == 21: q = ("window-rules/close-view", dict(id=v)) if r.random() < .3 else ("window-rules/focus-view", dict(id=v))
    elif k == 22: q = ("vswitch/set-workspace", {"x": r.randrange(3), "y": 0, "output-id": r.choice([1, 1, 2, 3])})
    elif k == 23 and not os.environ.get('ONEOUT') and not r.randrange(6):
        if extra and r.random() < .5: q = ("wayfire/destroy-headless-output", {"output": extra.pop()})
        else:
            a = i.ask("wayfire/create-headless-output", width=r.choice([640, 1280]), height=480); q = None
            if a.get("output"): extra.append(a["output"]["name"] if isinstance(a["output"], dict) else a["output"])
    elif k == 24 and not r.randrange(4): q = ("wayfire/set-config-options", {"output:HEADLESS-1/transform": r.choice(["normal", "90", "180"])}) if r.random() < .3 else ("wayfire/set-config-options", {"output:HEADLESS-1/scale": r.choice([1.0, 1.25, 2.0])})
    elif k == 25 and not r.randrange(3): q = ("kite-power-key/" + r.choice(["screen-off", "screen-on"]), {})
    elif k == 26 and not r.randrange(3): q = ("kite-cover/" + r.choice(["show", "hold", "release", "release"]), {})
    elif k == 27: q = ("stipc/tablet/" + r.choice(["tool_proximity", "tool_tip", "tool_button", "tool_axis"]), dict(x=r.randrange(W), y=r.randrange(H), proximity_in=r.random() < .6, state=r.random() < .5, button=331, pressure=.5))
    elif k == 28 and not r.randrange(3): q = ("kite-rotate/prepare", {})
    elif k == 29: q = ("kite-hang/ping", dict(view_id=v))
    elif k >= 38:
        q = r.choice([("kite-busy/begin", dict(token="t%d" % r.randrange(5), app=r.choice([str(next((x for x in vs if x["id"] == v), {}).get("app-id")), "nobody"]), seconds=r.choice([1, 3]))),
                      ("kite-busy/end", dict(token="t%d" % r.randrange(5))), ("kite-busy/process", dict(token="t%d" % r.randrange(5), pid=r.choice([os.getpid(), 1, 99999]))),
                      ("wayfire/set-config-options", {"input/cursor_theme": r.choice(["Adwaita", "none"])}) if not r.randrange(8) else ("kite-busy/state", {})])
    elif k >= 30:
        app = next((x for x in vs if x["id"] == v), {}).get("app-id") or "x"
        q = r.choice([("kite-away/" + r.choice(["put", "put", "put", "bring", "bring", "close"]), dict(view_id=v)),
                      ("kite-away/" + r.choice(["put", "put", "bring"]), dict(view_id=v)),
                      ("kite-away/expect", dict(app_id=app, seconds=r.choice([0, 1, 5]))),
                      ("kite-away/keep", r.choice([dict(app_id=app, on=r.random() < .4), dict(view_id=v, on=r.random() < .4)])),
                      ("wm-actions/set-fullscreen", dict(view_id=v, state=r.random() < .5)),
                      ("window-rules/configure-view", dict(id=v, output_id=r.choice([1, 1, 2, 3]))),
                      ("grid/" + r.choice(["slot_c", "slot_l", "restore"]), dict(view_id=v, output_id=1)),
                      ("vswitch/set-workspace", {"x": r.randrange(3), "y": 0, "view-id": v, "output-id": 1})])
        if not r.randrange(400): q = ("wayfire/set-config-options", {"core/plugins": plugins.replace(" kite-away", "") if r.random() < .5 else plugins})
    else: q = None
    if q:
        last = (last + [q])[-12:]
        try: a = i.ask(q[0], **q[1])
        except (OSError, EOFError) as e:
            print("GONE", e, *last, sep="\n  "); sys.exit(1)
        if os.environ.get("CROWD_SAY") and "error" in a and "find" not in str(a): print(q, a)
    if r.random() < .5: time.sleep(r.random() * .02)
i.ask("wayfire/set-config-options", **{"core/plugins": plugins})
for k in held: i.ask("stipc/feed_key", key="KEY_" + k, state=False)
for m, d in (("kite-power-key/screen-on", {}), ("kite-cover/release", {}), ("kite-overview/close", {}), ("kite-switcher/cancel", {}), ("kite-peek/hide", {}),
             ("kite-overview/desktops", {"names": [""]}), ("stipc/feed_button", {"combo": "BTN_LEFT", "mode": "release"}),
             ("stipc/tablet/tool_proximity", {"x": 1, "y": 1, "proximity_in": False}),
             ("wayfire/set-config-options", {"output:HEADLESS-1/transform": "normal", "output:HEADLESS-1/scale": float(os.environ.get("FILM_SCALE", "1"))})): i.ask(m, **d)
for f in range(3): i.ask("stipc/touch_release", finger=f)
for e in extra: i.ask("wayfire/destroy-headless-output", output=e)
print("asked", n)
