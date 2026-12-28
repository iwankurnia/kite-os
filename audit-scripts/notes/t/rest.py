import os, sys, stat, shutil, threading, time, signal, subprocess, errno
sys.path[:0] = ["/work/new/packages/kite-shell/usr/lib/kite/apps", "/work/new/packages/kite-shell/usr/lib/kite/ui"]
import warnings; warnings.simplefilter("ignore")
from kitefiles import trash, engine
H = "/work/rh"; shutil.rmtree(H, ignore_errors=True); os.makedirs(H + "/files")
O = "/small"
def clean():
    subprocess.run("chmod -R u+rwX /small 2>/dev/null", shell=True)
    for n in os.listdir(O): shutil.rmtree(O+"/"+n) if os.path.isdir(O+"/"+n) and not os.path.islink(O+"/"+n) else os.unlink(O+"/"+n)
def mk(name, orig=None):
    it = trash.trash(H + "/files/" + name, data_home=H + "/data"); it.original = O + "/" + (orig or name); return it
def tree(p):
    out = {}
    for t, d, f in os.walk(p):
        for x in d + f:
            q = t + "/" + x; s = os.lstat(q); out[q[len(p):]] = (oct(s.st_mode), s.st_size if not stat.S_ISDIR(s.st_mode) else 0, int(s.st_mtime), os.readlink(q) if stat.S_ISLNK(s.st_mode) else open(q,"rb").read()[:99] if stat.S_ISREG(s.st_mode) and s.st_mode & 0o400 else "")
    return out
def build(n):
    d = H + "/files/" + n; os.makedirs(d + "/sub/empty"); open(d + "/a.txt", "w").write("a"); open(d+"/run.sh","w").write("#!/bin/sh"); os.chmod(d+"/run.sh",0o755)
    os.symlink("a.txt", d+"/rel"); os.symlink("/etc/passwd", d+"/abs"); os.symlink("nowhere", d+"/broken"); os.symlink("..", d+"/sub/up"); os.link(d+"/a.txt", d+"/hard")
    open(d+"/sub/ro.txt","w").write("ro"); os.chmod(d+"/sub/ro.txt",0o444); os.chmod(d+"/sub",0o555); os.utime(d+"/a.txt",(1e9,1e9)); os.utime(d,(1e9,1e9)); return d
def t(name, f):
    clean(); shutil.rmtree(H+"/files", ignore_errors=True); os.makedirs(H+"/files"); print("==", name)
    try: f()
    except Exception as e: print("  RAISED", type(e).__name__, e, "|", engine._message(e) if isinstance(e, OSError) else "")
def links():
    d = build("Tree"); b = tree(d); it = mk("Tree"); r = trash.restore(it); a = tree(r)
    print("  same:", a == b, [k for k in b if a.get(k) != b[k]], "left in trash", os.listdir(it.trash.files), os.listdir(it.trash.info), os.listdir(O))
def link_itself():
    os.symlink("/etc", H+"/files/lnk"); it = mk("lnk"); r = trash.restore(it); print("  ", os.readlink(r), os.path.isdir("/etc"), os.listdir(it.trash.files))
def full():
    open(H+"/files/big","wb").write(b"x"*5_000_000); it = mk("big")
    try: trash.restore(it)
    except OSError as e: print("  says", engine._message(e))
    print("  other", os.listdir(O), "trash whole", os.path.getsize(it.path), os.path.exists(it.info)); shutil.rmtree(H+"/data")
def full_tree():
    d = H+"/files/Many"; os.makedirs(d); [open("%s/%d"%(d,k),"wb").write(b"y"*200_000) for k in range(30)]; it = mk("Many")
    try: trash.restore(it)
    except OSError as e: print("  says", engine._message(e))
    print("  other", os.listdir(O), "trash", len(os.listdir(it.path)), os.path.exists(it.info)); shutil.rmtree(H+"/data")
def taken_link():
    open(H+"/files/n.txt","w").write("n"); it = mk("n.txt"); os.symlink("nowhere", O+"/n.txt"); print("  ", trash.restore(it), os.listdir(O))
def parent_gone():
    open(H+"/files/p.txt","w").write("n"); it = mk("p.txt", "x/y/p.txt"); print("  ", trash.restore(it), os.listdir(O+"/x/y"))
def parent_file():
    open(H+"/files/q.txt","w").write("n"); open(O+"/x","w").write("file"); it = mk("q.txt", "x/q.txt"); print("  ", trash.restore(it))
def long_name():
    n = "\U0001F600"*61; open(H+"/files/"+n,"w").write("n"); it = mk(n); print("  bytes", len(n.encode())); print("  ok", len(trash.restore(it)))
def long_ascii():
    n = "a"*250; open(H+"/files/"+n,"w").write("n"); it = mk(n); open(O+"/"+n,"w").write("taken"); print("  ok", len(os.path.basename(trash.restore(it))), len(os.listdir(O)))
def ro_target():
    open(H+"/files/r.txt","w").write("n"); it = mk("r.txt", "ro/r.txt"); os.makedirs(O+"/ro"); os.chmod(O+"/ro",0o555); print("  ", trash.restore(it))
def killed():
    d = H+"/files/K"; os.makedirs(d); [open("%s/%d"%(d,k),"wb").write(bytes([k%250])*3_000) for k in range(300)]; it = mk("K")
    res = {}
    for k in range(25):
        clean(); pid = os.fork()
        if pid == 0: trash.restore(it); os._exit(0)
        time.sleep(.003 * k); os.kill(pid, 9); os.waitpid(pid, 0)
        intr = len(os.listdir(it.path)) if os.path.exists(it.path) else -1; at = [(n, len(os.listdir(O+"/"+n))) for n in os.listdir(O)]; print("  kill after %d ms: trash %d, there %s" % (3*k, intr, at), "info", os.path.exists(it.info))
        whole = intr == 300 or any(n == "K" and c == 300 for n, c in at)
        if not whole: print("  LOST")
        if intr != 300: break
for n, f in list(globals().items()):
    if callable(f) and getattr(f, "__module__", "") == "__main__" and n not in ("clean","mk","tree","build","t"): t(n, f)
