"""The picture between the login page and the desktop (owner, 2026-12-22): its files, who shows them and when it
goes (kitelock/cover.py, kiteshell/cover.py, kite-greeter-cage, kite-session, the plug-in kite-cover and
patches/wayfire/02-first-frame.patch). No screen, no compositor; the drawing itself is checked in a real session
(docs/HANDOFF.md)."""
import os
import re
import shutil
import stat
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
PKG = os.path.join(REPO, "packages", "kite-shell")
SHELL = os.path.join(PKG, "usr", "lib", "kite", "shell")
SRC = os.path.join(REPO, "compositor", "kite-wayfire")
if SHELL not in sys.path:
    sys.path.insert(0, SHELL)

cairo = pytest.importorskip("cairo")
from kitelock import cover as pictures  # noqa: E402
from kiteshell import cover  # noqa: E402


def read(*path):
    with open(os.path.join(*path), encoding="utf-8") as f:
        return f.read()


def picture(width=160, height=100, colour=(0.4, 0.2, 0.6)):
    still = cairo.ImageSurface(cairo.FORMAT_RGB24, width, height)
    cr = cairo.Context(still)
    cr.set_source_rgb(*colour)
    cr.paint()
    return still


def bytes_of(surface):
    surface.flush()
    w = surface.get_width() * 4
    data, stride = bytes(surface.get_data()), surface.get_stride()
    return b"".join(data[y * stride:y * stride + w] for y in range(surface.get_height()))


# ------------------------------------------------------------- the files --
def test_what_is_written_is_what_is_read(tmp_path):
    still, spin = picture(), (60, 30, 40, 40)
    frames = pictures.ring_frames(still, spin, 1.0)
    target = pictures.path("welcome", 160, 100, str(tmp_path))
    assert pictures.write(target, 160, 100, still, spin, frames)
    assert os.listdir(str(tmp_path)) == ["welcome-160x100.cover"]
    assert stat.S_IMODE(os.stat(target).st_mode) == 0o644           # the session reads what the login screen wrote
    width, height, again, place, back, step = pictures.read(target)
    assert (width, height, place, step) == (160, 100, spin, pictures.STEP)
    assert bytes_of(again) == bytes_of(still)
    assert [bytes_of(f) for f in back] == [bytes_of(f) for f in frames]
    assert len(set(bytes_of(f) for f in frames)) == pictures.FRAMES     # it turns
    assert os.path.getsize(target) == 40 + 4 * 160 * 100 + 4 * 40 * 40 * len(frames)


@pytest.mark.parametrize("harm", [lambda d: d[:-1], lambda d: d + b"x", lambda d: b"KITECOV2" + d[8:],
                                  lambda d: d[:8] + b"\xff\xff\xff\xff" + d[12:], lambda d: d[:20], lambda d: b""])
def test_a_damaged_file_is_no_file(tmp_path, harm):
    target = str(tmp_path / "login-160x100.cover")
    still, spin = picture(), (60, 30, 40, 40)
    pictures.write(target, 160, 100, still, spin, pictures.ring_frames(still, spin, 1.0))
    with open(target, "rb") as f:
        data = f.read()
    with open(target, "wb") as f:
        f.write(harm(data))
    assert pictures.read(target) is None


def test_the_format_is_the_c_header_s():
    header = read(SRC, "src", "kite-cover-file.h")
    assert '#define KITE_COVER_MAGIC "%s"' % pictures.MAGIC.decode() in header
    fields = re.search(r"struct kite_cover_header\s*\{(.*?)\};", header, re.S).group(1)
    names = re.findall(r"\b(\w+)(?=[,;\[])", re.sub(r"/\*.*?\*/", "", fields, flags=re.S))
    assert [n for n in names if n != "8"] == ["magic", "width", "height", "spin_x", "spin_y", "spin_w", "spin_h",
                                              "spin_frames", "spin_ms"]
    assert pictures.HEADER.size == 8 + 8 * 4


def test_words_go_under_the_spinner_and_nowhere_else():
    pytest.importorskip("gi")
    still, spin = picture(400, 300), (180, 100, 40, 40)
    before = bytes_of(still)
    try:
        pictures.words(still, spin, 1.0, "Signing out")
    except (ValueError, ImportError) as e:
        pytest.skip(str(e))
    after = bytes_of(still)
    rows = [y for y in range(300) if before[y * 1600:(y + 1) * 1600] != after[y * 1600:(y + 1) * 1600]]
    assert rows and rows[0] >= 140 and rows[-1] < 140 + 14 + 40


def test_the_console_s_colour_is_the_picture_s_average(tmp_path):
    pictures.save_tone(picture(333, 77, (1.0, 0.5, 0.0)), str(tmp_path))
    text = (tmp_path / "tone").read_text()
    assert re.match(r"^[0-9a-f]{6}\n$", text)
    red, green, blue = (int(text[i:i + 2], 16) for i in (0, 2, 4))
    assert red >= 253 and 125 <= green <= 130 and blue <= 2


def test_only_the_pictures_in_use_are_kept(tmp_path):
    for name in ("login-1x1.cover", "login-2x2.cover", "x.123.new", "index.json", "tone", "person"):
        (tmp_path / name).write_text("x")
    pictures.tidy({"login-1x1.cover", "index.json", "tone"}, str(tmp_path))
    assert sorted(os.listdir(str(tmp_path))) == ["index.json", "login-1x1.cover", "person", "tone"]


# ------------------------------------------------------- the login screen --
def cage_wrapper(tmp_path, tone=None, **more):
    """Runs kite-greeter-cage with stand-ins for the programs it starts; returns what they were told."""
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    log = tmp_path / "log"
    for name in ("cage", "systemd-cat"):
        (bin_ / name).write_text('#!/bin/sh\n[ "$3" = true ] && exit %d\necho "%s $* KITE_COVER=$KITE_COVER" >> "%s"\n'
                                 % (more.get("journal", 0), name, log))
        (bin_ / name).chmod(0o755)
    covers = tmp_path / "covers"
    covers.mkdir()
    if tone is not None:
        (covers / "tone").write_text(tone)
    if "person" in more:
        (covers / "person").write_text(more["person"] + "\n")
        (covers / "login-1x1.cover").write_text("x")
    env = {"PATH": "%s:%s" % (bin_, os.environ["PATH"]), "KITE_KEYBOARD_FILE": str(tmp_path / "none"),
           "KITE_COVER_DIR": str(covers)}
    command = ["sh", os.path.join(SHELL, "kite-greeter-cage")]
    if more.get("terminal"):
        command = ["script", "-qec", " ".join(command), "/dev/null"]
    out = subprocess.run(command, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE).stdout
    return log.read_text(), out, str(covers)


def test_the_login_screen_s_compositor_is_given_the_picture(tmp_path):
    said, out, covers = cage_wrapper(tmp_path, "7a7585\n")
    assert said == "systemd-cat -t kite-greeter cage -s -d -- /usr/lib/kite/shell/kite-greeter " \
                   "KITE_COVER=%s/login-%%ux%%u.cover\n" % covers
    assert out == b""                                                # no terminal: nothing for the console


@pytest.mark.parametrize("person, stays", [("root", True), ("nobody-of-that-name", False), ("", False),
                                           ("--help", False), ("$(touch x)", False)])
def test_nobody_whose_account_is_gone_is_shown(tmp_path, person, stays):
    if not shutil.which("getent"):
        pytest.skip("no getent")
    _said, _out, covers = cage_wrapper(tmp_path, "7a7585\n", person=person)
    assert ("login-1x1.cover" in os.listdir(covers)) is stays
    assert pictures.person_is_there(covers) is stays
    assert "tone" in os.listdir(covers) and not os.path.exists("x")


def test_without_a_journal_the_login_screen_still_comes(tmp_path):
    said, _out, _covers = cage_wrapper(tmp_path, journal=1)
    assert said.startswith("cage -s -d -- /usr/lib/kite/shell/kite-greeter ")


@pytest.mark.parametrize("tone, wanted", [("7a7585\n", b"\033]P07a7585\033[?25l"), (None, b""),
                                          ("\033]0;x\n", b""), ("7a75857\n", b""), ("", b"")])
def test_only_a_colour_reaches_the_console(tmp_path, tone, wanted):
    if not shutil.which("script"):
        pytest.skip("no script(1)")
    _said, out, _covers = cage_wrapper(tmp_path, tone, terminal=True)
    assert out == wanted


def test_the_session_takes_no_other_picture_from_its_environment():
    text = read(SHELL, "kite-session")
    part = text[text.index("case ${KITE_COVER:-} in"):text.index("export KITE_COVER") + len("export KITE_COVER")]
    for given, wanted in (("/var/cache/kite-cover/welcome-%ux%u.cover", "/var/cache/kite-cover/welcome-%ux%u.cover"),
                          ("/tmp/x-%ux%u.cover", "plain"), ("", "plain"),
                          ("/var/cache/kite-cover/welcome-1x1.cover", "plain")):
        got = subprocess.run(["sh", "-euc", part + '\nprintf %s "$KITE_COVER"'], env=dict(os.environ, KITE_COVER=given),
                             stdout=subprocess.PIPE).stdout.decode()
        assert got == wanted
    assert text.index("export KITE_COVER") < text.index("exec wayfire")


# ------------------------------------------------------------- the shell --
class Plugin:
    """kite-cover, as far as its IPC goes."""

    def __init__(self, monkeypatch, *states):
        self.asked, self.states = [], list(states)
        monkeypatch.setattr(cover.wf, "call", self.call)
        monkeypatch.setattr(cover.time, "sleep", lambda s: None)

    def call(self, method, data=None, timeout=None):
        self.asked.append((method.split("/")[1], data))
        if not self.states:
            raise cover.wf.Error("no such method")
        if method.endswith("/state"):
            return self.states.pop(0) if len(self.states) > 1 else self.states[0]
        return {"result": "ok"}


OPEN, COMING, COVERED = ({"active": a, "covered": c} for a, c in ((False, False), (True, False), (True, True)))


def test_hold_waits_until_the_screen_is_covered(monkeypatch):
    plugin = Plugin(monkeypatch, COMING, COMING, COVERED)
    assert cover.hold(limit=900) is True
    assert [what for what, _ in plugin.asked] == ["hold", "state", "state", "state"]
    assert plugin.asked[0][1] == {"limit": 900}


def test_a_screen_that_is_off_holds_nothing_up(monkeypatch):
    plugin = Plugin(monkeypatch, COMING)
    assert cover.hold(wait=0.02) is False
    assert plugin.asked[-1] == ("release", {"delay": 0, "fade": 0})     # and nothing is left behind


def test_without_the_plug_in_nothing_waits(monkeypatch):
    Plugin(monkeypatch)
    assert cover.hold() is False
    assert cover.release() is False
    assert cover.gone() is True
    assert cover.goodbye() is False
    assert cover.ready(lambda: pytest.fail("must not be called")) is None


def test_a_shell_that_starts_again_later_leaves_the_screen_alone(monkeypatch):
    plugin = Plugin(monkeypatch, OPEN)
    assert cover.ready(lambda: None) is None
    assert [what for what, _ in plugin.asked] == ["state"]


def test_signing_out_shows_the_login_page_s_picture_with_its_own_words(monkeypatch, tmp_path):
    monkeypatch.setattr(pictures, "FOLDER", str(tmp_path / "covers"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    os.makedirs(str(tmp_path / "covers"))
    os.makedirs(str(tmp_path / "run"))
    still, spin = picture(400, 300), (180, 100, 40, 40)
    pictures.write(pictures.path("login", 400, 300), 400, 300, still, spin, pictures.ring_frames(still, spin, 1.0))
    pictures.save_person("root", str(tmp_path / "covers"))
    said = []
    monkeypatch.setattr(pictures, "words", lambda s, p, scale, text: said.append((p, scale, text)))
    plugin = Plugin(monkeypatch, OPEN, COVERED)
    assert cover.goodbye() is True
    assert said == [(spin, 1.0, "Signing out")]
    shown = [data for what, data in plugin.asked if what == "show"][0]
    assert shown["file"] == str(tmp_path / "run" / "kite" / "cover" / "goodbye-%ux%u.cover")
    assert os.path.isfile(shown["file"].replace("%ux%u", "400x300"))
    pictures.save_person("nobody-of-that-name", str(tmp_path / "covers"))
    assert cover.goodbye() is False


def test_the_last_picture_of_a_session_outlives_it(monkeypatch, tmp_path):
    ran = []
    monkeypatch.setattr(subprocess, "run", lambda command, **k: ran.append(command) or
                        subprocess.CompletedProcess(command, 0))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setenv("XDG_VTNR", "7")
    monkeypatch.setattr(cover, "SPLASH", "/bin/sh")
    assert cover.last() is False and ran == []                  # no picture was shown: nothing to go on with
    folder = tmp_path / "kite" / "cover"
    folder.mkdir(parents=True)
    (folder / "goodbye-1x1.cover").write_text("x")
    assert cover.last() is True
    assert ran[0][:2] == ["systemd-run", "--user"] and "--setenv=XDG_VTNR=7" in ran[0]
    assert ran[0][-2:] == ["/bin/sh", str(folder / "goodbye-%ux%u.cover")]
    quick = read(SHELL, "kiteshell", "quick.py")
    ending = quick[quick.index("def sign_out("):]
    assert ending.index("cover.goodbye()") < ending.index("before_session_end_command()") < \
        ending.index("cover.last()") < ending.index("for command in session_end_commands(")


def test_the_desktop_is_shown_before_the_parts_nobody_sees_are_started():
    text = read(SHELL, "kiteshell", "app.py")
    modules = re.search(r"^MODULES = \((.*?)\)", text, re.S | re.M).group(1)
    seen = re.findall(r'"(\w+)"', re.search(r"^SEEN = \((.*?)\)", text, re.M).group(1))
    assert re.findall(r'"(\w+)"', modules)[:len(seen)] == seen


# ------------------------------------------------------------ compositor --
def test_the_plug_in_is_loaded_described_and_required():
    meson = read(SRC, "meson.build")
    assert "'kite-cover'" in meson and "test('cover-state'" in meson and "test('kite-splash-draw'" in meson
    assert '("kite-cover", "ipc")' in read(PKG, "usr", "bin", "kite-shell-config")
    version = tuple(map(int, re.search(r"version: '([\d.]+)'", meson).group(1).split(".")))
    wants = re.search(r"kite-wayfire-plugins \(>= ([\d.]+)\)", read(PKG, "DEBIAN", "control")).group(1)
    assert version >= tuple(map(int, wants.split("."))) >= (0, 5, 40)


def test_the_pointer_comes_back_when_a_cover_goes_by_itself():
    code = re.sub(r"//.*", "", read(SRC, "src", "kite-cover.cpp"))
    going = code[code.index("void go()"):code.index("void redraw()")]
    assert going.index("end();") < going.index("on_gone();")
    assert "on_gone = [this] () { hide_cursor(cursor_hidden && any()); };" in code
    assert code.count("hide_cursor(cursor_hidden && any());") == 3      # and with a screen that comes or goes


def test_no_cover_stays_for_ever():
    code = re.sub(r"//.*", "", read(SRC, "src", "kite-cover.cpp"))
    longest = int(re.search(r"LONGEST\s*=\s*(\d+)", code).group(1))
    assert longest <= 20000
    assert code.count("LONGEST)") >= 2                      # what is asked for, and what is kept
    assert "unsetenv(\"KITE_COVER\")" in code
    for source in ("first-frame.cpp",):
        patch = read(REPO, "patches", "wayfire", "02-first-frame.patch")
        assert source in patch and "output->commit_seq" in patch


def test_the_arithmetic():
    gxx = shutil.which("g++")
    if not gxx:
        pytest.skip("no compiler")
    import tempfile
    with tempfile.TemporaryDirectory() as folder:
        out = os.path.join(folder, "state")
        subprocess.run([gxx, "-std=c++17", "-I", os.path.join(SRC, "src"), "-o", out,
                        os.path.join(SRC, "tests", "cover-state.cpp")], check=True)
        assert subprocess.run([out], stdout=subprocess.DEVNULL).returncode == 0


def test_the_lock_screen_holds_fades_and_only_then_says_it_covers():
    text = read(SHELL, "kite-lock")
    assert text.index("self.held = not os.environ.get(") < text.index("self.lock.lock_lock()")
    said = text[text.index("def on_covered("):text.index("def announce(")]
    assert "GLib.timeout_add(fade + 30, self.when_seen," in said and "tell(" not in said
    assert "if not cover.gone() and time.monotonic() < end:" in said
    # before sleep nothing is held: the lock screen is what the computer sleeps and wakes with
    assert "not os.environ.get(\"KITE_LOCK_AT_ONCE\") and" in text[:text.index("self.lock.lock_lock()")]
    powerd = read(SHELL, "kiteshell", "powerd.py")
    assert "KITE_LOCK_AT_ONCE=1" in powerd
    before = powerd[powerd.index("def lock_before_sleep("):powerd.index("def watch_upower(")]
    assert "self.spawn_lock(finished, at_once=True)" in before
    leaving = text[text.index("held = cover.hold(limit=1500)"):]
    assert leaving.index("unlock_and_destroy()") < leaving.index("display.sync()") < leaving.index("cover.release(")
