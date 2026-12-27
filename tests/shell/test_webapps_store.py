"""Web Apps: the records, the profiles and the launchers (kitewebapps/store.py),
whose a window is, and Brave's command lines and processes (brave.py)."""
import json
import os
import shlex
import subprocess

import pytest

pytest.importorskip("gi")
from webapps_common import BRAVE, PROGRAM, home, record  # noqa: E402
from kitewebapps import brave, made, store  # noqa: E402


@pytest.fixture(autouse=True)
def place(tmp_path, monkeypatch):
    return home(tmp_path, monkeypatch)


def launcher(ident):
    with open(store.launcher_path(ident), encoding="utf-8") as f:
        return f.read()


def test_an_id_is_letters_and_digits_only():
    for name in ("WhatsApp Web", "../../etc", "Ångström", "漢字", "", "a" * 90, "x; rm -rf ~"):
        assert store.is_id(store.new_id(name)), name
    assert store.new_id("WhatsApp Web").startswith("whatsapp") and store.new_id("漢字").startswith("app")
    for bad in ("", "a", "../x", "A1234", "a-b-c", "abcd\n", "a" * 25, None, 7):
        assert not store.is_id(bad)


def test_the_launcher_has_nothing_of_the_site_in_its_commands(monkeypatch):
    monkeypatch.setattr(store, "PROGRAM", PROGRAM)
    app = made.add("https://chat.example.org/a?b=%22;$(x)&c='d'", name="Evil\nExec=rm -rf ~\n[Desktop Action x]\\")
    text = launcher(app["id"])
    commands = [line for line in text.split("\n") if line.startswith("Exec=")]
    assert commands == ["Exec=%s open %s %%u" % (PROGRAM, app["id"]),
                        "Exec=%s check %s --now --tell" % (PROGRAM, app["id"]), "Exec=/usr/bin/kite-webapps --app " + app["id"]]
    assert text.count("[Desktop Action") == 2 + 1 and "\n[Desktop Action x]" not in text       # (once in the name, as words)
    from gi.repository import Gio
    info = Gio.DesktopAppInfo.new_from_filename(store.launcher_path(app["id"]))
    assert info.get_name() == "Evil Exec=rm -rf ~ [Desktop Action x]\\" and info.list_actions() == ["check", "settings"]
    assert shlex.split(info.get_commandline())[2] == app["id"]
    if subprocess.run(["which", "desktop-file-validate"], stdout=subprocess.DEVNULL).returncode == 0:
        assert "error" not in subprocess.run(["desktop-file-validate", store.launcher_path(app["id"])], stdout=subprocess.PIPE, text=True).stdout


@pytest.mark.parametrize("bad", ["javascript:alert(1)", "file:///etc/passwd", "https://", "https://a b/", "https://x\"y/", "x", "", "https://u:p@h/",
                                 "https://a/\nExec=x"])
def test_only_web_addresses(bad):
    assert store.web_address(bad) is None
    with pytest.raises(ValueError):
        made.add(bad, name="x")
    assert store.ids() == []


def test_a_record_somebody_damaged():
    os.makedirs(store.config_dir())
    path = os.path.join(store.config_dir(), "chat1.json")
    for text in ("", "[]", "{", '{"url": 7}', '{"name": "x"}', "\0\0\0", '{"url": "file:///x"}', "[" * 100000):
        with open(path, "w") as f:
            f.write(text)
        assert store.load("chat1") is None and store.every_app() == []
    with open(path, "w") as f:
        json.dump({"url": "https://a.example/", "every": "x", "longest": 99, "background": "always?", "metered": 1, "name": ["x"], "icon": "../../x"}, f)
    app = store.load("chat1")
    assert (app["every"], app["close_after"], app["background"], app["metered"], app["name"]) == (15, 180, "off", False, "Web app")
    assert store.icon_of(app) == "kite-webapps"
    assert store.load("../chat1") is None


def test_how_long_a_check_may_last_in_a_record():
    def of(**more):
        store.write(os.path.join(store.config_dir(), "chat1.json"), json.dumps(dict({"url": "https://a.example/", "profile": "default"}, **more)))
        return store.load("chat1")["close_after"]
    assert [of(longest=n) for n in (1, 3, 5)] == [60, 180, 300]          # (2026.12.24 had minutes)
    assert of() == 180 and of(longest=2) == 180 and of(longest=True) == 180
    assert [of(close_after=n) for n in (15, 45, 600, 1800)] == [15, 45, 600, 1800]
    for nonsense in (14, 1801, 0, -60, "60", None, True, 60.5, [60], 1e99):
        assert of(close_after=nonsense) == 180, nonsense


# ---- whose window
def whose(app_id):
    found = store.find(app_id, store.index(store.every_app()))
    return found["id"] if found else None


def test_a_window_belongs_to_the_app_of_its_host_path_and_profile():
    one = store.new_profile("Work")
    for ident, url, profile in (("root1", "https://a.example.org/", "default"), ("room1", "https://a.example.org/room", "default"),
                                ("room7", "https://a.example.org/room/7", "default"), ("work1", "https://a.example.org/", one["id"]),
                                ("deep1", "https://b.example.org/x/y?z=1#q", "default"), ("umlaut", "https://c.example.org/é/a%20b", "default")):
        record(store, ident, url=url, profile=profile)
    record(store, "other", url="https://a.example.org/", brave="Profile 1", profile="default")
    end = "kite-" + one["id"]
    for app_id, ident in (("brave-a.example.org__-Default", "root1"), ("brave-a.example.org__room-Default", "room1"),
                          ("brave-a.example.org__room_7-Default", "room7"), ("brave-a.example.org__room_7_x-Default", "room7"),
                          ("brave-a.example.org__room_70-Default", "room1"), ("brave-a.example.org__roommate-Default", "root1"),
                          ("brave-a.example.org__room-" + end, "work1"), ("brave-a.example.org__-Profile_1", "other"),
                          ("brave-b.example.org__x_y-Default", "deep1"), ("brave-b.example.org__login-Default", "deep1"),
                          ("brave-c.example.org__%C3%A9_a%20b-Default", "umlaut"), ("chromium-a.example.org__-Default", "root1"),
                          ("brave-browser", None), ("", None), (None, None), ("brave-a.example.org__-Profile_2", None), ("brave-x.example.org__-Default", None),
                          ("brave-a.example.org.evil.net__-Default", None), ("brave-abcdefghijklmnopabcdefghijklmnop-Default", None),
                          ("org.kiteos.Files", None)):
        assert whose(app_id) == ident, app_id
    for app in store.every_app():
        assert whose(store.window_class(app)) == app["id"]


def test_two_apps_of_one_address_need_two_profiles():
    one = store.new_profile("Work")
    record(store, "chat1")
    apps = store.every_app()
    assert store.same_place("https://chat.example.org/?x=1", "default", apps)["id"] == "chat1"
    assert store.same_place("https://chat.example.org/?x=1", "default", apps, but="chat1") is None
    assert store.same_place("https://chat.example.org/", one["id"], apps) is None
    assert store.same_place("https://chat.example.org/room", "default", apps) is None


# ---- profiles
def test_a_profile_has_a_name_of_its_own_and_a_folder():
    one, two, three = store.new_profile("Work"), store.new_profile(" work\n"), store.new_profile("Default")
    assert [p["name"] for p in store.profiles()] == ["Default 2", "Work", "work 2"]
    store.rename_profile(two["id"], "Work")
    store.rename_profile(three["id"], "\0")
    store.rename_profile(one["id"], "WORK")
    assert store.profile_name(two["id"]) == "Work 2" and store.profile_name(three["id"]) == "Default 2" and store.profile_name(one["id"]) == "WORK"
    assert store.profile("default") is None and store.profile_name("default") == "Default" and store.profile("../x") is None
    assert store.profile_dir(one["id"]).endswith("/kite/webapps/profiles/" + one["id"]) and store.profile_folder(one["id"]) == "kite-" + one["id"]
    store.remove_profile("default")


def old_app(ident="chat1", **more):
    """As 2026.12.24 wrote it down, with its profile's folder."""
    store.write(os.path.join(store.config_dir(), ident + ".json"), json.dumps(dict({
        "name": "Chat", "url": "https://chat.example.org/", "created": 5, "longest": 5, "background": "times", "notifications": True}, **more)))
    folder = os.path.join(store.data_dir(ident), "profile", "kite-webapp-" + ident)
    os.makedirs(folder)
    with open(os.path.join(folder, "Cookies"), "w") as f:
        f.write("signed in")
    return folder


def test_what_2026_12_24_made_stays_signed_in():
    folder = old_app()
    old_app("chat2", notifications=False)
    path = os.path.join(store.data_dir("chat2"), "profile", "kite-webapp-chat2", "Preferences")
    store.write(path, json.dumps({"profile": {"content_settings": {"exceptions": {"notifications": {"https://chat.example.org:443,*": {"setting": 2}}}}}}))
    before = store.load("chat1")                        # even before it is written down
    assert before["profile"] == "chat1" and store.profile_dir("chat1") == os.path.dirname(folder) and store.profile_name("chat1") == "Chat"
    brave.migrate()
    brave.migrate()
    app = store.load("chat1")
    assert (app["profile"], app["close_after"], app["background"]) == ("chat1", 300, "times")
    assert [p["name"] for p in store.profiles()] == ["Chat", "Chat 2"]
    assert store.may_send(app) and store.state("chat1")["opened"]       # it had been allowed: nobody need be asked
    command = brave.window_command("b", app)
    assert "--user-data-dir=" + os.path.dirname(folder) in command and "--profile-directory=" + os.path.basename(folder) in command
    assert whose("brave-chat.example.org__-kite-webapp-chat1") == "chat1" and whose("brave-chat.example.org__-kite-webapp-chat2") == "chat2"
    with open(path) as f:                               # it had been forbidden to send any: the app's switch says that now
        assert json.load(f)["profile"]["content_settings"]["exceptions"]["notifications"]["https://chat.example.org:443,*"] == {"setting": 1}
    # another app joins it, the first one goes to Default, or goes: the profile stays, with its sign-in
    record(store, "mail1", url="https://mail.example.org/", profile="chat1")
    store.change("chat1", profile="default")
    store.remove("chat1")
    assert os.path.exists(os.path.join(folder, "Cookies")) and whose("brave-mail.example.org__-kite-webapp-chat1") == "mail1"
    store.remove_profile("chat1")
    assert os.path.exists(folder)                       # not while an app is in it
    store.remove("mail1")
    store.remove_profile("chat1")
    assert not os.path.exists(store.data_dir("chat1")) and [p["id"] for p in store.profiles()] == ["chat2"]


HALF = "\ud83d"                    # half an emoji, as a site leaves it that cuts a preview by its length


def test_a_strangers_text_is_made_whole():
    assert store.whole("a" + HALF + "…") == "a\ufffd…" and store.whole("\ud83d\ude00") == "\U0001f600"
    assert store.whole("x\0y\x1b\u202ez\nnext\tone") == "xyz\nnext\tone" and store.whole(None) == ""
    assert store.whole("שלום\u200f 👩‍💻") == "שלום\u200f 👩‍💻"          # marks that belong to the words stay
    assert HALF not in store.clean("x" + HALF)
    england = "\U0001f3f4" + "".join(chr(0xE0000 + ord(c)) for c in "gbeng") + "\U000e007f"
    assert store.clean("face \U0001fae9 \U0001facf " + england) == "face \U0001fae9 \U0001facf " + england     # newer than this Python
    assert store.clean("a\uffff\ufdd0\ue000\u202e\u200eb") == "ab"
    store.note("chat1", greeted=["a" + HALF], when=7)                     # and what got through all the same does not stop the writing
    assert store.state("chat1")["when"] == 7


def test_removing_leaves_nothing_but_the_sign_in(tmp_path):
    one = store.new_profile("Work")
    app = made.add("https://chat.example.org/", name="Chat", profile=one["id"])
    brave.prepare(one["id"])
    store.note(app["id"], when=5)
    store.remove(app["id"])
    left = [os.path.join(d, n) for d, _s, f in os.walk(tmp_path) for n in f]
    assert not any(app["id"] in p for p in left) and store.ids() == [] and not os.path.exists(store.data_dir(app["id"]))
    assert os.path.exists(os.path.join(store.profile_dir(one["id"]), "Local State"))
    store.remove_profile(one["id"])
    assert not any(one["id"] in p for p in [os.path.join(d, n) for d, _s, f in os.walk(tmp_path) for n in f])


def rules_of(ident):
    with open(os.path.join(store.profile_dir(ident), store.profile_folder(ident), "Preferences")) as f:
        return json.load(f)["profile"]["content_settings"]["exceptions"]["notifications"]


def test_in_a_further_profile_nobody_is_asked(monkeypatch):
    """Its folder is KiteOS's own. What a person has chosen in Brave stays, and nothing is written while it runs."""
    one = store.new_profile("Work")
    app = made.add("https://chat.example.org/", name="Chat", profile=one["id"])
    assert store.may_send(app) and rules_of(one["id"]) == {"https://chat.example.org:443,*": {"setting": 1}}
    monkeypatch.setattr(brave, "main_of", lambda _folder: 77)
    mail = made.add("https://mail.example.org/", name="Mail", profile=one["id"])
    assert not store.may_send(mail) and len(rules_of(one["id"])) == 1       # asked as anywhere, until Brave starts again
    monkeypatch.setattr(brave, "main_of", lambda _folder: 0)
    path = os.path.join(store.profile_dir(one["id"]), store.profile_folder(one["id"]), "Preferences")
    with open(path) as f:
        have = json.load(f)
    have["profile"]["content_settings"]["exceptions"]["notifications"]["https://mail.example.org:443,*"] = {"setting": 2}
    have["zoom"] = 5
    store.write(path, json.dumps(have))
    brave.prepare(one["id"])
    assert rules_of(one["id"])["https://mail.example.org:443,*"] == {"setting": 2} and store.may_send(store.load(mail["id"]))
    with open(path) as f:
        assert json.load(f)["zoom"] == 5
    store.forget_profile(one["id"])                                         # cleared: the permissions went too
    brave.prepare(one["id"])
    assert rules_of(one["id"]) == {"https://chat.example.org:443,*": {"setting": 1}, "https://mail.example.org:443,*": {"setting": 1}}
    default = made.add("https://chat.example.org/", name="Chat")
    assert not store.may_send(default)                                      # in the person's own Brave they are asked


def test_at_another_site_it_has_to_be_allowed_anew(monkeypatch):
    app = record(store)
    store.note("chat1", opened=True, proved=True)
    assert store.may_send(made.readdress(app, "https://chat.example.org/room/7")) and store.state("chat1")["opened"]
    app = made.readdress(store.load("chat1"), "https://talk.example.org/")
    assert app["url"] == "https://talk.example.org/" and not store.may_send(app) and not store.state("chat1")["opened"]
    one = store.new_profile("Work")
    app = made.add("https://chat.example.org/", name="Chat", profile=one["id"])
    app = made.readdress(app, "https://talk.example.org/")              # KiteOS's own folder: allowed there at once
    assert store.may_send(app) and "https://talk.example.org:443,*" in rules_of(one["id"])


def test_what_cannot_be_deleted_is_said(tmp_path, monkeypatch):
    one = store.new_profile("Work")
    theirs = tmp_path / "theirs"
    (theirs / "deep").mkdir(parents=True)
    os.makedirs(os.path.dirname(store.profile_dir(one["id"])))
    os.symlink(theirs, store.profile_dir(one["id"]))
    store.remove_profile(one["id"])                     # a link goes, what it leads to is somebody's
    assert not os.path.lexists(store.profile_dir(one["id"])) and (theirs / "deep").exists() and store.profiles() == []
    two = store.new_profile("Family")
    brave.prepare(two["id"])
    monkeypatch.setattr(store.shutil, "rmtree", lambda *_a, **_k: None)
    with pytest.raises(OSError, match="could not be deleted"):
        store.remove_profile(two["id"])
    assert store.profile(two["id"])


def test_clearing_a_profile_keeps_it_and_its_apps():
    one = store.new_profile("Work")
    app = made.add("https://chat.example.org/", name="Chat", profile=one["id"])
    brave.prepare(one["id"])
    assert store.size_of(one["id"]) > 0
    store.forget_profile(one["id"])
    store.forget_profile("default")                     # the person's own Brave is never touched
    assert store.load(app["id"]) and store.profile(one["id"]) and not os.path.exists(store.profile_dir(one["id"]))


def test_a_name_changes_its_letter_and_a_picture_stays():
    app = made.add("https://chat.example.org/", name="Chat")
    first = store.icon_of(app)
    app = made.rename(app, "Work")
    assert store.icon_of(app) != first and not os.path.exists(first)
    assert "Name=Work\n" in launcher(app["id"]) and "Icon=" + store.icon_of(app) in launcher(app["id"])
    assert made.rename(app, " \n ") == app


# ---- the browser
def their_brave(tmp_path, **state):
    folder = tmp_path / "config" / "BraveSoftware" / "Brave-Browser"
    folder.mkdir(parents=True)
    (folder / "Local State").write_text(json.dumps(state))
    return folder


def test_the_persons_own_brave_is_started_as_they_would_and_never_written_to(tmp_path, monkeypatch):
    monkeypatch.setenv("KITE_WEBAPPS_BROWSER", "/usr/bin/true")
    monkeypatch.setattr(brave, "home", lambda browser=None: str(tmp_path / "config" / "BraveSoftware" / "Brave-Browser"))
    folder = their_brave(tmp_path, profile={"last_used": "Profile 1"})
    before = {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}
    app = made.add("https://chat.example.org/", name="Chat")
    assert (app["profile"], app["brave"]) == ("default", "Profile 1")
    assert brave.window_command("b", app) == ["b", "--profile-directory=Profile 1", "--app=https://chat.example.org/"]
    brave.prepare("default")
    brave.migrate()
    assert {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()} == before
    for odd in ({}, {"profile": 5}, {"profile": {"last_used": "../../x"}}, {"profile": {"last_used": 7}}):
        (folder / "Local State").write_text(json.dumps(odd))
        assert brave.person_in_use() == "Default"
    (folder / "Local State").write_text("{")
    assert brave.person_in_use() == "Default"


def test_another_chromium_names_its_windows_otherwise(monkeypatch):
    app = record(store)
    for command, prefix in (("brave-browser-stable", "brave"), ("chromium", "chromium"), ("google-chrome-stable", "chrome"),
                            ("microsoft-edge-stable", "msedge"), ("vivaldi-stable", "vivaldi")):
        monkeypatch.setattr(brave, "find", lambda command=command: "/usr/bin/" + command)
        assert store.window_class(app) == prefix + "-chat.example.org__-Default" and whose(store.window_class(app)) == "chat1"


def test_a_person_who_was_deleted_in_brave(tmp_path, monkeypatch):
    from kitewebapps import away
    folder = their_brave(tmp_path, profile={"last_used": "Profile 2"})
    app = record(store)
    assert away.with_person(app)["brave"] == "Profile 2" and brave.is_in_use(store.load("chat1"))
    (folder / "Default").mkdir()
    assert away.with_person(record(store))["brave"] == "Default" and not brave.is_in_use(store.load("chat1"))


def test_which_process_has_the_page():
    before = {1: 40.0, 2: 0.05, 3: 2.0}                                 # tabs, and the empty one that is kept ready (2)
    assert brave.page_of(before, {1: 44.0, 2: 0.3, 3: 2.0, 4: 0.03}) == 2
    assert brave.page_of({}, {5: 0.04, 6: 0.9}) == 6 and brave.page_of({}, {}) == 0
    assert brave.page_of({1: 40.0}, {1: 41.0}) == 1                     # it shares the one of its site
    first = {1: 44.0, 2: 0.3, 3: 2.0, 4: 0.03}
    assert brave.page_after(before, first, {**first, 4: 5.0}) == (2, False)           # a tab that somebody opened since
    assert brave.page_after(before, first, {1: 44.0, 3: 2.0, 4: 0.03}) == (0, True)
    early = dict(first)
    early[4] = 3.0                                                      # and one that came in the first seconds
    assert brave.page_after(before, early, early) == (2, False)
    assert brave.page_after(before, {1: 40.0, 2: 0.06, 3: 2.0}, {1: 40.0, 2: 0.9, 3: 2.0, 5: 3.0}) == (2, False)    # a slow start


def test_a_further_profile_is_a_brave_of_its_own_and_only_the_owner_can_look():
    one = store.new_profile("Work")
    app = record(store, profile=one["id"])
    command = brave.window_command("b", app)
    top = store.profile_dir(one["id"])
    assert "--user-data-dir=" + top in command and "--profile-directory=kite-" + one["id"] in command and command[-1] == "--app=" + app["url"]
    assert not any("debugging" in a or "headless" in a or "password-store" in a for a in command)
    brave.prepare(one["id"])
    assert os.stat(top).st_mode & 0o777 == 0o700
    path = os.path.join(top, "kite-" + one["id"], "Preferences")
    store.write(path, json.dumps({"browser": {"zoom": 2}}))
    brave.prepare(one["id"])
    with open(path) as f:
        assert json.load(f)["browser"] == {"zoom": 2}           # set once, when it was new: then it is the person's


def test_a_lock_of_a_computer_with_another_name_does_not_stop_it():
    one = store.new_profile("Work")
    top = store.profile_dir(one["id"])
    os.makedirs(top)
    os.symlink("another-computer-99999999", os.path.join(top, "SingletonLock"))
    brave.prepare(one["id"])
    assert not os.path.lexists(os.path.join(top, "SingletonLock"))


def test_how_a_browser_ended(tmp_path, monkeypatch):
    monkeypatch.setattr(brave, "home", lambda browser=None: str(tmp_path / "b"))
    (tmp_path / "b").mkdir()
    assert brave.ended_in_order("default", 7)                   # it has put its lock away
    os.symlink("computer-7", tmp_path / "b" / "SingletonLock")
    assert not brave.ended_in_order("default", 7) and brave.ended_in_order("default", 17)      # (another one runs by now)


def test_whose_processes(tmp_path, monkeypatch):
    monkeypatch.setattr(brave, "PROC", str(tmp_path / "proc"))
    one = store.new_profile("Work")
    top, exe = store.profile_dir(one["id"]), "/opt/brave.com/brave/brave"
    for pid, words in ((1, exe + " --enable-features=X"), (2, exe + " --type=renderer --lang=en"), (3, exe + "\0--user-data-dir=" + top + "\0--app=x"),
                       (4, exe + " --type=gpu-process --user-data-dir=" + top), (5, exe + " --user-data-dir=/tmp/wifi --app=x"), (6, "/usr/bin/python3\0brave")):
        (tmp_path / "proc" / str(pid)).mkdir(parents=True)
        (tmp_path / "proc" / str(pid) / "cmdline").write_text(words)
    assert brave.processes("default") == {1: True, 2: False} and brave.processes(one["id"]) == {3: True, 4: False}
    assert brave.processes("gone1") == {}


def test_the_agent_is_asked_once(monkeypatch):
    monkeypatch.setenv("KITE_WEBAPPS_BROWSER", BRAVE)
    known = brave.learn(brave.find())
    assert "Headless" not in known["agent"] and "Chrome/159" in known["agent"] and known["hints"]["brands"][0]["brand"] == "Brave"
    monkeypatch.setattr(brave, "HIDDEN", ("never started",))
    assert brave.learn(brave.find(), start=None) == known               # known until Brave is another one


def test_without_a_browser(monkeypatch):
    monkeypatch.delenv("KITE_WEBAPPS_BROWSER", raising=False)
    assert brave.find(which=lambda _n: None) is None
    assert brave.find(which=lambda n: "/usr/bin/" + n if n == "chromium" else None) == "/usr/bin/chromium"
