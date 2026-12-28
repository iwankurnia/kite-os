"""Length of the notebook's path in the repository at which git 2.47 leaves new files out; a notebook folder with a long name at the top."""
from b1 import *
for _n in [n for n in globals() if n.startswith('t_')]: del globals()[_n]
def t_len(tmp):
    row = []
    for sub in ("", "a/b/c/d", "a/b/c/d/e", "a/b/c/d/e/f", "abcdefg", "abcdefgh", "abcdefghi", "abcdefghij", "abcdefghijklmnop", "abcd/abcdefghijklmnopqrstuv", "x" * 40, "Notes", "Documents", "Documents/Notes", "school/2026"):
        t = os.path.join(tmp, "p%d" % len(row)); os.makedirs(t); sh(t, "git init -q -b main a"); me(t + "/a"); root = t + "/a/" + sub; os.makedirs(root, exist_ok=True); nb = model.create(root, "N"); g = sync.Git(root); g.commit([nb.path], "x")
        row.append("%s=%s" % (sub[:16] or "(top)", "yes" if "pages/" in sh(t + "/a", "git ls-files") else "NO"))
    print("  ", " ".join(row))
    t = tmp + "/named"; os.makedirs(t); sh(t, "git init -q -b main a"); me(t + "/a"); nb = model.create(t + "/a", "N"); long = t + "/a/History of Art, 2026"; os.rename(nb.path, long); g = sync.Git(t + "/a"); print("   a notebook's folder renamed 'History of Art, 2026' at the top:", g.commit([long], "x"), g.pull()["error"], repr(sh(t + "/a", "git ls-files")), g.status()["message"])
main(globals())
