from base import *
def picture_off():
    "A takes the password off, B copies/moves a picture meanwhile"
    a, b = pair(); n = a.nb(); p = n.page_ids[0]
    pic = n.add_asset(b"PICTURE-BYTES"*99, "png")
    add(n, p, {"id":"pic","type":"image","asset":pic,"x":0,"y":0,"w":9,"h":9,"t":1})
    n.encrypt("first words"); a.go(); b.go()
    n = a.nb("first words"); n.decrypt()
    m = b.nb("first words"); m.duplicate_page(p)
    it = m.page(p)["items"][0]; m.page(p)["items"] = [dict(it, x=500, t=model.now_ms())]; m.save_page(p); m.save_notebook()
    for _ in range(3): b.go(); a.go()
    for c in (a, b):
        n = c.nb("first words"); print(n.encrypted, n.locked)
        for q in n.page_ids:
            for i in n.page(q)["items"]: print("  ", q[:5], i.get("asset"), (n.asset_bytes(i["asset"]) or b"GONE")[:20])
        print("  ", os.listdir(c.path + "/assets"))
def picture_on():
    "A puts a password on, B adds a picture and strokes meanwhile (plain)"
    a, b = pair(); a.go(); b.go()
    n = a.nb(); n.encrypt("first words")
    m = b.nb(); p = m.page_ids[0]; pic = m.add_asset(b"PLAINPICTURE"*99, "png")
    add(m, p, {"id":"pic","type":"image","asset":pic,"x":0,"y":0,"w":9,"h":9,"t":1}, text("t1", "SECRETWORDS"))
    for _ in range(3): b.go(); a.go()
    for c in (a, b):
        w = Window(c.nb("first words"), c.git); w.write(p, S("later"+c.folder[-1])); w.save_now(); c.go()
    a.go(); b.go()
    print(show(a, "first words"))
    for c in (a, b): print(subprocess.run("grep -rlE 'PLAINPICTURE|SECRETWORDS' --exclude-dir=.git %s" % c.folder, shell=True, capture_output=True, text=True).stdout)
def leftover_plain():
    "a picture rubbed out before the password was put on; an orphan page"
    a, b = pair(); n = a.nb(); p = n.page_ids[0]; pic = n.add_asset(b"PLAINPICTURE"*99, "png")
    add(n, p, {"id":"pic","type":"image","asset":pic,"x":0,"y":0,"w":9,"h":9,"t":1})
    add(n, p); n.page(p)["items"] = []; n.save_page(p)
    n.encrypt("first words"); print(os.listdir(a.path+"/assets"))
def renames():
    "both delete the same page and add a new one"
    a, b = pair(); n = a.nb(); q = n.add_page(items=[]); a.go(); b.go()
    for c in (a, b):
        m = c.nb(); m.reload(); m.delete_page(q); m.add_page(items=[]); m.save_notebook()
    a.go(); print("b:", b.go()); print("b again:", b.go())
    print(show(b))
def rename_notebook_dir():
    "A deletes a notebook and makes a new one; B adds a page to the old one"
    a, b = pair(); n = a.nb(); a.go(); b.go()
    a2 = model.create(a.folder, "Second"); 
    for k in range(3): a2.add_page(items=[text("k%d"%k, "some words %d"%k)])
    a.git.commit([a2.path], "x"); a.go(); b.go()
    m = model.open_notebook(os.path.join(b.folder, a2.id)); np = m.add_page(items=[text("new", "WRITTEN ON B")]); b.git.commit([m.path], "x")
    shutil.copytree(a2.path, a.folder+"/keep")
    a3 = model.create(a.folder, "Third")
    for q in a2.page_ids: 
        a3.add_page(items=[dict(i) for i in a2.page(q)["items"]])
    shutil.rmtree(a2.path); shutil.rmtree(a.folder+"/keep")
    a.git.commit([a2.path, a3.path], "x"); a.go(); b.go(); a.go(); 
    for c in (a, b):
        print(c.folder[-1])
        for nb in model.list_notebooks(c.folder): print("  ", nb.title, nb.id==a2.id, [[i.get("text") for i in nb.page(p)["items"]] for p in nb.page_ids], nb.damaged)
        print(git(c.folder, "status", "--porcelain"))
for f in (picture_off, picture_on, leftover_plain, renames, rename_notebook_dir): case(f)
