"""Whoever asks for the lock looks after kite-lock itself (kiteshell/locking.py), and kite-powerd after what is left of it."""
import os
import sys
import types

import pytest

gi = pytest.importorskip("gi")
from gi.repository import GLib  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SHELL = os.path.abspath(os.path.join(HERE, "..", "..", "packages", "kite-shell", "usr", "lib", "kite", "shell"))
sys.path.insert(0, SHELL)

from kiteshell import locking, powerd  # noqa: E402
from kitelock import covered  # noqa: E402


def run(tmp_path, monkeypatch, script, noted=False, at_once=False):
    """kite-lock is SCRIPT -> (DONE's word, what each start saw, whether it was said that the screen is open)."""
    program, starts, said, heard = tmp_path / "kite-lock", tmp_path / "starts", [], []
    program.write_text('#!/bin/sh\necho "at_once=$KITE_LOCK_AT_ONCE" >> "%s"\nn=$(wc -l < "%s")\n%s\n' % (starts, starts, script))
    program.chmod(0o755)
    monkeypatch.delenv("KITE_LOCK_AT_ONCE", raising=False)
    monkeypatch.setattr(locking, "say_open", lambda: said.append(1))
    monkeypatch.setattr(covered, "noted", lambda: noted)
    loop = GLib.MainLoop()
    GLib.timeout_add(8000, loop.quit)
    assert locking.start(lambda ok: (heard.append(ok), loop.quit()), at_once, str(program))
    loop.run()
    return heard, starts.read_text().split(), bool(said)


def test_it_locks(tmp_path, monkeypatch):
    assert run(tmp_path, monkeypatch, "exit 0") == ([True], ["at_once="], False)
    os.unlink(tmp_path / "starts")
    assert run(tmp_path, monkeypatch, "exit 0", at_once=True) == ([True], ["at_once=1"], False)


def test_it_could_not_and_has_said_so_itself(tmp_path, monkeypatch):
    assert run(tmp_path, monkeypatch, "exit 1") == ([False], ["at_once="], False)


def test_killed_it_is_started_again(tmp_path, monkeypatch):
    """2026.12.26: `killall -9 kite-lock` in its first moment left the screen open without a word."""
    heard, starts, said = run(tmp_path, monkeypatch, "[ $n -ge 3 ] || kill -9 $$; exit 0", at_once=True)
    assert heard == [True] and starts == ["at_once=1"] * 3 and not said


def test_killed_each_time_it_is_said(tmp_path, monkeypatch):
    assert run(tmp_path, monkeypatch, "kill -9 $$") == ([False], ["at_once="] * locking.TIMES, True)


def test_but_not_when_the_compositor_has_locked(tmp_path, monkeypatch):
    assert run(tmp_path, monkeypatch, "kill -9 $$", noted=True)[2] is False


def test_no_program_at_all():
    assert locking.start(command="/nowhere/kite-lock") is None


def test_the_shell_locks_that_way():
    for name in ("start.py", "quick.py", "power.py"):
        with open(os.path.join(SHELL, "kiteshell", name), encoding="utf-8") as f:
            text = f.read()
        assert '== ["kite-lock"]:' in text and "locking.start(" in text, name
        assert 'spawn_async(["kite-lock"]' not in text, name


def test_before_sleep_there_is_no_fade_also_without_a_delay(monkeypatch):
    """Without logind's delay nobody waits for it, all the more must the lock screen be there at once."""
    asked = []
    daemon = types.SimpleNamespace(sleep_gen=0, delay_fd=-1, asleep_open=False,
                                   spawn_lock=lambda done, at_once=False: asked.append((done, at_once)))
    powerd.Daemon.lock_before_sleep(daemon)
    assert asked[0][1] is True and daemon.asleep_open
    asked[0][0](True)
    assert not daemon.asleep_open


@pytest.mark.parametrize("left", [True, False])
def test_a_page_that_has_gone_with_its_watcher_is_brought_back(monkeypatch, left):
    """Also when kite-powerd itself was ended with them (it looks when it starts)."""
    started = []
    monkeypatch.setattr(covered, "left_locked", lambda: left)
    powerd.Daemon.look_after_lock(types.SimpleNamespace(spawn_lock=lambda: started.append(1)))
    assert bool(started) == left
    with open(os.path.join(SHELL, "kiteshell", "powerd.py"), encoding="utf-8") as f:
        assert f.read().count("self.look_after_lock()") == 2
