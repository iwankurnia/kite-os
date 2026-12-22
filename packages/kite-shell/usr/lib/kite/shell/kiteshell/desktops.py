"""Several desktops in one row, on the compositor's workspaces.

They are dynamic, as GNOME's (owner, 2026-12-22): there is always one empty
desktop at the end, and an empty one in between goes when it is left; one with
a name stays. The compositor's Task view plug-in (kite-overview) does that: it
knows every window. The shell tells it the desktops' names and hears on
`kite-overview/watch` (kiteshell/taskview.py hands the events on) how the row
has changed: `on_plan`. Switching is the `vswitch` plug-in's short slide;
windows move between desktops through `window-rules/configure-view`, whose
coordinates are relative to the desktop on screen, one screen width per
desktop.

Without that plug-in the number of desktops is the user's to choose, as it
was before: Wayfire's grid is `vwidth` x 1, set through `kite-shell-config set
core vwidth N` (Wayfire 0.9 applies a new grid at once and keeps the windows).

~/.config/kite/desktop.json, key "desktops": a list with one entry per
desktop, the name the user gave it or null for the default ("Desktop 2"),
so default names renumber when a desktop goes. Every other key of the file is
kept; the file is written whole and renamed into place, and only when a name
changes or moves, never for a desktop that merely comes or goes.

For the taskbar (kiteshell/taskbar.py):

    from kiteshell import desktops
    model = desktops.get()                     # one shared model
    model.connect(callback)                    # after a switch, add, close, move, rename
    model.windows_here(xfw_windows)            # those on the desktop on screen
    model.where(xfw_windows)                   # (desktop on screen, [each one's desktop])
    model.targets(app_ids, title)              # [(index, name)] for "Move to"
    model.move_window(app_ids, title, index)   # index == count: a new desktop

Costs nothing while idle: the model listens on the shell's one compositor
watch (kiteshell/taskview.py hands it the events), and reads the compositor
only when something asks.
"""
import json
import os
import subprocess
import tempfile

from . import wf

MAX_DESKTOPS = 9           # eight in use and the empty one (kite-overview-rules.hpp, MOST_DESKTOPS)
PLUGIN = "kite-overview/"
SWITCH_MS = 180            # vswitch's slide ([vswitch] duration)
RELOAD_MS = 150            # Wayfire applies a rewritten wayfire.ini within this


# ------------------------------------------------------------ pure logic --

def config_path():
    home = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(home, "kite", "desktop.json")


def default_name(index):
    return "Desktop %d" % (index + 1)


def normalise(raw):
    """The stored list made safe: strings (trimmed, 40 characters at most)
    or None, between 1 and MAX_DESKTOPS entries."""
    out = []
    if isinstance(raw, list):
        for item in raw[:MAX_DESKTOPS]:
            if isinstance(item, str) and item.strip():
                out.append(item.strip()[:40])
            else:
                out.append(None)
    return out or [None]


def names(entries):
    return [entry or default_name(i) for i, entry in enumerate(entries)]


def entry_for(index, name):
    """What a rename stores: None when the name is empty or the default."""
    name = (name or "").strip()[:40]
    return None if not name or name == default_name(index) else name


def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def load(path=None):
    """The desktops desktop.json lists; None when it names none."""
    data = read_json(path or config_path())
    if "desktops" not in data:
        return None
    return normalise(data["desktops"])


def save(entries, path=None):
    """Merge into desktop.json: whole file, renamed into place."""
    path = path or config_path()
    data = read_json(path)
    data["desktops"] = list(entries)
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".desktop-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
            f.write("\n")
        os.replace(tmp, path)
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def desktop_of(geometry, output_width, current):
    """Which desktop a window is on, from its geometry (relative to the
    desktop on screen): the one that holds its centre."""
    if output_width <= 0:
        return current
    centre = geometry.get("x", 0) + geometry.get("width", 0) / 2.0
    return current + int(centre // output_width)


def close_plan(where, closing):
    """Where each window goes when desktop CLOSING closes: {view: new index}
    for the windows that move. Its own windows go to the desktop on its left
    (the right one, which becomes the first, for the first desktop); every
    desktop after it moves one place left."""
    plan = {}
    for view, index in where.items():
        if index == closing:
            plan[view] = max(closing - 1, 0)
        elif index > closing:
            plan[view] = index - 1
    return plan


def follow_plan(entries, plan):
    """The names after the compositor changed the row of desktops: PLAN has,
    for each desktop now, the number it had before, or None for a new one."""
    out = [entries[old] if isinstance(old, int) and 0 <= old < len(entries) else None for old in plan]
    return out[:MAX_DESKTOPS] or [None]


def named(entries):
    """ENTRIES up to the last one with a name: what is worth keeping."""
    out = list(entries or [])
    while out and out[-1] is None:
        out.pop()
    return out


def current_after_close(current, closing):
    if current < closing:
        return current
    return max(current - 1, 0)


def pick_here(windows, here):
    """The windows (objects with .key: (app_id, title)) on the desktop on
    screen, given HERE: the (app_id, title) pairs of its views, repeated
    once per view. Pairs not known to the compositor count as here."""
    left = {}
    for pair in here:
        left[pair] = left.get(pair, 0) + 1
    out = []
    for window, pair, known in windows:
        if not known:
            out.append(window)
        elif left.get(pair, 0) > 0:
            left[pair] -= 1
            out.append(window)
    return out


def place_windows(rows, placed, current):
    """Which desktop each of the taskbar's windows is on. ROWS: [(window,
    pair, known)] as for pick_here; PLACED: [(pair, desktop)] for the
    compositor's views (desktop -1: on every desktop). Windows that share a
    pair take that pair's desktops in turn, the one on screen first (as
    pick_here counts them); a window the compositor does not know, or one on
    every desktop, is on CURRENT. Returns [desktop] in ROWS' order."""
    pools = {}
    for pair, desktop in placed:
        pools.setdefault(pair, []).append(current if desktop < 0 else desktop)
    for pool in pools.values():
        pool.sort(key=lambda d: d != current)          # stable: the one on screen first
    out = []
    for _window, pair, known in rows:
        pool = pools.get(pair) if known else None
        out.append(pool.pop(0) if pool else current)
    return out


# ------------------------------------------------------------- the model --

class Desktops:
    def __init__(self, path=None):
        self.path = path or config_path()
        self.listeners = []
        self.event_listeners = []
        self.entries = load(self.path)
        self.dynamic = False               # the compositor keeps the row (kite-overview): asked at start
        self.shrink_source = 0
        self.busy = False                  # in the middle of a close

    # ---- listeners ----
    def connect(self, callback):
        self.listeners.append(callback)

    def disconnect(self, callback):
        if callback in self.listeners:
            self.listeners.remove(callback)

    def changed(self):
        for callback in list(self.listeners):
            try:
                callback()
            except Exception as e:             # one listener must not stop the rest
                print("kiteshell.desktops: %s" % e)

    def on_event(self, event):
        """Called with each compositor event (from the shell's watch)."""
        if event.get("event") == "wset-workspace-changed":
            self.changed()

    # ---- the compositor ----
    @staticmethod
    def outputs():
        try:
            outs = wf.call("window-rules/list-outputs")
        except wf.Error:
            return []
        return outs if isinstance(outs, list) else []

    @staticmethod
    def focused_output():
        try:
            return wf.call("window-rules/get-focused-output").get("info") or {}
        except wf.Error:
            return {}

    def current(self):
        return (self.focused_output().get("workspace") or {}).get("x", 0)

    def grid(self):
        return (self.focused_output().get("workspace") or {}).get("grid_width", 1)

    @property
    def count(self):
        return len(self.entries or [None])

    def names(self):
        return names(self.entries or [None])

    def placed_views(self):
        """[(view, desktop)] for every app window, from one list-views."""
        outs = {o.get("id"): o for o in self.outputs()}
        try:
            views = wf.call("window-rules/list-views")
        except wf.Error:
            return []
        out = []
        for v in views:
            if v.get("role") != "toplevel" or not v.get("mapped", True):
                continue
            o = outs.get(v.get("output-id")) or {}
            width = (o.get("geometry") or {}).get("width", 0)
            current = (o.get("workspace") or {}).get("x", 0)
            index = -1 if v.get("sticky") else desktop_of(v.get("geometry") or {}, width, current)
            out.append((v, index))
        return out

    def views_on(self, index):
        return [v for v, d in self.placed_views() if d in (index, -1)]

    # ---- the compositor's row of desktops (kite-overview) ----
    def ask(self, method, data=None):
        """One call to the plug-in; None when it cannot be had."""
        try:
            return wf.call(PLUGIN + method, data or {})
        except wf.Error as e:
            print("kiteshell.desktops: %s" % e)
            return None

    def adopt(self, answer):
        """What the plug-in says there is ("names", one per desktop)."""
        if isinstance(answer, dict) and isinstance(answer.get("names"), list):
            self.entries = normalise(answer["names"])
            return True
        return False

    def start_dynamic(self):
        """Hands the names over and takes the row as it is; True when the
        plug-in is there."""
        try:
            there = PLUGIN + "desktops" in wf.methods()
        except wf.Error:
            there = False
        self.dynamic = there and self.adopt(self.ask("desktops", {"names": named(load(self.path))}))
        return self.dynamic

    def on_plan(self, event):
        """{"event": "kite-overview/desktops", "map", "names"}: desktops came,
        went or moved."""
        before = named(self.entries)
        if isinstance(event.get("map"), list):
            self.entries = follow_plan(self.entries or [None], event["map"])
        self.adopt(event)
        if named(self.entries) != before:
            self.store()
        self.changed()

    # ---- start-up ----
    def sync_grid(self):
        """desktop.json says what the desktops are called and, without the
        plug-in, how many there are; the compositor follows. Without the key,
        the grid says. Read again before every change and when Task view
        opens, so a change made by another program (Settings, a second shell)
        is never overwritten with an old list."""
        if self.busy:
            return
        if self.dynamic:
            on_file = named(load(self.path))
            if on_file != named(self.entries):
                self.adopt(self.ask("desktops", {"names": on_file}))
            return
        entries = load(self.path)
        grid = self.grid()
        self.entries = entries if entries is not None else normalise([None] * max(1, grid))
        if grid != self.count:
            self.set_grid(self.count)

    reload = sync_grid

    @staticmethod
    def set_grid(count):
        try:
            subprocess.run(["kite-shell-config", "set", "core", "vwidth", str(count)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
        except (OSError, subprocess.SubprocessError) as e:
            print("kiteshell.desktops: %s" % e)

    def store(self):
        try:
            save((named(self.entries) or [None]) if self.dynamic else self.entries, self.path)
        except OSError as e:
            print("kiteshell.desktops: %s" % e)

    # ---- what the user does ----
    def switch(self, index, attempts=12):
        """To desktop INDEX on every screen (vswitch slides). Right after the
        grid has grown, the compositor may not know the new desktop yet: then
        it is tried again a few times, 40 ms apart."""
        index = max(0, min(index, self.count - 1))
        if self.dynamic:
            return self.ask("go", {"desktop": index}) is not None
        ok = True
        for o in self.outputs() or [{"id": None}]:
            data = {"x": index, "y": 0}
            if o.get("id") is not None:
                data["output-id"] = o["id"]
            try:
                wf.call("vswitch/set-workspace", data)
            except wf.Error:
                ok = False
        if not ok and attempts > 0:
            from gi.repository import GLib
            GLib.timeout_add(40, lambda: self.switch(index, attempts - 1) and False)
        return ok

    def step(self, delta):
        self.switch(self.current() + delta)

    def add(self, then_switch=False):
        """A new desktop: the empty one at the end is always there."""
        self.reload()
        if self.dynamic:
            index = self.count - 1
            if then_switch:
                self.switch(index)
            return index
        if self.count >= MAX_DESKTOPS:
            return None
        self.entries = (self.entries or [None]) + [None]
        self.store()
        self.set_grid(self.count)
        index = self.count - 1
        if then_switch:
            self.switch(index)
        self.changed()
        return index

    def rename(self, index, name):
        self.reload()
        if 0 <= index < self.count:
            self.entries = list(self.entries)
            self.entries[index] = entry_for(index, name)
            self.store()
            if self.dynamic:
                # a name keeps a desktop; without one an empty one goes
                self.adopt(self.ask("desktops", {"names": self.entries}))
            self.changed()

    def move_view(self, view, index, current=None, width=None):
        """Put VIEW (a list-views dict) on desktop INDEX, where it is on its
        own desktop (a maximised window stays maximised)."""
        if current is None or width is None:
            o = {x.get("id"): x for x in self.outputs()}.get(view.get("output-id")) or {}
            width = (o.get("geometry") or {}).get("width", 0)
            current = (o.get("workspace") or {}).get("x", 0)
        g = dict(view.get("geometry") or {})
        here = desktop_of(g, width, current)
        if here == index or not width:
            return False
        g["x"] = g.get("x", 0) + (index - here) * width
        try:
            wf.call("window-rules/configure-view", {"id": view["id"], "geometry": g})
            return True
        except wf.Error as e:
            print("kiteshell.desktops: %s" % e)
            return False

    def close(self, index, done=None):
        """Close desktop INDEX: its windows go to its neighbour, the ones
        after it move one place left, then the grid shrinks."""
        self.reload()
        if self.dynamic:
            ok = self.can_close(index) and self.ask("desktops", {"close": index}) is not None
            if done:
                done()
            return ok
        if self.count <= 1 or not 0 <= index < self.count or self.busy:
            if done:
                done()
            return False
        self.busy = True
        before = self.current()
        placed = self.placed_views()
        plan = close_plan({v["id"]: d for v, d in placed if d >= 0}, index)
        for v, d in placed:
            if v["id"] in plan:
                self.move_view(v, plan[v["id"]])
        self.entries = list(self.entries)
        del self.entries[index]
        self.store()
        after = current_after_close(before, index)

        from gi.repository import GLib

        def finish():
            self.busy = False
            self.changed()
            if done:
                done()
            return False

        def shrink():
            self.shrink_source = 0
            self.set_grid(self.count)
            # Wayfire reads its settings again a moment later; Task view
            # opening in the middle of that loses scale's window labels.
            GLib.timeout_add(RELOAD_MS, finish)
            return False
        if after != before:
            self.switch(after)
            self.shrink_source = GLib.timeout_add(SWITCH_MS + 80, shrink)
        else:
            shrink()
        return True

    def can_close(self, index):
        """Not the last one there is, nor the empty one at the end."""
        return 0 <= index < self.count - (1 if self.dynamic else 0) and self.count > 1

    # ---- for the taskbar ----
    def windows_here(self, windows):
        """Of Libxfce4windowing's windows, the ones on the desktop on screen
        (matched to the compositor's views by app id and title). With one
        desktop, or without the compositor, all of them."""
        if self.count <= 1:
            return list(windows)
        placed = self.placed_views()
        if not placed:
            return list(windows)
        current = self.current()
        here = [(v.get("app-id") or "", v.get("title") or "") for v, d in placed if d in (current, -1)]
        known = {(v.get("app-id") or "", v.get("title") or "") for v, _d in placed}
        rows = []
        for w in windows:
            pair = (((w.get_class_ids() or [""])[0]) or "", w.get_name() or "")
            rows.append((w, pair, pair in known))
        return pick_here(rows, here)

    def where(self, windows):
        """(the desktop on screen, [the desktop of each of Libxfce4windowing's
        WINDOWS]), matched as windows_here does. With one desktop, or without
        the compositor, all are on the one on screen."""
        if self.count <= 1:
            return 0, [0] * len(windows)
        placed = self.placed_views()
        current = self.current()
        if not placed:
            return current, [current] * len(windows)
        known = {(v.get("app-id") or "", v.get("title") or "") for v, _d in placed}
        rows = []
        for w in windows:
            pair = (((w.get_class_ids() or [""])[0]) or "", w.get_name() or "")
            rows.append((w, pair, pair in known))
        pairs = [((v.get("app-id") or "", v.get("title") or ""), d) for v, d in placed]
        return current, place_windows(rows, pairs, current)

    def find_view(self, app_ids, title):
        """The compositor's view for a taskbar window (the most recently used
        one when several share app id and title)."""
        ids = set(app_ids or [])
        try:
            views = wf.order_views(wf.call("window-rules/list-views"))
        except wf.Error:
            return None
        for v in views:
            if v.get("app-id") in ids and (v.get("title") or "") == (title or ""):
                return v
        return None

    def targets(self, app_ids, title):
        """[(index, name)] for a window's "Move to" menu: every other
        desktop, then "New desktop" (the empty one at the end; without the
        plug-in index == count, while there is room)."""
        self.reload()
        view = self.find_view(app_ids, title)
        mine = None
        if view is not None:
            for v, d in self.placed_views():
                if v["id"] == view["id"]:
                    mine = d
        out = [(i, n) for i, n in enumerate(self.names()) if i != mine]
        if self.dynamic:
            last = self.count - 1
            if out and out[-1][0] == last and self.entries[last] is None and not self.views_on(last):
                out[-1] = (last, "New desktop")
        elif self.count < MAX_DESKTOPS:
            out.append((self.count, "New desktop"))
        return out

    def move_window(self, app_ids, title, index):
        view = self.find_view(app_ids, title)
        if view is None:
            return False
        if index >= self.count:
            if self.add() is None:
                return False
            from gi.repository import GLib
            # the grid grows when Wayfire has read its new settings
            GLib.timeout_add(120, lambda: (self.move_view(view, index), self.changed()) and False)
            return True
        ok = self.move_view(view, index)
        self.changed()
        return ok


_model = None


def get():
    global _model
    if _model is None:
        _model = Desktops()
    return _model
