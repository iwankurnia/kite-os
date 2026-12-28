"""1497038b: Aside._sealed with real git. What a page shows must be there; what was sealed must not come back readable."""
from b1 import *
for _n in [n for n in globals() if n.startswith('t_')]: del globals()[_n]
PW = ("one", "two", "three", "four")
def look(c):
    nb = model.open_notebook(c.path)
    for w in PW:
        if nb.encrypted and nb.locked:
            try: nb.unlock(w)
            except ValueError: pass
    its = [(i["id"], i["asset"][-12:], nb.asset_bytes(i["asset"]) is not None) for p in nb.page_ids for i in nb.page(p)["items"] if i.get("type") == "image"]
    bg = [nb.asset_bytes(nb.page(p)["background"]["pdf"]) is not None for p in nb.page_ids if (nb.page(p).get("background") or {}).get("pdf")]
    return "%s%s%s readable: %s" % ("PICTURE GONE " if not all(x[2] for x in its) or not all(bg) else "", its, bg or "", nb._plain_files() if nb.encrypted else "(no password)")
def begin(tmp, name):
    a, b = pair(tmp, name); nb = a.nb(); p1 = nb.page_ids[0]; p2 = nb.add_page(); a.add(nb, p2, picture(nb, data=b"PASSPORT" * 99)); sync_all(a, b); return a, b, p1, p2
def edit(b, pid): b.add(b.nb(*PW[:0]), pid, text("w", "written by b"))
def t_sealed_then(tmp):
    """a puts the password on and then, before anything is synced, takes the page (or the picture) away; b writes on that page, or copies the picture."""
    for case, one in (("page deleted, own commit", 1), ("page deleted, same commit", 0), ("picture rubbed out; b copies it", 1), ("picture rubbed out; b duplicates the page", 1), ("page deleted; password taken off again", 1), ("page deleted; password changed", 1), ("nothing more", 1)):
        a, b, p1, p2 = begin(tmp, case.replace(" ", "").replace(";", "")); nb = a.nb(); nb.encrypt("one")
        if one: go(a) if 0 else a.git.commit([a.path], "x")
        if "page deleted" in case: nb.delete_page(p2)
        elif "rubbed" in case: nb.page(p2)["items"] = []; nb.save_page(p2); nb.save_notebook(); nb.sweep(0) if hasattr(nb, "sweep") else None
        a.git.commit([a.path], "x")
        if "taken off" in case: nb.decrypt(); a.git.commit([a.path], "x")
        if "changed" in case: nb.change_password("two"); a.git.commit([a.path], "x")
        n = b.nb()
        if "copies" in case: b.add(n, p1, dict(n.page(p2)["items"][0], id="copy", t=model.now_ms()))
        elif "duplicates" in case: n.duplicate_page(p2)
        else: edit(b, p2)
        r = rounds(a, b); print("  ", case, "|", r or "synced"); print("      a", look(a)); print("      b", look(b))
def t_twice(tmp):
    """Password put on and changed; on, off, on with another; b copies the picture; who pulls first."""
    for case in ("on,change", "on,off,on", "on,change,change", "on,off"):
        for first in "ab":
            a, b, p1, p2 = begin(tmp, case.replace(",", "") + first); k = 0; nb = a.nb()
            for w in case.split(","):
                if w == "on": nb.encrypt(PW[k]); k += 1
                elif w == "off": nb.decrypt()
                else: nb.change_password(PW[k]); k += 1
                a.git.commit([a.path], "x")
            n = b.nb(); b.add(n, p1, dict(n.page(p2)["items"][0], id="copy", t=model.now_ms()))
            r = rounds(a, b) if first == "a" else rounds(b, a); print("  ", case, first, "|", r or "synced"); print("      a", look(a))
def t_places(tmp):
    """Folder deeper in the repository, odd characters; a linked worktree; git's own settings; notebook as the whole repository."""
    for sub in ("Meine Notizen/über [a*] 'x' \"q\"/-d :(top)", "a\nb/c\td", "NB-IS-ROOT"):
        t = os.path.join(tmp, "x%d" % len(sub)); os.makedirs(t); bare = hub(t); cs = []
        for c in "ab":
            if c == "a": computer(t, "a", bare); sh(t + "/a", "git commit -q --allow-empty -m x; git push -q origin HEAD:main")
            else: clone(t, "b", bare); me(t + "/b")
        root = lambda c: os.path.join(t, c) if "ROOT" in sub else os.path.join(t, c, sub)
        if "ROOT" in sub:
            nb = model.create(t, "N"); 
            for n in os.listdir(nb.path): shutil.move(os.path.join(nb.path, n), t + "/a/" + n)
            a = Computer(t, "a"); b = Computer(t, "b"); a.git = sync.Git(t + "/a"); b.git = sync.Git(t + "/b")
        else: os.makedirs(root("a")); nb = model.create(root("a"), "N"); a = Computer(root("a"), nb.id); print("    first:", a.git.commit([a.path], "x")["error"], a.git.pull()["error"], a.git.push()["error"]); b0 = sync.Git(t + "/b"); print("    b:", b0.pull()["error"], sh(t + "/b", "git ls-files -z | tr '\\0' '|'")[:200]); b = Computer(root("b"), nb.id)
        nb = a.nb(); p1 = nb.page_ids[0]; p2 = nb.add_page(); a.add(nb, p2, picture(nb, data=b"PASSPORT" * 99)); r0 = rounds(a, b)
        a.nb().encrypt("one"); n = b.nb(); b.add(n, p1, dict(n.page(p2)["items"][0], id="copy", t=model.now_ms())); print("  ", repr(sub), r0, rounds(a, b) or "synced"); print("      a", look(a))
def t_config(tmp):
    for n, conf in enumerate((("log.follow", "true"), ("log.showSignature", "true"), ("log.diffMerges", "first-parent"), ("log.diffMerges", "remerge"), ("log.diffMerges", "combined"), ("log.excludeDecoration", "x"), ("diff.renames", "copies"), ("core.quotePath", "true"), ("color.ui", "always"), ("log.date", "bogus"), ("format.pretty", "oneline"), ("diff.orderFile", "/nope"), ("core.commitGraph", "true"))):
        a, b, p1, p2 = begin(tmp, "c%d" % n)
        for c in (a, b): git(c.folder, "config", *conf)
        a.nb().encrypt("one"); a.git.commit([a.path], "x"); n = b.nb(); b.add(n, p1, dict(n.page(p2)["items"][0], id="copy", t=model.now_ms())); b.git.commit([b.path], "x")
        r = rounds(a, b); print("  ", conf, r or "synced", look(a))
def t_shallow(tmp):
    """The sealing lies beyond the shallow line of the computer that merges."""
    a, b, p1, p2 = begin(tmp, "s"); a.nb().encrypt("one"); go(a)
    for i in range(3): nb = a.nb("one"); a.add(nb, p1, text("s%d" % i, "s")); go(a)
    t = os.path.dirname(a.folder); sh(t, "git clone -q --depth 1 file://%s c" % git(a.folder, "remote", "get-url", "origin").strip()); me(t + "/c"); c = Computer(t + "/c", os.path.basename(a.path))
    n = b.nb(); b.add(n, p1, dict(n.page(p2)["items"][0], id="copy", t=model.now_ms())); b.git.commit([b.path], "x")
    nb = c.nb("one"); c.add(nb, p1, text("c", "c")); c.git.commit([c.path], "x")
    print("    b (whole) pulls:", go(b) or "synced", look(b)); print("    c (shallow) pulls:", go(c) or "synced", look(c)); print("   ", rounds(a, b), look(a))
def t_criss(tmp):
    """Third computer c merged the sealing and b's copy without pushing, the others too: several bases."""
    for order in ("abc", "cab", "bca"):
        a, b, p1, p2 = begin(tmp, order); t = os.path.dirname(a.folder); bare = git(a.folder, "remote", "get-url", "origin").strip(); clone(t, "c", bare if os.path.isabs(bare) else os.path.join(a.folder, bare)); me(t + "/c"); c = Computer(t + "/c", os.path.basename(a.path)); cs = dict(a=a, b=b, c=c)
        a.nb().encrypt("one"); a.git.commit([a.path], "x"); n = b.nb(); b.add(n, p1, dict(n.page(p2)["items"][0], id="copy", t=model.now_ms())); b.git.commit([b.path], "x")
        for x, y in (("a", "b"), ("b", "a")):       # each takes the other's straight away
            sh(cs[x].folder, "git fetch -q %s HEAD:refs/heads/from%s" % (cs[y].folder, y))
        fa, fb = git(b.folder, "rev-parse", "HEAD").strip(), git(a.folder, "rev-parse", "HEAD").strip()
        for x, other in ((a, fa), (b, fb)):
            with sync.Files(x.git) if 0 else __import__("contextlib").nullcontext(): plan = x.git.aside.prepare(x.git.head(), other); x.git.aside.place(plan)
        n = b.nb("one"); b.add(n, p1, text("after", "x")); nb = a.nb("one"); nb.page(p1); a.add(nb, p1, text("aft", "y")); nb.delete_page(p2)
        r = []
        for o in order * 2: r += go(cs[o])
        print("  ", order, r or "synced"); [print("     ", o, look(cs[o])) for o in "abc"]
main(globals()) if __name__ == "__main__" else None
