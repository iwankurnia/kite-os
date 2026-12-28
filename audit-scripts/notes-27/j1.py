"""KEPT/let_go/finish: ended (kill) at every update-ref / rename / unlink around the merge; then gc --prune=now, a linked worktree, KEPT left over."""
from base import *
from test_cuts import *
def t_worktree(tmp):
    a, b = pair(tmp); wt = tmp + "/linked"; sh(a.folder, "git worktree add -q -b side %s; git push -q origin side" % wt); sh(wt, "git branch -q -u origin/main"); c = Computer(wt, os.path.basename(a.path))
    b.add(b.nb(), b.nb().page_ids[0], text("b", "from b")); print("    b", b.go()); c.add(c.nb(), c.nb().page_ids[0], text("c", "from c")); print("    linked:", c.git.commit([c.path], "x")["error"], c.git.pull()["error"], sorted(c.words()), "| refs left:", repr(sh(wt, "git for-each-ref refs/worktree")))
    was = c.git.aside._put; import signal
    b.add(b.nb(), b.nb().page_ids[0], text("b2", "again")); b.go(); c.add(c.nb(), c.nb().page_ids[0], text("c2", "more")); c.git.commit([c.path], "x")
    pid = os.fork()
    if not pid:
        c.git.aside._put = lambda *x, **k: os.kill(os.getpid(), 9); c.git.pull(); os._exit(0)
    os.waitpid(pid, 0); print("    after the kill:", repr(sh(wt, "git for-each-ref refs/worktree")[:70])); sh(a.folder, "git gc -q --prune=now"); sh(wt, "rm -f $(git rev-parse --git-dir)/index.lock")
    d = Computer(wt, os.path.basename(a.path)); print("    after gc from the main one:", d.git.pull()["error"], sorted(d.words()), "| refs left:", repr(sh(wt, "git for-each-ref refs/worktree")), "| main one:", a.go(), sorted(a.words()))
def t_steps(tmp):
    lib = library(tmp); case = Case(os.path.join(tmp, "case")); src = case.at; bad = 0; total, _e = None, None
    import random
    probe = tmp + "/probe"; shutil.copytree(src, probe, symlinks=True); total, _x = cut_at(lib, tmp, 0, SYNC, probe + "/a", os.path.join(probe + "/a", case.id))
    todo = list(range(int(os.environ.get("FROM", "1")), total + 1)); lo = int(os.environ.get("PART", "0")); todo = todo[lo::int(os.environ.get("OF", "6"))]; end = time.time() + 140; done = 0
    for step in todo:
        if time.time() > end: break
        now = tmp + "/now"; shutil.rmtree(now, ignore_errors=True); shutil.copytree(src, now, symlinks=True); a = now + "/a"; sh(a, "git remote set-url origin ../hub.git", ok=False)
        cut_at(lib, tmp, step, SYNC, a, os.path.join(a, case.id)); sh(a, "find .git -name '*.lock' -not -name 'kite-*' -delete; git gc -q --prune=now", ok=False)
        done += 1; g = sync.Git(a); r = [g.pull()["error"], g.commit([os.path.join(a, case.id)], "x")["error"], g.pull()["error"], g.push()["error"]]
        left = sh(a, "git for-each-ref refs/worktree") + " ".join(x for x in os.listdir(a + "/.git") if x.startswith("kite-notes") and x not in ("kite-notes-files.lock", "kite-notes.lock")); fsck = [l for l in sh(a, "git fsck", ok=False).split("\n") if "missing" in l or "broken" in l or "error" in l]
        if any(r[1:]) or left or fsck: bad += 1; print("    step", step, "of", total, r, left[:150], fsck[:2], flush=True)
    print("    steps", total, "tried", done, "bad", bad)
main(globals())
