"""New notebook in a folder of the repository that git does not know yet: committed? (nothing is said when it is not)"""
from b1 import *
for _n in [n for n in globals() if n.startswith('t_')]: del globals()[_n]
def t_p(tmp):
    n = 0
    for known in (False, True):
        for sub in ("abc", "abcd", "abcde", "abcdef", "abcdefg", "Meine Notizen", "Documents/notes", "a/b/c/d/e/f"):
            res = []
            for i in range(3):
                n += 1; t = os.path.join(tmp, "p%d" % n); os.makedirs(t); bare = hub(t); computer(t, "a", bare); root = t + "/a/" + sub; os.makedirs(root); sh(t + "/a", "echo 1 > f; git add f; git commit -qm x; git push -q origin HEAD:main")
                if known: open(root + "/README", "w").write("r"); sh(t + "/a", "git add -A; git commit -qm y")
                nb = model.create(root, "N"); g = sync.Git(root); r = [g.commit([nb.path], "x"), g.pull(), g.push()]; nb.add_page(); r += [g.commit([nb.path], "x"), g.pull(), g.push()]
                res.append(git(t + "/a", "ls-tree", "-r", "-z", "origin/main").count("notebook.json"))
            print("   folder", repr(sub), "known to git" if known else "new", "| on the server:", res, "| errors:", [x["error"] for x in r if x["error"]], "| says:", g.status()["message"], flush=True)
    t = tmp + "/raw"; os.makedirs(t + "/Meine Notizen/abcdefabcdef/pages"); sh(t, "git --version; git init -q; git commit -q --allow-empty -m x; echo 1 > 'Meine Notizen/abcdefabcdef/notebook.json'; echo 1 > 'Meine Notizen/abcdefabcdef/pages/a.json'", ok=False); me(t)
    for ex in (":(exclude,glob)**/.kite-notes-*", ":(exclude,glob)**/*.part", ":(exclude)*.part", ":(exclude,glob)**/.kite-notes-*/**"): print("    git add -A -- FOLDER", ex, "->", repr(sh(t, "git reset -q; git add -A -- 'Meine Notizen/abcdefabcdef' '%s'; git ls-files" % ex, ok=False)))
    print("   ", sh(t, "git --version"))
main(globals())
