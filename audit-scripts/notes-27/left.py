"""Pages that an older Notes left out of git (notes in a sub-folder): committed at the next start of this one?"""
from b1 import *
for _n in [n for n in globals() if n.startswith('t_')]: del globals()[_n]
def t_left(tmp):
    a, b = pair(tmp); root = a.folder + "/Meine Notizen"; os.makedirs(root); nb = model.create(root, "N"); p = nb.add_page()
    sh(a.folder, "git add 'Meine Notizen/%s/notebook.json'; git commit -qm 'list only'; git push -q origin HEAD:main" % os.path.basename(nb.path))
    s = sync.Syncer(root) if hasattr(sync, "Syncer") else None; print("   ", type(s).__name__, [m for m in dir(s) if not m.startswith("_")][:40])
    g = sync.Git(root); print("    whole folder:", g.commit([root], "x")["committed"], git(a.folder, "ls-files", "Meine Notizen").count(".json"))
main(globals())
