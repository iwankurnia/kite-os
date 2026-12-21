"""The restore file: $XDG_RUNTIME_DIR/kite/cast.json. The engine writes it
BEFORE each change it makes to the desktop, so whatever happens (a crash,
SIGKILL, the shell gone) `kite-cast --restore` can undo it:

    {"pid": 1234, "display": {"id": "AA:BB:..", "name": "Living room TV"},
     "outputs": [{"name": "HEADLESS-1", "display": "Living room TV"}],
     "creating_output": ["eDP-1"],          # names that were there before
     "screens_off": [{"name": "eDP-1", "mode": "1920x1080@60.000Hz",
                      "position": [0, 0], "scale": 1.25, "transform": "normal"}],
     "sink": {"old_default": "alsa_output.pci-...", "module": 42}}

"outputs" is also how Settings > Display names the cast screen. Restoring
switches the screens back on first (never a moment with no screen), then
removes the cast screens, then puts the sound back, then the file goes.
It can run any number of times.
"""
import json
import os

NULL_SINK = "kite_cast"


def path():
    run = os.environ.get("XDG_RUNTIME_DIR") or "/run/user/%d" % os.getuid()
    return os.path.join(run, "kite", "cast.json")


def read(file_path=None):
    try:
        with open(file_path or path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return None


class RestoreFile:
    """The engine's copy of the file, written atomically on every change."""

    def __init__(self, file_path=None, pid=None):
        self.path = file_path or path()
        self.data = {"pid": pid or os.getpid(), "outputs": [], "screens_off": []}

    def reset(self):
        """Empty again (the file itself is removed by the caller)."""
        self.data = {"pid": self.data.get("pid") or os.getpid(), "outputs": [], "screens_off": []}

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.path)

    def set_display(self, ident, name):
        self.data["display"] = {"id": ident, "name": name}
        self.save()

    def creating_output(self, existing):
        self.data["creating_output"] = sorted(existing)
        self.save()

    def add_output(self, name, display):
        self.data.pop("creating_output", None)
        if not any(o.get("name") == name for o in self.data["outputs"]):
            self.data["outputs"].append({"name": name, "display": display})
        self.save()

    def remove_output(self, name):
        self.data["outputs"] = [o for o in self.data["outputs"] if o.get("name") != name]
        self.save()

    def screen_off(self, entry):
        self.data["screens_off"] = [s for s in self.data["screens_off"] if s.get("name") != entry["name"]]
        self.data["screens_off"].append(entry)
        self.save()

    def screen_on(self, name):
        self.data["screens_off"] = [s for s in self.data["screens_off"] if s.get("name") != name]
        self.save()

    def set_sink(self, old_default, module=None):
        self.data["sink"] = {"old_default": old_default, "module": module}
        self.save()

    def clear_sink(self):
        self.data.pop("sink", None)
        self.save()

    def is_empty(self):
        return not (self.data["outputs"] or self.data["screens_off"] or self.data.get("sink")
                    or self.data.get("creating_output"))

    def remove(self):
        for p in (self.path, self.path + ".tmp"):
            try:
                os.unlink(p)
            except OSError:
                pass


# -------------------------------------------------------------- undoing --
def screen_on_command(entry):
    """wlr-randr arguments that bring a screen back as it was."""
    cmd = ["wlr-randr", "--output", entry["name"], "--on"]
    if entry.get("mode"):
        cmd += ["--mode", entry["mode"]]
    pos = entry.get("position")
    if pos and len(pos) == 2:
        cmd += ["--pos", "%d,%d" % (int(pos[0]), int(pos[1]))]
    if entry.get("scale"):
        cmd += ["--scale", "%g" % float(entry["scale"])]
    if entry.get("transform"):
        cmd += ["--transform", str(entry["transform"])]
    return cmd


def null_sink_modules(listing):
    """Module ids of our null sink in `pactl list short modules`."""
    out = []
    for line in listing.splitlines():
        parts = line.split("\t")
        if len(parts) >= 3 and parts[1] == "module-null-sink" and "sink_name=%s" % NULL_SINK in parts[2]:
            try:
                out.append(int(parts[0]))
            except ValueError:
                pass
    return out


def sink_index(listing, name):
    """The index of sink NAME in `pactl list short sinks`, or None."""
    for line in listing.splitlines():
        parts = line.split("\t")
        if len(parts) >= 2 and parts[1] == name:
            return parts[0]
    return None


def inputs_on(run, name):
    """Indexes of the playing streams (sink inputs) on sink NAME."""
    rc, sinks = run(["pactl", "list", "short", "sinks"])
    index = sink_index(sinks, name) if rc == 0 else None
    if index is None:
        return []
    rc, out = run(["pactl", "list", "short", "sink-inputs"])
    if rc != 0:
        return []
    return [p[0] for p in (line.split("\t") for line in out.splitlines()) if len(p) >= 2 and p[1] == index]


def headless_names(outputs):
    return [o["name"] for o in outputs if str(o.get("name", "")).startswith("HEADLESS-")]


def undo(data, run, ipc, log=None):
    """Undo what DATA (the file's contents) lists. RUN(argv) -> (rc, out);
    IPC(method, data) -> answer or raises. Returns the steps taken."""
    log = log or (lambda text: None)
    steps = []
    for entry in data.get("screens_off") or []:
        if not entry.get("name"):
            continue
        rc, _ = run(screen_on_command(entry))
        if rc != 0 and entry.get("mode"):
            # The old mode may be gone (another screen plugged in): any mode.
            rc, _ = run(screen_on_command(dict(entry, mode=None)))
        steps.append("on %s%s" % (entry["name"], "" if rc == 0 else " (failed %s)" % rc))
    names = [o.get("name") for o in data.get("outputs") or [] if o.get("name")]
    before = data.get("creating_output")
    if before is not None:
        # Made, but the engine stopped before it wrote the name down: the
        # headless outputs that were not there before.
        rc, out = run(["wlr-randr", "--json"])
        try:
            now = headless_names(json.loads(out)) if rc == 0 else []
        except ValueError:
            now = []
        names += [n for n in now if n not in before and n not in names]
    for name in names:
        try:
            ipc("wayfire/destroy-headless-output", {"output": name})
            steps.append("removed %s" % name)
        except Exception as e:                        # noqa: BLE001 - gone already, or not ours
            log("destroy %s: %s" % (name, e))
            steps.append("remove %s (%s)" % (name, e))
    sink = data.get("sink")
    if sink:
        old = sink.get("old_default")
        if old and old != NULL_SINK:
            run(["pactl", "set-default-sink", old])
            for index in inputs_on(run, NULL_SINK):
                run(["pactl", "move-sink-input", index, old])
            steps.append("sound to %s" % old)
        modules = []
        if sink.get("module") is not None:
            modules.append(int(sink["module"]))
        rc, out = run(["pactl", "list", "short", "modules"])
        if rc == 0:
            modules += [m for m in null_sink_modules(out) if m not in modules]
        for m in modules:
            run(["pactl", "unload-module", str(m)])
            steps.append("unloaded %d" % m)
    return steps


def pid_alive(pid, me=None):
    """A running kite-cast other than this process?"""
    if not pid or pid == (me or os.getpid()):
        return False
    try:
        with open("/proc/%d/cmdline" % int(pid), "rb") as f:
            cmd = f.read().replace(b"\0", b" ")
    except (OSError, ValueError):
        return False
    return b"kite-cast" in cmd and b"--restore" not in cmd


def restore(file_path=None, run=None, ipc=None, log=None, force=False):
    """`kite-cast --restore`: undo what the file lists and remove it.
    Leaves a running engine's file alone unless FORCE. Returns the steps,
    or None when there was nothing to do."""
    file_path = file_path or path()
    data = read(file_path)
    if data is None:
        return None
    if not force and pid_alive(data.get("pid")):
        if log:
            log("kite-cast %s is still running; its file is left alone" % data.get("pid"))
        return None
    steps = undo(data, run or default_run, ipc or default_ipc, log)
    leftovers = [file_path, file_path + ".tmp"]
    if data.get("pid"):
        # wf-recorder's log of a killed engine (the recorder itself ends on
        # its own: its pipe has no reader any more).
        leftovers.append(os.path.join(os.path.dirname(file_path), "cast-recorder-%s.log" % data["pid"]))
    for p in leftovers:
        try:
            os.unlink(p)
        except OSError:
            pass
    return steps


def default_run(argv, timeout=10):
    import subprocess
    try:
        r = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=timeout)
        return r.returncode, r.stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return 127, ""


def default_ipc(method, data=None):
    from .. import wf
    return wf.call(method, data)
