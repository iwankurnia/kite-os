"""The lock screen's GTK-free parts (kitelock): clock, password check,
people, wallpaper, login background, battery text."""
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
