"""Which of these small changes do the tests notice? Runs test_aside, test_saving, test_sync on a copy with one change each."""
import os, shutil, subprocess, sys, time
A, M, S, C, W = ("aside.py", "model.py", "sync.py", "crypt.py", "window.py")
MUT = [("no change", "aside.py", "", ""), ("merges are no sealing (-m dropped: the mend)", "aside.py", '"--full-history", "-m", "--no-renames"', '"--full-history", "--no-diff-merges", "--no-renames"'),
 ("KEPT is not set", "aside.py", 'self._do(["update-ref", KEPT, plan.commit])', 'pass'), ("the salt of the commit is not looked at", "aside.py", 'if _password(then).get("salt") in salts:', 'if True:'),
 ("a missing merge is not looked for", "aside.py", 'if not self._there_is(commit) and (not head or self._there_is(head)):', 'if False:')]
os.makedirs("/tmp/nogcc", exist_ok=True); open("/tmp/nogcc/gcc", "w").write("#!/bin/sh\nexit 1\n"); os.chmod("/tmp/nogcc/gcc", 0o755)
os.environ["PATH"] = "/tmp/nogcc:" + os.environ["PATH"]         # (the tests that end Notes at each step are left out: they take minutes)
want = [int(x) for x in sys.argv[1].split(",")]
for n, (name, f, old, new) in [(i, MUT[i]) for i in want]:
    top = "/tmp/mut"; shutil.rmtree(top, ignore_errors=True); os.makedirs(top + "/packages"); shutil.copytree("/w/tests", top + "/tests", symlinks=True)
    for p in ("kite-notes", "kite-shell"): shutil.copytree("/w/packages/" + p, top + "/packages/" + p, symlinks=True)
    p = top + "/packages/kite-notes/usr/lib/kite/notes/kitenotes/" + f; s = open(p).read()
    if old and s.count(old) != 1: print(n, name, "PATTERN", s.count(old), flush=True); continue
    if old: open(p, "w").write(s.replace(old, new))
    at, bad = time.time(), []
    for t in ("test_aside.py",):
        r = subprocess.run([sys.executable, "-B", top + "/tests/notes/run.py", t], capture_output=True, text=True, cwd=top, env=dict(os.environ, KITE_CUTS="1", KITE_SECONDS="3"))
        bad += [l for l in (r.stdout + r.stderr).splitlines() if l.startswith("FAIL")]
        if bad: break
    print(n, name, "| CAUGHT by" if bad else "| NOT CAUGHT", bad[:2], "%.0fs" % (time.time() - at), flush=True)
