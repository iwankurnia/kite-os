import os,sys,time,shutil
which=sys.argv[1]
sys.path.insert(0,{"new":"/home/PERSON/Project/Personal/kite-os-wt/next-26","old":"/home/PERSON/Project/Personal/kite-os-wt/film/audit26/old"}[which]+"/packages/kite-shell/usr/lib/kite/apps")
from kitefiles import engine
B="/home/PERSON/Project/Personal/kite-os-wt/film/audit26/eng/s"
if not os.path.exists(B+"/src"):
    for i in range(100):
        os.makedirs(B+"/src/%d"%i)
        for j in range(100): open(B+"/src/%d/%d"%(i,j),"wb").write(b"x"*2000)
for kern in (True,False):
    engine.KERNEL_COPY=kern; shutil.rmtree(B+"/dst",ignore_errors=True); os.makedirs(B+"/dst"); t=time.monotonic(); c=time.process_time()
    r=engine.Job("copy",[B+"/src"],B+"/dst",ask_conflict=None,ask_error=None).run(); print(which,"kernel" if kern else "by hand","%.2f s, cpu %.2f"%(time.monotonic()-t,time.process_time()-c),len(r.failed))
shutil.rmtree(B+"/dst")
