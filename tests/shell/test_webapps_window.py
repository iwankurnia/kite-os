"""The window "Web Apps" (kite-webapps), built for real: adding an app by its
address, its settings, removing it. A server on 127.0.0.1 and a pretended
Brave. Needs a display; skipped without one."""
import importlib.machinery
import importlib.util
import os
import sys
import time

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

if not Gtk.init_check()[0]:
    pytest.skip("no display", allow_module_level=True)

from webapps_common import BRAVE, KITE, PROGRAM, home, record  # noqa: E402
from webapps_site import Site  # noqa: E402
from kitewebapps import store, words  # noqa: E402

SHARE = os.path.join(os.path.dirname(os.path.dirname(KITE)), "share", "kite")


@pytest.fixture(scope="module")
def site():
    s = Site()
    yield s
    s.close()


@pytest.fixture
def window(tmp_path, monkeypatch):
    home(tmp_path, monkeypatch)
    for k, v in (("KITE_UI_LIB", os.path.join(KITE, "ui")), ("KITE_UI_DIR", os.path.join(KITE, "ui")), ("KITE_UI_CSS", SHARE + "/ui/kite-ui.css"),
                 ("KITE_UI_SHARE", SHARE + "/ui"), ("KITE_APPS_CSS", SHARE + "/apps/apps.css"), ("KITE_WEBAPPS_LIB", os.path.join(KITE, "webapps")),
                 ("KITE_WEBAPPS_BROWSER", BRAVE), ("KITE_APPHOST", "0")):
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(store, "PROGRAM", PROGRAM)
    loader = importlib.machinery.SourceFileLoader("kite_webapps_window", os.path.join(KITE, "apps", "kite-webapps"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    app = module.make_app()
    import kiteui
    answers = []
    monkeypatch.setattr(kiteui, "confirm", lambda *a, **k: answers.append(a[1]) or True)
    monkeypatch.setattr(kiteui, "message", lambda *a, **k: answers.append(a[1:]))
    typed = []
    monkeypatch.setattr(kiteui, "ask_text", lambda *a, **k: answers.append((a[1], a[2] if len(a) > 2 else "")) or (typed.pop(0) if typed else None))
    wins = []

    def make():
        win = app.window_class(None)
        win.answers, win.typed = answers, typed
        win.show_all()
        wins.append(win)
        turn(0.05)
        return win
    yield make
    for win in wins:
        win.destroy()
    turn(0.3)


def turn(seconds=0.05, until=None):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not (until and until()):
        while GLib.MainContext.default().iteration(False):
            pass
        time.sleep(0.005)
    return until() if until else None


def shown(widget):
    """The words that can be seen in WIDGET."""
    out = []

    def walk(w):
        if not w.get_visible():
            return
        if isinstance(w, Gtk.Label):
            out.append(w.get_text())
        if isinstance(w, Gtk.Container):
            w.forall(walk)
    walk(widget)
    return "\n".join(out)


def test_empty_then_an_app_by_its_address(window, site):
    win = window()
    assert "Turn a website into an app" in shown(win) and not win.plus.get_visible()
    win.show_add()
    page = win.page
    page.address.set_text("not an address")
    page.look()
    assert words.LOOK_UP["address"] in shown(page) and not page.rest.get_visible()
    page.address.set_text(site.url("/"))
    page.look()
    assert win.answers == ["Use an address without a safe connection?"]         # (http, and no other word about it)
    assert turn(20, page.rest.get_visible)
    assert page.name.get_text() == "Chat Example" and page.icon.chosen == "site0" and len(page.icon.items) == 6
    assert [a for _b, a in page.at] == [site.url("/app?from=manifest"), site.url("/")] and page.at[0][0].get_active()
    assert "The site's own start: " + site.url("/app?from=manifest") in shown(page)
    page.background.group.foreach(lambda b: b.set_active(True) if b.kite_item == "times" else None)
    assert words.EXPLAINED["times"] in shown(page)
    page.name.set_text("  Chat\tof mine ")
    page.add_it()
    turn(0.3)
    app, = store.every_app()
    assert (app["name"], app["background"], app["icon_kind"]) == ("Chat of mine", "times", "site")
    assert win.shown == ("app", app["id"]) and os.path.exists(store.launcher_path(app["id"]))
    folder = page.folder
    turn(0.3)
    assert not os.path.exists(folder)                                               # nothing of the look-up stays


def test_the_page_that_was_typed_can_be_the_start(window, site):
    win = window()
    win.show_add()
    page = win.page
    page.look_at(site.url("/room/7#/x"))
    assert turn(20, page.rest.get_visible)
    assert page.start_address() == site.url("/room/7#/x") and "The page you typed" in shown(page)
    page.at[1][0].set_active(True)
    assert page.start_address() == site.url("/app?from=manifest")
    page.at[0][0].set_active(True)
    page.add_it()
    assert store.every_app()[0]["url"] == site.url("/room/7#/x")


def test_another_address_while_one_is_looked_at(window, site):
    win = window()
    win.show_add()
    page = win.page
    page.look_at(site.url("/slow?20"))
    getter = page.getter
    page.address.set_text("https://other.example.org")
    assert getter.end == 0 and page.getter is None and "Looking at" not in shown(page)


def test_a_site_that_says_nothing_can_still_be_an_app(window, site):
    win = window()
    win.show_add()
    page = win.page
    page.look_at(site.url("/refused"))
    assert turn(20, page.rest.get_visible)
    assert page.icon.chosen == "letter" and page.icon.get()[0] == "letter" and page.name.get_text() == "localhost"
    page.name.set_text("")
    assert not page.ok.get_sensitive()
    page.add_it()
    assert store.ids() == []


def test_the_settings_follow_the_choice_and_the_last_check(window):
    record(store)
    win = window()
    assert "Chat" in shown(win) and win.plus.get_visible()
    win.show_app("chat1")
    page = win.page
    assert not page.card.get_visible()
    page.set(background="times")
    turn()
    assert page.card.get_visible() and "Not checked yet" in shown(page) and "Look for messages every" in shown(page)
    store.note("chat1", when=store.now(), took=25, result="ok")
    assert turn(5, lambda: ", 25 seconds" in shown(page))                    # the file says it, nobody asks
    page.set(every=60, saver="off", metered=True)
    app = store.load("chat1")
    assert (app["every"], app["saver"], app["metered"]) == (60, "off", True)
    page.set(background="always")
    turn()
    assert "Look for messages every" not in shown(page) and page.saver.control.get_active_text() == "Disconnect"
    assert store.load("chat1")["saver"] == ""                                       # what was chosen for the other way does not count
    assert "Not connected now" in shown(page)
    store.note("chat1", running="stay", started=store.now(), result="ok")
    assert turn(5, lambda: "Connected since" in shown(page))
    store.write(os.path.join(store.run_dir(), "chat1.window"), "open")              # (the shell writes it, kiteshell/webapps.py)
    assert turn(5, lambda: "The app is open" in shown(page))
    page.set(background="times")
    assert not page.now.get_sensitive()
    os.unlink(os.path.join(store.run_dir(), "chat1.window"))
    store.note("chat1", running="check", started=store.now())
    assert turn(5, lambda: "Looking now" in shown(page)) and not page.now.get_sensitive()
    store.note("chat1", running="check", started=store.now() - 9999)                # it was cut off: the file still says it runs
    page.refresh()
    assert "Looking now" not in shown(page) and page.now.get_sensitive()


def test_how_long_a_check_may_last(window):
    record(store, background="times")
    win = window()
    win.show_app("chat1")
    page = win.page
    offered = [row[0] for row in page.lasts.get_model()]
    assert offered == ["30 seconds", "1 minute", "2 minutes", "3 minutes", "5 minutes", "10 minutes", "Another time…"]
    assert page.lasts.get_active_text() == "3 minutes" and "Close it after" in shown(page) and words.SOONER in shown(page)
    page.lasts.set_active_id("600")
    assert store.load("chat1")["close_after"] == 600
    win.typed[:] = ["2 hours", "31 minutes", "45 s"]                                # what cannot be is said, and asked again
    page.lasts.set_active_id("other")
    assert [a[1] for a in win.answers] == ["From 15 seconds to 30 minutes, for example 45 seconds or 1:30.", "Write a time like 45 seconds, 2 minutes or 1:30.",
                                           words.OUT_OF_RANGE]
    assert store.load("chat1")["close_after"] == 45 and page.lasts.get_active_text() == "45 seconds" and len(page.lasts.get_model()) == 8
    page.lasts.set_active_id("other")                                               # and thought better of it
    assert store.load("chat1")["close_after"] == 45 and page.lasts.get_active_text() == "45 seconds"
    page.sooner.control.set_active(False)
    assert store.load("chat1")["sooner"] is False
    page.set(background="always")
    turn()
    assert "Close it after" not in shown(page) and "Close it sooner" not in shown(page)


def test_a_second_account_gets_another_profile(window, site):
    record(store, url=site.url("/room/7"), name="Chat Example")
    win = window()
    win.show_add()
    page = win.page
    page.look_at(site.url("/room/7"))
    assert turn(20, page.rest.get_visible)
    assert page.taken.get_visible() and "already" in shown(page) and not page.ok.get_sensitive()     # there is no other one yet
    page.add_it()
    assert len(store.ids()) == 1
    win.typed[:] = ["Work"]
    page.profile.combo.set_active_id("+")
    turn()
    assert page.profile.combo.get_active_text() == "Work (new)" and page.ok.get_sensitive() and not page.taken.get_visible()
    assert page.name.get_text() == "Chat Example (Work)" and store.profiles() == []                  # made when the app is
    page.profile.combo.set_active_id("+")                                                            # asked again, and cancelled
    assert page.profile.active == "new"
    page.add_it()
    one, = store.profiles()
    app = next(a for a in store.every_app() if a["id"] != "chat1")
    assert one["name"] == "Work" and app["profile"] == one["id"] and app["name"] == "Chat Example (Work)"
    win.show_add()                                                      # both have it: nothing is free
    win.page.look_at(site.url("/room/7"))
    assert turn(20, win.page.rest.get_visible) and win.page.taken.get_visible()
    store.remove("chat1")
    win.show_add()                                                      # Default is, now
    win.page.look_at(site.url("/room/7"))
    assert turn(20, win.page.rest.get_visible) and not win.page.taken.get_visible() and win.page.profile.active == "default"
    assert words.DEFAULT_SAID in shown(win.page)


def test_a_profile_is_called_what_it_will_be_called(window, site):
    store.new_profile("Work")
    win = window()
    win.show_add()
    page = win.page
    page.look_at(site.url("/room/7"))
    assert turn(20, page.rest.get_visible)
    win.typed[:] = ["work"]
    page.profile.combo.set_active_id("+")
    turn()
    assert page.profile.combo.get_active_text() == "work 2 (new)"
    page.add_it()
    assert [p["name"] for p in store.profiles()] == ["Work", "work 2"]


def test_another_address_is_asked_for_anew(window):
    record(store, background="times")
    win = window()
    win.show_app("chat1")
    win.typed[:] = ["https://talk.example.org/"]
    win.page.readdress()
    turn()
    assert store.load("chat1")["url"] == "https://talk.example.org/" and words.FIRST_OPEN % "Chat" in shown(win.page)


def test_moving_to_another_profile_says_what_happens(window):
    one = store.new_profile("Work")
    record(store)
    record(store, "chat2", name="Talk", profile=one["id"])
    record(store, "mail1", name="Mail", url="https://mail.example.org/")
    win = window()
    win.show_app("chat1")
    page = win.page
    assert words.COOKIES in shown(page) and words.DEFAULT_SAID in shown(page)
    page.profile.combo.set_active_id(one["id"])
    assert win.answers == [("“Chat” cannot be moved there", words.taken(store.load("chat2"), one["id"]))] and page.profile.active == "default"
    win.show_app("mail1")
    page = win.page
    page.profile.combo.set_active_id(one["id"])
    assert win.answers[-1] == "Move “Mail” to “Work”?"
    assert turn(15, lambda: store.load("mail1")["profile"] == one["id"])
    turn(0.3)
    assert words.COOKIES not in shown(page) and words.FURTHER_SAID in shown(page)
    win.typed[:] = ["Family"]
    page.profile.combo.set_active_id("+")
    assert turn(15, lambda: store.load("mail1")["profile"] not in ("default", one["id"]))
    assert [p["name"] for p in store.profiles()] == ["Family", "Work"]
    page.profile.combo.set_active_id("default")
    page.refresh()                                                      # a file has changed while its windows close
    assert turn(15, lambda: store.load("mail1")["profile"] == "default") and store.load("mail1")["brave"] == "Default"


def test_before_it_is_looked_at_unseen_somebody_says_that_it_may_send(window):
    record(store, allowed="")
    win = window()
    win.show_app("chat1")
    page = win.page
    assert "forever" not in shown(page)                                 # (nothing is, while it is off)
    page.set(background="times")
    turn()
    assert words.FIRST_OPEN % "Chat" in shown(page) and words.THEN_SAY not in shown(page)
    assert "Waiting until you have said" in shown(page) and not page.now.get_sensitive()
    store.note("chat1", opened=True)
    assert turn(5, lambda: words.THEN_SAY in shown(page))
    page.allowed()
    turn()
    assert store.may_send(store.load("chat1")) and "forever" not in shown(page) and page.now.get_sensitive()
    store.note("chat1", asks=5)
    assert turn(5, lambda: "It has a question for you" in shown(page)) and not page.now.get_sensitive()


def test_the_list_says_who_waits_and_leads_there(window):
    from kitewebapps import brave
    record(store, background="always", allowed="")
    record(store, "mail1", name="Mail", url="https://mail.example.org/", background="times")
    record(store, "off01", name="Off", url="https://off.example.org/", allowed="")
    win = window()
    assert shown(win).count(words.WAITS) == 1 and "Stays connected" not in shown(win) and "Looks for messages every" in shown(win)
    win.show_app("chat1")
    turn()
    assert win.get_focus() in win.page.buttons_of(win.page.first)
    store.note("chat1", opened=True)
    win.show_app("chat1")
    turn()
    assert win.get_focus() in win.page.buttons_of(win.page.said_so)
    win.show_list()
    store.note("mail1", asks=5)
    assert turn(5, lambda: "It has a question for you" in shown(win))
    # in a further profile nobody is asked
    one = store.new_profile("Work")
    record(store, "work1", name="Chat (Work)", profile=one["id"], allowed="")
    win.show_app("work1")
    win.page.set(background="times")
    turn()
    assert store.may_send(store.load("work1")) and "forever" not in shown(win.page) and not brave.main_of(store.profile_dir(one["id"]))


def test_what_is_kept_connected_says_why(window):
    record(store, background="always")
    store.note("chat1", running="stay", result="ok", kept=True)
    win = window()
    win.show_app("chat1")
    assert words.KEPT in shown(win.page) and words.SILENT in shown(win.page)


def test_of_another_person_it_waits_and_says_so(window, monkeypatch):
    from kitewebapps import brave
    monkeypatch.setattr(brave, "person_in_use", lambda: "Profile 1")
    record(store, background="always")
    win = window()
    win.show_app("chat1")
    assert "in use by another of its people" in shown(win.page)


def test_a_window_that_asks_first_is_not_moved_behind_ones_back(window, monkeypatch):
    one = store.new_profile("Work")
    record(store)
    win = window()
    answer = [4]
    monkeypatch.setattr(win, "start", lambda *argv, done=None: win.answers.append(argv) or done(answer[0], ""))
    win.show_app("chat1")
    page = win.page
    page.profile.combo.set_active_id(one["id"])
    turn()
    assert ("stop", "chat1", "--again") in win.answers and win.answers[-1] == ("“Chat” was not moved", words.STAYED)
    assert store.load("chat1")["profile"] == "default" == page.profile.active
    # and one whose page has been left meanwhile is moved all the same
    later = []
    monkeypatch.setattr(win, "start", lambda *argv, done=None: later.append(done))
    page.profile.combo.set_active_id(one["id"])
    win.show_list()
    turn(0.3)
    later[0](0, "")
    assert store.load("chat1")["profile"] == one["id"]


def test_what_goes_with_a_profile_is_named(window, monkeypatch):
    one = store.new_profile("Work")
    record(store)
    record(store, "chat2", name="Talk", profile=one["id"])
    win = window()
    win.show_profiles()
    asked = []
    monkeypatch.setattr(win.page, "ask", lambda who, text, more: asked.append(more) and False)
    win.page.remove(store.profile(one["id"]))
    assert "Talk is removed too" in asked[0][1].get_text()


def test_an_app_of_2026_12_24_is_offered_default(window):
    store.save_profile({"id": "chat1", "name": "Chat", "old": True, "created": 1})
    record(store, profile="chat1")
    win = window()
    win.show_app("chat1")
    assert words.ALONE_SAID in shown(win.page)
    record(store, "mail1", url="https://mail.example.org/", profile="chat1")
    win.page.refresh()
    assert words.FURTHER_SAID in shown(win.page)


def test_the_page_of_the_profiles(window, monkeypatch):
    one, two = store.new_profile("Work"), store.new_profile("Family")
    record(store)
    record(store, "chat2", name="Talk", profile=one["id"])
    record(store, "mail1", name="Mail", url="https://mail.example.org/", profile=two["id"])
    win = window()
    assert "Profiles" in shown(win)
    win.show_profiles()
    page = win.page
    assert list(page.rows) == ["default", two["id"], one["id"]] and "In it: Talk" in shown(page)
    assert "Remove…" not in shown(page.rows["default"]) and "Rename…" not in shown(page.rows["default"]) and "Open in Brave" in shown(page.rows["default"])
    win.typed[:] = ["Office"]
    page.rename(one)
    assert "Office" in shown(page)
    win.typed[:] = ["Third"]
    page.create()
    assert "Third" in shown(page) and "No web app is in it." in shown(page)
    asked = []
    monkeypatch.setattr(page, "ask", lambda who, text, more: asked.append((text, more[0].get_active() if more else None, len(more))) or True)
    page.remove(store.profile(two["id"]))                               # its app goes on in Default
    assert turn(10, lambda: store.profile(two["id"]) is None) and store.load("mail1")["profile"] == "default"
    page.remove(store.profile(one["id"]))                               # and this one cannot: Default has that address
    assert turn(10, lambda: store.profile(one["id"]) is None) and store.load("chat2") is None and store.load("chat1")
    assert "In it: Mail." in asked[0][0] and asked[0][1:] == (True, 1) and asked[1][1:] == (False, 2)


def test_the_page_says_what_the_times_come_to(window):
    """Four chats every five minutes: that cannot be kept, and a connection costs no more."""
    for n in range(1, 5):
        record(store, "chat%d" % n, name="Chat %d" % n, background="times", every=5)
        store.note("chat%d" % n, usual=70, when=store.now(), took=70, result="ok")
    win = window()
    win.show_app("chat1")
    page = win.page
    turn(0.1)
    assert "about every 19 minutes on battery" in shown(page) and "little power" not in shown(page)
    assert page.better.get_visible() and "keeps its memory" in shown(page)
    page.connect_instead()
    assert store.load("chat1")["background"] == "always" and not page.better.get_visible() and page.background.get_active_id() == "always"
    win.show_app("chat2")
    win.page.set(every=60)
    assert "With these apps" not in shown(win.page) and not win.page.better.get_visible()


def test_the_choices_are_large_enough_for_a_finger(window, site):
    win = window()
    win.show_add()
    win.page.look_at(site.url("/room/7"))
    assert turn(20, win.page.rest.get_visible)
    turn(0.2)
    assert all(b.get_allocated_height() >= 32 for b, _a in win.page.at)


def test_a_choice_not_taken_has_an_edge_in_high_contrast(window, monkeypatch):
    """gtk-apps.css, the style sheet of all GTK apps, draws it as a pale disc, and is above an app's own."""
    from gi.repository import Gdk
    window()
    apps = Gtk.CssProvider()
    apps.load_from_path(os.path.join(SHARE, "shell", "gtk-apps.css"))
    screen, settings = Gdk.Screen.get_default(), Gtk.Settings.get_default()
    import kiteui
    if not os.path.isfile(kiteui.CONTRAST_CSS):         # (not installed here: it has not looked yet)
        monkeypatch.setattr(kiteui, "CONTRAST_CSS", os.path.join(SHARE, "ui", "kite-ui-contrast.css"))
        kiteui._follow_contrast(screen)
    was = settings.get_property("gtk-theme-name")

    def edge():
        off = Gtk.OffscreenWindow()
        first = Gtk.RadioButton()
        off.add(Gtk.RadioButton.new_from_widget(first))
        off.show_all()
        turn(0.3)
        picture = off.get_pixbuf()
        off.destroy()
        data = picture.get_pixels()
        return min(sum(data[i:i + 3]) for i in range(0, len(data) - 3, picture.get_n_channels()))
    Gtk.StyleContext.add_provider_for_screen(screen, apps, Gtk.STYLE_PROVIDER_PRIORITY_USER)
    try:
        settings.set_property("gtk-theme-name", "HighContrast")
        turn(0.2)
        assert edge() < 200                     # nearly black somewhere
    finally:
        settings.set_property("gtk-theme-name", was)
        Gtk.StyleContext.remove_provider_for_screen(screen, apps)
        turn(0.1)


def test_looking_is_no_news(window):
    """What the page reads to show its state must not wake it up again, for ever."""
    record(store, background="times")
    store.write(os.path.join(store.run_dir(), "chat1.window"), "away")
    win = window()
    win.show_app("chat1")
    turn(0.6)
    count, real = [], win.page.refresh
    win.page.refresh = lambda: (count.append(1), real())
    win.page.refresh()
    turn(1.5)
    assert len(count) <= 2


def test_a_long_name_and_address_do_not_widen_the_window(window):
    record(store, name="W" * 60, url="https://chat.example.org/" + "long/" * 300)
    win = window()
    assert win.get_preferred_width()[0] <= 360
    win.show_app("chat1")
    win.page.set(background="times")
    turn(0.3)
    assert win.get_preferred_width()[0] <= 360 and win.get_preferred_height()[0] <= 400
    win.show_add("chat.example.org/" + "x" * 500)
    turn(0.1)
    win.page.fill(type("Found", (), {"url": store.load("chat1")["url"], "name": "W" * 60, "colour": "",
                                    "start": "https://chat.example.org/" + "y" * 900})(), [])
    turn(0.1)
    assert win.get_preferred_width()[0] <= 360


def test_removing_asks_and_leaves_nothing(window):
    record(store)
    win = window()
    win.show_app("chat1")
    win.page.remove_app()
    assert win.answers == ["Remove “Chat”?"]
    assert turn(15, lambda: store.ids() == [] and win.shown[0] == "list")
    assert not os.path.exists(store.launcher_path("chat1")) and not os.path.exists(store.data_dir("chat1"))


def test_removed_somewhere_else_the_page_goes(window):
    record(store)
    win = window()
    win.show_app("chat1")
    store.remove("chat1")
    assert turn(5, lambda: win.shown[0] == "list")


def test_without_a_browser_it_says_so(window, monkeypatch):
    monkeypatch.setenv("KITE_WEBAPPS_BROWSER", "/nonexistent")
    record(store)
    win = window()
    assert "Brave browser, which is not installed" in shown(win)
    win.show_app("chat1")
    assert not win.page.open.get_sensitive()


def test_a_picture_of_ones_own(window, tmp_path):
    from webapps_site import png
    record(store)
    win = window()
    win.show_app("chat1")
    page = win.page
    (tmp_path / "my <b>picture.png").write_bytes(png(300, 200))
    (tmp_path / "words.png").write_text("not a picture")
    page.icons.take_file(str(tmp_path / "words.png"))
    assert turn(15, page.icons.error.get_visible) and "words.png" in page.icons.error.get_text()
    page.icons.take_file(str(tmp_path / "my <b>picture.png"))
    assert turn(15, lambda: store.load("chat1")["icon_kind"] == "own")
    assert os.path.isfile(store.icon_of(store.load("chat1"))) and page.icons.chosen == "own"


if __name__ == "__main__":
    sys.exit(pytest.main([__file__]))
