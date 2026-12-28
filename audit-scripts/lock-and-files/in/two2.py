# the first caller's compositor stands still for SECS while a second one asks at the very same moment: is somebody told "not locked" that is?
from lib import *
hold(); w=int(subprocess.run(["pgrep","-x","wayfire"],capture_output=True,text=True).stdout.split()[0])
mon=subprocess.Popen("exec dbus-monitor \"interface='org.freedesktop.Notifications',member='Notify'\" > /tmp/mon.txt", shell=True, start_new_session=True); time.sleep(.4)
for i in range(3):
    m0=open("/tmp/mon.txt").read().count("not locked"); b=time.monotonic(); cs=[subprocess.Popen(["kite-lock"]) for _ in range(2)]; time.sleep(.22); os.kill(w,19); time.sleep(20); r=[c.poll() for c in cs]; os.kill(w,18)
    rc=[c.wait(60) for c in cs]; time.sleep(1); print(i,"while it stood still",r,"in the end",rc,"said",open("/tmp/mon.txt").read().count("not locked")-m0,state(),unlock(),flush=True); waitfor(lambda: not procs(),20)
    print("  ",state())
mon.kill()
