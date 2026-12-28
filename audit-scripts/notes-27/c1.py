from b1 import *
for _n in [n for n in globals() if n.startswith('t_')]: del globals()[_n]
def t_flags(tmp):
    """git add -N, assume-unchanged, skip-worktree and a staged file of the person's: as they were after commits and merges of Notes."""
    a, b = base_pair(tmp, {"own.txt": "1\n", "au.txt": "1\n", "sw.txt": "1\n", "third.txt": "1\n", "st.txt": "1\n"})
    sh(a.folder, "echo local >> au.txt; git update-index --assume-unchanged au.txt; echo local >> sw.txt; git update-index --skip-worktree sw.txt; echo new > ita.txt; git add -N ita.txt; echo staged >> st.txt; git add st.txt; echo more >> st.txt; git rm -q --cached own.txt")
    look = lambda: sh(a.folder, "git ls-files -v au.txt sw.txt ita.txt st.txt own.txt; git status --porcelain; git diff --cached --stat | cat; cat au.txt sw.txt st.txt")
    was = look(); both_write(a, b); sh(b.folder, "echo 2 >> third.txt"); own(b); print("   ", rounds(a, b)); print("    as before:", look() == was); state(a, b)
    if look() != was: print(was, "----\n", look())
    for f in ("au.txt", "sw.txt", "st.txt", "own.txt"):
        sh(b.folder, "echo there >> " + f); own(b); print("   ", f, "changed there:", rounds(a, b, 1), look() == was); sh(b.folder, "git revert --no-edit HEAD; git push -q origin HEAD:main")
def t_merge_begins_during_fetch(tmp):
    """The person begins a merge (no conflict, --no-commit) while Notes waits for the server."""
    a, b = base_pair(tmp, {"own.txt": "1\n", "o2.txt": "1\n"})
    sh(a.folder, "git checkout -q -b feat; echo f > feat.txt; echo 2 >> own.txt; git add .; git commit -qm feat; git checkout -q main"); both_write(a, b); go(b)
    was = a.git._git
    def g(args, *x, **k):
        r = was(args, *x, **k)
        if args[0] == "fetch": print("    person:", sh(a.folder, "git merge --no-commit --no-ff feat", ok=False).strip().split("\n")[-1])
        return r
    a.git._git = g; r = go(a); a.git._git = was; print("   ", r); print(sh(a.folder, "git status --porcelain; ls .git | grep HEAD; git log --oneline --graph | cat"))
    print("    then:", sh(a.folder, "git commit -qm 'my merge'; git log --oneline --graph | head; cat own.txt feat.txt; git status --porcelain", ok=False)); print("   ", a.words())
def t_rebase_begins_during_fetch(tmp):
    a, b = base_pair(tmp, {"own.txt": "1\n"}); sh(a.folder, "echo a >> own.txt; git commit -qam mine"); 
    sh(a.folder, "git checkout -q -b up HEAD~1; echo u >> own.txt; git commit -qam up; git checkout -q main"); both_write(a, b); go(b)
    was = a.git._git
    def g(args, *x, **k):
        r = was(args, *x, **k)
        if args[0] == "fetch": print("    person:", sh(a.folder, "git stash -q; git rebase up; git stash pop", ok=False).strip().split("\n")[0])
        return r
    a.git._git = g; r = go(a); a.git._git = was; print("   ", r); print(sh(a.folder, "git status; git log --oneline --graph --all| cat"))
    print("    then:", sh(a.folder, "printf '1\\nu\\na\\n' > own.txt; git add own.txt; GIT_EDITOR=true git rebase --continue; git log --oneline --graph | head; git status", ok=False)); print("   ", a.words())
def t_moved_criss(tmp):
    """Two servers' worth of merges: both computers merge each other's commits directly (criss-cross), with a deleted page and passwords."""
    a, b = pair(tmp); nb = a.nb(); p2 = nb.add_page(items=[text("x", "on two")]); sync_all(a, b)
    git(a.folder, "remote", "add", "bb", b.folder); git(b.folder, "remote", "add", "aa", a.folder)
    both_write(a, b); a.git.commit([a.path], "x"); b.git.commit([b.path], "x")
    for c, r in ((a, "bb"), (b, "aa")): git(c.folder, "fetch", "-q", r)
    ha, hb = git(a.folder, "rev-parse", "HEAD").strip(), git(b.folder, "rev-parse", "HEAD").strip()
    a.git._merge(hb); b.git._merge(ha); print("    crossed", git(a.folder, "rev-parse", "HEAD") != git(b.folder, "rev-parse", "HEAD"))
    nb = a.nb(); nb.delete_page(p2); nb.encrypt("one"); a.git.commit([a.path], "x"); nb = b.nb(); b.add(nb, nb.page_ids[0], text("later", "later")); b.git.commit([b.path], "x")
    print("   ", go(a), go(b), go(a)); print("    a", a.words("one"), "b", b.words("one"))
main(globals()) if __name__ == "__main__" else None
