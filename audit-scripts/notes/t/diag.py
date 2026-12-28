import os; os.environ["TREE"]="/work/fix"
from base import *
D,nid=sys.argv[1],sys.argv[2]
pws=open(D+"/passwords").read().split("\n")[:-1]
for r in map(json.loads,open(D+"/ledger")):
    if r["op"] in("pw","told","closed","LOCKEDOUT","RAISED","failed") : print({k:str(v)[:160] for k,v in r.items()})
cache={}
def key(enc):
    if enc["salt"] not in cache:
        cache[enc["salt"]]=None
        for p in pws:
            try: cache[enc["salt"]]=(crypt.unlock(p,enc,nid),p); break
            except ValueError: pass
    return cache[enc["salt"]]
for f in "ab":
    F=D+"/"+f; print("=====",f)
    hist=git(F,"log","--all","--reverse","--format=%h %an %p|%s","--",nid+"/notebook.json").splitlines(); prev=None; keys={}
    for l in hist:
        h=l.split()[0]
        try: nb=json.loads(git(F,"show",h+":"+nid+"/notebook.json"))
        except Exception as e: print(l,"none"); continue
        e=nb.get("encryption"); s=e and (key(e) or [0,"?"])[1]
        if e and key(e): keys[key(e)[1]]=key(e)[0]
        if s!=prev: print("  ",l,"->",s,"prev" if e and e.get("previous") else "", len((e or {}).get("older",[])), "start", (e or {}).get("start","")[:6] or (e or {}).get("salt","")[:6])
        prev=s
    nb=model.open_notebook(F+"/"+nid); print("now", nb.encrypted and key(nb.data["encryption"])[1], nb.data.get("encryption",{}).keys())
    if nb.encrypted:
        nb.use_key(key(nb.data["encryption"])[0]); print("  chain opens:", len(nb.codec.older))
        for p in nb.page_ids:
            for i in nb.page(p)["items"]:
                if "enc" in i:
                    k=[n for n,x in keys.items() if crypt.ItemCodec(x,nid).decrypt(i)]; print("   locked item",p[:5],i["id"],i["type"],"opens with",k)
