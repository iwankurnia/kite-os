"""Touch mode (quick settings): the touch screen as a touch screen or as a
laptop touchpad. The gestures are checked by compiling
compositor/kite-wayfire/tests/touchpad-gesture.cpp; the rest reads the sources
and the shell's side. No screen, no compositor."""
import importlib.machinery
import importlib.util
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
SRC = os.path.join(REPO, "compositor", "kite-wayfire")
SHELL = os.path.join(REPO, "packages", "kite-shell", "usr", "lib", "kite", "shell")
BIN = os.path.join(REPO, "packages", "kite-shell", "usr", "bin")
sys.path.insert(0, SHELL)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def shell_config(monkeypatch, plugins=None):
    if plugins is not None:
        monkeypatch.setenv("KITE_WAYFIRE_PLUGINS", str(plugins))
    loader = importlib.machinery.SourceFileLoader("kite_shell_config_touchmode",
                                                  os.path.join(BIN, "kite-shell-config"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def test_gestures(tmp_path):
    cxx = shutil.which("g++") or shutil.which("c++")
    if not cxx:
        pytest.skip("no C++ compiler")
    exe = tmp_path / "touchpad-gesture"
    subprocess.run([cxx, "-std=c++17", "-Wall", "-Wextra", "-Werror", "-I", os.path.join(SRC, "src"),
                    os.path.join(SRC, "tests", "touchpad-gesture.cpp"), "-o", str(exe)], check=True)
    r = subprocess.run([str(exe)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    assert r.returncode == 0, r.stdout


def test_gesture_header_has_no_wayfire():
    assert "#include <wayfire" not in read(os.path.join(SRC, "src", "kite-touchpad-gesture.hpp"))


def test_plugin_sources():
    code = read(os.path.join(SRC, "src", "kite-touchpad.cpp"))
    assert "input_event_processing_mode_t::IGNORE" in code
    for event in ("wlr_touch_down_event", "wlr_touch_motion_event", "wlr_touch_up_event"):
        assert event in code
    assert "wlr_pointer_init" in code and "wlr_pointer_finish" in code
    xml = ET.parse(os.path.join(SRC, "metadata", "kite-touchpad.xml")).getroot().find("plugin")
    assert xml.get("name") == "kite-touchpad"
    options = {o.get("name") for o in xml.iter("option")}
    assert options == {"mode", "speed", "scroll_speed"}
    assert "wlr_seat_touch_notify_cancel" in code and "TP_BTN_RIGHT" in code
    meson = read(os.path.join(SRC, "meson.build"))
    assert "'kite-touchpad'" in meson and "touchpad-gesture" in meson


def test_shell_config_lists_it_with_a_touch_screen(tmp_path, monkeypatch):
    plugins = tmp_path / "wayfire"
    plugins.mkdir()
    (plugins / "libkite-touchpad.so").write_bytes(b"")
    config = shell_config(monkeypatch, plugins)
    on = config.touchpad_plugin({"core": {"plugins": "ipc move"}}, {"kite-shell": {"touch_mode": "touchpad"}}, True)
    assert on["core"]["plugins"].split() == ["ipc", "move", "kite-touchpad"]
    assert on["kite-touchpad"]["mode"] == "touchpad"
    # both modes load it (touchscreen: the long press); the mode is handed over
    for choices in ({}, {"kite-shell": {"touch_mode": "touchscreen"}}, {"kite-shell": {"touch_mode": "x"}}):
        both = config.touchpad_plugin({"core": {"plugins": "ipc"}}, choices, True)
        assert both["core"]["plugins"].split() == ["ipc", "kite-touchpad"]
        assert both["kite-touchpad"]["mode"] == "touchscreen"
    # no touch screen: not loaded, in either mode
    for mode in ("touchpad", "touchscreen"):
        off = config.touchpad_plugin({"core": {"plugins": "ipc kite-touchpad"}},
                                     {"kite-shell": {"touch_mode": mode}}, False)
        assert off["core"]["plugins"].split() == ["ipc"] and "kite-touchpad" not in off
    (plugins / "libkite-touchpad.so").unlink()
    gone = config.touchpad_plugin({"core": {"plugins": "ipc"}}, {"kite-shell": {"touch_mode": "touchpad"}}, True)
    assert "kite-touchpad" not in gone["core"]["plugins"].split()


def test_mode_value():
    from kiteshell import touchmode
    assert touchmode.mode({}) == "touchscreen"
    assert touchmode.mode({"touch_mode": "Touchpad"}) == "touchpad"
    assert touchmode.mode({"touch_mode": "nonsense"}) == "touchscreen"


def test_not_available_without_a_touch_screen(monkeypatch):
    from kiteshell import touchmode
    monkeypatch.setattr(touchmode, "_available", None)
    assert touchmode.has_touch_screen([]) is False
    monkeypatch.setattr(touchmode, "_available", False)
    assert touchmode.is_touchpad({"touch_mode": "touchpad"}) is False
