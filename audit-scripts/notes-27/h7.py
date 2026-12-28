from h6 import *
for _n in [n for n in globals() if n.startswith('t_')]: del globals()[_n]
def t_many(tmp):
    OLDX = (":(exclude,glob)**/.kite-notes-*", ":(exclude,glob)**/*.part"); t = tmp + "/r"; os.makedirs(t); sh(t, "git init -q -b main")
    for sub in ("", "Notes", "Documents"):
        bad = {"new": [], "old": []}; ls = 0; N = 1200 if sub != "Documents" else 400
        for i in range(N):
            nid = model.new_id(); rel = os.path.join(sub, nid); d = os.path.join(t, rel); os.makedirs(d + "/pages"); open(d + "/notebook.json", "w").write("1"); open(d + "/pages/%s.json" % model.new_id(), "w").write("1")
            for k, ex in (("new", sync.TEMP_EXCLUDES), ("old", OLDX)):
                r = subprocess.run(["git", "add", "-A", "-n", "--", rel, *ex], cwd=t, capture_output=True, text=True).stdout
                if r.count("add '") < 2: bad[k].append(nid)
            ls += subprocess.run(["git", "--literal-pathspecs", "ls-files", "-o", "--exclude-standard", "-z", "--", rel], cwd=t, capture_output=True, text=True).stdout.count("\0") == 2
            shutil.rmtree(d)
        print("  ", repr(sub), "of", N, "left out: 1497038b", len(bad["new"]), bad["new"][:4], "| before", len(bad["old"]), bad["old"][:4], "| ls-files -o right", ls, flush=True)
main(globals())
