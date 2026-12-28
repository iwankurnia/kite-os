# fault.py WORD [N]: every (or the first N) lock screen has that fault. What is the screen after, and does it come back
from lib import *
hold()
import re
w=sys.argv[1]; n=sys.argv[2] if len(sys.argv)>2 else ""
try: os.unlink("/tmp/a26count")
except OSError: pass
env=dict(os.environ, A26=w, PYTHONPATH="/a26/site:"+os.environ.get("PYTHONPATH",""))
if n: env["A26N"]=n
mon=subprocess.Popen("exec dbus-monitor \"interface='org.freedesktop.Notifications',member='Notify'\" > /tmp/mon.txt", shell=True, start_new_session=True)
time.sleep(.3); b=time.monotonic()
c=subprocess.Popen(["kite-lock"],env=env); seen=None
while time.monotonic()-b<float(os.environ.get("SECS","45")):
    op=openp(); s=(op, noted(), tuple(sorted(procs().values())), c.poll())
    if s!=seen: print("%6.2f open=%s noted=%s %s rc=%s"%((time.monotonic()-b,)+s),flush=True); seen=s
    time.sleep(.15)
print("said", open("/tmp/mon.txt").read().count("not locked"))
key("KEY_LEFTCTRL",True); key("KEY_LEFTALT",True); key("KEY_DELETE"); key("KEY_LEFTALT",False); key("KEY_LEFTCTRL",False)
print("ctrl+alt+del", waitfor(lambda: (openp(), noted(), tuple(sorted(procs().values())), c.poll())!=seen, 8), state())
time.sleep(4); print(state(), "unlock:", unlock(limit=8), "open", openp())
mon.kill()
print(subprocess.run("tail -12 ~/.local/state/kite/lock.log; grep -a lock ~/.local/state/kite/session.log | grep -v renderer | tail -4", shell=True, capture_output=True, text=True).stdout)
