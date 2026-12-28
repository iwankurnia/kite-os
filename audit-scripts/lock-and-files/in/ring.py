from lib import *
w=int(subprocess.run(["pgrep","-x","wayfire"],capture_output=True,text=True).stdout.split()[0])
def alive(): return os.path.exists("/proc/%d/fd"%w) and bool(os.listdir("/proc/%d/fd"%w))
def cpu():
    a=open("/proc/%d/stat"%w).read().rsplit(")",1)[1].split(); c=[l for l in open("/proc/%d/status"%w) if l.startswith("voluntary")][0].split()[1]; return int(a[11])+int(a[12]),int(c)
def wake(s=4): 
    a=cpu(); time.sleep(s); b=cpu(); return "%.0f wake-ups/s"%((b[1]-a[1])/s)
wf.call("stipc/move_cursor",{"x":500,"y":400})
subprocess.run(["wlr-randr","--output","HEADLESS-1","--off"]); time.sleep(1); print("screen off, no ring:",wake()); subprocess.run(["wlr-randr","--output","HEADLESS-1","--on"]); time.sleep(1)
for i in range(int(sys.argv[1])):
    wf.call("kite-busy/begin",{"app":"nothing","token":"r%d"%i,"seconds":3}); time.sleep(.6)
    subprocess.run(["wlr-randr","--output","HEADLESS-1","--off"]); time.sleep(4)
    print(i,"screen off, the ring is over:",wake(),flush=True)
    for k in range(3):
        try: wf.call("wayfire/set-config-options",{"input/cursor_size":24+k%2})
        except wf.Error as e: print(e)
        time.sleep(1)
        if not alive(): print("WAYFIRE GONE after the settings were read again",k); sys.exit(1)
    subprocess.run(["wlr-randr","--output","HEADLESS-1","--on"]); time.sleep(1)
print("it stands",alive())
