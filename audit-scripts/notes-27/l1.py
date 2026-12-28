"""38dfb5d9: former_names, _became's memory, _torn, an open notebook and names that change."""
from h1 import *
from kitenotes import aside
import random, resource
for _n in [n for n in globals() if n.startswith('t_')]: del globals()[_n]
def t_names(tmp):
    """Random graphs of names, cycles among them: whatever can be reached and is there must be found; and time."""
    rnd = random.Random(5); bad = n = 0; was = crypt.open_names, crypt.former_pairs; crypt.former_pairs = lambda *a: []; crypt.open_names = lambda k, i, d: LISTS[d]
    global LISTS
    def names(lists, there):
        global LISTS; LISTS = {str(i): l for i, l in enumerate(lists)}; return crypt.former_names("k", "id", {"files": "0", "more_files": [str(i) for i in range(1, len(lists))]}, there)
    for turn in range(30000):
        pool = "abcdefg"[:rnd.randint(2, 7)]; lists = [{x: rnd.choice(pool) for x in rnd.sample(pool, rnd.randint(1, len(pool)))} for _ in range(rnd.randint(1, 4))]; there = {x for x in pool if rnd.random() < .4}
        out = names(lists, there.__contains__); n += 1
        for old in out:
            seen, todo = set(), [old]
            while todo:
                x = todo.pop()
                for l in lists:
                    if x in l and l[x] not in seen: seen.add(l[x]); todo.append(l[x])
            if out[old] not in seen | {old} or (seen & there) - {old} and out[old] not in there:
                bad += 1
                if bad < 4: print("    BAD", lists, "there", there, old, "->", out[old])
    print("   ", n, "graphs, bad", bad)
    for N, chain in ((3000, 1), (3000, 8), (300, 20)):
        lists = [{"p%d.%d" % (i, k): "p%d.%d" % (i, k + 1) for i in range(N)} for k in range(chain)] if chain < 101 else [{"q%d" % i: "q%d" % (i + 1) for i in range(chain)}]; at = time.time(); names(lists, lambda x: False); print("    %d pictures, %d names each: %.2f s" % (N, chain, time.time() - at))
    crypt.open_names, crypt.former_pairs = was
def t_join(tmp):
    """Both put a password on by themselves (two sealed names for each picture), one joins; then change, take off, seal again."""
    for keep in ("ours", "theirs"):
        for then in ("change", "off", "off,on", "change,change", "off by the other"):
            a, b, p1, p2 = begin(tmp, keep + then.replace(",", "").replace(" ", "")); a.nb().encrypt("one"); go(a); nb = b.nb(); nb.encrypt("two"); b.git.commit([b.path], "x")
            r = b.git.pull(); theirs = json.loads(git(b.folder, "show", "origin/main:%s/notebook.json" % os.path.basename(b.path)))["encryption"]; nb = b.nb("two"); nb.join(theirs, crypt.unlock("one", theirs, nb.id), keep); r = rounds(b, a); w = "two" if keep == "ours" else "one"
            x = a if "other" in then else b; nb = x.nb(w)
            for op in then.split(","):
                if op == "change": nb.change_password("three" if w != "three" else "four"); w = nb and ("three" if w != "three" else "four")
                elif op.startswith("off"): nb.decrypt()
                else: nb.encrypt("three"); w = "three"
            y = b if x is a else a; n = model.open_notebook(y.path); n.unlock("two" if keep == "ours" else "one"); y.add(n, p1, dict(n.page(p2)["items"][0], id="copy", t=model.now_ms())); y.git.commit([y.path], "x")
            r2 = rounds(x, y); print("  ", keep, then, r, r2 or "synced", look(x), "|", "same" if look(x) == look(y) else look(y), flush=True)
def t_torn(tmp):
    """The notebook is the whole repository, and the person has folders `assets` and `pages` of his own in it."""
    for own in (False, True):
        t = tmp + "/o%d" % own; os.makedirs(t); sh(t, "git init -q -b main a"); me(t + "/a"); nb = model.create(t, "N")
        for n in os.listdir(nb.path): shutil.move(os.path.join(nb.path, n), t + "/a/" + n)
        if own:
            for i in range(20000): d = t + "/a/web%d/assets" % (i // 500); os.makedirs(d, exist_ok=True); open(d + "/%d.png" % i, "w").write(str(i))
        c = Computer(t, "a"); c.git = sync.Git(t + "/a"); calls = [0]; was = c.git.aside._add
        def add(rel): calls[0] += 1; was(rel)
        c.git.aside._add = add; sh(t + "/a", "git add -A; git commit -qm x"); ts = []
        for i in range(4): c.add(c.nb(), c.nb().page_ids[0], text("t%d" % i, "w")); at = time.time(); r = c.git.commit([c.path], "x"); ts.append("%.2f" % (time.time() - at)); assert r["committed"], r
        print("    own folders" if own else "    none", "| 4 commits, _add called", calls[0], "times", ts)
def t_memory(tmp):
    for k in dir(sync):
        if k.endswith("_TIMEOUT"): setattr(sync, k, 900)
    """A notebook with many pictures gets a password here, while the other computer copies one of them."""
    MB = int(os.environ.get("MB", "150")); a, b = pair(tmp, "m"); nb = a.nb(); p1 = nb.page_ids[0]; p2 = nb.add_page(); a.add(nb, p2, *[picture(nb, "p%d" % i, (b"%d" % i) * (3 << 19)) for i in range(MB // 3)]); sync_all(a, b)
    a.nb().encrypt("one"); print("    a:", go(a)); n = b.nb(); b.add(n, p1, dict(n.page(p2)["items"][0], id="copy", t=model.now_ms())); b.git.commit([b.path], "x"); sh(b.folder, "git fetch -q"); st = tmp + "/m/copy"; shutil.copytree(os.path.dirname(b.folder), st, symlinks=True)
    for lib in (NOTES, "/keep/at8a9/packages/kite-notes/usr/lib/kite/notes"):
        now = tmp + "/m/now"; shutil.rmtree(now, ignore_errors=True); os.rename(st, now) if lib != NOTES else shutil.copytree(st, now, symlinks=True); f = now + "/" + os.path.basename(b.folder); sh(f, "git remote set-url origin " + os.path.join(b.folder, git(b.folder, "remote", "get-url", "origin").strip()))
        code = "import sys, time; sys.path.insert(0, %r)\nfrom kitenotes import sync\ng = sync.Git(%r); at = time.time(); r = g.pull()['error']; print('%%.1f s' %% (time.time() - at), r, [l.split()[1] for l in open('/proc/self/status') if l.startswith('VmHWM')][0], 'kB at most')" % (lib, f)
        print("    %d MB," % MB, "8a96bc3c" if "at8a9" in lib else "now", subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True), flush=True)
main(globals()) if __name__ == "__main__" else None
