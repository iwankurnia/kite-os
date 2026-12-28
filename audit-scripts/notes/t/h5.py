from base import *
def encrypted_no_news():
    "B's plain items after A's password: does opening, looking, closing seal them?"
    a, b = pair(); a.go(); b.go(); n=a.nb(); n.encrypt("first words"); m=b.nb(); p=m.page_ids[0]; add(m,p,text("t1","SECRETWORDS")); 
    for _ in range(3): b.go(); a.go()
    w=Window(a.nb("first words"),a.git); w.save_now(); q=w.nb.page_ids[0]; w.add_page(); w.save_now(); w.nb.change_password("second words") if "x" in sys.argv else None
    a.go(); b.go()
    print("  readable on the disk:", subprocess.run("grep -rl SECRETWORDS --exclude-dir=.git .", shell=True, cwd=a.folder, capture_output=True, text=True).stdout.split())
def dup_simple():
    "password changed on A; B wrote a text with the old one; both draw one stroke, nothing else"
    a, b = pair(); n=a.nb(); p=n.page_ids[0]; n.encrypt("first words"); a.go(); b.go()
    m=b.nb("first words"); add(m,p,text("t1","HELLO")); n=a.nb("first words"); n.change_password("second words"); a.go(); b.go(); a.go()
    for c in (a,b): w=Window(c.nb("second words"),c.git); w.write(p,S("s"+c.folder[-1])); w.save_now(); c.git.commit([c.path],"x")
    a.go(); b.go(); a.go(); print("  ", show(a,"second words"))
def rebase_hand():
    "Notes was cut in a merge; the person has a rebase under way"
    a, b = pair(); open(a.folder+"/own.txt","w").write("base\n"); git(a.folder,"add","own.txt"); git(a.folder,"commit","-qm","own"); a.go(); git(a.folder,"push","-q"); git(b.folder,"pull","-q")
    for c in (a,b): open(c.folder+"/own.txt","w").write("from %s\n"%c.folder[-1]); git(c.folder,"commit","-qam","own %s"%c.folder[-1])
    git(b.folder,"push","-q"); git(a.folder,"fetch","-q"); M=git(a.folder,"rev-parse","origin/main").strip(); H=git(a.folder,"rev-parse","HEAD").strip()
    model.write_text(a.git.cut.path, "%s %s\n"%(M,H)); subprocess.run(["git","rebase","origin/main"],cwd=a.folder,capture_output=True)
    open(a.folder+"/own.txt","w").write("an hour of careful work\n"); g=sync.Git(a.folder); print("  finish:", g.cut.finish(1), repr(open(a.folder+"/own.txt").read()), "rebase there", g.busy())
for f in (encrypted_no_news, dup_simple, rebase_hand): case(f)
