"""Several desktops (kiteshell/desktops.py): names, desktop.json, where a
window is, what closing a desktop does, the taskbar's filter. The compositor
is a fake; no screen needed."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.abspath(os.path.join(HERE, "..", "..", "packages", "kite-shell"))
sys.path.insert(0, os.path.join(PKG, "usr", "lib", "kite", "shell"))

from kiteshell import desktops  # noqa: E402

W = 1366


# ---- names and the file ----

def test_default_names_renumber():
    assert desktops.names([None, "Work", None]) == ["Desktop 1", "Work", "Desktop 3"]
    assert desktops.names([None, None]) == ["Desktop 1", "Desktop 2"]


def test_normalise():
    assert desktops.normalise(None) == [None]
    assert desktops.normalise([]) == [None]
    assert desktops.normalise(["  Work ", "", 3, None]) == ["Work", None, None, None]
    assert len(desktops.normalise([None] * 20)) == desktops.MAX_DESKTOPS
    assert desktops.normalise(["x" * 80]) == ["x" * 40]


def test_entry_for_rename():
    assert desktops.entry_for(1, "Desktop 2") is None
    assert desktops.entry_for(1, "  ") is None
    assert desktops.entry_for(1, " Mail ") == "Mail"


def test_save_merges_and_load(tmp_path):
    path = tmp_path / "kite" / "desktop.json"
    path.parent.mkdir()
    path.write_text(json.dumps({"wallpaper": "/a.jpg", "icons": {"size": "small"}}))
    assert desktops.load(str(path)) is None
    desktops.save([None, "Work"], str(path))
    data = json.loads(path.read_text())
    assert data == {"wallpaper": "/a.jpg", "icons": {"size": "small"}, "desktops": [None, "Work"]}
    assert desktops.load(str(path)) == [None, "Work"]
    assert [p.name for p in path.parent.iterdir()] == ["desktop.json"]     # no temporary left


def test_load_broken_file(tmp_path):
    path = tmp_path / "desktop.json"
    path.write_text("{not json")
    assert desktops.load(str(path)) is None
    path.write_text(json.dumps({"desktops": "nonsense"}))
    assert desktops.load(str(path)) == [None]


# ---- where windows are ----

def test_desktop_of():
    g = {"x": 100, "y": 0, "width": 800, "height": 600}
    assert desktops.desktop_of(g, W, 0) == 0
    assert desktops.desktop_of(dict(g, x=100 + W), W, 0) == 1
    assert desktops.desktop_of(dict(g, x=100 - 2 * W), W, 2) == 0
    # mostly off the left edge of desktop 1: its centre decides
    assert desktops.desktop_of(dict(g, x=W - 300), W, 0) == 1
    assert desktops.desktop_of(g, 0, 3) == 3


def test_close_plan_middle():
    where = {1: 0, 2: 1, 3: 2, 4: 3, 5: 1}
    assert desktops.close_plan(where, 1) == {2: 0, 5: 0, 3: 1, 4: 2}


def test_close_plan_first_and_last():
    assert desktops.close_plan({1: 0, 2: 1, 3: 2}, 0) == {1: 0, 2: 0, 3: 1}
    assert desktops.close_plan({1: 0, 2: 1, 3: 2}, 2) == {3: 1}


def test_current_after_close():
    assert desktops.current_after_close(0, 2) == 0
    assert desktops.current_after_close(2, 2) == 1
    assert desktops.current_after_close(3, 1) == 2
    assert desktops.current_after_close(0, 0) == 0


def test_match_title_or_app_id():
    v = {"title": "Home — Files", "app-id": "kite-files"}
    assert desktops.match(v, "FIL")
    assert desktops.match(v, "kite-f")
    assert not desktops.match(v, "calc")


def test_pick_here_counts_duplicates():
    rows = [("a1", ("t", "x"), True), ("a2", ("t", "x"), True), ("b", ("u", "y"), True),
            ("c", ("new", "z"), False)]
    assert desktops.pick_here(rows, [("t", "x")]) == ["a1", "c"]
    assert desktops.pick_here(rows, [("t", "x"), ("t", "x"), ("u", "y")]) == ["a1", "a2", "b", "c"]


# ---- the model, with a fake compositor ----

class FakeWf:
    """window-rules and vswitch, one output, desktops in a row."""

    def __init__(self, grid=3, current=0):
        self.grid, self.current = grid, current
        self.views = {}
        self.calls = []

    def add(self, vid, desktop, app="app", title="t", x=100, width=600):
        self.views[vid] = {"id": vid, "role": "toplevel", "mapped": True, "app-id": app,
                           "title": title, "output-id": 1, "sticky": False,
                           "last-focus-timestamp": vid,
                           "abs": desktop * W + x, "width": width}

    def where(self, vid):
        v = self.views[vid]
        return int((v["abs"] + v["width"] / 2) // W)

    def output(self):
        return {"id": 1, "geometry": {"x": 0, "y": 0, "width": W, "height": 768},
                "workspace": {"x": self.current, "y": 0, "grid_width": self.grid, "grid_height": 1}}

    def call(self, method, data=None, timeout=2.0):
        self.calls.append((method, data))
        if method == "window-rules/list-outputs":
            return [self.output()]
        if method == "window-rules/get-focused-output":
            return {"info": self.output(), "result": "ok"}
        if method == "window-rules/list-views":
            out = []
            for v in self.views.values():
                d = dict(v)
                d["geometry"] = {"x": v["abs"] - self.current * W, "y": 40,
                                 "width": v["width"], "height": 400}
                out.append(d)
            return out
        if method == "window-rules/configure-view":
            self.views[data["id"]]["abs"] = data["geometry"]["x"] + self.current * W
            return {"result": "ok"}
        if method == "vswitch/set-workspace":
            if not 0 <= data["x"] < self.grid:
                raise desktops.wf.Error("out of the grid")
            self.current = data["x"]
            return {"result": "ok"}
        raise desktops.wf.Error("unknown " + method)


def model(tmp_path, monkeypatch, fake, entries):
    monkeypatch.setattr(desktops.wf, "call", fake.call)
    grids = []

    def set_grid(n):
        grids.append(n)
        fake.grid = n
        fake.current = min(fake.current, n - 1)
    path = tmp_path / "desktop.json"
    if entries is not None:
        path.write_text(json.dumps({"desktops": entries}))
    m = desktops.Desktops(str(path))
    monkeypatch.setattr(m, "set_grid", set_grid)
    m.grids = grids
    return m


class Loop:
    """GLib.timeout_add run at once (the model's one-shot waits)."""
    @staticmethod
    def timeout_add(_ms, fn, *args):
        fn(*args)
        return 0


def test_sync_grid_follows_the_file(tmp_path, monkeypatch):
    fake = FakeWf(grid=1)
    m = model(tmp_path, monkeypatch, fake, [None, "Work", None])
    m.sync_grid()
    assert m.grids == [3]


def test_sync_grid_without_key_takes_the_grid(tmp_path, monkeypatch):
    fake = FakeWf(grid=2)
    m = model(tmp_path, monkeypatch, fake, None)
    m.sync_grid()
    assert m.entries == [None, None] and m.grids == []


def test_add_and_switch(tmp_path, monkeypatch):
    fake = FakeWf(grid=2)
    m = model(tmp_path, monkeypatch, fake, [None, None])
    heard = []
    m.connect(lambda: heard.append(1))
    assert m.add(then_switch=True) == 2
    assert m.grids == [3] and fake.current == 2 and heard
    assert json.loads((tmp_path / "desktop.json").read_text())["desktops"] == [None, None, None]


def test_add_stops_at_the_maximum(tmp_path, monkeypatch):
    fake = FakeWf(grid=desktops.MAX_DESKTOPS)
    m = model(tmp_path, monkeypatch, fake, [None] * desktops.MAX_DESKTOPS)
    assert m.add() is None


def test_close_moves_windows_and_shrinks(tmp_path, monkeypatch):
    import gi.repository.GLib as GLib
    monkeypatch.setattr(GLib, "timeout_add", Loop.timeout_add)
    fake = FakeWf(grid=4, current=1)
    for vid, d in ((1, 0), (2, 1), (3, 1), (4, 2), (5, 3)):
        fake.add(vid, d)
    m = model(tmp_path, monkeypatch, fake, [None, "Mail", "Work", None])
    done = []
    assert m.close(1, done=lambda: done.append(1))
    assert {vid: fake.where(vid) for vid in fake.views} == {1: 0, 2: 0, 3: 0, 4: 1, 5: 2}
    assert m.entries == [None, "Work", None]
    assert m.grids == [3] and fake.current == 0 and done == [1]
    assert not m.busy


def test_close_the_last_desktop_is_refused(tmp_path, monkeypatch):
    fake = FakeWf(grid=1)
    m = model(tmp_path, monkeypatch, fake, [None])
    done = []
    assert not m.close(0, done=lambda: done.append(1))
    assert done == [1] and m.grids == []


def test_rename(tmp_path, monkeypatch):
    fake = FakeWf(grid=2)
    m = model(tmp_path, monkeypatch, fake, [None, None])
    m.rename(1, "Mail")
    m.rename(0, "Desktop 1")
    assert m.names() == ["Desktop 1", "Mail"] and m.entries == [None, "Mail"]


class XfwWindow:
    def __init__(self, app, title):
        self.app, self.title = app, title

    def get_class_ids(self):
        return [self.app]

    def get_name(self):
        return self.title


def test_windows_here(tmp_path, monkeypatch):
    fake = FakeWf(grid=2, current=1)
    fake.add(1, 0, app="kite-text", title="Untitled")
    fake.add(2, 1, app="kite-calc", title="Calculator")
    m = model(tmp_path, monkeypatch, fake, [None, None])
    a, b, c = XfwWindow("kite-text", "Untitled"), XfwWindow("kite-calc", "Calculator"), XfwWindow("x", "new")
    assert m.windows_here([a, b, c]) == [b, c]


def test_place_windows_pairs_in_turn():
    rows = [("a1", ("t", "x"), True), ("a2", ("t", "x"), True), ("b", ("u", "y"), True), ("c", ("v", "z"), False)]
    # two views of t/x: one on desktop 2, one on the desktop on screen (1); u/y on every desktop
    placed = [(("t", "x"), 2), (("t", "x"), 1), (("u", "y"), -1)]
    assert desktops.place_windows(rows, placed, 1) == [1, 2, 1, 1]


def test_where(tmp_path, monkeypatch):
    fake = FakeWf(grid=2, current=1)
    fake.add(1, 0, app="kite-text", title="Untitled")
    fake.add(2, 1, app="kite-calc", title="Calculator")
    m = model(tmp_path, monkeypatch, fake, [None, None])
    a, b, c = XfwWindow("kite-text", "Untitled"), XfwWindow("kite-calc", "Calculator"), XfwWindow("x", "new")
    assert m.where([a, b, c]) == (1, [0, 1, 1])


def test_where_one_desktop_asks_nothing(tmp_path, monkeypatch):
    fake = FakeWf(grid=1)
    m = model(tmp_path, monkeypatch, fake, [None])
    assert m.where([XfwWindow("kite-text", "Untitled")]) == (0, [0])
    assert fake.calls == []


def test_windows_here_one_desktop_is_everything(tmp_path, monkeypatch):
    fake = FakeWf(grid=1)
    m = model(tmp_path, monkeypatch, fake, [None])
    a = XfwWindow("kite-text", "Untitled")
    assert m.windows_here([a]) == [a]
    assert fake.calls == []                  # nothing asked of the compositor


def test_targets_and_move_window(tmp_path, monkeypatch):
    fake = FakeWf(grid=3)
    fake.add(7, 0, app="kite-calc", title="Calculator")
    m = model(tmp_path, monkeypatch, fake, [None, "Work", None])
    assert m.targets(["kite-calc"], "Calculator") == [(1, "Work"), (2, "Desktop 3"), (3, "New desktop")]
    assert m.move_window(["kite-calc"], "Calculator", 2)
    assert fake.where(7) == 2 and fake.current == 0


def test_switch_retries_until_the_grid_grows(tmp_path, monkeypatch):
    import gi.repository.GLib as GLib
    fake = FakeWf(grid=2)
    m = model(tmp_path, monkeypatch, fake, [None, None, None])
    later = []
    monkeypatch.setattr(GLib, "timeout_add", lambda ms, fn: later.append(fn) or 1)
    assert not m.switch(2)
    fake.grid = 3
    later.pop()()
    assert fake.current == 2


def test_changes_reread_the_file_first(tmp_path, monkeypatch):
    # another program (or a second shell) added a desktop and named one
    fake = FakeWf(grid=2)
    m = model(tmp_path, monkeypatch, fake, [None, None])
    m.sync_grid()
    (tmp_path / "desktop.json").write_text(json.dumps({"desktops": [None, "Mail", None]}))
    assert m.add() == 3
    assert json.loads((tmp_path / "desktop.json").read_text())["desktops"] == [None, "Mail", None, None]
    assert m.grids[-1] == 4
