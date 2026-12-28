from base import *
def off_and_on():
    "B takes the password off and later puts a new one on; A, offline, writes with the first"
    for between in (False, True):
        a, b = pair(); n=a.nb(); p=n.page_ids[0]; add(n,p,text("t0","OLD")); n.encrypt("first words"); a.go(); b.go()
        n=a.nb("first words"); add(n,p,text("t1","WRITTEN ON A")); a.git.commit([a.path],"x")
        m=b.nb("first words"); m.decrypt(); 
        if between: b.go()
        m=b.nb(); m.encrypt("second words"); b.go(); a.go(); b.go()
        for pw in ("second words","first words"):
            try: print("  synced between:", between, "|", pw, "->", show(b,pw))
            except AssertionError as e: print("  ", pw, "->", e)
        w=Window(a.nb("second words"),a.git); 
        try: w.nb.decrypt(); print("   password off:", show(a))
        except ValueError as e: print("   password off:", e)
case(off_and_on)
