"""Windows that are open and on no screen (kite-away), and windows nobody sees."""
import json
import os
import socket
import struct
import time

import numpy as np

import puppet as P
from film import H, S, W, bounds, differs, share

RED, GREEN, BLUE = (200, 40, 40), (40, 160, 60), (50, 80, 200)


def anything(ask, r, w):
    """One request to kite-away about W, or a window as W expected. Refused is an answer too."""
    method, data = r.choice([("put", dict(view_id=w.id)), ("put", dict(view_id=w.id)), ("bring", dict(view_id=w.id)), ("bring", dict(view_id=w.id)),
                             ("keep", dict(app_id=w.name, on=r.random() < 0.6)), ("close", dict(view_id=w.id)), ("list", {}),
                             ("expect", dict(app_id=w.name, seconds=r.choice([0, 1, 20])))])
    try:
        ask("kite-away/" + method, **data)
        if r.random() < 0.3:
            ask(r.choice(["window-rules/close-view", "window-rules/focus-view"]), id=w.id)
    except RuntimeError:
        pass


class Heard:
    """What a watcher is told."""

    def __init__(self, path, method):
        self.s = socket.socket(socket.AF_UNIX)
        self.s.settimeout(5)
        self.s.connect(path)
        m = json.dumps({"method": method, "data": {}}).encode()
        self.s.sendall(struct.pack("=I", len(m)) + m)
        self.next()

    def _read(self, n):
        b = b""
        while len(b) < n:
            b += self.s.recv(n - len(b))
        return b

    def next(self):
        return json.loads(self._read(struct.unpack("=I", self._read(4))[0]))

    def all(self):
        out = []
        self.s.settimeout(0.2)
        try:
            while True:
                out.append(self.next())
        except TimeoutError:
            return out


def taskbar(c):
    """The windows a taskbar is told of now, by title."""
    names = {}
    manager = c.bind(c.foreign.ZwlrForeignToplevelManagerV1, 3)

    def here(_m, handle):
        handle.dispatcher["title"] = lambda h, title: names.__setitem__(h, title)
        handle.dispatcher["closed"] = lambda h: names.pop(h, None)
    manager.dispatcher["toplevel"] = here
    c.taskbar = manager             # (or it goes with this function, and hears nothing more)
    c.sync()
    c.sync()
    return names


def away(s):
    """Expected, put away, kept, brought back: never seen, in no list, and nobody else's focus changes."""
    ask = s.ipc.ask
    seen = taskbar(s.c)
    heard = Heard(s.path, "kite-away/watch")

    def listed():
        s.c.sync()
        return sorted(seen.values())

    def has():
        info = ask("window-rules/get-focused-view")["info"]
        return info and info["title"]

    def gone():
        return sorted(v["title"] for v in ask("kite-away/list")["away"])

    def bring(w):
        ask("kite-away/bring", view_id=w.id)

    red = s.window("red", RED, (100, 80, 480, 320))
    s.ok("the taskbar knows the window", listed() == ["red"], str(listed()))

    # Expected: not one frame of it, and nobody hears of it
    ask("kite-away/expect", app_id="chat", seconds=20)
    f = s.film("expected")
    f.step(2)
    chat = P.Window(s.c, "chat", BLUE)
    s.windows["chat"] = chat
    for _ in range(30):
        f.step()
        chat.answer()
    chat.id = s.view("chat")["id"]
    s.ok("an expected window is never seen", max(share(p, BLUE) for p in f.frames) == 0)
    s.ok("nothing at all is painted for it", not any(f.painted[1:]), str(f.painted))
    s.ok("it is away", gone() == ["chat"], str(gone()))
    s.ok("and list-views says so", s.view("chat")["away"] and s.view("chat")["mapped"] and not s.view("red")["away"])
    s.ok("the taskbar hears nothing of it", listed() == ["red"], str(listed()))
    s.ok("the keyboard stays where it was", has() == "red" and s.c.focus == "red", f"{has()} {s.c.focus}")
    told = heard.all()
    s.ok("who watches is told", told and told[-1]["event"] == "kite-away/changed" and [v["app_id"] for v in told[-1]["away"]] == ["chat"], str(told))
    chat.rgb = GREEN
    chat.draw(P.app(480, 320, GREEN))
    s.ok("what it draws is not seen either", share(s.picture(), GREEN) == 0)
    s.window("chat2", BLUE, app_id="chat")
    s.ok("only one window is expected", gone() == ["chat"] and has() == "chat2")
    s.windows.pop("chat2").gone()
    s.settle()

    # Task view, Alt+Tab, the taskbar's pop-up
    ask("kite-overview/open")
    s.settle()
    s.ok("Task view does not show it", [w["id"] for w in ask("kite-overview/state")["windows"]] == [red.id])
    ask("kite-overview/close")
    s.settle()
    ask("kite-switcher/next")
    s.settle()
    s.ok("nor does Alt+Tab", share(s.picture(), GREEN) == 0)
    ask("kite-switcher/commit")
    s.settle()
    s.ok("the keyboard is where it was", has() == "red", str(has()))

    # Back: in the middle, with the keyboard, what it draws now
    f = s.film("back")
    f.step(2)
    bring(chat)
    s.wait(lambda: False, 0.3)
    f.until_still(between=chat.answer)
    box = bounds(f.frames[-1], GREEN)
    s.ok("brought back it is there, in the middle", box and abs((box[0] + box[2]) / 2 - W / 2) < 3, str(box))
    s.ok("with the keyboard", has() == "chat" and s.c.focus == "chat")
    s.ok("and in the taskbar", listed() == ["chat", "red"], str(listed()))
    s.ok("and not away", not gone())

    # Put away with a question open, brought back: the same place
    ask("window-rules/configure-view", id=chat.id, geometry=dict(x=300, y=200, width=500, height=300))
    s.settle()
    sure = s.window("sure?", (90, 90, 30), parent=chat, size=(200, 120))
    before = {t: s.view(t)["geometry"] for t in ("chat", "sure?")}
    ask("kite-away/put", view_id=sure.id)
    s.settle()
    s.ok("put away with its question", gone() == ["chat"] and listed() == ["red"], f"{gone()} {listed()}")
    s.ok("nothing is left on the screen", share(s.picture(), GREEN) == 0 and share(s.picture(), (90, 90, 30)) == 0)
    s.ok("the window used before has the keyboard", has() == "red" and s.c.focus == "red", f"{has()} {s.c.focus}")
    second = s.window("another?", (90, 30, 90), parent=chat, size=(200, 120))
    s.ok("a question that comes meanwhile is away too, and quiet",
         share(s.picture(), (90, 30, 90)) == 0 and has() == "red" and gone() == ["chat"] and listed() == ["red"], f"{has()} {listed()}")
    second.gone()
    s.windows.pop("another?")
    bring(chat)
    s.settle()
    after = {t: s.view(t)["geometry"] for t in before}
    s.ok("back where they were", before == after, f"{before} {after}")
    s.ok("the question has the keyboard", has() == "sure?", str(has()))
    s.windows.pop("sure?").gone()
    s.settle()

    # Closed by anybody: put away; by itself, or really: closed
    ask("kite-away/keep", app_id="chat", on=True)
    s.ok("it is kept", ask("kite-away/list")["keep"] == ["chat"])
    f = s.film("closes")
    f.step(1)
    ask("window-rules/close-view", id=chat.id)
    f.until_still()
    saw = [differs(p, f.frames[-1])[0] for p in f.frames]
    fades = [v for v in saw if v > 2]
    s.ok("it closes as windows do, by and by", 4 <= len(fades) <= 14 and all(b <= a for a, b in zip(saw, saw[1:])), str(saw))
    f.sheet()
    s.ok("closed it is put away, and does not hear of it", gone() == ["chat"] and not chat.closed and has() == "red")
    ask("window-rules/close-view", id=chat.id)
    s.settle()
    s.ok("closed once more: nothing", gone() == ["chat"] and not chat.closed)
    s.ok("minimising it does nothing one could see", ask("wm-actions/set-minimized", view_id=chat.id, state=True) and share(s.picture(), GREEN) == 0)
    bring(chat)
    s.settle()
    s.ok("brought back it is not minimised", not s.view("chat")["minimized"] and has() == "chat")
    red.top.set_title("red!")
    ask("window-rules/close-view", id=red.id)
    s.settle()
    s.ok("another window hears it", red.closed)
    question = s.window("sure?", (90, 90, 30), parent=chat, size=(200, 120), app_id="chat")
    ask("window-rules/close-view", id=question.id)
    s.c.sync()
    s.ok("its question is closed as ever", question.closed and not gone())
    s.windows.pop("sure?").gone()
    ask("kite-away/close", view_id=chat.id)
    s.c.sync()
    s.ok("really closed: it hears it", chat.closed)
    ask("kite-away/keep", app_id="chat", on=False)

    # Who asks for the focus
    ask("kite-away/put", view_id=chat.id)
    s.settle()
    ask("window-rules/focus-view", id=chat.id)
    s.settle()
    s.ok("a request with its first frames does not bring it", gone() == ["chat"] and has() == "red!")
    time.sleep(3)
    ask("window-rules/focus-view", id=chat.id)
    s.settle()
    s.ok("one later does", not gone() and has() == "chat")

    # A menu open over it; full screen; maximised; another desktop
    menu = P.Popup(chat, (50, 50, 200, 200), rgb=(30, 90, 90))
    s.settle()
    s.ok("(a menu is there)", share(s.picture(), (30, 90, 90)) > 0.01)
    f = s.film("menu")
    f.step()
    ask("kite-away/put", view_id=chat.id)
    f.until_still(between=chat.answer)
    s.ok("its menu goes with it", menu.closed and max(share(p, (30, 90, 90)) for p in f.frames[2:]) == 0)
    menu.gone()
    bring(chat)
    s.settle()
    for what, call in (("fullscreen", dict(state=True)), ("maximised", None)):
        if call:
            ask("wm-actions/set-fullscreen", view_id=chat.id, **call)
        else:
            ask("wm-actions/set-fullscreen", view_id=chat.id, state=False)
            chat.top.set_maximized()
            chat.surface.commit()
        s.settle()
        before = s.view("chat")["geometry"], s.view("chat")["fullscreen"], s.view("chat")["tiled-edges"]
        ask("kite-away/put", view_id=chat.id)
        s.settle()
        bring(chat)
        s.settle()
        after = s.view("chat")["geometry"], s.view("chat")["fullscreen"], s.view("chat")["tiled-edges"]
        s.ok(f"{what} it comes back as it was", before == after, f"{before} {after}")
    chat.top.unset_maximized()
    chat.surface.commit()
    s.settle()
    ask("kite-overview/desktops", names=["One", "Two"])
    before = s.view("chat")["geometry"]
    ask("kite-away/put", view_id=chat.id)
    s.settle()
    s.desktop(1)
    s.settle()
    bring(chat)
    s.settle()
    s.ok("it comes to the desktop in use, to its place there",
         ask("window-rules/list-outputs")[0]["workspace"]["x"] == 1 and s.view("chat")["geometry"] == before, f"{before} {s.view('chat')['geometry']}")
    ask("kite-away/put", view_id=chat.id)
    s.settle()
    s.desktop(0)
    s.settle()
    ask("kite-overview/desktops", names=["One"])
    s.settle()
    bring(chat)
    s.settle()
    s.ok("also when a desktop has gone meanwhile", s.view("chat")["geometry"] == before)

    # Gone, and shown again, while it is away
    ask("kite-away/put", view_id=chat.id)
    s.settle()
    chat.surface.attach(None, 0, 0)
    chat.surface.commit()
    s.c.sync()
    s.settle()
    s.ok("a window that hides is not away any more", not gone())
    heard.all()
    chat.serial, chat.drawn = None, (0, 0)
    chat.surface.commit()
    s.wait(lambda: "chat" in listed())
    s.ok("shown again it is a window like any other", listed() == ["chat", "red!"] and not gone(), f"{listed()} {gone()}")
    ask("kite-away/put", view_id=chat.id)
    s.settle()
    s.windows.pop("chat").gone()
    s.settle()
    s.ok("a window that ends while it is away", not gone() and has() == "red!" and heard.all()[-1]["away"] == [])
    for bad in (dict(), dict(view_id=-1), dict(view_id="x"), dict(view_id=999999)):
        for method in ("put", "bring", "close"):
            try:
                ask("kite-away/" + method, **bad)
                s.ok(f"{method} {bad} is refused", False)
            except RuntimeError:
                pass


def away_screens(s):
    """A screen that goes, comes, or is locked has nothing to do with a window that is away."""
    ask = s.ipc.ask
    chat = s.window("chat", BLUE, (300, 200, 500, 300))
    s.window("red", RED, (60, 60, 300, 200))
    before = s.view("chat")["geometry"]
    ask("kite-away/put", view_id=chat.id)
    s.settle()
    s.c.lock()
    s.c.lock_page.draw(P.plain(W, H, GREEN))
    s.wait(lambda: s.c.locked)
    s.ok("(locked)", share(s.picture(), GREEN) > 0.95)
    s.c.unlock()
    s.settle()
    s.ok("still away after the lock screen", [v["id"] for v in ask("kite-away/list")["away"]] == [chat.id] and share(s.picture(), BLUE) == 0)
    ask("kite-away/bring", view_id=chat.id)
    s.settle()
    s.ok("and back", s.view("chat")["geometry"] == before)

    # Its screen goes while it is away; the only one goes; it is turned
    there = ask("wayfire/create-headless-output", width=640, height=480)["output"]
    ask("window-rules/configure-view", id=chat.id, output_id=there["id"])
    s.settle()
    ask("kite-away/put", view_id=chat.id)
    s.settle()
    ask("wayfire/destroy-headless-output", output=there["name"])
    s.settle()
    s.ok("still away when its screen has gone", [v["id"] for v in ask("kite-away/list")["away"]] == [chat.id] and s.view("chat")["output-id"] == -1,
         f"{ask('kite-away/list')} {s.view('chat')}")
    out = ask("window-rules/list-outputs")[0]
    ask("wayfire/set-config-options", **{f"output:{out['name']}/transform": "90"})
    s.settle()
    ask("kite-away/bring", view_id=chat.id)
    s.settle()
    g, wa = s.view("chat")["geometry"], ask("window-rules/list-outputs")[0]["workarea"]
    s.ok("on the turned screen it is inside the work area", g["x"] >= 0 and g["y"] >= 0 and g["x"] + g["width"] <= wa["width"] and
         g["y"] + g["height"] <= wa["height"], f"{g} {wa}")
    ask("wayfire/set-config-options", **{f"output:{out['name']}/transform": "normal"})
    s.settle()

    # The plug-in goes: nothing stays behind
    ask("kite-away/put", view_id=chat.id)
    s.settle()
    plugins = ask("wayfire/get-config-option", option="core/plugins")["value"]
    ask("wayfire/set-config-options", **{"core/plugins": plugins.replace(" kite-away", "")})
    s.wait(lambda: s.view("chat")["output-id"] != -1)
    s.ok("without the plug-in it is there again", s.view("chat")["output-id"] == out["id"] and "kite-away/list" not in ask("list-methods")["methods"])
    ask("wayfire/set-config-options", **{"core/plugins": plugins})
    s.wait(lambda: "kite-away/list" in ask("list-methods")["methods"])


def away_crowd(s):
    """Two hundred windows, some with questions and menus: opened, expected, put away, kept, brought, closed and ended in no order at all."""
    import random
    ask = s.ipc.ask
    seed = int(os.environ.get("AWAY_SEED", int(time.time()) % 10000))
    print(f"away_crowd: AWAY_SEED={seed}", flush=True)
    r = random.Random(seed)

    def soft(method, **data):
        try:
            return ask(method, **data)
        except RuntimeError:
            return None
    f = s.film("-")
    opened, menus = 0, []
    while opened < 200 or s.windows:
        names = list(s.windows)
        w = s.windows[r.choice(names)] if names else None
        if opened < 200 and (not w or len(names) < 9 and r.random() < 0.4):
            opened += 1
            name = f"a{opened % 12}"
            if name in s.windows:
                continue
            if r.random() < 0.4:
                ask("kite-away/expect", app_id=name, seconds=5)
            parent = w if w and r.random() < 0.3 else None
            n = P.Window(s.c, name, (r.randrange(256), 90, 90), size=(r.randrange(60, 700), r.randrange(60, 500)), parent=parent)
            n.over, n.id = parent, (s.view(name) or {}).get("id", 0)
            s.windows[name] = n
        elif r.random() < 0.15 or opened >= 200:
            for m in [m for m in menus if m.over is w]:
                menus.remove(m)
                m.gone()
            s.windows.pop(w.name).gone()
        elif r.random() < 0.12:
            m = P.Popup(w, (r.randrange(50), 50, 100, 100), grab=False)
            m.over = w
            menus.append(m)
        elif r.random() < 0.1:
            soft("wm-actions/set-minimized", view_id=w.id, state=r.random() < 0.6)
        elif r.random() < 0.05:
            ask("kite-overview/" + r.choice(["open", "close"]))
        else:
            anything(ask, r, w)
        f.step(r.randrange(3), keep=False)
        if r.random() < 0.8:
            s.answer()
        for m in [m for m in menus if m.closed]:
            menus.remove(m)
            m.gone()
    ask("kite-overview/close")
    for i in range(12):
        ask("kite-away/keep", app_id=f"a{i}", on=False)
    s.settle()
    s.ok("nothing is left of it", ask("kite-away/list") == {"away": [], "keep": []})
    s.window("after", GREEN, (100, 100, 480, 320))
    s.ok("a window opens as ever", share(s.picture(), GREEN) > 0.05)


def seen_again(s):
    """Nobody sees it: it is told. Seen again it is shown when it has drawn anew, and not what it had before."""
    ask = s.ipc.ask

    def hide(w, on):
        ask("wm-actions/set-minimized", view_id=w.id, state=on)

    def told(w, yes, seconds=2.0):
        return s.wait(lambda: w.suspended == yes, seconds)

    def comes_back(what, back, answer, old, new, most=None):
        """Frames in real time after BACK, ANSWER after the second."""
        f = s.film("again")
        back()
        for i in range(40):
            f.step()
            time.sleep(0.016)
            s.c.sync()
            if i == 1 and answer:
                answer()
        saw = [i for i, p in enumerate(f.frames) if share(p, old) > 0.0005]
        now = [i for i, p in enumerate(f.frames) if share(p, new) > 0.0005]
        if old != new:
            s.ok(f"{what}: what it had is never seen", not saw, str(saw))
        s.ok(f"{what}: it is there", now and now[0] > (1 if answer else 0) and share(f.frames[-1], new) > 0.1, str(now[:3]))
        if most:
            s.ok(f"{what}: soon enough", now and now[0] <= most, str(now[:3]))

    red = s.window("red", RED, (100, 80, 480, 320))
    sure = s.window("sure?", (90, 90, 30), parent=red, size=(200, 120))
    s.ok("one that is seen is told nothing", not red.suspended and not sure.suspended)
    hide(red, True)
    s.ok("minimised, not at once", not told(red, True, 0.5))
    s.ok("but then, and its question", told(red, True) and told(sure, True, 0.1))
    s.windows.pop("sure?").gone()

    def draw(rgb):
        red.answer()
        red.draw(P.app(480, 320, rgb))
        red.draw(P.app(480, 320, rgb))
        time.sleep(0.012)
        red.draw(P.app(480, 320, rgb))
    comes_back("minimised", lambda: hide(red, False), lambda: draw(GREEN), RED, GREEN)
    s.ok("and it has been told", not red.suspended)
    hide(red, True)
    s.wait(lambda: False, 0.3)
    hide(red, False)
    s.ok("back at once it never hears of it", not told(red, True, 1.5))
    hide(red, True)
    told(red, True)
    comes_back("one that does not answer", lambda: hide(red, False), None, GREEN, GREEN, 30)
    red.answer()

    ask("kite-away/put", view_id=red.id)
    s.ok("away: it is told", told(red, True))
    comes_back("away", lambda: ask("kite-away/bring", view_id=red.id), lambda: draw(BLUE), GREEN, BLUE)
    ask("wayfire/set-config-options", **{"kite-animate/enabled": False})
    try:
        hide(red, True)
        told(red, True)
        comes_back("without movements", lambda: hide(red, False), lambda: draw(RED), BLUE, RED)
    finally:
        ask("wayfire/set-config-options", **{"kite-animate/enabled": True})
    hide(red, True)
    told(red, True)
    hide(red, False)
    s.windows.pop("red").gone()
    s.settle()
    s.ok("one that ends as it comes back", not ask("kite-away/list")["away"])


def picked(s):
    """A minimised window chosen in Task view or with Alt+Tab: once there, it does not fade again."""
    ask = s.ipc.ask
    red = s.window("red", RED, (300, 120, 600, 420))
    s.window("green", GREEN, (60, 60, 300, 200))
    for way in ("Task view", "Alt+Tab"):
        ask("wm-actions/set-minimized", view_id=red.id, state=True)
        s.ok("(told)", s.wait(lambda: red.suspended, 2))
        if way == "Task view":
            ask("kite-overview/open")
            s.settle()
            at = next(w for w in ask("kite-overview/state")["windows"] if w["id"] == red.id)
            ask("stipc/move_cursor", x=at["x"] + at["width"] / 2, y=at["y"] + at["height"] / 2)
            s.settle()
            ask("stipc/feed_button", combo="BTN_LEFT", mode="full")
            s.park()
        else:
            ask("kite-switcher/next")
            s.settle()
            ask("kite-switcher/commit")
        f = s.film("picked-" + way[0])
        for _ in range(45):
            f.step()
            time.sleep(0.014)
            red.answer()
        off = [int(np.abs(p[int(330 * S), int(700 * S)].astype(int) - RED).max()) for p in f.frames]
        there = next((i for i, d in enumerate(off) if d <= 12), None)
        s.ok(f"{way}: it comes", there is not None and off[-1] <= 3, str(off))
        s.ok(f"{way}: and stays", there is not None and max(off[there:]) <= 12, str(off))
        f.sheet(every=2)


SCENES = [away, away_screens, seen_again, picked, away_crowd]
