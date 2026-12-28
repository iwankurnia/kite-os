"""715c9b73, Aside._pictures. LIB=/keep/at279/packages/kite-notes/usr/lib/kite/notes: as it was before."""
from b1 import *
for _n in [n for n in globals() if n.startswith('t_')]: del globals()[_n]
def files(c, tree=False): return sorted(n for n in (git(c.folder, "ls-tree", "-r", "--name-only", "origin/main").split("\n") if tree else os.listdir(c.path + "/assets")) if not tree or "assets/" in n)
def t_copied_while_a_password_is_put_on(tmp):
    """a puts a password on (it has the picture and the PDF, and seals them); b meanwhile duplicates the page, or pastes the picture on another page."""
    for case in ("duplicate a page with a picture", "duplicate a PDF page", "paste the picture on another page", "only move it"):
        a, b = pair(tmp, case[:16].replace(" ", "_") + str(len(case))); nb = a.nb(); pid = nb.page_ids[0]
        if "PDF" in case: pid = nb.add_page(background={"pdf": nb.add_asset(b"%PDF a statement" * 50, "pdf"), "page": 0, "w": 21000, "h": 29700})
        else: a.add(nb, pid, picture(nb, data=b"PASSPORT" * 99))
        nb.add_page(); sync_all(a, b)
        a.nb().encrypt("words one"); print("  ", case); go(a)
        nb = b.nb()
        if "dup" in case: nb.duplicate_page(pid)
        elif "paste" in case: b.add(nb, nb.page_ids[-1], dict(nb.page(pid)["items"][0], id="pasted", t=model.now_ms()))
        else: nb.page(pid)["items"] = [dict(nb.page(pid)["items"][0], x=9, t=model.now_ms() + 5)]; nb.save_page(pid); nb.save_notebook()
        r = rounds(a, b); print("     ", r or "synced", "| on the server:", [n.split("/")[-1][-12:] for n in files(a, True)]); n2 = a.nb("words one")
        print("      all opens:", all(n2.asset_bytes(i["asset"]) for p in n2.page_ids for i in n2.page(p)["items"] if i["type"] == "image") and all(n2.asset_bytes(n2.page(p)["background"]["pdf"]) for p in n2.page_ids if n2.page(p).get("background")), "| readable in the locked notebook, before anybody opens it:", n2._plain_files())
def t_page_without_file(tmp):
    """A list that names a page without a file in every tree (older Notes left such), and a picture that is gone on one side."""
    a, b = pair(tmp); nb = a.nb(); pid = nb.page_ids[0]; old = git(a.folder, "rev-parse", "HEAD").strip()
    nb.data["pages"].append("0123456789ab"); nb.save_notebook(); sh(a.folder, "git add -A; git commit -qm list; git push -q origin main"); b.git.pull(); old = git(a.folder, "rev-parse", "HEAD").strip()
    a.add(a.nb(), pid, picture(a.nb())); sh(a.folder, "git add -A; git commit -qm pic; git push -q origin main"); b.git.pull()
    name = os.path.basename(b.path); shutil.rmtree(b.path); b.git.commit([b.path], "x"); sh(b.folder, "git checkout -q %s -- %s" % (old, name)); b.add(b.nb(), pid, text("o", "o")); a.add(a.nb(), pid, text("n", "n")); a.git.commit([a.path], "x"); a.git.push()
    for i in range(2):
        try: print("   ", go(b))
        except Exception as e: print("    RAISES out of Git.pull:", repr(e))
def t_odd(tmp):
    """Odd JSON of a page that only one side changed."""
    for what, page in (("id a list", '{"items": [{"id": ["x"], "type": "image", "asset": "ASSET"}]}'), ("asset a number", '{"items": [{"id": "x", "type": "image", "asset": 5}, 7, null]}'), ("background a text", '{"background": "x", "items": []}'), ("items missing", '{"id": "x"}'), ("empty file", ''), ("not UTF-8", b'\xff\xfe{')):
        a, b = pair(tmp, what.replace(" ", "")); nb = a.nb(); pid = nb.page_ids[0]; p2 = nb.add_page(); asset = nb.add_asset(b"pic" * 99, "png"); a.add(nb, pid, picture(nb)); sync_all(a, b)
        with open(a.nb().page_path(p2), "wb") as f: f.write(page if isinstance(page, bytes) else page.replace("ASSET", asset).encode())
        a.nb(); sh(a.folder, "git add -A; git commit -qm odd; git push -q origin main"); nb = b.nb(); nb.encrypt("w"); b.git.commit([b.path], "x")
        try: print("   ", what, "|", go(b) or "synced")
        except Exception as e: print("   ", what, "| RAISES out of Git.pull:", repr(e))
main(globals()) if __name__ == "__main__" else None
