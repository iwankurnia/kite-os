# a computer that is N times slower for the lock page: it runs 5 ms, then stands (N-1)*5 ms
from lib import *
import threading
for n in map(int,sys.argv[1:]):
    stop=[0]
    def thr():
        while not stop[0]:
            ps=kinds("--screen"); t=time.monotonic()+.5
            while ps and time.monotonic()<t:
                try:
                    for p in ps: os.kill(p,19)
                    time.sleep(.005*(n-1))
                    for p in ps: os.kill(p,18)
                    time.sleep(.005)
                except OSError: break
            if not ps: time.sleep(.01)
    T=threading.Thread(target=thr); T.start(); b=time.monotonic(); rc=subprocess.run(["kite-lock"],stderr=subprocess.DEVNULL).returncode; d=time.monotonic()-b; o=openp(); stop[0]=1; T.join(); [os.kill(p,18) for p in kinds("--screen")]; print("%d times slower: rc %d after %.1f s, open %s"%(n,rc,d,o),state(),flush=True)
    if not openp(): unlock()
    waitfor(lambda: not procs(),10)
