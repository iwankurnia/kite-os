from base import *
import threading
def wait_block():
    "how long the window's thread waits while git merges 60 pages written on by both (add a page, close)"
    a, b = pair(); n = a.nb(); ids=[n.add_page(items=[S("s%d"%k) for k in range(20)]) for _ in range(60) for k in [1]]; a.go(); b.go()
    m = b.nb()
    for p in ids: add(m, p, S("b"+p))
    b.go(); n = a.nb(); w = Window(n, a.git)
    for p in ids: w.write(p, S("a"+p))
    w.save_now(); a.git.commit([a.path], "x")
    t = threading.Thread(target=lambda: print("pull", a.git.pull()["ok"])); t0=time.time(); t.start()
    while not (os.path.exists(a.git.cut.path) and os.path.getsize(a.git.cut.path)): time.sleep(.005)
    t1=time.time(); w.write(ids[0], S("z")); w.add_page(); print("add a page waited %.1f s" % (time.time()-t1)); t.join(); print("pull took %.1f"%(time.time()-t0), show(a)[1][0][0])
case(wait_block)
