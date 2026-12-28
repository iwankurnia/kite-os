"""A disk with some room left, less each time: commit, pull, push; then room again."""
from base import *
from test_cuts import Case, exchange, state
def t_full(tmp):
    case = Case(os.path.join(tmp, "case")); at = "/small/now"; said = {}; bad = 0; rnd = random.Random(5)
    for n in range(int(os.environ.get("N", "70"))):
        shutil.rmtree(at, ignore_errors=True); [os.unlink("/small/" + f) for f in os.listdir("/small") if f.startswith("fill")]
        shutil.copytree(case.at, at, symlinks=True); a, b = at + "/a", at + "/b"
        room = rnd.choice([0, 4, 8, 16, 24, 32, 48, 64, 80, 100, 130, 160, 200, 260, 330]) * 1024
        free = os.statvfs("/small").f_bavail * os.statvfs("/small").f_frsize
        with open("/small/fill", "wb") as f:
            left = free - room
            try:
                while left > 0: f.write(b"x" * min(65536, left)); left -= 65536
            except OSError: pass
        try:
            ga = sync.Git(a); nb = os.path.join(a, case.id)
            for r in (ga.commit([nb], "x"), ga.pull(), ga.push()): 
                k = r["error"] or "ok"; said[k] = said.get(k, 0) + 1
            os.unlink("/small/fill"); case.ours = {"old", "mine"}
            ga, gb = sync.Git(a), sync.Git(b); exchange((ga, a), (gb, b))
            for f in (a, b): case.after(f); assert not git(f, "status", "--porcelain")
            assert sync.WORK not in os.listdir(a + "/.git") and not [x for x in os.listdir(a + "/.git") if x.endswith(("index.lock", "-new", "-index"))]
            git(a, "fsck", "--no-dangling")
        except Exception as e: bad += 1; print("   BAD room", room, repr(e)[:400])
    print("   ", bad, "bad;", said)
def t_readonly(tmp):
    if os.getuid() == 0: print("    (root)"); return
    case = Case(os.path.join(tmp, "case")); a, b = case.at + "/a", case.at + "/b"; nb = os.path.join(a, case.id)
    sh(a, "chmod -R a-w .git"); was = state(a); g = sync.Git(a); print("   .git read only:", [r["error"] for r in (g.commit([nb], "x"), g.pull(), g.push())], state(a) == was); sh(a, "chmod -R u+w .git")
    sh(a, "chmod a-w %s/pages" % nb); g = sync.Git(a); print("   pages read only:", [r["error"] for r in (g.commit([nb], "x"), g.pull(), g.push())], os.listdir(a + "/.git").count(sync.WORK)); sh(a, "chmod u+w %s/pages" % nb)
    sh(a, "chmod 000 %s/pages/%s.json" % (nb, case.pid)); g = sync.Git(a); print("   a page not readable:", [r["error"] for r in (g.commit([nb], "x"), g.pull(), g.push())]); sh(a, "chmod 600 %s/pages/%s.json" % (nb, case.pid))
    ga, gb = sync.Git(a), sync.Git(b); case.ours = {"old", "mine"}; exchange((ga, a), (gb, b)); case.after(a); case.after(b); print("    all right after")
main(globals())
