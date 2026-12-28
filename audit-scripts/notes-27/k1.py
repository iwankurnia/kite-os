"""8a96bc3c Aside._add against plain `git add -A -- FOLDER`: the same work tree, both indexes compared."""
from b1 import *
from kitenotes import aside
for _n in [n for n in globals() if n.startswith('t_')]: del globals()[_n]
W = lambda p, d="1\n": (os.makedirs(os.path.dirname(p), exist_ok=True), open(p, "wb").write(d if isinstance(d, bytes) else d.encode()))
def ls(repo, idx=None):
    r = subprocess.run(["git", "ls-files", "-s", "-z"], cwd=repo, capture_output=True, env=dict(os.environ, **({"GIT_INDEX_FILE": idx} if idx else {}))); return set(r.stdout.split(b"\0")) - {b""}
def rm(p): shutil.rmtree(p) if os.path.isdir(p) and not os.path.islink(p) else os.unlink(p)
CASES = {}
def case(f): CASES[f.__name__] = f; return f
# each: (repo, folder nb, before commit) -> generator: yield after the start state, then changes
@case
def plain(r, n): yield; W(n + "/pages/new.json"); W(n + "/assets/a.png"); W(n + "/pages/p1.json", "2\n"); os.unlink(n + "/pages/p2.json")
@case
def symlink_new(r, n): yield; os.symlink("p1.json", n + "/pages/link.json"); os.symlink("nowhere", n + "/broken"); os.symlink("/etc", n + "/dirlink")
@case
def file_to_link(r, n): yield; os.unlink(n + "/pages/p1.json"); os.symlink("p2.json", n + "/pages/p1.json")
@case
def file_to_folder(r, n): yield; os.unlink(n + "/x"); W(n + "/x/y/z")
@case
def folder_to_file(r, n): yield; shutil.rmtree(n + "/d"); W(n + "/d")
@case
def folder_to_link_same(r, n): yield; os.rename(n + "/d", r + "/moved"); os.symlink("../moved", n + "/d")
@case
def folder_to_link_changed(r, n): yield; os.rename(n + "/d", r + "/moved"); W(r + "/moved/e", "other content\n"); os.symlink("../moved", n + "/d")
@case
def folder_to_link_missing(r, n): yield; os.rename(n + "/d", r + "/moved"); os.unlink(r + "/moved/e"); os.symlink("../moved", n + "/d")
@case
def link_to_folder(r, n): os.symlink("d", n + "/l"); yield; os.unlink(n + "/l"); W(n + "/l/in")
@case
def folder_emptied(r, n): yield; shutil.rmtree(n + "/d"); os.mkdir(n + "/d")
@case
def fifo(r, n): yield; os.mkfifo(n + "/pages/fifo"); W(n + "/pages/n.json")
@case
def file_to_fifo(r, n): yield; os.unlink(n + "/x"); os.mkfifo(n + "/x"); W(n + "/pages/n.json")
@case
def nested_repo(r, n): yield; sh(n, "git init -q inner; cd inner; echo 1 > f; git add f; git -c user.name=x -c user.email=x@x commit -qm x"); W(n + "/pages/n.json")
@case
def nested_empty_repo(r, n): yield; sh(n, "git init -q inner; echo 1 > inner/f"); W(n + "/pages/n.json")
@case
def folder_becomes_repo(r, n): yield; sh(n + "/d", "git init -q; git add -A; git -c user.name=x -c user.email=x@x commit -qm x"); W(n + "/d/new"); W(n + "/pages/n.json")
@case
def submodule_moved(r, n):
    sh(n, "git init -q sub; cd sub; echo 1 > f; git add f; git -c user.name=x -c user.email=x@x commit -qm x"); sh(r, "git add -A 2>/dev/null"); yield; sh(n + "/sub", "echo 2 > f; git -c user.name=x -c user.email=x@x commit -qam y")
@case
def submodule_dirty(r, n):
    sh(n, "git init -q sub; cd sub; echo 1 > f; git add f; git -c user.name=x -c user.email=x@x commit -qm x"); sh(r, "git add -A 2>/dev/null"); yield; W(n + "/sub/f", "dirty\n"); W(n + "/pages/n.json")
@case
def submodule_gone(r, n):
    sh(n, "git init -q sub; cd sub; echo 1 > f; git add f; git -c user.name=x -c user.email=x@x commit -qm x"); sh(r, "git add -A 2>/dev/null"); yield; shutil.rmtree(n + "/sub")
@case
def submodule_emptied(r, n):
    sh(n, "git init -q sub; cd sub; echo 1 > f; git add f; git -c user.name=x -c user.email=x@x commit -qm x"); sh(r, "git add -A 2>/dev/null"); yield; shutil.rmtree(n + "/sub"); os.mkdir(n + "/sub"); W(n + "/pages/n.json")
@case
def submodule_to_files(r, n):
    sh(n, "git init -q sub; cd sub; echo 1 > f; git add f; git -c user.name=x -c user.email=x@x commit -qm x"); sh(r, "git add -A 2>/dev/null"); yield; shutil.rmtree(n + "/sub"); W(n + "/sub/f")
@case
def ignored(r, n): W(r + "/.gitignore", "*.png\n/%s/pages/ig*\n" % os.path.relpath(n, r)); yield; W(n + "/assets/a.png"); W(n + "/pages/ig1.json"); W(n + "/pages/n.json"); W(r + "/.git/info/exclude", "excl*\n"); W(n + "/pages/excl.json")
@case
def ignored_tracked(r, n): yield; W(r + "/.gitignore", "*.json\n"); W(n + "/pages/p1.json", "2\n"); os.unlink(n + "/pages/p2.json"); W(n + "/pages/n.json")
@case
def ignored_inside(r, n): yield; W(n + "/.gitignore", "assets/\n!assets/k.png\n"); W(n + "/assets/k.png"); W(n + "/pages/n.json")
@case
def assume_unchanged(r, n): yield; sh(r, "git update-index --assume-unchanged '%s/pages/p1.json' '%s/pages/p2.json'" % ((os.path.relpath(n, r),) * 2)); W(n + "/pages/p1.json", "2\n"); os.unlink(n + "/pages/p2.json"); W(n + "/pages/n.json")
@case
def skip_worktree(r, n): yield; sh(r, "git update-index --skip-worktree '%s/pages/p1.json' '%s/pages/p2.json'" % ((os.path.relpath(n, r),) * 2)); W(n + "/pages/p1.json", "2\n"); os.unlink(n + "/pages/p2.json"); W(n + "/pages/n.json")
@case
def sparse(r, n): W(r + "/e/f"); yield; sh(r, "git sparse-checkout set --cone '%s'" % os.path.relpath(n, r)); W(n + "/pages/n.json"); W(n + "/pages/p1.json", "2\n")
@case
def sparse_out(r, n): W(r + "/e/f"); yield; sh(r, "git sparse-checkout set --cone e"); W(n + "/pages/n.json"); W(n + "/pages/p1.json", "2\n")
@case
def sparse_index_out(r, n): W(r + "/e/f"); yield; sh(r, "git sparse-checkout set --cone --sparse-index e"); W(n + "/pages/n.json")
@case
def autocrlf(r, n): yield; sh(r, "git config core.autocrlf true"); W(n + "/pages/p1.json", "a\r\nb\r\n"); W(n + "/pages/n.json", "a\r\nb\r\n"); W(n + "/assets/a.png", b"\0\r\n\1")
@case
def safecrlf(r, n): yield; sh(r, "git config core.autocrlf true; git config core.safecrlf true"); W(n + "/pages/n.json", "a\nb\r\n")
@case
def clean_filter(r, n): W(r + "/.gitattributes", "*.json filter=up\n"); sh(r, "git config filter.up.clean 'tr a-z A-Z'; git config filter.up.smudge cat"); yield; W(n + "/pages/n.json", "abc\n"); W(n + "/pages/p1.json", "xyz\n")
@case
def filter_required_fails(r, n): yield; W(r + "/.gitattributes", "*.json filter=bad\n"); sh(r, "git config filter.bad.clean false; git config filter.bad.required true"); W(n + "/pages/n.json", "abc\n")
@case
def modes(r, n): yield; os.chmod(n + "/pages/p1.json", 0o755); W(n + "/pages/n.json"); os.chmod(n + "/pages/n.json", 0o755)
@case
def filemode_false(r, n): yield; sh(r, "git config core.fileMode false"); os.chmod(n + "/pages/p1.json", 0o755); W(n + "/pages/n.json"); os.chmod(n + "/pages/n.json", 0o755)
@case
def symlinks_false(r, n): os.symlink("x", n + "/l"); yield; sh(r, "git config core.symlinks false"); os.unlink(n + "/l"); W(n + "/l", "x"); W(n + "/pages/n.json")
@case
def intent_to_add(r, n): yield; W(n + "/pages/n.json"); W(n + "/pages/m.json"); sh(r, "git add -N ."); os.unlink(n + "/pages/m.json")
@case
def unmerged(r, n):
    yield; sh(r, "git checkout -q -b s; echo s > '%s/pages/p1.json'; git rm -q '%s/pages/p2.json'; git commit -qam s; git checkout -q main; echo m > '%s/pages/p1.json'; echo m > '%s/pages/p2.json'; git commit -qam m; git merge s; true" % ((os.path.relpath(n, r),) * 4), ok=False); W(n + "/pages/n.json")
@case
def staged_other(r, n): yield; W(r + "/other", "2\n"); sh(r, "git add other"); W(n + "/pages/n.json"); sh(r, "git rm -q --cached '%s/pages/p1.json'" % os.path.relpath(n, r))
@case
def names(r, n):
    yield
    for x in (b"a\nb.json", b"-d", b"\xff\xfe.json", b":(top)", b"q\"'\\", b"[a]*", b" lead", b"trail ", b"tab\t", b"#x", "ü".encode(), b"~", b"x" * 250): open(os.path.join(os.fsencode(n), b"pages", x), "w").write("1")
@case
def split_index(r, n): sh(r, "git config core.splitIndex true; git update-index --split-index"); yield; W(n + "/pages/n.json"); W(n + "/pages/p1.json", "2\n")
@case
def fsmonitor_untracked(r, n): sh(r, "git config core.untrackedCache true; git config core.fsmonitor true; git update-index --untracked-cache; git status"); yield; W(n + "/pages/n.json"); W(n + "/pages/p1.json", "2\n"); os.unlink(n + "/pages/p2.json")
@case
def folder_gone(r, n): yield; shutil.rmtree(n)
@case
def unreadable(r, n): yield; W(n + "/pages/n.json"); os.chmod(n + "/pages/n.json", 0)
@case
def dotgit_names(r, n): yield; W(n + "/pages/.gitmodules"); W(n + "/git~1"); W(n + "/pages/n.json")
@case
def same_second_same_size(r, n): W(n + "/pages/p1.json", "3\n"); sh(r, "git add -A"); W(n + "/pages/p1.json", "4\n"); yield; W(n + "/pages/p1.json", "5\n")
def t_same(tmp):
    good = []
    for sub in ("nb", "Meine Notizen/ü [x]*/abcdefabcdef"):
        for name, f in CASES.items():
            t = os.path.join(tmp, "%s-%d" % (name, len(sub))); os.makedirs(t); sh(t, "git init -q -b main"); me(t); n = os.path.join(t, sub); W(n + "/pages/p1.json"); W(n + "/pages/p2.json"); W(n + "/x"); W(n + "/d/e"); W(t + "/other")
            try:
                gen = f(t, n); next(gen); sh(t, "git add -A 2>/dev/null; git commit -qm start"); [None for _ in gen]
            except AssertionError as e: print("   SETUP", name, str(e)[:200]); continue
            g = sync.Git(os.path.dirname(n) if os.path.isdir(os.path.dirname(n)) else t); A = g.aside; A._copy_index(); err = None
            shutil.copy2(t + "/.git/index", tmp + "/plain-index")
            try: A._add([sub])
            except aside.CannotMerge as e: err = str(e)
            mine = ls(t, A.index); p = subprocess.run(["git", "--literal-pathspecs", "add", "-A", "--", sub], cwd=t, capture_output=True, text=True, errors="replace", env=dict(os.environ, GIT_INDEX_FILE=tmp + "/plain-index")); want = ls(t, tmp + "/plain-index")
            if err or mine != want or p.returncode: print("  ", repr(sub[:5]), name, "| Notes:", err, "| git add:", p.returncode, p.stderr.strip().replace("\n", " / ")[:130], "| only Notes", sorted(mine - want)[:3], "| only git", sorted(want - mine)[:3], flush=True)
            else: good.append(name)
    print("   the same as git:", len(good), "of", 2 * len(CASES)); print("   ", sorted(set(CASES) - set(good)))
main(globals()) if __name__ == "__main__" else None
