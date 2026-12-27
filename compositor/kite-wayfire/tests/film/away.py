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
        if r.random() < 0.5:                    # and its program does something with it, away or not
            r.choice([lambda: w.top.set_fullscreen(None), w.top.unset_fullscreen, w.top.unset_fullscreen, w.top.set_maximized,
                      w.top.unset_maximized, w.top.set_minimized, lambda: w.top.set_parent(None)])()
            w.surface.commit()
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
    if hasattr(c, "taskbar"):
        c.sync()
        return c.taskbar[1]
    names = {}
    manager = c.bind(c.foreign.ZwlrForeignToplevelManagerV1, 3)

    def here(_m, handle):
        handle.dispatcher["title"] = lambda h, title: names.__setitem__(h, title)
        handle.dispatcher["closed"] = lambda h: names.pop(h, None)
    manager.dispatcher["toplevel"] = here
    c.taskbar = manager, names      # (or it goes with this function, and the connection breaks)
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

    def attention():
        """As Brave does for alert(): a token that nobody's click has made."""
        s.c.activation.activate(s.c.token(chat.surface), chat.surface)
        s.settle()
        return ask("kite-away/list")["away"][0]["asks"]
    heard.all()
    s.ok("it asks for somebody at once, and who watches is told", attention() and gone() == ["chat"] and has() == "red!" and heard.all()[-1]["away"][0]["asks"])
    ask("kite-away/bring", view_id=chat.id)
    s.settle()
    ask("kite-away/put", view_id=chat.id)
    s.settle()
    s.ok("somebody has looked: it asks no more", not ask("kite-away/list")["away"][0]["asks"])
    time.sleep(3.2)
    ask("window-rules/focus-view", id=chat.id)
    s.settle()
    s.ok("nor does one that comes later: it asks", gone() == ["chat"] and has() == "red!" and ask("kite-away/list")["away"][0]["asks"])
    ask("kite-away/bring", view_id=chat.id)
    s.settle()

    # A menu open over it closes; a bubble goes with it, and may come while it is away
    CYAN, PINK = (30, 90, 90), (200, 60, 160)
    ask("window-rules/focus-view", id=chat.id)
    s.settle()
    menu, bubble = P.Popup(chat, (300, 150, 100, 100), rgb=CYAN, grab=True), P.Popup(chat, (100, 150, 100, 100), rgb=PINK)
    s.settle()
    s.ok("(a menu and a bubble are there)", share(s.picture(), CYAN) > 0.005 and share(s.picture(), PINK) > 0.005)
    f = s.film("menu")
    f.step()
    ask("kite-away/put", view_id=chat.id)
    f.until_still(between=chat.answer)
    s.ok("neither stays on the screen", max(share(p, c) for p in f.frames[2:] for c in (CYAN, PINK)) == 0)
    s.ok("the menu has closed, the bubble is open", menu.closed and not bubble.closed and ask("kite-away/list")["away"][0]["popup"])
    menu.gone()
    heard.all()
    bubble.gone()
    s.settle()
    told = heard.all()
    s.ok("it closes: who watches is told", told and told[-1]["away"][0]["popup"] is False, str(told))
    f = s.film("bubble")
    bubble = P.Popup(chat, (100, 150, 100, 100), rgb=PINK)
    f.step(20)
    told = heard.all()
    s.ok("one that comes while it is away is not drawn, and not closed", max(share(p, PINK) for p in f.frames) == 0 and not bubble.closed)
    s.ok("who watches is told", told and told[-1]["away"][0]["popup"], str(told))
    ask("kite-away/bring", view_id=chat.id)     # (a new list to compare with)
    s.settle()
    ask("kite-away/put", view_id=chat.id)
    s.settle()
    bubble.gone()
    s.settle()
    heard.all()
    part = P.Part(chat, 50, 50, P.plain(120, 80, PINK))
    chat.surface.commit()
    s.settle()
    told = heard.all()
    s.ok("a part of the window that one can click, as Brave's questions are", told and told[-1]["away"][0]["popup"] and share(s.picture(), PINK) == 0, str(told))
    part.gone()
    s.settle()
    told = heard.all()
    s.ok("and it goes", told and not told[-1]["away"][0]["popup"], str(told))
    part = P.Part(chat, 50, 50, P.plain(120, 80, PINK), clicks=False)
    chat.surface.commit()
    s.settle()
    s.ok("a video's part asks nothing", not ask("kite-away/list")["away"][0]["popup"])
    part.gone()
    bubble = P.Popup(chat, (100, 150, 100, 100), rgb=PINK)
    ask("window-rules/focus-view", id=red.id)
    s.settle()
    s.ok("and nobody else's window closes it", not bubble.closed)
    f = s.film("bubble-back")
    bring(chat)
    for _ in range(30):
        f.step()
        time.sleep(0.012)
        chat.answer()
    first = [next((i for i, p in enumerate(f.frames) if share(p, c, 60) > 0.002), 99) for c in (chat.rgb, PINK)]
    s.ok("back it is there, with its window and not before", share(f.frames[-1], PINK) > 0.005 and first[1] >= first[0] - 1, str(first))
    box = bounds(f.frames[-1], PINK)
    g = s.view("chat")["geometry"]
    s.ok("at its place over it", box and abs((box[0] + box[2]) / 2 - g["x"] - 100) < 3 and abs((box[1] + box[3]) / 2 - g["y"] - 150) < 3, f"{box} {g}")
    bubble.gone()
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
            n = P.Window(s.c, name, (r.randrange(256), 90, 90), size=(r.randrange(60, 700), r.randrange(60, 500)), parent=parent,
                         early=r.choice(["", "", "", "fullscreen", "maximized"]))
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
    s.ok("nothing is left of it", ask("kite-away/list") == {"away": [], "keep": [], "own": {}}, str(ask("kite-away/list")))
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


def on_a_screen_or_not(s):
    """A window that is away stays that, or is brought back whole, whatever its program or anybody else does with it."""
    ask = s.ipc.ask
    seen = taskbar(s.c)

    def state():
        s.settle()
        s.c.sync()
        return ("list" if [v["title"] for v in ask("kite-away/list")["away"]] == ["chat"] else "-", "taskbar" if "chat" in seen.values() else "-",
                "seen" if share(s.picture(), BLUE) > 0.001 else "-")
    AWAY, HERE = ("list", "-", "-"), ("-", "taskbar", "seen")

    red = s.window("red", RED, (60, 60, 300, 200))
    chat = s.window("chat", BLUE, (300, 200, 500, 300))
    place = s.view("chat")["geometry"]
    ask("kite-away/keep", app_id="chat", on=True)

    def put():
        ask("window-rules/close-view", id=chat.id)
        s.ok("(put away)", state() == AWAY, str(state()))

    def bring():
        ask("kite-away/bring", view_id=chat.id)
        s.ok("brought: whole", state() == HERE, str(state()))
    # its program: into the full screen, and out of it
    chat.top.set_fullscreen(None)
    chat.surface.commit()
    s.ok("(full screen)", state() == HERE and s.view("chat")["fullscreen"])
    put()
    chat.top.unset_fullscreen()
    chat.surface.commit()
    s.ok("it leaves the full screen while it is away: still away", state() == AWAY, str(state()))
    s.ok("and is told so", chat.drawn == (500, 300), str(chat.drawn))
    s.ok("the keyboard stays", ask("window-rules/get-focused-view")["info"]["title"] == "red")
    bring()
    s.ok("where it was before the full screen", s.view("chat")["geometry"] == place, f"{s.view('chat')['geometry']} {place}")
    chat.top.set_fullscreen(None)
    chat.surface.commit()
    s.settle()
    put()
    chat.top.unset_fullscreen()
    chat.surface.commit()
    s.windows.pop("chat")                       # as Brave: it has heard, and draws nothing while nobody sees it
    for _ in range(60):
        s.settle(1)
        s.c.sync()
        if chat.serial is not None:
            chat.xs.ack_configure(chat.serial)
            chat.surface.commit()
            chat.serial = None
        time.sleep(0.015)
    s.windows["chat"] = chat
    ask("kite-away/bring", view_id=chat.id)
    s.ok("the same when it has not drawn meanwhile", s.settle() or state() == HERE and s.view("chat")["geometry"] == place, f"{s.view('chat')['geometry']} {place}")
    put()
    chat.top.set_fullscreen(None)
    chat.surface.commit()
    s.ok("into it while it is away: still away", state() == AWAY, str(state()))
    bring()
    v = s.view("chat")
    s.ok("then it fills the screen", v["fullscreen"] and v["geometry"]["width"] == round(W), str(v["geometry"]))
    chat.top.unset_fullscreen()
    chat.surface.commit()
    s.ok("and out of it again it is where it was", state() == HERE and s.view("chat")["geometry"] == place, str(s.view("chat")["geometry"]))

    # anybody else, over IPC
    for method, data in (("wm-actions/set-fullscreen", dict(view_id=chat.id, state=True)), ("wm-actions/set-fullscreen", dict(view_id=chat.id, state=False)),
                         ("wm-actions/set-sticky", dict(view_id=chat.id, state=True)), ("wm-actions/set-sticky", dict(view_id=chat.id, state=False)),
                         ("wm-actions/set-always-on-top", dict(view_id=chat.id, state=True)), ("wm-actions/set-always-on-top", dict(view_id=chat.id, state=False)),
                         ("wm-actions/send-to-back", dict(view_id=chat.id, state=True)), ("wm-actions/set-minimized", dict(view_id=chat.id, state=True)),
                         ("wm-actions/set-minimized", dict(view_id=chat.id, state=False)), ("grid/slot_c", dict(view_id=chat.id, output_id=1)),
                         ("grid/restore", dict(view_id=chat.id, output_id=1)),
                         ("vswitch/set-workspace", {"x": 0, "y": 0, "view-id": chat.id, "output-id": 1}),
                         ("window-rules/configure-view", dict(id=chat.id, geometry=dict(x=10, y=10, width=400, height=300))),
                         ("window-rules/configure-view", dict(id=chat.id, output_id=ask("window-rules/list-outputs")[0]["id"]))):
        ask("kite-away/put", view_id=chat.id)
        s.settle()
        try:
            ask(method, **data)
        except RuntimeError:
            pass
        s.ok(f"{method} {data}: away, or back whole", state() in (AWAY, HERE), str(state()))
        if state() == HERE:
            ask("window-rules/close-view", id=chat.id)
            s.ok("and then it can be put away again", state() == AWAY, str(state()))
    bring()

    # its question asks for the full screen, at its start and later; it becomes a window of its own
    put()
    for early in ("", "fullscreen", "maximized"):
        ask_ = s.window("ask", GREEN, parent=chat, size=(200, 120), early=early)
        if early == "fullscreen":               # in the size of the screen, away and when it is back
            s.ok("a question that is full screen from its first commit has the screen's size", ask_.drawn == (W, H), str(ask_.drawn))
            ask("kite-away/bring", view_id=chat.id)
            s.settle()
            s.ok("and fills it when it is back", share(s.picture(), GREEN) > 0.8 and s.view("ask")["fullscreen"], f"{share(s.picture(), GREEN)} {s.view('ask')['geometry']}")
            ask("kite-away/put", view_id=chat.id)
            s.settle()
        for what in (lambda: ask_.top.set_fullscreen(None), ask_.top.unset_fullscreen):
            what()
            ask_.surface.commit()
            s.ok("a question that asks for the full screen stays away", state() == AWAY and share(s.picture(), GREEN) == 0, str(state()))
        s.ok("whoever watches can see that it asks something", ask("kite-away/list")["away"][0]["asks"])
        s.windows.pop("ask").gone()
        s.settle()
        s.ok("and that it does not any more", not ask("kite-away/list")["away"][0]["asks"])
    ask_ = s.window("ask", GREEN, parent=chat, size=(200, 120))
    ask_.top.set_parent(None)
    ask_.surface.commit()
    s.settle()
    s.ok("a question that becomes a window of its own is in the list", sorted(v["title"] for v in ask("kite-away/list")["away"]) == ["ask", "chat"])
    ask("kite-away/bring", view_id=ask_.id)
    s.settle()
    s.ok("and can be brought", share(s.picture(), GREEN) > 0.01 and state() == AWAY, str(state()))
    s.windows.pop("ask").gone()
    ask("kite-away/keep", app_id="chat", on=False)
    ask("window-rules/close-view", id=chat.id)
    s.c.sync()
    s.ok("not kept any more it can be closed while it is away", chat.closed)
    ask("kite-away/bring", view_id=chat.id)
    s.settle()

    # put on a screen of another size by somebody else
    there = ask("wayfire/create-headless-output", width=640, height=480)["output"]
    for what, on, off in (("full screen", lambda: chat.top.set_fullscreen(None), chat.top.unset_fullscreen),
                          ("maximised", chat.top.set_maximized, chat.top.unset_maximized)):
        on()
        chat.surface.commit()
        s.settle()
        ask("kite-away/put", view_id=chat.id)
        s.settle()
        ask("window-rules/configure-view", id=chat.id, output_id=there["id"])
        s.settle()
        g = s.view("chat")["geometry"]
        s.ok(f"{what} it has the size of the screen it has been put on", (g["x"], g["y"], g["width"], g["height"]) == (0, 0, 640, 480), str(g))
        ask("window-rules/configure-view", id=chat.id, output_id=ask("window-rules/list-outputs")[0]["id"])
        off()
        chat.surface.commit()
        s.settle()
    ask("wayfire/destroy-headless-output", output=there["name"])
    s.settle()

    # expected, and full screen or maximised from its first commit
    for early in ("fullscreen", "maximized"):
        ask("kite-away/expect", app_id=early)
        f = s.film("early")
        f.step(1)
        w = s.windows[early] = P.Window(s.c, early, (10, 200, 200), early=early)
        for _ in range(20):
            f.step()
            w.answer()
        s.ok(f"{early} from its first commit: not seen", max(share(p, (10, 200, 200)) for p in f.frames) == 0 and s.view(early)["away"])
        ask("kite-away/bring", view_id=s.view(early)["id"])
        s.settle()
        v = s.view(early)
        s.ok(f"{early}: brought back it is that", v["fullscreen"] if early == "fullscreen" else v["tiled-edges"] == 15, str(v["geometry"]))
        s.windows.pop(early).gone()
    s.ok("the keyboard is somewhere", red and s.c.focus is not None)


def pop_outs(s):
    """A page's pop-outs have the app's id, and close; the app's own window is put away."""
    ask = s.ipc.ask

    def gone():
        return [v["title"] for v in ask("kite-away/list")["away"]]

    def close(w):
        w.closed = False
        ask("window-rules/close-view", id=w.id)
        s.settle()
        return w.closed
    ask("kite-away/keep", app_id="chat", on=True)
    own = s.window("own", BLUE, (100, 100, 500, 300), app_id="chat")
    pop = s.window("pop", GREEN, (300, 200, 300, 200), app_id="chat")
    s.ok("a pop-out hears that it is closed", close(pop) and not gone())
    s.ok("the app's own is put away", not close(own) and gone() == ["own"])
    s.ok("the list says whose window it is", ask("kite-away/list")["own"] == {"chat": own.id} and ask("kite-away/list")["away"][0]["own"])
    s.ok("a pop-out of a page that is away as well", close(pop) and gone() == ["own"])
    s.windows.pop("own").gone()
    s.settle()
    s.ok("the own one ends: what is left of the pop-outs is none", close(pop) and not gone())
    new = s.window("new", RED, (100, 100, 500, 300), app_id="chat")
    s.ok("the next one is", not close(new) and gone() == ["new"])
    ask("kite-away/keep", view_id=pop.id, on=True)
    s.ok("and the one that is named", not close(pop) and "pop" in gone() and close(new))
    ask("kite-away/keep", app_id="chat", on=False)
    ask("kite-away/expect", app_id="chat")
    ask("kite-away/keep", app_id="chat", on=True)
    last = s.window("last", RED, app_id="chat")
    ask("kite-away/bring", view_id=last.id)
    s.settle()
    s.ok("and the one that was expected, whatever is left of others", not close(last) and "last" in gone())
    ask("kite-away/keep", app_id="chat", on=False)
    for bad in (dict(on=True), dict(on=True, view_id=999999), dict(on=True, app_id=""), dict(on=True, app_id="other", view_id=last.id)):
        try:
            ask("kite-away/keep", **bad)
            s.ok(f"keep {bad} is refused", False)
        except RuntimeError:
            pass
    for number in (2 ** 32 + last.id, 2 ** 64 - 1):
        try:
            ask("kite-away/bring", view_id=number)
            s.ok("a number that is none is refused", False)
        except RuntimeError:
            pass


def closed_in_a_card(s):
    """The taskbar's pop-up and Alt+Tab's card lose a window that is put away, as one that closes."""
    ask = s.ipc.ask
    red = s.window("red", RED, (60, 60, 300, 200))
    chat = s.window("chat", BLUE, (600, 200, 500, 300))
    ask("kite-away/keep", app_id="chat", on=True)

    def pointer(x, y):
        ask("stipc/move_cursor", x=x, y=y)
        s.settle(20)
    for button in ("BTN_LEFT", "BTN_MIDDLE"):
        ask("kite-peek/show", view_ids=[chat.id], anchor=dict(x=600, y=H - 48, width=40, height=48))
        s.settle()
        t = ask("kite-peek/state")["tiles"][0]
        pointer(t["x"] + t["width"] / 2, t["y"] + t["height"] / 2)
        c = ask("kite-peek/state")["tiles"][0]["close"]
        if button == "BTN_LEFT":
            pointer(c["x"] + c["width"] / 2, c["y"] + c["height"] / 2)
        ask("stipc/feed_button", combo=button, mode="full")
        s.wait(lambda: ask("kite-away/list")["away"], 2)
        s.wait(lambda: False, 1.2)              # resting there: the peek would begin
        st = ask("kite-peek/state")
        s.ok(f"{button}: its tile goes with it", chat.id not in st.get("view_ids", []) and not st.get("peeking"), str(st)[:200])
        s.ok(f"{button}: the other windows stay", share(s.picture(), RED) > 0.04)
        s.park()
        ask("kite-peek/hide", now=True)
        s.settle()
        ask("kite-peek/show", view_ids=[chat.id, red.id], anchor=dict(x=600, y=H - 48, width=40, height=48))
        s.settle()
        s.ok("a window that is away gets no tile", ask("kite-peek/state").get("view_ids") == [red.id], str(ask("kite-peek/state"))[:200])
        ask("kite-peek/hide", now=True)
        ask("kite-away/bring", view_id=chat.id)
        s.settle()
    ask("kite-switcher/next")
    s.settle()
    ask("kite-away/put", view_id=chat.id)
    s.settle()
    ask("kite-switcher/next")
    ask("kite-switcher/commit")
    s.settle()
    s.ok("Alt+Tab ends on a window that is there", s.c.focus == "red" and share(s.picture(), BLUE) == 0, str(s.c.focus))
    ask("kite-away/keep", app_id="chat", on=False)


def page_buttons(s):
    """Back and Reload at the left of a web app's bar: a key for the page, and for nobody else."""
    ask = s.ipc.ask
    BACK, RELOAD = [(158, 1), (158, 0)], [(173, 1), (173, 0)]
    page = s.window("page", BLUE, (300, 100, 700, 400), app_id="brave-a.example__-Default", decorated=True)
    s.window("red", RED, (20, 500, 200, 120))

    def press(which):
        g = s.view("page")["geometry"]
        s.c.sync()
        s.c.keys.clear()
        ask("stipc/move_cursor", x=g["x"] + 23 + 46 * which, y=g["y"] + 15)
        s.settle(6)
        ask("stipc/feed_button", combo="BTN_LEFT", mode="full")
        s.wait(lambda: s.c.sync() or s.c.keys, 0.7)
        s.settle(10)
        s.c.sync()
        return list(s.c.keys)

    def bar(where=slice(0, 92)):
        s.park()
        s.settle()
        g = s.view("page")["geometry"]
        return s.picture()[round((g["y"] + 8) * S):round((g["y"] + 24) * S), round((g["x"] + where.start) * S):round((g["x"] + where.stop) * S)].copy()
    for width in (700, 360):
        ask("window-rules/configure-view", id=page.id, geometry=dict(x=300, y=100, width=width, height=400))
        ask("window-rules/focus-view", id=s.windows["red"].id)
        s.settle()
        s.ok(f"{width} wide: Back, another window in front before", press(0) == BACK, str(s.c.keys))
        s.ok(f"{width} wide: Reload", press(1) == RELOAD, str(s.c.keys))
        s.ok(f"{width} wide: right beside them the bar is a bar", press(2) == [], str(s.c.keys))
    menu = P.Popup(page, (200, 220, 200, 200), rgb=(30, 90, 90), grab=True)
    s.settle()
    s.ok("(a menu is open)", share(s.picture(), (30, 90, 90)) > 0.01)
    s.ok("with a menu open: the menu closes, and the page reloads", press(1) == RELOAD and menu.closed, f"{s.c.keys} {menu.closed}")
    menu.gone()
    before = bar()
    question = s.window("sure?", GREEN, parent=page, size=(200, 120))
    after = bar()

    def ink(p):
        return int(p.max()) - int(p.min())
    s.ok("with a question open they are greyed", ink(after) < 0.6 * ink(before), f"{ink(before)} {ink(after)}")
    s.ok("and do nothing", press(0) == [] and press(1) == [] and s.c.focus == "sure?", f"{s.c.keys} {s.c.focus}")
    s.windows.pop("sure?").gone()
    s.settle()
    ask("window-rules/focus-view", id=page.id)
    s.settle()
    s.ok("answered: they are back", ink(bar()) > 0.9 * ink(before) and press(1) == RELOAD, str(s.c.keys))
    late = s.window("late?", GREEN, size=(200, 120))
    plain = ink(bar())                          # (paler: it is not the window in front)
    late.top.set_parent(page.top)
    late.surface.commit()
    s.ok("it becomes a question of the page: greyed", ink(bar()) < 0.6 * plain, f"{ink(bar())} {plain}")
    late.top.set_parent(None)
    late.surface.commit()
    s.ok("and is none any more: not greyed", ink(bar()) > 0.9 * plain, f"{ink(bar())} {plain}")
    s.park()


SCENES = [away, away_screens, seen_again, picked, on_a_screen_or_not, pop_outs, closed_in_a_card, page_buttons, away_crowd]
