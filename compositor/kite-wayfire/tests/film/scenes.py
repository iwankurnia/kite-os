#!/usr/bin/env python3
"""Films KiteOS's desktop and checks it by numbers: movements do not jump, begin
and end exactly on the desktop, and what is behind something never shows; and
what the compositor promises beside that (the lock screen, a dark screen, X11
windows, the on-screen keyboard's news).

    scenes.py OUT [NAME ...]      in a running Wayfire (run.sh); NAME*30: thirty times
"""
import os
import subprocess
import sys
import time
import traceback

import film as F
import puppet as P
from film import H, S, W, bounds, differs, share

sys.path.insert(0, "/usr/lib/kite/shell")
RED, GREEN, BLUE, GREY = (200, 40, 40), (40, 160, 60), (50, 80, 200), (70, 70, 74)
PLAIN = (27, 42, 58)            # [core] background_color, and kitelock.ui.PLAIN
BAR = 48
CLOSE = 1.0 / S + 0.01          # one pixel of the screen


class Stage:
    """The desktop: a wallpaper and a taskbar; windows as asked."""

    def __init__(self, out):
        self.out = out
        self.path = os.environ["WAYFIRE_SOCKET"]
        self.ipc = F.Ipc(self.path)
        self.ipc.ask("film/start", dir="")
        self.ipc.ask("stipc/move_cursor", x=W - 2, y=2)         # (makes stipc's devices known)
        self.c = P.Client(out)
        self.checks, self.bad, self.scene = 0, [], ""
        self.paper = P.Layer(self.c, "wallpaper", "background")
        self.paper.draw(P.wallpaper(W, H))
        self.bar = P.Layer(self.c, "kite-panel-stand-in", "top", size=(0, BAR), anchor=2 | 4 | 8, zone=BAR)
        self.bar.draw(P.plain(W, BAR, GREY))
        self.windows = {}

    def film(self, name):
        return F.Film(self.ipc, self.out, name)

    def ok(self, what, true, note=""):
        self.checks += 1
        if not true:
            self.bad.append(f"{self.scene}: {what} {note}")
            print(f"FAIL {self.scene}: {what} {note}", flush=True)
        return true

    def window(self, name, rgb, place=None, **more):
        """A window, open and still. PLACE: x, y, width, height."""
        w = P.Window(self.c, name, rgb, **more)
        self.windows[name] = w
        self.settle()
        w.id = self.view(name)["id"]
        if place:
            x, y, width, height = place
            self.ipc.ask("window-rules/configure-view", id=w.id, geometry=dict(x=x, y=y, width=width, height=height))
            self.settle()
        return w

    def view(self, title):
        return next((v for v in self.ipc.ask("window-rules/list-views") if v["title"] == title), None)

    def answer(self):
        """Every window draws what it was asked for."""
        for w in list(self.windows.values()):
            w.answer()

    def settle(self, n=120):
        f = self.film("-")
        for i in range(n):
            f.step(keep=False)
            time.sleep(0.004)       # Wayfire's own timers run on the real clock
            self.answer()
            if i > 8 and not any(f.painted[-4:]):
                break

    def wait(self, until, seconds=3.0):
        """In real time, with frames."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.film("-").step(keep=False)
            self.answer()
            if until():
                return True
            time.sleep(0.01)
        return False

    def reset(self):
        for w in list(self.windows.values()):
            w.gone()
        self.windows = {}
        self.settle()

    def desktop(self, x):
        self.ipc.ask("vswitch/set-workspace", x=x, y=0, **{"output-id": self.ipc.ask("window-rules/list-outputs")[0]["id"]})

    def picture(self):
        """The screen as it is, still."""
        self.c.sync()
        return self.film("-").step()

    def even(self, what, values, most):
        """No jump: from frame to frame it moves by at most MOST more or less than the frame before."""
        steps = [b - a for a, b in zip(values, values[1:])]
        jumps = [(i + 1, round(b - a, 2)) for i, (a, b) in enumerate(zip(steps, steps[1:])) if abs(b - a) > most]
        self.ok(f"{what} without a jump", not jumps, f"{jumps[:4]} of {[round(v, 1) for v in values]}")


def beside(a, b, by=CLOSE):
    return a is not None and b is not None and all(abs(p - q) <= by for p, q in zip(a, b))


# ------------------------------------------------------------------ scenes --

def locked(s):
    """The lock screen's one picture is there at once, and nothing of the desktop before, between or after."""
    s.window("red", RED, (100, 100, 480, 320))
    s.c.lock()                          # it has asked for its surface and drawn nothing
    s.wait(lambda: s.c.locked)
    f = s.film("locked")
    f.step(3)
    s.ok("locked before it has drawn: the plain colour, no desktop", share(f.frames[-1], PLAIN, 3) > 0.999, str(share(f.frames[-1], PLAIN, 3)))
    s.c.lock_page.draw(P.plain(W, H, BLUE))
    f.mark("drawn")
    f.step(2)
    s.ok("its first picture is there at once", share(f.frames[-1], BLUE, 3) > 0.999, str(share(f.frames[-1], BLUE, 3)))
    s.c.unlock()
    f.mark("unlocked")
    f.step(3)
    s.ok("and the desktop after it", bounds(f.frames[-1], RED) is not None)
    f.sheet()


def lock_page_dies(s):
    """It is killed: the plain colour, and nobody reaches the desktop until the next one is there and unlocks."""
    w = s.window("red", RED, (100, 100, 480, 320))
    before = s.picture()
    p = subprocess.Popen([sys.executable, "-B", os.path.join(os.path.dirname(os.path.abspath(__file__)), "locker.py"), s.out],
                         stdout=subprocess.PIPE, text=True)
    try:
        s.wait(lambda: share(s.picture(), BLUE, 3) > 0.99, 10)
        s.ok("another program's lock screen", share(s.picture(), BLUE, 3) > 0.999)
    finally:
        p.kill()
        p.wait()
    f = s.film("lock-dies")
    for _ in range(12):
        f.step()
        time.sleep(0.02)
    s.ok("no frame of the desktop", all(bounds(i, RED) is None for i in f.frames))
    s.ok("the plain colour alone", share(f.frames[-1], PLAIN, 3) > 0.999, str(share(f.frames[-1], PLAIN, 3)))
    s.c.keys.clear()
    s.c.presses.clear()
    s.ipc.ask("stipc/move_cursor", x=300, y=300)
    for state in ("press", "release"):
        s.ipc.ask("stipc/feed_button", combo="BTN_LEFT", mode=state)
    for state in (True, False):
        s.ipc.ask("stipc/feed_key", key="KEY_A", state=state)
    s.c.sync()
    s.ok("no key and no click gets through", not s.c.keys and not s.c.presses and s.c.focus is None,
         f"{s.c.keys} {s.c.presses} {s.c.focus}")
    s.c.lock()
    s.c.lock_page.draw(P.plain(W, H, GREEN))
    s.wait(lambda: s.c.locked)
    f.step(2)
    s.ok("the next lock screen is seen", share(f.frames[-1], GREEN, 3) > 0.999, str(share(f.frames[-1], GREEN, 3)))
    f.sheet()
    s.c.unlock()
    s.settle()
    s.ipc.ask("stipc/move_cursor", x=W - 2, y=2)
    s.settle()
    s.ok("unlocked, the desktop is as it was", differs(s.picture(), before)[0] <= 2, str(differs(s.picture(), before)))
    s.ok("the window has the keyboard again", s.c.focus == w.name, str(s.c.focus))


def dark_screen(s):
    """What keeps the screen awake and what does not: only somebody at the computer lights a dark screen."""
    w = s.window("red", RED)

    def dark():
        return s.ipc.ask("kite-power-key/state")["screen_off"]

    def key(name="KEY_A"):
        for state in (True, False):
            s.ipc.ask("stipc/feed_key", key=name, state=state)

    def idle(seconds):
        s.ipc.ask("wayfire/set-config-options", **{"idle/dpms_timeout": seconds})
    try:
        idle(1)
        s.ok("dark in its time", s.wait(dark))
        video = s.c.inhibitors.create_inhibitor(w.surface)
        s.c.sync()
        s.ok("a video that begins in the dark leaves it dark", dark())
        key()
        s.ok("a key lights it all the same", not dark())
        s.ok("and it stays lit while the video is on", not s.wait(dark, 1.6))
        video.destroy()
        s.c.sync()
        s.ok("dark in its time after the video", s.wait(dark))
        video = s.c.inhibitors.create_inhibitor(w.surface)
        s.c.sync()
        video.destroy()
        s.c.sync()
        s.ok("a video that ends in the dark lights nothing", dark())
        idle(2)
        s.ok("nor does another time", dark())
        key("KEY_POWER")
        s.ok("the power button lights it", not dark())
        idle(-1)
        s.ipc.ask("kite-power-key/screen-off")
        s.ok("off by the button", dark())
        time.sleep(0.4)
        video = s.c.inhibitors.create_inhibitor(w.surface)
        s.c.sync()
        key("KEY_POWER")
        s.ok("and on by it, whatever keeps the screen awake", not dark())
        video.destroy()
    finally:
        idle(-1)
        s.ipc.ask("kite-power-key/screen-on")


def field_kinds(s):
    """KiteOS's on-screen keyboard hears with the field what it is for."""
    from kiteshell import oskwl
    s.window("red", RED)
    heard = []
    k = oskwl.ImeClient(lambda hint, purpose: heard.append(("field", purpose)), lambda: heard.append(("left",)))
    k.on_content = lambda hint, purpose: heard.append(("kind", purpose, hint))
    try:
        def listen():
            k.lib.wl_display_roundtrip(k.display)
            now, heard[:] = heard[:], []
            return now
        listen()
        s.c.sync()
        s.c.enter_field(2)              # digits
        got = listen()
        s.ok("a field for digits says so at once", got[:1] == [("field", 0)] and got[-1] == ("kind", 2, 0), str(got))
        s.c.leave_field()
        s.c.enter_field(8, 0x40)        # a password, hidden
        got = listen()
        s.ok("so does the next one", got[-1] == ("kind", 8, 0x40), str(got))
        k.close()                       # the keyboard is restarted: it hears of the field that has the focus
        k = oskwl.ImeClient(lambda hint, purpose: heard.append(("field", purpose)), lambda: None)
        k.on_content = lambda hint, purpose: heard.append(("kind", purpose, hint))
        got = listen()
        s.ok("a keyboard that starts later as well", k.purpose == 8 or got[-1:] == [("kind", 8, 0x40)], f"{k.purpose} {got}")
        s.c.leave_field()
    finally:
        k.close()


X_ONCE = """
import ctypes, ctypes.util, sys, time
X = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
X.XOpenDisplay.restype = ctypes.c_void_p
X.XCreateSimpleWindow.restype = ctypes.c_ulong
X.XCreateSimpleWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong] + [ctypes.c_int] * 2 + [ctypes.c_uint] * 3 + [ctypes.c_ulong] * 2
for f in (X.XMapWindow, X.XDefaultRootWindow, X.XFlush, X.XSync, X.XStoreName, X.XClearWindow): f.argtypes = [ctypes.c_void_p]
X.XDefaultRootWindow.restype = ctypes.c_ulong
X.XMapWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
X.XStoreName.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_char_p]
d = X.XOpenDisplay(None)
w = X.XCreateSimpleWindow(d, X.XDefaultRootWindow(d), 0, 0, 300, 200, 0, 0, 0x3250c8)   # a background and nothing more
X.XStoreName(d, w, b"once")
X.XMapWindow(d, w)
X.XFlush(d)
print("there", flush=True)
sys.stdin.readline()
"""


def x_draws_once(s):
    """An X11 program that draws once is seen, however its picture and its announcement cross."""
    display = s.ipc.ask("stipc/get_xwayland_display")["display"]
    seen, n = 0, 12
    for _ in range(n):
        p = subprocess.Popen([sys.executable, "-c", X_ONCE], env=dict(os.environ, DISPLAY=display), text=True,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        try:
            p.stdout.readline()
            seen += s.wait(lambda: s.view("once") is not None and share(s.picture(), BLUE, 6) > 0.02)
        finally:
            p.kill()
            p.wait()
        s.wait(lambda: s.view("once") is None)
    s.ok("seen each time", seen == n, f"{seen} of {n}")


GLOBALS = """
from pywayland.client import Display
names = []
d = Display()
d.connect()
d.get_registry().dispatcher["global"] = lambda r, name, interface, version: names.append(interface)
d.roundtrip()
print(" ".join(names))
"""


def sandboxed(s):
    """A program in a sandbox made as Flatpak makes it is not shown what is for the shell, the lock screen and the portals."""
    def ask(*sandbox):
        out = subprocess.run([*sandbox, sys.executable, "-B", "-c", GLOBALS], capture_output=True, text=True)
        s.ok("the program ran", out.returncode == 0, out.stderr[-400:])
        return set(out.stdout.split())
    private = ("zwlr_", "zwf_", "ext_session_lock", "zwp_virtual_keyboard", "zwp_input_method", "zwp_input_panel")
    free = ask()
    s.ok("a program of the session is shown all", sum(n.startswith(private) for n in free) >= 8, str(sorted(free)))
    run = os.environ["XDG_RUNTIME_DIR"]
    with open(os.path.join(s.out, "flatpak-info"), "w") as f:
        f.write("[Application]\nname=org.example.App\n")
    shut = ask("bwrap", "--unshare-user", "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64", "--symlink", "usr/bin", "/bin",
               "--proc", "/proc", "--ro-bind", run, run, "--ro-bind", os.path.join(s.out, "flatpak-info"), "/.flatpak-info")
    s.ok("one in a sandbox nothing of that", not any(n.startswith(private) for n in shut), str(sorted(shut)))
    s.ok("and all the rest", {n for n in free if not n.startswith(private)} == shut, str(sorted(free ^ shut)))
    s.ok("what an app needs is there", {"xdg_wm_base", "wl_seat", "zwp_text_input_manager_v3", "zwp_idle_inhibit_manager_v1"} <= shut)


def minimised_video(s):
    """Who keeps the screen on does so while its window can be seen."""
    w = s.window("red", RED, (100, 100, 480, 320))

    def dark():
        return s.ipc.ask("kite-power-key/state")["screen_off"]

    def goes_dark():
        s.ipc.ask("kite-power-key/screen-on")
        s.ipc.ask("wayfire/set-config-options", **{"idle/dpms_timeout": 1})
        try:
            return s.wait(dark, 1.8)
        finally:
            s.ipc.ask("wayfire/set-config-options", **{"idle/dpms_timeout": -1})
            s.ipc.ask("kite-power-key/screen-on")
    s.ipc.ask("kite-overview/desktops", names=["One", "Two"])
    s.settle()
    s.c.inhibitors.create_inhibitor(w.surface)
    s.c.sync()
    s.ok("a video that is seen keeps the screen on", not goes_dark())
    s.ipc.ask("wm-actions/set-minimized", view_id=w.id, state=True)
    s.settle()
    s.ok("minimised it does not", goes_dark())
    s.ipc.ask("wm-actions/set-minimized", view_id=w.id, state=False)
    s.settle()
    s.ok("back again it does", not goes_dark())
    s.desktop(1)
    s.settle()
    s.ok("on another desktop it does not", goes_dark())
    s.desktop(0)
    s.settle()
    s.ok("on this one again it does", not goes_dark())
    free = s.c.compositor.create_surface()
    s.c.inhibitors.create_inhibitor(free)
    s.windows.pop("red").gone()
    s.settle()
    s.ok("one that belongs to no window (kite-powerd's) always", not goes_dark())
    free.destroy()
    s.c.sync()
    s.ok("and nothing is left over", goes_dark())
    s.ipc.ask("kite-overview/desktops", names=["One"])


def slow_answer(s):
    """A program that needs 0.3 s to draw the size it was asked for gets that size, and is not asked for the old one again."""
    w = s.window("red", RED, (100, 100, 600, 500))
    s.ok("it has its place", w.drawn == (600, 500), str(w.drawn))
    s.windows.pop("red")                    # nobody answers for it
    w.asked.clear()
    s.ipc.ask("window-rules/configure-view", id=w.id, geometry=dict(x=100, y=100, width=600, height=300))
    for i in range(6):
        s.wait(lambda: False, 0.05)
        s.c.sync()
        if i == 2:
            w.surface.damage_buffer(0, 0, 10, 10)       # a frame that was on its way, at the old size
            w.surface.commit()
    w.answer()
    s.windows["red"] = w
    s.settle()
    s.ok("asked for the new size alone", {a[1] for a in w.asked} == {300}, str(w.asked))
    g = s.view("red")["geometry"]
    s.ok("and it has it", (g["width"], g["height"]) == (600, 300), str(g))


def copies_wait(s):
    """A window that goes on drawing while the screen is dark: the driver does not collect its pictures."""
    pid = subprocess.run(["pgrep", "-x", "wayfire"], capture_output=True, text=True).stdout.split()[0]

    def memory():
        """MB of the compositor's own and, where the driver says so, the graphics chip's for it."""
        total, seen = 0, set()
        with open(f"/proc/{pid}/statm") as f:
            total += int(f.read().split()[1]) * 4096
        for fd in os.listdir(f"/proc/{pid}/fdinfo"):
            try:
                with open(f"/proc/{pid}/fdinfo/{fd}") as f:
                    info = dict(line.split(":", 1) for line in f.read().splitlines() if ":" in line)
            except OSError:
                continue
            if info.get("drm-client-id") not in seen | {None}:
                seen.add(info["drm-client-id"])
                total += sum(int(v.split()[0]) * 1024 for k, v in info.items() if k.startswith("drm-total") and v.strip().endswith("KiB"))
        return total / 1e6
    w = s.window("red", RED, (0, 0, W, H - BAR))
    pictures = [P.app(*w.drawn, (r, 40, 40)) for r in (200, 210)]
    for i in range(20):
        w.draw(pictures[i % 2])
    s.settle()
    s.ipc.ask("kite-power-key/screen-off")
    try:
        before, most = memory(), 0
        for i in range(400):
            w.draw(pictures[i % 2])
            most = max(most, memory()) if i % 20 == 0 else most
        print(f"     {before:.0f} MB, at most {most:.0f} while it drew 400 pictures in the dark")
        s.ok("the memory stays", most - before < 120, f"{before:.0f} MB, then {most:.0f}")
    finally:
        s.ipc.ask("kite-power-key/screen-on")


SCENES = [slow_answer, minimised_video, copies_wait, sandboxed, locked, lock_page_dies, dark_screen, field_kinds, x_draws_once]


def quiet(e):
    # pywayland complains of every event for a surface the test has destroyed.
    if "may already be destroyed" not in str(e.exc_value):
        sys.__unraisablehook__(e)


def main():
    out, only = sys.argv[1], sys.argv[2:]
    sys.unraisablehook = quiet
    s = Stage(out)
    s.settle()
    often = {o.split("*")[0]: int(o.split("*")[1]) for o in only if "*" in o}
    only = [o.split("*")[0] for o in only]
    for scene in [scene for scene in SCENES for _ in range(often.get(scene.__name__, 1))]:
        if only and scene.__name__ not in only:
            continue
        s.scene = scene.__name__
        began, before = time.time(), len(s.bad)
        try:
            s.reset()
            scene(s)
        except EOFError as e:
            s.bad.append(f"{s.scene}: {e}")
            print("FAIL", s.scene, e, flush=True)
            break
        except Exception:
            s.bad.append(f"{s.scene}: stopped")
            traceback.print_exc(limit=-4)
        print(f"{'ok  ' if len(s.bad) == before else 'BAD '} {s.scene} ({time.time() - began:.1f} s)", flush=True)
    print(f"{s.checks} checks, {len(s.bad)} failed", flush=True)
    sys.stdout.flush()
    os._exit(1 if s.bad or not s.checks else 0)     # pywayland's own tidying up can crash


if __name__ == "__main__":
    main()
