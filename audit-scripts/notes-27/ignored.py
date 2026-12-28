"""Notes folder = the top of a repository that also has a big folder in .gitignore (node_modules, a build): what a save costs."""
from base import *
def t_ignored(tmp):
    a, b = pair(tmp)
    sh(a.folder, "echo node_modules/ > .gitignore; git add .gitignore; git commit -qm i; git push -q origin main; mkdir node_modules; cd node_modules; for d in $(seq 400); do mkdir $d; (cd $d; touch $(seq 150)); done")
    ts = []
    for i in range(8):
        nb = a.nb(); a.add(nb, nb.page_ids[0], text("x%d" % i, "w")); t = time.time(); r = a.git.commit([a.path], "x"); ts.append(round(time.time() - t, 2)); assert r["committed"]
    print("    commit", ts); t = time.time(); a.git.pull(); print("    pull, nothing new %.2f" % (time.time() - t))
main(globals())
