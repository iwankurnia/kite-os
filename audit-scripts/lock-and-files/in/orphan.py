# the compositor dies while the screen is locked: what becomes of the watcher, and of the next session on the same names
from lib import *
import shutil
R="/tmp/o"; shutil.rmtree(R,ignore_errors=True); os.makedirs(R+"/kite",mode=0o700); os.chmod(R,0o700)
ini=os.path.expanduser("~/.config/kite/wayfire.ini"); s=open(ini).read()
import re
s=re.sub(r"(?m)^plugins = (.*)$",lambda m:"plugins = "+" ".join(p for p in m[1].split() if p!="autostart"),s,count=1); open("/tmp/o.ini","w").write(s)
def comp(sid):
    e=dict(os.environ,XDG_RUNTIME_DIR=R,_WAYFIRE_SOCKET=R+"/kite-wayfire.socket",XDG_SESSION_ID=sid); e.pop("WAYLAND_DISPLAY",None)
    p=subprocess.Popen(["wayfire","-c","/tmp/o.ini"],env=e,stdout=open("/tmp/o.log","a"),stderr=subprocess.STDOUT); waitfor(lambda: os.path.exists(R+"/wayland-1") and os.path.exists(R+"/kite-wayfire.socket"),10); time.sleep(1)
    return p,dict(e,WAYLAND_DISPLAY="wayland-1",WAYFIRE_SOCKET=R+"/kite-wayfire.socket")
p,e=comp("77"); print("rc",subprocess.run(["kite-lock"],env=e).returncode,procs())
p.kill(); p.wait(); [os.path.exists(f) and os.unlink(f) for f in (R+"/wayland-1",R+"/wayland-1.lock",R+"/kite-wayfire.socket")]
def ticks():
    t=0
    for q in procs():
        try: a=open("/proc/%d/stat"%q).read().rsplit(")",1)[1].split(); t+=sum(map(int,a[11:15]))
        except OSError: pass
    return t
n=set(); a=time.monotonic(); c=ticks()
while time.monotonic()-a<40: n|=set(procs()); time.sleep(.1)
print("40 s after the compositor's death: left",procs(),"different ones",len(n),"cpu ticks",ticks()-c,flush=True)
p,e=comp("78"); t=time.monotonic(); L=lambda: json.loads(subprocess.run([sys.executable,"-c","import sys,json;sys.path.insert(0,'/usr/lib/kite/shell');from kiteshell import wf;print(json.dumps(wf.call('kite-cover/state')))"],env=e,capture_output=True,text=True).stdout or "{}").get("locked")
x=waitfor(L,25,.5); print("the next session is locked by the old watcher after",x,procs(),flush=True); p.kill()
subprocess.run(["pkill","-9","-f","kite-lock"])
