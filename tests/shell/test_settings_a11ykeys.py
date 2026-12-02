"""Settings > Accessibility: sticky keys and slow keys through the compositor's
kite-a11y-keys plug-in (kitesettings/a11ykeys.py), without a screen. The
calls go through the real kite-shell-config on a scratch home."""
import os
import subprocess
import sys

import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..", "..", "packages", "kite-shell")
sys.path.insert(0, os.path.join(ROOT, "usr", "lib", "kite", "shell"))
from kitesettings import a11ykeys  # noqa: E402

SHELL_CONFIG = os.path.join(ROOT, "usr", "bin", "kite-shell-config")
PAGE = os.path.join(ROOT, "usr", "lib", "kite", "shell", "kitesettings", "pages", "accessibility.py")


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A scratch account, kite-shell-config run from the source tree, and a
    plug-in folder that has kite-a11y-keys in it."""
    plugins = tmp_path / "plugins"
    plugins.mkdir()
    (plugins / "libkite-a11y-keys.so").write_bytes(b"")
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "wayfire.ini").write_text("[core]\nplugins = command\n")
    wrapper = tmp_path / "kite-shell-config"
    wrapper.write_text('#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, SHELL_CONFIG))
    wrapper.chmod(0o755)
    for key, value in (("XDG_CONFIG_HOME", tmp_path / "config"), ("KITE_SHELL_DATA", tmp_path / "data"),
                       ("KITE_KEYBOARD_FILE", tmp_path / "none"), ("KITE_DMI_DIR", tmp_path / "none"),
                       ("KITE_WAYFIRE_PLUGINS", plugins), ("KITE_SHELL_CONFIG", wrapper)):
        monkeypatch.setenv(key, str(value))
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    return tmp_path


def choices(home):
    path = home / "config" / "kite" / "shell.ini"
    return path.read_text() if path.exists() else ""


def test_delay_is_kept_in_range():
    assert a11ykeys.clamp_delay(40) == 100 and a11ykeys.clamp_delay(5000) == 1000
    assert a11ykeys.clamp_delay("450.4") == 450 and a11ykeys.clamp_delay(None) == 300


def test_commands_load_the_plugin_only_while_one_is_on():
    off = dict(a11ykeys.DEFAULTS, on=False)
    assert a11ykeys.commands(off, "sticky", True) == [
        ["set", "kite-a11y-keys", "sticky", "true"], ["set", "kite-a11y-keys", "slow", "false"],
        ["plugin", "on", "kite-a11y-keys"]]
    both = dict(off, on=True, sticky=True, slow=True)
    assert a11ykeys.commands(both, "sticky", False) == [["set", "kite-a11y-keys", "sticky", "false"]]
    one = dict(off, on=True, slow=True)
    assert a11ykeys.commands(one, "slow", False) == [["set", "kite-a11y-keys", "slow", "false"],
                                                    ["plugin", "off", "kite-a11y-keys"]]
    assert a11ykeys.commands(one, "slow_delay", 2000) == [["set", "kite-a11y-keys", "slow_delay", "1000"]]
    assert a11ykeys.commands(one, "shortcut_sticky", False) == [["set", "kite-a11y-keys", "shortcut_sticky",
                                                                 "false"]]


def test_not_installed_shows_nothing(home, monkeypatch):
    monkeypatch.setenv("KITE_WAYFIRE_PLUGINS", str(home / "none"))
    state = a11ykeys.read_state()
    assert state["installed"] is False and state["sticky"] is False and state["slow"] is False


def test_switches_round_trip_through_kite_shell_config(home):
    state = a11ykeys.read_state()
    assert state["installed"] and not state["on"] and not state["sticky"] and state["shortcut_sticky"]
    assert state["slow_delay"] == 300
    state = a11ykeys.apply(state, "sticky", True)
    assert state["ok"] and state["on"]
    again = a11ykeys.read_state()
    assert again["on"] and again["sticky"] and not again["slow"]
    assert "kite-a11y-keys" in choices(home)
    state = a11ykeys.apply(again, "slow", True)
    state = a11ykeys.apply(state, "slow_delay", 650)
    again = a11ykeys.read_state()
    assert again["sticky"] and again["slow"] and again["slow_delay"] == 650
    built = (home / "config" / "kite" / "wayfire.ini").read_text()
    assert "kite-a11y-keys" in built                  # in the plug-in list Wayfire reads
    state = a11ykeys.apply(again, "sticky", False)
    assert state["on"]                                # slow keys still need it
    state = a11ykeys.apply(a11ykeys.read_state(), "slow", False)
    assert not state["on"]
    again = a11ykeys.read_state()
    assert not again["on"] and not again["sticky"] and not again["slow"]
    r = subprocess.run([str(home / "kite-shell-config"), "plugin", "list"], capture_output=True, text=True)
    assert "kite-a11y-keys" not in r.stdout.split()


def test_page_shows_switches_only_with_the_plugin():
    with open(PAGE, encoding="utf-8") as f:
        text = f.read()
    assert "not available on this desktop yet" not in text
    assert "a11ykeys.read_state" in text and 'state["installed"]' in text
    for key in ("sticky", "slow", "slow-delay", "sticky-shortcut"):
        assert '"%s"' % key in text
