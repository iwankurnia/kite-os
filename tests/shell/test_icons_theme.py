"""Checks of the KiteOS icon theme and its generator (artwork/icons/kite-icons.py).

The committed theme in packages/kite-shell/usr/share/icons/KiteOS must be
exactly what a fresh run of the generator writes (with --copies), every name
KiteOS asks for must be there, and the symbolic set must be recolourable by
GTK (fills of one colour, no strokes).
"""
import configparser
import filecmp
import importlib.util
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
GENERATOR = os.path.join(ROOT, "artwork", "icons", "kite-icons.py")
COMMITTED = os.path.join(ROOT, "packages", "kite-shell", "usr", "share", "icons", "KiteOS")
SVG = "{http://www.w3.org/2000/svg}"

APPS = """kite-start kite-taskview kite-files kite-terminal kite-text kite-images kite-preview kite-calc kite-screenshot kite-settings kite-tasks
kite-apps kite-drivers kiteos-install kiteos kite-lock kite-power kite-login-settings kite-music kite-video kite-camera
kite-weather kite-phone kite-firewall kite-clock kite-recorder system-file-manager utilities-terminal accessories-text-editor accessories-calculator
preferences-system preferences-desktop utilities-system-monitor system-software-install
applets-screenshooter image-viewer multimedia-video-player multimedia-audio-player
application-default-icon""".split()
PLACES = """folder folder-open folder-documents folder-download folder-music folder-pictures folder-videos
folder-templates folder-publicshare folder-remote user-home user-desktop user-trash user-trash-full
network-workgroup network-server start-here folder-projects folder-code folder-games folder-locked folder-favourites
folder-blue folder-teal folder-green folder-red folder-violet folder-grey""".split()
DEVICES = """computer drive-harddisk drive-harddisk-solidstate drive-removable-media media-flash media-optical
phone printer camera-photo audio-headphones input-keyboard input-mouse input-touchpad video-display
network-wired network-wireless battery computer-desktop tv watch audio-earbuds cpu video-card memory projector
drive-network drive-harddisk-external network-nas security-key ac-adapter input-pen""".split()
MIMETYPES = """text-x-generic text-plain text-html text-x-script x-office-document x-office-spreadsheet
x-office-presentation application-pdf image-x-generic audio-x-generic video-x-generic package-x-generic
application-x-archive application-zip application-x-tar application-x-7z-compressed application-x-executable
application-vnd.debian.binary-package application-json application-x-cd-image font-x-generic
application-x-desktop inode-directory unknown text-markdown text-csv text-css text-x-python text-x-log text-x-config
application-vnd.sqlite3 application-epub+zip application-x-bittorrent application-x-subrip image-svg+xml model-x-generic
message-rfc822 application-x-ms-dos-executable application-vnd.android.package-archive""".split()
SYMBOLIC = """go-previous go-next go-up go-down go-home list-add list-remove edit-copy edit-cut edit-paste
edit-delete edit-find edit-select-all edit-undo edit-redo edit-clear document-new document-open document-save
document-print document-send document-edit folder-new view-grid view-list view-refresh view-more
view-sort-ascending view-sort-descending view-fullscreen view-restore window-close window-minimize
window-maximize window-restore open-menu system-search zoom-in zoom-out zoom-fit-best object-rotate-left
object-rotate-right object-select media-playback-start media-playback-pause media-playback-stop
media-skip-forward media-skip-backward pan-up pan-down pan-start pan-end emblem-ok emblem-favorite pin
system-shutdown system-reboot system-suspend system-lock-screen system-log-out kite-start kite-search
kite-taskview kite-screen-share
network-wireless-signal-none network-wireless-signal-weak network-wireless-signal-ok
network-wireless-signal-good network-wireless-signal-excellent network-wireless-offline
network-wireless-disabled network-wireless-encrypted network-wired network-wired-disconnected
network-offline network-vpn airplane-mode bluetooth-active bluetooth-disabled audio-volume-muted
audio-volume-low audio-volume-medium audio-volume-high microphone-sensitivity-muted
microphone-sensitivity-high battery-missing display-brightness night-light notifications
notifications-disabled power-profile-power-saver power-profile-balanced power-profile-performance
changes-prevent changes-allow dialog-warning dialog-error dialog-information dialog-question
dialog-password avatar-default caps-lock content-loading software-update-available
folder user-home user-desktop folder-documents folder-download folder-music folder-pictures folder-videos
user-trash user-trash-full network-server drive-harddisk drive-removable-media media-eject computer phone
printer input-keyboard input-mouse input-touchpad video-display audio-speakers audio-headphones camera
fingerprint
preferences-system-network preferences-system-bluetooth preferences-desktop-display
preferences-desktop-sound preferences-desktop-wallpaper preferences-desktop-keyboard preferences-system-time
preferences-system-users preferences-desktop-apps preferences-system-drivers preferences-system-power
help-about applications-system utilities-terminal accessories-text-editor accessories-calculator
image-viewer""".split()
SYMBOLIC += [f"battery-level-{n}{c}" for n in range(0, 101, 10) for c in ("", "-charging")]


def load_generator():
    spec = importlib.util.spec_from_file_location("kite_icons", GENERATOR)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run(target, *extra):
    return subprocess.run([sys.executable, GENERATOR, str(target), *extra],
                          capture_output=True, text=True, check=False)


@pytest.fixture(scope="module")
def theme(tmp_path_factory):
    out = tmp_path_factory.mktemp("theme") / "KiteOS"
    r = run(out, "--copies")
    assert r.returncode == 0, r.stderr
    assert r.stderr == ""
    return out


def files_of(top):
    out = {}
    for root, _dirs, names in os.walk(top):
        for n in names:
            p = os.path.join(root, n)
            out[os.path.relpath(p, top).replace(os.sep, "/")] = p
    return out


def by_name(top):
    """name -> list of relative paths (without .svg)."""
    names = {}
    for rel in files_of(top):
        if rel.endswith(".svg"):
            names.setdefault(rel.rsplit("/", 1)[1][:-4], []).append(rel)
    return names


def test_every_listed_name_exists(theme):
    names = by_name(theme)
    missing = []
    for group, wanted, suffix in (("scalable/apps", APPS, ""), ("scalable/places", PLACES, ""),
                                  ("scalable/devices", DEVICES, ""), ("scalable/mimetypes", MIMETYPES, ""),
                                  ("symbolic/", SYMBOLIC, "-symbolic")):
        for n in wanted:
            if not any(rel.startswith(group) for rel in names.get(n + suffix, [])):
                missing.append(f"{group} {n}{suffix}")
    assert not missing, missing


def test_svgs_parse_and_have_the_right_box(theme):
    for rel, path in files_of(theme).items():
        if not rel.endswith(".svg"):
            continue
        root = ET.parse(path).getroot()
        assert root.tag == SVG + "svg", rel
        want = "0 0 16 16" if rel.startswith("symbolic/") else "0 0 64 64"
        assert root.get("viewBox") == want, rel
        text = open(path, encoding="utf-8").read()
        assert "<image" not in text and "<filter" not in text and "data:" not in text, rel
        assert len(text) < 16000, f"{rel} is {len(text)} bytes"


def test_every_app_has_a_tone_and_every_tone_an_app():
    """An app drawn without its own line in TONE_OF would silently be Start's
    blue to violet; a name in the table that is not drawn is a typing mistake."""
    gen = load_generator()
    drawn = {n for d, n in gen.FILES if d == "scalable/apps"}
    fixed = {"kite-start", "kite-launcher", "kite-taskview", "kiteos"}       # the buttons and the mark: their own colours
    assert drawn - set(gen.TONE_OF) - gen.BRANDS == fixed
    assert not gen.BRANDS & set(gen.TONE_OF)
    assert set(gen.TONE_OF) <= drawn
    assert set(gen.TONE_OF.values()) <= set(gen.TONES)


def test_apps_people_install_have_a_drawing(theme):
    """The apps on the ISO, App Centre's own picks and the owner's web apps."""
    apps = {rel.rsplit("/", 1)[1][:-4] for rel in files_of(theme) if rel.startswith("scalable/apps/")}
    wanted = """brave-browser vscode onlyoffice-desktopeditors org.gnome.SimpleScan gvim firefox google-chrome gimp
org.inkscape.Inkscape inkscape libreoffice-writer libreoffice-calc libreoffice-impress thunderbird vlc audacity shotwell
kdenlive keepassxc transmission org.gnome.DiskUtility geany discord steam spotify telegram slack teams zoom dbeaver postman
docker-desktop brave-cinhimbnkkaeohfgghhklpknlkffjgod-Default brave-hnpfjngllnobngcgfapefoaidbinmjnm-Default whatsapp-business""".split()
    assert not [n for n in wanted if n not in apps]


def test_web_app_ids_are_the_hash_of_their_address():
    """Chromium's ID of an installed web app: SHA-256 twice, 32 hex digits as a to p."""
    import hashlib
    gen = load_generator()
    for app, url in (("youtube-music", "https://music.youtube.com/?source=pwa"), ("whatsapp", "https://web.whatsapp.com/"),
                     ("gmail", "https://mail.google.com/mail/?usp=installed_webapp"), ("outlook", "https://outlook.office.com/mail/"),
                     ("claude", "https://claude.ai/"), ("chatgpt", "https://chatgpt.com/"), ("spotify", "https://open.spotify.com/?utm_source=pwa_install")):
        digest = hashlib.sha256(hashlib.sha256(url.encode()).digest()).hexdigest()[:32]
        app_id = "".join(chr(97 + int(c, 16)) for c in digest)
        for browser in ("brave", "chrome"):
            assert gen.ALIASES[("scalable/apps", f"{browser}-{app_id}-Default")] == ("scalable/apps", app)


def test_symbolic_icons_are_one_colour_and_fills_only(theme):
    gen = load_generator()
    for rel, path in files_of(theme).items():
        if not rel.startswith("symbolic/"):
            continue
        assert rel.endswith("-symbolic.svg"), rel
        text = open(path, encoding="utf-8").read()
        assert "stroke" not in text, rel
        assert "Gradient" not in text, rel
        colours = set(re.findall(r'fill="([^"]+)"', text))
        assert colours == {gen.SYM_COLOUR}, (rel, colours)


def test_index_theme_lists_every_directory(theme):
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.optionxform = str
    cfg.read(os.path.join(theme, "index.theme"), encoding="utf-8")
    head = cfg["Icon Theme"]
    assert head["Name"] == "KiteOS"
    assert head["Inherits"] == "Adwaita,hicolor"
    listed = head["Directories"].split(",")
    on_disk = sorted({rel.rsplit("/", 1)[0] for rel in files_of(theme) if rel.endswith(".svg")})
    assert sorted(listed) == on_disk
    for d in listed:
        sec = cfg[d]
        assert sec["Type"] == "Scalable"
        assert sec["Context"]
        assert int(sec["MinSize"]) <= int(sec["Size"]) <= int(sec["MaxSize"]) == 512
        assert int(sec["MinSize"]) <= 16


def test_no_dangling_aliases():
    gen = load_generator()
    for key in gen.ALIASES:
        assert gen.resolve(key) in gen.FILES, key


def test_two_runs_are_identical(tmp_path, theme):
    again = tmp_path / "KiteOS"
    assert run(again, "--copies").returncode == 0
    a, b = files_of(theme), files_of(again)
    assert sorted(a) == sorted(b)
    for rel in a:
        assert filecmp.cmp(a[rel], b[rel], shallow=False), rel


def test_committed_theme_equals_a_fresh_run(theme):
    a, b = files_of(theme), files_of(COMMITTED)
    assert sorted(a) == sorted(b), "re-run artwork/icons/kite-icons.py ... --copies and commit the result"
    for rel in a:
        assert filecmp.cmp(a[rel], b[rel], shallow=False), rel


def test_symlinks_mode_points_at_real_files(tmp_path):
    out = tmp_path / "KiteOS"
    r = run(out)
    assert r.returncode == 0, r.stderr
    for rel, path in files_of(out).items():
        if os.path.islink(path):
            assert os.path.isfile(os.path.realpath(path)), rel


def test_list_prints_names_without_writing(tmp_path):
    r = subprocess.run([sys.executable, GENERATOR, "--list"], capture_output=True, text=True, check=True)
    lines = r.stdout.split()
    assert "scalable/apps/kite-files" in lines and "symbolic/actions/go-next-symbolic" in lines
    assert len(lines) == len(set(lines))


def test_coverage_audit_is_complete(theme):
    """Every name artwork/icons/COVERAGE.md lists as present or alias exists in the theme,
    and the audit lists nothing as missing."""
    rows = []
    for ln in open(os.path.join(ROOT, "artwork", "icons", "COVERAGE.md"), encoding="utf-8"):
        m = re.match(r"\| `([^`]+)` \| ([^|]+) \|", ln)
        if m:
            rows.append((m.group(1), m.group(2).strip()))
    assert len(rows) > 400
    assert not [n for n, st in rows if st == "MISSING"]
    names = by_name(theme)
    absent = [n for n, st in rows if st in ("present", "alias") and n not in names]
    assert not absent, absent


def test_coverage_audit_is_up_to_date():
    """COVERAGE.md is what coverage.py writes now (re-run it after adding icons or names)."""
    spec = importlib.util.spec_from_file_location("coverage_audit", os.path.join(ROOT, "artwork", "icons",
                                                                                   "coverage.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    missing = [n for n, st, _ in mod.classify() if st == "MISSING"]
    assert not missing, f"names KiteOS asks for that the theme lacks: {missing}"
