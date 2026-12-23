"""A computer with screens for tests: kiteshell/lid.py, kitesettings/arrange.py
and kiteshell/project.py (the real code) against a model of what Wayfire 0.9
does with screens (src/core/output-layout.cpp), with virtual time and GDK's
monitor events. Not a test by itself.

    w = World(tmp_path, monkeypatch, {"eDP-1": {}, "HDMI-A-1": MSI})
    w.sign_in(); w.choose("second-only"); w.unplug("HDMI-A-1"); w.seen()

A screen that is `off` is dark; one that mirrors is lit only while the screen
it copies is there, on, and shows its own picture; the idle timer darkens all
of them without changing a setting; one in `broken` never lights up. Every
command takes `cmd_ms`, and while Super+P's thread (or Settings) waits for one
the shell's main loop goes on: lid.py looks in the middle of their changes, and
`inject = (N, call)` does something before the Nth command.
"""
import json

from kiteshell import lid, project
from kitesettings import arrange, randr, util

SELF, NONE, IDLE, MIRROR = "self", "none", "idle", "mirror"
MSI = {"make": "Microstep", "model": "MSI MP223", "serial": "PB1"}
DELL = {"make": "Dell", "model": "U2419H", "serial": "9"}
EPSON = {"make": "Epson", "model": "Projector", "serial": "7"}
WIDTH, HEIGHT = {"eDP-1": 1536}, 1080


class World:
    def __init__(self, tmp_path, monkeypatch, screens, cmd_ms=60, closed=False):
        self.tmp = tmp_path
        self.now, self.queue, self.ids = 0, [], 0
        self.conf = {}                          # (section, key) -> value: shell.ini
        self.off = {}                           # display-off.json
        self.plugged, self.source = {}, {}
        self.closed, self.cmd_ms = closed, cmd_ms
        self.part, self.monitors = None, set()
        self.dark_since, self.dark = None, []   # spells without any picture, in ms
        self.writes = 0
        self.fail = []                          # commands (their second word) that fail once
        self.asked = []
        self.broken = set()                     # screens that never light up
        self.power = "active"                   # kite-powerd's State
        self.inject, self.count, self.looking = None, 0, False
        w = self
        look = getattr(lid.Lid.apply, "real", lid.Lid.apply)

        def apply(part):                        # lid.py's own commands hold the main loop
            w.looking = True
            try:
                return look(part)
            finally:
                w.looking = False
        apply.real = look
        monkeypatch.setattr(lid.Lid, "apply", apply)
        monkeypatch.delenv("KITE_LID_INTERNAL", raising=False)
        monkeypatch.setattr(lid, "STATE", str(tmp_path / "lid.json"))
        monkeypatch.setattr(lid, "ONLY", str(tmp_path / "only.json"))
        monkeypatch.setattr(lid, "run", self.command)
        monkeypatch.setattr(lid, "cast_screens", lambda: {n for n in w.plugged if n.startswith("HEADLESS")})
        monkeypatch.setattr(lid, "lid_closed", lambda: w.closed)
        monkeypatch.setattr(lid, "power_state", lambda: w.power)
        from kiteshell import wf
        monkeypatch.setattr(wf, "call", lambda _name: w.idle())      # kite-power-key/screen-off
        monkeypatch.setattr(lid, "GLib", type("GLib", (), {
            "SOURCE_REMOVE": False, "timeout_add": staticmethod(self.timeout_add),
            "source_remove": staticmethod(self.source_remove),
            "get_monotonic_time": staticmethod(lambda: w.now * 1000)}))
        monkeypatch.setattr(util, "wf_get", lambda s, k, default=None: (w.spend(), w.conf.get((s, k), default))[1])
        monkeypatch.setattr(util, "wf_set", lambda s, k, v: w.set((s, k), str(v)))
        monkeypatch.setattr(util, "wf_unset", lambda s, k: w.set((s, k), None))
        monkeypatch.setattr(util, "read_display_off", lambda: dict(w.off))
        monkeypatch.setattr(util, "write_display_off", lambda d: setattr(w, "off", dict(d)))
        monkeypatch.setattr(randr, "read_outputs", self.read_outputs)
        monkeypatch.setattr(arrange.time, "sleep", lambda s: w.run_until(w.now + int(s * 1000)))
        from kiteshell import castui
        monkeypatch.setattr(castui, "cast_outputs", lambda _d: {n: "TV" for n in w.plugged if n.startswith("HEADLESS")})
        for name, ident in screens.items():
            self.plugged = dict({name: ident}, **self.plugged)      # the newest first, as wlr-randr lists them
        self.reconfigure()

    # ---- time
    def timeout_add(self, ms, call):
        self.ids += 1
        self.queue.append((self.now + ms, self.ids, call))
        return self.ids

    def source_remove(self, ident):
        self.queue = [e for e in self.queue if e[1] != ident]

    def spend(self):
        if self.looking:
            self.now += self.cmd_ms
            self.check()
            return
        self.count += 1
        if self.inject and self.count >= self.inject[0]:
            call, self.inject = self.inject[1], None
            call()
        self.run_until(self.now + self.cmd_ms)

    def run_until(self, end):
        for _ in range(400):
            due = sorted((e for e in self.queue if e[0] <= end), key=lambda e: e[:2])
            if not due:
                break
            self.queue.remove(due[0])
            self.now = max(self.now, due[0][0])
            due[0][2]()
        else:
            raise AssertionError("it never settles")
        self.now = max(self.now, end)
        self.check()

    def rest(self, ms=12000):
        self.run_until(self.now + ms)

    # ---- the compositor
    def mode(self, name):
        return self.conf.get(("output:" + name, "mode")) or "auto"

    def reconfigure(self):
        """A setting changed or a screen came: every screen as its setting
        says (which also wakes the ones the idle timer darkened)."""
        for name in self.plugged:
            mode = self.mode(name)
            self.source[name] = NONE if mode == "off" else MIRROR if mode.startswith("mirror") else SELF
        self.events()

    def lit(self, name):
        if name in self.broken:
            return False
        if self.source.get(name) == MIRROR:
            return self.source.get(self.mode(name).split()[1]) == SELF
        return self.source.get(name) == SELF

    def events(self):
        self.source = {n: s for n, s in self.source.items() if n in self.plugged}
        new = {n for n, s in self.source.items() if s in (SELF, IDLE)} or {"NOOP-1"}
        old, self.monitors = self.monitors, new
        if self.part is not None:
            for _ in new ^ old:
                self.part.changed()
        self.check()

    def seen(self):
        """The screens a person can see something on: not one under a closed lid."""
        return sorted(n for n in self.plugged if self.lit(n) and not (self.closed and lid.is_internal(n)))

    def check(self):
        dark = bool(self.plugged) and not self.seen()
        if dark and self.dark_since is None:
            self.dark_since = self.now
        elif not dark and self.dark_since is not None:
            self.dark.append(self.now - self.dark_since)
            self.dark_since = None

    def boxes(self):
        """{name: (x, width)} of the screens with their own picture: at their
        place, or right of the others when they have none."""
        own = [n for n in self.plugged if self.source[n] == SELF]
        found = {}
        for name in sorted(own, key=lambda n: ("output:" + n, "position") not in self.conf):
            place = self.conf.get(("output:" + name, "position"))
            x = int(place.split(",")[0]) if place else max([a + b for a, b in found.values()] + [0])
            found[name] = (x, WIDTH.get(name, 1920))
        return found

    def overlap(self):
        boxes = sorted(self.boxes().values())
        return any(a + b > c for (a, b), (c, _d) in zip(boxes, boxes[1:]))

    # ---- the programs
    def set(self, key, value):
        self.spend()
        old = self.conf.get(key)
        if value is None:
            self.conf.pop(key, None)
        else:
            self.conf[key] = value
        self.writes += 1
        if old != value and key[0].startswith("output:"):
            self.reconfigure()
        return True

    def items(self):
        boxes = self.boxes()
        return [dict(ident, name=n, enabled=self.lit(n), position={"x": boxes.get(n, (0, 0))[0], "y": 0}, scale=1.0,
                     modes=[{"width": WIDTH.get(n, 1920), "height": HEIGHT, "refresh": 60.0, "preferred": True,
                             "current": self.lit(n)}]) for n, ident in self.plugged.items()]

    def read_outputs(self):
        self.spend()
        return randr.parse_json(json.dumps(self.items()))

    def command(self, cmd):
        self.spend()
        self.asked.append(" ".join(cmd[:2]))
        if cmd[1] in self.fail:
            self.fail.remove(cmd[1])
            return 1, ""
        if cmd[0] == "wlr-randr":
            return 0, json.dumps(self.items())
        if cmd[1] == "list":
            return 0, "".join("[%s]\n%s = %s\n" % (s, k, v) for (s, k), v in self.conf.items())
        self.set((cmd[2], cmd[3]), cmd[4] if cmd[1] == "set" else None)
        return 0, ""

    # ---- the person
    def sign_in(self):
        """A new session: what the shell had in memory is gone."""
        self.queue = []
        self.part = lid.Lid(None)
        self.part.closed = lambda: self.closed
        self.part.begin()
        self.rest()

    def sign_out(self):
        self.queue, self.part = [], None

    def plug(self, name, ident, rest=True):
        self.plugged = dict({name: ident}, **self.plugged)
        self.reconfigure()
        if rest:
            self.rest()

    def unplug(self, name, rest=True):
        del self.plugged[name]
        self.events()
        if rest:
            self.rest()

    def lid(self, closed, rest=True):
        self.closed = closed
        self.check()
        self.part.changed()
        if rest:
            self.rest()

    def idle(self):
        self.power = "screen-off"
        self.source = {n: IDLE if s == SELF else s for n, s in self.source.items()}
        self.events()

    def wake(self):
        self.power = "active"
        self.source = {n: SELF if s == IDLE else s for n, s in self.source.items()}
        self.events()
        self.rest()

    def card(self):
        return project.look()

    def choose(self, choice, rest=True):
        """Super+P, CHOICE, Enter; what use() returns, for go_back()."""
        card, self.count = self.card(), 0
        before = project.use(card, choice)
        if self.part is not None:
            self.part.changed()                 # Project.chosen()
        if rest:
            self.rest()
        return before

    def modes(self):
        return {s[len("output:"):]: v for (s, k), v in self.conf.items() if k == "mode"}
