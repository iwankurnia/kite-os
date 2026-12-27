"""Web apps on the rest of the desktop: the taskbar, Start, Task Manager, the
notifications of an open window, and what a click on a message does."""
import importlib.machinery
import importlib.util
import os
import shutil

import pytest

pytest.importorskip("gi")
from webapps_common import KITE, home, record  # noqa: E402
from kiteshell import notify, startcommands, startdata, taskbar, webapps  # noqa: E402
from kitewebapps import store  # noqa: E402

ID = "kite-webapp-chat1"


def test_two_apps_of_one_site_have_two_buttons_whatever_page_they_began_with(tmp_path, monkeypatch):
    home(tmp_path, monkeypatch)
    one = store.new_profile("Work")
    apps = [record(store, url="https://a.org/"), record(store, "chat2", url="https://a.org/", profile=one["id"])]
    index = taskbar.build_index([("brave-browser.desktop", None, "/usr/bin/brave-browser-stable %U")] + [
        (store.PREFIX + a["id"] + ".desktop", store.window_class(a), "/usr/lib/kite/webapps/kite-webapp open %s %%u" % a["id"]) for a in apps])
    assert taskbar.match_app(["brave-a.org__-Default"], index) == ID + ".desktop"
    assert taskbar.match_app(["brave-a.org__room_7-kite-" + one["id"]], index) == "kite-webapp-chat2.desktop"
    assert taskbar.match_app(["brave-a.org__-Profile_9"], index) is None
    assert taskbar.match_app(["brave-browser"], index) == "brave-browser.desktop"


def test_starts_pins_of_a_removed_app_go_and_others_stay():
    cfg = {"order": [], "folders": {}, "known": [], "recent": [], "pinned": [ID + ".desktop", "phone.x.desktop", "a.desktop"], "pins_made": True}
    apps = [{"id": "a.desktop", "name": "A", "categories": [], "phone": "", "exec": "a"}]
    assert startdata.sync_config(cfg, apps)["pinned"] == ["phone.x.desktop", "a.desktop"]


def test_ending_one_from_start_is_closing_its_windows(tmp_path, monkeypatch):
    """Its browser has other windows, the person's own among them."""
    home(tmp_path, monkeypatch)
    record(store)
    app = {"id": ID + ".desktop", "name": "Chat", "command": "/usr/lib/kite/webapps/kite-webapp open chat1 %u", "wmclass": "x"}
    windows = [(30, "brave-browser"), (30, "brave-chat.example.org__-Default"), (30, "brave-chat.example.org__room-Default")]
    assert startcommands.running(app, {}, windows, own=999) == ([30], 2) and startcommands.running(app, {}, windows[:1], own=999) == ([], 0)
    assert startcommands.short_name(app) == "Chat"
    from kiteshell import startresults
    asked = []
    monkeypatch.setattr(startresults.GLib, "spawn_async", lambda argv: asked.append(argv) or (1,))
    results = type("R", (), {"app": app})()
    assert startresults.Results.close_web_app(results) and asked == [[store.PROGRAM, "stop", "chat1"]]


# ---- Task Manager
@pytest.fixture(scope="module")
def tasks():
    path = os.path.join(os.path.dirname(os.path.dirname(KITE)), "bin", "kite-tasks")
    loader = importlib.machinery.SourceFileLoader("kite_tasks_webapps", path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


def test_task_manager_calls_a_profile_by_its_name(tasks, tmp_path, monkeypatch):
    home(tmp_path, monkeypatch)
    monkeypatch.setattr(tasks, "SHELL_LIB", os.path.join(KITE, "shell"))
    one, two = store.new_profile("Work"), store.new_profile("Family")
    record(store, name="Chat at work", profile=one["id"])
    record(store, "mail1", name="Mail", profile=two["id"])
    record(store, "news1", name="News", profile=two["id"], url="https://news.example.org/")
    record(store, "home1", name="Home", url="https://home.example.org/")
    folder = os.path.dirname(store.launcher_path("chat1"))
    with open(os.path.join(folder, "brave-browser.desktop"), "w") as f:
        f.write("[Desktop Entry]\nType=Application\nName=Brave\nExec=/usr/bin/brave-browser-stable\n")
    index = tasks.AppIndex([folder])

    class P:
        def __init__(self, pid, ppid, *argv):
            self.pid, self.ppid, self.exe, self.argv, self.uid = pid, ppid, "/opt/brave.com/brave/brave", list(argv), 1000
            self.comm, self.start, self.state, self.cgroup = "brave", pid, "S", ""
    brave = "/opt/brave.com/brave/brave"
    procs = {p.pid: p for p in (
        P(50, 1, brave + " --user-data-dir=" + store.profile_dir(one["id"]) + " --app=x"), P(51, 50, brave + " --type=renderer"),
        P(60, 1, brave, "--user-data-dir=" + store.profile_dir(two["id"])), P(70, 1, brave))}
    groups = {g["key"]: g for g in tasks.group_processes(procs, 1000, index, window_pids={70}, window_apps={70: "brave-home.example.org__-Default"})}
    assert groups["50:50"]["name"] == "Chat at work" and groups["50:50"]["pids"] == [50, 51]
    assert groups["60:60"]["name"] == "Web apps: Family"
    assert groups["70:70"]["name"] == "Brave"                           # not one of the apps that happen to be open in it


def test_task_manager_says_that_a_person_ended_it(tasks, tmp_path, monkeypatch):
    home(tmp_path, monkeypatch)
    p = type("P", (), {"pid": 77, "argv": ["/opt/brave.com/brave/brave"], "exe": "/opt/brave.com/brave/brave", "comm": "brave"})
    tasks.ended_by_hand(p)                                              # no web apps: nothing is written
    os.makedirs(store.run_dir())
    tasks.ended_by_hand(p)
    tasks.ended_by_hand(type("Q", (p,), {"pid": 78, "argv": ["/opt/brave.com/brave/brave --type=renderer"]}))
    assert os.listdir(store.run_dir()) == ["77.ended"]
    world = webapps.Real.__new__(webapps.Real)
    assert world.by_hand(77) and not world.by_hand(77) and not world.by_hand(78)


def test_a_window_that_is_away_counts_nowhere(tasks):
    from kiteshell import memorder, wf
    seen = {"id": 1, "role": "toplevel", "mapped": True, "pid": 5, "app-id": "a", "output-id": 1, "geometry": {"x": 0, "y": 0, "width": 9, "height": 9}}
    away = dict(seen, id=2, pid=6, away=True, **{"output-id": -1, "app-id": "b", "tiled-edges": 15})
    assert [v["id"] for v in wf.order_views([away, seen])] == [1] and tasks.app_windows([away, seen]) == {5: "a"}
    assert memorder.in_sight([away, seen], [{"id": 1, "geometry": {"width": 100}}]) == {1}
    import sys
    sys.path.insert(0, os.path.join(KITE, "apps"))
    from kiteapps import shots
    assert len(shots.window_rects([away, seen])) == 1


# ---- notifications
def note(**more):
    return notify.Note(**dict({"app": "Brave", "summary": "Ann", "body": "chat.example.org\nhello", "desktop_entry": "brave-browser",
                               "icon": "file:///tmp/logo.png", "actions": ["default", "Activate", "settings", "Settings", "inline-reply", "Reply"]}, **more))


def test_a_windows_message_is_the_apps_own():
    n = note()
    notify.as_web_app(n, {"id": "chat1", "name": "Chat", "url": "https://chat.example.org/x", "notifications": True})
    assert (n.app, n.desktop_entry, n.icon, n.body) == ("Chat", ID, "", "hello")
    assert n.actions == ["default", "Activate", "inline-reply", "Reply"] and n.reply is not None
    n = note(body="elsewhere.example\nhello")                           # another site's is told
    notify.as_web_app(n, {"id": "chat1", "name": "Chat", "url": "https://chat.example.org/x", "notifications": True})
    assert n.body == "elsewhere.example\nhello"


def test_a_messages_address_is_kept_with_it():
    n = note(address="https://chat.example.org/room/7")
    rec = notify.from_saved(notify.saved_form(n.record() | {"id": 5}))
    assert rec["address"] == "https://chat.example.org/room/7"
    for bad in ("file:///etc/passwd", "javascript:alert(1)", "https://a b", "", "https://x\nExec=y", "x" * 9000):
        assert note(address=bad).address == ""
    assert notify.from_saved({"id": 5, "address": "file:///x"})["address"] == "" and notify.from_saved({"id": 5})["address"] == ""


def test_a_click_opens_the_app_at_the_address():
    asked = []

    class Info:
        launch = launch_uris = lambda _self, what, _context: asked.append(what)
    notify.launch(Info(), "https://chat.example.org/room/7", None)
    notify.launch(Info(), "", None)
    assert asked == [["https://chat.example.org/room/7"], []]


def test_a_click_shows_the_window_from_the_card_and_from_the_list(tmp_path):
    """Its browser is told as well: a page that is away shows nothing by itself."""
    if not shutil.which("dbus-run-session"):
        pytest.skip("no private bus")
    from test_notify_reply import CHAT, run
    out = run("""
from kiteshell import webapps
shown = []
webapps.clicked = shown.append
notify.finished = lambda rec: False
send("chat", %r); n = ids["chat"]; told()
server.store.past_record(n)["desktop_entry"] = "kite-webapp-chat1"
server.invoke_past(n, "mute"); server.invoke_past(n, "default"); spin(); out["list"] = list(shown), told()
note = notify.Note(app="Chat", actions=("default", "Open"), desktop_entry="kite-webapp-chat2")
server.store.add(note, 0)
server.invoke(note.id, "default"); out["card"] = shown[1:]
""" % (CHAT,), tmp_path)
    assert out["list"][0] == ["chat1"] and out["card"] == ["chat2"]
    assert [t for t in out["list"][1] if t[0] == "ActionInvoked"] == [["ActionInvoked", 1, "mute"], ["ActionInvoked", 1, "default"]]


def test_what_a_browsers_messages_are_shown_as(tmp_path):
    """An app's when it is likely; kept back only when it is sure."""
    if not shutil.which("dbus-run-session"):
        pytest.skip("no private bus")
    from test_notify_reply import run
    out = run("""
from kiteshell import webapps
webapps.is_any = lambda: True
filtered = []
webapps.heard = lambda app, words: filtered.append(words[1]) or {"loud": "drop"}.get(words[1], "show")
clicked = []; webapps.clicked = clicked.append; webapps.browser_clicked = lambda: clicked.append("the browser's")
def app(name, **more): return dict({"id": name.lower() + "1", "name": name, "url": "https://%%s.example.org/" %% name.lower(), "notifications": True}, **more)
chat, off, mail, never = app("Chat"), app("Off", notifications=False), app("Mail"), app("Never")
server.off = {notify.notifyprefs.app_key("Never", "kite-webapp-never1")}
whose = {}
webapps.of_message = lambda pid, address, words: whose.get(words.split()[0])
def brave(title, address, found):
    whose[title] = found
    def sent(b, r): ids[title] = b.call_finish(r).unpack()[0]
    other.call(*ask, "Notify", GLib.Variant("(susssasa{sv}i)", ("Brave", 0, "", title, address + "\\n\\nHi", ["default", "Activate"],
               {"desktop-entry": GLib.Variant("s", "brave-browser")}, -1)), None, 0, 2000, None, sent)
    spin()
brave("sure", "chat.example.org", (chat, True, "Chat"))
brave("likely", "chat.example.org", (chat, False, "Chat"))
brave("tab", "news.example.org", None)
brave("silent", "off.example.org", (off, True, "Off"))
brave("silent-in-doubt", "off.example.org", (off, False, "Off"))
brave("settings", "never.example.org", (never, True, "Never"))
brave("settings-in-doubt", "never.example.org", (never, False, "Never"))
brave("one-of-two", "mail.example.org", (mail, False, "mail.example.org"))
brave("one-of-two-silent", "never.example.org", (never, False, "never.example.org"))
brave("loud", "chat.example.org", (chat, True, "Chat"))
out["list"] = [(r["app"], r["summary"], r["body"], r["desktop_entry"]) for r in server.history()][::-1]
out["filtered"] = filtered
notify.finished = lambda rec: False
for title in ("tab", "likely", "one-of-two", "silent-in-doubt"): server.invoke_past(ids[title], "default")
out["clicked"] = clicked
""" % (), tmp_path)
    chat = "kite-webapp-chat1"
    assert out["list"] == [["Chat", "sure", "Hi", chat], ["Chat", "likely", "Hi", chat], ["Brave", "tab", "news.example.org\n\nHi", "brave-browser"],
                           ["Brave", "silent-in-doubt", "off.example.org\n\nHi", "brave-browser"],
                           ["Brave", "settings-in-doubt", "never.example.org\n\nHi", "brave-browser"],
                           ["mail.example.org", "one-of-two", "Hi", "kite-webapp-mail1"],
                           ["never.example.org", "one-of-two-silent", "Hi", "kite-webapp-never1"]]
    assert out["filtered"] == ["sure", "silent", "settings", "loud"]                    # nothing is quietened or dropped in doubt
    assert out["clicked"] == ["the browser's", "chat1", "mail1", "the browser's"]
