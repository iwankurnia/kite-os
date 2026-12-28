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
one("empty",mk("e",b""),T); one("1 byte",mk("o",b"x"),T); one("plain 9 MB",mk("p",R(9<<20)),T)
p=mk("sparse",b""); os.truncate(p,40<<20); f=open(p,"r+b"); f.seek(20<<20); f.write(b"mid"); f.close(); one("sparse 40M -> tmpfs",p,T)
p=mk("sparse2",b""); os.truncate(p,40<<20); one("all hole copy same fs",p,B+"/src/..","copy"); os.path.exists(p) and one("all hole -> tmpfs",p,T)
p=mk("prealloc",b""); fd=os.open(p,os.O_RDWR); os.posix_fallocate(fd,0,8<<20); os.close(fd); one("preallocated 8M (zeros)",p,T)
p=mk("keep",R(5000)); os.system("fallocate -n -l 8M "+p); one("preallocated beyond its end",p,T)
p=B+"/src/link"; os.symlink("nowhere",p); one("dead link",p,T)
p=mk("ro",R(5000)); os.chmod(p,0o400); one("read-only file",p,T)
p=B+"/src/fifo"; os.mkfifo(p); r,f=job("move",p,T); print("fifo",f,os.path.exists(p))
s=socket.socket(socket.AF_UNIX); os.chdir(B+"/src"); s.bind("sock"); r,f=job("move",B+"/src/sock",T); print("socket",f,os.path.exists("sock"))
p=mk("big",R(59<<20)+R(9<<20)); one("does not fit",p,T); print("  left over:",os.listdir(T))
for q in ("/proc/cpuinfo","/proc/self/status","/sys/class/dmi/id/product_name","/sys/kernel/mm/transparent_hugepage/enabled","/proc/version"):
    for d in (B+"/src",T):
        want=len(open(q,"rb").read()); r,f=job("copy",q,d); t=d+"/"+os.path.basename(q); print("%s -> %s: size said %d, content %d, copied %s, %s"%(q,"ext4" if d!=T else "tmpfs",os.stat(q).st_size,want,os.path.getsize(t) if os.path.exists(t) else None,f)); os.path.exists(t) and os.unlink(t)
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
for k in (True,False):
    for n,a in (("grows",grow),("shrinks",shrink),("cut to 0",shrinklots),("rewritten",rewrite),("replaced",replace),("deleted",gone),("cut, back in size",cutgrow)): during(n,a,kern=k)
# the kernel's copy answers 0 in the middle
p=mk("mid",R(200<<20) if False else R(40<<20)); realc=os.copy_file_range; n=[0]; engine.KERNEL_COPY=True
chunk=engine.KERNEL_CHUNK; engine.KERNEL_CHUNK=4<<20
def early(*a,**k):
    n[0]+=1; return 0 if n[0]>2 else realc(*a,**k)
os.copy_file_range=early
one("kernel says 0 in the middle",p,T); os.copy_file_range=realc; engine.KERNEL_CHUNK=chunk
