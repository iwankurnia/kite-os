from base import *
def t_perf(tmp):
    a, b = pair(tmp); n = int(os.environ.get("FILES", "20000"))
    sh(a.folder, "mkdir big; cd big; for d in $(seq 200); do mkdir $d; for f in $(seq %d); do echo $d$f > $d/$f; done; done; git add .; git commit -qm big" % (n // 200)); sh(a.folder, "git push -q origin main")
    b.git.pull()
    ts = []
    for i in range(6):
        nb = a.nb(); a.add(nb, nb.page_ids[0], text("x%d" % i, "w")); t = time.time(); r = a.git.commit([a.path], "x"); ts.append(round(time.time() - t, 2)); assert r["committed"]
    print("   commit", ts); a.git.push()
    nb = b.nb(); b.add(nb, nb.page_ids[0], text("y", "w")); b.git.commit([b.path], "x")
    t = time.time(); r = b.git.pull(); print("   pull with merge", round(time.time() - t, 2), r["ok"]); t = time.time(); b.git.pull(); print("   pull, nothing", round(time.time() - t, 2))
main(globals())
