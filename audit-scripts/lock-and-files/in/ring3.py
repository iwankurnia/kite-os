from lib import *
exec(open("/a26/ring.py").read().split("wf.call(\"stipc/move_cursor\"")[0])
def on():
    try: return subprocess.run(["grim","-g","0,0 9x9","/tmp/g.png"],capture_output=True,timeout=1).returncode==0
    except subprocess.TimeoutExpired: return False
wf.call("wayfire/set-config-options",{"idle/dpms_timeout":1}); r=random.Random(int(sys.argv[2])); end=time.monotonic()+float(sys.argv[1]); i=0; hi=0
def wk(s=1.5): a=cpu()[1]; time.sleep(s); return (cpu()[1]-a)/s
while time.monotonic()<end:
    i+=1; wf.call("stipc/move_cursor",{"x":500+i%50,"y":400}); key("KEY_LEFTSHIFT"); time.sleep(r.random()*.9); wf.call("kite-busy/begin",{"app":"n","token":"r%d"%i,"seconds":r.choice([1,1.3,2,6])}); time.sleep(r.random()*.3)
    if r.random()<.3: wf.call("wayfire/set-config-options",{"input/cursor_size":r.choice([24,32])})
    waitfor(lambda: not on(),6,.1); time.sleep(.6); a=wk()
    if a>8: hi+=1; print(i,"%.0f/s"%a,"then",["%.0f"%wk() for _ in range(5)],"dark",not on(),flush=True)
print("rounds",i,"above 8:",hi)
