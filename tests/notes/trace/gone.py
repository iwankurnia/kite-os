"""gone.py KEPT SIDE NOTEBOOK PAGE ITEM: commits in which the item is not there, though a parent has it"""
import sys,subprocess,json
at,side,nb,page,item=sys.argv[1:6]; f="%s/%s"%(at,side)
g=lambda *a: subprocess.run(["git"]+list(a),cwd=f,capture_output=True,text=True).stdout
def js(c,p):
    try: return json.loads(g("show","%s:%s"%(c,p)))
    except ValueError: return None
def state(c):
    n=js(c,nb+"/notebook.json"); p=js(c,"%s/pages/%s.json"%(nb,page))
    return ("nb " if n else "NO nb ")+("listed " if n and page in n["pages"] else "unlisted ")+("file " if p else "NO file ")+("item" if p and any(i["id"]==item for i in p["items"]) else "NO item")
st={}
for c in g("rev-list","--topo-order","--reverse","HEAD").split():
    st[c]=state(c); ps=g("rev-parse",c+"^@").split()
    if any(st[p]!=st[c] for p in ps) and any(st[p].endswith("e item") for p in ps):
        print(g("log","-1","--format=%h %an %s",c).strip()[:50],st[c])
        base=g("merge-base","--all",*ps).split() if len(ps)>1 else []
        for w,p in [("parent",p) for p in ps]+[("base",b) for b in base]: print("     ",w,p[:7],g("log","-1","--format=%an %s",p).strip()[:30],st[p])
