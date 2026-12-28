"""What ended the session once, each done on purpose (found by tests/film/crowd). One scene each, so that Debian's
Wayfire or an old build can be shown to fall over each; most need the address sanitiser to be caught every time."""
import json
import os
import re
import signal
import socket
import struct
import subprocess
import sys
import threading
import time

import film as F
import puppet as P
from film import H, W

BLUE, GREY, RED = (50, 80, 200), (70, 70, 74), (200, 40, 40)


def stands(s, what):
    """Wayfire is there, and still shows a window that opens."""
    s.settle()
    w = s.window("after", BLUE)
    s.ok(what, s.view("after")["mapped"])
    s.windows.pop("after").gone()
    s.settle()
    return w


KEPT = []


def program(s):
    """Another program. Never thrown away: pywayland's own tidying up can crash."""
    KEPT.append(P.Client(s.out))
    return KEPT[-1]


def closed_menu(s):
    """A menu that is closed because another program's window came, and its program that uses its surface once more."""
    other = program(s)
    for _ in range(4):
        w = P.Window(other, "with a menu", GREY)
        menu = P.Popup(w, (20, 20, 200, 150))
        s.settle()
        other.sync()
        s.ok("the menu is open", menu.drawn != (0, 0) and not menu.closed)
        s.window("comes", BLUE)
        s.wait(lambda: other.sync() or menu.closed)
        s.ok("another program's window closes it", menu.closed)
        for _ in range(20):                     # what the freed menu lay in is used for something else
            s.window(f"n{_}", GREY, size=(60, 60))
        token = other.token(menu.surface)
        other.activation.activate(token, menu.surface)
        wish = other.inhibitors.create_inhibitor(menu.surface)
        other.sync()
        wish.destroy()
        menu.gone()
        w.gone()
        s.reset()
    stands(s, "its surface asks for the keyboard and to keep the screen on")


def menu_in_a_menu(s):
    """Menus of menus, opened while Alt+Tab's card, or Task view, has the keyboard: when it is given back they are closed, each once."""
    other = program(s)
    s.window("one", BLUE)
    s.window("two", GREY)
    for how, begin, end in (("Alt+Tab", "kite-switcher/next", "kite-switcher/cancel"), ("Task view", "kite-overview/open", "kite-overview/close"),
                            ("a program closes them", None, None)):
        w = P.Window(other, "with menus", GREY)
        s.wait(lambda: other.sync() or s.view("with menus") is not None)
        s.ipc.ask("window-rules/focus-view", id=s.view("one")["id"])
        if begin:
            s.ipc.ask(begin)
            s.settle()
        menus = [P.Popup(w, (20, 20, 200, 150), grab=True)]
        for _ in range(3):
            menus.append(P.Popup(menus[-1], (100, 40, 180, 150), BLUE, grab=True))
        s.settle()
        other.sync()
        if end:
            s.ipc.ask(end)
        else:
            for m in reversed(menus):
                m.gone()
        s.settle()
        for _ in range(3):
            other.sync()
        s.ok(f"{how}: the window's program goes on", s.view("with menus") is not None)
        if how == "Alt+Tab":                    # (after Task view the keyboard may be this program's again, and they stay)
            s.ok(f"{how}: its menus are closed", all(m.closed for m in menus), str([m.closed for m in menus]))
        if end:
            for m in reversed(menus):
                m.gone()
        w.gone()
    s.reset()
    stands(s, "windows open as ever")


def half_a_window(s):
    """A window that closes while it has been asked for another size, and whose program takes its time between the two halves of the end."""
    for wait in (0.05, 0.7):
        w = s.window("half", BLUE, (100, 100, 400, 300))
        s.ipc.ask("window-rules/configure-view", id=w.id, geometry=dict(x=50, y=50, width=700, height=500))
        w.top.destroy()
        s.c.sync()
        end = time.monotonic() + wait
        while time.monotonic() < end:           # the time the size may take runs out in here
            s.film("-").step(keep=False)
            s.ipc.ask("window-rules/list-views")
            time.sleep(0.01)
        w.xs.destroy()
        P.Surface.gone(s.windows.pop("half"))
        stands(s, f"{wait} s between the two")


def before_the_beginning(s):
    """Nothing is said to a window or a menu before its first commit, or its program could do what wlroots takes for impossible."""
    s.window("under", GREY)
    for kind in ("window", "maximised", "menu"):
        surface = s.c.compositor.create_surface()
        xs = s.c.wm.get_xdg_surface(surface)
        told = []
        xs.dispatcher["configure"] = lambda _xs, serial: told.append(serial)
        if kind == "menu":
            place = s.c.wm.create_positioner()
            place.set_size(100, 100)
            place.set_anchor_rect(1, 1, 10, 10)
            role = xs.get_popup(s.windows["under"].xs, place)
        else:
            role = xs.get_toplevel()
            if kind == "maximised":
                role.set_maximized()
        deco = s.c.decorations.get_toplevel_decoration(role) if kind != "menu" else None
        modes = []
        if deco:
            deco.dispatcher["configure"] = lambda _d, mode: modes.append(int(mode))
        for _ in range(3):
            s.c.sync()
        s.ok(f"a {kind}: nothing before its first commit", not told, str(told))
        if told:                                # drawn and hidden again: an assertion in wlroots 0.18
            xs.ack_configure(told[-1])
            surface.attach(s.c.buffer(P.plain(60, 60, BLUE)), 0, 0)
            surface.commit()
            surface.attach(None, 0, 0)
            surface.commit()
            s.c.sync()
        else:
            surface.commit()
            s.c.sync()
            s.c.sync()
            s.ok(f"a {kind}: told after it", bool(told))
            if deco:                            # (it did not say who draws its title bar: kite-decor does, from the start)
                s.ok(f"a {kind}: and with it who draws the title bar", modes == [2], str(modes))
        if deco:
            deco.destroy()
        role.destroy()
        xs.destroy()
        surface.destroy()
        s.c.sync()
    s.reset()
    stands(s, "windows open as ever")


def moved_before_the_beginning(s):
    """A menu that is moved before its first commit gets a configure from wlroots itself: its program is cut off if it draws on that."""
    c = program(s)
    w = P.Window(c, "under a menu", GREY)
    surface = c.compositor.create_surface()
    xs = c.wm.get_xdg_surface(surface)
    told = []
    xs.dispatcher["configure"] = lambda _xs, serial: told.append(serial)
    place = c.wm.create_positioner()
    place.set_size(100, 100)
    place.set_anchor_rect(1, 1, 10, 10)
    menu = xs.get_popup(w.xs, place)
    menu.reposition(place, 1)
    for _ in range(3):
        c.sync()
    s.ok("a configure too early", bool(told))
    xs.ack_configure(told[-1])
    surface.attach(c.buffer(P.plain(60, 60, BLUE)), 0, 0)
    surface.commit()
    surface.attach(None, 0, 0)
    surface.commit()
    try:
        c.sync()
        s.ok("the program is cut off", False)
    except (EOFError, RuntimeError):
        s.ok("the program is cut off", True)
    stands(s, "and the others go on")


def each_others_parent(s):
    """A question is hidden and shown again, and then made the parent of its own window."""
    main = s.window("main", GREY)
    q = s.window("question", BLUE, parent=main, size=(300, 200))
    q.surface.attach(None, 0, 0)
    q.surface.commit()
    s.settle()
    q.surface.commit()
    s.c.sync()
    s.c.sync()
    q.drawn = (0, 0)
    s.wait(lambda: s.view("question")["mapped"])
    main.top.set_parent(q.top)
    s.c.sync()
    s.settle()
    chain, v = [], s.view("main")
    while v and len(chain) < 5:
        chain.append(v["title"])
        v = next((w for w in s.ipc.ask("window-rules/list-views") if w["id"] == v["parent"]), None)
    s.ok("the parents come to an end", len(chain) < 5, str(chain))
    s.ipc.ask("window-rules/focus-view", id=main.id)
    s.reset()
    stands(s, "windows open as ever")


def no_room(s):
    """Panels with margins larger than the screen, and one that changes its layer first of all."""
    for zone in (0, 100):
        p = P.Layer(s.c, "kite-popup", "top", size=(0, 0) if zone == 0 else (0, 100), anchor=15 if zone == 0 else 1 | 4 | 8, zone=zone,
                    margin=(H, W, H, W))
        s.settle()
        s.ok("told its least size", p.size[0] >= 1 and p.size[1] >= 1, str(p.size))
        p.draw(P.plain(40, 40, GREY))
        s.settle()
        p.gone()
        s.settle()
    p = P.Layer(s.c, "kite-popup", "top", size=(100, 100), anchor=0, zone=0)
    p.draw(P.plain(100, 100, GREY))
    p.ls.set_layer(0)
    p.surface.commit()
    s.c.sync()
    p.gone()
    for _ in range(3):
        q = P.Layer(s.c, "kite-popup", "top", size=(100, 100), anchor=0, zone=0)      # all panels are arranged anew
        q.draw(P.plain(100, 100, GREY))
        q.gone()
    stands(s, "panels came and went")


def fill_the_other_screen(s):
    """A question that asks to fill the other screen fills the one its window is on; asked to go there, its window goes along."""
    there = s.ipc.ask("wayfire/create-headless-output", width=640, height=480)["output"]
    try:
        s.c.outputs.clear()
        s.c.registry.dispatcher["global"] = s.c._global
        s.c.sync()
        main = s.window("main", GREY)
        q = s.window("question", BLUE, parent=main, size=(300, 200))
        here = s.view("main")["output-id"]
        for out in s.c.all_outputs():
            q.top.set_fullscreen(out)
            s.settle()
            s.ok("it stays on its window's screen", s.view("question")["output-id"] == here)
            q.top.unset_fullscreen()
            s.settle()
        s.ipc.ask("window-rules/configure-view", id=q.id, output_id=there["id"])
        s.settle()
        s.ok("sent there: both go", {s.view(n)["output-id"] for n in ("main", "question")} == {there["id"]})
    finally:
        s.ipc.ask("wayfire/destroy-headless-output", output=there["name"])
    s.settle()
    s.reset()
    stands(s, "the other screen has gone again")


def opening_as_the_screen_goes(s):
    """Windows that are just opening (maximised, and slow with that size), with questions older than they are, on a screen that is unplugged."""
    there = s.ipc.ask("wayfire/create-headless-output", width=W, height=H)["output"]
    c = program(s)
    try:
        s.ipc.ask("stipc/move_cursor", x=there["geometry"]["x"] + W // 2, y=there["geometry"]["y"] + H // 2)
        s.ipc.ask("stipc/feed_button", combo="BTN_LEFT", mode="full")
        s.settle()
        for _ in range(3):
            older = [P.Window(c, "question", BLUE, size=(200, 100)) for _ in range(2)]
            main = P.Window.__new__(P.Window)
            P.Surface.__init__(main, c, "opening")
            main.xs = c.wm.get_xdg_surface(main.surface)
            main.top = main.xs.get_toplevel()
            asked = []
            main.xs.dispatcher["configure"] = lambda _xs, serial, asked=asked: asked.append(serial)
            main.top.set_maximized()
            main.surface.commit()
            c.sync()
            c.sync()
            main.xs.ack_configure(asked[-1])
            main.draw(P.plain(300, 200, GREY))  # not the size it was asked for: Wayfire waits for that, half a second
            for q in older:
                q.top.set_parent(main.top)
            c.sync()
    finally:
        s.ipc.ask("wayfire/destroy-headless-output", output=there["name"])
    s.wait(lambda: c.sync(), 1.2)
    left = [v for v in s.ipc.ask("window-rules/list-views") if v["title"] == "question"]
    s.ok("the questions are on the other one", len(left) == 6 and all(v["output-id"] not in (-1, there["id"]) for v in left), str([v["output-id"] for v in left]))
    c.display.disconnect()
    s.wait(lambda: not any(v["title"] == "question" for v in s.ipc.ask("window-rules/list-views")))
    s.park()
    s.reset()
    stands(s, "windows open as ever")


def the_other_screen_instead(s):
    """Super+P from "only this screen" to "only that one": Task view goes along, and an only screen that goes closes it."""
    def configure(**modes):
        s.ipc.ask("wayfire/set-config-options", **{f"output:{n}/mode": m for n, m in modes.items()})
        s.wait(lambda: False, 0.5)

    def state():
        return s.ipc.ask("kite-overview/state")

    there = s.ipc.ask("wayfire/create-headless-output", width=W, height=H)["output"]["name"]
    here = "HEADLESS-1"
    try:
        s.window("one", BLUE)
        configure(**{there: "off"})
        s.ipc.ask("kite-overview/open")
        s.settle()
        s.ok("Task view is open", state()["open"], str(state()))
        configure(**{here: "off", there: f"{W}x{H}"})
        s.ok("open on the other screen", state()["open"] and [o["name"] for o in s.ipc.ask("window-rules/list-outputs")][0] == there, str(state()))
        s.wait(lambda: False, 1.2)               # Wayfire's stand-in has gone too
        s.ok("and stays", state()["open"])
        configure(**{here: "%dx%d@60000" % (F.PW, F.PH), there: "off"})
        s.ok("and back", state()["open"])
        s.ipc.ask("kite-overview/close")
        s.settle()
        s.ok("it closes as ever", not state()["open"])
    finally:
        configure(**{here: "%dx%d@60000" % (F.PW, F.PH), there: "off"})
        s.wait(lambda: False, 1.2)
    s.reset()
    stands(s, "windows open as ever")


def a_pen_comes_near(s):
    """A window is moved, or resized, with the mouse, and a pen comes near and is put down: the window stays where it was."""
    ask = s.ipc.ask
    for button in ("BTN_LEFT", "BTN_RIGHT"):
        w = s.window("held", BLUE, (100, 100, 400, 300))
        ask("stipc/move_cursor", x=450, y=350)
        ask("stipc/feed_key", key="KEY_LEFTMETA", state=True)
        ask("stipc/feed_button", combo=button, mode="press")
        for i in range(6):
            ask("stipc/move_cursor", x=450 + 10 * i, y=350)
            s.film("-").step(keep=False)
        ask("stipc/feed_key", key="KEY_LEFTMETA", state=False)
        s.settle()
        pen = dict(pressure=0.5)
        ask("stipc/tablet/tool_proximity", x=900, y=600, proximity_in=True)
        s.settle()
        there = s.view("held")["geometry"]
        s.ok(f"{button}: it has been let go of", 145 <= there["x"] + there["width"] - 400 <= 151 and there["y"] == 100, str(there))
        ask("stipc/tablet/tool_tip", x=900, y=600, state=True)
        for i in range(8):
            ask("stipc/tablet/tool_axis", x=900 - 20 * i, y=600 - 10 * i, **pen)
            s.film("-").step(keep=False)
        ask("stipc/tablet/tool_tip", x=760, y=530, state=False)
        ask("stipc/tablet/tool_proximity", x=760, y=530, proximity_in=False)
        ask("stipc/feed_button", combo=button, mode="release")
        s.settle()
        s.ok(f"{button}: and hangs on nothing", s.view("held")["geometry"] == there, str(s.view("held")["geometry"]))
        ask("stipc/move_cursor", x=300, y=300)
        s.settle()
        s.ok(f"{button}: not on the mouse either", s.view("held")["geometry"] == there, str(s.view("held")["geometry"]))
        s.windows.pop("held").gone()
    s.park()
    stands(s, "windows open as ever")


def locked_while_the_screen_goes(s):
    """The only screen is switched off and on while locked: the same lock screen goes on, and the desktop is never seen."""
    def screen(on):
        s.ipc.ask("wayfire/set-config-options", **{"output:HEADLESS-1/mode": "%dx%d@60000" % (F.PW, F.PH) if on else "off"})

    s.window("secret", RED, (0, 0, W, H - 48))
    c = program(s)
    c.lock()
    c.lock_page.draw(P.plain(*c.lock_size, BLUE))
    s.wait(lambda: False, 0.3)
    s.ok("locked", F.share(s.picture(), BLUE, 6) > 0.99)
    for _ in range(3):
        old = c.lock_page, c.lock_role
        c.outputs.clear()
        screen(False)
        s.wait(lambda: False, 0.2)
        screen(True)
        s.wait(lambda: c.sync() or len(c.outputs) > 1)
        s.ok("the desktop is not seen while there is no page", F.share(s.picture(), RED, 40) == 0)
        c.names["wl_output"] = (c.outputs[-1], 1)
        c.page_again()                          # (the old page is taken away later, or never: gtk-session-lock)
        c.lock_page.draw(P.plain(*c.lock_size, BLUE))
        s.wait(lambda: F.share(s.picture(), BLUE, 6) > 0.99)
        s.ok("the page is back, by the same program", F.share(s.picture(), BLUE, 6) > 0.99)
        old[1].destroy()
        old[0].gone()
    c.unlock()
    s.wait(lambda: False, 1.2)
    s.ok("unlocked", F.share(s.picture(), RED, 40) > 0.5)
    s.reset()
    stands(s, "windows open as ever")


def raw(s):
    k = socket.socket(socket.AF_UNIX)
    k.settimeout(10)
    k.connect(s.path)

    def ask(**m):
        b = json.dumps(m).encode()
        k.sendall(struct.pack("=I", len(b)) + b)
    return k, ask


def read(k):
    """The messages until the connection ends, or nothing comes for three seconds; and whether it has ended."""
    data, out, ended = b"", [], False
    k.settimeout(3)
    try:
        while True:
            part = k.recv(1 << 20)
            if not part:
                ended = True
                break
            data += part
    except TimeoutError:
        pass
    except ConnectionResetError:
        ended = True
    while len(data) >= 4 and len(data) >= 4 + struct.unpack("=I", data[:4])[0]:
        n = struct.unpack("=I", data[:4])[0]
        out.append(json.loads(data[4:4 + n]))
        data = data[4 + n:]
    return out, ended


def odd_requests(s):
    """Requests over IPC that cannot be used are answered; who reads late has lost nothing; who never reads is cut off, and not left with a part."""
    k, ask = raw(s)
    ipc = F.Ipc(s.path)
    for method, data in ((5, {}), (None, {}), ("window-rules/list-views", 3), ("window-rules/focus-view", {"id": "x"}), ("wayfire/set-config-options", [1])):
        ask(method=method, data=data)
        n = struct.unpack("=I", k.recv(4, socket.MSG_WAITALL))[0]
        answer = json.loads(k.recv(n, socket.MSG_WAITALL))
        s.ok(f"{method} {data}: an answer", isinstance(answer, (dict, list)))
    k.close()
    ipc.ask("window-rules/list-views")

    k, ask = raw(s)
    ask(method="window-rules/events/watch", data={"events": ["view-title-changed"]})
    w = s.window("talks", BLUE)
    for n in range(600):                        # nobody reads for a while
        w.top.set_title(f"talks {n}")
        if n % 20 == 0:
            s.c.sync()
    s.c.sync()
    s.settle()
    got, ended = read(k)
    names = [m["view"]["title"] for m in got if "view" in m and m["view"]["title"].startswith("talks ")]
    s.ok("who stood still for a while hears all of it", not ended and names == [f"talks {n}" for n in range(600)], f"{len(names)} {ended}")
    ask(method="window-rules/list-outputs")
    s.ok("and is answered as before", len(read(k)[0]) == 1)
    k.close()

    k, ask = raw(s)
    for _ in range(1500):                       # many questions at once, and the answers are read later
        ask(method="window-rules/list-outputs")
    s.wait(lambda: False, 1)
    got, ended = read(k)
    s.ok("1,500 questions, 1,500 answers", not ended and len(got) == 1500 and all(isinstance(m, list) and m for m in got), f"{len(got)} {ended}")
    k.close()

    k, ask = raw(s)
    asked = 0
    try:
        for asked in range(20000):              # nobody ever reads
            ask(method="list-methods")
            if asked % 50 == 0:
                ipc.ask("window-rules/list-outputs")
    except OSError:
        pass
    got, ended = read(k)
    s.ok("who never reads is cut off", asked < 19999 and ended and len(got) > 20, f"{asked} {len(got)} {ended}")
    k.close()
    s.reset()
    stands(s, "the others go on")


X_HIDES = """
import sys
from Xlib import X, display
d = display.Display()
w = d.screen().root.create_window(0, 0, 300, 200, 0, X.CopyFromParent, background_pixel=0x3250c8)
w.set_wm_name("once")
w.map()
d.sync()
print("there", flush=True)
sys.stdin.readline()
w.unmap()
d.sync()
print("hidden", flush=True)
sys.stdin.readline()
"""


X_BLINKS = """
import sys
from Xlib import X, display
d = display.Display()
w = d.screen().root.create_window(0, 0, 300, 200, 0, X.CopyFromParent, background_pixel=0x3250c8)
w.set_wm_name("once")
w.map()
d.sync()
print("there", flush=True)
for line in sys.stdin:
    w.unmap()
    d.sync()
    w.map()
    d.sync()
    print("back", flush=True)
"""


def x_hides_and_is_back(s):
    """An X11 window hides and is shown again while it is being resized: nothing is written to the surface it had
    (the sanitiser sees that, lists.c; otherwise the session ends later, or not)."""
    display = s.ipc.ask("stipc/get_xwayland_display")["display"]
    x = subprocess.Popen([sys.executable, "-c", X_BLINKS], env=dict(os.environ, DISPLAY=display), text=True,
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    x.stdout.readline()
    s.wait(lambda: s.view("once") is not None and s.view("once")["mapped"])
    server = int(subprocess.run(["pgrep", "-n", "Xwayland"], capture_output=True, text=True).stdout)
    for n in range(8):
        os.kill(server, signal.SIGSTOP)         # it hears of the new size and of the rest at once
        threading.Timer(0.15, os.kill, (server, signal.SIGCONT)).start()
        x.stdin.write("\n")
        x.stdin.flush()
        s.ipc.ask("window-rules/configure-view", id=s.view("once")["id"], geometry=dict(x=40, y=40, width=500 + 10 * n, height=400))
        x.stdout.readline()
        s.wait(lambda: False, 0.3 + 0.1 * (n % 4))      # (before, and after, the half second that Wayfire waits)
    s.wait(lambda: False, 0.6)
    v = s.view("once")
    s.ok("the window is there", v is not None and v["mapped"], str(v))
    x.kill()
    x.wait()
    s.wait(lambda: s.view("once") is None)
    stands(s, "windows open as ever")


X_DIALOG = """
import sys
import time
from Xlib import X, Xatom, Xutil, display
d = display.Display()
root = d.screen().root


def window(name, colour, w, h, over=None, there=True):
    v = root.create_window(0, 0, w, h, 0, X.CopyFromParent, background_pixel=colour, event_mask=X.ButtonPressMask | X.FocusChangeMask)
    v.set_wm_name(name)
    v.set_wm_class(name, name)
    v.change_property(d.intern_atom("_NET_WM_WINDOW_TYPE"), Xatom.ATOM, 32,
                      [d.intern_atom("_NET_WM_WINDOW_TYPE_DIALOG" if over and "normal" not in sys.argv else "_NET_WM_WINDOW_TYPE_NORMAL")])
    if over:
        v.set_wm_transient_for(over)
        v.change_property(d.intern_atom("_NET_WM_STATE"), Xatom.ATOM, 32, [d.intern_atom("_NET_WM_STATE_MODAL")])
    v.set_wm_protocols([d.intern_atom("WM_DELETE_WINDOW"), d.intern_atom("WM_TAKE_FOCUS")])
    v.set_wm_hints(flags=Xutil.InputHint, input=1)
    if there:
        v.map()
    d.sync()
    return v


main = window("main", 0x3250c8, 800, 600, there="first" not in sys.argv)
print("main", flush=True)
sys.stdin.readline()
dialog = window("ask", 0x28a03c, 300, 200, main)
if "first" in sys.argv:                 # the dialog was first
    time.sleep(0.5)
    main.map()
    d.sync()
print("ask", flush=True)
while True:
    e = d.next_event()
    if e.type == X.ButtonPress:
        print("pressed", "ask" if e.window.id == dialog.id else "main", flush=True)
"""


def x_dialog_stays_over(s, *first):
    """A window of another program comes and goes: an X11 program's own dialog is over its window as before, and hears clicks."""
    display = s.ipc.ask("stipc/get_xwayland_display")["display"]
    x = subprocess.Popen([sys.executable, "-c", X_DIALOG, *first], env=dict(os.environ, DISPLAY=display), text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    x.stdout.readline()
    if "first" not in first:
        s.wait(lambda: s.view("main") is not None and s.view("main")["mapped"])
        s.settle()
    x.stdin.write("\n")
    x.stdin.flush()
    x.stdout.readline()
    s.wait(lambda: s.view("ask") is not None and s.view("ask")["mapped"] and s.view("main") is not None and s.view("main")["mapped"])
    s.settle()

    def look(when):
        box = s.view("ask")["geometry"]
        at = box["x"] + box["width"] // 2, box["y"] + box["height"] // 2
        p = s.picture()
        got = p[round(at[1] * p.shape[0] / H), round(at[0] * p.shape[1] / W)]
        s.ok(f"{when}: the dialog is seen", abs(int(got[1]) - 0xa0) < 24 and int(got[2]) < 100, str(got))
        s.ok(f"{when}: it has the keyboard", s.view("ask")["activated"], str([(v["title"], v["activated"]) for v in s.ipc.ask("window-rules/list-views")]))
        s.ipc.ask("stipc/move_cursor", x=at[0], y=at[1])
        s.ipc.ask("stipc/feed_button", combo="BTN_LEFT", mode="full")
        s.settle()
        import select
        said = x.stdout.readline().strip() if select.select([x.stdout], [], [], 1)[0] else "nothing"
        s.ok(f"{when}: and hears clicks", said == "pressed ask", said)
    look("at first")
    for n in range(3):
        s.window(f"passing{n}", RED, (60 + 40 * n, 60, 500, 400))
        s.settle()
        s.windows.pop(f"passing{n}").gone()
        s.settle()
        look(f"after another program's window {n}")
        passing = subprocess.Popen([sys.executable, "-c", X_HIDES], env=dict(os.environ, DISPLAY=display), text=True,
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        passing.stdout.readline()
        s.wait(lambda: s.view("once") is not None and s.view("once")["mapped"])
        s.settle()
        passing.kill()
        passing.wait()
        s.wait(lambda: s.view("once") is None)
        s.settle()
        look(f"after another X11 program's window {n}")
    x.kill()
    x.wait()
    s.wait(lambda: s.view("main") is None)
    stands(s, "windows open as ever")


def x_dialog_before_its_window(s):
    """The same when the program shows the dialog first."""
    x_dialog_stays_over(s, "first")


def x_dialog_called_normal(s):
    """The same when the program calls it a normal window as well, but a modal one (DBeaver, SWT)."""
    x_dialog_stays_over(s, "normal", "first")


def types_at_once(s):
    """An X11 window hides while it is being resized; just then a program with a text field starts."""
    display = s.ipc.ask("stipc/get_xwayland_display")["display"]
    fields = []
    for _ in range(4):
        x = subprocess.Popen([sys.executable, "-c", X_HIDES], env=dict(os.environ, DISPLAY=display), text=True,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        x.stdout.readline()
        s.wait(lambda: s.view("once") is not None and s.view("once")["activated"])
        server = int(subprocess.run(["pgrep", "-n", "Xwayland"], capture_output=True, text=True).stdout)
        s.settle()
        once = s.view("once")["id"]
        os.kill(server, signal.SIGSTOP)         # it hears of the size and of the end at once, and never draws the size
        # (Wayfire may be waiting for an answer of the X server's, and so would this: hence the timer.)
        threading.Timer(0.15, os.kill, (server, signal.SIGCONT)).start()
        x.stdin.write("\n")
        x.stdin.flush()
        s.ipc.ask("window-rules/configure-view", id=once, geometry=dict(x=40, y=40, width=700, height=500))
        x.stdout.readline()
        for _ in range(30):                     # (the window is let go of after half a second)
            fields.append(s.c.new_field())
            s.c.sync()
            s.ipc.ask("window-rules/list-views")
            time.sleep(0.02)
        x.kill()
        x.wait()
        s.wait(lambda: s.view("once") is None)
    for f in fields:
        f.destroy()
    stands(s, "windows open as ever")


def menus_never_shown(s):
    """Menus that a program makes and throws away again before it shows them: each is let go of by the listener that hears of its
    end (the sanitiser sees when that is done in the middle of a search)."""
    w = s.window("with menus", GREY, (100, 100, 400, 300))
    c = s.c
    for order in ((0, 1, 2, 3), (3, 2, 1, 0), (1, 3, 0, 2)):
        made = []
        for n in range(4):
            place = c.wm.create_positioner()
            place.set_size(100, 100)
            place.set_anchor_rect(10 * n, 10, 1, 1)
            surface = c.compositor.create_surface()
            xs = c.wm.get_xdg_surface(surface)
            made.append((xs.get_popup(w.xs, place), xs, surface))
            place.destroy()
        c.sync()
        for n in order:
            for part in made[n]:
                part.destroy()
            c.sync()
    menu = P.Popup(w, (150, 150, 100, 100), rgb=RED)
    s.settle()
    s.ok("the next menu is shown", not menu.closed and F.share(s.picture(), RED) > 0.005)
    menu.gone()
    stands(s, "windows open as ever")


def x_program(display):
    """An X11 program with a window, without a library that asks for more than that -> (connection, window, pen)."""
    c = socket.socket(socket.AF_UNIX)
    c.settimeout(30)
    c.connect("/tmp/.X11-unix/X" + display.split(":")[1].split(".")[0])
    c.sendall(struct.pack("<BxHHHHxx", 0x6c, 11, 0, 0, 0))
    head = c.recv(8, socket.MSG_WAITALL)
    if head[:1] != b"\1":
        raise OSError("not greeted: %r" % head)
    setup = c.recv(4 * struct.unpack("<H", head[6:8])[0], socket.MSG_WAITALL)
    base, vendor, formats = struct.unpack("<I", setup[4:8])[0], struct.unpack("<H", setup[16:18])[0], setup[21]
    root = struct.unpack("<I", setup[32 + (vendor + 3) // 4 * 4 + 8 * formats:][:4])[0]
    window = base + 1
    c.sendall(struct.pack("<BBHIIhhHHHHII", 1, 0, 8, window, root, 0, 0, 200, 200, 0, 1, 0, 0) + struct.pack("<BxHI", 8, 2, window)
              + struct.pack("<BxHIIII", 55, 5, base + 2, window, 4, 0x3366cc))
    return c, window, base + 2


def xwaylands():
    """Those that live (one that has ended waits for its parent)."""
    found = []
    for n in os.listdir("/proc"):
        try:
            with open(f"/proc/{n}/stat", encoding="ascii") as f:
                if n.isdigit() and re.match(r"\d+ \(Xwayland\) [^Z]", f.read()):
                    found.append(int(n))
        except OSError:
            pass
    return found


def strangers(pid):
    """What the event loop of PID waits for under a number that is not its own any more: an event for freed memory, sooner or later.
    (The kernel says of each entry which number it was given and which file that was.)"""
    folder, wrong = f"/proc/{pid}/", []
    for n in os.listdir(folder + "fd"):
        try:
            if "eventpoll" not in os.readlink(folder + "fd/" + n):
                continue
            with open(folder + "fdinfo/" + n, encoding="ascii") as f:
                text = f.read()
        except OSError:
            continue
        for number, inode in re.findall(r"^tfd:\s*(\d+).*?ino:([0-9a-f]+)", text, re.M):
            try:
                real = os.stat(folder + "fd/" + number).st_ino
            except OSError:
                real = None
            if real != int(inode, 16):
                wrong.append(f"{number}: {'closed' if real is None else 'another file'}")
    return wrong


def xwayland_goes_while_busy(s):
    """Xwayland ends ten seconds after the last X11 program, and the compositor hears of it when it has time again (three times), or is
    killed: only its own files are closed, and the next X11 program has its window. From the phone project."""
    display = s.ipc.ask("stipc/get_xwayland_display")["display"]
    wayfire = int(subprocess.run(["pgrep", "-x", "wayfire"], capture_output=True, text=True).stdout.split()[0])
    many = []
    for how in ("busy", "busy", "killed", "busy"):
        c, window, pen = x_program(display)
        s.ok(f"{how}: an X11 program is greeted", s.wait(xwaylands, 10))
        s.wait(lambda: False, 6.5)              # (wlroots begins none again that lived for less than five seconds)
        # Programs take all low numbers that are free: the next file the compositor opens gets the one that was closed last.
        for _ in range(12):
            many.append(F.Ipc(s.path))
            many[-1].ask("list-methods")
        waiting = F.Ipc(s.path)
        m = json.dumps({"method": "film/busy", "data": {"seconds": 14 if how == "busy" else 1.5}}).encode()
        waiting.s.sendall(struct.pack("=I", len(m)) + m)
        time.sleep(0.3)
        c.sendall(struct.pack("<BxHIIhhHH", 70, 5, window, pen, 10, 10, 100, 100))       # it says something to the compositor first
        time.sleep(0.3)
        if how == "killed":
            os.kill(xwaylands()[0], signal.SIGKILL)
        c.close()
        waiting.read()
        s.ok(f"{how}: (Xwayland has gone)", s.wait(lambda: not xwaylands(), 14), str(xwaylands()))
        s.wait(lambda: False, 0.5)
        wrong = strangers(wayfire)
        s.ok(f"{how}: the compositor waits for its own files only", not wrong, str(wrong))
    for c in many:
        c.s.close()
    c, _window, _pen = x_program(display)
    s.ok("and X11 programs come as ever", s.wait(lambda: any(v["pid"] == os.getpid() and v["type"] == "toplevel" for v in s.ipc.ask("window-rules/list-views")) or xwaylands(), 5))
    c.close()
    stands(s, "windows open as ever")


def xwayland_dies_at_once(s):
    """Xwayland is killed right after its start, before and after it is ready: the next X11 program has its window all the same,
    a few seconds later, on the same display."""
    display = s.ipc.ask("stipc/get_xwayland_display")["display"]
    for after in (0.03, 1.0, 0.0):
        try:
            c = socket.socket(socket.AF_UNIX)
            c.settimeout(30)
            c.connect("/tmp/.X11-unix/X" + display.split(":")[1].split(".")[0])
            c.sendall(b"l")                 # (somebody is there)
        except OSError:
            c = None
        s.ok(f"{after}: it starts", s.wait(xwaylands, 5))
        s.wait(lambda: False, after)
        for pid in xwaylands():
            os.kill(pid, signal.SIGKILL)
        s.wait(lambda: False, 1)
        if c:
            c.close()

        def greeted():
            try:
                greeted.program = x_program(display)
            except OSError:
                time.sleep(0.5)
                return False
            return True
        s.ok(f"{after}: the next one has its window", s.wait(greeted, 32) and bool(xwaylands()))
        s.ok(f"{after}: on the same display", s.ipc.ask("stipc/get_xwayland_display")["display"] == display)
        for _ in range(3):
            s.ipc.ask("window-rules/list-views")
        greeted.program[0].close()
        s.wait(lambda: not xwaylands(), 14)         # (it ends by itself, and is wanted again)
    stands(s, "windows open as ever")


ENDS = [closed_menu, menus_never_shown, menu_in_a_menu, half_a_window, before_the_beginning, moved_before_the_beginning, each_others_parent, no_room, fill_the_other_screen, opening_as_the_screen_goes, the_other_screen_instead, a_pen_comes_near, locked_while_the_screen_goes, odd_requests, types_at_once, x_hides_and_is_back, xwayland_goes_while_busy, xwayland_dies_at_once, x_dialog_stays_over, x_dialog_before_its_window, x_dialog_called_normal]
