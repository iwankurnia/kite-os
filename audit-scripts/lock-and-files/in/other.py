from lib import *
hold()
mon=subprocess.Popen("exec dbus-monitor \"interface='org.freedesktop.Notifications',member='Notify'\" > /tmp/mon.txt", shell=True, start_new_session=True)
time.sleep(.3)
def said(): return open("/tmp/mon.txt").read().count("not locked")
def lock(env=None, pre=(), wait=175):
    s0=said(); t=time.monotonic(); c=subprocess.Popen(list(pre)+["kite-lock"],env=dict(os.environ,**(env or {})),stderr=subprocess.DEVNULL)
    try: rc=c.wait(wait)
    except subprocess.TimeoutExpired: rc="never"
    d=time.monotonic()-t; op=openp(); time.sleep(.5)
    return "rc %s after %.1f s, open=%s, said %d, %s"%(rc,d,op,said()-s0,state())
def done(): 
    u=unlock(); time.sleep(1.5); return "unlock %s open %s left %s"%(u,openp(),sorted(procs().values()))
for w in sys.argv[1:]:
    print("==",w,flush=True)
    if w=="locker":
        L="""
import gi,sys,os,signal
gi.require_version("Gtk","3.0"); gi.require_version("GtkSessionLock","0.1")
from gi.repository import Gtk,Gdk,GtkSessionLock,GLib
Gtk.init([]); l=GtkSessionLock.prepare_lock(); l.connect("locked",lambda *_:print("L",flush=True)); l.lock_lock()
w=Gtk.Window(); l.new_surface(w,Gdk.Display.get_default().get_monitor(0)); w.show_all()
def un(): l.unlock_and_destroy(); Gdk.Display.get_default().sync(); os._exit(0)
GLib.unix_signal_add(0,signal.SIGUSR1,un); Gtk.main()"""
        for end in ("USR1","KILL"):
            p=subprocess.Popen([sys.executable,"-c",L],stdout=subprocess.PIPE); p.stdout.readline()
            print("other holds:",lock()); print(" procs",procs())
            p.send_signal(getattr(signal,"SIG"+end)); p.wait(); time.sleep(1)
            print("after its end by",end,"open",openp()); print("lock:",lock()); print(done())
    if w=="ro":
        d=os.environ["XDG_RUNTIME_DIR"]+"/kite"
        for f in ("locked","lock-watch.lock"):
            try: os.unlink(d+"/"+f)
            except OSError: pass
        os.chmod(d,0o500); print(lock()); 
        a=subprocess.run(["kite-lock"]).returncode; print("again",a)
        k=kinds("--screen"); [os.kill(p,9) for p in k]; time.sleep(3); print("killed its screen:",state()); 
        def u2():
            typ("secret"); key("KEY_ENTER"); time.sleep(3); return openp()
        print("unlocked",u2(),procs()); os.chmod(d,0o700)
    if w=="nobus":
        for i in range(3):
            print(lock({"DBUS_SESSION_BUS_ADDRESS":"unix:path=/nonexistent"})); print(done())
        cs=[subprocess.Popen(["kite-lock"],env=dict(os.environ,DBUS_SESSION_BUS_ADDRESS="unix:path=/nonexistent"),stderr=subprocess.DEVNULL) for _ in range(3)]
        print("three at once",[c.wait(180) for c in cs]); time.sleep(1); print(state()); print(done()); time.sleep(3); print(state()); done()
    if w=="mem":
        for mb in (60,120,200,260,300,350,400,500,600,800):
            print(mb,lock(pre=["prlimit","--as=%d"%(mb<<20)]),flush=True); print("  ",done() if not openp() else "", flush=True)
    if w=="disk":
        subprocess.run("dd if=/dev/zero of=$HOME/fill bs=64k 2>/dev/null; dd if=/dev/zero of=$HOME/fill2 bs=1 2>/dev/null; df -h $HOME | tail -1",shell=True)
        for _ in range(3): print(lock()); print(done())
        k=0; c=subprocess.Popen(["kite-lock"]); waitfor(lambda:kinds("--screen"),5,.002); time.sleep(.2); [os.kill(p,9) for p in kinds("--screen")]; print("killed once",c.wait(60),state()); print(done())
        os.unlink(os.path.expanduser("~/fill"))
    if w=="pictures":
        import json as J
        dj=os.path.expanduser("~/.config/kite/desktop.json"); old=open(dj).read() if os.path.exists(dj) else None
        P="/tmp/p"; os.makedirs(P,exist_ok=True)
        good=open("/usr/share/backgrounds/kite/bloom.jpg","rb").read()
        import zlib,struct
        def png(wd,h):
            ch=lambda t,d: struct.pack(">I",len(d))+t+d+struct.pack(">I",zlib.crc32(t+d))
            return b"\x89PNG\r\n\x1a\n"+ch(b"IHDR",struct.pack(">IIBBBBB",wd,h,8,0,0,0,0))+ch(b"IDAT",zlib.compress(b"\0"*((wd+1)*min(h,3000)),9))+ch(b"IEND",b"")
        cases={"none":None,"gone":"/nowhere.jpg","junk":b"junk"*999,"empty":b"","half":good[:len(good)//2],"huge png":png(30000,30000),"wide png":png(60000,1),"folder":"/tmp"}
        for n,v in cases.items():
            if isinstance(v,bytes): open(P+"/w.jpg","wb").write(v); path=P+"/w.jpg"
            else: path=v
            J.dump({"wallpaper":path} if path else {},open(dj,"w")); 
            face=os.path.expanduser("~/.face"); 
            if isinstance(v,bytes): open(face,"wb").write(v)
            print(n,lock(),flush=True); print("  ",done(),flush=True)
        if old is not None: open(dj,"w").write(old)
        else: os.unlink(dj)
        try: os.unlink(os.path.expanduser("~/.face"))
        except OSError: pass
    if w=="screens":
        def shots():
            r={}
            for o in wf.call("window-rules/list-outputs"):
                d=subprocess.run(["grim","-o",o["name"],"-s","0.05","-t","ppm","-"],capture_output=True).stdout.split(b"\n",3)[-1]
                r[o["name"]]=(len(set(d[i:i+3] for i in range(0,len(d),3))))
            return r
        for i in range(6):
            a=wf.call("wayfire/create-headless-output",{"width":1024,"height":768})["output"]["name"]; b=wf.call("wayfire/create-headless-output",{"width":800,"height":600})["output"]["name"]
            time.sleep(1); c=subprocess.Popen(["kite-lock"],stderr=subprocess.DEVNULL); t=time.monotonic(); time.sleep([.1,.25,.35,.45,.6,.9][i])
            wf.call("wayfire/destroy-headless-output",{"output":a}); rc=c.wait(60); d=time.monotonic()-t
            print(i,"unplugged one while locking: rc",rc,"%.2f"%d,"open",openp(),"colours",shots(),flush=True)
            a=wf.call("wayfire/create-headless-output",{"width":1024,"height":768})["output"]["name"]; time.sleep(1.5); print("  plugged in while locked",shots())
            wf.call("wayfire/destroy-headless-output",{"output":b}); time.sleep(.5); print("  ",state(),shots()); print("  ",done())
            wf.call("wayfire/destroy-headless-output",{"output":a}); time.sleep(.5)
mon.kill()
