"""The Machines sign in the tray (kiteshell/machinestray.py): what counts as running, its words, that it is there
as long as Machines is installed, and that the status program runs only while the pop-up is open."""
import json
import os
import sys
import types

import pytest

KITE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "packages", "kite-shell", "usr", "lib", "kite"))
sys.path[:0] = [os.path.join(KITE, "shell"), os.path.join(KITE, "ui")]
gi = pytest.importorskip("gi")
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from kiteshell import machinestray as M  # noqa: E402

A, B = "a" * 64, "b" * 64
DATA = {"containers": {"running": 2, "paused": 1, "stopped": 3}, "vms": {"running": 1, "total": 4},
        "use": {"cpu": 12.34, "cpus": 8, "mem": 412 * 2 ** 20, "mem_total": 8 * 2 ** 30},
        "rows": [{"kind": "container", "id": A, "name": "web", "words": "Up 2 hours", "cpu": 3.94, "mem": 45 * 2 ** 20},
                 {"kind": "vm", "id": "win11", "name": "Windows 11", "words": "Running", "cpu": None, "mem": None}]}


@pytest.fixture
def run(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    program = tmp_path / "status"
    program.write_text("#!/bin/sh\necho $$ >> %s/started\nwhile :; do cat <<'E'\n%s\nE\nsleep 0.1; done\n" % (tmp_path, json.dumps(DATA)))
    program.chmod(0o755)
    monkeypatch.setattr(M, "STATUS", str(program))
    monkeypatch.setattr(M, "SETTLE_MS", 50)
    (tmp_path / "run").mkdir()
    return tmp_path / "run"


def until(ready, seconds=5.0):
    loop = GLib.MainLoop()
    end = GLib.get_monotonic_time() + seconds * 1e6

    def look():
        if ready() or GLib.get_monotonic_time() > end:
            loop.quit()
            return False
        return True
    GLib.timeout_add(20, look)
    loop.run()
    return ready()


def begins(run, name=A):
    os.makedirs(run / "crun" / name)


# -------------------------------------------------------------- what counts --
def test_what_counts_as_running(run):
    assert M.running() == (0, 0)
    begins(run)
    begins(run, B)
    begins(run, ".cache")
    begins(run, "buildah-buildah1234567")                   # a step of a build
    qemu = run / "libvirt" / "qemu" / "run"
    qemu.mkdir(parents=True)
    for name in ("win11.xml", "win11.pid", "driver.pid", "autostarted", "win11.xml.new"):
        (qemu / name).write_text("")
    assert M.running() == (2, 1)


def test_its_words():
    assert M.tip(None) is None and M.tip((0, 0)) == "Machines: nothing is running"
    assert M.tip((1, 0)) == "1 container running"
    assert M.tip((2, 1)) == "2 containers and 1 virtual machine running"
    assert M.row_use(DATA["rows"][0]) == "3.9 % · 45 MB" and M.row_use(DATA["rows"][1]) == ""
    assert [M.memory(n) for n in (0, 1536, 2 ** 20, 1.5 * 2 ** 30, 32 * 2 ** 30)] == ["0 B", "1.5 KB", "1 MB", "1.5 GB", "32 GB"]


def test_the_numbers_at_the_top():
    assert M.tiles(DATA, (2, 1)) == [("Containers", "2 running", "1 paused, 3 stopped"), ("Virtual machines", "1 running", "4 in all"),
                                     ("Processor", "12 %", "of 8 processors"), ("Memory", "412 MB", "of 8 GB")]
    assert [t[1] for t in M.tiles(None, (2, 0))] == ["2 running", "None running"]          # before the first line
    only_vm = dict(DATA, containers={"running": 0, "paused": 0, "stopped": 0}, use=None)
    assert [t[:2] for t in M.tiles(only_vm, (0, 1))] == [("Containers", "None running"), ("Virtual machines", "1 running")]
    assert [t[1] for t in M.tiles(dict(DATA, use=None), (2, 1))][2:] == ["–", "–"]          # not measured yet
    assert [t[1] for t in M.tiles({"containers": None, "vms": None, "rows": []}, (1, 1))] == ["–", "–"]


def test_what_a_click_on_a_row_opens():
    assert [M.command(r) for r in DATA["rows"]] == [["kite-machines", "containers"], ["kite-machines", "--console", "win11"]]


def test_lines_that_are_none():
    for line in (None, "", "junk", "[]", "5", "{}", '{"rows": 5}'):
        assert M.parse(line) is None
    assert M.parse(json.dumps(DATA)) == DATA


# ------------------------------------------------------------ it is watched --
def test_it_hears_of_what_begins_and_ends(run):
    heard = []
    watch = M.Watch(heard.append)
    assert heard == [(0, 0)] and len(watch.monitors) == 2
    begins(run)
    assert until(lambda: heard == [(0, 0), (1, 0)])
    (run / "libvirt" / "qemu" / "run" / "win11.xml").write_text("")
    assert until(lambda: heard[-1] == (1, 1))
    os.rmdir(run / "crun" / A)
    assert until(lambda: heard[-1] == (0, 1))


def test_a_folder_that_is_taken_away_is_watched_again(run):
    heard = []
    watch = M.Watch(heard.append)
    os.rmdir(run / "crun")
    assert until(lambda: os.path.isdir(run / "crun"))
    begins(run)
    assert until(lambda: heard == [(0, 0), (1, 0)]), watch.monitors


def test_without_the_extra_nothing_is_made_or_watched(run, monkeypatch):
    program = M.STATUS
    monkeypatch.setattr(M, "STATUS", "/nonexistent")
    heard = []
    watch = M.Watch(heard.append)
    assert not watch.monitors and os.listdir(run) == [] and heard == []
    begins(run)
    monkeypatch.setattr(M, "STATUS", program)               # App Centre installs it: the list of apps changes
    watch.look()
    assert heard == [(1, 0)]
    monkeypatch.setattr(M, "REMOVED_MS", 50)                # and takes it away: dpkg says so before the files are gone
    watch.on_apps()
    monkeypatch.setattr(M, "STATUS", "/nonexistent")
    assert until(lambda: not watch.monitors)
    assert heard == [(1, 0), None] and not watch.monitors


# ------------------------------------------------------- the sign and pop-up --
@pytest.fixture
def sign(run):
    if not Gtk.init_check([])[0]:
        pytest.skip("no display")
    tray = types.SimpleNamespace(icon_size=16, app=None, laid=0)
    tray.relayout = lambda: setattr(tray, "laid", tray.laid + 1)
    return M.Sign(tray)


def test_the_sign_stays_while_machines_is_installed(sign, run, monkeypatch):
    """Owner, 2026-12-29: "make it always visible when machine installed"."""
    assert sign.on and sign.widget.get_visible() and sign.widget.get_tooltip_text() == "Machines: nothing is running"
    begins(run)
    assert until(lambda: sign.widget.get_tooltip_text() == "1 container running")
    os.rmdir(run / "crun" / A)
    assert until(lambda: sign.count == (0, 0)) and sign.on and sign.widget.get_visible()
    program = M.STATUS
    monkeypatch.setattr(M, "STATUS", "/nonexistent")        # App Centre takes Machines away
    sign.watch.look()
    assert not sign.on and not sign.widget.get_visible()
    monkeypatch.setattr(M, "STATUS", program)
    sign.watch.look()
    assert sign.on and sign.widget.get_visible()


def test_the_sign_is_red_while_something_runs(sign):
    """Owner, 2026-12-30. The colour is the privacy signs', in both themes."""
    red = lambda: sign.widget.get_style_context().has_class("machines-running")     # noqa: E731
    for count, is_red in (((0, 0), False), ((1, 0), True), ((0, 0), False), ((0, 2), True), (None, False)):
        sign.set_count(count)
        assert red() == is_red, count
    css = os.path.join(KITE, "..", "..", "share", "kite", "shell")
    for name in ("shell.css", "shell-dark.css"):
        with open(os.path.join(css, name), encoding="utf-8") as f:
            assert "window.kite-panel button.machines-running image" in f.read(), name


def test_the_pop_up_with_nothing_running(sign):
    card = M.card(sign)
    kept = card.build()
    empty = {"containers": {"running": 0, "paused": 0, "stopped": 0}, "vms": {"running": 0, "total": 0}, "use": None, "rows": []}
    for data in (None, empty):
        card.data = data
        card.fill()
        assert words(kept).count("None running") == 2 and "Running now" not in words(kept) and M.OPEN in words(kept)


def words(widget):
    out = [widget.get_text()] if isinstance(widget, Gtk.Label) and widget.get_visible() else []
    if isinstance(widget, Gtk.Container) and widget.get_visible():
        widget.forall(lambda child: out.extend(words(child)))
    return [w for w in out if w]


def test_the_pop_up_asks_only_while_it_is_open(sign, run):
    card = M.card(sign)
    kept = card.build()
    assert "Running now" not in words(kept)
    card.shown()
    assert until(lambda: "Windows 11" in words(kept))
    said = words(kept)
    assert "2 running" in said and "3.9 % · 45 MB" in said and "Running now" in said
    with open(run.parent / "started") as f:
        pid = f.read().split()
    assert len(pid) == 1 and os.path.exists("/proc/" + pid[0])
    card.hidden()
    assert until(lambda: not os.path.exists("/proc/" + pid[0]))
    assert card.feed.process is None


def test_the_graphs_points():
    assert M.curve([], 100, 50) == [] and M.curve([1], 100, 50) == []
    points = M.curve([0, 10, 20], 118, 100, least=20)
    assert [p[0] for p in points] == [114, 116, 118]                       # the newest at the right edge
    assert points[0][1] == 99 and 32 < points[2][1] < 33                   # up to 70 % of the height, as in Overview
    assert M.curve([1, 1], 118, 100, least=20)[0][1] > 95                  # an idle container is no mountain
    assert M.curve([0, 0], 118, 100)[0][1] == 99


def test_the_graphs_are_kept_for_a_minute(sign, monkeypatch):
    card = M.card(sign)
    kept = card.build()
    monkeypatch.setattr(card, "feed", types.SimpleNamespace(start=lambda: None, stop=lambda: None))
    for _ in range(70):
        card.take(DATA)
    card.take(dict(DATA, use=None))                                        # not measured: no point
    cpu, mem = card.tiles[2:]
    assert len(cpu.values) == M.POINTS and cpu.values[-1] == 12.34 and mem.values[-1] == 412 * 2 ** 20
    assert not card.tiles[0].values and not card.tiles[1].values
    window = Gtk.OffscreenWindow()
    window.add(kept)
    window.show_all()
    until(lambda: window.get_pixbuf() is not None)
    now = [1000.0]
    monkeypatch.setattr(M.time, "monotonic", lambda: now[0])
    card.hidden()
    now[0] += 30
    card.shown()
    assert len(cpu.values) == M.POINTS
    card.hidden()
    now[0] += 61
    card.shown()
    assert not cpu.values and not mem.values
    window.destroy()


def test_as_many_rows_as_there_is_room_for(sign):
    card = M.card(sign)
    kept = card.build()
    rows = [dict(DATA["rows"][0], name="box%d" % i) for i in range(5)]
    card.room = 2000
    card.take(dict(DATA, rows=rows))
    full = card.box.get_preferred_height()[1]
    assert [r.get_visible() for r in card.rows.get_children()] == [True] * 5 and not card.more.get_visible()
    card.room = full + M.EDGES - 1
    card.take(dict(DATA, rows=rows))
    seen = sum(r.get_visible() for r in card.rows.get_children())
    assert 1 <= seen < 5 and "and %d more" % (5 - seen) in words(kept)
    card.room = 10
    card.take(dict(DATA, rows=rows))
    assert sum(r.get_visible() for r in card.rows.get_children()) == 1 and "and 4 more" in words(kept)


def test_it_closes_behind_the_lock_screen(sign, monkeypatch):
    from kiteshell import drives
    card, closed = M.card(sign), []
    kept = card.build()
    monkeypatch.setattr(card, "close", lambda: closed.append(1))
    monkeypatch.setattr(drives, "locked", lambda: True)
    card.take(DATA)
    assert closed == [1] and "Windows 11" not in words(kept)


def test_many_rows_and_then_fewer(sign):
    card = M.card(sign)
    kept = card.build()
    card.room = 2000
    row = DATA["rows"][0]
    card.take(dict(DATA, rows=[dict(row, name="box%d" % i) for i in range(9)]))
    assert len(card.rows.get_children()) == M.SHOWN and "and 3 more" in words(kept)
    card.take(dict(DATA, rows=[row]))
    assert len(card.rows.get_children()) == 1 and not [w for w in words(kept) if "more" in w]
    card.take(dict(DATA, rows=[]))
    assert not card.rows.get_children() and "Running now" not in words(kept)


def test_in_the_tablet_layout_it_is_a_pop_up_too(monkeypatch):
    """Owner, 2026-12-29: "on the tablet layout when click machine from systray, it open as popup only like in
    desktop mode". It was a shade over the whole screen, as Quick settings is there."""
    from kiteshell import popup, screens

    class Asked(Exception):
        pass

    def opens_as_shade(never):
        class Card(popup.Popup):
            never_shade = never
            window = None

            def make_window(self):
                self.window = object()

            def use_drop(self, on):
                pass

            def use_shade(self, on):
                raise Asked(on)
        with pytest.raises(Asked) as said:
            Card(None).open()
        return said.value.args[0]

    monkeypatch.setattr(popup, "shade_active", lambda: True)
    monkeypatch.setattr(screens, "main_monitor", lambda: None)
    assert opens_as_shade(False) is True and opens_as_shade(True) is False
    assert popup.Popup.never_shade is False
    with open(M.__file__, encoding="utf-8") as f:
        assert "        never_shade = True " in f.read()
