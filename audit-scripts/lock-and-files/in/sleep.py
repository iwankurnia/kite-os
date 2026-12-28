# sleep.py: PrepareForSleep as logind says it (the stand-in), quickly on and off; how long until the delay is let go, and what the screen is then
from lib import *
hold()
import dbus
b=dbus.SystemBus(); m=dbus.Interface(b.get_object("org.freedesktop.login1","/org/freedesktop/login1"),"org.freedesktop.DBus.Mock")
def sleep(on): m.EmitSignal("org.freedesktop.login1.Manager","PrepareForSleep","b",[on])
def procs_done(): return not procs()
mode=sys.argv[1]
if mode=="quick":
    for ms in [0,50,100,200,300,400,500,700,900,1200]:
        t=time.monotonic(); sleep(True); time.sleep(ms/1000); sleep(False)
        time.sleep(3); s=state(); u=unlock(); time.sleep(1.5)
        print(ms,s,"unl",u,"after: open",openp(),sorted(procs().values()),flush=True)
if mode=="twice":
    for ms in [100,300,600]:
        for _ in range(4): sleep(True); time.sleep(ms/1000); sleep(False); time.sleep(ms/1000)
        time.sleep(3); s=state(); u=unlock(); time.sleep(2); print(ms,s,"unl",u,openp(),sorted(procs().values()),flush=True)
if mode=="plain":
    for i in range(5):
        t=time.monotonic(); sleep(True); a=waitfor(lambda: noted(),10,.005); 
        r=subprocess.run(["kite-lock"]).returncode; print("covered %.2f"%(time.monotonic()-t), "open",openp()); time.sleep(.3); sleep(False); time.sleep(.5); print(unlock()); time.sleep(1.5); print("after",openp())
def wayfire(): return int(subprocess.run(["pgrep","-x","wayfire"],capture_output=True,text=True).stdout.split()[0])
if mode=="stopped":     # the compositor stands still; the computer sleeps before it is locked; it wakes
    for secs, lead in ((3,0),(18,0),(18,.3),(3,.4),(3,.5),(34,.35)):
        w=wayfire(); t=time.monotonic()
        if lead: sleep(True); time.sleep(lead); os.kill(w,19)
        else: os.kill(w,19); sleep(True)
        time.sleep(secs); early=[k for k in procs().values()]
        # what logind heard: the delay let go?
        sleep(False); c=subprocess.Popen(["kite-lock"],stderr=subprocess.DEVNULL); time.sleep(.5); r0=c.poll(); os.kill(w,18); t1=time.monotonic()
        a=waitfor(lambda: noted() and not openp(),20,.05); r=c.wait(60); op=openp(); time.sleep(1)
        print(secs,lead,"procs",early,"rc while stopped",r0,"locked after",a,"rc",r,"open",op,state(),"unl",unlock(),flush=True); time.sleep(2); print("  after: open",openp(),procs().values())
