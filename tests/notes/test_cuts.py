"""Notes is ended while it saves and while git works for it: at every single step (cut.c counts what is written, renamed and
deleted by Notes, git and the merge driver, and ends them all at the n-th), and as an empty battery does it, which also leaves
files empty or cut short that nobody waited for. The next start goes on by itself: nothing of either computer is lost, the
person's own files in the repository are right, and everything is sent.

KITE_CUTS=all takes every step (half an hour), a number so many of each case; without it some. KITE_STEP: only that one,
and KITE_KEEP a folder for what a failure leaves."""
import os
import random
import shutil
import signal
import struct
import subprocess
import sys
import time

from kitenotes import model, sync
from test_saving import stroke
from test_sync import git, me, two_computers

HERE = os.path.dirname(os.path.abspath(__file__))
NOTES = os.path.dirname(os.path.dirname(os.path.abspath(model.__file__)))
HOW_MANY = os.environ.get("KITE_CUTS", "6")
PASSWORDS = "first words", "second words", "third words"


def library(tmp):
    lib = os.path.join(tmp, "cut.so")
    try:
        subprocess.run(["gcc", "-shared", "-fPIC", "-O1", "-o", lib, os.path.join(HERE, "cut.c"), "-ldl"], check=True,
                       capture_output=True)
    except (OSError, subprocess.CalledProcessError):
        print("not tried: no C compiler with libc's headers (tests/local/run.sh has one)")
        return None
    return lib


def cut_at(lib, tmp, step, code, *args):
    """CODE runs with ARGS until the STEP-th change of a file; (steps done, was it ended). STEP 0: to its end."""
    counter = os.path.join(tmp, "count")
    with open(counter, "wb") as f:
        f.write(struct.pack("ii", 0, step))
    open(counter + ".log", "wb").close()
    env = dict(os.environ, CUT_FILE=counter, CUT_LOG=counter + ".log", LD_PRELOAD=lib, PYTHONDONTWRITEBYTECODE="1")
    done = subprocess.run([sys.executable, "-c", "import os, sys\nos.environ['CUT_TOP'] = str(os.getpid())\nsys.path[:0] = [%r, %r]\n%s"
                           % (NOTES, HERE, code), *args], env=env, capture_output=True, text=True, start_new_session=True)
    if done.returncode not in (0, -signal.SIGKILL):
        raise AssertionError(done.stderr)
    with open(counter, "rb") as f:
        return struct.unpack("ii", f.read())[0], done.returncode != 0


def steps(total, rnd):
    if os.environ.get("KITE_STEP"):
        return [int(os.environ["KITE_STEP"])]
    if HOW_MANY == "all":
        return range(1, total + 1)
    return sorted(rnd.sample(range(1, total + 1), min(int(HOW_MANY), total)))


# ------------------------------------------------------------------- git --
SYNC = """
from kitenotes import sync
git = sync.Git(sys.argv[1])
lock = sync.RepoLock(git)
lock.acquire()
for done in (git.commit([sys.argv[2]], "x"), git.pull(), git.push()):
    if not done["ok"] and "both" not in done["error"]:
        raise SystemExit(done["error"])
"""


def write(folder, name, words):
    path = os.path.join(folder, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="ascii") as f:
        f.write(words)


def read(folder, name):
    with open(os.path.join(folder, name), encoding="ascii") as f:
        return f.read()


class Case:
    """Two computers with something new on both, a's not in git yet; `a`, `b` and the server lie beside each other in `at`."""
    ours, theirs = {"old", "mine"}, {"theirs"}

    def __init__(self, at):
        os.makedirs(at)
        _bare, a, b, self.id = two_computers(at)
        for folder in (a, b):                       # (the three are copied for each cut)
            git(folder, "remote", "set-url", "origin", "../hub.git")
        self.at, self.pages = at, []
        nb = model.open_notebook(os.path.join(a, self.id))
        self.pid = nb.page_ids[0]
        nb.page(self.pid)["items"] = [stroke("old")]
        nb.save_page(self.pid)
        self.second = nb.add_page(items=[stroke("second")])
        write(a, "own/list.txt", "".join("line %d\n" % n for n in range(30)))
        ga, gb = sync.Git(a), sync.Git(b)
        assert ga.commit([a], "start")["ok"] and ga.push()["ok"] and gb.pull()["ok"]
        self.before(model.open_notebook(os.path.join(a, self.id)), model.open_notebook(os.path.join(b, self.id)), a, b)
        assert gb.commit([b], "b")["ok"] and gb.push()["pushed"], gb.error

    def before(self, ours, theirs, a, b):
        theirs.page(self.pid)["items"].append(stroke("theirs"))
        theirs.save_page(self.pid)
        picture = theirs.add_asset(b"a picture" * 5000, "png")
        self.new = theirs.add_page(items=[stroke("on the new page"), {"id": "pic", "type": "image", "asset": picture,
                                                                      "x": 0, "y": 0, "w": 9, "h": 9, "t": 1}])
        write(b, "own/list.txt", read(b, "own/list.txt").replace("line 2\n", "line 2 there\n"))
        write(b, "own/new.txt", "new there\n" * 3000)
        os.unlink(os.path.join(b, "own/gone.txt")) if os.path.exists(os.path.join(b, "own/gone.txt")) else None
        write(a, "own/list.txt", read(a, "own/list.txt").replace("line 27\n", "line 27 here\n"))
        git(a, "commit", "-q", "-a", "-m", "own")
        ours.page(self.pid)["items"].append(stroke("mine"))
        ours.save_page(self.pid)
        ours.save_notebook()

    def after(self, folder):
        """What must be there in the end, on each computer."""
        nb = model.open_notebook(os.path.join(folder, self.id))
        assert nb.page_ids == [self.pid, self.second, self.new], nb.page_ids
        there = {i["id"] for i in nb.page(self.pid)["items"]}
        assert self.ours | self.theirs <= there, (folder[-1], there)
        assert [i["id"] for i in nb.page(self.second)["items"]] == ["second"]
        assert [i["id"] for i in nb.page(self.new)["items"]] == ["on the new page", "pic"], nb.damaged
        assert nb.asset_bytes(nb.page(self.new)["items"][1]["asset"]) == b"a picture" * 5000
        assert read(folder, "own/new.txt") == "new there\n" * 3000
        own = read(folder, "own/list.txt")
        assert "line 2 there\n" in own and "line 27 here\n" in own and len(own.splitlines()) == 30


class Deleted(Case):
    """A page deleted here that was written on there, and a notebook the other way round."""

    def before(self, ours, theirs, a, b):
        extra = model.create(a, "Second")
        extra.page(extra.page_ids[0])["items"] = [stroke("kept")]
        extra.save_page(extra.page_ids[0])
        self.extra, self.last = extra.id, extra.add_page(items=[stroke("last")])
        ga, gb = sync.Git(a), sync.Git(b)
        assert ga.commit([a], "second")["ok"] and ga.push()["pushed"] and gb.pull()["ok"]
        theirs.reload()
        theirs.page(self.second)["items"].append(stroke("theirs"))
        theirs.save_page(self.second)
        theirs.save_notebook()
        shutil.rmtree(os.path.join(b, extra.id))
        ours.delete_page(self.second)
        extra.page(self.last)["items"].append(stroke("mine"))
        extra.save_page(self.last)
        extra.save_notebook()
        assert ga.commit([extra.path], "x")["ok"]

    def after(self, folder):
        nb = model.open_notebook(os.path.join(folder, self.id))
        assert nb.page_ids == [self.pid, self.second], nb.page_ids
        assert [i["id"] for i in nb.page(self.second)["items"]] == ["second", "theirs"]
        extra = model.open_notebook(os.path.join(folder, self.extra))
        assert [[i["id"] for i in extra.page(p)["items"]] for p in extra.page_ids] == [["kept"], ["last", "mine"]]


class Conflict(Case):
    """The person's own file differs: git cannot merge, and Notes must take back what it began each time."""

    def before(self, ours, theirs, a, b):
        super().before(ours, theirs, a, b)
        write(b, "own/list.txt", "theirs\n")
        write(a, "own/list.txt", "ours\n")
        git(a, "commit", "-q", "-a", "-m", "own again")

    def after(self, folder):
        assert read(folder, "own/list.txt") == "theirs\n"
        write(folder, "own/list.txt", "line 2 there\nline 27 here\n" + "x\n" * 28)
        super().after(folder)
        write(folder, "own/list.txt", "theirs\n")


def state(folder):
    out = {}
    for top, dirs, files in os.walk(folder):
        if top == folder:
            dirs.remove(".git")
        for name in files:
            path = os.path.join(top, name)
            with open(path, "rb") as f:
                out[path] = f.read()
    return out


def empty_battery(tmp, folder, before, rnd):
    """What nobody waited for the disk to have: files of git's merge, and git's own notes about it."""
    with open(os.path.join(tmp, "count.log"), "rb") as f:
        there = {n for n, in struct.iter_unpack("L", f.read())}
    late = [p for p, data in state(folder).items() if before.get(p) != data]
    late += [os.path.join(folder, ".git", n) for n in ("MERGE_HEAD", "MERGE_MSG", "MERGE_MODE", "ORIG_HEAD", "AUTO_MERGE")]
    for path in late:
        if os.path.exists(path) and os.stat(path).st_ino not in there:
            how, size = rnd.random(), os.path.getsize(path)
            if how < .6:
                os.truncate(path, 0 if how < .4 else size // 2)
                if how > .5 and size:
                    os.truncate(path, size)         # (as long as it was, the rest zeros)


def exchange(*sides):
    for _round in range(3):
        for each, folder in sides:
            for done in (each.commit([folder], "z"), each.pull(), each.push()):
                assert done["ok"], done["error"]


def cut_and_go_on(tmp, make, battery):
    lib = library(tmp)
    if lib is None:
        return
    rnd = random.Random(int(os.environ.get("KITE_SEED", "3")))
    case = make(os.path.join(tmp, "case"))
    at = os.path.join(tmp, "now")

    def fresh():
        shutil.rmtree(at, ignore_errors=True)
        shutil.copytree(case.at, at, symlinks=True)
        return os.path.join(at, "a"), os.path.join(at, "b")
    a, _b = fresh()
    total, _ended = cut_at(lib, tmp, 0, SYNC, a, os.path.join(a, case.id))
    assert total > 100, total
    faults, tried = [], steps(total, rnd)
    for step in tried:
        a, b = fresh()
        before = state(a)
        _n, _ended = cut_at(lib, tmp, step, SYNC, a, os.path.join(a, case.id))
        if battery:
            empty_battery(tmp, a, before, rnd)
        for top, _dirs, files in os.walk(os.path.join(at, "hub.git")):      # (the server is another computer: it goes on)
            for name in files:
                if name.endswith(".lock"):
                    os.unlink(os.path.join(top, name))
        left = os.listdir(os.path.join(a, ".git"))
        why = "%s, step %d of %d%s: " % (make.__name__, step, total, ", empty battery" if battery else "")
        try:
            ga, gb = sync.Git(a), sync.Git(b)
            case.ours = {"old", "mine"}
            if rnd.random() < .7:                   # Notes is opened (Syncer does this first) and written in, before it syncs
                assert ga.cut.finish(sync.START_WAIT) is None
                nb = model.open_notebook(os.path.join(a, case.id))
                nb.page(case.pid)["items"].append(stroke("after"))
                nb.save_page(case.pid)
                nb.save_notebook()
                case.ours.add("after")
            if make is Conflict:
                for _again in range(2):
                    assert ga.commit([os.path.join(a, case.id)], "y")["ok"], ga.error
                    found = ga.pull()
                    assert "own/list.txt" in (found["error"] or "") and not ga.busy(), found
                    assert read(a, "own/list.txt") == "ours\n" and not os.path.exists(os.path.join(a, "own/new.txt"))
                write(a, "own/list.txt", "theirs\n")
            exchange((ga, a), (gb, b))
            for folder in (a, b):
                case.after(folder)
                rest = [n for n in git(folder, "status", "--porcelain").splitlines() if "/.kite-notes-" not in n]
                assert not rest, rest           # (Notebook.sweep takes those a day later)
                assert not [n for n in os.listdir(folder) if n.startswith((".merge_file", ".kite-notes"))]
            assert git(a, "rev-parse", "HEAD") == git(b, "rev-parse", "HEAD")
            assert sync.WORK not in os.listdir(os.path.join(a, ".git"))
            git(a, "fsck", "--no-dangling")
        except Exception as e:
            keep = os.environ.get("KITE_KEEP")
            if keep:
                shutil.rmtree(keep, ignore_errors=True)
                shutil.copytree(at, keep, symlinks=True)
            faults.append(why + repr(e) + " (left in .git: %s)" % [n for n in left if ".lock" in n or "MERGE" in n or n == sync.WORK])
    assert not faults, "%d of %d:\n%s" % (len(faults), len(tried), "\n".join(faults[:20]))
    print("%s: ended at %d of %d steps" % (make.__name__, len(tried), total))


def test_ended_at_each_step_of_git(tmp):
    cut_and_go_on(tmp, Case, False)


def test_ended_at_each_step_with_deletions(tmp):
    cut_and_go_on(tmp, Deleted, False)


def test_ended_at_each_step_of_a_merge_that_cannot_be(tmp):
    cut_and_go_on(tmp, Conflict, False)


def test_an_empty_battery_at_each_step(tmp):
    cut_and_go_on(tmp, Case, True)


def test_an_empty_battery_with_deletions(tmp):
    cut_and_go_on(tmp, Deleted, True)


# ----------------------------------------------------------------- saving --
SAVE = """
from kitenotes import model
from test_saving import stroke
nb = model.open_notebook(sys.argv[1])
what = sys.argv[2]
if what in ("change", "decrypt"):
    nb.unlock("first words")
pid = nb.page_ids[0]
if what == "save":
    nb.page(pid)["items"].append(stroke("two"))
    nb.save_page(pid)
    nb.save_notebook()
elif what == "encrypt":
    nb.encrypt("first words")
elif what == "change":
    nb.change_password("second words")
elif what == "decrypt":
    nb.decrypt()
elif what == "add":
    nb.add_page(items=[stroke("new")])
elif what == "duplicate":
    nb.duplicate_page(pid)
elif what == "move":
    nb.move_page(pid, 1)
elif what == "delete":
    nb.delete_page(nb.page_ids[1])
"""


def test_ended_at_each_step_of_a_save(tmp):
    lib = library(tmp)
    if lib is None:
        return
    for what in ("save", "encrypt", "change", "decrypt", "add", "duplicate", "move", "delete"):
        at = os.path.join(tmp, what)
        nb = model.create(at, "Test")
        pid = nb.page_ids[0]
        nb.page(pid)["items"] = [stroke("one"), {"id": "pic", "type": "image", "asset": nb.add_asset(b"a picture", "png"),
                                                 "x": 0, "y": 0, "w": 9, "h": 9, "t": 1}]
        nb.save_page(pid)
        second = nb.add_page(items=[stroke("second")])
        if what in ("change", "decrypt"):
            nb.encrypt("first words")
        kept, step, ended = at + ".kept", 0, True
        shutil.copytree(at, kept)
        while ended:
            step += 1
            assert step < 200
            shutil.rmtree(at)
            shutil.copytree(kept, at)
            _n, ended = cut_at(lib, tmp, step, SAVE, nb.path, what)
            again, why = model.open_notebook(nb.path), (what, step)
            if again.encrypted:
                for words in PASSWORDS:
                    try:
                        again.unlock(words)
                        break
                    except ValueError:              # crypt.WrongPassword
                        continue
                assert again.codec is not None, (why, "no password opens it")
            items = again.page(pid)["items"]
            assert [i["id"] for i in items][:2] == ["one", "pic"] and not any("enc" in i for i in items), (why, items)
            assert again.asset_bytes(items[1]["asset"]) == b"a picture", why
            assert again.title == "Test" and pid in again.page_ids, why
            ids = [[i["id"] for i in again.page(p)["items"]] for p in again.page_ids if p != pid]
            assert not again.damaged and [] not in ids, (why, ids)
            if what == "delete":
                assert second in again.page_ids or not ended or step > 1, why
            else:
                assert ["second"] in ids, (why, ids)
        assert step > 4, (what, step)


def test_the_window_opens_after_a_cut(tmp):
    """A page that git had just taken away to write it anew: the window began an empty one in its place."""
    _bare, a, b, nb_id = two_computers(tmp)
    nb = model.open_notebook(os.path.join(a, nb_id))
    pid = nb.page_ids[0]
    nb.page(pid)["items"].append(stroke("old"))
    nb.save_page(pid)
    ga, gb = sync.Git(a), sync.Git(b)
    exchange((ga, a), (gb, b))
    theirs = model.open_notebook(os.path.join(b, nb_id))
    theirs.page(pid)["items"].append(stroke("theirs"))
    theirs.save_page(pid)
    exchange((gb, b))
    ga._git(["fetch", "-q"])
    write(a, ".git/" + sync.WORK, ga._out(["rev-parse", "origin/main"]) + "\n")
    os.unlink(nb.page_path(pid))
    syncer = sync.Syncer(a, lambda _status: None)
    try:
        assert [i["id"] for i in model.open_notebook(nb.path).page(pid)["items"]] == ["old"]
    finally:
        syncer._closed = True
        syncer.close()
        syncer.detached.wait()


def test_a_merge_that_outlives_notes_keeps_its_turn(tmp):
    """The window is killed and opened again while git still writes the files."""
    _bare, a, _b, _nb_id = two_computers(tmp)
    ga, other, there = sync.Git(a), sync.Git(a), os.path.join(tmp, "there")
    git(a, "config", "alias.slow", "!touch %s; sleep 1" % there)
    code = "import sys\nsys.path[:0] = [%r]\nfrom kitenotes import sync\ng = sync.Git(sys.argv[1])\nwith g.files:\n    g._git(['slow'])\n" % NOTES
    it = subprocess.Popen([sys.executable, "-B", "-c", code, a])
    while not os.path.exists(there):
        time.sleep(.02)
    it.kill()
    it.wait()
    assert not other.files.take(wait=False)
    with ga.files:
        assert not subprocess.run(["pgrep", "-f", there], capture_output=True).stdout
    assert ga._git(["fetch", "-q"])[0] == 0 and ga.files.held() == ()


# ------------------------------------------------- what is not to be touched --
def test_somebody_elses_lock_and_merge_stay(tmp):
    _bare, a, _b, nb_id = two_computers(tmp)
    ga, lock, head = sync.Git(a), os.path.join(a, ".git", "index.lock"), os.path.join(a, ".git", "MERGE_HEAD")
    nb = model.open_notebook(os.path.join(a, nb_id))
    nb.add_page()
    open(lock, "w").close()
    assert "another git program" in ga.commit([a], "x")["error"] and os.path.exists(lock)
    write(a, ".git/MERGE_HEAD", "0" * 40 + "\n")
    write(a, ".git/" + sync.WORK, ga.head())
    assert not ga.pull()["ok"] and os.path.exists(head), "a merge of somebody else's was touched"


def test_a_git_that_lives_keeps_its_lock(tmp):
    """Notes was cut off, and somebody works with git in a terminal: Notes waits, and still knows afterwards what it had begun."""
    _bare, a, _b, nb_id = two_computers(tmp)
    ga, lock, work = sync.Git(a), os.path.join(a, ".git", "index.lock"), os.path.join(a, ".git", sync.WORK)
    nb = model.open_notebook(os.path.join(a, nb_id))
    nb.add_page()
    write(a, ".git/" + sync.WORK, "")
    was, sync.LOCK_WAIT = sync.LOCK_WAIT, 0
    tree = os.path.join(tmp, "tree")
    git(a, "worktree", "add", "-q", tree)
    editor = "sh -c 'touch %s; sleep 30' " % os.path.join(tmp, "there")
    holder = "import sys, time; f = open(sys.argv[1], 'w'); print('there', flush=True); time.sleep(30)"
    try:
        for words, cwd in ((["git", "commit", "--allow-empty"], a), (["git", "commit", "--allow-empty"], tree), (None, tmp)):
            open(lock, "w").close()
            if words:                               # git itself, here or in another worktree of the repository
                it = subprocess.Popen(words, cwd=cwd, env=dict(os.environ, GIT_EDITOR=editor), stdin=subprocess.DEVNULL,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True) if cwd != a else \
                    subprocess.Popen(["git", "cat-file", "--batch"], cwd=a, stdin=subprocess.PIPE, stdout=subprocess.PIPE, start_new_session=True)
                end = time.monotonic() + 10
                while cwd != a and not os.path.exists(os.path.join(tmp, "there")) and time.monotonic() < end:
                    time.sleep(.05)
            else:                                   # a program that is not called git (an editor with a git of its own)
                it = subprocess.Popen([sys.executable, "-c", holder, lock], stdout=subprocess.PIPE, start_new_session=True)
                it.stdout.readline()
            found = ga.commit([nb.path], "x")
            os.killpg(it.pid, signal.SIGKILL)
            it.communicate()
            assert not found["ok"] and "another git program" in found["error"] and os.path.exists(lock) and os.path.exists(work), found
    finally:
        sync.LOCK_WAIT = was
    assert ga.commit([nb.path], "x")["committed"] and not os.path.exists(lock) and not os.path.exists(work), ga.error


def test_locks_that_an_older_notes_left_behind_go_after_a_restart(tmp):
    """It said nothing of what it did: only what is older than this start of the computer is certainly nobody's."""
    _bare, a, _b, nb_id = two_computers(tmp)
    nb = model.open_notebook(os.path.join(a, nb_id))
    nb.add_page()
    locks = [os.path.join(a, ".git", n) for n in ("index.lock", "refs/heads/main.lock")]
    for lock in locks:
        open(lock, "w").close()
    assert not sync.Git(a).commit([nb.path], "x")["ok"] and all(map(os.path.exists, locks))
    for lock in locks:
        os.utime(lock, (1000, 1000))
    was, sync._on_a_local_disk = sync._on_a_local_disk, lambda _path: False
    try:
        assert not sync.Git(a).commit([nb.path], "x")["ok"] and all(map(os.path.exists, locks)), "another computer may work there"
    finally:
        sync._on_a_local_disk = was
    was, sync.LOCAL_DISKS = sync.LOCAL_DISKS, sync.LOCAL_DISKS + ("tmpfs",)
    try:
        assert sync.Git(a).commit([nb.path], "x")["committed"] and not any(map(os.path.exists, locks))
    finally:
        sync.LOCAL_DISKS = was


def test_what_was_never_committed_is_sent_at_the_next_start(tmp):
    """Ended between the save and the commit: a page, a new notebook, a deleted one. Other programs' files stay the person's."""
    _bare, a, b, nb_id = two_computers(tmp)
    ga, gb = sync.Git(a), sync.Git(b)
    gone = model.create(a, "Gone")
    write(a, "site/pages/index.json", "{}\n")
    ga.commit([a], "more")
    nb = model.open_notebook(os.path.join(a, nb_id))
    nb.page(nb.page_ids[0])["items"].append(stroke("one"))
    nb.save_page(nb.page_ids[0])
    new = model.create(a, "New")
    shutil.rmtree(gone.path)
    write(a, "site/pages/index.json", '{"mine": 1}\n')
    write(a, "site/pages/other.json", "{}\n")
    assert ga.pull()["ok"] and ga.push()["pushed"] and gb.pull()["ok"], ga.error
    assert {n.id for n in model.list_notebooks(b)} == {nb_id, new.id}
    assert [i["id"] for i in model.open_notebook(os.path.join(b, nb_id)).page(nb.page_ids[0])["items"]] == ["one"]
    assert read(b, "site/pages/index.json") == "{}\n" and not os.path.exists(os.path.join(b, "site/pages/other.json"))
    assert " M site/pages/index.json" in git(a, "status", "--porcelain")


def test_the_first_pull_into_an_empty_folder_is_cut(tmp):
    lib = library(tmp)
    if lib is None:
        return
    bare, a, _b, nb_id = two_computers(tmp)
    write(a, "own.txt", "own\n" * 3000)
    ga = sync.Git(a)
    assert ga.commit([a], "own")["ok"] and ga.push()["pushed"]
    rnd, at, total = random.Random(5), os.path.join(tmp, "new"), 200
    for step in [0] + list(range(1, 400)):
        if step and (step > total or HOW_MANY != "all" and rnd.random() * total > int(HOW_MANY)):
            continue
        shutil.rmtree(at, ignore_errors=True)
        git(tmp, "init", "-q", "-b", "main", at)
        me(at)
        git(at, "remote", "add", "origin", bare)
        n, _ended = cut_at(lib, tmp, step, SYNC, at, os.path.join(at, nb_id))
        total = n if not step else total
        before = {}
        if step % 2:
            empty_battery(tmp, at, before, rnd)
        g = sync.Git(at)
        for _round in range(2):
            for done in (g.pull(), g.push()):
                assert done["ok"], (step, done["error"])
        assert read(at, "own.txt") == "own\n" * 3000 and len(model.open_notebook(os.path.join(at, nb_id)).page_ids) == 1, step
        assert git(at, "status", "--porcelain") == "", (step, git(at, "status", "--porcelain"))


# ------------------------------------------------- a full disk, no server --
FULL = """
import shutil
from kitenotes import model, sync
from test_saving import stroke
from test_sync import two_computers
os.makedirs("/mnt/x")
_bare, a, b, nb_id = two_computers("/mnt/x")
ours, theirs = (model.open_notebook(os.path.join(f, nb_id)) for f in (a, b))
ga, gb, pid = sync.Git(a), sync.Git(b), ours.page_ids[0]
pages = [theirs.add_page(items=[stroke("there %d.%d" % (n, m)) for m in range(60)]) for n in range(20)]
with open(b + "/own.bin", "wb") as f:
    f.write(os.urandom(300000))
theirs.page(pid)["items"].append(stroke("theirs"))
theirs.save_page(pid)
gb.commit([b], "b")
assert gb.push()["pushed"], gb.error
ours.page(pid)["items"].append(stroke("mine"))
ours.save_page(pid)
ours.save_notebook()
free = lambda: os.statvfs("/mnt").f_bavail * os.statvfs("/mnt").f_frsize
wrong = []
for room in range(0, 1400000, 40000):       # so much is free when Notes begins to sync
    with open("/mnt/filler", "wb") as f:
        while free() > room:
            try:
                f.write(b"x" * 4096)
                f.flush()
            except OSError:
                break
    for _again in range(2):
        done = ga.commit([ours.path], "x"), ga.pull()
    if not done[1]["ok"]:
        wrong.append(done[1]["error"])
    os.unlink("/mnt/filler")
    nb = model.open_notebook(ours.path)
    assert "mine" in [i["id"] for i in nb.page(pid)["items"]], room
    assert ga.commit([ours.path], "x")["ok"] and not ga.busy(), (room, ga.error)
    if done[1]["ok"] and done[1]["changed"] or "theirs" in [i["id"] for i in nb.page(pid)["items"]]:
        break
assert wrong and all("disk is full" in w or "the disk full" in w for w in wrong), wrong
for each in (ga, gb):
    assert each.pull()["ok"] and each.push()["ok"], each.error
assert ga.pull()["ok"]
for folder in (a, b):
    nb = model.open_notebook(os.path.join(folder, nb_id))
    assert nb.page_ids == [pid] + pages and [i["id"] for i in nb.page(pid)["items"]] == ["mine", "theirs"]
    assert [len(nb.page(p)["items"]) for p in pages] == [60] * 20 and not nb.damaged
assert open(a + "/own.bin", "rb").read() == open(b + "/own.bin", "rb").read()
import subprocess
assert subprocess.run(["git", "status", "--porcelain"], cwd=a, capture_output=True).stdout == b""
print(room, sorted(set(wrong)))
"""


def test_a_disk_that_is_full_in_the_middle_of_a_merge(tmp):
    """A small disk of its own (a user namespace may have one), with a little more room each time until the merge fits."""
    code = "import os, sys\nsys.path[:0] = [%r, %r]\n%s" % (NOTES, HERE, FULL)
    it = subprocess.run(["unshare", "-rm", "sh", "-c", "mount -t tmpfs -o size=24m kite /mnt && echo mounted >&2 && exec \"$@\"", "_",
                         sys.executable, "-B", "-c", code], capture_output=True, text=True)
    if "mounted" not in it.stderr:
        print("not tried: no disk of its own here")
        return
    assert it.returncode == 0, it.stderr[-3000:]
    if os.environ.get("KITE_CUTS"):
        print(it.stdout)


def test_no_server_and_no_git(tmp):
    """What was written is in git on this computer when the server is away; without git the notes are files, and are saved."""
    _bare, a, _b, nb_id = two_computers(tmp)
    ga = sync.Git(a)
    git(a, "remote", "set-url", "origin", os.path.join(tmp, "away.git"))
    nb = model.open_notebook(os.path.join(a, nb_id))
    nb.add_page()
    assert ga.pull()["error"].startswith("Couldn't reach the server") and git(a, "status", "--porcelain") == ""
    assert sync.WORK not in os.listdir(os.path.join(a, ".git")) and ga.files.take(wait=False)
    ga.files.leave()
    was, os.environ["PATH"] = os.environ["PATH"], "/nowhere"
    try:
        alone = sync.Git(a)
        assert alone.pull()["ok"] and alone.commit([nb.path], "x")["ok"] and alone.status()["state"] == "local"
        with alone.files:
            nb.add_page()
        ga.env["PATH"] = "/nowhere"         # it is taken away while Notes is open
        assert "git is not installed" in ga.commit([nb.path], "x")["error"]
    finally:
        os.environ["PATH"] = was
        ga.env["PATH"] = was
    assert ga.commit([nb.path], "x")["committed"], ga.error


def test_a_new_password_on_both_computers(tmp):
    """Each knows only its own: nothing is merged, both go on, and it says what to do; done, everything of both is there."""
    _bare, a, b, nb_id = two_computers(tmp)
    ga, gb = sync.Git(a), sync.Git(b)
    ours, theirs = (model.open_notebook(os.path.join(f, nb_id)) for f in (a, b))
    pid = ours.page_ids[0]
    for nb, words in ((ours, "mine"), (theirs, "theirs")):
        nb.page(pid)["items"].append(stroke(words))
        nb.save_page(pid)
        nb.encrypt(words)
    assert ga.commit([a], "a")["ok"] and gb.commit([b], "b")["ok"] and gb.push()["pushed"]
    for _again in range(2):
        found = ga.pull()
        assert not found["ok"] and "“Shared” was given a new password on two computers" in found["error"], found
        assert git(a, "status", "--porcelain") == "" and not ga.busy()
    ours = model.open_notebook(ours.path)
    ours.unlock("mine")
    ours.page(pid)["items"].append(stroke("later"))
    ours.save_page(pid)
    ours.save_notebook()
    assert ga.commit([a], "a")["committed"]
    ours.decrypt()
    exchange((ga, a), (gb, b))
    for folder in (a, b):
        nb = model.open_notebook(os.path.join(folder, nb_id))
        nb.unlock("theirs")
        assert sorted(i["id"] for i in nb.page(pid)["items"]) == ["later", "mine", "theirs"], folder[-1]


def test_a_password_taken_off_while_the_other_computer_writes(tmp):
    """What it sealed meanwhile would be left without the password that opens it."""
    _bare, a, b, nb_id = two_computers(tmp)
    ga, gb = sync.Git(a), sync.Git(b)
    ours = model.open_notebook(os.path.join(a, nb_id))
    pid = ours.page_ids[0]
    ours.encrypt("words")
    exchange((ga, a), (gb, b))
    theirs = model.open_notebook(os.path.join(b, nb_id))
    theirs.unlock("words")
    theirs.page(pid)["items"].append(stroke("theirs"))
    theirs.save_page(pid)
    theirs.save_notebook()
    ours.page(pid)["items"].append(stroke("mine"))
    ours.save_page(pid)
    ours.decrypt()
    exchange((ga, a), (gb, b))
    for folder in (a, b):
        nb = model.open_notebook(os.path.join(folder, nb_id))
        nb.unlock("words")
        assert sorted(i["id"] for i in nb.page(pid)["items"]) == ["mine", "theirs"] and nb.title == "Shared"


def test_the_persons_own_changes_are_not_taken_for_half_a_file(tmp):
    """Notes was cut off just after a merge had come to its end: a file that somebody has made shorter meanwhile is not mended."""
    _bare, a, b, nb_id = two_computers(tmp)
    ga, gb = sync.Git(a), sync.Git(b)
    write(a, "own.txt", "one\ntwo\n")
    write(b, "theirs.txt", "three\nfour\n")
    exchange((gb, b), (ga, a))
    model.open_notebook(os.path.join(b, nb_id)).add_page()
    exchange((gb, b))
    old = ga.head()
    ga._git(["pull", "-q", "--ff-only"])
    for name, words in (("own.txt", "one\n"), ("theirs.txt", "three\n")):
        write(a, name, words)
    page, = [p for p in ga._changed(old, "HEAD") if "/pages/" in p]
    os.truncate(page, 20)
    write(a, ".git/" + sync.WORK, "%s %s\n" % (ga.head(), old))
    assert ga.cut.finish() is None and not ga.cut.there()
    assert read(a, "own.txt") == "one\n" and read(a, "theirs.txt") == "three\n"
    assert model.read_json(page)["items"] == []
