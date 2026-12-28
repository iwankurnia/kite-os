# Ctrl+Alt+Delete in each state, then the right password
from lib import *
hold()
def cad(): key("KEY_LEFTCTRL",True); key("KEY_LEFTALT",True); key("KEY_DELETE"); key("KEY_LEFTALT",False); key("KEY_LEFTCTRL",False)
def go(w,n,at,sig=None):
    try: os.unlink("/tmp/a26count")
    except OSError: pass
    env=dict(os.environ,A26=w,A26N=str(n),PYTHONPATH="/a26/site:"+os.environ.get("PYTHONPATH",""))
    b=time.monotonic(); c=subprocess.Popen(["kite-lock"],env=env,stderr=subprocess.DEVNULL); time.sleep(at)
    if sig: [os.kill(p,sig) for p in kinds("--screen")]; time.sleep(.3)
    s0=state(); t=time.monotonic(); cad(); old=kinds("--screen"); 
    a=waitfor(lambda: kinds("--screen") and kinds("--screen")!=old,14,.05); time.sleep(1.2); u=unlock(limit=30); print("%-18s x%d pressed at %.1f %s: a new page after %s, unlocked %s %.1f s after the press; rc %s"%(w or "stopped page",n,at,s0,a and round(a,1),u,time.monotonic()-t,c.wait(5) if u else c.poll()),flush=True); waitfor(lambda: not procs(),20)
if sys.argv[1]=="cad":
    go("hang-after-lock",1,2); go("sync-hang",1,2); go("hang-after-held",1,2); go("hang-after-held",1,.62); go("hang-in-picture",1,2); go("flush-die",5,4.2); go("flush-die",8,20); go("",0,2,19)
if sys.argv[1]=="slow":
    for w in sys.argv[2:]:
        env=dict(os.environ,A26=w,PYTHONPATH="/a26/site:"+os.environ.get("PYTHONPATH","")); subprocess.run("rm -f /tmp/a26count",shell=True)
        b=time.monotonic(); c=subprocess.Popen(["kite-lock"],env=env,stderr=subprocess.DEVNULL); 
        try: rc=c.wait(175)
        except subprocess.TimeoutExpired: rc="never"
        print(w,"rc",rc,"after %.1f s"%(time.monotonic()-b),state(),"pages",open("/tmp/a26count").read(),"unlock",unlock(limit=10),flush=True); subprocess.run("pkill -9 -f kite-lock",shell=True); time.sleep(3); unlock(); waitfor(lambda:not procs(),20)
if sys.argv[1]=="dead":
    for what in ("the page and its watcher","those and kite-powerd","those, kite-powerd and the shell"):
        subprocess.run(["kite-lock"]); time.sleep(1); 
        n={"those and kite-powerd":"kite-powerd","those, kite-powerd and the shell":"kite-(powerd|shell)( |$)"}.get(what)
        if n: subprocess.run(["pkill","-9","-f","python3 /usr/lib/kite/shell/"+n])
        [os.kill(p,9) for p in procs()]; a=waitfor(lambda: kinds("--screen"),40,.05); time.sleep(1.5); print(what,"killed: back after",a and round(a,1),"unlocked",unlock(limit=10),state(),flush=True); time.sleep(3)
        if a is None: subprocess.run(["kite-lock"]); unlock(); hold()
