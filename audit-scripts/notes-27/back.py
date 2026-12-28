"""Notes is ended while a notebook that was deleted elsewhere comes back (_whole_again): what becomes of .kite-notes-back-ID."""
from b1 import *
for _n in [n for n in globals() if n.startswith('t_')]: del globals()[_n]
def t_back(tmp):
    a, b = pair(tmp); nb = a.nb(); pid = nb.page_ids[0]; a.add(nb, pid, text("t", "words"), picture(nb)); sync_all(a, b)
    w = win(a); shutil.rmtree(b.path); go(b); go(a)
    was = os.rename
    def die(x, y):
        if "kite-notes-back" in str(x): raise KeyboardInterrupt
        return was(x, y)
    os.rename = die; rm = shutil.rmtree; shutil.rmtree = lambda *x, **k: None if "kite-notes-back" in str(x[0]) else rm(*x, **k)
    w.write(pid, text("t2", "after"))
    try: w.save_now()
    except KeyboardInterrupt: pass
    os.rename = was; shutil.rmtree = rm
    print("    left:", [n for n in os.listdir(a.folder) if n != ".git"]); a = Computer(a.folder, os.path.basename(a.path))
    print("   ", [r["error"] for r in (a.git.pull(), a.git.push())]); print("    on the server:", git(a.folder, "ls-tree", "-r", "--name-only", "origin/main").split("\n"))
    print("    library of a:", books(a)); b.git.pull(); print("    b has:", [n for n in os.listdir(b.folder) if n != ".git"], books(b))
def t_deleted_here(tmp):
    """The open notebook's folder is deleted on this computer (Files, a script), the deletion is not committed yet; somebody goes on writing."""
    a, b = pair(tmp); nb = a.nb(); pid = nb.page_ids[0]; a.add(nb, pid, text("t", "words"), picture(nb)); sync_all(a, b)
    w = win(a); shutil.rmtree(a.path); w.write(pid, text("t2", "after")); w.save_now(); print("    here:", books(a), "in git still:", [n for n in git(a.folder, "ls-files").split("\n") if "assets" in n])
    print("   ", rounds(a, b), "there:", books(b))
main(globals()) if __name__ == "__main__" else None
