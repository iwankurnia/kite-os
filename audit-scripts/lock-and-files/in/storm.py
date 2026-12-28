from lib import *
hold()
F="/tests/../"; drive="/a26/drive.py"
first,secs=int(sys.argv[1]),float(sys.argv[2]); end=time.monotonic()+secs; r=random.Random(first); seed=first
w=int(subprocess.run(["pgrep","-x","wayfire"],capture_output=True,text=True).stdout.split()[0])
def X(): return [int(x) for x in subprocess.run(["pgrep","-x","Xwayland"],capture_output=True,text=True).stdout.split()]
def fds(): return len(os.listdir("/proc/%d/fd"%w))
def rss(): return int([l for l in open("/proc/%d/status"%w) if l.startswith("VmRSS")][0].split()[1])//1024
env=dict(os.environ,DISPLAY=wf.call("stipc/get_xwayland_display")["display"]); q=subprocess.DEVNULL
starts=kills=0
while time.monotonic()<end:
    S="20"
    ps=[subprocess.Popen(a,env=env,stdout=q,stderr=q) for a in (["/a26/crowd",str(seed),S,"3"],["/a26/xstorm",str(seed),S,"4"],["python3","/a26/sock.py",str(seed),"15"],
        ["bash","-c","for i in $(seq 60); do head -c $((RANDOM*20)) /dev/urandom | base64 | timeout 3 wl-copy; timeout 1 wl-paste >/dev/null; timeout 1 wl-paste -p >/dev/null; sleep .1; done"])]
    out=open("/tmp/drive.txt","w"); d=subprocess.Popen(["python3",drive,str(seed),S],env=env,stdout=out,stderr=out); t=time.monotonic(); seen=set()
    mode=r.choice(["let","kill","killone","stop"]); done=False
    while time.monotonic()-t<22:
        for x in X():
            if x not in seen:
                seen.add(x); starts+=1
                if False: pass
                else: continue
                try: os.kill(x,9); kills+=1
                except OSError: pass
            elif mode in ("kill","killone") and time.time()-os.stat("/proc/%d"%x).st_ctime<6.5: pass
            elif (mode=="kill" and r.random()<.05) or (mode=="killone" and r.random()<.3 and not done):
                done=True
                try: os.kill(x,r.choice([9,11,15])); kills+=1
                except OSError: pass
            elif mode=="stop" and r.random()<.02:
                try: os.kill(x,19); time.sleep(1.5); os.kill(x,18)
                except OSError: pass
        time.sleep(.1)
        if not os.path.exists("/proc/%d"%w): break
    for p in ps: p.kill()
    subprocess.run("pkill wl-copy; pkill xstorm; pkill -x crowd",shell=True)
    try: rc=d.wait(60)
    except subprocess.TimeoutExpired: rc="stuck"; d.kill()
    alive=os.path.exists("/proc/%d"%w)
    if alive:
        g=waitfor(lambda: not X(),25,.3); time.sleep(.3)
        z=subprocess.run(["timeout","10","/a26/xstorm","5","1","1"],env=env,capture_output=True,text=True); up=bool(X())
    print("seed %d %s drive %s Xwayland starts %d kills %d, gone after %s, X back %s, fds %d rss %d"%(seed,mode,rc,starts,kills,g and round(g,1),up,fds(),rss()) if alive else "WAYFIRE GONE seed %d %s"%(seed,mode),flush=True)
    if not alive: break
    if noted(): print("  (locked)", unlock())
    seed+=1
