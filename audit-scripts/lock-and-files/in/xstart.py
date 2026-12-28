from lib import *
def X(): return [int(x) for x in subprocess.run(["pgrep","-x","Xwayland"],capture_output=True,text=True).stdout.split()]
env=dict(os.environ,DISPLAY=wf.call("stipc/get_xwayland_display")["display"])
def go(what,kill=None):
    p=subprocess.Popen(["/a26/xstorm","7","3","1"],env=env,stdout=subprocess.DEVNULL); a=waitfor(X,6,.002)
    if kill is not None and a is not None:
        time.sleep(kill)
        for x in X(): os.kill(x,9)
    time.sleep(2.5); v=[x for x in wf.call("window-rules/list-views") if "storm" in str(x.get("title"))]; print(what,"Xwayland came",a is not None,"now",bool(X()),"windows",len(v),flush=True); p.kill(); subprocess.run(["pkill","xstorm"])
go("first"); waitfor(lambda: not X(),25,.3)
go("killed 7 s after its start",7); time.sleep(1); go("after that")
waitfor(lambda: not X(),25,.3); go("killed 0.05 s after its start",.05); time.sleep(6)
for _ in range(3): go("after that"); time.sleep(8)
