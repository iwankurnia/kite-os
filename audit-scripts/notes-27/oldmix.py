"""One computer still has v2026.12.26: it changes the password of a notebook whose former keys came together in a merge ("chains")."""
from b1 import *
for _n in [n for n in globals() if n.startswith('t_')]: del globals()[_n]
def old(folder, code):
    r = subprocess.run([sys.executable, "-B", "-c", "import sys; sys.path[:0] = ['/keep/old26/packages/kite-notes/usr/lib/kite/notes']\nfrom kitenotes import model, sync, crypt\nimport os\n" + code, folder], capture_output=True, text=True); return (r.stdout + r.stderr).strip()
def t_old_changes_password(tmp):
    a, b = pair(tmp); pid = a.nb().page_ids[0]; c = os.path.join(tmp, "c"); sh(tmp, "git clone -q pair/hub.git c"); me(c)
    a.nb().encrypt("X"); go(a)
    nb = b.nb(); nb.encrypt("Y"); b.add(nb, pid, text("ty", "by b under Y")); b.git.commit([b.path], "x"); r = b.git.pull(); print("   ", r["error"])
    t = r["passwords"]; nb = b.nb("Y"); nb.join(t["theirs"], crypt.unlock("X", t["theirs"], nb.id), t["keep"])
    a.nb("X").change_password("W"); go(a)          # before b's join is sent
    print("   ", go(b), go(a)); e = a.nb("W").data["encryption"]; print("    settings:", {k: (v if k == "salts" else "...") for k, v in e.items()}, "a reads", a.words("W"))
    print("    old:", old(c, """
g = sync.Git(sys.argv[1]); print(g.pull()['error']); nb = model.list_notebooks(sys.argv[1])[0]; nb.unlock('W')
print([i.get('text') or 'not opened' for i in nb.page(nb.page_ids[0])['items']]); nb.change_password('V'); print(g.commit([nb.path], 'x')['error'], g.push()['error'])"""))
    print("   ", go(a), "a reads", a.words("V"))
main(globals()) if __name__ == "__main__" else None
