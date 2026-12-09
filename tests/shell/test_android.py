"""KiteOS Android Subsystem (packages/kite-android): pins, shared folders,
graphics by detection, launchers, the freeze-then-stop rule, Waydroid's
config, downloads, the root helper's folder safety, kite-update's backports
source and the parts of other packages it touches. No Waydroid, GTK or
network needed."""
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PKG = os.path.join(ROOT, "packages", "kite-android")
LIB = os.path.join(PKG, "usr", "lib", "kite", "android")
sys.path.insert(0, LIB)

from kiteandroid import gpu, helper, launchers, lifecycle, paths, pins, shares  # noqa: E402


def load_script(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------ pins --
def test_pins_shipped_are_complete():
    p = pins.load(os.path.join(PKG, "usr", "share", "kite", "android", "images.conf"))
    for variant in pins.VARIANTS:
        w = pins.wanted(p, variant)
        assert w["system"]["url"].startswith("https://") and len(w["system"]["sha256"]) == 64
        assert w["vendor"]["size"] > 100_000_000
    # Android only is the smaller download
    assert pins.download_size(p, "VANILLA") < pins.download_size(p, "GAPPS")


def test_pins_pending_fdroid_is_skipped():
    p = {"FDROID_URL": "https://f-droid.org/x.apk", "FDROID_SHA256": "PENDING"}
    assert pins.item(p, "FDROID") is None


def test_pins_installed_and_update(tmp_path):
    sha = lambda c: c * 64  # noqa: E731
    p = {"SYSTEM_VANILLA_URL": "https://a/s", "SYSTEM_VANILLA_SHA256": sha("a"), "SYSTEM_VANILLA_SIZE": "10",
         "SYSTEM_VANILLA_DATE": "2026-09-27", "VENDOR_URL": "https://a/v", "VENDOR_SHA256": sha("b"),
         "VENDOR_SIZE": "5", "ANDROID_NAME": "Android 13 (LineageOS 20)"}
    path = str(tmp_path / "installed.json")
    assert pins.installed(path) is None
    have = pins.save_installed("VANILLA", pins.wanted(p, "VANILLA"), path)
    assert pins.installed(path) == have
    assert not pins.update_available(p, have)
    assert pins.describe(p, have) == "Android 13 (LineageOS 20), Android only, 27 September 2026"
    p["SYSTEM_VANILLA_SHA256"] = sha("c")
    assert pins.update_available(p, have)
    with pytest.raises(ValueError):
        pins.wanted(p, "GAPPS")          # no pin for it


# ----------------------------------------------------------- shared folders --
def test_shares_default_on_and_user_dirs(tmp_path):
    home = str(tmp_path)
    (tmp_path / ".config").mkdir()
    (tmp_path / ".config" / "user-dirs.dirs").write_text(
        'XDG_DOWNLOAD_DIR="$HOME/Unduhan"\nXDG_MUSIC_DIR="$HOME"\nXDG_VIDEOS_DIR="/srv/videos"\n')
    dirs = shares.user_dirs(home)
    assert dirs["DOWNLOAD"] == os.path.join(home, "Unduhan")
    assert dirs["MUSIC"] == os.path.join(home, "Music")         # "$HOME" = turned off: the usual folder
    assert dirs["VIDEOS"] == "/srv/videos"
    assert shares.shared({}) == {k: True for k in shares.KEYS}
    # only folders inside the home folder are ever shared
    plan = shares.plan(home, {"shares": {"pictures": False}})
    keys = [k for k, _f, _a in plan]
    assert "videos" not in keys and "pictures" not in keys
    assert ("download", os.path.join(home, "Unduhan"), "Download") in plan
    assert dict((k, a) for k, _f, a in shares.plan(home, {})).get("videos") is None


def test_shares_android_names():
    names = {k: a for k, _x, _d, a, _l in shares.FOLDERS}
    assert names == {"download": "Download", "pictures": "Pictures", "documents": "Documents",
                     "music": "Music", "videos": "Movies"}


def test_shares_settings_round_trip(tmp_path):
    path = str(tmp_path / "kite" / "android.json")
    shares.save_settings({"shares": {"music": False}}, path)
    assert shares.shared(shares.load_settings(path))["music"] is False


# ----------------------------------------------------------------- gpu --
def fake_drm(root, nodes):
    for name, driver, boot in nodes:
        dev = root / "devices" / name
        (dev / "drv").mkdir(parents=True)
        (root / "drivers" / driver).mkdir(parents=True, exist_ok=True)
        os.symlink(str(root / "drivers" / driver), str(dev / "driver"))
        (dev / "boot_vga").write_text("1\n" if boot else "0\n")
        node = root / "class" / "drm" / name
        node.mkdir(parents=True)
        os.symlink(str(dev), str(node / "device"))


def test_gpu_vmware_draws_in_software(tmp_path):
    fake_drm(tmp_path, [("renderD128", "vmwgfx", True)])
    c = gpu.choose(str(tmp_path))
    assert c == {"drm_device": None, "properties": gpu.SOFTWARE_PROPS}


def test_gpu_two_chips_prefers_the_screens(tmp_path):
    fake_drm(tmp_path, [("renderD128", "amdgpu", False), ("renderD129", "i915", True)])
    assert gpu.choose(str(tmp_path)) == {"drm_device": "/dev/dri/renderD129", "properties": {}}


def test_gpu_nvidia_beside_intel(tmp_path):
    fake_drm(tmp_path, [("renderD128", "nvidia", True), ("renderD129", "i915", False)])
    assert gpu.choose(str(tmp_path))["drm_device"] == "/dev/dri/renderD129"


def test_gpu_none(tmp_path):
    assert gpu.choose(str(tmp_path))["properties"] == gpu.SOFTWARE_PROPS


# ------------------------------------------------------------ launchers --
def waydroid_launcher(folder, pkg, name, icons, hidden=False):
    text = ("[Desktop Entry]\nType=Application\nName=%s\nExec=waydroid app launch %s\nIcon=%s\n"
            "Categories=X-WayDroid-App;\n%s\n[Desktop Action app-settings]\nName=App Settings\n"
            % (name, pkg, os.path.join(icons, pkg + ".png"), "NoDisplay=true\n" if hidden else ""))
    (folder / ("waydroid.%s.desktop" % pkg)).write_text(text)


def test_launchers_sync(tmp_path):
    private, target, icons = tmp_path / "p", tmp_path / "apps", tmp_path / "icons"
    for d in (private, target, icons):
        d.mkdir()
    (icons / "org.fdroid.fdroid.png").write_bytes(b"png")
    waydroid_launcher(private, "org.fdroid.fdroid", "F-Droid", str(icons))
    waydroid_launcher(private, "com.android.settings", "Settings", str(icons), hidden=True)
    (private / "waydroid.bad name.desktop").write_text("[Desktop Entry]\nName=x\n")
    (target / "waydroid.com.example.mine.desktop").write_text("[Desktop Entry]\nName=Mine\n")   # not ours
    written, removed = launchers.sync(str(private), str(target), str(icons))
    assert sorted(written) == ["com.android.settings", "org.fdroid.fdroid"] and removed == []
    text = (target / "waydroid.org.fdroid.fdroid.desktop").read_text()
    assert "Exec=androidctl open org.fdroid.fdroid" in text
    assert "StartupWMClass=waydroid.org.fdroid.fdroid" in text
    assert "Icon=" + str(icons / "org.fdroid.fdroid.png") in text
    assert "X-KiteOS-Android=true" in text and "NoDisplay" not in text
    assert "NoDisplay=true" in (target / "waydroid.com.android.settings.desktop").read_text()
    assert "Icon=waydroid" in (target / "waydroid.com.android.settings.desktop").read_text()
    # nothing changed: nothing written
    assert launchers.sync(str(private), str(target), str(icons)) == ([], [])
    # an app uninstalled: its launcher goes; someone's own file stays
    os.unlink(str(private / "waydroid.org.fdroid.fdroid.desktop"))
    assert launchers.sync(str(private), str(target), str(icons)) == ([], ["org.fdroid.fdroid"])
    assert (target / "waydroid.com.example.mine.desktop").exists()
    launchers.remove_all(str(target))
    assert sorted(os.listdir(str(target))) == ["waydroid.com.example.mine.desktop"]


def test_launchers_never_use_a_foreign_icon(tmp_path):
    private, icons = tmp_path / "p", tmp_path / "icons"
    private.mkdir()
    icons.mkdir()
    (private / "waydroid.a.b.desktop").write_text("[Desktop Entry]\nName=Line\\nbreak\nIcon=/etc/shadow\n")
    app = launchers.list_apps(str(private), str(icons))[0]
    assert app["icon"] == "waydroid"
    assert "Name=a b\n" in launchers.render(dict(app, name=launchers.clean_text("a\nb")))


def test_launcher_names_match_window_ids():
    assert launchers.package_of("waydroid.org.mozilla.fenix.desktop") == "org.mozilla.fenix"
    assert launchers.package_of("phone.abc.org.mozilla.fenix.desktop") is None
    assert lifecycle.package_of("waydroid.org.mozilla.fenix") == "org.mozilla.fenix"


# ------------------------------------------------------------ lifecycle --
def test_lifecycle_windows_and_steps():
    views = [{"app-id": "waydroid.org.fdroid.fdroid", "pid": 10, "role": "toplevel"},
             {"app-id": "waydroid.org.fdroid.fdroid", "pid": 99, "role": "toplevel"},   # the splash
             {"app-id": "Waydroid", "pid": 10, "role": "toplevel"},
             {"app-id": "org.kiteos.Files", "pid": 5, "role": "toplevel"},
             {"app-id": "waydroid.x.y", "pid": 10, "role": "desktop-environment"}]
    assert len(lifecycle.android_windows(views, ignore_pids=[99])) == 2
    assert lifecycle.next_step("running", 0, False) == "arm-freeze"
    assert lifecycle.next_step("running", 1, False) == "cancel"
    assert lifecycle.next_step("frozen", 1, False) == "thaw"
    assert lifecycle.next_step("frozen", 0, True) == "thaw"            # an app is being opened
    assert lifecycle.next_step("frozen", 0, False) is None             # the stop timer runs
    assert lifecycle.next_step("starting", 0, False) is None


def test_lifecycle_power_modes(tmp_path):
    f = tmp_path / "power"
    f.write_text("saving\n")
    assert lifecycle.power_mode(str(f)) == "saving"
    assert lifecycle.stop_after("saving") == 60
    assert lifecycle.stop_after("balanced") == lifecycle.STOP_AFTER == 300
    f.write_text("nonsense")
    assert lifecycle.power_mode(str(f)) == "balanced"
    assert lifecycle.FREEZE_AFTER == 10


def test_lifecycle_density():
    assert lifecycle.grid_unit(1.0) == 8          # 160 dpi
    assert lifecycle.grid_unit(1.25) == 10        # 200 dpi, as KiteOS Phone
    assert lifecycle.grid_unit(0.5) == 8
    out = json.dumps([{"enabled": True, "scale": 1.25}, {"enabled": False, "scale": 2}])
    assert lifecycle.parse_outputs(out) == 1.25
    assert lifecycle.parse_outputs("not json") == 1.0


# ------------------------------------------------------ helper: config --
def test_configure_keeps_other_settings(tmp_path):
    cfg = tmp_path / "waydroid.cfg"
    cfg.write_text("[waydroid]\narch = x86_64\ndrm_device = /dev/dri/renderD130\n\n"
                   "[properties]\npersist.waydroid.width = 1200\nro.hardware.egl = swiftshader\n")
    fake_drm(tmp_path / "sys", [("renderD128", "i915", True)])
    choice = helper.configure(str(cfg), str(tmp_path / "sys"))
    text = cfg.read_text()
    assert choice["drm_device"] == "/dev/dri/renderD128"
    assert "persist.waydroid.multi_windows = true" in text
    assert "persist.waydroid.suspend = false" in text
    assert "persist.waydroid.width = 1200" in text         # someone's own: kept
    assert "swiftshader" not in text                       # ours, not needed on Intel: gone
    assert "drm_device = /dev/dri/renderD128" in text and "arch = x86_64" in text


def test_configure_vmware(tmp_path):
    cfg = tmp_path / "waydroid.cfg"
    cfg.write_text("[waydroid]\ndrm_device = /dev/dri/renderD128\n")
    fake_drm(tmp_path / "sys", [("renderD128", "vmwgfx", True)])
    helper.configure(str(cfg), str(tmp_path / "sys"))
    text = cfg.read_text()
    assert "ro.hardware.egl = swiftshader" in text and "ro.hardware.gralloc = default" in text
    assert "drm_device" not in text


# ---------------------------------------------------- helper: downloads --
class FakeResponse(io.BytesIO):
    def __init__(self, data, status=200):
        super().__init__(data)
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_download_resumes_and_checks(tmp_path, capsys):
    data = b"x" * 3000 + b"y" * 2000
    item = {"url": "https://example/x.zip", "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    dest = str(tmp_path / "x.zip")
    with open(dest + ".part", "wb") as f:
        f.write(data[:3000])
    asked = []

    def opener(req, timeout=0):
        asked.append(req.get_header("Range"))
        return FakeResponse(data[3000:], status=206)

    assert helper.download(item, dest, "system", opener) == dest
    assert asked == ["bytes=3000-"] and open(dest, "rb").read() == data
    # there already with the right checksum: not fetched again
    assert helper.download(item, dest, "system", lambda *a, **k: pytest.fail("fetched")) == dest
    lines = [json.loads(x) for x in capsys.readouterr().out.splitlines()]
    assert lines[0]["step"] == "download" and lines[0]["done"] == 5000


def test_download_damaged(tmp_path):
    item = {"url": "https://example/x.zip", "size": 4, "sha256": "0" * 64}
    with pytest.raises(helper.Failure):
        helper.download(item, str(tmp_path / "x.zip"), "vendor", lambda *a, **k: FakeResponse(b"abcd"))
    assert not os.path.exists(str(tmp_path / "x.zip.part"))


def test_space_needed():
    want = {"system": {"size": 1_000_000_000}, "vendor": {"size": 200_000_000}}
    assert helper.needed_bytes(want) == int(1_200_000_000 * 3.5)


# ------------------------------------------------ helper: folder safety --
@pytest.mark.skipif(not hasattr(os, "O_PATH"), reason="Linux only")
def test_open_dir_refuses_links(tmp_path):
    base = tmp_path / "data"
    (base / "media" / "0").mkdir(parents=True)
    os.symlink("/etc", str(base / "media" / "0" / "Download"))
    with pytest.raises(OSError):
        helper.open_dir_nofollow(str(base), ["media", "0", "Download"])
    fd = helper.open_dir_nofollow(str(base), ["media", "0", "Pictures"],
                                  make=(os.getuid(), os.getgid(), 0o770))
    os.close(fd)
    assert (base / "media" / "0" / "Pictures").is_dir()
    with pytest.raises(helper.Failure):
        helper.open_dir_nofollow(str(base), ["media", ".."])


def test_mounts_below(tmp_path):
    info = tmp_path / "mountinfo"
    info.write_text("36 35 0:1 / /home/k/.local/share/kite/android/waydroid/data/media/0/Music rw - fuse x rw\n"
                    "37 35 0:2 / /home/k/.local/share/kite/android/waydroid/data/media/0 rw - ext4 y rw\n"
                    "38 35 0:3 / /home/k/Music rw - ext4 z rw\n")
    got = helper.mounts_below("/home/k/.local/share/kite/android", str(info))
    assert got == ["/home/k/.local/share/kite/android/waydroid/data/media/0/Music",
                   "/home/k/.local/share/kite/android/waydroid/data/media/0"]


def test_prepare_never_mounts_and_share_needs_android(tmp_path, monkeypatch, capsys):
    """Folders mounted before Android starts are invisible to Android 13's
    apps (VM, 2026-12-09): prepare only clears, share mounts once it runs."""
    ran, unmounted = [], []
    monkeypatch.setattr(helper.subprocess, "run", lambda cmd, **k: ran.append(cmd))
    monkeypatch.setattr(helper, "unmount_shares", lambda home: unmounted.append(home))
    helper.prepare(1000, 1000, str(tmp_path))
    assert ran == [] and unmounted == [str(tmp_path)]
    assert json.loads(capsys.readouterr().out) == {"step": "prepared"}
    monkeypatch.setattr(helper, "container_pid", lambda: None)
    with pytest.raises(helper.Failure):
        helper.share(1000, 1000, str(tmp_path), wait=0)
    assert ran == []


def test_helper_needs_pkexec(monkeypatch):
    monkeypatch.delenv("PKEXEC_UID", raising=False)
    monkeypatch.delenv("SUDO_UID", raising=False)
    with pytest.raises(helper.Failure):
        helper.caller()
    monkeypatch.setenv("PKEXEC_UID", "0")
    with pytest.raises(helper.Failure):
        helper.caller()


def test_helper_rejects_unknown_commands(capsys):
    assert helper.main_setup(["kite-android-setup", "install", "../../etc"]) == 2
    assert helper.main_run(["kite-android-run", "rm", "-rf"]) == 2


def test_paths_private_home(tmp_path):
    assert paths.private_home(str(tmp_path)) == os.path.join(str(tmp_path), ".local", "share", "kite", "android")
    assert paths.media_dir(str(tmp_path)).endswith(os.path.join("waydroid", "data", "media", "0"))


# -------------------------------------------------------- kite-update --
@pytest.fixture
def kite_update(tmp_path, monkeypatch):
    monkeypatch.setenv("KITE_APT_SOURCES", str(tmp_path / "sources.list.d"))
    monkeypatch.setenv("KITE_APT_PREFERENCES", str(tmp_path / "preferences.d"))
    monkeypatch.setenv("KITE_OS_RELEASE", str(tmp_path / "os-release"))
    monkeypatch.setenv("KITE_EXTRAS_STATE", str(tmp_path / "extras"))
    (tmp_path / "os-release").write_text('PRETTY_NAME="Debian GNU/Linux 13"\nVERSION_CODENAME=trixie\n')
    (tmp_path / "sources.list.d").mkdir()
    (tmp_path / "sources.list.d" / "debian.sources").write_text(
        "Types: deb\nURIs: http://kartolo.sby.datautama.net.id/debian/\nSuites: trixie trixie-updates\n"
        "Components: main\n\nTypes: deb\nURIs: http://security.debian.org/debian-security/\n"
        "Suites: trixie-security\nComponents: main\n")
    return load_script("ku_android", os.path.join(ROOT, "packages", "kite-system", "usr", "bin", "kite-update"))


def test_kite_update_backports_only_for_android(kite_update, tmp_path):
    ku = kite_update
    assert "kite-android" in ku.EXTRAS and "kite-phone" in ku.EXTRAS
    assert ku.debian_codename() == "trixie"
    assert ku.debian_mirror() == "http://kartolo.sby.datautama.net.id/debian"
    assert ku.write_backports("kite-phone")               # nothing to do for it
    assert not (tmp_path / "sources.list.d" / "kite-backports.sources").exists()
    assert ku.write_backports("kite-android")
    source = (tmp_path / "sources.list.d" / "kite-backports.sources").read_text()
    assert "Suites: trixie-backports" in source and "kartolo" in source
    assert "Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg" in source
    prefs = (tmp_path / "preferences.d" / "kite-backports").read_text()
    first, second = prefs.split("\n\n")
    # the named packages first, then nothing else from backports at all
    assert "Package: waydroid python3-gbinder libgbinder* libglibutil*" in first and "Priority: 500" in first
    assert "Package: *" in second and "Pin-Priority: -1" in second
    ku.remove_backports("kite-android")
    assert os.listdir(str(tmp_path / "preferences.d")) == []
    assert sorted(os.listdir(str(tmp_path / "sources.list.d"))) == ["debian.sources"]


def test_kite_update_uses_backports_already_there(kite_update, tmp_path):
    """Debian's installer settings put trixie-backports in sources.list: then
    only the pin is written, and the person's own backports stay usable."""
    ku = kite_update
    (tmp_path / "sources.list").write_text(
        "deb http://deb.debian.org/debian trixie main\n"
        "deb http://deb.debian.org/debian trixie-backports main non-free-firmware\n")
    assert ku.has_suite("trixie-backports")
    assert ku.write_backports("kite-android")
    assert not (tmp_path / "sources.list.d" / "kite-backports.sources").exists()
    prefs = (tmp_path / "preferences.d" / "kite-backports").read_text()
    assert "Pin-Priority: 500" in prefs and "Package: *" not in prefs
    ku.remove_backports("kite-android")
    assert not (tmp_path / "preferences.d" / "kite-backports").exists()


def test_kite_update_backports_turned_off_counts_as_none(kite_update, tmp_path):
    (tmp_path / "sources.list.d" / "extra.sources").write_text(
        "Types: deb\nURIs: http://deb.debian.org/debian\nSuites: trixie-backports\nComponents: main\n"
        "Enabled: no\n\nTypes: deb\nURIs: http://deb.debian.org/debian\nSuites: trixie\nComponents: main\n")
    (tmp_path / "sources.list").write_text("# deb http://deb.debian.org/debian trixie-backports main\n")
    assert not kite_update.has_suite("trixie-backports")
    (tmp_path / "sources.list.d" / "extra.sources").write_text(
        "Types: deb\nURIs: http://deb.debian.org/debian\nSuites: trixie trixie-backports\nComponents: main\n")
    assert kite_update.has_suite("trixie-backports")


def test_kite_update_purges_only_what_it_added(kite_update, monkeypatch):
    ku = kite_update
    added = ku.remember_added("kite-android", {"bash", "kite-shell"},
                              {"bash", "kite-shell", "kite-android", "waydroid", "lxc", "bindfs"})
    assert added == ["bindfs", "lxc", "waydroid"]
    ran = []

    def fake_run(cmd, capture=False):
        ran.append(cmd)
        out = ""
        if cmd[:2] == ["apt-mark", "showauto"]:
            out = "waydroid\nlxc\n"                 # bindfs: the person installed it by hand since
        elif cmd[0] == "dpkg-query":
            out = "ii  waydroid\nii  lxc\nii  bindfs\n"
        elif cmd[:3] == ["apt-get", "-s", "-q"]:
            out = "Remv waydroid [1.6.3]\nRemv lxc [1:6.0.4]\n"
        return ku.subprocess.CompletedProcess(cmd, 0, stdout=out)

    monkeypatch.setattr(ku, "run", fake_run)
    assert ku.purge_added("kite-android") == 0
    assert ran[-1][:2] == ["apt-get", "purge"] and ran[-1][-2:] == ["lxc", "waydroid"]
    assert not os.path.exists(ku.added_file("kite-android"))


# ------------------------------------------------ other packages it touches --
def test_app_centre_offers_it():
    text = open(os.path.join(ROOT, "packages", "kite-storage", "usr", "bin", "kite-app-centre"),
                encoding="utf-8").read()
    assert '("kite-android", "KiteOS Android Subsystem"' in text
    assert '"kite-android": "Android, every Android app' in text      # Remove says what goes


def test_not_on_the_iso():
    build = open(os.path.join(ROOT, "build.sh"), encoding="utf-8").read()
    assert "rm -f live/config/packages.chroot/kite-android_*.deb" in build


def test_kite_phone_ignores_waydroid():
    sys.path.insert(0, os.path.join(ROOT, "packages", "kite-phone", "usr", "lib", "kite", "phone"))
    from kitephone import adb
    devs = adb.parse_devices("List of devices attached\n"
                             "192.168.240.112:5555 device product:lineage_waydroid_x86_64 "
                             "model:WayDroid_x86_64_Device device:waydroid_x86_64 transport_id:2\n"
                             "R5CX1 device product:x model:SH_M30 transport_id:1\n")
    assert [d["serial"] for d in devs] == ["R5CX1"]


def test_package_files():
    control = open(os.path.join(PKG, "DEBIAN", "control"), encoding="utf-8").read()
    assert "Package: kite-android" in control and "waydroid (>= 1.6.3)" in control
    policy = open(os.path.join(PKG, "usr", "share", "polkit-1", "actions", "org.kiteos.android.policy"),
                  encoding="utf-8").read()
    # the no-password action is only the start/stop helper
    run_block = policy.split('id="org.kiteos.android.run"')[1].split("</action>")[0]
    setup_block = policy.split('id="org.kiteos.android.setup"')[1].split("</action>")[0]
    assert "<allow_active>yes</allow_active>" in run_block and "kite-android-run" in run_block
    assert "<allow_active>auth_admin_keep</allow_active>" in setup_block
    full = open(os.path.join(PKG, "usr", "share", "applications", "Waydroid.desktop"), encoding="utf-8").read()
    assert "Exec=androidctl full" in full and "StartupWMClass=Waydroid" in full
    preinst = open(os.path.join(PKG, "DEBIAN", "preinst"), encoding="utf-8").read()
    for name in ("Waydroid.desktop", "waydroid.app.install.desktop", "waydroid.market.desktop"):
        assert name in preinst
        assert os.path.isfile(os.path.join(PKG, "usr", "share", "applications", name))
    modprobe = open(os.path.join(PKG, "etc", "modprobe.d", "kite-android.conf"), encoding="utf-8").read()
    assert "devices=binder,hwbinder,vndbinder" in modprobe


@pytest.mark.skipif(not hasattr(os, "O_PATH"), reason="Linux only")
def test_postrm_purge_finishes_and_cleans(tmp_path):
    """The real postrm, its absolute paths moved under tmp_path: a purge with
    a user whose launchers are already gone ends with 0 (set -e once stopped
    it there) and leaves no Android state behind."""
    import subprocess
    root = tmp_path / "root"
    home = root / "home" / "tester"
    for d in ("etc", "var/lib/kite/android/images", "var/lib/waydroid/rootfs", "var/cache/kite/android",
              "etc/waydroid-extra", "bin"):
        (root / d).mkdir(parents=True, exist_ok=True)
    (root / "var/lib/kite/android/images/system.img").write_bytes(b"x")
    (root / "etc/waydroid-extra/images").symlink_to(root / "var/lib/kite/android/images")
    (home / ".local/share/kite/android/waydroid/data").mkdir(parents=True)
    (home / ".local/share/applications").mkdir(parents=True)
    (home / ".local/share/applications/other.desktop").write_text("[Desktop Entry]\n")
    (root / "etc/passwd").write_text("nobody:x:65534:65534::/nonexistent:/bin/false\n"
                                     "tester:x:1000:1000::%s:/bin/sh\n" % home)
    for tool in ("systemctl", "dpkg-divert", "umount"):
        stub = root / "bin" / tool
        stub.write_text("#!/bin/sh\nexit 0\n")
        stub.chmod(0o755)
    script = open(os.path.join(PKG, "DEBIAN", "postrm"), encoding="utf-8").read()
    for path in ("/etc/passwd", "/var/lib/kite/android", "/var/cache/kite/android", "/var/lib/waydroid",
                 "/etc/waydroid-extra", "/usr/share/kite/android", "/usr/lib/kite/android"):
        script = script.replace(path, str(root) + path)
    env = dict(os.environ, PATH="%s:%s" % (root / "bin", os.environ.get("PATH", "")))
    p = subprocess.run(["sh", "-c", script, "postrm", "purge"], env=env, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    assert not (home / ".local/share/kite/android").exists()
    assert (home / ".local/share/applications/other.desktop").exists()
    for gone in ("var/lib/kite/android", "var/lib/waydroid", "var/cache/kite/android", "etc/waydroid-extra"):
        assert not (root / gone).exists(), gone
