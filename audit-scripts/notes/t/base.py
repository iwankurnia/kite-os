import os, sys, tempfile, subprocess, json, shutil, time, traceback
SB = tempfile.mkdtemp(prefix="a26-", dir="/work")
for v, s in (("HOME","h"),("XDG_CONFIG_HOME","h/.config"),("XDG_DATA_HOME","h/.local/share"),("XDG_CACHE_HOME","h/.cache"),("XDG_STATE_HOME","h/.state")):
    os.environ[v] = os.path.join(SB, s); os.makedirs(os.environ[v], exist_ok=True)
os.environ["GIT_CONFIG_GLOBAL"] = SB + "/h/.gitconfig"; os.environ["GIT_CONFIG_NOSYSTEM"] = "1"
TREE = os.environ.get("TREE", "/work/new")
sys.path[:0] = [TREE + "/packages/kite-notes/usr/lib/kite/notes", "/work/new/tests/notes", TREE + "/packages/kite-shell/usr/lib/kite/ui"]
from kitenotes import model, sync, crypt, window, dialogs
from test_saving import Window, stroke, answering, told
from test_sync import git, me, clone, hub, two_computers
def text(i, w, t=None, x=0): return {"id": i, "type": "text", "x": x, "y": 1000, "w": 5000, "text": w, "size": 120, "bold": False, "colour": "#000000", "t": t or model.now_ms()}
def S(i, x=0):
    s = stroke(i, x); s["t"] = model.now_ms(); return s
class C:
    def __init__(s, folder, i): s.folder = folder; s.id = i; s.git = sync.Git(folder)
    @property
    def path(s): return os.path.join(s.folder, s.id)
    def nb(s, pw=None):
        n = model.open_notebook(s.path)
        if n.encrypted and pw:
            for p in ([pw] if isinstance(pw, str) else pw):
                try: n.unlock(p); break
                except ValueError: pass
            assert n.codec, "no password opens it"
        return n
    def go(s, quiet=False):
        r = [s.git.commit([s.path], "x"), s.git.pull(), s.git.push()]
        bad = [x["error"] for x in r if not x["ok"]]
        if bad and not quiet: print("   git says:", bad)
        return bad
    def items(s, pw=None):
        n = s.nb(pw); return {p: [i for i in n.page(p)["items"]] for p in n.page_ids}
def pair(tmp=None):
    tmp = tmp or tempfile.mkdtemp(dir=SB)
    bare, a, b, i = two_computers(tmp)
    return C(a, i), C(b, i)
def show(c, pw=None):
    n = c.nb(pw)
    return n.encrypted, [(p[:6], [(i.get("text") or i["id"]) if "enc" not in i else "ENC!" for i in n.page(p)["items"]]) for p in n.page_ids], n.damaged
def add(nb, pid, *items):
    nb.page(pid)["items"] = nb.page(pid)["items"] + list(items); nb.save_page(pid); nb.save_notebook()
def case(f):
    print("==", f.__name__, "-", (f.__doc__ or "").strip())
    try: f()
    except Exception: traceback.print_exc()
