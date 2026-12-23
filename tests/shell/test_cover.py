"""The picture between the login page and the desktop (owner, 2026-12-22): its files, who shows them and when it
goes (kitelock/cover.py, kiteshell/cover.py, kite-greeter-cage, kite-session, the plug-in kite-cover,
patches/wayfire/02-first-frame.patch and patches/cage), and the one between the boot splash and the login page
(owner, 2026-12-23; kite-boot-handover). No screen, no compositor; the drawing itself is checked in a real session
(docs/HANDOFF.md)."""
import os
import re
import shutil
import stat
import subprocess
import sys
import time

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
           "KITE_COVER_DIR": str(covers), "KITE_BOOT_RUN": str(tmp_path / "run")}
    command = ["sh", os.path.join(SHELL, "kite-greeter-cage")]
    if more.get("terminal"):
        command = ["script", "-qec", " ".join(command), "/dev/null"]
    out = subprocess.run(command, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE).stdout
    return log.read_text(), out, str(covers)


def test_the_login_screen_s_compositor_is_given_the_picture(tmp_path):
    said, out, covers = cage_wrapper(tmp_path, "7a7585\n")
    assert said == "systemd-cat -t kite-greeter cage -s -d -- /usr/lib/kite/shell/kite-greeter " \
                   "KITE_COVER=%s/boot-%%ux%%u.cover\n" % covers     # nobody's picture yet: the boot splash's look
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


def test_after_a_start_it_goes_on_with_the_boot_splash_s_look_once(tmp_path):
    (tmp_path / "run").mkdir()
    (tmp_path / "run" / "boot-cover").write_text("")
    for start, wanted in (("a", "boot"), ("b", "login")):       # b: after signing out, or a crash
        folder = tmp_path / start
        folder.mkdir()
        (folder / "run").symlink_to(tmp_path / "run")
        said, _out, covers = cage_wrapper(folder, person="root")
        assert "KITE_COVER=%s/%s-%%ux%%u.cover" % (covers, wanted) in said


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
    boot = "/var/cache/kite-cover/boot-%ux%u.cover"
    for given, wanted in (("/var/cache/kite-cover/welcome-%ux%u.cover", "/var/cache/kite-cover/welcome-%ux%u.cover"),
                          ("/tmp/x-%ux%u.cover", boot), ("", boot),
                          ("/var/cache/kite-cover/welcome-1x1.cover", boot)):
        got = subprocess.run(["sh", "-euc", part + '\nprintf %s "$KITE_COVER"'], env=dict(os.environ, KITE_COVER=given),
                             stdout=subprocess.PIPE).stdout.decode()
        assert got == wanted
    assert text.index("export KITE_COVER") < text.index("exec wayfire")


# -------------------------------------------------------- the boot splash --
@pytest.fixture
def theme(tmp_path):
    """The boot splash's theme as kite-plymouth-theme makes it, from a small stand-in for Debian's "spinner"."""
    source = tmp_path / "spinner"
    source.mkdir()
    (source / "spinner.plymouth").write_text(
        "[Plymouth Theme]\nName=Spinner\nModuleName=two-step\n\n[two-step]\nImageDir=/x\nHorizontalAlignment=.5\n"
        "VerticalAlignment=.7\nWatermarkVerticalAlignment=.96\n\n[boot-up]\nUseEndAnimation=false\n")
    for n in range(1, 4):
        ring = cairo.ImageSurface(cairo.FORMAT_ARGB32, 32, 32)
        cr = cairo.Context(ring)
        cr.set_source_rgb(1, 1, 1)
        cr.rectangle(8 * n, 0, 4, 32)
        cr.fill()
        ring.write_to_png(str(source / ("throbber-%04d.png" % n)))
    mark = cairo.ImageSurface(cairo.FORMAT_ARGB32, 60, 50)
    cairo.Context(mark).paint_with_alpha(1)
    mark.write_to_png(str(tmp_path / "mark.png"))
    out = str(tmp_path / "theme")
    subprocess.run(["sh", os.path.join(REPO, "packages", "kite-system", "usr", "lib", "kite", "kite-plymouth-theme"),
                    str(source), out, str(tmp_path / "mark.png")], check=True)
    return out


def test_the_boot_splash_s_picture_is_where_plymouth_draws_it(theme):
    still, spin, frames, step = pictures.boot_picture(1000, 800, theme, scale=1)
    assert (still.get_width(), still.get_height(), len(frames)) == (1000, 800, 3)
    assert spin == (484, 560, 32, 32)               # .5 * 1000 - 16, .72 * 800 - 16
    assert step == 667                              # plymouth's ring takes two seconds
    data = bytes_of(still)

    def pixel(x, y):
        at = 4 * (1000 * y + x)
        return data[at + 2], data[at + 1], data[at]
    assert all(abs(a - b) <= 1 for a, b in zip(pixel(0, 0), (0x07, 0x0b, 0x1f)))
    assert all(abs(a - b) <= 1 for a, b in zip(pixel(0, 799), (0x1e, 0x1b, 0x4b)))
    assert pixel(470, 315) == pixel(529, 364) == (0, 0, 0) != pixel(469, 315)       # the mark: .5 * 940, .42 * 750
    _still, spin, frames, _step = pictures.boot_picture(2000, 1600, theme, scale=2)
    assert spin == (968, 1120, 64, 64) and frames[0].get_width() == 64


def test_it_is_twice_as_large_where_plymouth_does_it():
    def edid(width, height, cm_wide, cm_high):
        data = bytearray(128)
        data[21], data[22] = cm_wide, cm_high
        data[56], data[58] = width & 255, width >> 4 & 0xF0
        data[59], data[61] = height & 255, height >> 4 & 0xF0
        return bytes(data)
    assert pictures.splash_scale(2560, 1600, [edid(2560, 1600, 30, 19)]) == 2       # 216 dots per inch
    assert pictures.splash_scale(1920, 1200, [edid(1920, 1200, 30, 19)]) == 1       # 162
    assert pictures.splash_scale(1366, 768, [edid(1366, 768, 9, 5)]) == 1           # never on a low screen
    assert pictures.splash_scale(2560, 1600, [edid(1920, 1200, 13, 8), b""]) == 1   # another screen's


def handover(tmp_path, *args, **more):
    """Runs kite-boot-handover with stand-ins; returns what they were told, in order."""
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    log = tmp_path / "log"
    log.write_text("")
    fb = tmp_path / "fb0"
    fb.mkdir()
    drm = tmp_path / "drm"
    for name, status, modes in (("card1-eDP-1", "connected\n", more.get("size", "1920x1080\n1024x768\n")),
                                ("card1-HDMI-A-1", more.get("second", "disconnected\n"), "2560x1440\n1920x1080\n"),
                                ("card1-DP-1", "disconnected\n", "")):
        (drm / name).mkdir(parents=True)
        (drm / name / "status").write_text(status)
        (drm / name / "modes").write_text(modes)
    (fb / "state").write_text("0\n")
    (tmp_path / "active").write_text("tty1\n")
    (tmp_path / "covers").mkdir()
    (tmp_path / "run").mkdir()
    theme = tmp_path / "theme"
    theme.mkdir()
    (theme / "kite.plymouth").write_text("x")
    if more.get("made"):
        (tmp_path / "covers" / "boot-1920x1080.cover").write_text("x")
        os.utime(str(theme / "kite.plymouth"), (1, 1))
    (tmp_path / "greetd.toml").write_text("[terminal]\nvt = 7\n")

    def stand_in(name, body):
        (bin_ / name).write_text('#!/bin/sh\n[ "$1" = --ping ] || echo "%s $*" >>"%s"\n%s\n' % (name, log, body))
        (bin_ / name).chmod(0o755)
    stand_in("plymouth", 'case $1 in --ping) exit %d ;; esac' % (0 if more.get("splash", True) else 1))
    stand_in("systemctl", "echo %s" % more.get("job", "123"))
    stand_in("setpriv", "exit %d" % more.get("make", 0))
    stand_in("logger", "")
    stand_in("chown", "")
    stand_in("kite-splash", '%s%s' % (more.get("quiet", 'echo 1 >"%s"' % (fb / "state")),
                                      '\necho tty7 >"%s"' % (tmp_path / "active") if more.get("greetd", True) else ""))
    env = {"PATH": "%s:%s" % (bin_, os.environ["PATH"]), "KITE_COVER_DIR": str(tmp_path / "covers"),
           "KITE_BOOT_THEME": str(theme), "KITE_FB": str(fb), "KITE_BOOT_RUN": str(tmp_path / "run"),
           "KITE_ACTIVE_FILE": str(tmp_path / "active"), "KITE_SPLASH": str(bin_ / "kite-splash"),
           "KITE_DRM": str(drm), "KITE_GREETD_CONF": str(tmp_path / "greetd.toml"), "KITE_BOOT_LONGEST": "1"}
    if "flag" in more:
        (tmp_path / "run" / "boot-cover").write_text(more["flag"])
    subprocess.run(["sh", os.path.join(SHELL, "kite-boot-handover")] + list(args), env=env, check=True, timeout=20)
    end = time.monotonic() + 8
    while "plymouth" not in log.read_text() and time.monotonic() < end and more.get("splash", True) and not args:
        time.sleep(0.05)
    lines = [line for line in log.read_text().splitlines() if not line.startswith(("logger", "chown", "systemctl"))]
    return lines, os.path.exists(str(tmp_path / "run" / "boot-cover"))


def test_the_boot_splash_ends_only_when_the_login_page_s_terminal_is_in_front(tmp_path):
    said, flag = handover(tmp_path)
    assert flag
    assert said[0].startswith("setpriv --reuid=_greetd --regid=_greetd --init-groups python3 ")
    assert said[0].endswith(" --boot %s/theme 1920x1080" % tmp_path)
    assert said[1:] == ["kite-splash --vt 7 %s/covers/boot-%%ux%%u.cover" % tmp_path, "plymouth quit --retain-splash"]


def test_its_picture_is_made_once(tmp_path):
    said, _flag = handover(tmp_path, made=True)
    assert [line.split()[0] for line in said] == ["kite-splash", "plymouth"]


def test_a_second_screen_has_its_own(tmp_path):
    said, _flag = handover(tmp_path, made=True, second="connected\n")
    assert said[0].endswith(" --boot %s/theme 2560x1440" % tmp_path)


def test_the_command_that_makes_them(theme, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(pictures, "FOLDER", str(tmp_path))
    assert pictures.main(["--boot", theme, "320x200", "400x300", "320x200"]) == 0
    assert pictures.read(str(tmp_path / "boot-320x200.cover"))[:2] == (320, 200)
    assert pictures.read(str(tmp_path / "boot-400x300.cover"))[5] == 667
    assert pictures.main(["--boot", theme, "0x5"]) == 1 and pictures.main(["--boot", str(tmp_path), "3x3"]) == 1
    assert pictures.main([]) == 2


@pytest.mark.parametrize("more", [{"job": "0"}, {"job": ""}, {"make": 1}, {"quiet": ":"}])
def test_the_boot_splash_ends_as_ever_when_something_is_missing(tmp_path, more):
    said, flag = handover(tmp_path, **more)
    assert said[-1] == "plymouth quit" and not flag


def test_the_boot_splash_does_not_wait_for_ever(tmp_path):
    said, flag = handover(tmp_path, made=True, greetd=False)
    assert said[-1] == "plymouth quit" and not flag


def test_without_a_splash_nothing_is_done(tmp_path):
    assert handover(tmp_path, splash=False, flag="") == ([], False)


def test_who_waits_for_the_splash_to_end_need_not(tmp_path):
    assert handover(tmp_path, "--wait", flag="") == ([], True)
    other = tmp_path / "other"
    other.mkdir()
    assert handover(other, "--wait")[0] == ["plymouth --wait"]


def test_the_splash_s_own_services_fall_back_to_debian_s_way():
    units = os.path.join(PKG, "usr", "lib", "systemd", "system")
    ending = read(units, "plymouth-quit.service.d", "kite.conf")
    assert "ExecStart=\nExecStart=-/bin/sh -c 'sh /usr/lib/kite/shell/kite-boot-handover || plymouth quit'" in ending
    waiting = read(units, "plymouth-quit-wait.service.d", "kite.conf")
    assert "After=plymouth-quit.service" in waiting and "|| plymouth --wait'" in waiting


def test_the_console_may_be_kept_from_drawing_by_the_group_video_only():
    rule = read(PKG, "usr", "lib", "udev", "rules.d", "74-kite-splash.rules")
    assert 'RUN+="/bin/chgrp video /sys%p/state", RUN+="/bin/chmod g+w /sys%p/state"' in rule
    splash = read(SRC, "src", "kite-splash.c")
    assert int(re.search(r"#define QUIET (\d+)u", splash).group(1)) <= 10000
    keeper = splash[splash.index("This one only waits"):splash.index("note = to_journal;")]
    assert "waitpid(child" in keeper and "console_quiet(state_open(device), 0)" in keeper


def test_the_login_page_asks_only_the_compositor_that_knows_the_signal():
    greeter = read(SHELL, "kite-greeter")
    leaving = greeter[greeter.index("def leave(self):"):greeter.index("def gone(self):")]
    assert leaving.index('os.environ.get("KITE_CAGE")') < leaving.index("os.kill(os.getppid(), signal.SIGUSR1)")
    assert "GLib.timeout_add(COVER_LIMIT, self.gone)" in leaving
    patch = read(REPO, "patches", "cage", "02-kite-fade.patch")
    assert '+\t\t\tsetenv("KITE_CAGE", "1", true);' in patch and "+\t\t\tkill(server->client_pid, SIGUSR1);" in patch
    wrapper = read(SHELL, "kite-greeter-cage")
    assert 'KITE_COVER_LEAVE="$COVERS/welcome-%ux%u.cover"' in wrapper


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
    assert code.count("hide_cursor(cursor_hidden && any());") == 4      # and with a screen that comes or goes
    asked = code[code.index("release = [this] (nlohmann::json data)"):code.index("state = [this] (nlohmann::json)")]
    assert "hide_cursor(false)" not in asked                    # not over the picture that is still fading


def test_a_cover_over_a_cover_does_not_let_the_unfinished_desktop_through():
    code = re.sub(r"//.*", "", read(SRC, "src", "kite-cover.cpp"))
    show = code[code.index("void show("):code.index("void hold(")]
    assert show.index("const bool under_another = covered();") < show.index("end();\n") < \
        show.index("begin(what_t::PICTURE, under_another ? 0 : fade, limit);")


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
