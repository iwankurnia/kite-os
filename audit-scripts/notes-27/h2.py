from b1 import *
for _n in [n for n in globals() if n.startswith('t_')]: del globals()[_n]
def t_p(tmp):
    for sub in (":(top)", "deep/-d :(top)", "x y/[a*] \"q\"/-d :(top)", "-d :(top)", "deep/:(top)", "a/-d", "[a*]", "[a*]/b", "y/[a*] z"):
        t = os.path.join(tmp, "p%d" % abs(hash(sub))); os.makedirs(t); bare = hub(t); computer(t, "a", bare); sh(t + "/a", "echo 1 > f; git add f; git commit -qm x; git push -q origin HEAD:main")
        root = t + "/a/" + sub; os.makedirs(root); nb = model.create(root, "N"); g = sync.Git(root)
        r = [g.commit([nb.path], "x"), g.pull(), g.push()]; print("  ", repr(sub), [x["error"] or x.get("committed", x.get("message")) for x in r], "tracked:", git(t + "/a", "ls-files", "-z").count("\0"), "server:", git(t + "/a", "ls-tree", "-r", "-z", "origin/main").count("\0"), "root", g.root == t + "/a", g.status()["message"])
main(globals())
