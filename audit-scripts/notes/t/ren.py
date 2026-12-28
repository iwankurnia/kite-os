from base import *
a, b = pair(); n = a.nb(); q = n.add_page(items=[]); a.go(); b.go()
for c in (a, b):
    m = c.nb(); m.delete_page(q); m.add_page(items=[])
a.go(); b.git.commit([b.path],"x"); git(b.folder,"fetch","-q")
for cfg in ([], ["-c","merge.renames=false"], ["-c","diff.renames=false"], ["-c","merge.renames=false","-c","merge.directoryRenames=false"]):
    for x in ([], ["-Xno-renames"]):
        r = subprocess.run(["git"]+cfg+["merge"]+x+["origin/main"], cwd=b.folder, capture_output=True, text=True); print(cfg, x, r.returncode, r.stdout[:400]); subprocess.run(["git","merge","--abort"],cwd=b.folder,capture_output=True); subprocess.run(["git","reset","-q","--hard","ORIG_HEAD"],cwd=b.folder) if r.returncode==0 else 0
print(git(b.folder,"log","--stat","--all","--format=%s %h","--graph"))
