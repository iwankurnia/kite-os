"""again.py: the storm's own judgement on a kept run (on a copy)."""
import inspect, os, sys, shutil, tempfile
sys.path[:0] = ["/w/packages/kite-notes/usr/lib/kite/notes", "/w/tests/notes"]
home = tempfile.mkdtemp(); os.environ.update(HOME=home, XDG_CONFIG_HOME=home, XDG_DATA_HOME=home, XDG_CACHE_HOME=home, GIT_CONFIG_GLOBAL=home + "/.gitconfig", GIT_CONFIG_NOSYSTEM="1")
import crowd
from kitenotes import model, sync
at = home + "/work"; shutil.copytree(sys.argv[1], at, symlinks=True)
import subprocess
for n in "abc": subprocess.run(["git", "remote", "set-url", "origin", at + "/hub.git"], cwd=at + "/" + n)
s = inspect.getsource(crowd.crowd)
head = "def judge(tmp, seed, names):\n    from kitenotes import model, sync\n    from test_sync import git\n    kills, wrong = 0, []\n    sides = {n: tmp + '/' + n for n in names}\n    a = sides['a']\n"
s = head + s[s.index('    with open(tmp + "/ledger", encoding="utf-8") as f:'):]
ns = dict(vars(crowd)); exec(s, ns)
wrong, words = ns["judge"](at, 2040, "abc"); print(words); print("\n".join("WRONG " + w[:700] for w in wrong) or "nothing wrong")
