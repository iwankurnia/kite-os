"""How often git 2.47's `add -A -- FOLDER EXCLUDES` leaves a new notebook out, over random notebook ids; and a new page / first picture in a known one."""
from b1 import *
for _n in [n for n in globals() if n.startswith('t_')]: del globals()[_n]
def t_rate(tmp):
    OLDX = (":(exclude,glob)**/.kite-notes-*", ":(exclude,glob)**/*.part")
    for label, ex in (("1497038b", sync.TEMP_EXCLUDES), ("v26 and 715c9b73", OLDX)):
        for sub in ("", "Notes", "abcdefghi", "Documents", "Documents/Notes", "Meine Notizen"):
            n = new = page = pic = 0
            for i in range(40):
                t = tmp + "/r"; shutil.rmtree(t, ignore_errors=True); nid = model.new_id(); rel = os.path.join(sub, nid); d = os.path.join(t, rel); os.makedirs(d + "/pages"); sh(t, "git init -q -b main"); w = lambda f: open(d + f, "w").write("1")
                w("/notebook.json"); w("/pages/%s.json" % model.new_id()); add = lambda: subprocess.run(["git", "add", "-A", "--", rel, *ex], cwd=t); count = lambda: sh(t, "git ls-files -z").count("\0")
                add(); new += count() < 2; sh(t, "git add -A"); w("/pages/%s.json" % model.new_id()); add(); page += count() < 3; sh(t, "git add -A"); os.makedirs(d + "/assets"); w("/assets/%s.png" % (model.new_id() * 2)); add(); pic += count() < 4; n += 1
            print("   %-17s %-16r left out of %d: new notebook %d, new page %d, first picture %d" % (label, sub, n, new, page, pic), flush=True)
main(globals())
