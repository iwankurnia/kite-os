from lib import *
hold()
import dbus, threading
b=dbus.SystemBus(); m=dbus.Interface(b.get_object("org.freedesktop.login1","/org/freedesktop/login1"),"org.freedesktop.DBus.Mock")
def sleep(on): m.EmitSignal("org.freedesktop.login1.Manager","PrepareForSleep","b",[on])
print("== wrong passwords after two that were killed")
c=subprocess.Popen(["kite-lock"])
for _ in range(2):
    waitfor(lambda: kinds("--screen"),12,.01); time.sleep(.25); [os.kill(p,9) for p in kinds("--screen")]; time.sleep(.05)
print("rc",c.wait(60)); subprocess.run(["grim","/a26/plain.png"])
for w in ("wrong","secre","x"): typ(w); key("KEY_ENTER"); time.sleep(1.2)
print(state()); subprocess.run(["grim","/a26/plain2.png"]); 
for _ in range(12): key("KEY_BACKSPACE")
print("right one",unlock(),openp()); time.sleep(1)
print("== Super+L held 3 s, and pressed ten times")
key("KEY_LEFTMETA",True); key("KEY_L",True); time.sleep(3); key("KEY_L",False); key("KEY_LEFTMETA",False); print(state(),unlock())
for _ in range(10): key("KEY_LEFTMETA",True); key("KEY_L"); key("KEY_LEFTMETA",False); time.sleep(.05)
time.sleep(2.5); print(state(),unlock()); time.sleep(1); print(state())
print("== sleeps open: every lock screen is killed until it wakes")
for lead in (1,14):
    stop=[0]
    def killer():
        while not stop[0]:
            for p in kinds("--screen"):
                try: os.kill(p,9)
                except OSError: pass
            time.sleep(.01)
    t=threading.Thread(target=killer); t.start(); sleep(True); time.sleep(lead); print(lead,"asleep:",state()); stop[0]=1; t.join(); sleep(False); a=waitfor(lambda: noted() and not openp(),12,.05); print("  woken: locked after",a,state()); print("  ",unlock(),state())
print("== sleep asked for while it locks")
for ms in (50,150,250,350,450,600,800):
    c=subprocess.Popen(["kite-lock"]); time.sleep(ms/1000); sleep(True); r=subprocess.run(["kite-lock"]).returncode; o=openp(); sleep(False); time.sleep(1); print(ms,"covered rc",r,"open",o,state(),unlock()); time.sleep(.7)
print("== the two of kite-powerd killed while locked, then its screen and watcher")
subprocess.run(["kite-lock"]); [os.kill(p,9) for p in procs()]; a=waitfor(lambda: kinds("--screen"),12,.05); time.sleep(1.5); print("all killed: back after",a,state(),unlock())
