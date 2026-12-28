"""trace.py KEPT SIDE NOTEBOOK PAGE ITEM: which password seals the item in each commit, and which the notebook has"""
import sys,os,subprocess,json
sys.path[:0]=["/w/packages/kite-notes/usr/lib/kite/notes"]
from kitenotes import crypt
at,side,nb,page,item=sys.argv[1:6]
f="%s/%s"%(at,side); g=lambda *a: subprocess.run(["git","-c","safe.directory=*"]+list(a),cwd=f,capture_output=True,text=True).stdout
pw=open(at+"/passwords").read().split("\n")[:-1]
def js(rev,p):
    try: return json.loads(g("show","%s:%s"%(rev,p)))
    except ValueError: return None
keys={}
def key(e):
    s=e["salt"]
    if s not in keys:
        keys[s]=next(((n,crypt.derive(w,e)) for n,w in enumerate(pw) if crypt.fits(crypt.derive(w,e),e,nb)),None)
    return keys[s]
log=g("log","--topo-order","--reverse","--format=%h %p|%an|%s","--full-history","--","%s"%nb).strip().split("\n")
seen=[]
for l in log:
    h=l.split()[0]; n=js(h,nb+"/notebook.json"); e=(n or {}).get("encryption"); e and key(e)
last=None
for l in log:
    h=l.split()[0]; n=js(h,nb+"/notebook.json"); e=(n or {}).get("encryption"); pg=js(h,"%s/pages/%s.json"%(nb,page))
    it=next((i for i in (pg or {}).get("items",[]) if i["id"]==item),None)
    who="-" if it is None else "plain"
    if it and "enc" in it:
        who="?"
        for s,k in keys.items():
            if k:
                try: crypt.decrypt_bytes(k[1],nb,it["enc"],crypt._item_ad(it)); who="p%d"%k[0]
                except ValueError: pass
    row=(n and ("none" if not e else "p%s knows %s"%(key(e)[0],["p%s"%(keys[x][0]) if keys.get(x) else x[:4] for x in crypt.former_salts(e)[1:]])),who)
    if row!=last or " " in l.split("|")[0].strip()[8:]: print(l[:70].ljust(70),row)
    last=row
