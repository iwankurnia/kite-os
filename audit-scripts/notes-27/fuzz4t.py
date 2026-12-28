"""fuzz4: as fuzz3, but with a history, so that Aside._sealed itself runs (git log is played by hist()). (second one: whole notebooks put back as they were, PDF pages, pictures copied to other pages, readable files that come back) Histories of N computers and one server, without git: only the notebook's own merge (Aside._book) and model/crypt.
fuzz2.py SEED COUNT [OPS] [COMPUTERS]"""
import random, sys, hashlib
from base import *
from kitenotes import aside
crypt.SCRYPT.update(n=2)
A = aside.Aside.__new__(aside.Aside)
DATA = {}
A.blobs = lambda entries: {e[1]: DATA[e[1]] for e in entries if e}
CLOCK = [1000000]
COMMITS = []            # (tree, parents)
def commit(t, *parents): print("   #%d" % len(COMMITS), parents, end=" "); COMMITS.append((t, parents)); return len(COMMITS) - 1
def reach(c):
    seen, todo = set(), [c]
    while todo:
        x = todo.pop()
        if x not in seen: seen.add(x); todo += COMMITS[x][1]
    return seen
class G:
    LONG = 9
    @staticmethod
    def _blob_json(what):
        c, p = what.split(":", 1); e = COMMITS[int(c)][0].get(os.path.relpath(p, "nb")); return json.loads(DATA[e[1]]) if e else None
A.git = G
def hist(args, timeout=None, **_k):
    assert "log" in args and "--diff-filter=D" in args; rev = args[args.index("--") - 1]; paths = {os.path.relpath(p, "nb") for p in args[args.index("--") + 1:]}; out = ""
    for c in sorted(reach(int(rev)), reverse=True):
        for p in COMMITS[c][1]:
            gone = [x for x in paths if x in COMMITS[p][0] and x not in COMMITS[c][0]]
            if gone: out += "\1%d\0\n" % c + "".join("nb/%s\0" % x for x in gone)
    return out
A._do = hist
was_ = A._sealed
def told_(folder, files, sides, revs, settings):
    got = was_(folder, files, sides, revs, settings)
    if got:
        print("   >> _sealed keeps away", got)
        for r in revs:
            for c in sorted(reach(int(r))):
                for p in COMMITS[c][1]:
                    for f in got:
                        if f in COMMITS[p][0] and f not in COMMITS[c][0]: print("      side", r, "commit", c, "parents", COMMITS[c][1], "without it; notebook there" if "notebook.json" in COMMITS[c][0] else "no notebook", "encrypted", bool(NBJ(COMMITS[c][0]).get("encryption")), "sealed files", sum(x.endswith(".enc") for x in COMMITS[c][0]), "readable in parent", sorted(x[-9:] for x in COMMITS[p][0] if "assets" in x), "parent encrypted", bool(NBJ(COMMITS[p][0]).get("encryption")))
    return got
A._sealed = told_
def now():
    CLOCK[0] += random.Random(CLOCK[0]).randint(1, 3); return CLOCK[0]
model.now_ms = now
class Stuck(Exception): pass
def tree(path):
    out = {}
    if not os.path.exists(path + "/notebook.json") and not os.path.isdir(path): return out
    for top, _d, names in os.walk(path):
        for n in names:
            if n.startswith(".kite") or n.endswith(".part"): continue
            p = os.path.join(top, n); d = open(p, "rb").read(); h = hashlib.sha1(d).hexdigest(); DATA[h] = d
            out[os.path.relpath(p, path)] = ("100644", h)
    return out
def put(path, old, new):
    for n in old:
        if n not in new: os.unlink(os.path.join(path, n))
    for n, e in new.items():
        if old.get(n) != e:
            p = os.path.join(path, n); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "wb").write(DATA[e[1]])
def NBJ(t): return json.loads(DATA[t['notebook.json'][1]]) if 'notebook.json' in t else {}
def merge(base, ours, theirs, revs=None):
    if base == theirs: return ours
    if base == ours: return theirs
    out = dict(ours)
    try:
        for n, e in A._book("nb", base, ours, theirs, DATA, False, revs).items():
            out.pop(n, None)
            if isinstance(e, str):
                h = hashlib.sha1(e.encode()).hexdigest(); DATA[h] = e.encode(); out[n] = ("100644", h)
            elif e: out[n] = e
    except aside.CannotMerge as e:
        if e.passwords: raise model.TwoPasswords(e.passwords) from None
        raise
    return out
class C:
    def __init__(self, at, name, base): self.path, self.name, self.base = os.path.join(at, name, "nb"), name, base; os.makedirs(self.path + "/pages"); put(self.path, {}, base); self.head = 0; self.last = base
    def commit(self):
        t = tree(self.path)
        if t != self.last: self.head = commit(t, self.head); self.last = t
        return t
    def nb(self, seal=True):
        nb = model.open_notebook(self.path)
        if nb.encrypted:
            for w in reversed(WORDS):
                try: nb.unlock(w); break
                except ValueError: pass
            assert not nb.locked, "no password opens it"
        for p in nb.page_ids: nb.page(p)
        if seal and nb.look_for_readable(): nb.seal_rest(); nb.save_notebook()
        return nb
WORDS = []
def one(seed, tmp, ops, n, trace=False):
    rnd = random.Random(seed); WORDS[:] = []; DATA.clear(); COMMITS[:] = []; CLOCK[0] = 10**6 + seed * 1000
    at = tempfile.mkdtemp(dir=tmp); first = model.create(at, "Title")
    server = tree(first.path); shead = commit(server); sealed = {}; cs = [C(at, "abcd"[i], server) for i in range(n)]
    alive, gone, seen, log = {}, set(), {c.name: set() for c in cs}, []
    def say(*w):
        log.append(" ".join(map(str, w)))
        if trace: print("  ", log[-1])
    k = [0]; snaps = {c.name: [server] for c in cs}; knew = {c.name: set() for c in cs}; knew['server'] = set(); exposed = []
    plain = lambda t: {n for n in t if n.startswith('assets/') and not n.endswith('.enc')}
    def word():
        k[0] += 1; WORDS.append("word %d" % k[0]); return WORDS[-1]
    def pull(c, always=False):
        nonlocal server, shead
        for turn in range(6):
            ours = c.commit()
            try:
                new = merge(c.base, ours, server, (str(c.head), str(shead))); break
            except model.TwoPasswords as e:
                t = e.keep; nb = c.nb(seal=rnd.random() < .5)
                key = None
                for w in WORDS:
                    try: key = crypt.unlock(w, t["theirs"], nb.id); break
                    except ValueError: pass
                say(c.name, "joins, keep", t["keep"]); assert key, "nobody knows the other password"
                nb.join(t["theirs"], key, t["keep"])
        else: raise Stuck("two passwords for ever")
        if NBJ(new).get("encryption") and new is not ours and new is not server:
            for side, who in ((ours, c.name), (server, "server")):
                for f in plain(new) - plain(side):
                    if f in sealed and sealed[f] in reach(c.head if side is ours else shead) and json.loads(DATA[COMMITS[sealed[f]][0]["notebook.json"][1]])["encryption"]["salt"] in crypt.former_salts(NBJ(new)["encryption"]): exposed.append((c.name, f, who))
        put(c.path, ours, new)
        if new == server and c.base == ours: c.head = shead
        elif shead not in reach(c.head): c.head = commit(new, c.head, shead)
        c.last = new; c.base = server; say(c.name, "pull")
        if new != server:
            if always or rnd.random() < .8: server = new; shead = c.head; c.base = new; say(c.name, "push")
            else: pass
        c.nb(seal=False); knew[c.name] |= plain(new); knew["server"] |= plain(server); snaps[c.name].append(new)
    for step in range(ops):
        c = rnd.choice(cs); op = rnd.choice(["write", "write", "text", "pic", "pull", "pull", "pull", "add", "dup", "del", "erase", "on", "off", "change", "change", "revert", "revert", "pdf", "copy", "copy"])
        if op == "pull": pull(c); continue
        nb = c.nb(seal=rnd.random() < .7); pid = rnd.choice(nb.page_ids) if nb.page_ids else nb.add_page()
        k[0] += 1; name = "%s%d" % (c.name, k[0])
        if op in ("write", "text", "pic"):
            it = {"id": name, "type": "stroke", "points": [k[0]], "t": now()} if op == "write" else text(name, "words " + name, now()) if op == "text" else dict(picture(nb, name, name.encode() * 20), t=now())
            nb.page(pid)["items"].append(it); nb.save_page(pid); nb.save_notebook(); alive[name] = op
        elif op == "add": nb.add_page()
        elif op == "pdf": nb.add_page(background={"pdf": nb.add_asset(name.encode() * 30, "pdf"), "page": 0, "w": 9, "h": 9}, items=[{"id": name, "type": "stroke", "points": [1], "t": now()}]); alive[name] = op
        elif op == "copy":
            pics = [i for p in nb.page_ids for i in nb.page(p)["items"] if i["type"] == "image" and "enc" not in i]
            if not pics: continue
            nb.page(pid)["items"].append(dict(rnd.choice(pics), id=name, t=now())); nb.save_page(pid); nb.save_notebook(); alive[name] = op
        elif op == "revert":
            old = rnd.choice(snaps[c.name]); here = tree(c.path); put(c.path, here, old)
            had = {i["id"] for p in nb.page_ids for i in nb.page(p)["items"]}; n2 = c.nb(seal=False); gone |= had - {i["id"] for p in n2.page_ids for i in n2.page(p)["items"]}
        elif op == "dup" and len(nb.page_ids) < 6: nb.duplicate_page(pid)
        elif op == "del" and len(nb.page_ids) > 1:
            gone |= {i["id"] for i in nb.page(pid)["items"]}; nb.delete_page(pid)
        elif op == "erase" and nb.page(pid)["items"]:
            i = rnd.choice(nb.page(pid)["items"]); gone.add(i["id"]); nb.page(pid)["items"].remove(i); nb.save_page(pid); nb.save_notebook()
        elif op == "on" and not nb.encrypted: nb.encrypt(word())
        elif op == "off" and nb.encrypted: nb.decrypt()
        elif op == "change" and nb.encrypted: nb.change_password(word())
        else: continue
        before = plain(c.last)
        rnd.random(); t_ = c.commit()
        if op == "on" and t_ is c.last: sealed.update(dict.fromkeys(before - plain(t_), c.head))
        knew[c.name] |= plain(t_); snaps[c.name].append(t_)
        say(c.name, op, name, pid[:4], "enc" if nb.encrypted else "")
    for _r in range(3):
        for c in cs: pull(c, True)
    # every one now
    trees = []
    for c in cs:
        nb = c.nb(seal=False); there = {i["id"]: i for p in nb.page_ids for i in nb.page(p)["items"]}
        assert not nb.damaged and all(os.path.exists(nb.page_path(p)) for p in nb.page_ids)
        bad = [i for i, x in there.items() if "enc" in x]; assert not bad, "%s cannot open %s" % (c.name, bad)
        for i, x in there.items():
            if x["type"] == "image": 
                d = nb.asset_bytes(x["asset"]); assert d, "%s: picture %s is gone: %s, encrypted %s" % (c.name, i, x["asset"], nb.encrypted)
        for p in nb.page_ids:
            f = (nb.page(p).get("background") or {}).get("pdf"); assert not f or nb.asset_bytes(f), "%s: the PDF of a page is gone" % c.name
        lost = [i for i in alive if i not in gone and i not in there]; assert not lost, "%s lost %s" % (c.name, lost)
    if os.environ.get('EXPOSED'): assert not exposed, 'READABLE again %s' % exposed[0][2].replace('a', 'x')
    c = cs[0]; nb = c.nb(seal=False)
    if nb.encrypted:
        if nb.look_for_readable(): nb.seal_rest()
        nb = c.nb(seal=False); assert not nb.look_for_readable(), "readable after sealing"
        plain = [n for n, e in tree(c.path).items() if b"words " in DATA[e[1]]]; assert not plain, "readable: %s" % plain
    if rnd.random() < .5 and nb.encrypted:
        nb.decrypt(); nb = c.nb(); assert all("enc" not in i for p in nb.page_ids for i in nb.page(p)["items"])
        for p in nb.page_ids:
            for i in nb.page(p)["items"]: assert i["type"] != "image" or nb.asset_bytes(i["asset"]), "picture gone when the password goes"
    shutil.rmtree(at); return log
if __name__ == "__main__":
    s, count = int(sys.argv[1]), int(sys.argv[2]); ops = int(sys.argv[3]) if len(sys.argv) > 3 else 25; n = int(sys.argv[4]) if len(sys.argv) > 4 else 3
    tmp = tempfile.mkdtemp(dir="/dev/shm"); kinds = {}; end = time.time() + float(os.environ.get("SECONDS_", "95")); done = 0
    for seed in range(s, s + count):
        if time.time() > end: break
        done += 1
        try: one(seed, tmp, ops, n, trace=count == 1)
        except Exception as e:
            key = "%s: %s" % (type(e).__name__, "".join(ch for ch in str(e) if not ch.isdigit())[:60]); kinds.setdefault(key, []).append(seed)
            if len(kinds[key]) == 1 or count == 1: traceback.print_exc(limit=-5, file=sys.stdout)
    print(done, "histories;", {k: (len(v), v[:8]) for k, v in kinds.items()} or "nothing wrong")
    shutil.rmtree(tmp)
