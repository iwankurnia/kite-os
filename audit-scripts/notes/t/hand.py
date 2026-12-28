"""The person works in the same repository in a terminal while Notes syncs."""
from base import *
import random
secs=int(sys.argv[1]); rnd=random.Random(5); D=tempfile.mkdtemp(dir=SB); bare,a,b,i=two_computers(D)
sub=D+"/subrepo"; git(D,"init","-q","-b","main",sub); me(sub); open(sub+"/f","w").write("sub"); git(sub,"add","."); git(sub,"commit","-qm","s")
git(a,"-c","protocol.file.allow=always","submodule","add","-q",sub,"extern"); open(a+"/big.bin","wb").write(os.urandom(30_000_000)); open(a+"/list.txt","w").write(""); git(a,"add","."); git(a,"commit","-qm","own things"); git(a,"push","-q"); git(b,"pull","-q")
for f in (a,b):
    git(f,"config","commit.gpgsign","true"); git(f,"config","user.signingkey","NOKEY"); h=f+"/.git/hooks/pre-commit"; open(h,"w").write("#!/bin/sh\necho hook >> %s/hooks.log\nexit 1\n"%D); os.chmod(h,0o755)
led=D+"/ledger"; open(led,"w").close(); sides={"a":a,"b":b}
ps=[subprocess.Popen([sys.executable,"-W","ignore","/out/t/w.py",sides[n],n,str(77+k),str(secs),"pics,del,books",led],env=dict(os.environ),stderr=open(D+"/err","a")) for k,n in enumerate("ab")]
end=time.time()+secs-1; k=0; did=[]; fails=[]
H=["git","-c","commit.gpgsign=false","-c","core.hooksPath=/dev/null"]
def g(f,*x):
    r=subprocess.run(H+list(x),cwd=f,capture_output=True,text=True,env=dict(os.environ,GIT_EDITOR="sleep 0.3; true")); 
    if r.returncode: fails.append((x[0],r.stderr.strip()[:110]))
    return r.returncode
while time.time()<end:
    k+=1; f=rnd.choice((a,b)); own=f+"/own-%s.txt"%f[-1]; line="line %d"%k
    open(own,"a").write(line+"\n"); how=rnd.random()
    if how<.4: g(f,"add","own-%s.txt"%f[-1]); g(f,"commit","-m","own","--","own-%s.txt"%f[-1])
    elif how<.6: g(f,"add","own-%s.txt"%f[-1]); g(f,"commit")            # (with an editor)
    elif how<.7: g(f,"status"); g(f,"gc","-q")
    elif how<.8: g(f,"push")
    did.append((f[-1],line)); time.sleep(rnd.random()*.4)
for p in ps: p.wait(120)
for r in range(4):
    for f in (a,b):
        c=C(f,i); g(f,"add","own-%s.txt"%f[-1]); g(f,"commit","-m","own"); g(f,"push"); last=[x for x in (c.git.commit([f+"/"+y for y in os.listdir(f) if os.path.exists(f+"/"+y+"/notebook.json")],"z"),c.git.pull(),c.git.push()) if not x["ok"]]; g(f,"push")
rows=[json.loads(x) for x in open(led)]; print("last errors",last, "one head", git(a,"rev-parse","HEAD")==git(b,"rev-parse","HEAD"))
for f in (a,b): print(f[-1], "own lines lost:", [d for d in did if d[1] not in (open(f+"/own-%s.txt"%d[0]).read() if os.path.exists(f+"/own-%s.txt"%d[0]) else "").split("\n")][:5], "of", len(did), "| big", os.path.getsize(f+"/big.bin"), "| status", git(f,"status","--porcelain")[:200], "| hooks run by Notes", os.path.exists(D+"/hooks.log"))
gone=set(); 
for r in rows:
    if r["op"]=="gone":
        for ty,ident,w in r["what"]: gone.add(ident); gone|=set(w.split())
have=subprocess.run("cat */pages/*.json",shell=True,cwd=a,capture_output=True,text=True).stdout
print("made",sum(r["op"]=="made" for r in rows),"LOST",[r["what"] for r in rows if r["op"]=="made" and r["what"] not in gone and r["what"] not in have][:9])
from collections import Counter
for (o,w),v in Counter((r["op"],str(r.get("words"))[:150]) for r in rows if r["op"] not in("made","gone","rounds")).most_common(9): print("  ",v,o,w)
for x,v in Counter(fails).most_common(6): print("   the person's git:",v,x)
