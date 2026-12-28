# attacks on the compositor's socket: sock.py SEED SECONDS
import json, os, random, select, signal, socket, struct, sys, threading, time, subprocess
P=os.environ["WAYFIRE_SOCKET"]; seed=int(sys.argv[1]); secs=float(sys.argv[2]); r=random.Random(seed)
W=int(subprocess.run(["pgrep","-x","wayfire"],capture_output=True,text=True).stdout.split()[0])
def rss(): return int([l for l in open("/proc/%d/status"%W) if l.startswith("VmRSS")][0].split()[1])//1024
def fds(): return len(os.listdir("/proc/%d/fd"%W))
refused=[0]
def con():
    s=socket.socket(socket.AF_UNIX); s.settimeout(20)
    for _ in range(4000):
        try: s.connect(P); return s
        except BlockingIOError: refused[0]+=1; time.sleep(.005)
    raise OSError("refused for 20 s")
def msg(m,d=None): b=json.dumps({"method":m,"data":d or {}}).encode(); return struct.pack("<I",len(b))+b
def rd(s,n):
    b=b""
    while len(b)<n:
        p=s.recv(n-len(b))
        if not p: raise EOFError
        b+=p
    return b
def get(s): return json.loads(rd(s,struct.unpack("<I",rd(s,4))[0]))
def ping():
    t=time.monotonic(); s=con(); s.sendall(msg("window-rules/list-outputs")); get(s); s.close(); return time.monotonic()-t
print("before rss",rss(),"fds",fds(),"ping %.4f"%ping(),flush=True)
end=time.monotonic()+secs; worst=0; peak=0; n=dict.fromkeys("never slow vanish half junk many ok".split(),0); bad=[]
pool=[]
def slow(s,k):
    try:
        for _ in range(k): time.sleep(r.random()*.01); get(s)
        n["ok"]+=1
    except Exception as e: bad.append(repr(e))
    s.close()
while time.monotonic()<end:
    k=r.randrange(6)
    try:
        if k==0:   # never reads
            s=con(); s.setblocking(False); s.send(msg("window-rules/events/watch"));
            try:
                for _ in range(r.randrange(1,3000)): s.send(msg("list-methods"))
            except (BlockingIOError,BrokenPipeError,ConnectionResetError): pass
            pool.append(s); n["never"]+=1
        elif k==1:   # reads slowly, must get everything
            s=con(); c=r.randrange(1,120); s.sendall(b"".join(msg("list-methods") for _ in range(c))); threading.Thread(target=slow,args=(s,c),daemon=True).start(); n["slow"]+=1
        elif k==2:  # vanishes with answers in the pipe
            for _ in range(10):
                s=con(); s.sendall(b"".join(msg(r.choice(["list-methods","window-rules/events/watch","window-rules/list-views"])) for _ in range(r.randrange(1,40)))); 
                if r.random()<.5: s.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack("ii",1,0))
                if r.random()<.5: s.recv(r.randrange(1,3000))
                if r.random()<.3: s.shutdown(r.choice([0,1,2]))
                s.close()
            n["vanish"]+=1
        elif k==3:  # half a message, then gone or the rest
            s=con(); m=msg("list-methods"); c=r.randrange(1,len(m)); s.sendall(m[:c]); time.sleep(.005)
            if r.random()<.5: s.sendall(m[c:]); get(s)
            s.close(); n["half"]+=1
        elif k==4:
            s=con(); s.sendall(r.choice([struct.pack("<I",0),struct.pack("<I",1<<30)+b"x",struct.pack("<I",5)+b"{{{{{",os.urandom(300),msg("list-methods")[:4]+b"\xff"*60])); s.settimeout(.2)
            try: s.recv(100)
            except OSError: pass
            s.close(); n["junk"]+=1
        else:   # 200 at once, all are answered
            ss=[]
            for _ in range(200):
                x=con(); x.sendall(msg("window-rules/list-outputs")); ss.append(x)
            for x in ss: get(x); x.close()
            n["many"]+=1
    except (OSError,EOFError,ValueError) as e: bad.append("%d %r"%(k,e))
    while len(pool)>r.randrange(12): pool.pop(r.randrange(len(pool))).close()
    if not os.path.exists("/proc/%d"%W) : print("WAYFIRE GONE"); sys.exit(1)
    w=ping(); worst=max(worst,w); peak=max(peak,rss())
for s in pool: s.close()
time.sleep(3)
print("refused at the door",refused[0]); print(n,"bad",len(bad),bad[:8]); print("after rss",rss(),"peak",peak,"fds",fds(),"ping worst %.3f now %.4f"%(worst,ping()))
