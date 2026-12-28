from ui import *
import random
N=int(sys.argv[1]); a,b=pair(); n=a.nb(); r=random.Random(1)
def st(k): return {"id":"s%d"%k,"type":"stroke","tool":"pen","colour":"#1d3a8a","width":60,"t":1,"points":[r.randrange(20000) for _ in range(240)]}
ids=[]
for k in range(N):
    i=model.new_id(); model.write_text(n.page_path(i), model.dumps_page({"id":i,"format":1,"items":[st(k*100+j) for j in range(40)]})); ids.append(i)
n.data["pages"]=n.page_ids+ids; n.save_notebook(); a.go()
if "pw" in sys.argv: n=a.nb(); n.encrypt("first words"); a.go()
def f(win):
    win.unlocked=(lambda nb,*x: True) if "pw" not in sys.argv else win.unlocked
    dialogs.ask_password=lambda *_a,**_k:"first words"
    pump(1500); nb=[x for x in win.notebooks if x.id==a.id][0]
    t=time.time(); win.open_notebook(nb); t1=time.time()-t; pump(1500)
    def tm(g):
        t=time.time(); g(); return "%.0f ms"%((time.time()-t)*1000)
    out=[]
    for k in range(3):
        p=win.nb.page_ids[5+k]; win.nb.page(p)["items"]=win.nb.page(p)["items"]+[S("n%d"%k)]; win.dirty.add(p); out.append(tm(win.save_now)); pump(100)
    print("open %.2f s"%t1, "saves", out, "add page", tm(win.add_page), "close", tm(win.close_notebook), flush=True)
    pump(3000); 
    def cpu(): x=os.times(); return x.user+x.system+x.children_user+x.children_system
    c=cpu(); v=int(open("/proc/self/status").read().split("nonvoluntary_ctxt")[0].split("voluntary_ctxt_switches:")[1]); GLib.timeout_add(10000, Gtk.main_quit); Gtk.main()
    v2=int(open("/proc/self/status").read().split("nonvoluntary_ctxt")[0].split("voluntary_ctxt_switches:")[1])
    print("idle 10 s: cpu %.2f s, woken %d times, threads %d" % (cpu()-c, v2-v, len(os.listdir("/proc/self/task"))))
run(a.folder, f)
