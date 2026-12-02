"""kite-idle: which idle time it chooses, and the swayidle command."""
import os
import subprocess

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
IDLE = os.path.abspath(os.path.join(HERE, "..", "..", "packages", "kite-shell", "usr", "lib", "kite", "shell", "kite-idle"))


def run(tmp_path, power=None, conf=None, *args, cmdline="BOOT_IMAGE=/boot/vmlinuz root=UUID=x ro quiet"):
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(tmp_path)}
    (tmp_path / "cmdline").write_text(cmdline + "\n")
    env["KITE_CMDLINE"] = str(tmp_path / "cmdline")
    state = tmp_path / "power"
    if power is not None:
        state.write_text(power + "\n")
    env["KITE_POWER_STATE"] = str(state)
    if conf is not None:
        (tmp_path / ".config" / "kite").mkdir(parents=True, exist_ok=True)
        (tmp_path / ".config" / "kite" / "idle.conf").write_text(conf)
    return subprocess.run(["sh", IDLE] + list(args or ["--print"]), env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)


LOCK = "/usr/bin/kite-lock"
HELPER = "/usr/lib/kite/shell/kite-idle-sleep"
DIM = "timeout 120 %s dim resume %s undim" % (HELPER, HELPER)
SLEEP = "timeout 1800 %s sleep 1800" % HELPER


@pytest.mark.parametrize("power,seconds", [(None, 600), ("ac", 600), ("full", 600), ("saving", 300), ("balanced", 300)])
def test_default_time_follows_power_mode(tmp_path, power, seconds):
    out = run(tmp_path, power).stdout.strip()
    assert out == "swayidle -w %s timeout %d %s %s before-sleep %s lock %s" % (DIM, seconds, LOCK, SLEEP, LOCK, LOCK)


def test_own_time_wins(tmp_path):
    out = run(tmp_path, "saving", "# mine\nLOCK_AFTER=120\nLOCK_AFTER = \"900\"  # later wins\n").stdout
    assert "timeout 900 " in out


def test_zero_never_locks_for_idleness_but_still_before_sleep(tmp_path):
    out = run(tmp_path, None, "LOCK_AFTER=0\n").stdout.strip()
    assert out == "swayidle -w %s %s before-sleep %s lock %s" % (DIM, SLEEP, LOCK, LOCK)


LIVE = "BOOT_IMAGE=/live/vmlinuz boot=live components quiet splash username=kite"


@pytest.mark.parametrize("power", [None, "saving"])
def test_live_session_never_locks_or_sleeps(tmp_path, power):
    # Nobody trying KiteOS from the stick knows the live password: no lock
    # for being idle, before sleep or on logind's lock signal. No sleep
    # either (an install left running would stop half-way): only dimming.
    out = run(tmp_path, power, None, cmdline=LIVE).stdout.strip()
    assert out == "swayidle -w %s" % DIM


def test_live_session_never_sleeps_whatever_idle_conf_says(tmp_path):
    out = run(tmp_path, None, "SLEEP_ON_BATTERY=60\nSLEEP_PLUGGED_IN=90\n", cmdline=LIVE).stdout
    assert "sleep" not in out.replace("kite-idle-sleep", "")


def test_live_session_never_locks_whatever_idle_conf_says(tmp_path):
    out = run(tmp_path, None, "LOCK_AFTER=60\n", cmdline=LIVE).stdout
    assert LOCK not in out


def test_live_only_when_boot_live_is_a_whole_word(tmp_path):
    out = run(tmp_path, None, None, cmdline="root=UUID=x noboot=livex").stdout
    assert "before-sleep %s lock %s" % (LOCK, LOCK) in out


def test_conf_is_read_not_run(tmp_path):
    marker = tmp_path / "ran"
    out = run(tmp_path, None, "LOCK_AFTER=$(touch %s)\ntouch %s\nLOCK_AFTER=abc\n" % (marker, marker)).stdout
    assert "timeout 600 " in out and not marker.exists()


def test_help_and_bad_option(tmp_path):
    assert "swayidle" in run(tmp_path, None, None, "--help").stdout
    assert run(tmp_path, None, None, "--bogus").returncode == 2


def test_quiet_without_swayidle(tmp_path):
    env = {"PATH": str(tmp_path), "HOME": str(tmp_path), "KITE_POWER_STATE": str(tmp_path / "none")}
    for tool in ("cat", "sed", "tail"):
        src = subprocess.run(["sh", "-c", "command -v " + tool], stdout=subprocess.PIPE,
                             universal_newlines=True).stdout.strip()
        os.symlink(src, str(tmp_path / tool))
    result = subprocess.run(["/bin/sh", IDLE], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert result.returncode == 0 and result.stdout == b"" and result.stderr == b""


# ------------------------------- the compositor's screen-off in the live session
SHELL_CONFIG = os.path.abspath(os.path.join(HERE, "..", "..", "packages", "kite-shell", "usr", "bin", "kite-shell-config"))
DATA = os.path.abspath(os.path.join(HERE, "..", "..", "packages", "kite-shell", "usr", "share", "kite", "shell"))


def built(tmp_path, cmdline, *choice):
    """Wayfire's [idle] section as kite-shell-config writes it for CMDLINE,
    after `set` CHOICE (SECTION KEY VALUE) when given."""
    (tmp_path / "cmdline").write_text(cmdline + "\n")
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(tmp_path),
           "XDG_CONFIG_HOME": str(tmp_path / "config"), "KITE_SHELL_DATA": DATA,
           "KITE_CMDLINE": str(tmp_path / "cmdline"), "KITE_KEYBOARD_FILE": str(tmp_path / "none"),
           "KITE_WAYFIRE_PLUGINS": str(tmp_path / "no-plugins"), "KITE_DMI_DIR": str(tmp_path / "no-dmi")}
    args = ["set"] + list(choice) if choice else ["build"]
    subprocess.run(["python3", SHELL_CONFIG] + args, env=env, check=True)
    text = (tmp_path / "config" / "kite" / "wayfire.ini").read_text()
    section = text.split("[idle]\n", 1)[1].split("\n[", 1)[0]
    return dict(line.split(" = ", 1) for line in section.splitlines() if " = " in line)


def test_installed_system_switches_the_screen_off_as_kiteos_ships_it(tmp_path):
    idle = built(tmp_path, "BOOT_IMAGE=/boot/vmlinuz root=UUID=x ro quiet")
    assert idle["dpms_timeout"] == "300" and idle["screensaver_timeout"] == "-1"


def test_live_session_never_switches_the_screen_off(tmp_path):
    # Wayfire's own screen-off would black the screen half-way through an
    # install watched from the stick (owner, 2026-12-02).
    assert built(tmp_path, LIVE)["dpms_timeout"] == "-1"


def test_live_session_screen_stays_on_whatever_the_shell_sets(tmp_path):
    # kiteshell.power sets a screen-off time per power source through `set`
    assert built(tmp_path, LIVE, "idle", "dpms_timeout", "120")["dpms_timeout"] == "-1"
    assert built(tmp_path, "root=UUID=x noboot=livex", "idle", "dpms_timeout", "120")["dpms_timeout"] == "120"
