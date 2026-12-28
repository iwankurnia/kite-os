from ui import *
import threading
N=int(sys.argv[1]); a,b=pair(); n=a.nb(); ids=[]
for k in range(N):
    i=model.new_id(); model.write_text(n.page_path(i), model.dumps_page({"id":i,"format":1,"items":[S("s%d_%d"%(k,j)) for j in range(20)]})); ids.append(i)
n.data["pages"]=n.page_ids+ids; n.save_notebook(); a.go(); b.go()
for c in (a,b):
    m=c.nb()
    for p in ids: m.page(p)["items"].append(S(c.folder[-1]+p)); m.save_page(p)
    m.save_notebook(); c.git.commit([c.path],"x")
b.git.push(); model.create(a.folder,"Other")
def f(win):
    # window's own pull at start has begun: what the person meets
    end=time.time()+40; ev=[]; last=[time.time()]; did=set(); t0=time.time()
    def tick(): ev.append(time.time()-last[0]); last[0]=time.time(); return True
    GLib.timeout_add(10,tick)
    nb=[x for x in win.notebooks if x.id==a.id][0]
    t=time.time(); win.open_notebook(nb); print("open while merging: %.1f s"%(time.time()-t), flush=True)
    act=sys.argv[2]
    while time.time()<end and win.sync_status.get("state") in ("pulling","local","pushing"):
        pump(300)
        p=win.nb.page_ids[3]; win.nb.page(p)["items"]=win.nb.page(p)["items"]+[S("z%d"%len(ev))]; win.dirty.add(p); win._schedule_save()
        if act!="write" and act not in did and os.path.exists(a.git.cut.path) and os.path.getsize(a.git.cut.path): did.add(act); t=time.time(); win.add_page() if act=="add" else win.close_notebook(); print(act,"%.1f s"%(time.time()-t))
        if win.nb is None: break
    print(act,"longest stop of the window %.1f s"%max(ev), "after %.1f s"%(time.time()-t0), win.sync_line.get_text())
run(a.folder, f)
