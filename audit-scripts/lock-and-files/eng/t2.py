import os, sys, time, threading, hashlib, errno, shutil, stat, socket
which=sys.argv[1]
sys.path.insert(0,{"new":"/home/PERSON/Project/Personal/kite-os-wt/next-26","old":"/home/PERSON/Project/Personal/kite-os-wt/film/audit26/old"}[which]+"/packages/kite-shell/usr/lib/kite/apps")
from kitefiles import engine
B="/home/PERSON/Project/Personal/kite-os-wt/film/audit26/eng/w"; shutil.rmtree(B,ignore_errors=True); os.makedirs(B+"/src")
T=B+"/tm"; os.makedirs(T); os.system("mount -t tmpfs -o size=60m none "+T)
def job(op,src,dst,err=None):
    fails=[]
    def ask(p,m): fails.append((os.path.basename(p),m)); return err(p,m) if err else engine.SKIP
    r=engine.Job(op,src if isinstance(src,list) else [src],dst,ask_conflict=lambda c:(engine.KEEP,True),ask_error=ask).run(); return r,fails
def h(p):
    if stat.S_ISLNK(os.lstat(p).st_mode): return "->"+os.readlink(p)
    return hashlib.md5(open(p,"rb").read()).hexdigest()[:8]
def mk(n,data): 
    p=B+"/src/"+n; open(p,"wb").write(data); return p
R=os.urandom
def one(name,p,dst,op="move",check=None):
    a=h(p); sz=os.lstat(p).st_size; r,f=job(op,p,dst); t=dst+"/"+os.path.basename(p)
    there=os.path.lexists(p); got=os.path.lexists(t)
    good=got and h(t)==a
    print("%-34s %s src-left=%s copy=%s same=%s failed=%s blocks %s"%(name,op,there,got,good,[m for _,m in f] or r.failed,(os.lstat(t).st_blocks*512 if got else 0)))
    if not good and not (there and h(p)==a): print("   *** LOST")
    if got: os.unlink(t)
engine._same_device=lambda a,b: False
engine.KERNEL_CHUNK=4<<20
T=B+"/dst"; os.makedirs(T)
# grows / shrinks / rewritten while it is copied
def during(name,act,op="move",kern=True):
    engine.KERNEL_COPY=kern
    p=mk("live",R(30<<20)); first=h(p); stop=threading.Event(); real=engine.os.read; realc=os.copy_file_range; n=[0]
    def slow(*a,**k):
        r=(realc if kern else real)(*a,**k); n[0]+=1
        if n[0]==2: act(p)
        time.sleep(.002); return r
    if kern: os.copy_file_range=slow
    else: os.read=slow
    try: r,f=job(op,p,T)
    finally: os.copy_file_range=realc; os.read=real
    t=T+"/live"; print("%-22s kernel=%s src-left=%s %s copy=%s failed=%s %s"%(name,kern,os.path.exists(p),os.path.exists(p) and os.path.getsize(p),os.path.exists(t) and os.path.getsize(t),f,r.failed)); 
    for q in (t,): os.path.exists(q) and os.unlink(q)
def grow(p): open(p,"ab").write(R(3<<20))
def shrink(p): os.truncate(p,17<<20)
def shrinklots(p): os.truncate(p,0)
def rewrite(p): open(p,"wb").write(R(30<<20))
def replace(p): open(p+"~","wb").write(b"new"); os.replace(p+"~",p)
def gone(p): os.unlink(p)
def cutgrow(p): os.truncate(p,1<<20); threading.Timer(.05,lambda: os.truncate(p,30<<20)).start()
for k in (True,):
    for n,a in (("grows",grow),("shrinks",shrink),("cut to 0",shrinklots),("rewritten",rewrite),("replaced",replace),("deleted",gone),("cut, back in size",cutgrow)): during(n,a,kern=k)
# the kernel's copy answers 0 in the middle
p=mk("mid",R(200<<20) if False else R(40<<20)); realc=os.copy_file_range; n=[0]; engine.KERNEL_COPY=True
chunk=4<<20
def early(*a,**k):
    n[0]+=1; return 0 if n[0]>2 else realc(*a,**k)
os.copy_file_range=early
one("kernel says 0 in the middle",p,T); os.copy_file_range=realc; engine.KERNEL_CHUNK=chunk

for keep in (0,1):      # the drive goes: the first calls work, then 0 for ever, size as it was
    p=mk("goes",R(20<<20)); n[0]=0; os.copy_file_range=early; rr=os.read; os.read=lambda fd,k: b"" if keep else rr(fd,k)
    r,f=job("move",p,T); os.copy_file_range=realc; os.read=rr
    print("kernel ends early, by hand %s:"%("too" if keep else "works"),"src-left",os.path.exists(p),"copy",os.path.exists(T+"/goes"),f,r.failed); os.path.exists(T+"/goes") and os.unlink(T+"/goes")
