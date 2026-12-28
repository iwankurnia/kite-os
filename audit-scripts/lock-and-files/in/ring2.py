from lib import *
exec(open("/a26/ring.py").read().split("wf.call(\"stipc/move_cursor\"")[0])
def on(): return subprocess.run(["grim","-g","0,0 9x9","/tmp/g.png"],capture_output=True).returncode==0
wf.call("wayfire/set-config-options",{"idle/dpms_timeout":2}); wf.call("stipc/move_cursor",{"x":500,"y":400}); time.sleep(4); print("dark without a ring: on",on(),wake())
for i in range(int(sys.argv[1])):
    wf.call("stipc/move_cursor",{"x":500+i,"y":400}); key("KEY_LEFTSHIFT"); time.sleep(.7); wf.call("kite-busy/begin",{"app":"nothing","token":"r%d"%i,"seconds":5}); t=waitfor(lambda: not on(),8,.2); time.sleep(5)
    print(i,"dark after",t,"ring",wf.call("kite-busy/state")["busy"],wake(),flush=True)
    for k in range(4):
        try: wf.call("wayfire/set-config-options",{"input/cursor_size":24+8*(k%2)})
        except wf.Error as e: print(e)
        time.sleep(.6)
        if not alive(): print("WAYFIRE GONE after the settings were read again",k); sys.exit(1)
print("it stands",alive())
