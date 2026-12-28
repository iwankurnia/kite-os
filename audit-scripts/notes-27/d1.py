from b1 import *
for _n in [n for n in globals() if n.startswith('t_')]: del globals()[_n]
def t_sha256(tmp):
    """Repositories made with git init --object-format=sha256."""
    bare = os.path.join(tmp, "hub.git"); sh(tmp, "git init -q --bare -b main --object-format=sha256 hub.git; git init -q -b main --object-format=sha256 a"); me(tmp + "/a"); sh(tmp + "/a", "git remote add origin ../hub.git")
    nb = model.create(tmp + "/a", "N"); a = Computer(tmp + "/a", nb.id); print("    first commit in an empty repository:", go(a), a.git.status()["message"])
    sh(a.folder, "git add -A; git commit -qm x; git push -qu origin main", ok=False); sh(tmp, "git clone -q hub.git b"); me(tmp + "/b"); b = Computer(tmp + "/b", nb.id)
    nb = a.nb(); p2 = nb.add_page(); print("    add", go(a), go(b)); nb = a.nb(); nb.delete_page(p2); both_write(a, b); print("    delete+merge", rounds(a, b)); 
    sh(a.folder, "echo s > staged.txt; git add staged.txt"); both_write(a, b); print("    with a staged file:", rounds(a, b)); print("   ", a.words(), b.words())
def t_unborn(tmp):
    a, b = base_pair(tmp, {"README": "r\n"})
    for case in ("empty", "same README untracked", "other README untracked", "README staged"):
        c = os.path.join(tmp, "c" + case.replace(" ", "")); os.makedirs(c); sh(c, "git init -q -b main; git remote add origin %s" % git(a.folder, "remote", "get-url", "origin").strip()); me(c)
        if case != "empty": open(c + "/README", "w").write("r\n" if "same" in case else "mine\n")
        if "staged" in case: sh(c, "git add README")
        cc = Computer(c, os.path.basename(a.path)); r = cc.git.pull(); print("   ", case, "|", r["error"], "|", repr(git(c, "status", "--porcelain")), os.path.exists(cc.path), open(c + "/README").read() if os.path.exists(c + "/README") else None)
def t_rename_both(tmp):
    """The person's files: renamed here, written on there; a folder renamed; the same name given to two."""
    a, b = base_pair(tmp, {"doc/a.txt": "".join("l%d\n" % i for i in range(30)), "doc/b.txt": "".join("k%d\n" % i for i in range(30))})
    sh(a.folder, "git mv doc papers; git commit -qm mv"); sh(b.folder, "echo more >> doc/a.txt; echo n > doc/new.txt; git add -A; git commit -qm more; git push -q origin HEAD:main"); both_write(a, b)
    print("   ", rounds(a, b)); print(sh(a.folder, "git ls-files; tail -1 papers/a.txt")); sh(a.folder, "git push -q origin main", ok=False); print("   ", rounds(b, a)); state(a, b)
main(globals()) if __name__ == "__main__" else None
