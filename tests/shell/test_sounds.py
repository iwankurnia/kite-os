"""KiteOS's own sounds: which are wanted when (kiteshell/sounds.py), who asks
for them, the USB devices that count (kiteshell/devicesounds.py), and the files.
Nothing is ever heard: the player is a script that writes down what it got."""
import importlib.util
import json
import os
import subprocess
import sys
import wave

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LIB = os.path.join(ROOT, "packages", "kite-shell", "usr", "lib", "kite")
SHELL = os.path.join(LIB, "shell")
FILES = os.path.join(ROOT, "packages", "kite-shell", "usr", "share", "kite", "sounds")
sys.path.insert(0, SHELL)

pytest.importorskip("gi")

from kiteshell import devicesounds, notifyprefs, sounds  # noqa: E402


@pytest.fixture(autouse=True)
def quiet(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(sounds, "FOLDER", FILES)
    monkeypatch.setattr(sounds, "PLAYER", str(tmp_path / "no-player"))
    monkeypatch.setattr(sounds, "_last", {})


def dnd(tmp_path, on):
    folder = tmp_path / "config" / "kite"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "notifications.json").write_text(json.dumps({"do-not-disturb": on}))


# ------------------------------------------------------------------ the files --
def test_every_sound_has_its_file_short_quiet_and_without_clicks():
    names = [name for _key, name in sounds.EVENTS.values() if name] + ["notify-" + i for i, _n in sounds.NOTIFICATIONS]
    assert len(names) == 12
    for name in names:
        data, rate, channels = sounds.samples(os.path.join(FILES, name + ".wav"))
        values = memoryview(data).cast("h")
        assert (rate, channels) == (22050, 1) and len(values) / rate <= 1.8, name
        assert 0.15 < max(abs(v) for v in values) / 32767 < 0.45, name       # an alarm has 0.5
        assert abs(values[0]) < 400 and abs(values[-1]) < 60, name


def test_committed_sounds_equal_a_fresh_run(tmp_path):
    subprocess.run([sys.executable, os.path.join(ROOT, "artwork", "render-sounds.py"), str(tmp_path / "out")],
                   check=True, capture_output=True)
    fresh = {p.name: p.read_bytes() for p in (tmp_path / "out").iterdir()}
    assert fresh == {n: open(os.path.join(FILES, n), "rb").read() for n in os.listdir(FILES)}


# --------------------------------------------------------------- what is wanted --
def test_everything_is_on_until_it_is_switched_off():
    assert sounds.file_for("notification", {}) == "notify-drop"
    assert sounds.file_for("notification", {"notification_sound": "glow"}) == "notify-glow"
    assert sounds.file_for("notification", {"notification_sound": "none"}) is None
    assert sounds.file_for("notification", {"notification_sound": "../x"}) == "notify-drop"
    assert sounds.file_for("no-such-event", {}) is None
    for event, (key, name) in sounds.EVENTS.items():
        assert sounds.file_for(event, {"event_sounds": "false"}) is None
        if key:
            assert sounds.file_for(event, {}) == name and sounds.file_for(event, {key: "false"}) is None


def test_do_not_disturb_lets_only_the_last_battery_warning_through(tmp_path):
    dnd(tmp_path, True)
    assert [e for e in sounds.EVENTS if sounds.wanted(e, {}, 100.0)] == ["battery-critical"]
    dnd(tmp_path, False)
    assert sounds.wanted("notification", {}, 200.0) == "notify-drop"


def test_several_at_once_are_one_sound():
    assert sounds.wanted("device-added", {}, 10.0) == "device-added"
    assert sounds.wanted("device-added", {}, 10.4) is None              # the next device of a dock
    assert sounds.wanted("notification", {}, 11.0) is None              # the stick's own card
    assert sounds.wanted("notification", {}, 12.5) == "notify-drop"
    assert sounds.wanted("notification", {}, 13.0) is None
    assert sounds.wanted("notification", {}, 14.6) == "notify-drop"
    assert sounds.wanted("screen-capture", {}, 15.0) and sounds.wanted("screen-capture", {}, 15.3)


# --------------------------------------------------------------------- playing --
def test_silence_goes_first_only_while_the_card_sleeps(tmp_path):
    status = tmp_path / "status"
    status.write_text("closed\n")
    assert sounds.path_awake(str(status)) is False
    status.write_text("state: RUNNING\nowner_pid   : 1\n")
    assert sounds.path_awake(str(status)) is True
    plain = sounds.samples(os.path.join(FILES, "device-added.wav"))[0]
    led = sounds.samples(os.path.join(FILES, "device-added.wav"), 0.25)[0]
    assert led == b"\0" * (2 * int(22050 * 0.25)) + plain


def test_a_script_becomes_the_player_with_the_whole_sound(tmp_path):
    heard, player = tmp_path / "heard", tmp_path / "player"
    player.write_text('#!/bin/sh\necho "$*" > "%s.args"; cat > "%s"\n' % (heard, heard))
    player.chmod(0o755)
    env = dict(os.environ, PYTHONPATH=SHELL, KITE_SOUNDS=FILES, KITE_SOUND_PLAYER=str(player))
    run = [sys.executable, "-m", "kiteshell.sounds"]
    subprocess.run(run + ["screen-capture"], env=env, check=True, timeout=20)
    with wave.open(os.path.join(FILES, "screen-capture.wav")) as w:
        assert heard.read_bytes().endswith(w.readframes(w.getnframes()))
    assert "--rate=22050 --channels=1 --media-role=Notification -" in (tmp_path / "heard.args").read_text()
    assert subprocess.run(run + ["nonsense"], env=env, capture_output=True).returncode == 2


def test_without_a_player_or_a_file_nothing_is_raised(monkeypatch, tmp_path):
    assert sounds.play("notification") is False
    monkeypatch.setattr(sounds, "PLAYER", "true")
    monkeypatch.setattr(sounds, "FOLDER", str(tmp_path))
    assert sounds.preview("notify-drop") is False


# --------------------------------------------------------------- notifications --
def test_which_notifications_make_a_sound():
    pytest.importorskip("cairo")
    from kiteshell import notify
    N = notify.Note
    chat = N(app="Chat")
    for what in ("shown", "queued", "summarised"):
        assert notify.makes_sound(what, chat)
    for what in ("silent", "replaced"):
        assert not notify.makes_sound(what, chat)
    assert not notify.makes_sound("shown", chat, {"Chat"})
    for note in (N(app="Battery"), N(app="Clock"), N(app="Screenshot"), N(app="Chat", hush=True),
                 N(app="Chat", urgency=notify.LOW), N(app="KiteOS", category="device.added"),
                 N(app="KiteOS", category=notify.ANSWER), N(app="Phone", urgency=notify.CRITICAL, category="call.incoming")):
        assert not notify.makes_sound("shown", note), (note.app, note.category)
    assert notify.makes_sound("shown", N(app="Firewall", urgency=notify.CRITICAL))


def test_an_app_is_silenced_in_the_file_older_versions_read_too():
    apps = notifyprefs.parse("on\tChat\tchat\noff\tNews\t\n")
    assert [a["sound"] for a in apps] == [True, True]
    apps = notifyprefs.set_sound(apps, "Chat", False)
    text = notifyprefs.render(apps)
    assert "on\tChat\tchat\tsilent\n" in text and "off\tNews\t\n" in text
    again = notifyprefs.parse(text)
    assert again == apps and notifyprefs.without_sound(again) == {"Chat"}
    assert notifyprefs.without_sound(notifyprefs.set_on(again, "Chat", False)) == {"Chat"}


# --------------------------------------------------------------------- charger --
def test_the_charger_sounds_when_it_changes_not_at_the_start(monkeypatch):
    from kiteshell import battery
    heard = []
    monkeypatch.setattr(battery.sounds, "play", heard.append)

    class Client:
        on = True

        def get_on_battery(self):
            return self.on
    part = battery.Battery.__new__(battery.Battery)
    part.client, part.on_battery = Client(), None
    part.on_charger()
    part.on_charger()
    assert heard == []
    part.client.on = False
    part.on_charger()
    part.client.on = True
    part.on_charger()
    assert heard == ["power-plug", "power-unplug"]


# ----------------------------------------------------------------- USB devices --
def usb(folder, name, removable, vendor="1234"):
    path = folder / name
    path.mkdir(parents=True)
    (path / "idVendor").write_text(vendor)
    (path / "idProduct").write_text("0001")
    if removable:
        (path / "removable").write_text(removable)
    return str(path)


def test_which_port_a_device_is_on(tmp_path):
    root = tmp_path / "usb1"
    camera = usb(root, "1-1", "fixed")
    hub = usb(root, "1-2", "removable")
    behind = usb(tmp_path / "usb1" / "1-2", "1-2.1", "fixed")           # fixed in a dock is still outside
    (root / "idVendor").write_text("1d6b")
    (root / "removable").write_text("unknown")
    vague = usb(root, "1-3", "unknown")
    assert [devicesounds.port(p) for p in (camera, hub, behind, vague, str(root))] == \
        ["fixed", "removable", "removable", "unknown", "unknown"]


def test_the_computers_own_devices_are_silent():
    ports = {"camera": "fixed", "mouse": "removable", "radio": "unknown", "stick": "removable", "other": "unknown"}
    known = devicesounds.Known(ports.get, lambda path: path)
    known.begin(["camera", "mouse", "radio"])
    assert known.removed("camera") is None and known.added("camera") is None
    assert known.removed("radio") is None and known.added("radio") is None     # flight mode and back
    assert known.removed("mouse") == "device-removed" and known.added("mouse") == "device-added"
    assert known.added("stick") == "device-added" and known.added("stick") is None
    assert known.added("other") == "device-added" and known.removed("other") == "device-removed"
    assert known.removed("never seen") is None


def test_no_device_sounds_around_sleep_and_none_when_switched_off():
    heard, now, closed = [], [100.0], []

    class Source:
        def __init__(self):
            self.fd = os.memfd_create("x")

        def close(self):
            os.close(self.fd)
            closed.append(True)
    part = devicesounds.DeviceSounds(Source, heard.append, lambda: [], lambda: now[0])
    part.follow({"sound_usb": "false"})
    assert part.source is None
    part.follow({})
    part.known.port = lambda _path: "removable"
    part.sleep(True)
    part.take([("add", "a")])
    part.sleep(False)
    part.take([("remove", "a"), ("add", "a")])
    assert heard == []
    now[0] += devicesounds.AWAKE_S
    part.take([("bind", "a"), ("remove", "a"), ("add", "b")])
    assert heard == ["device-removed", "device-added"]
    part.follow({"event_sounds": "false"})
    assert closed == [True] and part.source is None and part.watch == 0


def test_libudev_answers():
    try:
        source = devicesounds.Udev()
    except OSError:
        pytest.skip("no udev here")
    assert source.fd >= 0 and source.events() == []
    source.close()


def test_the_shell_starts_it_and_the_settings_name_every_switch():
    app = open(os.path.join(SHELL, "kiteshell", "app.py"), encoding="utf-8").read()
    assert '"devicesounds"' in app
    page = open(os.path.join(SHELL, "kitesettings", "pages", "sound.py"), encoding="utf-8").read()
    for key, _name in sounds.EVENTS.values():
        assert key is None or '"%s"' % key in page
    assert importlib.util.find_spec("kiteshell.sounds") is not None
