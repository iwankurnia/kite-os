"""One computer of the storm: python3 w.py FOLDER NAME SEED SECONDS FLAGS LEDGER"""
import os, sys, json, random, threading, time, types, shutil, inspect, subprocess, traceback
TREE = os.environ["TREE"]
sys.path[:0] = [TREE + "/packages/kite-notes/usr/lib/kite/notes", TREE + "/packages/kite-shell/usr/lib/kite/ui"]
import warnings; warnings.simplefilter("ignore")
from kitenotes import model, sync, dialogs, window
folder, me, seed, seconds, flags, ledger = sys.argv[1], sys.argv[2], int(sys.argv[3]), float(sys.argv[4]), sys.argv[5].split(","), sys.argv[6]
NEW = hasattr(sync, "Files")
rnd = random.Random(seed); L = open(ledger, "a")
def log(**k): L.write(json.dumps(k) + "\n"); L.flush()
PW = os.path.dirname(ledger) + "/passwords"
def passwords():
    try: return open(PW).read().split("\n")[:-1]
    except OSError: return []
tried = []
def ask(_w, _t, error=None):
    p = passwords(); tried.append(1) if error else tried.clear()
    return p[-1 - len(tried) % len(p)]
dialogs.ask_password = ask
window.kiteui.confirm = lambda *a, **k: True
told = []
window.kiteui.message = lambda _w, *w, **_k: (told.append(w), log(op="told", who=me, words=[str(x) for x in w]))
class W:
    def __init__(s, nb, git, keys):
        s.nb, s.dirty, s.dirty_nb, s.save_source, s.save_error = nb, set(), False, 0, ""
        s.saved_nb, s.asking = model.copy.deepcopy(nb.data), False
        if NEW: s.files = git.files
        s.syncer, s.sync_status, s.keys, s.thumbs, s.thumb_stale = None, {}, keys, {}, set()
        no = lambda *_a: None
        s.canvas = types.SimpleNamespace(page_changed=no, forget_history=no, finish_text=no, clear_selection=no, pages_changed=no, show_page=no, current=None, cache={}, zoom=1, set_notebook=no)
        s.nb_title = types.SimpleNamespace(get_text=lambda: "T", set_text=no)
        s.main_stack = types.SimpleNamespace(get_visible_child_name=lambda: "notebook")
        s._refresh_thumbs = s.set_title = s._fill_pages = s._schedule_save = s.fill_library = no
        for p in nb.page_ids: nb.page(p)
        s.saved_items = {p: list(nb.page(p)["items"]) for p in nb.page_ids}
    def __getattr__(s, n):
        x = inspect.getattr_static(window.NotesWindow, n)
        return x.__func__ if isinstance(x, staticmethod) else types.MethodType(x, s)
    def _committed(s, paths): pass
    def _save_failed(s, e, tell=True): log(op="failed", who=me, words=repr(e)); return False
    def show_library(s): s.nb = None; return True
_r=sync._run
def traced(args, cwd, *a, **k):
    p=os.path.join(folder,"own-%s.txt"%me); z=lambda: os.path.getsize(p) if os.path.exists(p) else 0
    x=z(); r=_r(args,cwd,*a,**k); y=z()
    if y<x: log(op="SHRUNK",who=me,words="%d -> %d by %s rc %s %s"%(x,y,list(args)[:9],r[0],str(r[2])[:200]))
    return r
sync._run=traced
git = sync.Git(folder)
if NEW and git.cut.there(): git.cut.finish(1)
stop = threading.Event(); news = []; lk = threading.Lock(); errors = []; pause = threading.Event()
twice = threading.Event()
def changed(p):
    with lk: news.extend(p)
git.on_changed = changed
def worker():
    lock = sync.RepoLock(git)
    while not stop.is_set():
        lock.acquire()
        try:
            for f in (lambda: git.commit([os.path.join(folder, n) for n in list(known)], me), git.pull, git.push):
                r = f()
                if not r["ok"]:
                    if "new password" in r["error"]: twice.set()
                    log(op="git", who=me, words=r["error"])
                if stop.is_set(): break
        except Exception: log(op="CRASH", who=me, words=traceback.format_exc())
        finally: lock.release()
        time.sleep(rnd.random() * .05)
known = set(os.listdir(folder)) - {".git"}
keys = {}
def openit(nb):
    if nb.encrypted:
        k = keys.get(nb.id)
        if not (k and nb.key_fits(k)):
            for p in reversed(passwords()):
                try: keys[nb.id] = nb.unlock(p); break
                except ValueError: pass
            else: raise SystemExit(log(op="LOCKEDOUT", who=me) or 3)
        else: nb.use_key(k)
    return W(nb, git, keys)
def pick():
    nbs = model.list_notebooks(folder)
    if not nbs:
        nb = model.create(folder, "again"); known.add(nb.id); return nb
    nb = rnd.choice(nbs); known.add(nb.id); return nb
w = None
t = threading.Thread(target=worker, daemon=True); t.start()
n = 0; end = time.time() + seconds; base = "%s%x" % (me, int(time.time()*1000) & 0xffffff)
def T(): return model.now_ms() + (86400000 if "clock" in flags and me == "b" else 0)
try:
  while time.time() < end:
    n += 1
    if w is None or w.nb is None or rnd.random() < .04:
        if w is not None and w.nb is not None: w.save_now()
        try: w = openit(pick())
        except (OSError, ValueError) as e: log(op="open", who=me, words=repr(e)); w = None; continue
    with lk: mine, news = (news, []) if rnd.random() < .5 else ([], news)
    if mine: w._files_changed(mine)
    if w.nb is None: continue
    nb = w.nb
    if not nb.page_ids: w.add_page()
    if w.nb is None or not nb.page_ids: continue
    if not os.path.exists(nb.path) and rnd.random() < .5: w = None; continue       # deleted elsewhere: the person closes it
    pid = rnd.choice(nb.page_ids[:6]); page = nb.page(pid); r = rnd.random(); tok = "%s_%d_" % (base, n); made = []
    items = page["items"]
    if r < .45: items = items + [{"id": tok, "type": "stroke", "tool": "pen", "colour": "#1d3a8a", "width": 60, "t": T(), "points": [rnd.randrange(9999) for _ in range(30)]}]; made = [("id", tok)]
    elif r < .6: items = items + [{"id": tok, "type": "text", "x": 0, "y": 9, "w": 99, "text": tok, "size": 120, "bold": False, "colour": "#000000", "t": T()}]; made = [("word", tok)]
    elif r < .7 and "pics" in flags:
        a = nb.add_asset((tok * 99).encode(), "png"); items = items + [{"id": tok, "type": "image", "asset": a, "x": 0, "y": 0, "w": 9, "h": 9, "t": T()}]; made = [("pic", tok)]
    elif r < .82:      # another version of something there
        c = [i for i in items if "enc" not in i]
        if c:
            o = rnd.choice(c); m = dict(o, t=T())
            if o["type"] == "text": m["text"] = o["text"] + " " + tok; made = [("word", tok)]
            elif o["type"] == "image": m["x"] = rnd.randrange(999)
            else: m["colour"] = "#%06x" % rnd.randrange(1 << 24)
            items = [m if i is o else i for i in items]
    elif r < .9:
        if items:
            o = rnd.choice(items); log(op="gone", what=[[o["type"], o["id"], o.get("text", "")]]); items = [i for i in items if i is not o]
    if items is not page["items"]: page["items"] = items; w.dirty.add(pid)
    if w.save_now():
        for k, x in made: log(op="made", kind=k, what=x, nb=nb.id, page=pid)
    elif w.nb is None: log(op="closed", who=me); continue
    if w.nb is None: continue
    do = rnd.random()
    def seen(ps): return [[i["type"], i["id"], i.get("text", "")] for p in ps for i in nb.page(p)["items"]]
    try:
        if do < .04: w.add_page()
        elif do < .06: w.duplicate_page(pid)
        elif do < .10 and "del" in flags and len(nb.page_ids) > 1: log(op="gone", what=seen([pid]), page=pid); w.delete_page(pid)
        elif do < .13: w.move_page(pid, rnd.randrange(len(nb.page_ids)))
        elif do < .16: w.set_page_pattern(pid, rnd.choice(model.PATTERNS + (None,)))
        elif do < .175 and "books" in flags: x = model.create(folder, tok, password=(rnd.choice(passwords() + [None]) if "pw" in flags else None)); known.add(x.id)
        elif do < .18 and "books" in flags and len(model.list_notebooks(folder)) > 2:
            log(op="gone", what=seen(nb.page_ids), nb=nb.id)
            with (git.files if NEW else threading.Lock()): shutil.rmtree(nb.path)
            w = None; continue
        elif "pw" in flags and (do < .195 or twice.is_set() and me == "a" and nb.encrypted):
            act = rnd.choice(("change", "remove")) if nb.encrypted else "encrypt"
            if twice.is_set() and me == "a": act = "remove"; twice.clear(); 
            pw = "%s-%d-words" % (base, n)
            if act != "remove": open(PW, "a").write(pw + "\n")
            dialogs.new_password = lambda *_a, **_k: pw
            log(op="pw", who=me, act=act, nb=nb.id)
            w.encryption(None, act)
    except (OSError, ValueError) as e: log(op="RAISED", who=me, words=traceback.format_exc())
    time.sleep(rnd.random() * .03)
  if w is not None and w.nb is not None: w.save_now()
except SystemExit: raise
except Exception: log(op="CRASH", who=me, words=traceback.format_exc())
stop.set(); t.join(100); log(op="rounds", who=me, words=n)
os._exit(0)
