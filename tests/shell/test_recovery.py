"""Always a way out of a stuck desktop (docs/notes/recovery-audit.md, tier 1):
the shell's guard, kite-desktop-restart, the Ctrl+Alt+Delete screen
(kite-safety), the lock screen's watcher, the idle watcher's guard and Task
Manager's "Restart the desktop". Nothing here touches the running session:
fake shells, a fake /proc, fake buses; no real notification is sent."""
import importlib.machinery
import importlib.util
import os
import signal
import socket
import subprocess
import sys
import threading
import time

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PKG = os.path.join(ROOT, "packages", "kite-shell")
SHELL = os.path.join(PKG, "usr", "lib", "kite", "shell")
BIN = os.path.join(PKG, "usr", "bin")
GUARD = os.path.join(SHELL, "kite-shell-guard")
sys.path.insert(0, SHELL)
sys.path.insert(0, HERE)

from test_existing_tasks import groups, load as load_tasks, mk, world  # noqa: E402,F401


def load_script(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def script(tmp_path, name, body):
    path = tmp_path / name
    path.write_text("#!/bin/sh\n" + body)
    path.chmod(0o755)
    return str(path)


def lines(path):
    return path.read_text().splitlines() if path.exists() else []


# ------------------------------------------------------- kite-shell-guard --
def guard_env(tmp_path, shell, **extra):
    """The guard's world, faked: no logind session, notifications and the
    "keeps stopping" card go to log files, a back-off of one second."""
    notify = script(tmp_path, "notify", 'echo "$1" >> "%s"\n' % (tmp_path / "notices"))
    # "--locked": asked before each card (logged); locked while tmp/locked exists
    safety = script(tmp_path, "safety", 'case $1 in --locked) echo asked >> "%s"; [ -e "%s" ]; exit ;; esac\n'
                    'echo "$*" >> "%s"\n' % (tmp_path / "asked", tmp_path / "locked", tmp_path / "cards"))
    env = dict(os.environ, KITE_SHELL_BIN=shell, XDG_CACHE_HOME=str(tmp_path / "cache"),
               XDG_RUNTIME_DIR=str(tmp_path), WAYLAND_DISPLAY="", XDG_SESSION_ID="",
               KITE_GUARD_NOTIFY=notify, KITE_SAFETY_BIN=safety, KITE_GUARD_BACKOFF="1")
    env.update(extra)
    return env


def counting_shell(tmp_path, steps):
    """A fake shell that does STEPS[n] on its n-th start (sh lines)."""
    counter = tmp_path / "runs"
    body = 'n=$(cat "%s" 2>/dev/null || echo 0); n=$((n + 1)); echo $n > "%s"\ncase $n in\n' % (counter, counter)
    for i, step in enumerate(steps, 1):
        body += "  %d) %s ;;\n" % (i, step)
    body += "esac\nexit 0\n"
    return script(tmp_path, "kite-shell", body), counter


def ending(tmp_path):
    return 'mkdir -p "%s/kite"; : > "%s/kite/shell-ending"; exit 0' % (tmp_path, tmp_path)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell")
def test_guard_starts_the_shell_after_any_end_until_signed_out(tmp_path):
    shell, counter = counting_shell(tmp_path, [
        "kill -SEGV $$",                        # a crash
        "exit 0",                               # a clean exit (a `kill` made it quit) is no longer for good
        "kill -TERM $$",                        # killed: started again (now in the back-off: 4th start in a minute)
        ending(tmp_path)])                      # signing out marks the end first
    result = subprocess.run(["sh", GUARD], env=guard_env(tmp_path, shell), capture_output=True, text=True,
                            timeout=60)
    assert result.returncode == 0
    assert counter.read_text().strip() == "4"
    crashes = lines(tmp_path / "cache" / "kite" / "shell-crash.log")
    assert any("signal 11" in c for c in crashes) and any("status 0" in c for c in crashes)
    assert any("signal 15" in c for c in crashes) and any("keeps ending" in c for c in crashes)
    # told after the first two crashes; in the back-off the card says it instead
    assert lines(tmp_path / "notices") == ["The desktop stopped and was started again"] * 2
    assert lines(tmp_path / "cards") == ["--stopped 1"]
    assert not (tmp_path / "kite" / "shell-ending").exists()        # the mark is used up


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell")
def test_guard_does_an_asked_for_restart_at_once_and_quietly(tmp_path):
    mark = 'mkdir -p "%s/kite"; : > "%s/kite/shell-restart"; kill -KILL $$' % (tmp_path, tmp_path)
    shell, counter = counting_shell(tmp_path, [mark, mark, mark, mark, ending(tmp_path)])
    start = time.monotonic()
    result = subprocess.run(["sh", GUARD], env=guard_env(tmp_path, shell, KITE_GUARD_BACKOFF="30"),
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0 and counter.read_text().strip() == "5"
    assert time.monotonic() - start < 20                      # never in the back-off
    assert lines(tmp_path / "cache" / "kite" / "shell-crash.log") == []
    assert lines(tmp_path / "notices") == [] and lines(tmp_path / "cards") == []


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell")
def test_guard_leaves_another_running_shell_and_old_marks(tmp_path):
    shell, counter = counting_shell(tmp_path, ["exit 3"])        # "already running"
    assert subprocess.run(["sh", GUARD], env=guard_env(tmp_path, shell), timeout=30).returncode == 0
    assert counter.read_text().strip() == "1"
    # an ending mark from long ago (another session) does not stop a restart
    old = 'mkdir -p "%s/kite"; : > "%s/kite/shell-ending"; touch -d "10 minutes ago" "%s/kite/shell-ending"; exit 1' \
        % (tmp_path, tmp_path, tmp_path)
    (tmp_path / "runs").unlink()
    shell, counter = counting_shell(tmp_path, [old, ending(tmp_path)])
    assert subprocess.run(["sh", GUARD], env=guard_env(tmp_path, shell), timeout=30).returncode == 0
    assert counter.read_text().strip() == "2"


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell")
def test_guard_try_now_signal_never_ends_the_shell(tmp_path):
    alive = tmp_path / "alive"
    shell = script(tmp_path, "kite-shell", 'echo $$ > "%s"\nwhile :; do sleep 0.1; done\n' % alive)
    guard = subprocess.Popen(["sh", GUARD], env=guard_env(tmp_path, shell))
    try:
        for _ in range(50):
            if alive.exists() and alive.read_text().strip():
                break
            time.sleep(0.1)
        pid = int(alive.read_text())
        guard.send_signal(signal.SIGUSR1)
        time.sleep(0.5)
        os.kill(pid, 0)                                       # the shell still runs
        assert guard.poll() is None
        assert alive.read_text().strip() == str(pid)          # not started again either
    finally:
        guard.send_signal(signal.SIGTERM)
        assert guard.wait(timeout=10) == 0


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell")
def test_guard_shows_no_card_over_the_lock_screen(tmp_path):
    """While locked the "keeps stopping" card would take the keyboard from
    the password box: not shown, asked again at the next try."""
    (tmp_path / "locked").touch()
    shell, counter = counting_shell(tmp_path, ["exit 1"] * 5 + [ending(tmp_path)])
    result = subprocess.run(["sh", GUARD], env=guard_env(tmp_path, shell), capture_output=True, text=True,
                            timeout=60)
    assert result.returncode == 0 and counter.read_text().strip() == "6"
    assert lines(tmp_path / "cards") == []
    assert len(lines(tmp_path / "asked")) == 3             # each try in the back-off asks again
    # unlocked: the card comes (once per run of crashes)
    for name in ("runs", "asked", "locked"):
        (tmp_path / name).unlink()
    shell, counter = counting_shell(tmp_path, ["exit 1"] * 5 + [ending(tmp_path)])
    assert subprocess.run(["sh", GUARD], env=guard_env(tmp_path, shell), timeout=60).returncode == 0
    assert lines(tmp_path / "cards") == ["--stopped 1"] and lines(tmp_path / "asked") == ["asked"]


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell")
def test_guard_ignores_and_drops_a_stale_restart_mark(tmp_path):
    """A shell-restart mark from long ago must not make the next real crash
    silent and uncounted."""
    stale = ('mkdir -p "%s/kite"; : > "%s/kite/shell-restart"; touch -d "10 minutes ago" "%s/kite/shell-restart";'
             ' kill -SEGV $$' % (tmp_path, tmp_path, tmp_path))
    shell, counter = counting_shell(tmp_path, [stale, ending(tmp_path)])
    assert subprocess.run(["sh", GUARD], env=guard_env(tmp_path, shell), timeout=30).returncode == 0
    assert counter.read_text().strip() == "2"
    assert any("signal 11" in c for c in lines(tmp_path / "cache" / "kite" / "shell-crash.log"))
    assert lines(tmp_path / "notices") == ["The desktop stopped and was started again"]
    assert not (tmp_path / "kite" / "shell-restart").exists()


class FakeCompositor:
    """A Wayland socket file and its lock file, as libwayland leaves them; the
    lock held (a live compositor) or not (one that crashed)."""

    def __init__(self, runtime, name="wayland-t"):
        import fcntl
        self.fcntl = fcntl
        self.name = name
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.bind(os.path.join(str(runtime), name))
        self.lock_fd = os.open(os.path.join(str(runtime), name + ".lock"), os.O_RDWR | os.O_CREAT, 0o600)

    def hold(self):
        self.fcntl.flock(self.lock_fd, self.fcntl.LOCK_EX)

    def crash(self):
        self.fcntl.flock(self.lock_fd, self.fcntl.LOCK_UN)   # the socket file stays behind

    def close(self):
        os.close(self.lock_fd)
        self.sock.close()


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell")
def test_guards_see_a_crashed_compositor_by_its_lock_file(tmp_path):
    comp = FakeCompositor(tmp_path)
    try:
        comp.hold()
        shell, counter = counting_shell(tmp_path, ["kill -SEGV $$", ending(tmp_path)])
        env = guard_env(tmp_path, shell, WAYLAND_DISPLAY=comp.name)
        assert subprocess.run(["sh", GUARD], env=env, timeout=30).returncode == 0
        assert counter.read_text().strip() == "2"                 # alive: started again
        comp.crash()
        (tmp_path / "runs").unlink()
        assert subprocess.run(["sh", GUARD], env=env, timeout=30).returncode == 0
        assert counter.read_text().strip() == "1"                 # its socket is left, but it is gone
        idle, idle_runs = counting_shell(tmp_path, ["kill -SEGV $$"])
        idle_env = dict(env, KITE_POWERD_CHILD=idle)
        powerd = [sys.executable, os.path.join(SHELL, "kite-powerd")]
        (tmp_path / "runs").unlink()
        assert subprocess.run(powerd, env=idle_env, timeout=30).returncode == 0
        assert idle_runs.read_text().strip() == "1"
        comp.hold()
        (tmp_path / "runs").unlink()
        assert subprocess.run(powerd, env=idle_env, timeout=30).returncode == 0
        assert idle_runs.read_text().strip() == "2"               # alive: the crash is followed by a start
    finally:
        comp.close()


# ------------------------------------------------- kite-powerd's own guard --
POWERD = os.path.join(SHELL, "kite-powerd")


def powerd_env(tmp_path, child, **extra):
    env = dict(os.environ, KITE_POWERD_CHILD=child, XDG_CACHE_HOME=str(tmp_path / "cache"),
               XDG_RUNTIME_DIR=str(tmp_path), WAYLAND_DISPLAY="", KITE_GUARD_BACKOFF="1")
    env.update(extra)
    return env


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX")
def test_powerd_guard_restarts_a_crashed_daemon_but_not_a_stopped_one(tmp_path):
    child, counter = counting_shell(tmp_path, ["kill -SEGV $$", "kill -KILL $$", "kill -TERM $$"])
    assert subprocess.run([sys.executable, POWERD], env=powerd_env(tmp_path, child), timeout=60).returncode == 0
    assert counter.read_text().strip() == "3"           # two crashes; SIGTERM is on purpose
    crashes = lines(tmp_path / "cache" / "kite" / "shell-crash.log")
    assert len(crashes) == 2 and "signal 11" in crashes[0] and "signal 9" in crashes[1]


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX")
def test_powerd_guard_gives_up_on_a_daemon_that_cannot_run(tmp_path):
    child, counter = counting_shell(tmp_path, ["exit 1"] * 9)
    env = powerd_env(tmp_path, child, KITE_POWERD_GIVE_UP="3")
    assert subprocess.run([sys.executable, POWERD], env=env, timeout=60).returncode == 1
    assert counter.read_text().strip() == "3"
    assert "left stopped" in lines(tmp_path / "cache" / "kite" / "shell-crash.log")[-1]
    # the compositor gone (status 0) or another daemon running (3): one start
    for status in ("0", "3"):
        (tmp_path / "runs").unlink()
        child, counter = counting_shell(tmp_path, ["exit " + status])
        assert subprocess.run([sys.executable, POWERD], env=powerd_env(tmp_path, child), timeout=30).returncode == 0
        assert counter.read_text().strip() == "1"


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX")
def test_powerd_guard_gives_up_and_puts_a_dimmed_screen_back(tmp_path):
    panel = tmp_path / "panel"
    panel.mkdir()
    (panel / "brightness").write_text("300\n")
    (tmp_path / "kite-idle-dim").write_text("%s 800 300\n" % panel)
    child, counter = counting_shell(tmp_path, ["exit 1"] * 9)
    env = powerd_env(tmp_path, child, KITE_POWERD_GIVE_UP="2", KITE_POWERD_PAUSE="0.1")
    assert subprocess.run([sys.executable, POWERD], env=env, timeout=60).returncode == 1
    assert (panel / "brightness").read_text().strip() == "800" and not (tmp_path / "kite-idle-dim").exists()


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX")
def test_powerd_guard_looks_again_before_a_restart(tmp_path):
    """Signing out: the daemon ends (status 1) while the compositor still holds
    its lock; by the end of the pause it has gone, so nothing starts again."""
    comp = FakeCompositor(tmp_path)
    try:
        comp.hold()
        child, counter = counting_shell(tmp_path, ['rm -f "%s"; exit 1' % os.path.join(str(tmp_path), comp.name)] * 3)
        env = powerd_env(tmp_path, child, WAYLAND_DISPLAY=comp.name, KITE_POWERD_PAUSE="0.3")
        assert subprocess.run([sys.executable, POWERD], env=env, timeout=30).returncode == 0
        assert counter.read_text().strip() == "1"
    finally:
        comp.close()


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX")
def test_powerd_guard_never_restarts_into_another_compositor(tmp_path):
    """The session ended and a new one came up on the same socket name: a new
    socket (another inode), so the guard ends instead of starting a daemon."""
    comp = FakeCompositor(tmp_path)
    try:
        comp.hold()
        sock = os.path.join(str(tmp_path), comp.name)
        renew = ('rm -f "%s"; %s -c "import socket; s = socket.socket(socket.AF_UNIX); s.bind(\'%s\')"; exit 1'
                 % (sock, sys.executable, sock))
        child, counter = counting_shell(tmp_path, [renew] * 3)
        env = powerd_env(tmp_path, child, WAYLAND_DISPLAY=comp.name, KITE_POWERD_PAUSE="0.1")
        assert subprocess.run([sys.executable, POWERD], env=env, timeout=30).returncode == 0
        assert counter.read_text().strip() == "1"
    finally:
        comp.close()


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX")
def test_powerd_guard_waits_for_a_compositor_that_does_not_answer(tmp_path):
    """Status 4 (no answer) is waited for, not counted as a crash: three of
    them with a give-up limit of two still end in a running daemon."""
    child, counter = counting_shell(tmp_path, ["exit 4", "exit 4", "exit 4", "exit 0"])
    env = powerd_env(tmp_path, child, KITE_POWERD_GIVE_UP="2", KITE_POWERD_PAUSE="0.1")
    assert subprocess.run([sys.executable, POWERD], env=env, timeout=60).returncode == 0
    assert counter.read_text().strip() == "4"
    assert "did not answer" in lines(tmp_path / "cache" / "kite" / "shell-crash.log")[-1]


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX")
def test_powerd_guard_giving_up_drops_the_kept_holds(tmp_path):
    (tmp_path / "kite").mkdir()
    (tmp_path / "kite" / "powerd-holds.json").write_text("{}")
    child, _counter = counting_shell(tmp_path, ["exit 1"] * 5)
    env = powerd_env(tmp_path, child, KITE_POWERD_GIVE_UP="2", KITE_POWERD_PAUSE="0.1")
    assert subprocess.run([sys.executable, POWERD], env=env, timeout=60).returncode == 1
    assert not (tmp_path / "kite" / "powerd-holds.json").exists()


def test_powerd_backoff_as_the_old_guard():
    guard = load_script("kite_powerd_guard", POWERD)
    b = guard.Backoff(first_wait=10, give_up=8)
    assert [b.wait_before_start(t) for t in (0, 1, 2)] == [0, 0, 0]
    assert b.wait_before_start(3) == 10                 # the fourth start within a minute waits
    assert b.wait_before_start(13) == 20 and b.wait_before_start(33) == 40     # each wait twice the last
    assert b.wait_before_start(150) == 0                # a quiet minute: at once again
    assert guard.Backoff().wait_before_start(500) == 0
    b = guard.Backoff(give_up=3)
    assert b.ended(128 + 15, 0, 1) == "stop" and b.ended(0, 0, 1) == "stop" and b.ended(3, 0, 1) == "stop"
    assert [b.ended(1, 0, 1) for _ in range(3)] == ["again", "again", "give-up"]
    b = guard.Backoff(give_up=3)
    assert b.ended(139, 0, 5) == "again" and b.ended(139, 0, 500) == "again" and b.short == 0
    b = guard.Backoff(give_up=8, crashes_an_hour=4)              # long runs, but a crash every stretch
    assert [b.ended(139, t, t + 300) for t in (0, 600, 1200, 1800)] == ["again", "again", "again", "give-up"]
    b = guard.Backoff(give_up=8, crashes_an_hour=4)
    assert [b.ended(139, t, t + 300) for t in (0, 4000, 8000, 12000)] == ["again"] * 4
    b = guard.Backoff(first_wait=10, give_up=2)                 # a compositor that does not answer
    assert [b.ended(4, 0, 1) for _ in range(6)] == ["wait"] * 6 and b.short == 0
    assert b.not_answering_wait() == 60
    b.waits = 1
    assert b.not_answering_wait() == 10


def test_settings_asks_the_power_daemon_to_reload(tmp_path, monkeypatch):
    """New times from Settings: kite-powerd is asked to read idle.conf again
    (it also watches the file); nothing is started while it answers."""
    from kitesettings import util
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-t")
    asked, spawned = [], []
    monkeypatch.setattr(util, "power_daemon_call", lambda m: asked.append(m) or True)
    monkeypatch.setattr(util.subprocess, "run", lambda argv, **kw: spawned.append(argv))
    assert util.restart_idle() is True
    assert asked == ["Reload"] and spawned == []


def test_settings_starts_the_power_daemon_in_a_session_from_before_it(tmp_path, monkeypatch):
    """A session that began before kite-powerd still runs the old swayidle:
    Settings ends it and starts kite-powerd as a part of the desktop, through
    kite-run-app --desktop, never waiting on its output."""
    from kitesettings import util
    helper = script(tmp_path, "kite-powerd", "exit 0\n")
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-t")
    monkeypatch.setenv("KITE_POWERD", helper)
    monkeypatch.setenv("KITE_RUN_APP", os.path.join(SHELL, "kite-run-app"))
    monkeypatch.setattr(util, "power_daemon_call", lambda m: False)
    ran, spawned = [], []
    monkeypatch.setattr(util, "run", lambda argv, **_k: ran.append(argv) or (0, ""))

    def fake_run(argv, **kw):
        spawned.append((argv, kw))
        return subprocess.CompletedProcess(argv, 0)
    monkeypatch.setattr(util.subprocess, "run", fake_run)
    assert util.restart_idle() is True
    assert ran == [["pkill", "-u", str(os.getuid()), "-x", "swayidle"]]
    argv, kw = spawned[0]
    assert argv == ["setsid", "-f", os.path.join(SHELL, "kite-run-app"), "--desktop", "--id", "kite-powerd",
                    "--", helper]
    assert kw["stdout"] is subprocess.DEVNULL and kw["stderr"] is subprocess.DEVNULL


def test_autostart_starts_the_power_daemon():
    autostart = load_script("kite_autostart_recovery", os.path.join(SHELL, "kite-autostart"))
    powerd = autostart.PARTS[1]
    assert powerd[0] == (autostart.POWERD, [autostart.POWERD])
    assert powerd[1][1] == ["/usr/bin/python3", autostart.POWERD]
    assert os.access(POWERD, os.X_OK)
    assert not os.path.exists(os.path.join(SHELL, "kite-idle")) and not os.path.exists(os.path.join(SHELL,
                                                                                                    "kite-idle-guard"))


# ---------------------------------------------------- kite-desktop-restart --
# SigCgt of the guard as it is now (traps TERM, INT, HUP and USR1) and of one
# from before the update (no USR1 trap): bits 1, 2, 15 (+ 10), counted from 1.
NEW_GUARD_SIGS = "%016x" % sum(1 << (n - 1) for n in (1, 2, 10, 15))
OLD_GUARD_SIGS = "%016x" % sum(1 << (n - 1) for n in (1, 2, 15))


def mkproc(proc, pid, comm, ppid, uid, argv, session="3", wayland="wayland-1", start=None, sigcgt=None):
    d = os.path.join(proc, str(pid))
    os.makedirs(d)
    with open(d + "/stat", "w") as f:
        f.write("%d (%s) S %d 0 0 0 0 0 0 0 0 0 0 0 0 0 20 0 1 0 %d 0 0" % (pid, comm, ppid, start or 1000 + pid))
    with open(d + "/status", "w") as f:
        f.write("Name:\t%s\nUid:\t%d\t%d\t%d\t%d\n" % (comm, uid, uid, uid, uid))
        if sigcgt:
            f.write("SigCgt:\t%s\n" % sigcgt)
    with open(d + "/cmdline", "w") as f:
        f.write("\0".join(argv) + "\0")
    with open(d + "/sessionid", "w") as f:
        f.write(session)
    with open(d + "/environ", "w") as f:
        f.write("HOME=/home/k\0WAYLAND_DISPLAY=%s\0" % wayland)


GUARD_ARGV = ["/bin/sh", "/usr/lib/kite/shell/kite-shell-guard"]
SHELL_ARGV = ["/usr/bin/python3", "/usr/lib/kite/shell/kite-shell"]
ME = {"uid": 1000, "session": "3", "wayland": "wayland-1"}


@pytest.fixture
def kdr(tmp_path, monkeypatch):
    proc = str(tmp_path / "proc")
    os.makedirs(proc)
    monkeypatch.setenv("KITE_PROC", proc)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    module = load_script("kite_desktop_restart_test", os.path.join(BIN, "kite-desktop-restart"))
    module.proc_dir = proc
    return module


class FakeBus:
    def __init__(self, owner=(None, None), answers=False, goes=False):
        self.own, self.answers, self.goes = owner, answers, goes
        self.asked = 0

    def owner(self):
        return self.own

    def ask_restart(self):
        self.asked += 1
        return self.answers

    def wait_gone(self, unique, seconds=5.0):
        return self.goes


def test_restart_finds_only_this_sessions_shell(kdr):
    p = kdr.proc_dir
    mkproc(p, 10, "sh", 1, 1000, GUARD_ARGV, session="2")                  # another session of mine
    mkproc(p, 11, "kite-shell", 10, 1000, SHELL_ARGV, session="2")
    mkproc(p, 20, "sh", 1, 1001, GUARD_ARGV)                               # someone else's
    mkproc(p, 21, "kite-shell", 20, 1001, SHELL_ARGV)
    mkproc(p, 30, "sh", 1, 1000, GUARD_ARGV, wayland="wayland-9")          # another display
    mkproc(p, 31, "kite-shell", 30, 1000, SHELL_ARGV, wayland="wayland-9")
    assert kdr.find(mine=ME) == (None, None)
    mkproc(p, 40, "sh", 1, 1000, GUARD_ARGV)
    mkproc(p, 41, "kite-shell", 40, 1000, SHELL_ARGV)
    mkproc(p, 42, "kite-tasks", 41, 1000, ["/usr/bin/python3", "/usr/bin/kite-tasks"])
    guard, shell = kdr.find(mine=ME)
    assert guard["pid"] == 40 and shell["pid"] == 41


def test_restart_asks_first_and_kills_only_a_stuck_shell(kdr, monkeypatch, tmp_path):
    p = kdr.proc_dir
    mkproc(p, 40, "sh", 1, 1000, GUARD_ARGV)
    mkproc(p, 41, "kite-shell", 40, 1000, SHELL_ARGV)
    killed = []
    monkeypatch.setattr(os, "kill", lambda pid, sig: killed.append((pid, sig)))
    # it answers and lets go of its name: a clean restart, nothing killed
    bus = FakeBus(owner=(":1.5", 41), answers=True, goes=True)
    assert kdr.restart(bus=bus, mine=ME) == 0 and bus.asked == 1 and killed == []
    # it answers but never quits, or does not answer at all: SIGKILL, marked as asked for
    for bus in (FakeBus(owner=(":1.5", 41), answers=True, goes=False), FakeBus(owner=(":1.5", 41))):
        killed.clear()
        assert kdr.restart(bus=bus, mine=ME) == 0
        assert killed == [(41, signal.SIGKILL)]
        assert (tmp_path / "run" / "kite" / "shell-restart").exists()
    # the number now belongs to another process (a different start time): never hit
    killed.clear()
    procs = kdr.processes()
    os.unlink(os.path.join(p, "41", "stat"))
    with open(os.path.join(p, "41", "stat"), "w") as f:
        f.write("41 (kite-shell) S 40 0 0 0 0 0 0 0 0 0 0 0 0 0 20 0 1 0 99999 0 0")
    assert kdr.restart(bus=FakeBus(owner=(":1.5", 41)), procs=procs, mine=ME) == 1
    assert killed == []


def test_restart_without_a_shell_wakes_or_starts_the_guard(kdr, monkeypatch):
    p = kdr.proc_dir
    mkproc(p, 40, "sh", 1, 1000, GUARD_ARGV, sigcgt=NEW_GUARD_SIGS)       # waiting out its back-off
    mkproc(p, 39, "sh", 40, 1000, GUARD_ARGV, start=1)                    # its notice subshell (looks alike)
    sent = []
    monkeypatch.setattr(os, "kill", lambda pid, sig: sent.append((pid, sig)))
    started = []
    monkeypatch.setattr(kdr, "start_guard", lambda: started.append(1) or True)
    assert kdr.restart(bus=FakeBus(), mine=ME) == 0
    assert sent == [(40, signal.SIGUSR1)] and started == []
    # no guard either (an older session lost it): a new one is started
    os.system("rm -rf '%s'/40 '%s'/39" % (p, p))
    assert kdr.restart(bus=FakeBus(), mine=ME) == 0 and started == [1]


def test_restart_never_sends_sigusr1_to_an_older_guard(kdr, monkeypatch):
    """A guard from before the update (files installed without signing out)
    has no USR1 trap: SIGUSR1 would end it and leave no shell, no guard. It
    is ended with SIGTERM, which it catches, and a new guard starts."""
    p = kdr.proc_dir
    mkproc(p, 40, "sh", 1, 1000, GUARD_ARGV, sigcgt=OLD_GUARD_SIGS)
    sent, started = [], []
    monkeypatch.setattr(os, "kill", lambda pid, sig: sent.append((pid, sig)))
    monkeypatch.setattr(kdr, "start_guard", lambda: started.append(1) or True)
    assert kdr.catches(kdr.read_proc(40), signal.SIGTERM) and not kdr.catches(kdr.read_proc(40), signal.SIGUSR1)
    assert kdr.restart(bus=FakeBus(), mine=ME) == 0
    assert sent == [(40, signal.SIGTERM)] and started == [1]
    # nothing known about its signals (no SigCgt line): nothing sent at all
    os.system("rm -rf '%s'/40" % p)
    mkproc(p, 40, "sh", 1, 1000, GUARD_ARGV)
    sent[:] = []
    assert kdr.restart(bus=FakeBus(), mine=ME) == 0 and sent == [] and started == [1, 1]


def test_restart_reads_the_real_signal_masks():
    """SigCgt as the kernel writes it: a sh with a USR1 trap has bit 10."""
    module = load_script("kite_desktop_restart_live", os.path.join(BIN, "kite-desktop-restart"))
    module.PROC = "/proc"
    trapping = subprocess.Popen(["sh", "-c", "trap : USR1 TERM; while :; do sleep 0.1; done"])
    plain = subprocess.Popen(["sh", "-c", "trap : TERM; while :; do sleep 0.1; done"])
    try:
        time.sleep(0.3)
        assert module.catches({"pid": trapping.pid}, signal.SIGUSR1)
        assert not module.catches({"pid": plain.pid}, signal.SIGUSR1)
        assert module.catches({"pid": plain.pid}, signal.SIGTERM)
    finally:
        for child in (trapping, plain):
            child.kill()
            child.wait(timeout=5)


def test_a_guard_started_from_an_app_becomes_part_of_the_desktop(kdr, tmp_path):
    """From Settings or Task Manager (score 200, their app scope) the guard
    goes back to the desktop's score and out of the app's scope."""
    kdr.RUN_APP = os.path.join(SHELL, "kite-run-app")
    cmd = kdr.guard_command()
    assert cmd == [kdr.RUN_APP, "--desktop", "--id", "kite-shell-guard", "--", "/bin/sh", kdr.GUARD]
    # without kite-run-app: the score at least, in the guard's own process
    kdr.RUN_APP = str(tmp_path / "missing")
    cmd = kdr.guard_command()
    assert cmd[-1] == kdr.GUARD and "oom_score_adj" in cmd[2]
    if subprocess.run(["sh", "-c", "echo 200 > /proc/self/oom_score_adj; echo 0 > /proc/self/oom_score_adj"], stderr=subprocess.DEVNULL).returncode:
        pytest.skip("nobody may lower the out-of-memory killer's score here (a container without real root)")
    probe = script(tmp_path, "probe", 'cat /proc/self/oom_score_adj > "%s"\n' % (tmp_path / "score"))
    subprocess.run(["sh", "-c", 'echo 200 > /proc/self/oom_score_adj; exec "$@"', "sh"] + cmd[:-1] + [probe],
                   timeout=10, check=True)
    assert (tmp_path / "score").read_text().strip() == "0"


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell")
def test_restart_ends_a_stuck_shell_and_the_guard_brings_it_back(tmp_path):
    """The real guard and kite-desktop-restart, a fake shell that ignores
    SIGTERM, no session bus: only the two test processes are visible (a
    /proc of links to them), so nothing else can be hit."""
    if os.getuid() == 0:
        pytest.skip("run as root: kite-desktop-restart is the signed-in person's, never root's")
    runs = tmp_path / "runs"
    shell = script(tmp_path, "kite-shell", 'trap "" TERM\necho $$ >> "%s"\nwhile :; do sleep 0.1; done\n' % runs)
    env = guard_env(tmp_path, shell)
    guard = subprocess.Popen(["sh", GUARD], env=env)
    try:
        for _ in range(50):
            if lines(runs):
                break
            time.sleep(0.1)
        first = int(lines(runs)[0])
        proc = tmp_path / "proc"
        proc.mkdir()
        for pid in (guard.pid, first):
            os.symlink("/proc/%d" % pid, str(proc / str(pid)))
        r = subprocess.run([sys.executable, os.path.join(BIN, "kite-desktop-restart")], timeout=30,
                           env=dict(env, KITE_PROC=str(proc), DBUS_SESSION_BUS_ADDRESS="unix:path=/nonexistent"),
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        for _ in range(50):
            if len(lines(runs)) >= 2:
                break
            time.sleep(0.1)
        assert len(lines(runs)) == 2                              # started again
        with pytest.raises(OSError):
            os.kill(first, 0)                                     # the stuck one is gone
        assert lines(tmp_path / "cache" / "kite" / "shell-crash.log") == []   # asked for, not a crash
        assert lines(tmp_path / "notices") == []
    finally:
        guard.send_signal(signal.SIGTERM)
        for pid in lines(runs):                  # the fake shells ignore SIGTERM: end them for good
            try:
                os.kill(int(pid), signal.SIGKILL)
            except OSError:
                pass
        guard.wait(timeout=10)


def test_restart_is_never_run_as_root(kdr, monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    assert kdr.main([]) == 1
    assert kdr.main(["--nonsense"]) == 2


# ------------------------------------------------- the shell's own marks --
def test_shell_marks_its_end_and_reports_signals(tmp_path, monkeypatch):
    pytest.importorskip("gi")
    from kiteshell import app
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    assert app.mark_ending()
    assert (tmp_path / "kite" / "shell-ending").exists()

    class Fake:
        exit_status = 0
        quitted = False

        def quit(self):
            self.quitted = True
    fake = Fake()
    app.Shell.on_signal(fake, signal.SIGTERM)
    assert fake.quitted and fake.exit_status == 128 + 15          # the guard starts it again
    assert app.ALREADY == 3


def test_power_menu_sign_out_marks_the_end_first():
    with open(os.path.join(SHELL, "kiteshell", "power.py"), encoding="utf-8") as f:
        text = f.read()
    body = text[text.index("    def sign_out(self):"):text.index("    # ---- the card ----")]
    assert body.index("mark_ending()") < body.index("quick.sign_out()")


# ------------------------------------------------------------ kite-safety --
@pytest.fixture
def safety(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    return load_script("kite_safety_test", os.path.join(SHELL, "kite-safety"))


def test_safety_choices(safety):
    assert [r[2] for r in safety.rows()] == ["Task Manager", "Restart the desktop", "Lock", "Sign out"]
    assert [r[2] for r in safety.rows(stopped=True)][0] == "Try again now"
    assert safety.command_for("tasks") == ["kite-tasks"]
    assert safety.command_for("desktop") == safety.command_for("retry") == ["kite-desktop-restart"]
    assert safety.command_for("lock") == ["kite-lock"]                      # as Super+L
    for choice in ("reboot", "poweroff"):       # as the power menu: kiteshell/sessionend.py asks systemctl, and says why not
        program, script, action = safety.command_for(choice)
        assert (program, action) == ("python3", choice) and os.path.isfile(script)
    assert safety.command_for("signout") is None and safety.command_for("cancel") is None
    assert "20 seconds" in safety.heading(True, 20)[1]


def test_safety_power_row_follows_logind(safety):
    pytest.importorskip("gi")
    assert [c[2] for c in safety.power_choices({"CanReboot": "yes", "CanPowerOff": "yes"})] == ["Restart", "Shut down"]
    assert [c[2] for c in safety.power_choices({"CanReboot": "no", "CanPowerOff": "no"})] == ["Shut down"]


def test_safety_sign_out_marks_the_end_then_asks_logind(safety, monkeypatch, tmp_path):
    pytest.importorskip("gi")
    monkeypatch.setenv("XDG_SESSION_ID", "7")
    ran = []

    class Done:
        returncode = 0
    assert safety.sign_out(run=lambda cmd, **_k: ran.append(cmd) or Done())
    assert ran == [["loginctl", "terminate-session", "7"]]
    assert (tmp_path / "kite" / "shell-ending").exists()
    # nothing worked: the mark goes again, so a crash is still followed by a restart
    (tmp_path / "kite" / "shell-ending").unlink()
    monkeypatch.delenv("XDG_SESSION_ID")
    monkeypatch.setattr(safety, "compositor_pid", lambda: None)
    assert not safety.sign_out(run=lambda cmd, **_k: Done())
    assert not (tmp_path / "kite" / "shell-ending").exists()


def test_safety_is_one_copy_at_a_time(safety):
    first = safety.only_copy()
    assert first is not None and first >= 0
    assert safety.only_copy() is None                     # a second Ctrl+Alt+Delete does nothing
    os.close(first)
    again = safety.only_copy()
    assert again is not None
    os.close(again)


def test_safety_knows_the_screen_is_locked_without_the_bus(safety, tmp_path):
    lock = load_script("kite_lock_watch_lock", os.path.join(SHELL, "kite-lock"))
    assert lock.watch_lock_path() == safety.watch_lock_path() == str(tmp_path / "kite" / "lock-watch.lock")
    assert not safety.watcher_holds()                             # no watcher ever ran
    fd = lock.hold_watch_lock()
    try:
        assert fd is not None and lock.hold_watch_lock() is None  # one watcher at a time
        assert safety.watcher_holds()
        assert safety.screen_locked(running=lambda: False) is True
    finally:
        os.close(fd)                                              # the watcher ends: the lock goes with it
    assert not safety.watcher_holds()
    # the lock screen on the bus (or hung on it) counts; "not known" does not
    assert safety.screen_locked(holds=lambda: False, running=lambda: True) is True
    assert safety.screen_locked(holds=lambda: False, running=lambda: False) is False
    assert safety.screen_locked(holds=lambda: False, running=lambda: None) is False


def run_safety(tmp_path, *args, bus="unix:path=/nonexistent"):
    env = dict(os.environ, XDG_RUNTIME_DIR=str(tmp_path), DBUS_SESSION_BUS_ADDRESS=bus)
    env.pop("WAYLAND_DISPLAY", None)
    env.pop("DISPLAY", None)
    start = time.monotonic()
    r = subprocess.run([sys.executable, os.path.join(SHELL, "kite-safety")] + list(args), env=env,
                       capture_output=True, text=True, timeout=30)
    return r, time.monotonic() - start


def test_safety_never_comes_up_over_the_lock_screen(tmp_path):
    pytest.importorskip("gi")
    lock = load_script("kite_lock_watch_lock2", os.path.join(SHELL, "kite-lock"))
    r, _t = run_safety(tmp_path, "--locked")
    assert r.returncode == 1                                      # no watcher, no bus: not locked
    os.environ["XDG_RUNTIME_DIR"], saved = str(tmp_path), os.environ.get("XDG_RUNTIME_DIR")
    try:
        fd = lock.hold_watch_lock()
    finally:
        if saved is None:
            os.environ.pop("XDG_RUNTIME_DIR")
        else:
            os.environ["XDG_RUNTIME_DIR"] = saved
    try:
        assert run_safety(tmp_path, "--locked")[0].returncode == 0
        for args in ((), ("--stopped", "10")):                    # both ways: out at once, before any window
            r, took = run_safety(tmp_path, *args)
            assert r.returncode == 0 and "locked" in r.stderr and "no display" not in r.stderr, r.stderr
            assert took < 10
    finally:
        os.close(fd)


def test_safety_lock_question_has_a_time_limit(tmp_path):
    """A session bus that takes connections but never answers (stuck) makes
    the answer "not known" within the limit, so the card still opens."""
    pytest.importorskip("gi")
    path = str(tmp_path / "bus")
    stuck = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    stuck.bind(path)
    stuck.listen(4)                                               # never accepts, never answers
    try:
        r, took = run_safety(tmp_path, "--locked", bus="unix:path=" + path)
        assert r.returncode == 1 and took < 8, (r.returncode, took)
    finally:
        stuck.close()


def test_safety_closes_when_the_screen_gets_locked():
    with open(os.path.join(SHELL, "kite-safety"), encoding="utf-8") as f:
        text = f.read()
    assert 'LOCK_NAME = "org.kiteos.Lock"' in text
    assert "self.follow_lock()" in text and "Gio.bus_unwatch_name(self.lock_watch)" in text
    main = text[text.index("def main(args):"):]
    assert main.index("screen_locked()") < main.index("only_copy()") < main.index("Gtk.init_check")


def test_lock_watcher_holds_its_lock_for_its_life():
    with open(os.path.join(SHELL, "kite-lock"), encoding="utf-8") as f:
        text = f.read()
    main = text[text.index("def main(args):"):]
    assert main.index("hold_watch_lock()") < main.index("return watch(fd)")


def parse(path):
    """A Wayfire ini file as {section: {key: value}}."""
    out, section = {}, None
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("[") and line.endswith("]"):
                section = out.setdefault(line[1:-1], {})
            elif "=" in line and section is not None:
                k, v = line.split("=", 1)
                section[k.strip()] = v.strip()
    return out


def test_safety_key_and_files():
    data = os.path.join(PKG, "usr", "share", "kite", "shell")
    command = parse(os.path.join(data, "wayfire.ini"))["command"]
    assert command["binding_safety"] == "<ctrl> <alt> KEY_DELETE"
    assert command["command_safety"] == "/usr/lib/kite/shell/kite-safety"
    assert os.access(os.path.join(SHELL, "kite-safety"), os.X_OK)
    assert os.access(os.path.join(BIN, "kite-desktop-restart"), os.X_OK)
    assert os.path.isfile(os.path.join(data, "safety.css"))
    # no other built-in key takes Ctrl+Alt+Delete
    for name in os.listdir(data):
        if name.startswith("wayfire") and name.endswith(".ini"):
            for section in parse(os.path.join(data, name)).values():
                hits = [k for k, v in section.items() if v == "<ctrl> <alt> KEY_DELETE"]
                assert hits in ([], ["binding_safety"])


# ------------------------------------------------------------ the lock screen --
@pytest.fixture
def lock():
    return load_script("kite_lock_recovery", os.path.join(SHELL, "kite-lock"))


def test_lock_watcher_never_gives_up_and_counts_afresh(lock):
    restarts = 0
    waits = []
    for _ in range(12):                       # twelve quick deaths in a row: always started again
        step = lock.next_step(1, True, True, 2.0, restarts)
        assert step[0] == "again"
        _, wait, restarts = step
        waits.append(wait)
    assert waits[0] == 0.5 and max(waits) == 10.0 and waits == sorted(waits)
    # a minute of steady running: the count starts again (the old lifetime cap of 5 is gone)
    assert lock.next_step(1, True, True, 61.0, restarts) == ("again", 0.5, 1)
    assert lock.next_step(lock.TERMINATED, False, True, 0.1, 0)[0] == "again"
    # refused by the compositor (another lock holds the screen): slower, never unlocked
    step = lock.next_step(lock.REFUSED, False, True, 0.1, 20)
    assert step[0] == "again" and step[1] == lock.REFUSED_MAX
    assert lock.next_step(lock.UNLOCKED, True, True, 5, 3) == ("done", lock.UNLOCKED)
    assert not hasattr(lock, "RESTARTS")


def test_a_lock_screen_that_ends_before_it_has_locked_is_tried_again(lock):
    """2026.12.26: the screen stayed open when the first one had an accident in its first second."""
    waits, restarts = [], 0
    while True:
        step = lock.next_step(-9, False, False, 0.4, restarts)
        if step[0] == "done":
            break
        waits.append(step[1])
        restarts = step[2]
    assert step == ("done", lock.CANNOT)                    # and not for ever
    assert waits == list(lock.FIRST) and waits[0] <= 0.1
    for code in (lock.CANNOT, lock.REFUSED, lock.TERMINATED):   # it cannot be had, somebody has it, told to stop
        assert lock.next_step(code, False, False, 0.2, 0) == ("done", lock.CANNOT)


EARLY_SCREEN = r'''
import os, sys, time
notify = int(sys.argv[1])
state = os.environ["FAKE_DIR"]
runs = os.path.join(state, "runs")
said = open(runs).read() if os.path.exists(runs) else ""
how = os.environ["HOW"].split()[len(said.split())]
open(runs, "w").write(said + ("plain " if os.environ.get("KITE_LOCK_PLAIN") else "full "))
if how == "dies":
    os.kill(os.getpid(), 9)
if how == "hangs":
    time.sleep(60)
if how == "refused":
    sys.exit(4)
if how == "asked":
    os.write(notify, b"asked\n")
    os.kill(os.getpid(), 9)
if how == "deaf":
    os.write(notify, b"asked\n")
    time.sleep(60)
if how == "unseen":
    os.write(notify, b"asked\nheld\n")
    time.sleep(60)
if how in ("slow", "slowheld"):     # it stands still for a while and answers nobody; then it locks
    os.write(notify, b"asked\n" + b"held\n" * (how == "slowheld"))
    time.sleep(float(os.environ["STANDS"]))
if how == "held":                   # the compositor has locked; it ends before it is drawn
    os.write(notify, b"held\n")
    sys.exit(1)
os.write(notify, b"held\n")
os.write(notify, b"locked\n")
sys.exit(0)
'''


@pytest.mark.parametrize("how, runs, told", [
    ("dies locks", "full full", b"locked"),
    ("dies dies locks", "full full plain", b"locked"),                      # (the third without pictures)
    ("hangs locks", "full plain", b"locked"),                               # (after a hang the next one)
    ("deaf locks", "full plain", b"locked"),                                # asked for the lock, and hangs
    ("unseen locks", "full plain", b"locked"),                              # held, and nothing to see: ended
    ("unseen " * 6 + "locks", "full" + " plain" * 6, b"locked"),            # ... for ever
    ("dies dies dies dies dies", "full full plain plain plain", b"failed"),
    ("asked dies dies dies dies dies dies locks", "full full plain plain plain plain plain plain", b"locked"),  # nobody can know
    ("held dies dies dies dies dies dies locks", "full full plain plain plain plain plain plain", b"locked"),   # locked: for ever
    ("refused", "full", b"refused"),
])
def test_lock_watcher_before_the_screen_is_locked(lock, tmp_path, monkeypatch, how, runs, told):
    fake = tmp_path / "screen.py"
    fake.write_text(EARLY_SCREEN)
    monkeypatch.setenv("FAKE_DIR", str(tmp_path))
    monkeypatch.setenv("HOW", how)
    monkeypatch.setattr(lock, "BACKOFF", (0.05, 0.05))
    monkeypatch.setattr(lock, "FIRST", (0.01, 0.01, 0.01, 0.01))
    monkeypatch.setattr(lock, "FIRST_WAIT", (1.0, 1.0))
    monkeypatch.setattr(lock, "SEEN_WAIT", 1.0)
    monkeypatch.setattr(lock, "LOOK_WAIT", 0.2)
    monkeypatch.setattr(lock, "PONG_WAIT", 0.3)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    caller_read, caller_write = os.pipe()
    saved = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)}
    try:
        lock.watch(caller_write, screen_cmd=[sys.executable, str(fake)], hang_check=FakeKeys(), is_locked=lambda: None)
    finally:
        for s, handler in saved.items():
            signal.signal(s, handler)
    assert (tmp_path / "runs").read_text().split() == runs.split()
    assert os.read(caller_read, 64) == told + b"\n"
    os.close(caller_read)


@pytest.mark.parametrize("word, noted, said", [(b"failed", False, True), (b"failed", True, False), (b"refused", False, False),
                                               (b"stopped", False, False), (b"", False, True), (b"locked", True, False)])
def test_whoever_asked_hears_that_the_screen_is_open(lock, tmp_path, monkeypatch, word, noted, said):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    from kitelock import covered
    monkeypatch.setattr(covered, "noted", lambda: noted)
    monkeypatch.setattr(lock, "lock_state", lambda: None)
    heard = []
    from kiteshell import locking
    monkeypatch.setattr(covered, "screen_locked", lambda: None)
    monkeypatch.setattr(locking, "say_open", lambda: heard.append(1))
    monkeypatch.setattr(lock.time, "sleep", lambda _s: None)
    monkeypatch.setattr(lock.subprocess, "Popen", lambda argv, **_k: os.write(int(argv[-1]), word))
    assert lock.call() == (0 if word == b"locked" else 1)
    assert bool(heard) == said


def watch_with(lock, tmp_path, monkeypatch, how, keys=None, is_locked=lambda: None, **times):
    """The watcher over lock screens that do HOW, one after another -> (how each was started, what the caller hears)."""
    fake = tmp_path / "screen.py"
    fake.write_text(EARLY_SCREEN)
    monkeypatch.setenv("FAKE_DIR", str(tmp_path))
    monkeypatch.setenv("HOW", how)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    for name, value in dict(dict(BACKOFF=(0.05, 0.05), FIRST=(0.01,) * 4, FIRST_WAIT=(1.0, 1.0), SEEN_WAIT=1.0, LOOK_WAIT=0.2), **times).items():
        monkeypatch.setattr(lock, name, value)
    caller_read, caller_write = os.pipe()
    saved = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)}
    try:
        lock.watch(caller_write, screen_cmd=[sys.executable, str(fake)], hang_check=keys or FakeKeys(), is_locked=is_locked)
    finally:
        for s, handler in saved.items():
            signal.signal(s, handler)
    try:
        return (tmp_path / "runs").read_text().split(), os.read(caller_read, 64).strip()
    finally:
        os.close(caller_read)


def test_the_compositor_knows_what_a_dead_lock_screen_could_not_hear(lock, tmp_path, monkeypatch):
    """2026.12.26: five that died between the compositor's lock and their hearing of it left a covered screen without a page."""
    from kitelock import covered
    away = []
    monkeypatch.setattr(covered, "uncover", lambda: away.append(1))
    runs, told = watch_with(lock, tmp_path, monkeypatch, "asked " * 7 + "locks", is_locked=lambda: True)
    assert len(away) == 7                       # the desktop's picture that each may have left over the screen
    assert len(runs) == 8 and told == b"locked" and covered.noted()     # (kite-powerd looks after it from the first on)


@pytest.mark.parametrize("how, stands, locked", [("slow", 1.55, False), ("slowheld", 1.75, True)])
def test_a_lock_screen_that_is_only_slow_gets_there(lock, tmp_path, monkeypatch, how, stands, locked):
    """2026.12.26: each was ended after the same time: the screen stayed open, or shut the right password out for ever."""
    monkeypatch.setenv("STANDS", str(stands))
    monkeypatch.setattr(lock, "PONG_WAIT", 0.3)
    runs, told = watch_with(lock, tmp_path, monkeypatch, (how + " ") * 12 + "locks", is_locked=lambda: locked, SEEN_WAIT=9.0)
    assert told == b"locked" and 1 < len(runs) <= 12        # (the thirteenth would lock at once)


def test_five_slow_tries_end_before_the_caller_gives_up(lock):
    tries = [lock.LOOK_WAIT * lock.more_time(n) + lock.PONG_WAIT for n in range(len(lock.FIRST) + 1)]
    assert max(tries) > 45 and sum(tries) + sum(lock.FIRST) < lock.WAIT - 5
    assert [lock.more_time(n) for n in (8, 20, 1000)] == [9, 21, 1001]         # without an upper end


SLOW_SCREEN = r'''
import os, sys, time
notify, ping = int(sys.argv[1]), int(sys.argv[2])
os.write(notify, b"asked\nheld\n")
said = b""
while time.monotonic() < float(os.environ["UNTIL"]):
    os.set_blocking(ping, False)
    try:
        said += os.read(ping, 9)
    except BlockingIOError:
        time.sleep(0.02)
        continue
    os.write(notify, b"pong\n")
open(os.path.join(os.environ["FAKE_DIR"], "asked"), "ab").write(said)
os.write(notify, b"locked\n")
'''


def test_a_lock_screen_that_waits_for_the_compositor_is_not_ended(lock, tmp_path, monkeypatch):
    fake = tmp_path / "slow.py"
    fake.write_text(SLOW_SCREEN)
    monkeypatch.setenv("FAKE_DIR", str(tmp_path))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setenv("UNTIL", str(time.monotonic() + 1.5))
    for name, value in dict(LOOK_WAIT=0.3, PONG_WAIT=0.5, SEEN_WAIT=20.0).items():
        monkeypatch.setattr(lock, name, value)
    r, w = os.pipe()
    saved = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)}
    try:
        lock.watch(w, screen_cmd=[sys.executable, str(fake)], hang_check=FakeKeys(), is_locked=lambda: None)
    finally:
        for s, handler in saved.items():
            signal.signal(s, handler)
    assert os.read(r, 64) == b"locked\n" and (tmp_path / "asked").read_bytes() == b"."      # asked once, by nobody at the keyboard
    os.close(r)


def test_and_when_it_is_open_it_is_said(lock, tmp_path, monkeypatch):
    runs, told = watch_with(lock, tmp_path, monkeypatch, "asked " * 9, is_locked=lambda: False)
    assert len(runs) == 1 + len(lock.FIRST) and told == b"failed"


@pytest.mark.parametrize("how, limits", [
    ("unseen locks", dict(LOOK_WAIT=60.0)),             # held, nothing to see
    ("held locks", dict(BACKOFF=(60.0, 60.0))),         # between two lock screens
    ("hangs locks", dict(FIRST_WAIT=(60.0, 60.0))),     # not even locked
])
def test_ctrl_alt_delete_brings_the_next_one_in_every_state(lock, tmp_path, monkeypatch, how, limits):
    keys, done = FakeKeys(), threading.Event()
    monkeypatch.setattr(lock, "PONG_WAIT", 0.3)

    def presser():
        while not done.wait(0.4):
            keys.press()
    threading.Thread(target=presser, daemon=True).start()
    began = time.monotonic()
    try:
        runs, told = watch_with(lock, tmp_path, monkeypatch, how, keys, **limits)
    finally:
        done.set()
    assert len(runs) == 2 and told == b"locked" and time.monotonic() - began < 15


def test_the_hang_check_is_asked_for_again_while_the_compositor_has_no_time(lock, monkeypatch):
    now, answers = [100.0], ["busy", "busy", "there"]
    monkeypatch.setattr(lock.time, "monotonic", lambda: now[0])

    class Check:
        def __init__(self):
            self.how = answers.pop(0)
            self.busy = self.how == "busy"

        def start(self):
            return self if self.how == "there" else None
    monkeypatch.setattr(lock, "HangCheck", Check)
    keys = lock.Keys()
    waits = []
    while not keys.fds():
        keys.listen()
        if keys.left() is not None:
            waits.append(keys.left())
            now[0] += keys.left()
    assert waits == [2.0, 4.0]
    answers[:] = ["never"]
    keys = lock.Keys()
    keys.listen()
    assert keys.left() is None and not keys.fds()           # not this compositor: never again


def test_a_killed_watcher_is_followed_by_another(lock, tmp_path, monkeypatch):
    """2026.12.26: the screen stayed open without a word."""
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    monkeypatch.setattr(lock, "lock_state", lambda: None)
    words, started = [b"", b"", b"locked"], []

    def popen(argv, **_k):
        started.append(argv)
        os.write(int(argv[-1]), words.pop(0))
    monkeypatch.setattr(lock.subprocess, "Popen", popen)
    assert lock.call() == 0 and len(started) == 3


def test_refused_because_another_one_was_quicker(lock, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    there = []
    monkeypatch.setattr(lock, "lock_state", lambda: bool(there) or None)

    def popen(argv, **_k):
        there.append(1)
        os.write(int(argv[-1]), b"refused")
    monkeypatch.setattr(lock.subprocess, "Popen", popen)
    assert lock.call() == 0


def test_a_lock_screen_ends_with_its_watcher(tmp_path):
    """Else it could hang for ever with nobody to notice, and hold the place of the next one."""
    program = """
import importlib.machinery, importlib.util, os, subprocess, sys, time
if sys.argv[1] == "page":
    loader = importlib.machinery.SourceFileLoader("kl", sys.argv[2])
    lock = importlib.util.module_from_spec(importlib.util.spec_from_loader("kl", loader)); loader.exec_module(lock)
    print(os.getpid(), lock.die_with_the_watcher(int(sys.argv[3])), flush=True)
    time.sleep(60)
r, w = os.pipe()
subprocess.Popen([sys.executable, "-c", os.environ["PROGRAM"], "page", sys.argv[2], str(r)], pass_fds=[r])
time.sleep(60)
"""
    watcher = subprocess.Popen([sys.executable, "-c", program, "watcher", os.path.join(SHELL, "kite-lock")],
                               env=dict(os.environ, PROGRAM=program), stdout=subprocess.PIPE, text=True)
    pid, there = watcher.stdout.readline().split()
    assert there == "True"
    watcher.kill()
    watcher.wait()

    def gone():
        try:
            with open("/proc/%s/stat" % pid, encoding="ascii") as f:
                return f.read().rsplit(")", 1)[1].split()[0] == "Z"
        except OSError:
            return True
    end = time.monotonic() + 5
    while not gone() and time.monotonic() < end:
        time.sleep(0.02)
    assert gone()


def test_a_lock_screen_after_faults_comes_without_the_pictures(lock, monkeypatch):
    asked = []
    face, wallpaper = (lambda me: asked.append(me) or "face"), (lambda: asked.append("w") or "wallpaper")
    monkeypatch.delenv("KITE_LOCK_PLAIN", raising=False)
    assert lock.pictures("me", face, wallpaper) == (False, "face", "wallpaper")
    del asked[:]
    monkeypatch.setenv("KITE_LOCK_PLAIN", "1")
    assert lock.pictures("me", face, wallpaper) == (True, None, None) and not asked     # not even read
    with open(os.path.join(SHELL, "kite-lock"), encoding="utf-8") as f:
        text = f.read()
    assert "self.plain, self.face, self.picture = pictures(" in text
    assert text.index('tell(b"asked")') < text.index("self.lock.lock_lock()")


def test_lock_log_keeps_what_the_last_one_said(lock, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    path = tmp_path / "kite" / "lock.log"
    for word in ("one\n", "two\n"):
        with lock.log_file() as f:
            f.write(word)
    assert path.read_text() == "one\ntwo\n"
    path.write_text("x" * lock.LOG_MOST)
    with lock.log_file() as f:
        f.write("three\n")
    assert path.read_text() == "three\n"                     # not for ever


def test_two_watchers_at_the_same_moment(lock, tmp_path):
    """The one that stays has the lock that says so in the end, also when the other one was first."""
    path = str(tmp_path / "lock-watch.lock")
    first = lock.hold_watch_lock(path)
    assert first is not None and lock.hold_watch_lock(path) is None
    got = []
    t = threading.Thread(target=lambda: got.append(lock.hold_watch_lock(path, wait=True)), daemon=True)
    t.start()
    time.sleep(0.1)
    assert not got
    os.close(first)
    t.join(5)
    assert got and got[0] is not None and lock.watched(path)
    os.close(got[0])


def test_between_two_lock_screens_the_note_says_that_it_is_locked(lock, tmp_path, monkeypatch):
    from kitelock import covered
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(lock, "lock_state", lambda: None)
    fd = lock.hold_watch_lock()
    try:
        assert lock.join(time.monotonic() + 0.3) is False       # it is being locked: waited for
        covered.note_locked(True)
        monkeypatch.setattr(covered, "uncover", lambda: False)      # the desktop's picture is still over it
        assert lock.join(time.monotonic() + 0.3) is False
        monkeypatch.setattr(covered, "uncover", lambda: True)
        began = time.monotonic()
        assert lock.join(began + 5) is True and time.monotonic() - began < 1
    finally:
        os.close(fd)


def test_a_second_kite_lock_waits_for_the_first(lock, tmp_path, monkeypatch):
    """The first may be at its third lock screen: a second watcher beside it would only be refused."""
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    states = iter([None, False, None, True])
    monkeypatch.setattr(lock, "lock_state", lambda: next(states))
    monkeypatch.setattr(lock.subprocess, "Popen", lambda *_a, **_k: pytest.fail("a second watcher"))
    fd = lock.hold_watch_lock()
    try:
        assert lock.watched() and lock.call() == 0
    finally:
        os.close(fd)
    assert not lock.watched()
    monkeypatch.setattr(lock, "lock_state", lambda: None)
    assert lock.join(time.monotonic() + 5) is False         # nobody is at it: lock it oneself


FAKE_SCREEN = r'''
import os, sys, time
notify, ping = int(sys.argv[1]), int(sys.argv[2])
state = os.environ["FAKE_DIR"]
runs = os.path.join(state, "runs")
n = int(open(runs).read()) + 1 if os.path.exists(runs) else 1
open(runs, "w").write(str(n))
os.write(notify, b"locked\n")
open(os.path.join(state, "ready-%d" % n), "w").close()
if n == 1:
    sys.exit(1)                     # a crash while locked
asked = os.read(ping, 1)            # wait for the hang check
if n == 2:
    time.sleep(60)                  # hung: never answers
os.write(notify, b"pong\n")
time.sleep(0.2)
sys.exit(0)                         # unlocked
'''


class FakeKeys:
    """The compositor's Ctrl+Alt+Delete, from a socket pair."""

    def __init__(self):
        self.ours, self.theirs = socket.socketpair()

    def fileno(self):
        return self.ours.fileno()

    def pressed(self):
        return bool(self.ours.recv(1))

    def press(self):
        self.theirs.send(b"k")


def test_lock_watcher_restarts_a_dead_and_a_hung_lock_screen(lock, tmp_path, monkeypatch):
    fake = tmp_path / "screen.py"
    fake.write_text(FAKE_SCREEN)
    monkeypatch.setenv("FAKE_DIR", str(tmp_path))
    monkeypatch.setattr(lock, "BACKOFF", (0.05, 0.05, 0.05))
    monkeypatch.setattr(lock, "PONG_WAIT", 0.5)
    keys = FakeKeys()

    done = threading.Event()

    def presser():
        # Ctrl+Alt+Delete again and again while the second and third lock
        # screens are up (a press before the watcher saw "locked" is ignored).
        for _ in range(400):
            if done.is_set():
                return
            if (tmp_path / "ready-2").exists():
                keys.press()
            time.sleep(0.2)
    threading.Thread(target=presser, daemon=True).start()
    caller_read, caller_write = os.pipe()
    saved = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)}
    try:
        status = lock.watch(caller_write, screen_cmd=[sys.executable, str(fake)], hang_check=keys)
    finally:
        done.set()
        for s, handler in saved.items():
            signal.signal(s, handler)
    assert status == lock.UNLOCKED
    assert (tmp_path / "runs").read_text() == "3"           # dead, hung (ended), then answered and unlocked
    assert os.read(caller_read, 64).startswith(b"locked")


# ------------------------------------------------------------- Task Manager --
def test_task_manager_offers_restart_on_the_shell_row(world):
    kt = load_tasks()
    g = groups(kt)
    shell = next(v for v in g.values() if 100 in v["pids"] and v["pids"][0] == 100)
    assert shell["endable"] is False                                # still protected
    assert shell["restart"] == ["kite-desktop-restart"]
    assert all(v["restart"] is None for v in g.values() if v is not shell)
    # not from the administrator's window (root would restart nobody's shell)
    admin = {n: v for n, v in groups(kt, admin=True).items()}
    assert all(v["restart"] is None for v in admin.values())
    assert "kite-powerd" in kt.DESKTOP_SHELL and "kite-idle-guard" in kt.DESKTOP_SHELL


def test_task_manager_knows_scripts_by_their_name(tmp_path, monkeypatch):
    """Current kernels name a script's process after its interpreter
    ("python3", "sh"): the shell and its guard are still the desktop's."""
    proc = str(tmp_path / "proc")
    mk(proc, 1, "systemd", 0, 0, "/usr/lib/systemd/systemd", ["/sbin/init"])
    mk(proc, 40, "systemd", 1, 1000, "/usr/lib/systemd/systemd", ["/usr/lib/systemd/systemd", "--user"])
    mk(proc, 90, "sh", 40, 1000, "/usr/bin/dash", ["/bin/sh", "/usr/lib/kite/shell/kite-shell-guard"])
    mk(proc, 100, "python3", 90, 1000, "/usr/bin/python3.13", ["/usr/bin/python3", "/usr/lib/kite/shell/kite-shell"])
    mk(proc, 110, "kite-powerd", 40, 1000, "/usr/bin/python3.13", ["/usr/bin/python3",
                                                                   "/usr/lib/kite/shell/kite-powerd"])
    mk(proc, 111, "kite-powerd", 110, 1000, "/usr/bin/python3.13", ["/usr/bin/python3",
                                                                    "/usr/lib/kite/shell/kite-powerd"])
    mk(proc, 200, "mousepad", 100, 1000, "/usr/bin/mousepad", ["mousepad"])
    monkeypatch.setenv("KITE_PROC", proc)
    monkeypatch.setenv("KITE_APP_DIRS", str(tmp_path / "apps"))
    monkeypatch.setenv("WAYFIRE_SOCKET", str(tmp_path / "no-compositor.socket"))
    kt = load_tasks()
    by_root = {g["pids"][0]: g for g in kt.group_processes(kt.list_procs(), 1000, kt.AppIndex(), None)}
    assert by_root[100]["pids"] == [100] and not by_root[100]["endable"]
    assert by_root[100]["restart"] == ["kite-desktop-restart"]
    assert not by_root[90]["endable"] and by_root[90]["restart"] is None      # the guard: protected
    assert not by_root[110]["endable"] and not by_root[111]["endable"]
    assert by_root[200]["endable"]                                            # an app the shell started


def test_guard_restart_notice_call_is_well_formed():
    """gdbus reads a bare -1 (the notice's expiry) as an option and refuses the
    call, so the "started again" notice never showed (found on the Fujitsu,
    2026-12-07): the arguments come after "--", the empty actions and hints
    carry their types."""
    import re
    guard = os.path.join(os.path.dirname(__file__), "..", "..", "packages", "kite-shell", "usr", "lib",
                         "kite", "shell", "kite-shell-guard")
    with open(guard, encoding="utf-8") as f:
        text = f.read()
    call = text[text.index("Notifications.Notify"):]
    call = call[:call.index("\n", call.index("-1"))]
    assert re.search(r"Notifications\.Notify -- ", call), call
    assert '"@as []"' in call and '"@a{sv} {}"' in call, call
