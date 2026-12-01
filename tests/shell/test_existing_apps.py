"""App Centre (kite-storage) and the Drivers window (kite-system) on the new
desktop: the data behind the restyled windows, the KiteOS toolkit guarded,
the launchers. No display needed."""
import gzip
import importlib.machinery
import importlib.util
import os
import subprocess
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
KD = os.path.join(REPO, "packages", "kite-system", "usr", "sbin", "kite-drivers")
AC = os.path.join(REPO, "packages", "kite-storage", "usr", "bin", "kite-app-centre")
APPS = os.path.join(REPO, "packages", "kite-storage", "usr", "share", "applications")


def load(path, name):
    loader = importlib.machinery.SourceFileLoader(name, path)
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


# ------------------------------------------------------------------ Drivers --
class FakeSurvey:
    managed = ["firmware-atheros", "firmware-iwlwifi", "firmware-realtek", "intel-microcode"]
    need = {"firmware-iwlwifi": [], "firmware-realtek": []}
    have = {"firmware-realtek", "firmware-atheros"}


def test_driver_rows_match_what_the_command_prints():
    kd = load(KD, "kd_rows")
    rows = {r["package"]: r for r in kd.survey_rows(FakeSurvey())}
    assert rows["firmware-iwlwifi"]["kind"] == "missing" and rows["firmware-iwlwifi"]["state"] == "Missing"
    assert rows["firmware-realtek"]["kind"] == "ok" and rows["firmware-realtek"]["state"] == "In use"
    assert rows["firmware-atheros"]["kind"] == "idle"
    assert rows["intel-microcode"]["kind"] == "absent" and rows["intel-microcode"]["state"] == "Not installed"
    assert rows["firmware-iwlwifi"]["name"] == "Intel Wi-Fi and Bluetooth"


def test_driver_window_data(tmp_path, monkeypatch):
    index = tmp_path / "index.gz"
    with gzip.open(str(index), "wt") as f:
        f.write("firmware-iwlwifi\tiwlwifi-so-a0.ucode\nfirmware-realtek\trtl_nic/rtl8168h-2.fw\n")
    klog = tmp_path / "klog"
    klog.write_text("firmware: failed to load iwlwifi-so-a0.ucode (-2)\n"
                    "firmware: failed to load ath10k/none.bin (-2)\n")
    monkeypatch.setenv("KITE_FW_INDEX", str(index))
    monkeypatch.setenv("KITE_KLOG", str(klog))
    monkeypatch.setenv("KITE_SYS", str(tmp_path / "sys"))
    monkeypatch.setenv("KITE_STICK", str(tmp_path / "no-stick"))
    kd = load(KD, "kd_data")
    data = kd.window_data()
    assert not data["no_list"] and data["missing"]
    assert [r["package"] for r in data["rows"] if r["kind"] == "missing"] == ["firmware-iwlwifi"]
    assert any("ath10k/none.bin" in n for n in data["notes"])
    monkeypatch.setenv("KITE_FW_INDEX", str(tmp_path / "missing.gz"))
    assert load(KD, "kd_nolist").window_data()["no_list"]


def test_drivers_command_line_unchanged():
    text = read(KD)
    assert 'if args == ["--window"]:' in text and "return window()" in text
    # the window draws without X11, with the toolkit when it is there
    for word in ("GdkX11", "Wnck", "xprop", "wmctrl"):
        assert word not in text
    assert "import kiteui" in text and "except Exception" in text


# --------------------------------------------------------------- App Centre --
def test_app_centre_loads_without_gtk_or_toolkit(monkeypatch):
    monkeypatch.setenv("KITE_NO_GTK", "1")
    ac = load(AC, "ac_nogtk")
    assert ac.Gtk is None and ac.kiteui is None and ac.WM_CLASS == "kite-apps"
    assert ac.ICON == "kite-apps" and ac.ICON_FALLBACK == "system-software-install"


def test_app_centre_help_and_bad_arguments():
    env = dict(os.environ, KITE_NO_GTK="1")
    r = subprocess.run([sys.executable, AC, "--help"], env=env, stdout=subprocess.PIPE, universal_newlines=True)
    assert r.returncode == 0 and "--install-file" in r.stdout
    assert subprocess.run([sys.executable, AC, "--nonsense"], env=env, stderr=subprocess.DEVNULL).returncode == 2


def test_app_centre_has_no_x11_window_lookups():
    text = read(AC)
    for word in ("GdkX11", "Wnck", "xprop", "wmctrl", "XOpenDisplay"):
        assert word not in text


def test_app_centre_launchers():
    main = read(os.path.join(APPS, "kite-apps.desktop")).splitlines()
    assert "Icon=kite-apps" in main and "StartupWMClass=kite-apps" in main and "Exec=kite-app-centre" in main
    deb = read(os.path.join(APPS, "kite-install-package.desktop")).splitlines()
    assert "Exec=kite-app-centre --install-file %f" in deb and "NoDisplay=true" in deb
    assert not any(line.startswith("StartupWMClass=") for line in deb)
