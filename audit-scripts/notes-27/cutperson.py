"""Notes is ended in a pull; the person, before Notes is opened again, does something in a terminal. STEPS=n per case."""
from base import *
import random, test_cuts
from test_cuts import *
ACTS = {
 "commit -am": "git commit -qam own",
 "add -A, commit": "git add -A; git commit -qm all",
 "commit own/list only": "echo mine >> own/mine.txt; git add own/mine.txt; git commit -qm mine",
 "stash, pop later": "git stash -q -u",
 "git pull": "git add -A; git commit -qm all; git pull -q --no-rebase --no-edit || git merge --abort",
 "git pull --rebase": "git add -A; git commit -qm all; git pull -q --rebase || git rebase --abort",
 "checkout .": "git checkout -q -- .",
 "gc": "git gc -q --prune=now",
}
def go_all(tmp, make):
    lib = library(tmp); case = make(os.path.join(tmp, "case")); at = os.path.join(tmp, "now"); rnd = random.Random(int(os.environ.get("SEED", "1")))
    def fresh():
        shutil.rmtree(at, ignore_errors=True); shutil.copytree(case.at, at, symlinks=True); return at + "/a", at + "/b"
    a, b = fresh(); total, _e = cut_at(lib, tmp, 0, SYNC, a, os.path.join(a, case.id)); n = int(os.environ.get("STEPS", "8"))
    end = time.time() + float(os.environ.get("SECS", "500")); tried = 0; bad = []
    while time.time() < end and tried < n * len(ACTS):
        act = list(ACTS)[tried % len(ACTS)]; tried += 1
        step = rnd.randint(1, total) if rnd.random() < .3 else rnd.randint(int(total * .55), int(total * .85))
        a, b = fresh(); cut_at(lib, tmp, step, SYNC, a, os.path.join(a, case.id)); work = os.path.exists(a + "/.git/" + sync.WORK) and open(a + "/.git/" + sync.WORK).read()[:3]
        case.ours = {"old", "mine"}
        said = sh(a, "rm -f .git/*.lock .git/refs/heads/*.lock; " + ACTS[act], ok=False)
        for t, _d, fs in os.walk(at + "/hub.git"):
            for f in fs:
                if f.endswith(".lock"): os.unlink(os.path.join(t, f))
        try:
            ga, gb = sync.Git(a), sync.Git(b)
            assert ga.cut.finish(1) is None
            if act.startswith("stash"):
                sh(a, "git stash pop -q", ok=False); sh(a, "git checkout -q --theirs . 2>/dev/null; git reset -q", ok=False)
            exchange((ga, a), (gb, b))
            if act == "checkout .": case.ours = {"old"}
            for f in (a, b):
                case.after(f); rest = git(f, "status", "--porcelain"); assert not rest, rest
            git(a, "fsck", "--no-dangling")
        except Exception as e:
            bad.append("%s step %d/%d work=%r: %r | %s" % (act, step, total, work, e, said[:200])); print("   BAD", bad[-1][:700], flush=True)
            k = "/keep/cutperson-%s-%d" % (act.split()[-1].strip("-."), step); shutil.rmtree(k, ignore_errors=True); shutil.copytree(at, k, symlinks=True)
    print("  ", make.__name__, "tried", tried, "bad", len(bad))
def t_case(tmp): go_all(tmp, Case)
def t_deleted(tmp): go_all(tmp, Deleted)
main(globals())
