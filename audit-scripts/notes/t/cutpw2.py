"""Both have set a password; B's pull, which cannot merge, is ended at each step. What is on B then, and does the way out work?"""
from base import *
import test_cuts as tc
tmp=tempfile.mkdtemp(dir=SB); lib=tc.library(tmp); D=tmp+"/case"; os.makedirs(D); _bare,a,b,i=two_computers(D)
for f in (a,b): git(f,"remote","set-url","origin","../hub.git")
ga,gb=C(a,i),C(b,i); n=ga.nb(); p=n.page_ids[0]; add(n,p,S("OLD")); ga.go(); gb.go()
for c,w in ((ga,"first words"),(gb,"second words")): m=c.nb(); add(m,p,S("FROM"+c.folder[-1])); m.encrypt(w)
ga.go(); gb.git.commit([gb.path],"x")
at=tmp+"/now"; CODE=tc.SYNC.replace('"both" not in done["error"]','False')
def fresh(): shutil.rmtree(at,ignore_errors=True); shutil.copytree(D,at,symlinks=True); return C(at+"/a",i),C(at+"/b",i)
A,B=fresh(); total,_=tc.cut_at(lib,tmp,0,CODE,B.folder,B.path); print("steps",total)
foreign=[]; stuck=[]; lost=[]
for s in (155,157,160,315,322):
    A,B=fresh(); tc.cut_at(lib,tmp,s,CODE,B.folder,B.path); A,B=C(at+"/a",i),C(at+"/b",i); B.git.cut.finish(1); m=B.nb("second words")
    print(s, show(B,"second words")[1], sorted(os.listdir(B.path+"/pages")));
    if any("enc" in x for x in m.page(p)["items"]):
        foreign.append(s)
        B.go(True); m=B.nb("second words")
        try: m.decrypt()
        except ValueError: stuck.append(s); A.nb("first words").decrypt()
        for _ in range(3): B.go(True); A.go(True)
        sh=show(B,["first words","second words"]); words=[w for q in sh[1] for w in q[1]]
        if not {"OLD","FROMa","FROMb"}<=set(words) or "ENC!" in words: lost.append((s,words))
print("B's page has what only A's password opens after %d steps: %s"%(len(foreign),foreign[:20])); print("removing the password on B is refused:",len(stuck)); print("then, removed on A as told:",lost[:4],len(lost))
