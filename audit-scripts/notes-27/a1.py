from base import *
def go(c):
    r = [(n, d["error"]) for n, d in (("commit", c.git.commit([c.path], "x")), ("pull", c.git.pull()), ("push", c.git.push())) if not d["ok"]]
    return r
def rounds(a, b, n=2):
    out = []
    for i in range(n):
        for c in (a, b):
            for w in go(c): out.append((c.folder[-1], w))
    return out
def state(*cs):
    for c in cs:
        print("   ", c.folder[-1], git(c.folder, "rev-parse", "--short", "HEAD").strip(), "st:", repr(git(c.folder, "status", "--porcelain")), "left:", [f for f in os.listdir(c.git.gitdir) if "kite" in f or f.endswith(".lock")], c.words())
def base_pair(tmp, files={}):
    a, b = pair(tmp)
    for n, w in files.items():
        p = os.path.join(a.folder, n); os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f: f.write(w if isinstance(w, bytes) else w.encode())
    if files:
        git(a.folder, "add", "-A"); git(a.folder, "commit", "-qm", "own"); git(a.folder, "push", "-q", "origin", "main")
    sync_all(a, b)
    return a, b
N = [0]
def both_write(a, b):
    N[0] += 1
    for c, n in ((a, "A"), (b, "B")):
        nb = c.nb(); c.add(nb, nb.page_ids[0], text("t%s%d" % (n, N[0]), "by %s%d" % (n, N[0])))
def own(c, msg="own"):
    git(c.folder, "add", "-A"); git(c.folder, "commit", "-qm", msg); sh(c.folder, "git push -q origin HEAD:main", ok=False)

def t_autocrlf(tmp):
    a, b = base_pair(tmp, {"own.txt": "one\ntwo\n", "crlf.txt": "one\r\ntwo\r\n"})
    git(b.folder, "config", "core.autocrlf", "true")
    sh(b.folder, "git rm -q --cached -r . && git reset -q --hard")
    print("   b's page has CRLF:", b"\r\n" in open(b.nb().page_path(b.nb().page_ids[0]), "rb").read())
    both_write(a, b)
    print("   ", rounds(a, b)); state(a, b)
    with open(a.folder + "/crlf.txt", "ab") as f: f.write(b"three\r\n")
    with open(a.folder + "/own.txt", "ab") as f: f.write(b"three\n")
    own(a); both = both_write(a, b)
    print("   ", rounds(a, b)); state(a, b)
def t_names(tmp):
    odd = {"new\nline.txt": "a\n", '"quoted".txt': "a\n", "tab\there.txt": "a\n", " lead.txt": "a\n", "-dash.txt": "a\n", ":(top)magic.txt": "a\n", "back\\slash": "a\n", "sp ace/%s.txt" % ("n" * 240): "a\n", "[a]*?.txt": "a\n", "ünï.txt": "a\n", os.fsdecode(b"latin\xe9.txt"): "a\n"}
    a, b = base_pair(tmp, odd)
    for n in odd:
        with open(os.path.join(b.folder, n), "a") as f: f.write("b\n")
    own(b)
    both_write(a, b)
    print("   ", rounds(a, b)); state(a, b)
    print("   all there:", all(open(os.path.join(a.folder, n)).read() == "a\nb\n" for n in odd))
    # one uncommitted here, changed there
    for n in odd:
        with open(os.path.join(b.folder, n), "a") as f: f.write("c\n")
    own(b)
    for n in odd:
        with open(os.path.join(a.folder, n), "a") as f: f.write("mine\n")
        r = go(a); ok = open(os.path.join(a.folder, n)).read() == "a\nb\nmine\n"
        print("   uncommitted", repr(n[:20]), ok, r[-1:] )
        git(a.folder, "--literal-pathspecs", "checkout", "--", n)
    print("   ", rounds(a, b)); state(a, b)
def t_kinds(tmp):
    a, b = base_pair(tmp, {"f": "file\n", "d/x": "x\n", "d/y": "y\n", "run.sh": "#!/bin/sh\n", "l": "to link\n"})
    sh(b.folder, "rm f; mkdir f; echo in > f/in; rm -r d; echo now a file > d; chmod +x run.sh; rm l; ln -s run.sh l")
    own(b); both_write(a, b)
    print("   ", rounds(a, b)); state(a, b); print(sh(a.folder, "ls -lR f d run.sh l"))
    sh(b.folder, "rm -r f; echo f>f; rm d; mkdir d; echo z>d/z; chmod -x run.sh; rm l; echo l>l"); own(b); both_write(a, b)
    sh(a.folder, "echo loose > f/loose")
    print("   a loose file in f/:", rounds(a, b)); print(sh(a.folder, "ls -lR f d run.sh l; cat f/loose", ok=False))
    sh(a.folder, "rm f/loose"); print("   ", rounds(a, b)); state(a, b)
def t_filemode(tmp):
    a, b = base_pair(tmp, {"run.sh": "#!/bin/sh\n", "x": "1\n"})
    git(a.folder, "config", "core.fileMode", "false"); sh(a.folder, "chmod +x x")
    sh(b.folder, "chmod +x run.sh; echo 2 >> x"); own(b); both_write(a, b)
    print("   ", rounds(a, b)); state(a, b); print(sh(a.folder, "git ls-files -s run.sh x; cat x"))
def t_filter(tmp):
    a, b = pair(tmp)
    for c in (a, b):
        git(c.folder, "config", "filter.rot.clean", "tr a-z b-za"); git(c.folder, "config", "filter.rot.smudge", "tr b-za a-z"); git(c.folder, "config", "filter.rot.required", "true")
    open(a.folder + "/.gitattributes", "w").write("*.rot filter=rot\n*.json filter=rot\n"); open(a.folder + "/s.rot", "w").write("hello\n")
    own(a); print("   ", rounds(a, b)); both_write(a, b)
    open(b.folder + "/s.rot", "a").write("more\n"); own(b)
    print("   ", rounds(a, b)); state(a, b); print("   ", repr(open(a.folder + "/s.rot").read()), repr(git(a.folder, "cat-file", "blob", "HEAD:s.rot")))
def t_unmerged_index(tmp):
    a, b = base_pair(tmp, {"own.txt": "one\n", "other.txt": "o\n"})
    sh(a.folder, "echo stash > own.txt; git stash -q; echo commit > own.txt; git commit -qam c; git stash pop", ok=False)
    print("   before:", repr(git(a.folder, "status", "--porcelain")))
    both_write(a, b); open(b.folder + "/other.txt", "a").write("more\n"); own(b)
    was = open(a.folder + "/own.txt").read()
    print("   ", rounds(a, b)); print("   after:", repr(git(a.folder, "status", "--porcelain")), git(a.folder, "log", "--format=%s", "-3").split("\n"), a.words(), was == open(a.folder + "/own.txt").read())
    print("   stages", repr(git(a.folder, "ls-files", "-u")))
def t_ignored_in_the_way(tmp):
    a, b = base_pair(tmp, {".gitignore": "*.log\n"})
    open(a.folder + "/my.log", "w").write("precious\n")
    sh(b.folder, "echo theirs > my.log; git add -f my.log; git commit -qm l; git push -q origin HEAD:main"); both_write(a, b)
    print("   ", rounds(a, b)); print("   ", open(a.folder + "/my.log").read()); state(a, b)
def t_detached(tmp):
    a, b = base_pair(tmp); both_write(a, b); go(b)
    git(a.folder, "checkout", "-q", "--detach"); print("   ", go(a), a.git.status()["message"]); state(a, b)
    git(a.folder, "checkout", "-q", "main"); print("   back on main:", go(a), a.words(), repr(git(a.folder, "status", "--porcelain")))
def t_submodule(tmp):
    a, b = pair(tmp)
    sub = os.path.join(tmp, "sub"); git(tmp, "init", "-q", "-b", "main", sub); me(sub); sh(sub, "echo one >f; git add f; git commit -qm 1")
    sh(a.folder, "git -c protocol.file.allow=always submodule add -q %s sub; git commit -qm sub; git push -q origin main" % sub)
    sync_all(a, b); print("   b's sub after pull:", os.listdir(b.folder + "/sub"))
    sh(b.folder, "git -c protocol.file.allow=always submodule update -q --init")
    sh(sub, "echo two >f; git commit -qam 2"); sh(a.folder + "/sub", "git -c protocol.file.allow=always pull -q")
    own(a); both_write(a, b); print("   ", rounds(a, b)); state(a, b)
    sh(b.folder, "echo work > sub/f"); sh(sub, "echo three >f; git commit -qam 3"); sh(a.folder + "/sub", "git -c protocol.file.allow=always pull -q")
    own(a); both_write(a, b); print("   ", rounds(a, b)); state(a, b); print("   ", open(b.folder + "/sub/f").read())
    sh(a.folder, "git rm -qf sub; git commit -qm gone"); own(a) if 0 else sh(a.folder, "git push -q origin main", ok=False)
    both_write(a, b); print("   sub removed there:", rounds(a, b)); state(a, b); print("   ", os.path.exists(b.folder + "/sub/f"))
def t_worktree(tmp):
    a, b = base_pair(tmp, {"own.txt": "1\n"})
    wt = os.path.join(tmp, "wt"); sh(b.folder, "git checkout -q -b side; git worktree add -q %s main" % wt)
    w = Computer(wt, os.path.basename(b.path)); print("   gitdir", w.git.gitdir.replace(tmp, ""))
    both_write(a, w); open(a.folder + "/own.txt", "a").write("2\n"); own(a)
    print("   ", rounds(a, w)); state(a, w)
def t_separate_dir(tmp):
    a, b = base_pair(tmp, {"own.txt": "1\n"})
    far = tempfile.mkdtemp(dir="/dev/shm"); sh(b.folder, "mv .git %s/g; echo gitdir: %s/g > .git" % (far, far))
    b = Computer(b.folder, os.path.basename(b.path)); both_write(a, b); open(a.folder + "/own.txt", "a").write("2\n"); sh(a.folder, "ln -s own.txt ln"); own(a)
    print("   ", rounds(a, b)); state(a, b); print(sh(b.folder, "ls -la; cat own.txt")); shutil.rmtree(far)
if __name__ == "__main__": main(globals())  # HELPERS
