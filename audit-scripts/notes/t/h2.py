from base import *
def hand_merge():
    "Notes was cut in a merge; the person merges the same commit by hand, resolves for an hour, opens Notes"
    a, b = pair()
    open(a.folder+"/own.txt","w").write("base\n"); git(a.folder,"add","own.txt"); git(a.folder,"commit","-qm","own"); a.go(); b.go(); 
    git(b.folder,"pull","-q")
    for c in (a,b):
        open(c.folder+"/own.txt","w").write("from %s\n"%c.folder[-1]); git(c.folder,"commit","-qam","own %s"%c.folder[-1])
    git(b.folder,"push","-q"); git(a.folder,"fetch","-q")
    M = git(a.folder,"rev-parse","origin/main").strip(); H = git(a.folder,"rev-parse","HEAD").strip()
    model.write_text(a.git.cut.path, "%s %s\n"%(M,H))   # as a SIGKILL during Notes' merge leaves it
    subprocess.run(["git","merge","origin/main"],cwd=a.folder,capture_output=True)
    open(a.folder+"/own.txt","w").write("an hour of careful work\n"); git(a.folder,"add","own.txt")
    g = sync.Git(a.folder); print("finish:", g.cut.finish(1), "| merge still there:", os.path.exists(a.folder+"/.git/MERGE_HEAD"), "| own.txt:", repr(open(a.folder+"/own.txt").read()))
def ignored():
    "the repository's own .gitignore has *.png"
    a, b = pair(); open(a.folder+"/.gitignore","w").write("*.png\n*.pdf\n"); git(a.folder,"add","."); git(a.folder,"commit","-qm","i"); git(a.folder,"push","-q")
    n = a.nb(); p = n.page_ids[0]; pic = n.add_asset(b"PIC"*99, "png"); add(n, p, {"id":"pic","type":"image","asset":pic,"x":0,"y":0,"w":9,"h":9,"t":1})
    print(a.go(), a.git.status()["message"]); b.go(); m = b.nb(); print("b's picture:", m.asset_bytes(pic))
def branch_renamed():
    "main became master on the server"
    a, b = pair(); a.go(); b.go()
    git(b.folder,"branch","-m","trunk"); git(b.folder,"push","-qu","origin","trunk"); hub_ = git(a.folder,"remote","get-url","origin").strip(); git(hub_,"symbolic-ref","HEAD","refs/heads/trunk"); git(hub_,"branch","-D","main")
    b.git = sync.Git(b.folder); n = b.nb(); add(n, n.page_ids[0], S("fromB")); print("b", b.go())
    print("a pull:", a.git.pull(), a.git.status()["message"])
def linked():
    "the notes folder is reached by a link (Documents moved to another disk)"
    a, b = pair(); a.go(); link = SB+"/link"; os.path.lexists(link) and os.unlink(link); os.symlink(a.folder, link)
    l = C(link, a.id); w = Window(l.nb(), l.git); seen=[]; l.git.on_changed = lambda ch: (seen.extend(ch), w._files_changed(ch))
    n = b.nb(); add(n, n.page_ids[0], S("fromB")); b.go(); l.git.pull()
    print("window shows:", [i["id"] for i in w.nb.page(w.nb.page_ids[0])["items"]], "told:", seen[:1], "nb.path", w.nb.path)
def deleted_and_new(pw=None):
    "A deletes a page and adds another; B writes on the deleted one"
    a, b = pair(); n = a.nb()
    if pw: n.encrypt(pw)
    q = n.add_page(items=[]); a.go(); b.go()
    n.reload(); n.delete_page(q); r = n.add_page(items=[]); n.save_notebook(); a.go()
    m = b.nb(pw); add(m, q, text("t","WRITTEN ON B")); b.go(); a.go()
    print("deleted", q[:6], "new", r[:6], show(a, pw), show(b, pw)); print(git(a.folder,"status","--porcelain"))
def deleted_and_new_pw(): "...with a password"; deleted_and_new("first words")
def notebooks_encrypted():
    "A deletes an encrypted notebook and makes another with the same password; B writes a new page in the old"
    a, b = pair(); a.go(); b.go()
    x = model.create(a.folder, "Old", password="first words"); a.git.commit([x.path],"x"); a.go(); b.go()
    m = model.open_notebook(os.path.join(b.folder,x.id)); m.unlock("first words"); np = m.add_page(items=[]); m.page(np)["items"]=[text("t","WRITTEN ON B")]; m.save_page(np); m.save_notebook(); b.git.commit([m.path],"x")
    shutil.rmtree(x.path); y = model.create(a.folder,"New", password="first words"); a.git.commit([x.path,y.path],"x"); a.go(); b.go(); a.go()
    for c in (a,b):
        for nb in model.list_notebooks(c.folder):
            if nb.encrypted: nb.unlock("first words")
            print(c.folder[-1], nb.title, [[i.get("text") or "UNREADABLE" for i in nb.page(p)["items"]] for p in nb.page_ids], nb.damaged)
def dup_texts():
    "a password changed on A while B types; both go on writing: how often is each text there?"
    a, b = pair(); n = a.nb(); p = n.page_ids[0]; n.encrypt("first words"); a.go(); b.go()
    n = a.nb("first words"); n.change_password("second words")
    m = b.nb("first words"); add(m, p, *[text("t%d"%k,"word%d"%k) for k in range(3)])
    for _ in range(3): b.go(); a.go()
    for r in range(3):
        for c in (a,b):
            w = Window(c.nb("second words"), c.git); w.write(p, S("l%d%s"%(r,c.folder[-1]))); w.save_now(); c.git.commit([c.path],"x")
        for _ in range(2): a.go(); b.go()
    print(show(a,"second words"))
def orphan():
    "a page whose adding was cut, then a password"
    a, b = pair(); n = a.nb(); model.write_text(n.page_path("0123456789ab"), model.dumps_page({"id":"0123456789ab","format":1,"items":[text("t","SECRET")]}))
    open(n.page_path(n.page_ids[0]),"w").write('{"items": [ "SECRET2'); n = a.nb(); n.set_aside(n.page_ids[0]) ; n = a.nb(); n.encrypt("first words"); a.go(); 
    print(subprocess.run("grep -rlE SECRET --exclude-dir=.git .", shell=True, cwd=a.folder, capture_output=True, text=True).stdout)
for f in (hand_merge, ignored, branch_renamed, linked, deleted_and_new, deleted_and_new_pw, notebooks_encrypted, dup_texts, orphan): case(f)
