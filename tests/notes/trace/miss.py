"""miss.py KEPT SIDE NOTEBOOK: the commits in which a listed page (first) has no file, while no parent has that"""
import sys,subprocess,json
at,side,nb=sys.argv[1:4]; f="%s/%s"%(at,side)
g=lambda *a: subprocess.run(["git"]+list(a),cwd=f,capture_output=True,text=True).stdout
def state(c):
    t={l.split("\t")[1]:l.split()[2] for l in g("ls-tree","-r",c,"--",nb+"/").splitlines()}
    try: n=json.loads(g("show","%s:%s/notebook.json"%(c,nb)))
    except ValueError: return None,t,None
    return [p for p in n["pages"] if "%s/pages/%s.json"%(nb,p) not in t],t,n
st={}
for c in g("rev-list","--topo-order","--reverse","HEAD").split():
    st[c]=state(c); ps=g("rev-parse",c+"^@").split()
    if st[c][0] and not any(st[p][0] for p in ps):
        print(g("log","-1","--format=%h %an %s",c).strip(),"missing",st[c][0]); print("   has",len(st[c][1]),"files",st[c][2] and st[c][2]["pages"])
        base=g("merge-base","--all",*ps).split() if len(ps)>1 else []
        for w,p in [("parent",p) for p in ps]+[("base",b) for b in base]:
            m,t,n=st[p]; print("  ",w,p[:7],g("log","-1","--format=%an %s",p).strip(),"notebook" if n else "NO notebook",len(t),"files",n and n["pages"])
