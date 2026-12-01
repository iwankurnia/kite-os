"""The shell's power button and lid choices and the screen-off time per
power source (kiteshell/power.py), and the one default account picture
(kiteui.avatar_file). Logic only: no screen, no D-Bus."""
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.abspath(os.path.join(HERE, "..", "..", "packages", "kite-shell", "usr", "lib", "kite"))
sys.path.insert(0, os.path.join(LIB, "shell"))
sys.path.insert(0, os.path.join(LIB, "ui"))

from kiteshell import power  # noqa: E402


@pytest.mark.parametrize("locked,open_,choice,want", [
    (False, False, "ask", "menu"), (True, False, "ask", "sleep"),
    (False, False, "sleep", "sleep"), (True, False, "hibernate", "hibernate"),
    (False, False, "poweroff", "poweroff"), (False, False, "nothing", "nothing"),
    (False, True, "poweroff", "nothing"), (False, False, "junk", "menu")])
def test_press_follows_the_choice(locked, open_, choice, want):
    assert power.press_action(locked, open_, choice) == want


def test_lid_choices():
    assert power.lid_action("hibernate", True, False) == "hibernate"
    assert power.lid_action("hibernate", True, True) is None          # docked: lid.py's
    assert power.lid_action("sleep", True, False) is None              # logind's own
    assert power.lid_action("nothing", True, False) == "nothing"
    assert power.lid_action("poweroff", False, False) is None          # opened
    assert power.wants_lid("nothing") and not power.wants_lid("sleep") and not power.wants_lid("junk")


def test_commands():
    assert power.command("hibernate", "yes") == ["systemctl", "hibernate"]
    assert power.command("hibernate", "no") == ["systemctl", "suspend"]      # where it does not work
    assert power.command("sleep") == ["systemctl", "suspend"]
    assert power.command("poweroff") == ["systemctl", "poweroff"] and power.command("nothing") is None


def test_screen_off_for_the_source():
    times = {"SCREEN_OFF_ON_BATTERY": 300, "SCREEN_OFF_PLUGGED_IN": 0}
    assert power.screen_off_for(True, times) == 300
    assert power.screen_off_for(False, times) == -1
    assert power.screen_off_for(True, {"SCREEN_OFF_ON_BATTERY": None, "SCREEN_OFF_PLUGGED_IN": None}) is None
    assert power.screen_off_for(False, {}) is None


def test_choices_read_from_settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert power.choices_now() == {"POWER_BUTTON": "ask", "LID_CLOSE": "sleep"}
    (tmp_path / "kite").mkdir()
    (tmp_path / "kite" / "buttons.conf").write_text("POWER_BUTTON=poweroff\nLID_CLOSE=hibernate\n")
    assert power.choices_now() == {"POWER_BUTTON": "poweroff", "LID_CLOSE": "hibernate"}


def test_one_default_picture(tmp_path, monkeypatch):
    kiteui = pytest.importorskip("kiteui")
    home = tmp_path / "home"
    home.mkdir()
    icons = tmp_path / "icons"
    icons.mkdir()
    monkeypatch.setenv("KITE_ACCOUNT_ICONS", str(icons))
    assert kiteui.avatar_file(str(home), "kite") is None
    (icons / "kite").write_bytes(b"png")
    assert kiteui.avatar_file(str(home), "kite") == str(icons / "kite")
    (home / ".face").write_bytes(b"png")
    assert kiteui.avatar_file(str(home), "kite") == str(home / ".face")
    (home / ".face").write_bytes(b"")                                  # an empty file is no picture
    assert kiteui.avatar_file(str(home), "kite") == str(icons / "kite")
