"""KiteOS Android Subsystem (packages/kite-android): pins, shared folders,
graphics by detection, launchers, the freeze-then-stop rule, Waydroid's
config, downloads, ARM translation, the root helper's folder safety,
kite-update's backports source and the parts of other packages it touches. No Waydroid, GTK or
network needed."""
import contextlib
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

from kiteandroid import arm, gpu, helper, launchers, lifecycle, paths, pins, shares, windows  # noqa: E402
import zipfile  # noqa: E402


def load_script(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------ pins --
def test_pins_shipped_are_complete():
    p = pins.load(os.path.join(PKG, "usr", "share", "kite", "android", "images.conf"))
    for variant in pins.OFFERED:
        w = pins.wanted(p, variant)
        assert w["system"]["url"].startswith("https://") and len(w["system"]["sha256"]) == 64
        assert w["vendor"]["size"] > 100_000_000
        assert [a["name"] for a in pins.apps(p, variant)] == list(pins.APPS[variant])   # every app pinned
    # only With microG is offered (owner, 2026-12-18): Google Play's image and F-Droid are not pinned
    assert pins.OFFERED == ("MICROG",) and set(pins.OFFERED) <= set(pins.VARIANTS)
    with pytest.raises(ValueError):
        pins.wanted(p, "GAPPS")
    assert pins.apps(p, "VANILLA") == []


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
    on = shares.shared({}, shares.folders(home))
    assert [k for k in shares.KEYS if on[k]] == ["download", "pictures", "documents", "music"]
    # only folders inside the home folder are ever shared
    plan = shares.plan(home, {"shares": {"pictures": False}})
    keys = [k for k, _f, _a in plan]
    assert "videos" not in keys and "pictures" not in keys
    assert ("download", os.path.join(home, "Unduhan"), "Download") in plan
    assert dict((k, a) for k, _f, a in shares.plan(home, {})).get("videos") is None


def test_shares_every_home_folder(tmp_path):
    home = str(tmp_path)
    for name in ("Pictures", "Projects", "android", "Movies", "dcim", ".cache", "Back\\slash", "Desktop"):
        (tmp_path / name).mkdir()
    (tmp_path / "notes.txt").write_text("x")
    os.symlink(str(tmp_path / "Projects"), str(tmp_path / "Link"))
    entries = shares.folders(home)
    keys = [e[0] for e in entries]
    # the usual five first, in order; then the rest A to Z; Pictures not twice
    assert keys[:5] == list(shares.KEYS)
    assert keys[5:] == ["home/android", "home/dcim", "home/Desktop", "home/Movies", "home/Projects"]
    android = {e[0]: e[3] for e in entries}
    # never over Android's own folders, whatever the capitals
    assert android["home/android"] == "android (KiteOS)"
    assert android["home/dcim"] == "dcim (KiteOS)"
    assert android["home/Movies"] == "Movies (KiteOS)"
    assert android["home/Projects"] == "Projects"
    # other folders are off until switched on, and then shared
    assert all(not on for k, on in shares.shared({}, entries).items() if k.startswith("home/"))
    plan = shares.plan(home, {"shares": {"home/Projects": True, "videos": True}})
    assert ("home/Projects", os.path.join(home, "Projects"), "Projects") in plan
    assert ("videos", os.path.join(home, "Videos"), "Movies") in plan
    rows = shares.rows(home, {"shares": {"music": False}})
    assert [r[4] for r in rows][:5] == [True, True, True, False, False]


def test_shares_folder_with_the_same_name_in_another_case(tmp_path):
    for name in ("Work", "work"):
        (tmp_path / name).mkdir()
    android = [e[3] for e in shares.folders(str(tmp_path))[5:]]
    assert sorted(a.casefold() for a in android) == ["work", "work (kiteos)"]


def test_shares_android_names():
    names = {k: a for k, _x, _d, a, _l in shares.FOLDERS}
    assert names == {"download": "Download", "pictures": "Pictures", "documents": "Documents",
                     "music": "Music", "videos": "Movies"}


def test_shares_settings_round_trip(tmp_path):
    path = str(tmp_path / "kite" / "android.json")
    shares.save_settings({"shares": {"music": False}}, path)
    assert shares.load_settings(path)["shares"]["music"] is False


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
    choice = helper.configure(str(cfg), str(tmp_path / "sys"), app_windows=False)
    text = cfg.read_text()
    assert choice["drm_device"] == "/dev/dri/renderD128"
    assert "persist.waydroid.multi_windows = true" in text      # no service: Waydroid's own windows
    helper.configure(str(cfg), str(tmp_path / "sys"), app_windows=True)
    assert "persist.waydroid.multi_windows = false" in cfg.read_text()     # the service's windows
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


def test_download_pauses_when_the_window_closes(tmp_path, monkeypatch):
    """kite-androidd made the pause file (the Android Subsystem's window
    closed): the download stops after its block, keeps the .part, and goes
    on from there next time."""
    data = b"x" * 3000
    item = {"url": "https://example/x.zip", "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    dest, pause = str(tmp_path / "x.zip"), tmp_path / "setup-pause"
    monkeypatch.setenv("PKEXEC_UID", str(os.getuid() or 1000))
    monkeypatch.setenv("KITE_ANDROID_PAUSE", str(pause))
    monkeypatch.setattr(helper, "CHUNK", 1000)
    pause.touch()
    with pytest.raises(helper.Paused):
        helper.download(item, dest, "system", lambda *a, **k: pytest.fail("fetched while paused"))
    pause.unlink()
    calls = []

    def first(req, timeout=0):
        calls.append(req.get_header("Range"))
        pause.touch()                            # the window closes during this download
        return FakeResponse(data)
    with pytest.raises(helper.Paused):
        helper.download(item, dest, "system", first)
    assert os.path.getsize(dest + ".part") == 1000 and not os.path.exists(dest)
    pause.unlink()
    assert helper.download(item, dest, "system", lambda req, timeout=0: (
        calls.append(req.get_header("Range")), FakeResponse(data[1000:], status=206))[1]) == dest
    assert calls == [None, "bytes=1000-"] and open(dest, "rb").read() == data


def test_setup_says_it_paused(monkeypatch, capsys):
    monkeypatch.setattr(helper, "caller", lambda: (1000, 1000, "/home/someone"))   # CI runs as root, no uid 1000
    monkeypatch.setattr(helper, "install", lambda variant: (_ for _ in ()).throw(helper.Paused()))
    assert helper.main_setup(["kite-android-setup", "install", "MICROG"]) == helper.PAUSED == 75
    assert json.loads(capsys.readouterr().out.splitlines()[-1]) == {"step": "paused"}


def test_download_damaged(tmp_path):
    item = {"url": "https://example/x.zip", "size": 4, "sha256": "0" * 64}
    with pytest.raises(helper.Failure):
        helper.download(item, str(tmp_path / "x.zip"), "vendor", lambda *a, **k: FakeResponse(b"abcd"))
    assert not os.path.exists(str(tmp_path / "x.zip.part"))


def test_space_needed():
    want = {"system": {"size": 1_000_000_000}, "vendor": {"size": 200_000_000}}
    assert helper.needed_bytes(want) == int(1_200_000_000 * 3.5)


# ------------------------------------------------------ ARM translation --
SHARE = os.path.join(PKG, "usr", "share", "kite", "android")


def test_arm_pins_and_lists_shipped():
    pinned = pins.load(os.path.join(SHARE, "arm.conf"))
    for name, lib, count in (("LIBNDK", "libndk_translation.so", 170), ("LIBHOUDINI", "libhoudini.so", 643)):
        tr = arm.translator(pinned, name)
        assert tr and tr["lib"] == lib and len(tr["urls"]) >= 2
        # every mirror is the same pinned commit
        commit = pinned[name + "_COMMIT"]
        assert all(u.startswith("https://codeload.github.com/") and u.endswith("/zip/" + commit)
                   for u in tr["urls"])
        files = arm.file_list(name, os.path.join(SHARE, "arm", name.lower() + ".sha256"))
        rels = [rel for _sha, rel in files]
        assert len(files) == count and lib in [r.split("/")[-1] for r in rels]
        # the audit: no binfmt_misc entries, start-up files or binfmt runners
        assert not [r for r in rels if r.startswith(("etc/binfmt_misc", "etc/init")) or "binfmt" in r
                    or r in ("bin/houdini", "bin/houdini64")]


def test_arm_choose_by_processor(tmp_path):
    cpu = tmp_path / "cpuinfo"
    for vendor, want in (("AuthenticAMD", "LIBNDK"), ("GenuineIntel", "LIBHOUDINI"), ("CentaurHauls", None)):
        cpu.write_text("processor\t: 0\nvendor_id\t: %s\nmodel name\t: x\n" % vendor)
        assert arm.choose(str(cpu)) == want
    assert arm.choose(str(tmp_path / "missing")) is None


def test_arm_list_refuses_paths_outside(tmp_path):
    bad = tmp_path / "x.sha256"
    for row in ("%s  ../etc/passwd" % ("a" * 64), "%s  /lib/x.so" % ("a" * 64), "%s  data/x" % ("a" * 64),
                "%s  lib/../../x" % ("a" * 64), "nothex  lib/x.so"):
        bad.write_text(row + "\n")
        with pytest.raises(arm.Problem):
            arm.file_list("LIBNDK", str(bad))


def fake_mirror(tmp_path, files, extra=None, top="vendor_x-123"):
    """A zip shaped like the mirror's archive, and its SHA-256 list."""
    zpath = tmp_path / "mirror.zip"
    with zipfile.ZipFile(zpath, "w") as z:
        for rel, data in dict(files, **(extra or {})).items():
            z.writestr("%s/prebuilts/%s" % (top, rel), data)
        z.writestr("%s/README.md" % top, b"readme")
    listed = [(hashlib.sha256(data).hexdigest(), rel) for rel, data in sorted(files.items())]
    return str(zpath), listed


def test_arm_extract_checks_every_file_and_removes(tmp_path):
    files = {"lib/libhoudini.so": b"x86 lib", "lib/arm/libc.so": b"arm libc", "lib64/arm64/libc.so": b"arm64"}
    zpath, listed = fake_mirror(tmp_path, files, extra={"etc/binfmt_misc/arm_exe": b":arm_exe:..."})
    root = tmp_path / "overlay" / "system"
    (root / "lib").mkdir(parents=True)
    (root / "lib" / "someone-elses.so").write_bytes(b"keep")
    seen = []
    arm.extract(zpath, listed, str(root), lambda d, t: seen.append((d, t)))
    assert (root / "lib" / "arm" / "libc.so").read_bytes() == b"arm libc"
    assert not (root / "etc").exists()                                  # binfmt never installed
    if hasattr(os, "O_PATH"):
        assert oct(os.stat(root / "lib" / "arm" / "libc.so").st_mode & 0o777) == "0o644"
    assert seen[-1][0] == seen[-1][1] == sum(len(v) for v in files.values())
    arm.remove(listed, str(root))
    assert not (root / "lib" / "arm").exists() and not (root / "lib64").exists()
    assert (root / "lib" / "someone-elses.so").read_bytes() == b"keep"   # not ours: stays


def test_arm_extract_wrong_file_installs_nothing(tmp_path):
    files = {"lib/a.so": b"good", "lib/b.so": b"good too"}
    zpath, listed = fake_mirror(tmp_path, files)
    listed[1] = ("0" * 64, listed[1][1])                                # the archive's b.so is not KiteOS's
    root = tmp_path / "system"
    with pytest.raises(arm.Problem):
        arm.extract(zpath, listed, str(root))
    assert not [f for _d, _s, fs in os.walk(root) for f in fs]          # not even a.so, no .kite-part


def test_arm_extract_missing_file(tmp_path):
    zpath, listed = fake_mirror(tmp_path, {"lib/a.so": b"a"})
    listed.append(("1" * 64, "lib/missing.so"))
    with pytest.raises(arm.Problem, match="missing"):
        arm.extract(zpath, listed, str(tmp_path / "system"))


@pytest.mark.skipif(not hasattr(os, "O_PATH"), reason="Linux only")
def test_arm_extract_never_through_a_link(tmp_path):
    zpath, listed = fake_mirror(tmp_path, {"lib/arm/a.so": b"a"})
    root = tmp_path / "system"
    (root / "lib").mkdir(parents=True)
    (tmp_path / "elsewhere").mkdir()
    os.symlink(str(tmp_path / "elsewhere"), str(root / "lib" / "arm"))
    with pytest.raises(arm.Problem, match="link"):
        arm.extract(zpath, listed, str(root))
    assert not os.listdir(tmp_path / "elsewhere")


def test_arm_properties_and_configure(tmp_path, monkeypatch):
    pinned = pins.load(os.path.join(SHARE, "arm.conf"))
    props = arm.properties("LIBHOUDINI", pinned)
    assert props["ro.dalvik.vm.native.bridge"] == "libhoudini.so"
    assert "arm64-v8a" in props["ro.product.cpu.abilist"]
    assert not [k for k in props if "exec" in k]                       # binfmt stays off
    assert arm.properties("LIBNDK", pinned)["ro.ndk_translation.version"] == "0.2.3"
    # configure() adds them while a translator is installed, and takes them away after
    monkeypatch.setattr(arm, "PINS", os.path.join(SHARE, "arm.conf"))
    state = tmp_path / "arm.json"
    monkeypatch.setattr(arm, "state_file", lambda: str(state))
    cfg = tmp_path / "waydroid.cfg"
    cfg.write_text("[properties]\npersist.waydroid.width = 1200\n")
    fake_drm(tmp_path / "sys", [("renderD128", "i915", True)])
    arm.save_installed("LIBHOUDINI", "a" * 64, str(state))
    helper.configure(str(cfg), str(tmp_path / "sys"))
    text = cfg.read_text()
    assert "ro.dalvik.vm.native.bridge = libhoudini.so" in text and "persist.waydroid.width = 1200" in text
    arm.clear_installed(str(state))
    helper.configure(str(cfg), str(tmp_path / "sys"))
    text = cfg.read_text()
    assert "native.bridge" not in text and "abilist" not in text and "persist.waydroid.width = 1200" in text


def test_arm_helper_tries_each_mirror(tmp_path, monkeypatch):
    data = b"the archive"
    tr = {"label": "Intel's libhoudini", "size": len(data), "sha256": hashlib.sha256(data).hexdigest(),
          "urls": ["https://codeload.github.com/gone/x/zip/c", "https://codeload.github.com/copy/x/zip/c"]}
    asked = []

    def fake_download(item, dest, what, opener=None):
        asked.append(item["url"])
        if "gone" in item["url"]:
            raise OSError("HTTP Error 404: Not Found")
        with open(dest, "wb") as f:
            f.write(data)
        return dest

    monkeypatch.setattr(helper, "download", fake_download)
    helper.fetch_translator(tr, str(tmp_path / "a.zip"))
    assert asked == tr["urls"] and (tmp_path / "a.zip").read_bytes() == data
    tr["urls"] = tr["urls"][:1]
    with pytest.raises(helper.Failure, match="Use an archive file"):
        helper.fetch_translator(tr, str(tmp_path / "b.zip"))


def test_arm_helper_receive(tmp_path, capsys):
    helper.receive(io.BytesIO(b"zipbytes"), str(tmp_path / "in.zip"))
    assert (tmp_path / "in.zip").read_bytes() == b"zipbytes"
    with pytest.raises(helper.Failure):
        helper.receive(io.BytesIO(b""), str(tmp_path / "empty.zip"))
    with pytest.raises(helper.Failure, match="too big"):
        helper.receive(io.BytesIO(b"x" * 10), str(tmp_path / "big.zip"), limit=5)


def test_arm_helper_commands(capsys):
    # only the two translator names, never a path
    assert helper.main_setup(["kite-android-setup", "arm-on", "/tmp/x.zip"]) == 2
    assert helper.main_setup(["kite-android-setup", "arm-file", "../x"]) == 2
    assert helper.main_setup(["kite-android-setup", "arm-off", "now"]) == 2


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
    # never this computer's own Waydroid
    monkeypatch.setattr(paths, "WAYDROID_WORK", str(tmp_path / "waydroid"))
    monkeypatch.setattr(paths, "SYSTEM_DIR", str(tmp_path / "system"))
    monkeypatch.setattr(paths, "WINDOWS", str(tmp_path / "windows"))
    (tmp_path / "waydroid").mkdir()
    (tmp_path / "waydroid" / "waydroid.cfg").write_text("[waydroid]\n")
    (tmp_path / "windows").mkdir()
    for name in windows.FILES:
        (tmp_path / "windows" / name).write_bytes(b"x")
    helper.prepare(1001, 1001, str(tmp_path))                  # not Android's own user: Waydroid's windows
    assert "multi_windows = true" in (tmp_path / "waydroid" / "waydroid.cfg").read_text()
    assert not (tmp_path / "waydroid" / "overlay" / "vendor" / "kite").exists()
    del ran[:], unmounted[:]
    capsys.readouterr()
    helper.prepare(1000, 1000, str(tmp_path))
    assert "multi_windows = false" in (tmp_path / "waydroid" / "waydroid.cfg").read_text()
    assert (tmp_path / "waydroid" / "overlay" / "vendor" / "kite" / "appdisplay.jar").is_file()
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


def test_kite_update_no_backports_any_more(kite_update, tmp_path):
    """kite-android runs on KiteOS's own builds (HELD) since 2026-12-18: --add
    writes no backports source, and the one an earlier --add wrote goes."""
    ku = kite_update
    assert "kite-android" in ku.EXTRAS and ku.BACKPORTS == {}
    assert ku.debian_codename() == "trixie"
    assert ku.debian_mirror() == "http://kartolo.sby.datautama.net.id/debian"
    assert ku.write_backports("kite-android")
    assert sorted(os.listdir(str(tmp_path / "sources.list.d"))) == ["debian.sources"]
    # what 1.2.0's --add wrote, and a person's own pin that only looks alike
    (tmp_path / "preferences.d").mkdir()
    (tmp_path / "sources.list.d" / "kite-backports.sources").write_text(
        "# Written by kite-update --add kite-android: only the packages pinned in\nTypes: deb\n")
    (tmp_path / "preferences.d" / "kite-backports").write_text("# my own pin\nPackage: x\n")
    ku.remove_backports("kite-android")
    assert sorted(os.listdir(str(tmp_path / "sources.list.d"))) == ["debian.sources"]
    assert (tmp_path / "preferences.d" / "kite-backports").exists()        # not kite-update's: kept


def test_kite_update_drops_old_backports_once_held_are_in(kite_update, tmp_path, monkeypatch):
    ku = kite_update
    (tmp_path / "preferences.d").mkdir()
    pin = tmp_path / "preferences.d" / "kite-backports"
    pin.write_text("# Written by kite-update --add kite-android.\nPackage: waydroid\n")
    have = {"kite-android": "1.2.0"}
    monkeypatch.setattr(ku, "installed_version", have.get)
    monkeypatch.setattr(ku, "present", lambda pkg: pkg in have)
    with contextlib.redirect_stdout(io.StringIO()):
        assert not ku.drop_old_backports() and pin.exists()             # Debian's Waydroid still in use
        have.update({h: "1" for h in ku.HELD["kite-android"]})
        assert ku.drop_old_backports() and not pin.exists()


def test_kite_update_held_list_matches_the_build(kite_update):
    ku = kite_update
    listed = [l.strip() for l in open(os.path.join(ROOT, "scripts", "android-packages.list"))
              if l.strip() and not l.startswith("#")]
    assert sorted(listed) == sorted(ku.HELD["kite-android"])
    built = open(os.path.join(ROOT, "scripts", "build-patched.sh")).read()
    for held, debian in ku.HELD["kite-android"].items():
        assert "%s=%s" % (held, debian) in built                       # each one is built, as that name
        assert ku.TAKES_PLACE_OF[held] == debian and ku.NEEDED_BY[held] == "kite-android"
    # Depends by Debian's names (an older kite-update installs a new kite-android before it
    # knows the held packages: Debian's Waydroid must still do), Recommends KiteOS's
    control = open(os.path.join(PKG, "DEBIAN", "control")).read()
    depends, recommends = control.split("\nDepends:")[1].split("\nRecommends:")
    assert "kite-waydroid" not in depends and "waydroid (>=" in depends and "lxc (>=" in depends
    assert all(held + " (>=" in recommends for held in ku.HELD["kite-android"])


def test_kite_update_purges_debians_left_settings(kite_update, monkeypatch):
    ku = kite_update
    status = {"waydroid": "rc ", "lxc": "rc ", "bindfs": "ii "}         # bindfs: a person's own, still in use
    have = {"kite-waydroid": "1", "kite-lxc": "1", "kite-android": "1"}
    ran = []

    def fake_run(cmd, capture=False):
        ran.append(cmd)
        out = status.get(cmd[-1], "") if cmd[0] == "dpkg-query" else ""
        return ku.subprocess.CompletedProcess(cmd, 0, stdout=out)
    monkeypatch.setattr(ku, "run", fake_run)
    monkeypatch.setattr(ku, "installed_version", have.get)
    assert ku.purge_replaced() == ["waydroid", "lxc"]
    assert ran[-1] == ["dpkg", "--purge", "waydroid", "lxc"]


def test_kite_update_add_brings_the_held_packages(kite_update, monkeypatch):
    ku = kite_update
    names = ["kite-android"] + list(ku.HELD["kite-android"])
    files = {"%s_1+kite1_all.deb" % n: n.encode() for n in names}
    sums = "".join("%s  %s\n" % (ku.hashlib.sha256(d).hexdigest(), f) for f, d in files.items())
    assets = [{"name": f, "browser_download_url": "x://" + f} for f in files]
    assets.append({"name": ku.SUMS, "browser_download_url": "x://sums"})
    rel = {"tag_name": "v2.4.0", "assets": assets}

    def get(url, binary=False):
        if url.startswith("https://api.github.com/"):
            return ku.json.dumps([rel])
        return sums if url == "x://sums" else files[url[4:]]
    installed = []
    monkeypatch.setattr(ku, "installed_version", lambda pkg: None)
    monkeypatch.setattr(ku, "line", lambda *a: 2)
    monkeypatch.setattr(ku, "installed_release", lambda *a: "v2.4.0")
    monkeypatch.setattr(ku, "recover", lambda: True)
    monkeypatch.setattr(ku, "installed_packages", lambda: set())
    monkeypatch.setattr(ku, "remember_current", lambda paths: None)
    monkeypatch.setattr(ku, "install", lambda paths, **k: installed.append(sorted(os.path.basename(p) for p in paths)) or 0)
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        assert ku.extra("kite-android", True, get=get) == 0
        assert installed == [sorted(files)]                          # one install, all of them together
        rel["assets"] = [a for a in assets if not a["name"].startswith("kite-lxc_")]
        assert ku.extra("kite-android", True, get=get) == 1          # one missing: nothing installed
    assert len(installed) == 1


def test_kite_update_swaps_debians_waydroid_only_with_kite_android(kite_update):
    ku = kite_update
    release = {"assets": [{"name": "kite-waydroid_1.6.3+ds-3~bpo13+1+kite1_all.deb"},
                          {"name": "kite-lxc_6.0.4-4+deb13u4+kite1_amd64.deb"}]}
    debian = {"waydroid": "1.6.3+ds-3~bpo13+1", "lxc": "1:6.0.4-4+deb13u4"}
    # a person's own lxc, no kite-android: nothing is swapped
    assert ku.plan(release, installed=debian.get) == []
    with_android = dict(debian, **{"kite-android": "1.2.0"})
    got = {p[0]: p[1] for p in ku.plan(release, installed=with_android.get)}
    assert got == {"kite-waydroid": "waydroid 1.6.3+ds-3~bpo13+1", "kite-lxc": "lxc 1:6.0.4-4+deb13u4"}
    assert ku.expected_removals(["/t/kite-waydroid_1_all.deb", "/t/kite-lxc_1_amd64.deb"]) == {"waydroid", "lxc"}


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


def test_kite_update_clears_waydroids_leftovers(kite_update, tmp_path, monkeypatch):
    ku = kite_update
    root = tmp_path / "root"
    cache = root / "usr/lib/waydroid/tools/__pycache__"
    cache.mkdir(parents=True)
    (cache / "x.cpython-313.pyc").write_bytes(b"x")
    (root / "etc/apparmor.d/local/lxc").mkdir(parents=True)
    (root / "var/lib/misc").mkdir(parents=True)
    for name in ("dnsmasq.lxcbr0.leases", "dnsmasq.waydroid0.leases", "dnsmasq.other.leases"):
        (root / "var/lib/misc" / name).write_text("")
    installed = {"kite-lxc": "1:6.0.4+kite1"}           # KiteOS's lxc still there: its leftovers stay
    monkeypatch.setattr(ku, "installed_version", installed.get)
    assert ku.clear_leftovers("kite-android", str(root)) == ["/usr/lib/waydroid", "/var/lib/misc/dnsmasq.waydroid0.leases"]
    assert (root / "etc/apparmor.d/local/lxc").is_dir() and (root / "var/lib/misc/dnsmasq.lxcbr0.leases").exists()
    installed.clear()
    assert ku.clear_leftovers("kite-android", str(root)) == ["/etc/apparmor.d/local/lxc",
                                                             "/var/lib/misc/dnsmasq.lxcbr0.leases"]
    assert sorted(os.listdir(str(root / "var/lib/misc"))) == ["dnsmasq.other.leases"]
    assert ku.clear_leftovers("kite-phone", str(root)) == []


def test_kite_update_keeps_a_persons_file_among_leftovers(kite_update, tmp_path, monkeypatch):
    ku = kite_update
    root = tmp_path / "root"
    (root / "usr/lib/waydroid").mkdir(parents=True)
    (root / "usr/lib/waydroid/notes.txt").write_text("mine")      # not Python cache: the folder stays
    (root / "etc/apparmor.d/local/lxc").mkdir(parents=True)
    (root / "etc/apparmor.d/local/lxc/mine").write_text("x")       # not empty: stays
    monkeypatch.setattr(ku, "installed_version", lambda pkg: None)
    assert ku.clear_leftovers("kite-android", str(root)) == []
    assert (root / "usr/lib/waydroid/notes.txt").exists() and (root / "etc/apparmor.d/local/lxc/mine").exists()


def test_kite_update_remove_clears_leftovers_last(kite_update, monkeypatch):
    ku = kite_update
    order = []
    monkeypatch.setattr(ku, "present", lambda pkg: pkg in ("kite-android", "kite-waydroid", "kite-lxc"))
    monkeypatch.setattr(ku, "run", lambda cmd, **k: order.append("purge " + " ".join(cmd[cmd.index("kite-android"):])) or
                        ku.subprocess.CompletedProcess(cmd, 0, stdout=""))
    monkeypatch.setattr(ku, "purge_added", lambda pkg: order.append("added"))
    monkeypatch.setattr(ku, "remove_backports", lambda pkg: order.append("backports"))
    monkeypatch.setattr(ku, "clear_leftovers", lambda pkg: order.append("leftovers"))
    with contextlib.redirect_stdout(io.StringIO()):
        assert ku.extra("kite-android", False) == 0
    assert order == ["purge kite-android kite-waydroid kite-lxc", "added", "backports", "leftovers"]


# ------------------------------------------------------------- app windows --
def test_windows_need_both_files(tmp_path):
    assert not windows.packaged(str(tmp_path))
    (tmp_path / "appdisplay.jar").write_bytes(b"j")
    assert not windows.packaged(str(tmp_path))
    (tmp_path / "libappdisplay.so").write_bytes(b"s")
    assert windows.packaged(str(tmp_path))


def test_windows_launch_line():
    assert windows.launch_line("org.fdroid.fdroid") == "launch org.fdroid.fdroid"
    # a name that looks like an option stays a name; line breaks never start a second command
    assert windows.launch_line("a.b", "dpi=9\nclose a.b") == "launch a.b -- dpi=9 close a.b"
    assert windows.launch_line("com.android.settings", "Settings", "android.settings.APPLICATION_DETAILS_SETTINGS",
                               "package:a.b") == ("launch com.android.settings "
                                                  "action=android.settings.APPLICATION_DETAILS_SETTINGS "
                                                  "data=package:a.b -- Settings")
    for action, data in (("x y", ""), ("a.b", "market://x y"), ("a.b", "x\ny"), ("a.b", "x" * 2001)):
        with pytest.raises(ValueError):
            windows.launch_line("a.b", "", action, data)


def serve(path, answers, got):
    """A stand-in for the service: one answer for each connection."""
    import socket
    import threading
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.bind(path)
    s.listen(4)

    def run():
        for answer in answers:
            c, _ = s.accept()
            got.append(c.recv(4096).decode())
            c.sendall(answer.encode())
            c.close()
        s.close()
    threading.Thread(target=run, daemon=True).start()


def test_windows_open_app_answers(tmp_path):
    path, got = str(tmp_path / "s"), []
    serve(path, ["ok\n", "ok existing\n", "error no launcher\n"], got)
    assert windows.open_app("launch a.b", path) == (True, "")
    assert windows.open_app("launch a.b", path) == (True, "")
    assert windows.open_app("launch a.b", path) == (False, "no launcher")
    assert got == ["launch a.b\n"] * 3


def test_windows_wait_for_the_service_then_give_up(tmp_path):
    path, got, now = str(tmp_path / "s"), [], [0.0]

    def sleep(seconds):
        now[0] += seconds
        if now[0] == 1.0:                    # it starts to listen a second later
            serve(path, ["ok\n"], got)
    assert windows.open_app("launch a.b", path, wait=5, sleep=sleep, clock=lambda: now[0]) == (True, "")
    now[0] = 2.0
    ok, why = windows.open_app("launch a.b", str(tmp_path / "none"), wait=3, sleep=sleep, clock=lambda: now[0])
    assert ok is None and why and now[0] == 5.0      # None: Waydroid's own window is the way out


def test_windows_files_in_the_overlay(tmp_path, monkeypatch):
    src, over = tmp_path / "pkg", tmp_path / "overlay"
    src.mkdir()
    (src / "appdisplay.jar").write_bytes(b"jar 1")
    (src / "libappdisplay.so").write_bytes(b"so 1")
    monkeypatch.setattr(paths, "WINDOWS", str(src))
    helper.sync_windows(True, str(over))
    rc = over / "vendor/etc/init" / windows.RC_NAME
    assert (over / "vendor/kite/appdisplay.jar").read_bytes() == b"jar 1"
    assert "start kite_android_windows" in rc.read_text()
    (src / "appdisplay.jar").write_bytes(b"jar 2")           # a kite-android update
    helper.sync_windows(True, str(over))
    assert (over / "vendor/kite/appdisplay.jar").read_bytes() == b"jar 2"
    (over / "vendor/other").write_bytes(b"x")                # Waydroid's or someone's own: never touched
    helper.sync_windows(False, str(over))
    assert os.listdir(str(over / "vendor")) == ["other"]
    helper.sync_windows(False, str(over))                    # nothing there: fine


def test_windows_only_for_androids_own_user(monkeypatch):
    monkeypatch.setattr(windows, "packaged", lambda folder=None: True)
    assert helper.windows_for(1000) and not helper.windows_for(1001)
    monkeypatch.setattr(windows, "packaged", lambda folder=None: False)
    assert not helper.windows_for(1000)


def test_windows_patch_and_service_agree():
    patch = open(os.path.join(ROOT, "patches", "android-windows", "01-kiteos.patch"), encoding="utf-8").read()
    assert '"/data/kite-android"' in patch                    # where the service listens and loads from
    assert windows.socket_path("/home/x").endswith("/waydroid/data/kite-android/control.sock")
    assert "/data/kite-android/libappdisplay.so" in windows.RC
    ignore = open(os.path.join(ROOT, ".gitignore"), encoding="utf-8").read()
    assert "packages/kite-android/usr/lib/kite/android/windows/" in ignore       # no licence: never committed


# ------------------------------------------------------------------ microG --
def test_microg_runs_on_the_android_only_image():
    pinned = pins.load(os.path.join(PKG, "usr", "share", "kite", "android", "images.conf"))
    assert pins.wanted(pinned, "MICROG") == pins.wanted(pinned, "VANILLA")
    assert [a["name"] for a in pins.apps(pinned, "MICROG")] == ["MICROG_GMS", "MICROG_COMPANION", "MICROG_GSF",
                                                                 "AURORA", "MICROG_RE", "MORPHE"]
    assert pins.download_size(pinned, "MICROG") > pins.download_size(pinned, "VANILLA")
    assert not pins.erases({"variant": "VANILLA"}, "MICROG") and pins.erases({"variant": "GAPPS"}, "MICROG")
    assert paths.app_file("FDROID").endswith("/fdroid.apk")   # where 1.1.0 keeps it
    assert paths.app_file("MICROG_GMS").endswith("/microg-gms.apk")


def test_which_changes_erase_android():
    have = {"variant": "VANILLA"}
    assert not pins.erases(None, "MICROG") and not pins.erases(have, "VANILLA")
    assert not pins.erases(have, "MICROG")                    # microG is only added
    assert pins.erases(have, "GAPPS")
    assert pins.erases({"variant": "MICROG"}, "VANILLA") and pins.erases({"variant": "GAPPS"}, "MICROG")


def test_store_for_a_link():
    # microG's companion has Google Play's package name and is no store
    assert pins.store_of("MICROG", {"com.android.vending", "com.aurora.store"}) == "com.aurora.store"
    assert pins.store_of("GAPPS", {"com.android.vending", "com.aurora.store"}) == "com.android.vending"
    assert pins.store_of("VANILLA", {"org.fdroid.fdroid"}) == "org.fdroid.fdroid"
    assert pins.store_of("MICROG", {"com.android.vending"}) is None


def test_microg_grants_are_a_fixed_list(monkeypatch, capsys):
    ran = []
    monkeypatch.setattr(helper, "run", lambda cmd, **k: ran.append(cmd))
    monkeypatch.setenv("PKEXEC_UID", str(os.getuid() or 1000))
    monkeypatch.setattr(helper, "caller", lambda: (1000, 1000, "/home/x"))
    assert helper.main_run(["x", "microg"]) == 0
    assert all(c[:3] == [helper.WAYDROID, "shell", "--"] for c in ran)
    grants = [(c[5], c[6].rsplit(".", 1)[1]) for c in ran if c[4] == "grant"]
    assert grants == [(helper.MICROG, g) for g in helper.MICROG_GRANTS] + [(helper.MICROG_RE, "POST_NOTIFICATIONS")]
    # both microGs: no battery limit, device registration and push messages on (owner, 2026-12-18)
    for pkg in (helper.MICROG, helper.MICROG_RE):
        assert [helper.WAYDROID, "shell", "--", "dumpsys", "deviceidle", "whitelist", "+" + pkg] in ran
        for table, key in (("check-in", "checkin_enable_service"), ("gcm", "gcm_enable_mcs_service")):
            assert [helper.WAYDROID, "shell", "--", "content", "update", "--uri",
                    "content://%s.microg.settings/%s" % (pkg, table), "--bind", key + ":b:true"] in ran
    # the UI's click sounds off, so Android's audio stands by when nothing plays
    assert [helper.WAYDROID, "shell", "--", "settings", "put", "system", "sound_effects_enabled", "0"] in ran
    assert helper.main_run(["x", "microg", "extra"]) == 2


def test_same_images_need_no_download(tmp_path, monkeypatch, capsys):
    pinned = pins.load(os.path.join(PKG, "usr", "share", "kite", "android", "images.conf"))
    want = pins.wanted(pinned, "MICROG")
    monkeypatch.setattr(paths, "SYSTEM_DIR", str(tmp_path / "system"))
    monkeypatch.setattr(paths, "CACHE_DIR", str(tmp_path / "cache"))
    (tmp_path / "system" / "images").mkdir(parents=True)
    for what in ("system", "vendor"):
        (tmp_path / "system" / "images" / (what + ".img")).write_bytes(b"img")
    pins.save_installed("VANILLA", want, apps=pins.apps(pinned, "VANILLA"))
    fetched, ran = [], []
    monkeypatch.setattr(helper, "download", lambda item, dest, what, opener=None: fetched.append(item["name"]))
    monkeypatch.setattr(helper, "run", lambda cmd, **k: ran.append(cmd))
    monkeypatch.setattr(helper, "configure", lambda *a, **k: None)
    monkeypatch.setattr(helper, "unpack", lambda *a: pytest.fail("the same image was unpacked again"))
    helper.install("MICROG", os.path.join(PKG, "usr", "share", "kite", "android", "images.conf"))   # + microG
    assert fetched == list(pins.APPS["MICROG"])
    assert [c[1] for c in ran] == ["upgrade"]                      # no `waydroid init -f`
    have = pins.installed()
    assert have["variant"] == "MICROG" and set(have["apps"]) == set(fetched)
    assert not pins.update_available(pinned, have)
    pinned["AURORA_SHA256"] = "f" * 64                             # a newer KiteOS pins a newer Aurora
    assert pins.update_available(pinned, have)
    assert not pins.update_available(pinned, dict(have, apps=None))  # 1.1.0 kept no record: images only


def test_due_apps():
    have = {"variant": "MICROG", "apps": {"MICROG_GMS": "a", "MICROG_COMPANION": "b", "MICROG_GSF": "c", "AURORA": "d",
                                          "MICROG_RE": "e", "MORPHE": "f"}}
    assert [n for n, _s in pins.due_apps(have, {}, True)] == list(pins.APPS["MICROG"])
    # no record (moved from Android only, another account's Android): every one
    assert [n for n, _s in pins.due_apps(have, {"FDROID": "x"}, False)] == list(pins.APPS["MICROG"])
    # a 1.2.0 set-up: the newly pinned Morphe apps, and the one whose pin changed
    done = {"MICROG_GMS": "a", "MICROG_COMPANION": "b", "MICROG_GSF": "c", "AURORA": "old"}
    assert pins.due_apps(have, done, False) == [("AURORA", "d"), ("MICROG_RE", "e"), ("MORPHE", "f")]
    assert pins.due_apps(have, dict(done, AURORA="d", MICROG_RE="e", MORPHE="f"), False) == []
    assert pins.due_apps({"variant": "MICROG"}, {}, False) == []   # nothing pinned recorded: nothing
    assert pins.due_apps(None, {}, True) == []


# ------------------------------------------------------------------- agent --
@pytest.fixture
def agent(monkeypatch, tmp_path):
    pytest.importorskip("gi")
    from kiteandroid import agent as mod
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))     # never the person's own settings
    monkeypatch.setenv("KITE_ANDROID_PAUSE", str(tmp_path / "run" / "setup-pause"))
    monkeypatch.setattr(mod.paths, "private_home", lambda home_dir=None: str(tmp_path))
    monkeypatch.setattr(mod.pins, "installed", lambda path=None: {"variant": "MICROG"})
    a = mod.Agent(None)
    a.said, a.sent, a.fell_back = [], [], []
    a.message = lambda kind, text, notify_too=False: a.said.append((kind, text))
    a.check_windows = a.changed = lambda: None
    a.focus_window = lambda app_id: False
    a.do_waydroid = lambda kind, arg: a.fell_back.append((kind, arg))
    a.state = "running"
    monkeypatch.setattr(mod.windows, "packaged", lambda folder=None: True)
    monkeypatch.setattr(mod.os, "getuid", lambda: 1000)
    monkeypatch.setattr(mod.launchers, "list_apps", lambda *_a: [
        {"pkg": "com.aurora.store", "name": "Aurora Store", "icon": "", "hidden": False}])
    a.mod, a.answer = mod, (True, "")
    monkeypatch.setattr(mod.windows, "open_app", lambda line, *_a, **_k: a.sent.append(line) or a.answer)

    class Now:                               # the thread and the idle call, at once
        def __init__(self, target, daemon=None):
            self.start = target
    monkeypatch.setattr(mod.threading, "Thread", Now)
    monkeypatch.setattr(mod.GLib, "idle_add", lambda f, *args: f(*args))
    return a


def test_agent_opens_apps_info_and_links_in_windows(agent):
    agent.do("launch", "com.aurora.store")
    agent.do("info", "a.b")
    agent.do("link", "market://details?id=a.b")
    assert agent.sent == [
        "launch com.aurora.store -- Aurora Store",
        "launch com.android.settings action=android.settings.APPLICATION_DETAILS_SETTINGS data=package:a.b",
        "launch com.aurora.store action=android.intent.action.VIEW data=market://details?id=a.b -- Aurora Store"]
    assert agent.ops == 0 and not agent.fell_back and not agent.said


def test_agent_falls_back_to_waydroids_windows(agent, monkeypatch):
    agent.answer = (None, "no such file")
    agent.do("launch", "a.b")
    assert agent.fell_back == [("launch", "a.b")] and agent.ops == 0
    agent.answer = (False, "no launcher")                      # the service is there and says no: say so
    agent.do("launch", "a.b")
    assert len(agent.fell_back) == 1 and agent.said[-1][0] == "error"
    monkeypatch.setattr(agent.mod.windows, "packaged", lambda folder=None: False)
    agent.do("launch", "a.b")
    assert agent.fell_back[-1] == ("launch", "a.b") and len(agent.sent) == 2


def test_agent_stops_an_android_that_restarted_itself(agent):
    stopped = []
    agent.stop = lambda: stopped.append(True)
    agent.session_running = lambda: False
    agent.spawn = lambda argv, done, lines=None: feed.append(lines) or object()
    feed, ready = [], []
    agent.on_ready = lambda: ready.append(True) or setattr(agent, "state", "running")
    agent.state = "starting"
    agent.start_session()
    feed[0]("[12:00:00] Android with user 0 is ready")
    assert ready == [True] and not stopped
    feed[0]("[12:05:00] Android with user 0 is ready")         # it crashed and came back, without a network
    assert ready == [True] and stopped == [True] and agent.said[-1][0] == "error"


def test_agent_restart_brings_back_what_is_open(agent, monkeypatch):
    import types
    views = [{"app-id": "waydroid.com.aurora.store", "pid": 1}, {"app-id": "Waydroid", "pid": 2},
             {"app-id": "waydroid.a.b", "pid": 3}, {"app-id": "kite-files", "pid": 4}]
    monkeypatch.setitem(sys.modules, "kiteshell", types.SimpleNamespace(wf=types.SimpleNamespace(views=lambda: views)))
    monkeypatch.setitem(sys.modules, "kiteshell.wf", sys.modules["kiteshell"].wf)
    closed, stops, asked = [], [], []
    agent.splashes = {"c.d": types.SimpleNamespace(get_identifier=lambda: "9")}   # being opened: back too
    agent.close_splash = lambda pkg: closed.append(pkg) or agent.splashes.pop(pkg, None)
    agent.pending = [("launch", "c.d"), ("install", "/x.apk")]
    agent.stop = lambda: stops.append(True)
    agent.request = lambda kind, arg: asked.append((kind, arg))
    agent.state = "frozen"
    agent.m_Restart()
    assert stops == [True] and closed == ["c.d"] and agent.pending == [] and not asked
    for f in agent.after_stop:                             # Android has stopped
        f()
    assert asked == [("launch", "com.aurora.store"), ("full", None), ("launch", "a.b"), ("launch", "c.d")]
    # an app asked for a moment ago, with no window yet, comes back too; one from long ago does not
    del asked[:]
    agent.after_stop = []
    agent.opened = {"e.f": agent.mod.time.monotonic(), "g.h": agent.mod.time.monotonic() - 3600}
    views[:] = []
    agent.m_Restart()
    for f in agent.after_stop:
        f()
    assert asked == [("launch", "e.f")]


def test_agent_restart_with_nothing_open_only_stops(agent, monkeypatch):
    import types
    monkeypatch.setitem(sys.modules, "kiteshell", types.SimpleNamespace(wf=types.SimpleNamespace(views=lambda: [])))
    monkeypatch.setitem(sys.modules, "kiteshell.wf", sys.modules["kiteshell"].wf)
    agent.stop, agent.request = (lambda: None), (lambda *a: pytest.fail("started again"))
    agent.m_Restart()
    for f in agent.after_stop:
        f()
    agent.state = "stopped"
    with pytest.raises(agent.mod.Failure):
        agent.m_Restart()


def test_agent_timers_belong_to_their_own_session(agent, monkeypatch):
    """A Restart starts the next Android within 30 s of stopping one, and an
    Android that ended while starting leaves its ready timer: neither may
    stop the next one (seen in the VM, 2026-12-18)."""
    killed, removed = [], []
    old, new = (type("S", (), {"force_exit": lambda self, n=n: killed.append(n)})() for n in ("old", "new"))
    agent.session = new
    agent.kill_session(old)                                         # the first stop's timer, 30 s later
    assert killed == []
    agent.kill_session(new)
    assert killed == ["new"]
    monkeypatch.setattr(agent.mod.GLib, "source_remove", lambda i: removed.append(i))
    agent.release = lambda: None
    agent.ready_id, agent.state = 42, "starting"
    agent.on_session_end(1, "")
    assert removed == [42] and agent.ready_id == 0


def test_agent_takes_splashes_away_with_dropped_opens(agent):
    """Stop, or ARM translation switched on while Android starts, drops the
    opens that wait for Android: their splashes go too (they stayed up for
    READY_TIMEOUT, seen in the VM 2026-12-18)."""
    closed = []
    agent.close_splash = lambda pkg: closed.append(pkg) or agent.splashes.pop(pkg, None)
    agent.stop = lambda: None
    for drop in (agent.m_Stop, lambda: agent.with_android_stopped(lambda: None)):
        agent.state, agent.splashes, agent.pending = "starting", {"a.b": object()}, [("launch", "a.b")]
        drop()
        assert agent.pending == [] and agent.splashes == {} and closed[-1] == "a.b"


def test_agent_says_which_windows(agent, monkeypatch):
    assert agent.windows_state() == "kiteos" and agent.own_windows()
    monkeypatch.setattr(agent.mod.os, "getuid", lambda: 1001)
    assert agent.windows_state() == "account" and not agent.own_windows()
    monkeypatch.setattr(agent.mod.windows, "packaged", lambda folder=None: False)
    assert agent.windows_state() == "missing"


def test_agent_installs_set_up_apps_once_each(agent, monkeypatch, tmp_path):
    files = tmp_path / "apks"
    files.mkdir()
    monkeypatch.setattr(agent.mod.paths, "app_file", lambda name: str(files / (name + ".apk")))
    for name in agent.mod.pins.APPS["MICROG"]:
        (files / (name + ".apk")).write_bytes(b"apk")
    shas = {n: n.lower() for n in agent.mod.pins.APPS["MICROG"]}
    monkeypatch.setattr(agent.mod.pins, "installed", lambda path=None: {"variant": "MICROG", "apps": dict(shas)})
    settings = {}
    monkeypatch.setattr(agent.mod.shares, "load_settings", lambda path=None: json.loads(json.dumps(settings)))
    monkeypatch.setattr(agent.mod.shares, "save_settings", lambda data, path=None: settings.update(data))
    installed, helpers = [], []
    agent.spawn = lambda argv, done, lines=None: (installed.append(os.path.basename(argv[-1])), done(0, ""))
    agent.run_helper = lambda program, args, done, **k: (helpers.append(args), done(True, ""))
    restarts = []
    agent.restart = lambda: restarts.append(True)
    monkeypatch.setattr(agent.mod.GLib, "timeout_add_seconds", lambda *a: 0)
    agent.sync_apps(first=True)
    assert installed == [n + ".apk" for n in agent.mod.pins.APPS["MICROG"]]
    assert helpers == [["microg"]] and settings["apps"] == shas and agent.ops == 0
    assert restarts == [True]                                       # once, after microG (its wiki)
    del installed[:], helpers[:], restarts[:]
    agent.sync_apps(first=False)                                    # nothing new pinned: nothing
    assert installed == [] and helpers == []
    shas["AURORA"] = "newer"
    agent.sync_apps(first=False)                                    # a newer Aurora pinned: only that
    assert installed == ["AURORA.apk"] and helpers == [] and settings["apps"]["AURORA"] == "newer"


def test_agent_gives_a_moved_android_the_microg_apps(agent, monkeypatch, tmp_path):
    """Moved from Android only (the record has F-Droid only) or 1.1.0's (no
    record at all): every microG app goes in, then microG's step."""
    files = tmp_path / "apks"
    files.mkdir()
    monkeypatch.setattr(agent.mod.paths, "app_file", lambda name: str(files / (name + ".apk")))
    for name in agent.mod.pins.APPS["MICROG"]:
        (files / (name + ".apk")).write_bytes(b"apk")
    monkeypatch.setattr(agent.mod.pins, "installed", lambda path=None: {
        "variant": "MICROG", "apps": {n: n.lower() for n in agent.mod.pins.APPS["MICROG"]}})
    for record in ({"FDROID": "x"}, None):
        settings = {"apps": record} if record else {}
        monkeypatch.setattr(agent.mod.shares, "load_settings", lambda path=None: json.loads(json.dumps(settings)))
        monkeypatch.setattr(agent.mod.shares, "save_settings", lambda data, path=None: settings.update(data))
        installed, helpers = [], []
        agent.spawn = lambda argv, done, lines=None: (installed.append(os.path.basename(argv[-1])), done(0, ""))
        agent.run_helper = lambda program, args, done, **k: (helpers.append(args), done(True, ""))
        agent.restart = lambda: None
        monkeypatch.setattr(agent.mod.GLib, "timeout_add_seconds", lambda *a: 0)
        agent.sync_apps(first=False)
        assert installed == [n + ".apk" for n in agent.mod.pins.APPS["MICROG"]] and helpers == [["microg"]]


def test_agent_moves_an_old_set_up_to_microg(agent, monkeypatch):
    runs = []
    agent.run_setup = lambda args, erase=False, **k: runs.append((args, erase))
    agent.state = "stopped"
    for variant, erase in (("VANILLA", False), ("GAPPS", True)):
        monkeypatch.setattr(agent.mod.pins, "installed", lambda path=None, v=variant: {"variant": v})
        agent.migrate_old()
        assert runs[-1] == (["install", "MICROG"], erase) and agent.said[-1][0] == "info"
    monkeypatch.setattr(agent.mod.pins, "installed", lambda path=None: {"variant": "MICROG"})
    agent.migrate_old()                                             # already there: nothing
    assert len(runs) == 2
    with pytest.raises(agent.mod.Failure):
        agent.m_Setup("VANILLA")


# ---------------------------------------------------- the Android Subsystem --
def manager():
    return load_script("kite_android_app", os.path.join(LIB, "kite-android"))


def test_manager_words_cover_every_choice():
    m = manager()
    assert m.VARIANTS == pins.VARIANTS and m.OFFERED == pins.OFFERED
    for table in (m.VARIANT_TEXT, m.CHANGE_NAMES, m.VARIANT_ICONS):
        assert set(table) == set(pins.VARIANTS)
    assert set(m.WINDOW_WORDS) == {"kiteos", "missing", "account"}
    for what in helper.WHAT_NAMES:                                  # every download has a name in the window
        text, _frac = m.progress_words({"step": "download", "what": what, "done": 1, "total": 2})
        assert what not in text or what in ("system", "vendor"), text
    assert m.size_words(1.2e9) == "1.2 GB" and m.size_words(75e6) == "75 MB"
    assert m.progress_words({"step": "paused", "what": "system", "done": 143e6, "total": 847e6}) == (
        "Download paused: Android, 143 MB of 847 MB.", 143 / 847)


def test_manager_pages_draw(monkeypatch):
    """Both pages built from a status, as the agent sends it (needs a display
    and a session bus: skipped in the CI container)."""
    if not (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) or not os.environ.get(
            "DBUS_SESSION_BUS_ADDRESS"):
        pytest.skip("no display or session bus")
    gi = pytest.importorskip("gi")
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk
    m = manager()
    app = m.make_app([])
    app.register(None)
    app.activate()
    main = app.main
    main.refresh = lambda: None
    pinned = pins.load(os.path.join(PKG, "usr", "share", "kite", "android", "images.conf"))
    for variant, state in ((None, "unset"), ("MICROG", "stopped"), ("GAPPS", "frozen")):
        have = {"variant": variant} if variant else None
        main.status = {"state": state, "error": "", "progress": None, "variant": variant, "description": "Android",
                       "update": True, "download": {v: pins.download_size(pinned, v) for v in pins.OFFERED},
                       "erases": [v for v in pins.OFFERED if pins.erases(have, v)], "free": 8e10,
                       "windows": "missing", "apps": [], "shares": [], "android_id": "",
                       "arm": {"available": False}, "register_url": "", "freeze_after": 10, "stop_after": 300,
                       "stop_after_saving": 60}
        main.show()
        texts = []

        def walk(w):
            if isinstance(w, Gtk.Label):
                texts.append(w.get_text())
            if isinstance(w, Gtk.Container):
                for c in w.get_children():
                    walk(c)
        walk(main.holder)
        if state == "unset":
            assert "With microG" in texts
        else:
            assert m.WINDOW_WORDS["missing"] in texts
            others = [m.CHANGE_NAMES[v] for v in pins.OFFERED if v != variant]   # an old set-up: to microG
            assert all(any(o in t for t in texts) for o in others)
            assert not any("Android only" in t or "with Google Play" in t for t in texts if t.startswith("Change"))
    main.win.destroy()


def test_splash_refuses_bad_arguments():
    splash = load_script("kite_android_splash", os.path.join(LIB, "kite-android-splash"))
    with contextlib.redirect_stderr(io.StringIO()):
        assert splash.main(["x"]) == 2
        assert splash.main(["x", "not a package; rm", "Name", "icon"]) == 2


# ------------------------------------------------ other packages it touches --
def test_app_centre_offers_it():
    text = open(os.path.join(ROOT, "packages", "kite-storage", "usr", "bin", "kite-app-centre"),
                encoding="utf-8").read()
    assert '("kite-android", "KiteOS Android Subsystem"' in text
    assert "Aurora Store (with microG)" in text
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
    assert "Package: kite-android" in control and "kite-waydroid (>= 1.6.3" in control
    assert "Version: 1.2.1" in control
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
    # an upgrade restarts the agents (which stop Android, thawing it first) before Waydroid's container
    # service is stopped: the other way round leaves a frozen container nothing can stop
    postinst = open(os.path.join(PKG, "DEBIAN", "postinst"), encoding="utf-8").read()
    assert postinst.index("try-restart kite-androidd.service") < postinst.index("disable $now waydroid-container")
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


def test_agent_pauses_the_set_up_with_its_window_and_carries_on(agent, monkeypatch, tmp_path):
    """Owner, 2026-12-18: closing the Android Subsystem's window pauses the
    download; opening it again carries on (also after the agent ended)."""
    mod, runs = agent.mod, []
    pause = tmp_path / "run" / "setup-pause"
    monkeypatch.setattr(mod.pins, "installed", lambda path=None: None)
    agent.state = "unset"

    def run_helper(program, args, done, progress=False, stdin_path=None, paused=None):
        runs.append((list(args), done, paused))
        agent.helper = object()
    agent.run_helper = run_helper
    agent.manager_vanished()                 # the agent started before any window: nothing to pause
    assert not pause.exists()
    agent.manager_appeared()
    agent.m_Setup("MICROG")
    assert runs[-1][0] == ["install", "MICROG"] and agent.state == "setting-up"
    agent.progress = {"step": "download", "what": "system", "done": 143, "total": 847}
    agent.manager_vanished()
    assert pause.exists()
    agent.helper = None
    runs[-1][2]()                            # kite-android-setup ended with PAUSED
    assert not pause.exists() and agent.state == "unset" and agent.setup is None
    assert json.loads(agent.m_Status())["paused"] == {"step": "paused", "what": "system", "done": 143, "total": 847}
    assert any("paused" in text for _k, text in agent.said)
    # a new agent (the old one ended while idle) still knows
    again = mod.Agent(None)
    assert again.paused["args"] == ["install", "MICROG"] and again.paused["progress"]["done"] == 143
    agent.manager_appeared()                 # the window opens again
    assert runs[-1][0] == ["install", "MICROG"] and agent.state == "setting-up"
    assert agent.paused is None and mod.load_paused() is None
    agent.start = lambda: None
    runs[-1][1](True, "")                    # finished: nothing left to carry on
    assert agent.paused is None and not pause.exists()


def test_agent_window_closing_without_a_set_up_pauses_nothing(agent, tmp_path):
    agent.manager_appeared()
    agent.manager_vanished()
    assert not (tmp_path / "run" / "setup-pause").exists() and agent.paused is None
