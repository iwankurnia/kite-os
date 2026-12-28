"""8a96bc3c end to end (LIB=/keep/at1497/packages/kite-notes/usr/lib/kite/notes: as before)."""
from h1 import *
from kitenotes import aside
for _n in [n for n in globals() if n.startswith('t_')]: del globals()[_n]
def t_link(tmp):
    """In one notebook a folder became a link (or the reverse), or a file a folder; another notebook in the same repository is written in."""
    for case in ("assets moved away and linked", "a file of the person's became a folder", "a link became a folder"):
        a, b = pair(tmp, case[:9].replace(" ", "")+str(len(case))); nb = a.nb(); a.add(nb, nb.page_ids[0], picture(nb)); W = a.path + "/mine"
        if "link became" in case: os.symlink("pages", W)
        else: open(W, "w").write("1")
        other = model.create(a.folder, "Other"); a.git.commit([other.path], "x"); r0 = rounds(a, b)
        if "linked" in case: shutil.move(a.path + "/assets", os.path.dirname(a.folder) + "/pics"); os.symlink(os.path.dirname(a.folder) + "/pics", a.path + "/assets")
        else: os.unlink(W); os.mkdir(W); open(W + "/in", "w").write("1")
        nb = a.nb(); a.add(nb, nb.page_ids[0], text("t", "after")); other.page(other.page_ids[0])["items"] = [text("o", "other notebook")]; other.save_page(other.page_ids[0]); other.save_notebook()
        r = [x["error"] for x in (a.git.commit([a.path], "x"), a.git.commit([other.path], "x"), a.git.pull(), a.git.push())]; b.git.pull(); o = model.open_notebook(os.path.join(b.folder, other.id))
        print("  ", case, r0, "| commit it, commit other, pull, push:", r, "| b has:", b.words(), [i["text"] for i in o.page(o.page_ids[0])["items"]], "| picture on the server:", "assets/" in git(a.folder, "ls-tree", "-r", "--name-only", "origin/main"), flush=True)
def t_unborn(tmp):
    bare = hub(tmp); sh(tmp, "git init -q -b main a"); me(tmp + "/a"); sh(tmp + "/a", "git remote add origin ../hub.git"); os.makedirs(tmp + "/a/Meine Notizen/x"); nb = model.create(tmp + "/a/Meine Notizen/x", "N"); g = sync.Git(tmp + "/a/Meine Notizen/x"); print("   ", g.commit([nb.path], "x"), g.push()["error"], repr(sh(tmp + "/a", "git ls-tree -r --name-only origin/main; git status --porcelain")))
def t_race(tmp):
    """Files that go, come, or change between the two commands."""
    a, b = pair(tmp); g = a.git; was = g._git; n = [0]
    def slow(args, *x, **k):
        if args[:1] == ["update-index"] and "--stdin" in args:
            n[0] += 1; p = a.path + "/pages/"
            if n[0] % 4 == 1: os.unlink(p + "gone.json") if os.path.exists(p + "gone.json") else None
            if n[0] % 4 == 2: open(p + "late.json", "w").write("{}")
            if n[0] % 4 == 3: os.unlink(p + "late.json"); os.mkdir(p + "late.json")
        return was(args, *x, **k)
    g._git = slow
    for i in range(4):
        open(a.path + "/pages/gone.json", "w").write("{}"); a.add(a.nb(), a.nb().page_ids[0], text("t%d" % i, "w%d" % i)); print("   ", i, g.commit([a.path], "x")["error"], repr(sh(a.folder, "git status --porcelain -uall")))
def t_time(tmp):
    a, b = pair(tmp); nb = a.nb(); page = open(nb.page_path(nb.page_ids[0])).read()
    for k in range(5000): open(a.path + "/pages/%012x.json" % k, "w").write(page.replace("}", " " * (k % 50) + "}", 1))
    def T(what): at = time.time(); r = a.git.commit([a.path], "x"); print("    %-28s %.2f s" % (what, time.time() - at), r["error"] or r["committed"], flush=True)
    T("5,000 new files"); T("nothing new"); a.add(a.nb(), a.nb().page_ids[0], text("t", "w")); T("one page"); [open(a.path + "/pages/%012x.json" % k, "a").write("\n") for k in range(5000)]; T("5,000 changed"); [os.unlink(a.path + "/pages/%012x.json" % k) for k in range(5000)]; T("5,000 deleted")
def t_sealed_odd(tmp):
    for sub in ("Meine Notizen/über [a*] 'x' \"q\"/-d :(top)", ":(top)/x", ":x", "a\nb/c\td", "x" * 100, "NB-IS-ROOT"):
        t = os.path.join(tmp, "x%d" % len(sub)); os.makedirs(t); bare = hub(t); computer(t, "a", bare); sh(t + "/a", "git commit -q --allow-empty -m x; git push -q origin HEAD:main"); clone(t, "b", bare); me(t + "/b"); rt = "ROOT" in sub; root = lambda c: os.path.join(t, c) if rt else os.path.join(t, c, sub)
        try:
            os.makedirs(root("a"), exist_ok=True); nb = model.create(root("a"), "N"); name = nb.id
            if rt:
                for n in os.listdir(nb.path): shutil.move(os.path.join(nb.path, n), t + "/a/" + n)
                os.rmdir(nb.path); name = "."
            A = Computer(root("a"), name); r = [A.git.commit([A.path], "x")["error"], A.git.push()["error"], sync.Git(t + "/b").pull()["error"]]; B = Computer(root("b"), name)
            nb = A.nb(); p1 = nb.page_ids[0]; p2 = nb.add_page(); A.add(nb, p2, picture(nb, data=b"PASSPORT" * 99)); r += rounds(A, B); A.nb().encrypt("one"); n = B.nb(); B.add(n, p1, dict(n.page(p2)["items"][0], id="copy", t=model.now_ms())); r += rounds(A, B)
            shutil.rmtree(tmp + "/back", ignore_errors=True); os.makedirs(tmp + "/back")
            if not rt: shutil.rmtree(B.path); B.git.commit([B.path], "x"); B.git.bring_back(B.path, tmp + "/back", None)
            print("  ", repr(sub[:42]), [x for x in r if x] or "synced", look(A), "| bring_back:", sorted(os.listdir(tmp + "/back")), flush=True)
        except Exception as e: print("  ", repr(sub[:42]), "RAISED", repr(e)[:250], r)
def t_knew(tmp):
    """What a sealed is not shown on its page any more, or goes in the same commit; b has copied the picture meanwhile."""
    for case in ("rubbed out, commit, password", "rubbed out and password in one commit", "page deleted, commit, password", "password and page deleted in one commit"):
        a, b, p1, p2 = begin(tmp, case.replace(" ", "").replace(",", "")); nb = a.nb(); gone = lambda: (nb.delete_page(p2) if "page" in case else (nb.page(p2).update(items=[]), nb.save_page(p2), nb.save_notebook()))
        if case.startswith("password"): nb.encrypt("one"); gone()
        else:
            gone(); a.git.commit([a.path], "x") if "commit," in case else None; nb.encrypt("one")
        a.git.commit([a.path], "x"); n = b.nb(); b.add(n, p1, dict(n.page(p2)["items"][0], id="copy", t=model.now_ms())); r = rounds(a, b); print("  ", case, r or "synced", look(a), "| on the server:", sorted(x[-9:] for x in git(a.folder, "ls-tree", "-r", "--name-only", "origin/main").split("\n") if "assets" in x), flush=True)
main(globals()) if __name__ == "__main__" else None
