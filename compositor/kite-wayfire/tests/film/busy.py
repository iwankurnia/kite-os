"""The pointer while an app is being opened (kite-busy, patches/wayfire/40)."""
import re
import subprocess
import time

import numpy as np

import puppet as P
from film import H, S, W

RED, GREEN, BLUE = (200, 40, 40), (40, 160, 60), (50, 80, 200)


def busy_pointer(s):
    """Arrow, ring, arrow; over programs' own pointers, which are kept; never one that was hidden."""
    ask = s.ipc.ask
    ask("wayfire/set-config-options", **{"input/cursor_theme": "Adwaita"})
    c = s.c

    def face():
        s.film("-").step(keep=False)
        p = ask("film/pointer")
        return np.array(p["pixels"], np.uint32).reshape(p["height"], p["width"]) if p["seen"] else None

    def same(a, b):
        return (a is None and b is None) or (a is not None and b is not None and a.shape == b.shape and bool((a == b).all()))

    def rests(seconds=0.25):
        s.wait(lambda: False, seconds)
        return face()

    def is_ring(p):
        return p is not None and not any(same(p, q) for q in plain)

    def turns(seconds=0.5):
        """How many pictures there were, and whether each was the ring's."""
        seen, end = [], time.monotonic() + seconds
        while time.monotonic() < end:
            p = face()
            if not seen or not same(p, seen[-1]):
                seen.append(p)
        return len(seen), all(is_ring(p) for p in seen)

    def busy():
        return ask("kite-busy/state")["busy"]

    def begin(app="app", **more):
        return ask("kite-busy/begin", app=app, **more)["token"]

    ask("stipc/move_cursor", x=W // 2, y=H - 100)
    s.settle()
    arrow = rests()
    plain = [arrow]
    s.ok("(an arrow)", arrow is not None and arrow.any())

    # An app that takes its time
    begin("org.example.App.desktop", ids=["thing"])
    s.ok("not at once", same(face(), arrow) and not busy())
    time.sleep(0.25)
    n, all_ring = turns()
    s.ok("then the arrow with the ring, and it turns", busy() and all_ring and n >= 4, f"{busy()} {n} {all_ring}")
    s.window("another", RED, (60, 60, 300, 200))
    s.ok("another app's window changes nothing", busy() and is_ring(face()))
    s.window("thing", BLUE, (400, 300, 400, 200), app_id="Thing")
    s.ok("its window is there: the arrow", not busy() and same(rests(0.1), arrow))
    begin("quick")
    s.window("quick", GREEN, (900, 60, 200, 200), app_id="quick")
    s.ok("a quick one never shows it", not ask("kite-busy/state")["starts"])

    # Over windows that have pointers of their own
    own, other = P.plain(24, 24, (10, 200, 10)), P.plain(24, 24, (200, 10, 200))
    ask("stipc/move_cursor", x=500, y=400)
    s.settle()
    c.sync()
    c.look(own)
    text = rests(0.1)
    plain.append(text)
    s.ok("(a pointer of a program's own)", not same(text, arrow) and text is not None)
    begin("slow")
    time.sleep(0.2)
    s.ok("the ring over a text field", turns(0.3)[1])
    c.look(other)
    plain.append(np.full_like(text, 0xffc80ac8))
    n, all_ring = turns(0.3)
    s.ok("which wishes for another one meanwhile: still the ring", all_ring and n >= 3, f"{n} {all_ring}")
    pictures = set()
    end = time.monotonic() + 0.7
    clean = True
    while time.monotonic() < end:               # as some games and drawing programs do
        c.look(own)
        p = face()
        clean = clean and is_ring(p)
        pictures.add(p.tobytes())
    s.ok("over one that sets its pointer with each frame it goes on turning", clean and len(pictures) >= 5, f"{clean} {len(pictures)}")
    c.look(other)
    s.ipc.ask("kite-busy/end", token=ask("kite-busy/state")["starts"][0]["token"])
    s.ok("it did not start: the last wish is there", same(rests(0.1), plain[-1]), "")

    # Hidden: by a program without a picture, with none yet, with one nobody can see
    for how, picture in (("no pointer", None), ("one without a picture", False), ("one that cannot be seen", P.plain(24, 24, (0, 0, 0), 0))):
        c.look(picture)
        hidden = rests(0.1)
        s.ok(f"({how})", hidden is None or not hidden.any())
        token = begin("slow")
        time.sleep(0.2)
        still = [face() for _ in range(6)]
        s.ok(f"{how}: it stays hidden", busy() and all(p is None or not p.any() for p in still))
        c.look(own)
        time.sleep(0.05)
        s.ok(f"{how}: shown again while it opens: the ring", turns(0.15)[1])
        ask("kite-busy/end", token=token)
        s.ok(f"{how}: and then its own", same(rests(0.1), text))
    c.look(own)
    begin("slow")
    time.sleep(0.2)
    c.look(None)
    s.ok("hidden while an app opens: hidden", rests(0.1) is None and busy())
    ask("kite-busy/end", token=ask("kite-busy/state")["starts"][0]["token"])
    s.ok("and after it", rests(0.1) is None)
    c.look(own)

    # Its program ends, and the pointer's picture with it
    begin("slow")
    time.sleep(0.2)
    for old in c.faces:
        old.gone()
    c.faces = []
    s.ok("a picture that is thrown away meanwhile", rests(0.05) is None or is_ring(face()))
    ask("kite-busy/end", token=ask("kite-busy/state")["starts"][0]["token"])
    s.settle()

    # A finger hides it, the mouse shows it
    ask("stipc/move_cursor", x=W // 2, y=H - 100)
    begin("slow")
    ask("stipc/touch", finger=0, x=W // 2, y=H - 100)
    ask("stipc/touch_release", finger=0)
    time.sleep(0.2)
    s.ok("after a finger there is none", busy() and rests(0.05) is None)
    ask("stipc/move_cursor", x=W // 2 + 5, y=H - 100)
    s.ok("the mouse moves: the ring", is_ring(rests(0.1)))

    # A theme without a ring; less motion
    ask("wayfire/set-config-options", **{"kite-animate/reduce_motion": True})
    ask("kite-busy/end", token=ask("kite-busy/state")["starts"][0]["token"])
    begin("slow")
    time.sleep(0.25)
    n, all_ring = turns(0.5)
    s.ok("less motion: the ring stands still", n == 1 and all_ring, f"{n} {all_ring}")
    ask("wayfire/set-config-options", **{"kite-animate/reduce_motion": False})
    ask("kite-busy/end", token=ask("kite-busy/state")["starts"][0]["token"])
    s.ok("(and the arrow)", same(rests(0.1), arrow))
    ask("wayfire/set-config-options", **{"input/cursor_theme": "none"})
    nothing = rests(0.1)
    token = begin("slow")
    time.sleep(0.2)
    s.ok("a theme without one: nothing changes", busy() and same(face(), nothing))
    ask("kite-busy/end", token=token)
    ask("wayfire/set-config-options", **{"input/cursor_theme": "Adwaita"})
    s.ok("(the arrow again)", same(rests(0.1), arrow))
    ask("wayfire/set-config-options", **{"input/cursor_theme": "none"})
    s.park()


def busy_in_the_dark(s):
    """The screen goes dark while the ring turns: the ring goes, too, and its pictures can be thrown away (the theme is read again)."""
    ask = s.ipc.ask
    wayfire = int(subprocess.run(["pgrep", "-x", "wayfire"], capture_output=True, text=True).stdout.split()[0])

    def woken(seconds=2.0):
        def times():
            with open(f"/proc/{wayfire}/status", encoding="ascii") as f:
                return int(re.search(r"^voluntary_ctxt_switches:\s*(\d+)", f.read(), re.M).group(1))
        before = times()
        time.sleep(seconds)
        return (times() - before) / seconds

    def turns(seconds=0.6):
        """Whether the pointer that is seen turns; None: there is none."""
        seen, end = set(), time.monotonic() + seconds
        while time.monotonic() < end:
            p = ask("film/pointer")
            if not p["seen"]:
                return None
            seen.add(tuple(p["pixels"]))
            time.sleep(0.05)
        return len(seen) > 2
    ask("film/end")                             # in real time
    ask("wayfire/set-config-options", **{"input/cursor_theme": "Adwaita"})
    ask("stipc/move_cursor", x=W // 2, y=H // 2)
    try:
        for n in range(3):
            ask("kite-busy/begin", token=f"dark{n}", app="slow", seconds=60)
            time.sleep(0.5)
            s.ok("(it turns)", ask("kite-busy/state")["busy"] and turns() is True)
            ask("kite-power-key/screen-off")
            time.sleep(0.3)
            per = woken()
            if per >= 8:                        # a computer with other work is late with the last of it; a ring goes on for ever
                per = woken(3)
            s.ok("in the dark nothing turns", per < 8, f"{per:.0f} wake-ups a second ({n})")
            if n == 1:                          # what is opened ends in the dark
                ask("kite-busy/end", token=f"dark{n}")
            ask("wayfire/set-config-options", **{"input/cursor_size": 32 if n % 2 == 0 else 24})
            time.sleep(0.4)
            ask("wayfire/set-config-options", **{"idle/dpms_timeout": 500 + n})      # (some other setting)
            ask("kite-power-key/screen-on")
            time.sleep(0.4)
            s.ok("lit again: what is to be seen", turns() is (n != 1), str(n))
            ask("kite-busy/end", token=f"dark{n}")
    finally:
        ask("kite-power-key/screen-on")
        ask("wayfire/set-config-options", **{"input/cursor_theme": "none", "input/cursor_size": 24, "idle/dpms_timeout": -1})
        ask("film/start", dir="")


def busy_ends(s):
    """What ends it, and what does not."""
    ask = s.ipc.ask

    def tokens():
        return [t["token"] for t in ask("kite-busy/state")["starts"]]

    def begin(token, app="app", **more):
        ask("kite-busy/begin", token=token, app=app, **more)
    begin("one", "chat")
    begin("two", "chat")
    begin("three", "mail")
    chat = s.window("chat", BLUE, (300, 200, 400, 300))
    s.ok("two of one app: the older one is done", tokens() == ["two", "three"], str(tokens()))
    s.window("red", RED, (60, 60, 200, 200))
    ask("window-rules/focus-view", id=chat.id)
    s.ok("a window that was there comes to the front", tokens() == ["three"], str(tokens()))
    begin("four", "chat")
    s.c.activation.activate(s.c.token(chat.surface), chat.surface)
    s.settle()
    s.ok("or asks for that", tokens() == ["three"], str(tokens()))

    # put away
    begin("five", "hidden")
    ask("kite-away/expect", app_id="hidden")
    hidden = P.Window(s.c, "hidden", GREEN)
    s.windows["hidden"] = hidden
    s.settle()
    hidden.id = s.view("hidden")["id"]
    s.ok("a window that comes and is away ends nothing", tokens() == ["three", "five"], str(tokens()))
    s.c.activation.activate(s.c.token(hidden.surface), hidden.surface)
    s.settle()
    s.ok("nor when it asks for somebody", tokens() == ["three", "five"], str(tokens()))
    ask("kite-away/bring", view_id=hidden.id)
    s.settle()
    s.ok("brought it does", tokens() == ["three"], str(tokens()))
    ask("kite-away/put", view_id=hidden.id)
    s.settle()
    s.ok("put away: nothing", tokens() == ["three"], str(tokens()))
    ask("kite-busy/end", token="three")
    ask("kite-busy/end", token="three")
    s.ok("ended twice", tokens() == [])

    # its process
    import os
    begin("mine", "wrapper")
    ask("kite-busy/process", token="mine", pid=os.getppid())
    s.window("real", GREEN, app_id="Something.Else")
    s.ok("a window of a process that it has begun", tokens() == [], str(tokens()))
    p = subprocess.Popen(["sleep", "60"])
    begin("dies", "wrapper")
    ask("kite-busy/process", token="dies", pid=p.pid)
    s.wait(lambda: False, 0.4)
    s.ok("(it runs)", tokens() == ["dies"] and ask("kite-busy/state")["busy"])
    p.kill()
    p.wait()
    s.wait(lambda: False, 0.5)
    s.ok("it has ended: a little longer", tokens() == ["dies"])
    s.ok("and no more", s.wait(lambda: not tokens(), 2.0))
    p = subprocess.Popen(["sleep", "60"])
    begin("again", "something.else")
    ask("kite-busy/process", token="again", pid=p.pid)
    s.wait(lambda: False, 0.3)
    p.kill()
    p.wait()
    s.ok("it has ended, and a window of its app is in front: at once", s.wait(lambda: not tokens(), 0.5))
    begin("icon", "wrapper")
    ask("kite-busy/process", token="icon", pid=os.getpid())
    ask("kite-busy/tray", pid=1)
    s.wait(lambda: False, 1)
    ask("kite-busy/tray", pid=os.getpid())
    s.ok("an icon in the tray: it goes on", tokens() == ["icon"])
    s.ok("for five seconds, not ten", s.wait(lambda: not tokens(), 5))
    begin("gone", "wrapper")
    ask("kite-busy/process", token="gone", pid=p.pid)
    s.ok("one that has ended already", s.wait(lambda: not tokens(), 2.5))
    begin("long", "x", seconds=1)
    s.ok("too long", s.wait(lambda: not tokens(), 1.6))

    # the lock screen
    begin("locked", "x")
    s.wait(lambda: False, 0.2)
    s.c.lock()
    s.c.lock_page.draw(P.plain(W, H, GREEN))
    s.wait(lambda: s.c.locked)
    s.ok("the lock screen ends it", tokens() == [] and not ask("kite-busy/state")["busy"], str(tokens()))
    begin("behind", "x")
    s.ok("and nothing is opened behind it", tokens() == [])
    s.c.unlock()
    s.settle()

    for method, data in (("begin", {}), ("begin", dict(app=3)), ("begin", dict(app="x", ids=[1])), ("begin", dict(app="x", ids=["y"] * 99)),
                         ("process", dict(token="x")), ("process", dict(token="x", pid=-1)), ("end", {}), ("tray", dict(pid="x"))):
        try:
            ask("kite-busy/" + method, **data)
            s.ok(f"{method} {data} is refused", False)
        except RuntimeError:
            pass
    ask("kite-busy/process", token="nobody", pid=2 ** 40)

    # the plug-in goes while it is busy
    begin("left", "x")
    s.wait(lambda: False, 0.2)
    plugins = ask("wayfire/get-config-option", option="core/plugins")["value"]
    ask("wayfire/set-config-options", **{"core/plugins": plugins.replace(" kite-busy", "")})
    s.ok("without the plug-in there is nothing to ask", s.wait(lambda: "kite-busy/begin" not in ask("list-methods")["methods"]))
    ask("wayfire/set-config-options", **{"core/plugins": plugins})
    s.ok("and with it again nothing is left", s.wait(lambda: "kite-busy/begin" in ask("list-methods")["methods"]) and tokens() == [])


def anything(s, r, w):
    """An app is opened, or not any more, and the pointer wished for by whoever has it. Refused is an answer too."""
    word, name = f"any{r.randrange(4)}", w.name if w else "nobody"
    method, data = r.choice([("begin", dict(token=word, app=r.choice([name, "nobody"]), seconds=r.choice([1, 5]))),
                             ("begin", dict(token=word, app=name)), ("end", dict(token=word)), ("process", dict(token=word, pid=r.choice([1, 2, 99999])))])
    try:
        s.ipc.ask("kite-busy/" + method, **data)
    except RuntimeError:
        pass
    if s.c.entered is not None and r.random() < 0.6:
        s.c.look(r.choice([None, False, P.plain(24, 24, (r.randrange(256), 9, 9)), P.plain(24, 24, (0, 0, 0), 0)]))
    faces = getattr(s.c, "faces", [])
    if faces and r.random() < 0.3:
        faces.pop(r.randrange(len(faces))).gone()


SCENES = [busy_pointer, busy_in_the_dark, busy_ends]
