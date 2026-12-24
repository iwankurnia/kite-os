"""The lock screen's GTK-free parts (kitelock): clock, password check,
people, wallpaper (the frosted picture and its cache), login background,
battery and network text."""
import os
import sys
import time
import types

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SHELL = os.path.join(HERE, "..", "..", "packages", "kite-shell", "usr", "lib", "kite", "shell")
sys.path.insert(0, os.path.abspath(SHELL))

from kitelock import auth, clock, loginconf, people, wallpaper  # noqa: E402


# ---------------------------------------------------------------- clock --
def local(y, mo, d, h, mi, s=0):
    return time.mktime((y, mo, d, h, mi, s, 0, 0, -1))


def test_time_text_24_and_12_hour():
    t = local(2026, 12, 1, 14, 5)
    assert clock.time_text(t) == "14:05"
    assert clock.time_text(t, twelve_hour=True) == "2:05 pm"
    assert clock.time_text(local(2026, 12, 1, 0, 7), twelve_hour=True) == "12:07 am"
    assert clock.time_text(local(2026, 12, 1, 12, 0), twelve_hour=True) == "12:00 pm"


def test_date_text():
    assert clock.date_text(local(2026, 12, 1, 9, 0)) == "Tuesday 1 December"
    assert clock.date_text(local(2027, 1, 10, 9, 0)) == "Sunday 10 January"


@pytest.mark.parametrize("second,expected", [(0, 60), (0.2, 60), (30, 31), (59.5, 1), (59.99, 1)])
def test_wake_is_just_after_the_minute(second, expected):
    base = 1_800_000_000 - (1_800_000_000 % 60)
    wait = clock.seconds_to_next_minute(base + second)
    assert 1 <= wait <= 60
    assert wait == expected
    assert (base + second + wait) // 60 > base // 60          # never before the minute changes


# ----------------------------------------------------------------- auth --
def fake_pampy(monkeypatch, result, code, reason="", raises=None):
    seen = {}

    class P:
        def authenticate(self, user, password, service):
            seen.update(user=user, password=password, service=service)
            if raises:
                raise raises
            self.code, self.reason = code, reason
            return result
    module = types.ModuleType("pam")
    module.pam = P
    monkeypatch.setitem(sys.modules, "pam", module)
    return seen


def test_right_password_unlocks(monkeypatch):
    seen = fake_pampy(monkeypatch, True, 0)
    assert auth.check("kite", "kite") == (True, "")
    assert seen == {"user": "kite", "password": "kite", "service": "kite-lock"}


def test_wrong_password_stays_locked(monkeypatch):
    fake_pampy(monkeypatch, False, auth.PAM_AUTH_ERR, "Authentication failure")
    ok, why = auth.check("kite", "nope")
    assert ok is False and why == auth.WRONG


def test_empty_password_is_never_checked(monkeypatch):
    seen = fake_pampy(monkeypatch, True, 0)
    assert auth.check("kite", "")[0] is False
    assert seen == {}


def test_broken_pam_does_not_unlock(monkeypatch):
    fake_pampy(monkeypatch, True, 0, raises=OSError("libpam gone"))
    ok, why = auth.check("kite", "kite")
    # Plain words on the screen: no Python error name, never the password
    # (the detail goes to the log).
    assert ok is False and why and "OSError" not in why and "kite" not in why


def test_pam_reason_stays_off_the_screen(monkeypatch):
    fake_pampy(monkeypatch, False, 99, "pam_unix(kite-lock:auth): odd module text")
    ok, why = auth.check("kite", "kite")
    assert ok is False and why == auth.WRONG


def test_expired_password_still_unlocks_but_other_codes_do_not(monkeypatch):
    fake_pampy(monkeypatch, False, auth.PAM_NEW_AUTHTOK_REQD)
    assert auth.check("kite", "kite")[0] is True
    for code in (auth.PAM_ACCT_EXPIRED, auth.PAM_PERM_DENIED, auth.PAM_MAXTRIES, auth.PAM_AUTHINFO_UNAVAIL, 99):
        fake_pampy(monkeypatch, False, code, "why")
        ok, why = auth.check("kite", "kite")
        assert ok is False and why


def test_no_pam_binding_does_not_unlock(monkeypatch):
    monkeypatch.setitem(sys.modules, "pam", None)
    monkeypatch.setitem(sys.modules, "PAM", None)
    assert auth.check("kite", "kite") == (False, auth.UNAVAILABLE)


# --------------------------------------------------------------- people --
PASSWD = """root:x:0:0:root:/root:/bin/bash
daemon:x:1:1:daemon:/usr/sbin:/usr/sbin/nologin
kite:x:1000:1000:Kite User,,,:/home/kite:/bin/bash
anna:x:1001:1001:Anna Lestari:/home/anna:/bin/zsh
svc:x:1002:1002::/srv:/usr/sbin/nologin
nobody:x:65534:65534:nobody:/nonexistent:/usr/sbin/nologin
broken line
"""


def test_people_from_passwd():
    found = people.from_passwd(PASSWD)
    assert [(p.name, p.full_name, p.uid) for p in found] == [("kite", "Kite User", 1000), ("anna", "Anna Lestari", 1001)]


def test_merge_keeps_new_accounts_and_takes_names_and_pictures():
    local = people.from_passwd(PASSWD)
    rows = [{"UserName": "kite", "Uid": 1000, "RealName": "Iwan", "IconFile": "/var/lib/AccountsService/icons/kite",
             "Shell": "/bin/bash", "HomeDirectory": "/home/kite"},
            {"UserName": "ldap", "Uid": 5000, "RealName": "Directory Person", "Shell": "/bin/bash"}]
    found = people.merge(local, rows)
    names = [p.name for p in found]
    assert names == ["anna", "ldap", "kite"]       # by the name shown: Anna, Directory, Iwan
    kite = found[2]
    assert kite.full_name == "Iwan" and kite.icon.endswith("/kite") and kite.home == "/home/kite"


def test_merge_hides_locked_and_system_accounts():
    local = people.from_passwd(PASSWD)
    rows = [{"UserName": "anna", "Uid": 1001, "Locked": True}]
    assert [p.name for p in people.merge(local, rows)] == ["kite"]
    assert [p.name for p in people.merge(local, None)] == ["anna", "kite"]


def test_picture_order(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    icons = tmp_path / "icons"
    icons.mkdir()
    person = people.Person("kite", "Kite", 1000, str(home), None)
    assert people.picture(person, str(icons)) is None
    (icons / "kite").write_bytes(b"x")
    assert people.picture(person, str(icons)) == str(icons / "kite")
    (home / ".face").write_bytes(b"x")
    assert people.picture(person, str(icons)) == str(home / ".face")
    (home / ".face").write_bytes(b"")                 # empty: skipped
    assert people.picture(person, str(icons)) == str(icons / "kite")


# ------------------------------------------------- wallpaper, background --
def test_desktop_wallpaper(tmp_path):
    picture = tmp_path / "a.jpg"
    picture.write_bytes(b"x")
    conf = tmp_path / "desktop.json"
    conf.write_text('{"wallpaper": "%s"}' % picture)
    assert wallpaper.desktop_wallpaper(str(conf), default="D") == str(picture)
    conf.write_text('{"wallpaper": "/gone.jpg"}')
    assert wallpaper.desktop_wallpaper(str(conf), default="D") == "D"
    conf.write_text("not json")
    assert wallpaper.desktop_wallpaper(str(conf), default="D") == "D"


def test_cover():
    assert wallpaper.cover(1920, 1080, 1366, 768) == (1366, 768, 0, 0)
    w, h, x, y = wallpaper.cover(1000, 1000, 1366, 768)
    assert (w, h) == (1366, 1366) and (x, y) == (0, 299)


def test_box_sizes_make_the_gaussian():
    for sigma in (2.0, 5.04, 6.5, 12.0):
        sizes = wallpaper.box_sizes(sigma)
        assert len(sizes) == 3 and all(s % 2 == 1 for s in sizes)
        # three boxes of width w have a variance of sum((w*w - 1) / 12)
        variance = sum((s * s - 1) / 12.0 for s in sizes)
        assert abs(variance ** 0.5 - sigma) < 0.5
    assert wallpaper.box_sizes(0.2) == [1, 1, 1]


def test_blur_keeps_the_light_and_smooths_a_step():
    width, height = 40, 3
    row = [0] * 20 + [255] * 20
    channels, divisor = wallpaper.blur([row * height], width, height, 3.0)
    out = [v / divisor for v in channels[0][:width]]
    assert abs(out[0]) < 1e-9 and abs(out[-1] - 255) < 1e-9       # the ends are repeated outwards
    assert all(b >= a for a, b in zip(out, out[1:]))               # still a rise, no ringing
    assert max(b - a for a, b in zip(out, out[1:])) < 40           # spread over many pixels
    assert abs(sum(out) - sum(row)) < 255                          # light neither made nor lost
    flat, divisor = wallpaper.blur([[77] * 25], 5, 5, 2.0)
    assert all(v == 77 * divisor for v in flat[0])


ROOT = os.path.abspath(os.path.join(SHELL, "..", "..", "..", ".."))


def luminance(r, g, b):
    return wallpaper._red[int(r)] + wallpaper._green[int(g)] + wallpaper._blue[int(b)]


def contrast(ink, behind):
    a, b = sorted((ink, behind))
    return (b + 0.05) / (a + 0.05)


ERROR = (255, 180, 171)                    # kl_error, lock.css
ERROR_GLASS = (255, 218, 214)              # kl_error_glass: the same on the glass of a pale picture


def test_a_pale_picture_stays_light_and_a_dark_one_as_it_is():
    """Owner, 2026-12-24: "lighter like in windows 11"."""
    pytest.importorskip("cairo")
    n = 24 * 24
    for rgb in ((250, 250, 250), (255, 220, 120), (170, 200, 235)):
        data = wallpaper.finish(*([v * 9] * n for v in rgb), 9)              # sums of a 3 x 3 blur (divisor 9)
        assert len(data) == 4 * n and data[3] == 255
        edge = data[2], data[1], data[0]
        assert 0.6 < luminance(*edge) ** (1 / 2.2) / luminance(*rgb) ** (1 / 2.2) < 0.85    # a thin shade, no more
        order = sorted(range(3), key=lambda c: rgb[c])
        assert [edge[c] for c in order] == sorted(edge)                      # its own colour
        wallpaper.glow(data, 24, 24)
        middle = 4 * (24 * 12 + 12)
        inside = data[middle + 2], data[middle + 1], data[middle]
        assert contrast(1.0, luminance(*inside)) >= 2.5                      # the name, 20 pt, before its shadows
        assert luminance(*inside) > 0.5 * luminance(*edge)                   # and no dark spot
    data = wallpaper.finish([20 * 9] * n, [40 * 9] * n, [90 * 9] * n, 9)
    before = bytes(data)
    assert wallpaper.glow(data, 24, 24) == 0 and bytes(data) == before
    assert before[:3] >= bytes((int(90 * 0.88), int(40 * 0.8), 0))           # a dark one gets no shade


def test_glass_only_where_a_picture_is_pale_and_in_its_colour():
    cairo = pytest.importorskip("cairo")

    def picture(rgb, spot=0.0):
        surface = cairo.ImageSurface(cairo.FORMAT_RGB24, 320, 180)
        cr = cairo.Context(surface)
        cr.set_source_rgb(*rgb)
        cr.paint()
        cr.set_source_rgb(1, 1, 1)
        cr.rectangle(0, 0, 320 * spot, 180)
        cr.fill()
        surface.flush()
        return surface
    r, g, b, white, error = wallpaper.glass(picture((0.5, 0.6, 0.9)))
    assert r < g < b < 0.25 and wallpaper.GLASS_LEAST <= white < error <= wallpaper.GLASS_MOST
    assert wallpaper.glass(picture((0.95, 0.95, 0.95)))[3] > wallpaper.glass(picture((0.6, 0.6, 0.6)))[3]
    assert wallpaper.glass(picture((0.05, 0.08, 0.2), spot=0.1)) is not None
    assert wallpaper.glass(picture((0.05, 0.08, 0.2))) is None
    assert wallpaper.glass(cairo.ImageSurface(cairo.FORMAT_RGB24, 3, 2)) is None     # tiny ones do no harm


def test_lock_text_reads_on_every_kind_of_picture(tmp_path):
    """The error line, the smallest text, white on the see-through buttons (on a pale picture: on their dark glass);
    the date under the clock: 4.5 : 1 with what is behind them in all but the worst fiftieth, without the text's shadow."""
    gi = pytest.importorskip("gi")
    pytest.importorskip("cairo")
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    folder = os.path.join(ROOT, "usr", "share", "backgrounds", "kite")
    pictures = [os.path.join(folder, n + ".jpg") for n in
                ("aurora", "bloom", "bloom-dark", "flower-dark", "cabin", "contour", "mist", "kites", "kites-dark", "mirror", "pebbles-dark", "login-frosted")]
    white = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 64, 36)
    white.fill(0xffffffff)
    busy = white.copy()
    for i, colour in enumerate((0x000000ff, 0xffd200ff, 0xe62828ff, 0x28a0ffff) * 36):
        if i % 3:
            busy.new_subpixbuf(i % 16 * 4, i // 16 * 4, 4, 4).fill(colour)
    for name, picture in (("white", white), ("busy", busy)):
        pictures.append(str(tmp_path / (name + ".png")))
        picture.savev(pictures[-1], "png", [], [])
    width, height = 640, 360
    for path in pictures:
        surface = wallpaper.acrylic(path, width, height)
        data, stride = bytes(surface.get_data()), surface.get_stride()

        def worst(left, right, ink, glass, top=0.0, bottom=1.0):
            """GLASS: what is over the picture, (r, g, b, alpha)."""
            r, g, b, alpha = glass
            found = sorted(luminance(data[i + 2] + alpha * (r - data[i + 2]), data[i + 1] + alpha * (g - data[i + 1]),
                                     data[i] + alpha * (b - data[i]))
                           for y in range(int(top * height) + 2, int(bottom * height), 5)
                           for i in range(y * stride + 4 * left, y * stride + 4 * right, 28))
            return contrast(ink, found[-1 - len(found) // 50])
        half = int(0.46 * height)
        middle = (width // 2 - half, width // 2 + half)
        found = wallpaper.glass(surface)
        if found:
            ink = tuple(255 * c for c in found[:3])
            words, line, error = ink + (found[3],), ink + (found[4],), ERROR_GLASS
        else:                               # white see-through buttons on a dark picture
            words, line, error = (255, 255, 255, 0.14), (0, 0, 0, 0), ERROR
        assert worst(*middle, luminance(*error), line) >= 4.5, path
        # the small clock, the corner buttons and the battery's tag; the chosen person (white glass on a dark picture)
        assert worst(0, width, 1.0, words) >= 4.5, path
        # the name, 20 pt, before its two shadows
        name = (width // 2 - height // 4, width // 2 + height // 4)         # 26 letters at most (ui.py)
        assert worst(*name, 1.0, (0, 0, 0, 0), 0.44, 0.56) >= 2.5, path
        sharp = wallpaper.sharp(path, width, height)
        ink = luminance(27, 27, 27) if wallpaper.lightness(sharp, wallpaper.CLOCK_AREA) > wallpaper.INK_LIMIT else 1.0
        text = wallpaper._part(sharp, wallpaper.CLOCK_TEXT)
        data, stride = text.read_pixel_bytes().get_data(), text.get_rowstride()
        found = sorted(contrast(ink, luminance(*data[i:i + 3])) for y in range(0, text.get_height(), 3)
                       for i in range(y * stride, y * stride + 3 * text.get_width(), 9))
        assert found[len(found) // 50] >= 4.5, path


def test_a_calm_picture_is_shown_as_it_is():
    gi = pytest.importorskip("gi")
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    for colour in (0xf4f7ffff, 0x101830ff):
        picture = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 160, 90)
        picture.fill(colour)
        assert wallpaper.shade_clock(picture) is picture


def test_the_clocks_place_and_ink_are_the_pages_own():
    page = open(os.path.join(ROOT, "usr", "lib", "kite", "shell", "kitelock", "ui.py"), encoding="utf-8").read()
    assert "CLOCK_AREA = %r" % (wallpaper.CLOCK_AREA,) in page
    assert "wallpaper.lightness(pixbuf, CLOCK_AREA) > %s" % wallpaper.INK_LIMIT in page
    css = open(os.path.join(ROOT, "usr", "share", "kite", "shell", "lock.css"), encoding="utf-8").read()
    assert "@define-color kl_error #%02x%02x%02x;" % ERROR in css
    assert "@define-color kl_error_glass #%02x%02x%02x;" % ERROR_GLASS in css


def test_frosted_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    picture = tmp_path / "a.jpg"
    picture.write_bytes(b"x")
    path = wallpaper.cache_path(str(picture), 1366, 768)
    assert path.startswith(str(tmp_path / "kite" / "lock-bg-")) and path.endswith("-1366x768.png")
    assert path == wallpaper.cache_path(str(picture), 1366, 768)
    assert path != wallpaper.cache_path(str(picture), 1920, 1080)
    os.utime(picture, ns=(1, 1))
    assert wallpaper.cache_path(str(picture), 1366, 768) != path          # a changed picture
    assert not wallpaper.is_cached(str(picture), 1366, 768)
    assert wallpaper.load_cached(str(picture), 1366, 768) is None
    assert wallpaper.prepare(str(picture), [(1, 1)]) == {}                # too small: nothing


def test_frosted_picture_is_smooth_and_kept(tmp_path, monkeypatch):
    # The old way (a small copy enlarged) left steps; the frosted picture of
    # a hard-edged checkerboard has none: no two neighbouring pixels differ
    # by more than a Gaussian's steepest slope (255 / (sigma * 2.5)) allows,
    # worked out at a quarter of the size and enlarged.
    gi = pytest.importorskip("gi")
    pytest.importorskip("cairo")
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    board = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 64, 36)
    board.fill(0x000000ff)
    white = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 8, 9)
    white.fill(0xffffffff)
    for y in range(0, 36, 9):
        for x in range(0, 64, 8):
            if (x // 8 + y // 9) % 2:
                white.copy_area(0, 0, 8, 9, board, x, y)
    picture = str(tmp_path / "board.png")
    board.savev(picture, "png", [], [])
    monkeypatch.setattr(wallpaper, "NOISE_MIN_HEIGHT", 10 ** 6)         # no noise in the sums
    width, height = 4 * wallpaper.WORK_HEIGHT * 16 // 9, 4 * wallpaper.WORK_HEIGHT
    surface = wallpaper.acrylic(picture, width, height)
    assert (surface.get_width(), surface.get_height()) == (width, height)
    data, stride = bytes(surface.get_data()), surface.get_stride()
    worst = 0
    for y in range(0, height, 11):
        line = data[y * stride:y * stride + width * 4]
        worst = max(worst, max(abs(line[i] - line[i + 4]) for i in range(0, (width - 1) * 4, 4)))
    sigma = wallpaper.SIGMA * height
    assert 0 < worst <= 255 / (sigma * 2.5)
    monkeypatch.undo()
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    assert wallpaper.prepare(picture, [(640, 180)]).keys() == {(640, 180)}
    assert wallpaper.is_cached(picture, 640, 180)
    assert wallpaper.load_cached(picture, 640, 180).get_width() == 640
    assert wallpaper.prepare(picture, [(640, 180)]) == {}                 # kept: no work
    # a kept picture is the one that was made, its noise too, dot by dot
    wallpaper.prepare(picture, [(640, 360)])
    assert bytes(wallpaper.load_cached(picture, 640, 360).get_data()) == \
        bytes(wallpaper.acrylic(picture, 640, 360).get_data())
    other = str(tmp_path / "other.png")
    board.savev(other, "png", [], [])
    wallpaper.prepare(other, [(320, 180)])
    assert not wallpaper.is_cached(picture, 640, 180)                     # the old picture's file went


def test_login_background_and_accent(tmp_path):
    root = tmp_path
    default = root / "usr/share/backgrounds/kite/login-frosted.jpg"
    default.parent.mkdir(parents=True)
    default.write_bytes(b"x")
    assert loginconf.background(str(root)) == str(default)
    chosen = tmp_path / "mine.jpg"
    chosen.write_bytes(b"x")
    legacy = root / "etc/lightdm/lightdm-gtk-greeter.conf.d"
    legacy.mkdir(parents=True)
    (legacy / "90-kite-login-background.conf").write_text("[greeter]\nbackground=%s\n" % chosen)
    assert loginconf.background(str(root)) == str(chosen)
    other = tmp_path / "other.jpg"
    other.write_bytes(b"x")
    (root / "etc/kite").mkdir(parents=True)
    (root / "etc/kite/login.conf").write_text("# KiteOS\nbackground=%s\n" % other)
    assert loginconf.background(str(root)) == str(other)
    (root / "etc/kite/login.conf").write_text("background=/gone.jpg\n")
    assert loginconf.background(str(root)) == str(default)
    assert loginconf.accent_css(str(root)) is None
    (root / "var/lib/kite").mkdir(parents=True)
    (root / "var/lib/kite/login-accent.css").write_text("@define-color theme_selected_bg_color #123456;")
    assert loginconf.accent_css(str(root)).endswith("login-accent.css")


# -------------------------------------------------------------- battery --
def test_battery_text():
    pytest.importorskip("gi")
    from kitelock import system
    assert system.battery_text({}) is None
    assert system.battery_text({"IsPresent": True, "Type": 1, "Percentage": 50.0}) is None   # mains
    assert system.battery_text({"IsPresent": True, "Type": 2, "Percentage": 49.6, "State": 2}) == \
        (50, False, "battery-good-symbolic")
    assert system.battery_text({"IsPresent": True, "Type": 2, "Percentage": 12.0, "State": 1}) == \
        (12, True, "battery-caution-charging-symbolic")


def test_network_text():
    pytest.importorskip("gi")
    from kitelock import system
    assert system.network_text({}) is None
    assert system.network_text({"State": 70, "PrimaryConnectionType": "802-11-wireless"}) ==         ("network-wireless-signal-good-symbolic", "Connected to Wi-Fi")
    assert system.network_text({"State": 70, "PrimaryConnectionType": "802-3-ethernet"})[1] == "Connected by cable"
    assert system.network_text({"State": 40})[1] == "Connecting"
    assert system.network_text({"State": 20}) == ("network-offline-symbolic", "Not connected")
