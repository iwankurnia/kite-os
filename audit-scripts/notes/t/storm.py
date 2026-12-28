"""python3 storm.py SEED SECONDS FLAGS SIDES(e.g. ab, abc; capital: the old Notes) [kill]"""
from base import *
import random, signal
from collections import Counter
seed, secs, flags, names = int(sys.argv[1]), float(sys.argv[2]), sys.argv[3], sys.argv[4]; kill = "kill" in sys.argv
rnd = random.Random(seed); D = tempfile.mkdtemp(dir=SB); bare, a, b, i = two_computers(D)
sides = {"a": a, "b": b}
if len(names) > 2: sides["c"] = clone(D, "c", bare)
led = D + "/ledger"; open(led, "w").close()
def start(n, k, s):
    return subprocess.Popen([sys.executable, "-W", "ignore", "/out/t/w.py", sides[n.lower()], n.lower(), str(seed * 100 + k), str(s), flags, led],
        env=dict(os.environ, TREE="/work/old" if n.isupper() else os.environ.get("TREE", "/work/new")), start_new_session=True, stderr=open(D+"/err","a"))
end = time.time() + secs; k = 0; run = {}
for n in names: k += 1; run[n] = start(n, k, secs)
kills = 0
while time.time() < end:
    time.sleep(rnd.random() * 1.5 if kill else 1)
    if kill:
        n = rnd.choice(names); p = run[n]; p.kill()
        if rnd.random() < .5: subprocess.run("for p in $(pgrep git); do [ \"$(readlink /proc/$p/cwd)\" = '%s' ] && kill -9 $p; done" % sides[n.lower()], shell=True)
        p.wait(); kills += 1; k += 1; run[n] = start(n, k, max(1, end - time.time()))
for p in run.values():
    try: p.wait(150)
    except subprocess.TimeoutExpired: print("HANGS"); p.kill()
rows = [json.loads(x) for x in open(led)]
pws = open(D + "/passwords").read().split("\n")[:-1] if os.path.exists(D + "/passwords") else []
gits = {n: sync.Git(f) for n, f in sides.items()}
last = []
for r in range(8):
    last = []
    for n, g in gits.items():
        for x in (g.commit([os.path.join(sides[n], y) for y in os.listdir(sides[n]) if y != ".git"], "z"), g.pull(), g.push()):
            if not x["ok"]: last.append((n, x["error"]))
            if not x["ok"] and "new password" in x["error"]:     # as the message says: taken off here, one of them
                for nb in model.list_notebooks(sides[n]):
                    if nb.encrypted and nb.title == "Locked notebook":
                        ours, theirs = nb.data["encryption"], g._blob_json("origin/main:%s/notebook.json" % nb.id)
                        if theirs and theirs.get("encryption") not in (None, ours):
                            for p in pws:
                                try: nb.unlock(p); break
                                except ValueError: pass
                            try: nb.decrypt()
                            except ValueError as e: print("NOT DECRYPTED", nb.id, e); bad0 = True
print("errors at the end:", last[-3:]); heads = {git(f, "rev-parse", "HEAD") for f in sides.values()}; print("one head:", len(heads) == 1)
gone_i, gone_w = set(), Counter()
gw = set()
for r in rows:
    if r["op"] == "gone":
        for ty, ident, words in r["what"]: gone_i.add(ident); gw |= set(words.split())
bad = 0
for n, f in sides.items():
    ids, words, pics, enc, dam, missing, dup, plain = set(), Counter(), set(), 0, 0, 0, 0, 0
    for nb in model.list_notebooks(f):
        if nb.encrypted:
            for p in pws:
                try: nb.unlock(p); break
                except ValueError: pass
            if nb.codec is None: print(n, nb.id, "OPENS WITH NO PASSWORD"); bad += 1; continue
            raw = [i for p in nb.page_ids for i in (model.read_json(nb.page_path(p))["items"] if os.path.exists(nb.page_path(p)) else [])]
            plain += sum("enc" not in i for i in raw)
        if len(set(nb.page_ids)) != len(nb.page_ids): dup += 1
        for p in nb.page_ids:
            if not os.path.exists(nb.page_path(p)): missing += 1
            for it in nb.page(p)["items"]:
                ids.add(it["id"])
                if "enc" in it: enc += 1; continue
                if it["type"] == "text": words.update(it["text"].split())
                if it["type"] == "image":
                    d = nb.asset_bytes(it["asset"]); pics |= {d.decode()[:len(d)//99]} if d else set()
        dam += len(nb.damaged)
    kinds = {"id": ids, "word": words, "pic": pics}
    made = [r for r in rows if r["op"] == "made"]
    lost = [(r["kind"], r["what"], r["nb"][:5], r["page"][:5]) for r in made if r["what"] not in kinds[r["kind"]] and r["what"] not in gone_i and r["what"] not in gw]
    print("%s: made %d, LOST %d %s | unreadable items %d, damaged %d, pages without file %d, twice in the list %d, plain in a locked one %d, texts there more than once %d | status %r" % (
        n, len(made), len(lost), lost[:6], enc, dam, missing, dup, plain, sum(v > 1 for v in words.values()), git(f, "status", "--porcelain")[:200]))
    bad += len(lost) + enc + dam
c = Counter((r["op"], (r.get("words") if isinstance(r.get("words"), str) else str(r.get("words")))[:170 if r["op"] != "CRASH" else 2500]) for r in rows if r["op"] not in ("made", "gone", "rounds", "pw"))
for (op, wd), v in c.most_common(12): print("  %4d %s %s" % (v, op, wd))
print("rounds", [r["words"] for r in rows if r["op"] == "rounds"], "commits", git(a, "rev-list", "--count", "HEAD").strip(), "passwords", len(pws), "kills", kills, "| stderr", open(D+"/err").read()[-600:])
if (bad or 'CRASH' in c) and os.environ.get("KEEP"): shutil.rmtree(os.environ["KEEP"], ignore_errors=True); shutil.copytree(D, os.environ["KEEP"], symlinks=True)
