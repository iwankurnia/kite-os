"""Runner: python3 -B /keep/t/FILE.py [filter]. NEW=/w (default) or OLD26=1 for v2026.12.26's kitenotes."""
import os, sys, tempfile, shutil, traceback, subprocess, time, json, threading, inspect
SB = tempfile.mkdtemp(prefix="aud-")
for v, s in (("HOME","home"),("XDG_CONFIG_HOME","home/.config"),("XDG_DATA_HOME","home/.local/share"),("XDG_CACHE_HOME","home/.cache"),("XDG_STATE_HOME","home/.local/state")):
    os.environ[v] = os.path.join(SB, s); os.makedirs(os.environ[v], exist_ok=True)
os.environ["GIT_CONFIG_GLOBAL"] = os.path.join(SB, "home", ".gitconfig"); os.environ["GIT_CONFIG_NOSYSTEM"] = "1"
OLD = bool(os.environ.get("OLD26"))
NOTES = "/keep/old26/packages/kite-notes/usr/lib/kite/notes" if OLD else os.environ.get("LIB", "/w/packages/kite-notes/usr/lib/kite/notes")
sys.path[:0] = [NOTES, "/w/tests/notes"]
from kitenotes import model, sync, crypt
if not OLD:
    from test_aside import *
else:
    import types
    src = open("/w/tests/notes/test_aside.py").read()
    src = src[src.index("def text("):src.index("# ------------------------------------------------------------------- C --")]
    from test_sync import *
    exec(src)
if not OLD:
    from test_saving import Window, stroke, told, answering
from test_sync import git, two_computers, me, hub, computer, clone
def sh(cwd, cmd, ok=True):
    r = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True, errors="surrogateescape")
    if ok and r.returncode: raise AssertionError("%s: %s%s" % (cmd, r.stdout, r.stderr))
    return r.stdout + r.stderr
def main(g):
    pat = sys.argv[1] if len(sys.argv) > 1 else ""
    for n, f in list(g.items()):
        if n.startswith("t_") and pat in n:
            tmp = os.path.join(SB, n); os.makedirs(tmp)
            print("==", n, "(v26)" if OLD else "(new)", flush=True); at = time.time()
            try: f(tmp); print("   end %.1fs" % (time.time() - at), flush=True)
            except Exception: print("   RAISED"); traceback.print_exc(limit=-4, file=sys.stdout)
    shutil.rmtree(SB, ignore_errors=True)
