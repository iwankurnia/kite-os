from b1 import *
for _n in [n for n in globals() if n.startswith('t_')]: del globals()[_n]
def t_reftable(tmp):
    bare = hub(tmp); sh(tmp, "git init -q -b main --ref-format=reftable a"); me(tmp + "/a"); sh(tmp + "/a", "git remote add origin ../hub.git")
    nb = model.create(tmp + "/a", "N"); a = Computer(tmp + "/a", nb.id); print("   ", go(a)); sh(tmp, "git clone -q --ref-format=reftable hub.git b"); me(tmp + "/b"); b = Computer(tmp + "/b", nb.id)
    both_write(a, b); print("   ", rounds(a, b)); state(a, b)
def t_index_gone(tmp):
    a, b = base_pair(tmp, {"own.txt": "1\n"}); both_write(a, b); go(b); os.unlink(a.folder + "/.git/index"); print("   ", rounds(a, b)); state(a, b); print("   own.txt in HEAD:", "own.txt" in git(a.folder, "ls-tree", "--name-only", "HEAD"))
def t_index_damaged(tmp):
    a, b = base_pair(tmp, {"own.txt": "1\n"}); both_write(a, b); go(b); open(a.folder + "/.git/index", "wb").write(b""); print("   empty:", go(a)); open(a.folder + "/.git/index", "wb").write(b"DIRC\0\0\0\2\0\0\0\7rubbish"); print("   rubbish:", go(a)); os.unlink(a.folder + "/.git/index"); print("   ", rounds(a, b)); state(a, b)
def t_notes_in_subfolder(tmp):
    a, b = base_pair(tmp, {"own.txt": "1\n"}); sub = a.folder + "/My Notes [2026] :(x)"; os.mkdir(sub); nb = model.create(sub, "In sub"); c = Computer(sub, nb.id); print("   ", go(c), a.git.push()["error"]); b.git.pull(); d = Computer(b.folder + "/My Notes [2026] :(x)", nb.id); both_write(c, d); print("   ", rounds(c, d)); state(c, d)
def t_two_worktrees(tmp):
    """Same notebook id in two folders after the person moved it: what the window's library and deletion do."""
    pass
main(globals()) if __name__ == "__main__" else None
