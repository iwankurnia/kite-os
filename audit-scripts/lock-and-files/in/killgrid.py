from lib import *
# killgrid.py WHAT SIG COUNT T0 T1 STEP
what, sig, count = sys.argv[1], getattr(signal, "SIG"+sys.argv[2]), int(sys.argv[3])
t0,t1,st = map(float, sys.argv[4:7])
hold(); sys.stdout=open('/a26/'+sys.argv[7],'w',1); bad=0; n=0; T=t0
mon=subprocess.Popen("dbus-monitor \"interface='org.freedesktop.Notifications',member='Notify'\" > /tmp/mon.txt", shell=True, start_new_session=True)
time.sleep(.5)
while T<=t1:
    n+=1; m0=open("/tmp/mon.txt").read().count("not locked")
    b=time.monotonic(); c=subprocess.Popen(["kite-lock"]); k=0; killed=[]; last=None
    while k<count and time.monotonic()-b<T+25:
        wait=T if k==0 else 0
        if time.monotonic()-b<T: time.sleep(.002); continue
        ps=[p for p,w in procs().items() if (w in ("--screen","--watch") if what=="both" else w=={"screen":"--screen","watch":"--watch"}[what]) and p not in killed]
        if not ps: time.sleep(.003); continue
        if k and time.monotonic()-seen<T:
            time.sleep(.002); continue
        for p in ps:
            try: os.kill(p,sig)
            except OSError: pass
            killed.append(p)
        k+=1; seen=time.monotonic()
        # next one: T after it appears
        if k<count:
            waitfor(lambda:[p for p,w in procs().items() if w=="--screen" and p not in killed],12,.003); seen=time.monotonic()
    try: rc=c.wait(60)
    except subprocess.TimeoutExpired: rc="never"
    dt=time.monotonic()-b; op=openp()
    # finally locked, with a page
    f=waitfor(lambda: noted() and kinds("--screen") and not openp(), 14, .2); s=state()
    said=open("/tmp/mon.txt").read().count("not locked")-m0
    u=unlock() if noted() or kinds("--screen") else None
    waitfor(lambda: not procs(), 5, .1)
    note=[]
    if rc==0 and op: note.append("COVERED-BUT-OPEN")
    if f is None: note.append("NOT LOCKED IN THE END")
    if f is not None and not u: note.append("NOT UNLOCKED")
    if said and f is not None: note.append("FALSE NOTIFICATION")
    if not openp(): note.append("STILL COVERED")
    if note: bad+=1
    print("%.2f k=%d rc=%s %.2fs open=%s f=%s unl=%s said=%d %s %s"%(T,k,rc,dt,op,f and round(f,1),u,said,s["procs"]," ".join(note)),flush=True)
    if not openp():
        print("STOP", state()); 
        break
    T+=st; time.sleep(.3)
os.killpg(mon.pid,9)
print("rounds",n,"bad",bad)
