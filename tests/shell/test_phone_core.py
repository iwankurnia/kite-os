"""KiteOS Phone (packages/kite-phone): what adb and scrcpy print, QR pairing,
the per-user records, the scrcpy command line and launchers, and the
companion's catalogue. No phone, adb or GTK needed."""
import hashlib
import io
import json
import os
import sys
import tarfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PHONE = os.path.join(ROOT, "packages", "kite-phone", "usr", "lib", "kite", "phone")
sys.path.insert(0, PHONE)

from kitephone import adb, companion, pairing, registry, sessions  # noqa: E402


# ------------------------------------------------------------------ adb --
def test_devices_long_list():
    text = ("List of devices attached\n"
            "emulator-5554          device product:sdk_gphone64_x86_64 model:sdk_gphone64_x86_64 "
            "device:emu64xa transport_id:1\n"
            "192.168.1.20:41234     offline transport_id:3\n"
            "adb-R5CX1-AbCd._adb-tls-connect._tcp device product:x model:SH_M30 transport_id:4\n"
            "0123ABC                no permissions (missing udev rules? user is in the plugdev group); "
            "see [http://developer.android.com/tools/device.html]\n"
            "XYZ unauthorized usb:1-2 transport_id:5\n")
    d = adb.parse_devices(text)
    assert [x["serial"] for x in d] == ["emulator-5554", "192.168.1.20:41234",
                                        "adb-R5CX1-AbCd._adb-tls-connect._tcp", "0123ABC", "XYZ"]
    assert d[0]["state"] == "device" and d[0]["model"] == "sdk_gphone64_x86_64" and not d[0]["wifi"]
    assert d[1]["state"] == "offline" and d[1]["wifi"]
    assert d[2]["wifi"] and d[2]["model"] == "SH_M30"
    assert d[3]["state"] == "no-permissions"
    assert d[4]["state"] == "unauthorized" and d[4]["usb"] == "1-2"


def test_daemon_noise_is_skipped():
    text = "* daemon not running; starting now at tcp:5037\n* daemon started successfully\nList of devices attached\n"
    assert adb.parse_devices(text) == []


def test_track_blocks_split_across_reads():
    p = adb.TrackParser()
    block = "emulator-5554\tdevice\n"
    data = "%04x%s" % (len(block), block)
    assert p.feed(data[:3]) is None
    assert p.feed(data[3:10]) is None
    out = p.feed(data[10:])
    assert out == [{"serial": "emulator-5554", "state": "device", "wifi": False}]
    # an empty list (the phone went) is a block of length 0
    assert p.feed("0000") == []
    # two lists in one read: the newer wins
    b2 = "a\toffline\n"
    b3 = "a\tdevice\n"
    assert p.feed("%04x%s%04x%s" % (len(b2), b2, len(b3), b3))[0]["state"] == "device"


def test_track_plain_text_fallback():
    p = adb.TrackParser()
    assert p.feed("emulator-5554\tdevice\n")[0]["serial"] == "emulator-5554"


def test_mdns_services():
    text = ("List of discovered mdns services\n"
            "kiteos-ab12cd34\t_adb-tls-pairing._tcp\t192.168.1.20:37000\n"
            "adb-R5CX1-AbCd\t_adb-tls-connect._tcp.\t192.168.1.20:41234\n"
            "garbage line\n")
    s = adb.parse_mdns(text)
    assert s == [("kiteos-ab12cd34", "_adb-tls-pairing._tcp", "192.168.1.20:37000"),
                 ("adb-R5CX1-AbCd", "_adb-tls-connect._tcp", "192.168.1.20:41234")]
    assert pairing.find_service(s, "kiteos-ab12cd34") == "192.168.1.20:37000"
    assert pairing.find_service(s, "kiteos-other") is None
    assert pairing.connect_services(s) == {"adb-R5CX1-AbCd": "192.168.1.20:41234"}


def test_pair_and_connect_words():
    assert adb.pair_ok("Successfully paired to 192.168.1.20:37000 [guid=adb-R5CX1-AbCd]") == "adb-R5CX1-AbCd"
    assert adb.pair_ok("Successfully paired to 192.168.1.20:37000") == "paired"
    assert adb.pair_ok("Failed: Wrong password or connection was dropped.") is None
    assert adb.connect_ok("connected to 192.168.1.20:41234")
    assert adb.connect_ok("already connected to 192.168.1.20:41234")
    assert not adb.connect_ok("failed to connect to '192.168.1.20:41234': Connection refused")
    assert not adb.connect_ok("cannot connect to 192.168.1.20:41234: No route to host")


def test_typed_addresses():
    assert adb.valid_address("192.168.1.20:41234")
    for bad in ("192.168.1.20", "999.1.1.1:5555", "1.2.3.4:0", "1.2.3.4:70000", "host:5555",
                "1.2.3.4:5555; rm -rf ~", "1.2.3.4:5555\n", "", None):
        assert not adb.valid_address(bad), bad


# -------------------------------------------------------------- pairing --
class Fixed:
    def choice(self, seq):
        return seq[0]


def test_qr_payload():
    assert pairing.make_name(Fixed()) == "kiteos-aaaaaaaa"
    assert pairing.make_password(Fixed()) == "a" * 12
    assert pairing.qr_payload("kiteos-x", "pw") == "WIFI:T:ADB;S:kiteos-x;P:pw;;"
    assert pairing.qr_payload("a;b", 'c:"d') == 'WIFI:T:ADB;S:a\\;b;P:c\\:\\"d;;'


def test_names_are_random():
    names = {pairing.make_name() for _ in range(50)}
    pws = {pairing.make_password() for _ in range(50)}
    assert len(names) == 50 and len(pws) == 50
    assert all(p.isalnum() for p in pws)


# ------------------------------------------------------------- registry --
def test_ids_and_packages():
    assert registry.phone_id_for("R5CX1ABCD123") == "r5cx1abcd123"
    assert registry.phone_id_for("a-b-c-d-e-f-g-h-i-j-k-l-m-n-o-p-q") == "abcdefghijklmnop"
    hashed = registry.phone_id_for("unknown", "emulator-5554")
    assert registry.valid_id(hashed) and hashed != registry.phone_id_for("unknown", "emulator-5556")
    assert registry.valid_id(registry.phone_id_for("", "192.168.1.2:5555"))
    assert registry.phone_id_for("0123456789ABCDEF", "x") != "0123456789abcdef"   # a well-known fake serial
    assert registry.valid_package("com.whatsapp")
    assert registry.valid_package("org.mozilla.firefox_beta")
    for bad in ("whatsapp", "com..x", "../../etc", "com.x;rm", "com.x y", "com.x\n", ".com.x", "", None):
        assert not registry.valid_package(bad), bad
    assert not registry.valid_id("../x") and not registry.valid_id("ABC") and not registry.valid_id("")


def test_clean_text():
    assert registry.clean_text("  Whats\nApp\x00 ") == "Whats App"
    assert registry.clean_text("x" * 200) == "x" * 80
    assert registry.clean_text(None) == ""


def use_home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))


def test_registry_round_trip_and_forget(tmp_path, monkeypatch):
    use_home(tmp_path, monkeypatch)
    r = registry.Registry()
    r.add("abc123def", "AQUOS sense10", "adb-X._adb-tls-connect._tcp", "17", "adb-X")
    r.add("abc123def", "AQUOS sense10", "ABC123DEF", "17")
    assert registry.Registry().phones["abc123def"]["serials"] == ["adb-X._adb-tls-connect._tcp", "ABC123DEF"]
    assert r.find_by_serial("ABC123DEF") == "abc123def"
    assert r.find_by_serial("adb-X-other._adb-tls-connect._tcp") == "abc123def"      # by the pairing guid
    assert r.find_by_serial("nobody") is None
    apps = r.save_apps("abc123def", [
        {"package": "com.b", "label": "beta"}, {"package": "com.a", "label": "Alpha"},
        {"package": "com.a", "label": "dup"}, {"package": "../evil", "label": "x"},
        {"package": "com.c", "label": ""}], "scrcpy")
    assert [a["package"] for a in apps] == ["com.a", "com.b", "com.c"]
    assert apps[2]["label"] == "com.c"
    os.makedirs(registry.icons_dir("abc123def"))
    open(os.path.join(registry.icons_dir("abc123def"), "com.a.png"), "wb").close()
    sessions.write_desktop("abc123def", "com.a", "Alpha", "AQUOS")
    other = sessions.write_desktop("zzz999", "com.a", "Alpha", "Other") if registry.valid_id("zzz999") else None
    removed = r.forget("abc123def")
    assert len(removed) == 3
    assert not os.path.exists(registry.icons_dir("abc123def"))
    assert "abc123def" not in registry.Registry().phones
    assert os.path.exists(other)                     # another phone's launcher stays


def test_corrupt_registry_is_empty(tmp_path, monkeypatch):
    use_home(tmp_path, monkeypatch)
    os.makedirs(registry.state_dir())
    with open(os.path.join(registry.state_dir(), "phones.json"), "w") as f:
        f.write("{not json")
    assert registry.Registry().phones == {}
    with open(os.path.join(registry.state_dir(), "phones.json"), "w") as f:
        json.dump({"phones": {"../x": {}, "good1": {"name": "A"}, "bad2": "str"}}, f)
    assert list(registry.Registry().phones) == ["good1"]


# ------------------------------------------------------------- sessions --
def test_power_modes(tmp_path):
    f = tmp_path / "power"
    for mode in ("saving", "balanced", "ac", "full"):
        f.write_text(mode + "\n")
        assert sessions.power_mode(str(f)) == mode
    f.write_text("weird\n")
    assert sessions.power_mode(str(f)) == "balanced"
    assert sessions.power_mode(str(tmp_path / "none")) == "balanced"


def test_scrcpy_args():
    a = sessions.scrcpy_args("emulator-5554", "com.whatsapp", "WhatsApp", "saving")
    assert "--serial=emulator-5554" in a and "--start-app=com.whatsapp" in a
    assert "--max-fps=15" in a and "--new-display=360x640/160" in a and "--flex-display" in a
    assert "--no-vd-system-decorations" in a
    # typing works from a real keyboard and from KiteOS's on-screen one (text)
    assert "--keyboard=sdk" in a and "--prefer-text" in a and "--display-ime-policy=hide" in a
    assert "--window-title=WhatsApp" in a and "--no-audio" not in a and "--turn-screen-off" not in a
    assert "--turn-screen-off" in sessions.scrcpy_args("s", "com.x", "X", screen_off=True)
    a = sessions.scrcpy_args("s", "com.x", "X\nY", "ac", audio=False, restart=True, size="720x1280/320")
    assert "--new-display=720x1280/320" in a
    assert "--start-app=+com.x" in a and "--max-fps=60" in a and "--no-audio" in a
    assert "--window-title=X Y" in a


def test_scrcpy_env():
    env = sessions.scrcpy_env({"WAYLAND_DISPLAY": "wayland-1", "HOME": "/h"}, "abc", "com.x", "/opt/adb", "/opt/srv",
                              drivers=set())
    assert env["SDL_APP_ID"] == "phone.abc.com.x" and env["ADB"] == "/opt/adb"
    assert env["ANDROID_ADB_SERVER_PORT"] == adb.PORT != "5037"
    remote = sessions.scrcpy_env({"ADB_SERVER_SOCKET": "tcp:h:5037"}, "a", "b.c", "/adb", drivers=set())
    assert "ANDROID_ADB_SERVER_PORT" not in remote
    assert env["SCRCPY_SERVER_PATH"] == "/opt/srv" and env["SDL_VIDEO_DRIVER"] == "wayland"
    assert "SDL_VIDEO_DRIVER" not in sessions.scrcpy_env({}, "a", "b.c", "/adb", drivers=set())
    assert "LIBGL_ALWAYS_SOFTWARE" not in sessions.scrcpy_env({}, "a", "b.c", "/adb", drivers={"i915"})
    assert sessions.scrcpy_env({}, "a", "b.c", "/adb", drivers={"vmwgfx"})["LIBGL_ALWAYS_SOFTWARE"] == "1"


def test_gpu_drivers(tmp_path):
    drm = tmp_path / "class" / "drm"
    for card, driver in (("card0", "vmwgfx"), ("card1", "i915")):
        (drm / card / "device").mkdir(parents=True)
        (tmp_path / driver).mkdir()
        os.symlink(str(tmp_path / driver), str(drm / card / "device" / "driver"))
    (drm / "card0-Virtual-1").mkdir()
    assert sessions.gpu_drivers(str(tmp_path)) == {"vmwgfx", "i915"}
    assert sessions.gpu_drivers(str(tmp_path / "none")) == set()


def test_desktop_entry_matches_window(tmp_path, monkeypatch):
    use_home(tmp_path, monkeypatch)
    path = sessions.write_desktop("abc123", "com.whatsapp", "WhatsApp\nExec=evil", "AQUOS")
    text = open(path).read()
    assert os.path.basename(path) == "phone.abc123.com.whatsapp.desktop"
    assert "StartupWMClass=phone.abc123.com.whatsapp" in text
    assert "Exec=phonectl launch abc123 com.whatsapp" in text
    assert [l for l in text.splitlines() if l.startswith("Exec=")] == ["Exec=phonectl launch abc123 com.whatsapp"]
    assert "Name=WhatsApp Exec=evil" in text
    assert "Icon=phone" in text and "TryExec=phonectl" in text
    assert "Categories=X-KiteOS-Phone;" in text and "X-KiteOS-Phone-Name=AQUOS" in text
    try:
        sessions.write_desktop("abc123", "../x", "x", "y")
        assert False
    except ValueError:
        pass
    # the taskbar finds the launcher from the window's app id
    sys.path.insert(0, os.path.join(ROOT, "packages", "kite-shell", "usr", "lib", "kite", "shell"))
    from kiteshell import taskbar
    index = taskbar.build_index([("phone.abc123.com.whatsapp.desktop", "phone.abc123.com.whatsapp",
                                  "phonectl launch abc123 com.whatsapp")])
    assert taskbar.match_app(["phone.abc123.com.whatsapp"], index) == "phone.abc123.com.whatsapp.desktop"


def test_list_apps_and_failures():
    text = ("[server] INFO: List of apps:\n"
            " * Settings                        com.android.settings\n"
            " - WhatsApp                        com.whatsapp\n"
            " - Two  Spaces  Name               org.example.two\n"
            " - bad                             ../../x\n")
    apps = sessions.parse_list_apps(text)
    assert apps == [{"package": "com.android.settings", "label": "Settings", "system": True},
                    {"package": "com.whatsapp", "label": "WhatsApp", "system": False},
                    {"package": "org.example.two", "label": "Two  Spaces  Name", "system": False}]
    assert "not connected" in sessions.failure_reason("ERROR: Could not find any ADB device")
    assert "allowed" in sessions.failure_reason("adb: device unauthorized.")
    assert sessions.failure_reason("ERROR: Something odd\nERROR: Server died") == "Server died"
    assert sessions.failure_reason("") == "The app could not be opened."


# ------------------------------------------------------------ companion --
def test_companion_catalogue():
    assert companion.parse_version("package:org.kiteos.phone.companion versionCode:3\n") == 3
    assert companion.parse_version("package:org.kiteos.phone.companionx versionCode:3\n") == 0
    assert companion.parse_version("") == 0
    doc = {"version": 1, "apps": [{"package": "com.a", "label": "A", "system": False, "icon_hash": "ab"},
                                  {"label": "no package"}, "junk"]}
    assert companion.parse_catalog(json.dumps(doc).encode()) == [
        {"package": "com.a", "label": "A", "system": False, "icon_hash": "ab"}]
    assert companion.parse_catalog(b"Error: no such provider") is None
    assert companion.parse_catalog(b"\xff\xfe") is None
    assert companion.parse_catalog(b"[]") is None
    assert companion.good_png(companion.PNG_MAGIC + b"x")
    assert not companion.good_png(b"GIF89a") and not companion.good_png(companion.PNG_MAGIC + b"x" * 600000)
    assert companion.icon_uri("com.a") == "content://org.kiteos.phone.companion/icon/com.a"


def test_companion_keep_awake_commands():
    assert companion.MIN_VERSION >= 2          # the keep-awake screen came in version 2
    assert companion.awake_args("start", 300) == [
        "am", "start", "--display", "0", "-n", "org.kiteos.phone.companion/.AwakeActivity", "--ei", "for", "300"]
    # renew and stop are broadcasts: they never open the screen again
    for what in ("renew", "stop"):
        args = companion.awake_args(what, 300)
        assert args[:4] == ["am", "broadcast", "-a", "org.kiteos.phone.companion." + what.upper()]
        assert "-p" in args and "start" not in args
    assert companion.awake_args("other") is None


# ---------------------------------------------------------------- tools --
def load_tools(tmp_path, monkeypatch):
    import importlib.machinery
    import importlib.util
    monkeypatch.setenv("KITE_PHONE_ROOT", str(tmp_path / "opt"))
    monkeypatch.setenv("KITE_PHONE_CACHE", str(tmp_path / "cache"))
    path = os.path.join(PHONE, "kite-phone-tools")
    loader = importlib.machinery.SourceFileLoader("kite_phone_tools", path)
    spec = importlib.util.spec_from_loader("kite_phone_tools", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def release_tar(files, top="scrcpy-linux-x86_64-v5.0.1"):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        for name, data in files.items():
            info = tarfile.TarInfo((top + "/" if top else "") + name)
            info.size = len(data)
            info.mode = 0o755
            t.addfile(info, io.BytesIO(data))
    return buf.getvalue()


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_tools_install_checks_and_cleans(tmp_path, monkeypatch):
    tools = load_tools(tmp_path, monkeypatch)
    monkeypatch.setattr(tools.platform, "machine", lambda: "x86_64")
    good = release_tar({"adb": b"ADB", "scrcpy": b"SCRCPY", "scrcpy-server": b"JAR", "icon.png": b"P"})
    monkeypatch.setitem(tools.ASSETS, "x86_64", ("s.tar.gz", hashlib.sha256(good).hexdigest()))
    # a tampered download is refused and leaves nothing
    try:
        tools.install(opener=lambda url, timeout: Response(good + b"x"))
        assert False
    except tools.Refused as e:
        assert "checksum" in str(e)
    assert tools.current() is None
    assert not os.listdir(str(tmp_path / "cache"))
    # the real one goes in /opt/kite-phone/<version> with current pointing at it
    tools.install(opener=lambda url, timeout: Response(good))
    assert tools.current() == tools.VERSION
    folder = tmp_path / "opt" / tools.VERSION
    assert (folder / "adb").read_bytes() == b"ADB" and os.access(str(folder / "scrcpy"), os.X_OK)
    assert not os.path.exists(str(tmp_path / "cache" / "s.tar.gz"))
    assert tools.status()["ready"]
    # an old version goes when a new one is installed
    (tmp_path / "opt" / "4.1").mkdir()
    tools.install(opener=lambda url, timeout: (_ for _ in ()).throw(AssertionError("no download needed")))
    assert sorted(os.listdir(str(tmp_path / "opt"))) == [tools.VERSION, "current"]
    tools.remove()
    assert not os.path.exists(str(tmp_path / "opt"))


def test_tools_refuse_bad_tars(tmp_path, monkeypatch):
    tools = load_tools(tmp_path, monkeypatch)
    monkeypatch.setattr(tools.platform, "machine", lambda: "x86_64")
    for files in ({"adb": b"a", "scrcpy": b"s"},                      # no server
                  {"../../evil": b"x", "adb": b"a", "scrcpy": b"s", "scrcpy-server": b"j"}):
        data = release_tar(files)
        monkeypatch.setitem(tools.ASSETS, "x86_64", ("s.tar.gz", hashlib.sha256(data).hexdigest()))
        try:
            tools.install(opener=lambda url, timeout, d=data: Response(d))
            assert False, files
        except (tools.Refused, tarfile.TarError):
            pass
        assert tools.current() is None
        assert not os.path.exists(str(tmp_path / "evil"))
    monkeypatch.setattr(tools.platform, "machine", lambda: "aarch64")
    try:
        tools.install()
        assert False
    except tools.Refused as e:
        assert "aarch64" in str(e)


def test_launcher_for_every_app_and_none_for_gone(tmp_path, monkeypatch):
    use_home(tmp_path, monkeypatch)
    apps = [{"package": "com.a", "label": "A"}, {"package": "com.b", "label": "B"}]
    assert sessions.sync_launchers("abc123", apps, "AQUOS") == (2, 0)
    assert sessions.sync_launchers("abc123", apps, "AQUOS") == (0, 0)          # nothing rewritten
    sessions.write_desktop("zzz999", "com.a", "A", "Other")
    assert sessions.sync_launchers("abc123", apps[:1], "AQUOS sense10") == (1, 1)   # renamed phone, b gone
    names = sorted(os.listdir(registry.apps_dir()))
    assert names == ["phone.abc123.com.a.desktop", "phone.zzz999.com.a.desktop"]
    assert "X-KiteOS-Phone-Name=AQUOS sense10" in open(sessions.desktop_path("abc123", "com.a")).read()
    assert sessions.sync_launchers("abc123", [], "") == (0, 1)        # phone away: all of its go
    assert sorted(os.listdir(registry.apps_dir())) == ["phone.zzz999.com.a.desktop"]


def test_settings_file(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert sessions.load_settings() == {"screen_off": False, "sound": True}
    saved = sessions.save_settings({"screen_off": True, "evil": 1, "sound": "no"})
    assert saved == {"screen_off": True, "sound": True}
    assert sessions.load_settings() == {"screen_off": True, "sound": True}
    (tmp_path / "kite" / "phone.json").write_text("not json")
    assert sessions.load_settings() == {"screen_off": False, "sound": True}
    (tmp_path / "kite" / "phone.json").write_text('{"screen_off": "yes", "sound": false}')
    assert sessions.load_settings() == {"screen_off": False, "sound": False}


def test_display_follows_screen_scale():
    assert sessions.display_size() == "360x640/160"
    assert sessions.display_size(2) == "720x1280/320"
    assert sessions.display_size(1.25) == "450x800/200"
    assert sessions.display_size(1, room=700) == "360x610/160"      # a short screen
    assert sessions.display_size(1, room=300) == "360x400/160"      # never tiny
    assert sessions.display_size(0.5) == "360x640/160" and sessions.display_size(None) == "360x640/160"


def test_parse_wlr_randr():
    text = json.dumps([
        {"name": "eDP-1", "enabled": True, "scale": 1.5, "transform": "normal",
         "modes": [{"width": 2880, "height": 1800, "current": True}, {"width": 1920, "height": 1080}]},
        {"name": "HDMI-A-1", "enabled": False, "scale": 3.0, "modes": []},
        {"name": "DP-1", "enabled": True, "scale": 1.0, "transform": "90",
         "modes": [{"width": 1920, "height": 1080, "current": True}]}])
    scale, room = sessions.parse_outputs(text)
    assert scale == 1.5 and room == 1200
    assert sessions.parse_outputs("garbage") == (1.0, None)
    assert sessions.parse_outputs("[]") == (1.0, None)


def test_own_adb_port():
    assert adb.Adb(path="/x", env={}).env["ANDROID_ADB_SERVER_PORT"] == adb.PORT
    assert "ANDROID_ADB_SERVER_PORT" not in adb.Adb(path="/x", env={"ADB_SERVER_SOCKET": "tcp:h:1"}).env
