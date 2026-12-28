# faults on purpose in the lock screen: A26=WORD
import os, sys
w = os.environ.get("A26", "")
if w and len(sys.argv) == 0 or w: 
    try: args = open("/proc/self/cmdline").read().split("\0")
    except OSError: args = []
    if "--screen" in args and args[1].endswith("kite-lock"):
        import signal, time
        sys.path.insert(0, "/usr/lib/kite/shell")
        n = 1; f = os.environ.get("A26N")          # only the first A26N lock screens
        c = "/tmp/a26count"
        try: n = int(open(c).read()) + 1
        except (OSError, ValueError): pass
        open(c, "w").write(str(n))
        if not f or n <= int(f):
            from kitelock import covered, system
            def die(*a, **k): os.kill(os.getpid(), signal.SIGKILL)
            def raise_(*a, **k): raise RuntimeError("on purpose")
            def hang(*a, **k): time.sleep(1e6)
            def sync():
                import gi; gi.require_version("Gdk","3.0")
                from gi.repository import Gdk; Gdk.Display.get_default().sync()
            def fl():
                import gi; gi.require_version("Gdk","3.0")
                from gi.repository import Gdk; Gdk.Display.get_default().flush(); time.sleep(.2)
            if w == "flush-die": system.Battery.start = lambda *a: (fl(), die())
            if w in ("hang-in-picture", "die-in-picture"):
                from kitelock import wallpaper
                old, bad = wallpaper.sharp, hang if w[0] == "h" else die
                wallpaper.sharp = lambda path, *a: bad() if path else old(path, *a)
            if w.startswith("slow="): 
                old = system.Battery.start; system.Battery.start = lambda self, *a: (time.sleep(float(w[5:])), old(self, *a))[1]
            if w.startswith("sslow="):
                old2 = system.Battery.start; system.Battery.start = lambda self, *a: (sync(), time.sleep(float(w[6:])), old2(self, *a))[2]
            if w.startswith("late="):          # dies so long after it can be seen
                from kitelock import covered as c2
                import threading
                threading.Timer(float(w[5:]), die).start()
            if w == "sync-die": system.Battery.start = lambda *a: (sync(), die())
            if w == "sync-raise": system.Battery.start = lambda *a: (sync(), raise_())
            if w == "sync-hang": system.Battery.start = lambda *a: (sync(), hang())
            if w == "die-after-lock": system.Battery.start = die              # lock asked for, "locked" not heard
            if w == "raise-after-lock": system.Battery.start = raise_
            if w == "hang-after-lock": system.Battery.start = hang
            if w == "hang-after-held": covered.Covered.locked = hang
            if w == "die-after-held": covered.Covered.locked = die
            if w == "die-at-start": die()
            if w == "stop-self": os.kill(os.getpid(), signal.SIGSTOP)
