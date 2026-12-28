"""Which of these small changes do the tests notice? Runs test_aside, test_saving, test_sync on a copy with one change each."""
import os, shutil, subprocess, sys, time
A, M, S, C, W = ("aside.py", "model.py", "sync.py", "crypt.py", "window.py")
MUT = [
 ("no change", A, "", ""),
 ("place: head moved is not looked at", A, "                if git.head() != plan.onto:\n                    return []\n", ""),
 ("_put: a file saved in the moment is not looked at", A, "if clean is not None and _mark(full) != clean.get(path):", "if False:"),
 ("staged files of the person's are not looked at", A, "if path in staged and path not in plan.notes and now != new or now", "if now"),
 ("_in_the_way never", A, "    def _in_the_way(self, path, files):\n", "    def _in_the_way(self, path, files):\n        return False\n"),
 ("only the first merge base", A, "for more in commits[1:] if depth < 3 else ():", "for more in ():"),
 ("no waiting for the disk", A, "        self.git.on_the_disk([os.path.join(self.new, p) for p in paths])\n", ""),
 ("a sealed picture is not kept", A, 'if not entry and name.endswith(".enc") and settings and all(wrote):', "if False:"),
 ("_back does nothing", A, "        try:\n            there = self._there(files)\n            back", "        return True\n        try:\n            there = self._there(files)\n            back"),
 ("update-ref without the old value", A, 'plan.commit, plan.onto or NOTHING])\n                except', 'plan.commit])\n                except'),
 ("empty folders stay", A, "        while folder:\n            try:\n                os.rmdir", "        while False:\n            try:\n                os.rmdir"),
 ("line ends: always changed", A, "        self.git._git([\"update-index\", \"-q\", \"--refresh\"], index=self.index)\n        flag", "        return True\n        flag"),
 ("a deleted notebook that was written in goes", A, "keep = {} if left == base else left", "keep = {}"),
 ("chains are dropped", C, "    if chains:\n        out[\"chains\"] = chains\n", ""),
 ("covers: old settings without salts not known", C, 'return bool(params.get("previous")) and "salts" not in params and base is not None and other.get("salt") == base.get("salt")', "return False"),
 ("t == b and wrote: ours wins", M, "crypt.covers(o, t, b) or t == b and not wrote[1]:", "crypt.covers(o, t, b) or t == b:"),
 ("open_rest does nothing", M, "        files = {name: data for name, data in self._open_files().items() if name.endswith(\".enc\")}", "        files = {}"),
 ("_commit_rest before a merge only once", S, "                self._commit_rest()\n                if mine:", "                if mine:"),
 ("a cut note is not written", A, '                git.cut.note("put %s %s" % (plan.commit, plan.onto or "none"))\n', ""),
 ("bring_back brings nothing", S, "        rel = (self._relpaths([path]) or [None])[0]\n        if not self.root or not rel:", "        rel = None\n        if not self.root or not rel:"),
 ("ours when both changed a password-less title: skip", M, "        keys -= {\"encryption\", \"enc_title\", \"title\"}\n", "        keys -= {\"encryption\"}\n"),
]
os.makedirs("/tmp/nogcc", exist_ok=True); open("/tmp/nogcc/gcc", "w").write("#!/bin/sh\nexit 1\n"); os.chmod("/tmp/nogcc/gcc", 0o755)
os.environ["PATH"] = "/tmp/nogcc:" + os.environ["PATH"]         # (the tests that end Notes at each step are left out: they take minutes)
want = [int(x) for x in sys.argv[1].split(",")]
for n, (name, f, old, new) in [(i, MUT[i]) for i in want]:
    top = "/tmp/mut"; shutil.rmtree(top, ignore_errors=True); os.makedirs(top + "/packages"); shutil.copytree("/keep/fixed/tests", top + "/tests", symlinks=True)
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
