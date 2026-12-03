"""The Keyboard tile's setting and the shell side of the on-screen keyboard
(kiteshell/osk.py, kite-shell-config's plug-in rule). No display."""
import importlib.machinery
import importlib.util
import os
import sys

ROOT = os.path.join(os.path.dirname(__file__), "..", "..", "packages", "kite-shell")
BIN = os.path.join(ROOT, "usr", "bin")
FOLDER = os.path.join(ROOT, "usr", "lib", "kite", "shell", "kiteshell")
sys.path.insert(0, os.path.join(ROOT, "usr", "lib", "kite", "shell"))
from kiteshell import app, osk, shellconf  # noqa: E402


def load_config(monkeypatch, tmp_path, osk_installed=True, plugin_installed=True):
    plugins = tmp_path / "usr" / "lib" / "x86_64-linux-gnu" / "wayfire"
    plugins.mkdir(parents=True)
    if plugin_installed:
        (plugins / "libinput-method-v1.so").write_bytes(b"")
    monkeypatch.setenv("KITE_WAYFIRE_PLUGINS", str(plugins))
    program = tmp_path / "kite-osk"
    if osk_installed:
        program.write_text("#!/bin/sh\n")
        program.chmod(0o755)
    monkeypatch.setenv("KITE_OSK_BIN", str(program))
    loader = importlib.machinery.SourceFileLoader("kite_shell_config_osk", os.path.join(BIN, "kite-shell-config"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def test_registered_as_a_shell_module_after_the_first_two():
    assert "osk" in app.MODULES and "osk" not in app.FIRST


def test_setting_is_off_by_default_and_reads_true_values():
    assert osk.chosen({}) is False
    assert osk.chosen({"osk": "false"}) is False
    for value in ("true", "True", "1", "yes", "on"):
        assert osk.chosen({"osk": value}) is True
    assert osk.chosen(shellconf.parse("[kite-shell]\nosk = true\n")) is True
    assert osk.chosen(shellconf.parse("[other]\nosk = true\n")) is False


def test_commands_give_the_value_to_write():
    assert osk.next_value("toggle", False) == "true"
    assert osk.next_value("toggle", True) == "false"
    assert osk.next_value("on", True) == "true"
    assert osk.next_value("off", False) == "false"
    assert osk.next_value("sideways", False) is None


def test_wanted_follows_the_tile_alone_until_a_condition_is_set():
    on, off = {"osk": "true"}, {"osk": "false"}
    assert osk.wanted(on, {}) is True and osk.wanted(off, {}) is False
    # tablet mode (2026-12-04): the keyboard is on whatever the tile says,
    # until it is clicked off in tablet mode; laptop mode is the tile alone
    assert osk.wanted(on, {"tablet": True}) is True
    assert osk.wanted(off, {"tablet": True}) is True
    assert osk.wanted(on, {"tablet": True}, dismissed=True) is False
    assert osk.wanted(on, {"tablet": False}) is True
    assert osk.wanted(off, {"tablet": False}) is False
    # any other named condition is still an extra "and"
    assert osk.wanted(on, {"other": False}) is False
    assert osk.wanted(off, {"tablet": True, "other": False}) is False
    osk._conditions.clear()


def test_a_keyboard_that_keeps_dying_is_given_up_on():
    b = osk.Backoff(limit=3, window=60)
    assert [b.allow(t) for t in (0, 1, 2)] == [True, True, True]
    assert b.allow(3) is False
    assert b.allow(61.5) is True                        # the window has moved on


def test_the_tile_is_in_quick_settings_and_switches_the_setting():
    code = open(os.path.join(FOLDER, "quick.py"), encoding="utf-8").read()
    assert "Tile(osk.TITLE, self.toggle_osk)" in code
    assert "self.osk.set(osk.ICON, osk.TITLE, osk.is_on())" in code
    assert '"osk" in keys' in code
    assert osk.TITLE == "Keyboard" and osk.TOOLTIP == "On-screen keyboard"


def test_input_method_plugin_is_loaded_when_kite_osk_is_installed(monkeypatch, tmp_path):
    config = load_config(monkeypatch, tmp_path)
    out = config.osk_plugin({"core": {"plugins": "ipc move"}}, {})
    assert out["core"]["plugins"].split() == ["ipc", "move", "input-method-v1"]
    again = config.osk_plugin(out, {})
    assert again["core"]["plugins"].split().count("input-method-v1") == 1


def test_input_method_plugin_is_left_out_without_kite_osk_or_the_plugin(monkeypatch, tmp_path):
    config = load_config(monkeypatch, tmp_path, osk_installed=False)
    out = config.osk_plugin({"core": {"plugins": "ipc input-method-v1"}}, {})
    assert "input-method-v1" not in out["core"]["plugins"].split()
    other = tmp_path / "second"
    other.mkdir()
    config = load_config(monkeypatch, other, plugin_installed=False)
    assert "input-method-v1" not in config.osk_plugin({"core": {"plugins": "ipc"}}, {})["core"]["plugins"].split()


def test_nothing_in_the_keyboard_polls():
    for name in ("osk.py", "oskview.py", "oskwl.py", "oskmodel.py"):
        code = open(os.path.join(FOLDER, name), encoding="utf-8").read()
        assert "timeout_add_seconds" not in code, name
        assert "idle_add" not in code, name
    view = open(os.path.join(FOLDER, "oskview.py"), encoding="utf-8").read()
    # the only timers: the field-to-field debounce and a held Backspace (two)
    assert view.count("GLib.timeout_add(") == 3
