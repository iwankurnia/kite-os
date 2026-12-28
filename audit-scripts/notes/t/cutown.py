"""Notes is ended at a step of a pull while the person has something not committed in a file of his own that the other computer changed, too."""
from base import *
import test_cuts as tc
tmp=tempfile.mkdtemp(dir=SB); lib=tc.library(tmp); D=tmp+"/case"; os.makedirs(D); _bare,a,b,i=two_computers(D)
for f in (a,b): git(f,"remote","set-url","origin","../hub.git")
open(a+"/report.txt","w").write("first line\n"); open(a+"/other.txt","w").write("x\n"); git(a,"add","."); git(a,"commit","-qm","own"); git(a,"push","-q"); git(b,"pull","-q")
open(b+"/report.txt","a").write("from the other computer\n"); n=model.open_notebook(b+"/"+i); add(n,n.page_ids[0],S("theirs")); git(b,"add","."); git(b,"commit","-qm","b"); git(b,"push","-q")
n=model.open_notebook(a+"/"+i); n.add_page(); git(a,"add","."); git(a,"commit","-qm","a")
W="first line\nA DAY OF WORK, not committed\n"; open(a+"/report.txt","w").write(W); open(a+"/other.txt","w").write("ANOTHER, not committed\n")
if "staged" in sys.argv: open(a+"/new.txt","w").write("NEW FILE staged"); git(a,"add","new.txt")
at=tmp+"/now"
CODE=tc.SYNC.replace('"both" not in done["error"]','False')
def fresh(): shutil.rmtree(at,ignore_errors=True); shutil.copytree(D,at,symlinks=True)
fresh(); total,_=tc.cut_at(lib,tmp,0,CODE,at+"/a",at+"/a/"+i); print("steps",total, "after an undisturbed pull the file is right:", open(at+"/a/report.txt").read()==W)
lost=[]; still=[]
for s in range(1,total+1):
    fresh(); f=at+"/a"; tc.cut_at(lib,tmp,s,CODE,f,f+"/"+i)
    ok=lambda: all(os.path.exists(f+"/"+x) and open(f+"/"+x).read()==w for x,w in [("report.txt",W),("other.txt","ANOTHER, not committed\n")]+([("new.txt","NEW FILE staged")] if "staged" in sys.argv else []))
    x=ok(); g=sync.Git(f); g.cut and hasattr(g,"cut") and g.cut.finish(1); g.commit([f+"/"+i],"x"); g.pull(); y=ok()
    if not y: lost.append(s)
    if not x: still.append(s)
print("uncommitted work gone right after: %d steps %s; and after the next start and sync: %d %s"%(len(still),still[:12],len(lost),lost[:12]))
if lost:
    fresh(); f=at+"/a"; tc.cut_at(lib,tmp,lost[0],CODE,f,f+"/"+i); print("e.g.", repr(open(f+"/report.txt").read()), git(f,"stash","list") or "(no stash listed)")
