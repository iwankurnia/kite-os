"""(1) three computers, real git: a merge commit looks to Aside._sealed like a sealing. (2) time of a pull with 5,000 commits behind it."""
from h1 import *
for _n in [n for n in globals() if n.startswith('t_')]: del globals()[_n]
def three(tmp, name):
    a, b, p1, p2 = begin(tmp, name); t = os.path.dirname(a.folder); clone(t, "c", os.path.join(a.folder, git(a.folder, "remote", "get-url", "origin").strip())); me(t + "/c"); return a, b, Computer(t + "/c", os.path.basename(a.path)), p1, p2
def t_merge_is_no_sealing(tmp):
    for case in ("older copy put back", "deleted, older copy put back"):
        a, b = pair(tmp, case[:5]); nb = a.nb(); p1 = nb.page_ids[0]; p2 = nb.add_page(); sync_all(a, b); old = git(a.folder, "rev-parse", "HEAD").strip(); name = os.path.basename(a.path)
        a.add(a.nb(), p2, picture(a.nb(), data=b"PASSPORT" * 99)); sync_all(a, b)
        t = os.path.dirname(a.folder); clone(t, "c", os.path.join(a.folder, git(a.folder, "remote", "get-url", "origin").strip())); me(t + "/c"); c = Computer(t + "/c", name)
        if "deleted" in case: shutil.rmtree(a.path); a.git.commit([a.path], "x")
        shutil.rmtree(a.path, ignore_errors=True); sh(a.folder, "git checkout -q %s -- %s" % (old, name)); a.git.commit([a.path], "x")   # a: as it was before the picture
        nb = a.nb(); nb.encrypt("one"); a.git.commit([a.path], "x")
        b.add(b.nb(), p1, text("b", "b")); print("  ", case, "| b:", go(b), "a:", go(a), look(a))           # a merges b's
        n = c.nb(); c.add(n, p1, dict(n.page(p2)["items"][0], id="copy", t=model.now_ms())); print("      c:", go(c), look(c)); r = rounds(a, b); print("      a:", r, look(a)); print("      b:", look(b))
def t_time(tmp):
    a, b, p1, p2 = begin(tmp, "long"); name = os.path.basename(a.path); k = [0]
    for c in (a,):       # 5,000 commits that each write a page, by fast-import
        head = git(c.folder, "rev-parse", "HEAD").strip(); out = []; page = json.load(open(c.nb().page_path(p1)))
        for i in range(5000):
            page["items"] = [text("t%d" % j, "w%d" % (i if j == i % 40 else j), 1000 + i) for j in range(40)]; d = json.dumps(page); l = json.dumps(dict(json.load(open(c.path + "/notebook.json")), modified=i))
            out.append("commit refs/heads/main\ncommitter x <x@x> %d +0000\ndata 1\nx\n%sM 100644 inline %s/pages/%s.json\ndata %d\n%s\nM 100644 inline %s/notebook.json\ndata %d\n%s\n" % (1700000000 + i, "from %s\n" % head if i == 0 else "", name, p1, len(d.encode()), d, name, len(l.encode()), l))
        subprocess.run(["git", "fast-import", "--quiet", "--force"], input="".join(out).encode(), cwd=c.folder, check=True); sh(c.folder, "git reset -q --hard; git push -q origin main")
    print("    commits", git(a.folder, "rev-list", "--count", "HEAD").strip()); at = time.time(); r = go(b); print("    b takes them: %.2f s" % (time.time() - at), r)
    a.nb().encrypt("one"); go(a); n = b.nb(); b.add(n, p1, dict(n.page(p2)["items"][0], id="copy", t=model.now_ms())); b.git.commit([b.path], "x"); b.git.fetch() if hasattr(b.git, "fetch") else None
    was = type(b.git.aside)._sealed; spent = []
    def timed(self, *x): t0 = time.time(); got = was(self, *x); spent.append(time.time() - t0); return got
    type(b.git.aside)._sealed = timed; at = time.time(); r = go(b); print("    pull with the password: %.2f s, _sealed %s" % (time.time() - at, ["%.2f" % s for s in spent]), r, look(b))
    type(b.git.aside)._sealed = was; at = time.time(); os.makedirs(tmp + "/back"); shutil.rmtree(b.path); b.git.commit([b.path], "x"); at = time.time(); b.git.bring_back(b.path, tmp + "/back", None); print("    bring_back: %.2f s" % (time.time() - at), os.listdir(tmp + "/back"))
    at = time.time(); os.makedirs(tmp + "/back2"); b.git.bring_back(b.path, tmp + "/back2", "nosuchsalt"); print("    bring_back, salt not found in 500: %.2f s" % (time.time() - at), os.listdir(tmp + "/back2"))
main(globals()) if __name__ == "__main__" else None
