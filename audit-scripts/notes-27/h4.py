"""The same in a notebook that git knows already (cloned): new pages, a first picture. And which pathspecs git 2.47 gets right."""
from b1 import *
for _n in [n for n in globals() if n.startswith('t_')]: del globals()[_n]
def t_known(tmp):
    for n, sub in enumerate(("", "abc", "Meine Notizen", "Documents/notes", "a/b/c/d/e/f")):
        t = os.path.join(tmp, "p%d" % n); os.makedirs(t); bare = hub(t); computer(t, "a", bare); root = os.path.join(t, "a", sub) if sub else t + "/a"; os.makedirs(root, exist_ok=True)
        nb = model.create(root, "N"); sh(t + "/a", "git add -A; git commit -qm by-hand; git push -q origin HEAD:main"); clone(t, "b", bare); me(t + "/b"); g = sync.Git(root); c = Computer(root, nb.id)
        p2 = nb.add_page(); c.add(nb, p2, picture(nb)); c.add(nb, nb.page_ids[0], text("t", "words")); r = [g.commit([nb.path], "x"), g.pull(), g.push()]
        b = Computer(os.path.join(t, "b", sub) if sub else t + "/b", nb.id); sh(t + "/b", "git pull -q"); nb2 = model.open_notebook(b.path)
        print("  ", repr(sub), [x["error"] for x in r if x["error"]], g.status()["message"], "| not in git:", repr(sh(t + "/a", "git status --porcelain -uall").replace(nb.id, "ID")), "| on the other computer: pages", len(nb2.page_ids), "words", [i.get("text") for i in nb2.page(nb2.page_ids[0])["items"]], "picture's page file there:", os.path.exists(nb2.page_path(p2)))
def t_specs(tmp):
    specs = {"now": sync.TEMP_EXCLUDES, "assets/*.part": (":(exclude,glob)**/.kite-notes-*", ":(exclude,glob)**/.kite-notes-*/**", ":(exclude,glob)**/assets/*.part"), "icase none": ()}
    for k, ex in specs.items():
        out = []
        for i, sub in enumerate(("", "abc/", "Meine Notizen/", "Documents/notes/", "a/b/c/d/e/f/", "x" * 60 + "/", "y" * 200 + "/z/")):
            t = tmp + "/%s%d" % (k[:3], i); d = t + "/" + sub + "abcdefabcdef"; os.makedirs(d + "/pages"); os.makedirs(d + "/assets"); [open(d + f, "w").write("1") for f in ("/notebook.json", "/pages/a.json", "/assets/p.png", "/assets/p.png.part", "/pages/.kite-notes-x")]
            sh(t, "git init -q"); subprocess.run(["git", "add", "-A", "--", sub + "abcdefabcdef", *ex], cwd=t); out.append(sh(t, "git ls-files -z | tr -cd '\\0' | wc -c").strip())
        print("  ", k, "files of 3:", out)
main(globals())
