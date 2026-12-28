# the compositor stands still while Xwayland ends; low file numbers are taken again. xend.py ROUNDS
from lib import *
import socket
hold()
w=int(subprocess.run(["pgrep","-x","wayfire"],capture_output=True,text=True).stdout.split()[0])
def X(): return [int(x) for x in subprocess.run(["pgrep","-x","Xwayland"],capture_output=True,text=True).stdout.split()]
env=dict(os.environ,DISPLAY=wf.call("stipc/get_xwayland_display")["display"]); many=[]
def fds(): return len(os.listdir("/proc/%d/fd"%w))
for i in range(int(sys.argv[1])):
    p=subprocess.Popen(["/a26/xstorm",str(i+3),"8","2"],env=env,stdout=subprocess.DEVNULL); a=waitfor(X,10,.01); time.sleep(6.5)
    for _ in range(12): s=socket.socket(socket.AF_UNIX); s.connect(os.environ["WAYFIRE_SOCKET"]); many.append(s)
    x=X(); how=["busy","killed","busy"][i%3]
    os.kill(w,19)
    if how=="killed": [os.kill(q,9) for q in x]
    p.kill(); subprocess.run(["pkill","-9","xstorm"]); 
    for _ in range(20): s=socket.socket(socket.AF_UNIX); s.setblocking(False); 
    time.sleep(12.5 if how=="busy" else 1.5); os.kill(w,18); time.sleep(1.5)
    if not os.path.exists("/proc/%d"%w): print(i,how,"SESSION ENDED",flush=True); sys.exit(1)
    g=waitfor(lambda:not X(),14,.2); print(i,how,"Xwayland gone",g is not None,"fds",fds(),"ping",bool(wf.call("window-rules/list-outputs")),flush=True)
