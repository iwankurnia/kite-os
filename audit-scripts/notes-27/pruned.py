"""Notes ended while a merge gets its place; `git gc` takes the merge's objects (nothing names them) before Notes is opened again."""
from base import *
from test_cuts import *
import test_cuts
def t_pruned(tmp):
    lib = library(tmp); case = Case(os.path.join(tmp, "case")); a, b = case.at + "/a", case.at + "/b"
    code = SYNC.replace("git = sync.Git(sys.argv[1])", "git = sync.Git(sys.argv[1])\nimport signal\nwas = git.aside._put\ndef put(files, clean=None):\n    was(dict(list(sorted(files.items()))[:3]), clean); os.kill(os.getpid(), 9)\ngit.aside._put = put")
    r = cut_at(lib, tmp, 0, code, a, os.path.join(a, case.id)); print("    note:", read(a, ".git/kite-notes-work").split()[0], "lock left:", os.path.exists(a + "/.git/index.lock"))
    how = os.environ.get("HOW", "auto")
    if how == "auto":       # three weeks later: every object and the person's reflog as they are, git's own `gc --auto` rules (prune what is older than two weeks)
        old = time.time() - 21 * 86400
        for t, _d, fs in os.walk(a + "/.git/objects"):
            for f in fs: os.utime(os.path.join(t, f), (old, old))
        print("   ", sh(a, "rm -f .git/index.lock; git gc -q"))
    else: print("   ", sh(a, "rm -f .git/index.lock; git gc -q --prune=now"))
    for i in range(3):
        g = sync.Git(a); print("    pull:", g.pull()["error"], "| commit:", g.commit([os.path.join(a, case.id)], "x")["error"])
    print("    still there:", os.path.exists(a + "/.git/kite-notes-work")); os.unlink(a + "/.git/kite-notes-work"); g = sync.Git(a); print("    without the note:", g.pull()["error"], g.push()["error"])
    case.ours = {"old", "mine"}; sync.Git(b).pull(); case.after(a); case.after(b); print("    all there on both")
main(globals())
