# two.py N DELAY_MS KILL: N callers at once (DELAY apart); KILL = seconds after which the first lock screen is killed (or -)
from lib import *
hold()
N=int(sys.argv[1]); gap=float(sys.argv[2])/1000; kill=sys.argv[3]; rounds=int(sys.argv[4])
mon=subprocess.Popen("exec dbus-monitor \"interface='org.freedesktop.Notifications',member='Notify'\" > /tmp/mon.txt", shell=True, start_new_session=True)
def held():
    import fcntl
    try:
        with open(os.environ["XDG_RUNTIME_DIR"]+"/kite/lock-watch.lock","rb") as f: fcntl.flock(f, fcntl.LOCK_SH|fcntl.LOCK_NB)
    except BlockingIOError: return True
    except OSError: pass
    return False
for i in range(rounds):
    m0=open("/tmp/mon.txt").read().count("not locked"); b=time.monotonic(); cs=[]
    for j in range(N):
        cs.append(subprocess.Popen(["kite-lock"],stderr=subprocess.DEVNULL)); time.sleep(gap)
    if kill!="-":
        waitfor(lambda: kinds("--screen"),5,.002); time.sleep(float(kill))
        ps=sorted(kinds("--screen"))[:1]
        for p in ps: os.kill(p,9)
    rcs=[]; early=0
    for c in cs:
        try: rcs.append(c.wait(60))
        except subprocess.TimeoutExpired: rcs.append("never")
    t=time.monotonic()-b; op=openp(); time.sleep(1.5)
    s=state(); s["held"]=held(); said=open("/tmp/mon.txt").read().count("not locked")-m0
    u=unlock(); time.sleep(.5); left=dict(procs()); op2=openp()
    # a lock screen that comes back after the unlock?
    time.sleep(1.5); back=not openp()
    if back: unlock()
    print(i,"rc",rcs,"%.2f"%t,"open=%s"%op,s,"said",said,"unl",u,"left",sorted(left.values()),"openafter",op2,"BACK" if back else "",flush=True)
    waitfor(lambda: not procs(),20,.2)
mon.kill()
