import subprocess, os, shutil, sys
D="packages/kite-notes/usr/lib/kite/notes/kitenotes/"
M=[("no second look","aside.py","""        self._add_listed(["-o"], rel, lambda""","""        False and self._add_listed(["-o"], rel, lambda""","without_its_picture")]
part=int(sys.argv[1])
for i,(n,f,a,b,t) in enumerate(M):
    pass
    shutil.rmtree("/tmp/m",ignore_errors=True); shutil.copytree("/w","/tmp/m",symlinks=True,ignore=shutil.ignore_patterns(".git"))
    p="/tmp/m/"+D+f; s=open(p).read(); assert s.count(a)==1,(n,s.count(a)); open(p,"w").write(s.replace(a,b))
    r=subprocess.run([sys.executable,"-B","tests/notes/run.py",t],cwd="/tmp/m",capture_output=True,text=True)
    print(n,"|","CAUGHT" if r.returncode else "NOT CAUGHT",flush=True)
