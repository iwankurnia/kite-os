import a1; from a1 import *
for _n in [n for n in globals() if n.startswith('t_')]: del globals()[_n]
def books(c, *pw):
    out = []
    for nb in model.list_notebooks(c.folder):
        for w in pw:
            if nb.encrypted and nb.locked:
                try: nb.unlock(w)
                except ValueError: pass
        its = [("?" if "enc" in i else i.get("text") or i["id"], (nb.asset_bytes(i["asset"]) is not None) if i.get("type") == "image" else "") for p in nb.page_ids for i in nb.page(p)["items"]]
        out.append((os.path.basename(nb.path), nb.id, nb.encrypted, nb.title, its, "readable:%s" % (nb.encrypted and not nb.locked and nb.look_for_readable())))
    return out
def win(c, *pw):
    nb = c.nb(*pw); w = Window(nb, c.git, {nb.id: nb.codec.key} if nb.codec else {}); w.syncer = types_of(c); w.folder = c.folder; w.fill_library = lambda *_a: None
    return w
def t_deleted_after_password_change(tmp):
    """b changes (or puts on, or takes off) the password, then deletes the notebook; a has it open, both come in one pull; a goes on writing."""
    for case in ("change", "on", "off", "none"):
        a, b = pair(tmp, case); nb = a.nb(); pid = nb.page_ids[0]
        a.add(nb, pid, text("t0", "old"), picture(nb))
        if case in ("change", "off"): nb.encrypt("one")
        sync_all(a, b)
        w = win(a, "one")
        nbb = b.nb("one")
        if case == "change": nbb.change_password("two")
        elif case == "on": nbb.encrypt("two")
        elif case == "off": nbb.decrypt()
        go(b); shutil.rmtree(b.path); print("  ", case, "b:", go(b), "a:", go(a), "gone here:", not os.path.exists(a.path))
        said = told(lambda: w._files_changed([a.path + "/notebook.json"]))
        w.write(pid, text("t1", "after")); w.save_now(); print("   failed:", w.failed, said)
        print("   a now:", books(a, "one", "two")); print("   files", sorted(os.listdir(a.path + "/assets")), [i.get("asset") for i in w.nb.page(pid)["items"] if i["type"] == "image"])
        print("   ", rounds(a, b)); print("   b now:", books(b, "one", "two"))
def t_folder_moved(tmp):
    """The person gives the notebook's folder another name, or puts it in a sub-folder; the other computer writes in it meanwhile."""
    a, b = pair(tmp); nb = a.nb(); a.add(nb, nb.page_ids[0], text("t0", "old")); sync_all(a, b)
    os.rename(a.path, a.folder + "/History"); sh(a.folder, "git add -A; git commit -qm moved")
    b.add(b.nb(), nb.page_ids[0], text("tb", "by b")); go(b)
    print("   ", [d["error"] for d in (a.git.pull(), a.git.push())]); print("   a:", books(a)); go(b); print("   b:", books(b))
def t_gitignored_notebook(tmp):
    a, b = base_pair(tmp, {"own.txt": "1\n"}); nb = a.nb()
    open(a.folder + "/.gitignore", "w").write(os.path.basename(a.path) + "/\n"); own(a); go(b)
    both_write(a, b); (b.nb().add_page()); print("   ", rounds(a, b)); state(a, b); print('    says:', a.git.status()['message'], a.git.status()['left_out'])
def t_unrelated(tmp):
    a = os.path.join(tmp, "a"); bare = hub(tmp); other = clone(tmp, "o", bare)
    sh(other, "echo hi > README.md; mkdir src; echo x > src/x; git add -A; git commit -qm other; git push -q origin HEAD:main")
    computer(tmp, "a", bare); nb = model.create(a, "Mine"); c = Computer(a, nb.id); print("   ", go(c), os.listdir(a)); print(sh(a, "git log --oneline --graph; git status -sb"))
def t_shallow(tmp):
    a, b = base_pair(tmp, {"own.txt": "1\n"})
    for i in range(4): a.add(a.nb(), a.nb().page_ids[0], text("s%d" % i, "s%d" % i)); go(a)
    nb = a.nb(); second = nb.add_page(); go(a)
    c = os.path.join(tmp, "c"); sh(tmp, "git clone -q --depth 1 file://%s c" % git(a.folder, "remote", "get-url", "origin").strip()); me(c); c = Computer(c, os.path.basename(a.path))
    b.add(b.nb(), b.nb().page_ids[0], text("off", "offline")); b.git.commit([b.path], "x")     # from before the shallow line
    nb = c.nb(); nb.delete_page(second); both_write(c, a); print("   ", rounds(a, b), rounds(c, a), rounds(c, b)); state(a, b, c)
main(globals()) if __name__ == "__main__" else None
