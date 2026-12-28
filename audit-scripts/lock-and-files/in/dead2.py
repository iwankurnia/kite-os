from lib import *
hold()
def pw(): return [int(x) for x in subprocess.run(["pgrep","-f","^/usr/bin/python3 /usr/lib/kite/shell/kite-powerd"],capture_output=True,text=True).stdout.split()]
def cad(): key("KEY_LEFTCTRL",True); key("KEY_LEFTALT",True); key("KEY_DELETE"); key("KEY_LEFTALT",False); key("KEY_LEFTCTRL",False)
subprocess.run(["kite-lock"]); time.sleep(1); os.kill(max(pw()),9); [os.kill(p,9) for p in procs()]
a=waitfor(lambda: kinds("--screen"),40,.05); time.sleep(1.5); print("page, watcher, the inner kite-powerd killed: back after",a,unlock(limit=10),pw(),flush=True)
time.sleep(3); subprocess.run(["kite-lock"]); time.sleep(1); [os.kill(p,9) for p in pw()+list(procs())]; a=waitfor(lambda: kinds("--screen"),45,.05); print("both of kite-powerd too: back after",a,pw(),state(),flush=True)
cad(); time.sleep(4); print("Ctrl+Alt+Delete:",state(), subprocess.run("ps -eo args | grep kite-safety | grep -v grep",shell=True,capture_output=True,text=True).stdout[:200],flush=True); 
key("KEY_LEFTMETA",True); key("KEY_L"); key("KEY_LEFTMETA",False); time.sleep(3); print("Super+L:",state()); print(unlock(limit=8),state())
