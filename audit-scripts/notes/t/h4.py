from base import *
import threading
def hang():
    a, b = pair(); s = SB+"/ssh.sh"; open(s,"w").write("#!/bin/sh\nsleep 1000\n"); os.chmod(s,0o755)
    git(a.folder,"config","core.sshCommand",s); git(a.folder,"config","ssh.variant","ssh"); git(a.folder,"remote","set-url","origin","git@example.invalid:x/y.git")
    print(sync._run(["fetch","-q","--no-write-fetch-head","origin"], cwd=a.folder, env=a.git.env, timeout=5))
    a.git = sync.Git(a.folder)
    sync.NETWORK_TIMEOUT = 8; w = Window(a.nb(), a.git); w.write(w.nb.page_ids[0], S("x")); t = threading.Thread(target=lambda: print("  pull:", a.git.pull(), a.git.status())); t0=time.time(); t.start()
    worst = 0
    while t.is_alive():
        t1=time.time(); w.write(w.nb.page_ids[0], S("y%d"%int(t1*1000))); assert w.save_now(); worst=max(worst,time.time()-t1); time.sleep(.02)
    print("  %.1f s, slowest save meanwhile %.0f ms" % (time.time()-t0, worst*1000), "left:", os.path.exists(a.git.cut.path), subprocess.run("pgrep -af sleep", shell=True, capture_output=True, text=True).stdout.split("\n")[:4])
def closing():
    "hangs in a fetch, and the person closes Notes: who holds the lock and how long; what a next start says"
case(hang)
