"""Merging beside the work tree (kitenotes.aside): what `git merge` did to the person's files, to pages that look alike, and with
two passwords. The findings of the audit of 28 December 2026 (docs/lessons/audit-26-notes.md), by their letters."""
import json
import os
import random
import shutil
import subprocess
import sys
import time

from kitenotes import aside, crypt, model, sync
from test_cuts import SYNC, cut_at, exchange, library, read, steps, write
from test_saving import Window, answering, stroke, told
from test_sync import git, two_computers


def text(name, words, t=None):
    return {"id": name, "type": "text", "x": 0, "y": 1000, "w": 5000, "text": words, "size": 120, "bold": False,
            "colour": "#000000", "t": t or model.now_ms()}


def picture(nb, name="pic", data=b"a picture" * 99):
    return {"id": name, "type": "image", "asset": nb.add_asset(data, "png"), "x": 0, "y": 0, "w": 9, "h": 9, "t": model.now_ms()}


class Computer:
    def __init__(self, folder, nb_id):
        self.folder, self.path, self.git = folder, os.path.join(folder, nb_id), sync.Git(folder)

    def nb(self, *passwords):
        nb = model.open_notebook(self.path)
        for words in passwords if nb.encrypted else ():
            try:
                nb.unlock(words)
                break
            except ValueError:              # crypt.WrongPassword
                continue
        assert not nb.locked, "no password opens it"
        return nb

    def add(self, nb, pid, *items):
        nb.page(pid)["items"] = nb.page(pid)["items"] + list(items)
        nb.save_page(pid)
        nb.save_notebook()

    def go(self):
        """Commit, pull, push; what went wrong."""
        return [r["error"] for r in (self.git.commit([self.path], "x"), self.git.pull(), self.git.push()) if not r["ok"]]

    def words(self, *passwords):
        """The texts of the notebook, "?" for what does not open."""
        nb = self.nb(*passwords)
        assert not nb.damaged and len(set(nb.page_ids)) == len(nb.page_ids)
        assert all(os.path.exists(nb.page_path(p)) for p in nb.page_ids), "a page in the list has no file"
        return sorted("?" if "enc" in i else i.get("text") or i["id"] for p in nb.page_ids for i in nb.page(p)["items"])


def pair(tmp, name=""):
    at = os.path.join(tmp, name or "pair")
    os.makedirs(at)
    _bare, a, b, nb_id = two_computers(at)
    return Computer(a, nb_id), Computer(b, nb_id)


def sync_all(*computers):
    for _round in range(3):
        for c in computers:
            c.git.commit([c.path], "x")
            for done in (c.git.pull(), c.git.push()):
                assert done["ok"], done["error"]
    assert len({git(c.folder, "rev-parse", "HEAD") for c in computers}) == 1


# ------------------------------------------------------------------- C --
def test_c_a_deleted_page_and_a_new_one_are_no_renamed_page(tmp):
    """Two pages with little on them look alike. Both delete the same one and each adds another: the sync stopped for good."""
    a, b = pair(tmp, "both")
    second = a.nb().add_page()
    sync_all(a, b)
    new = []
    for c in (a, b):
        nb = c.nb()
        nb.delete_page(second)
        new.append(nb.add_page())
    sync_all(a, b)
    for c in (a, b):
        assert c.nb().page_ids[0] != second and set(c.nb().page_ids[1:]) == set(new) and c.words() == []

    a, b = pair(tmp, "written on")              # deleted here, another added; there somebody writes on the deleted one
    second = a.nb().add_page()
    sync_all(a, b)
    nb = a.nb()
    nb.delete_page(second)
    new = nb.add_page()
    assert a.go() == []
    b.add(b.nb(), second, text("t", "written there"))
    sync_all(a, b)
    for c in (a, b):
        nb = c.nb()
        assert [i["text"] for i in nb.page(second)["items"]] == ["written there"] and nb.page(new)["items"] == []
        assert set(nb.page_ids[1:]) == {second, new}


def test_c_pages_do_not_go_from_one_notebook_to_another(tmp):
    a, b = pair(tmp)
    old = model.create(a.folder, "Old", password="words one")
    a.git.commit([a.folder], "x")
    sync_all(a, b)
    there = model.open_notebook(os.path.join(b.folder, old.id))
    there.unlock("words one")
    page = there.add_page(items=[text("t", "written there")])
    shutil.rmtree(old.path)
    new = model.create(a.folder, "New", password="words one")
    for c in (a, b):
        c.git.commit([c.folder], "x")
    sync_all(a, b)
    for c in (a, b):
        books = {nb.id: nb for nb in model.list_notebooks(c.folder)}
        for nb in (books[old.id], books[new.id]):
            nb.unlock("words one")
        assert len(books[new.id].page_ids) == 1 and page in books[old.id].page_ids
        assert [i["text"] for i in books[old.id].page(page)["items"]] == ["written there"]
        assert len(books[old.id].page_ids) == 2, "written in meanwhile: it is back, with all its pages"


# ------------------------------------------------------------------- E --
def dirty_case(at):
    """The person has two files that are not committed; the other computer changed one of them, or neither."""
    a, b = pair(at)
    for name in ("report.txt", "other.txt", "third.txt"):
        write(a.folder, name, "first line\n")
    git(a.folder, "add", ".")
    git(a.folder, "commit", "-qm", "own")
    git(a.folder, "push", "-q", "origin", "main")
    sync_all(a, b)
    return a, b


WORK = {"report.txt": "first line\na day of work\n", "other.txt": "another\n", "new.txt": "staged\n", "loose.txt": "in no list\n"}


def leave_work(folder):
    for name, words in WORK.items():
        write(folder, name, words)
    git(folder, "add", "new.txt")


def work_there(folder):
    return {n: read(folder, n) if os.path.exists(os.path.join(folder, n)) else None for n in WORK} == WORK


def test_e_what_the_person_has_not_committed_is_never_touched(tmp):
    """`git merge` put it aside for a moment at every pull; ended just then, it was gone."""
    lib = library(tmp)
    for touched in (True, False):               # the other computer changed one of these files: it says so, and waits
        at = os.path.join(tmp, str(touched))
        a, b = dirty_case(at)
        write(b.folder, "report.txt" if touched else "third.txt", "first line\nfrom there\n")
        git(b.folder, "commit", "-qam", "own there")
        git(b.folder, "push", "-q", "origin", "main")
        nb = b.nb()
        b.add(nb, nb.page_ids[0], stroke("theirs"))
        assert b.go() == []
        leave_work(a.folder)
        a.nb().add_page()
        for c in (a, b):
            git(c.folder, "remote", "set-url", "origin", "../hub.git")
        case, now = os.path.dirname(a.folder), at + ".now"
        shutil.copytree(case, now, symlinks=True)
        here = Computer(os.path.join(now, "a"), os.path.basename(a.path))
        wrong = here.go()
        assert work_there(here.folder) and git(here.folder, "diff", "--cached", "--name-only") == "new.txt\n"
        if touched:
            assert wrong and "report.txt has changes that are not committed" in wrong[0] and "theirs" not in here.words(), wrong
            git(here.folder, "commit", "-qm", "mine", "--", "report.txt")
            assert "report.txt was changed on both computers" in here.go()[0] and work_there(here.folder)
        else:
            assert wrong == [] and "theirs" in here.words() and read(here.folder, "third.txt") == "first line\nfrom there\n"
        if lib is None:
            continue
        code, rnd = SYNC.replace('"both" not in done["error"]', '"committed" not in done["error"]'), random.Random(4)

        def fresh():
            shutil.rmtree(now)
            shutil.copytree(case, now, symlinks=True)
            return Computer(os.path.join(now, "a"), os.path.basename(a.path))
        here = fresh()
        total, _ended = cut_at(lib, tmp, 0, code, here.folder, here.path)
        for step in steps(total, rnd):
            here = fresh()
            cut_at(lib, tmp, step, code, here.folder, here.path)
            for top, _dirs, files in os.walk(os.path.join(now, "hub.git")):     # (the server is another computer: it goes on)
                for name in files:
                    if name.endswith(".lock"):
                        os.unlink(os.path.join(top, name))
            assert work_there(here.folder), "gone at step %d of %d" % (step, total)
            here = Computer(here.folder, os.path.basename(a.path))
            wrong = here.go()
            assert work_there(here.folder), "gone after step %d of %d" % (step, total)
            assert bool(wrong) == touched and ("theirs" in here.words()) != touched, (step, wrong)
            assert git(here.folder, "diff", "--cached", "--name-only") == "new.txt\n", step


def test_e_the_person_works_in_the_same_repository_meanwhile(tmp):
    """Saves and commits in a terminal while Notes pulls again and again: no line is lost, whoever is quicker."""
    import threading
    a, b = pair(tmp)
    write(a.folder, "own.txt", "")
    git(a.folder, "add", ".")
    git(a.folder, "commit", "-qm", "own")
    sync_all(a, b)
    git(a.folder, "push", "-q", "origin", "main")
    ended, wrong = threading.Event(), []

    def notes(c, name):
        n = 0
        while not ended.is_set():
            n += 1
            nb = c.nb()
            c.add(nb, nb.page_ids[0], stroke("%s%d" % (name, n)))
            wrong.extend(w for w in c.go() if "busy" not in w and "other commits" not in w and "just now" not in w and "both" not in w
                         and "not committed" not in w and "Couldn't push" not in w and "changes this folder" not in w)
    threads = [threading.Thread(target=notes, args=(c, name)) for c, name in ((a, "a"), (b, "b"))]
    for t in threads:
        t.start()
    path, lines = os.path.join(a.folder, "own.txt"), []
    end = time.monotonic() + float(os.environ.get("KITE_SECONDS", "6"))
    try:
        while time.monotonic() < end:
            lines.append("line %d" % len(lines))
            with open(path, "a", encoding="ascii") as f:
                f.write(lines[-1] + "\n")
            assert read(a.folder, "own.txt").split("\n")[:-1] == lines, "after %s" % lines[-1]
            if len(lines) % 3 == 0:
                subprocess.run(["git", "commit", "-qm", "own", "--", "own.txt"], cwd=a.folder, capture_output=True)
            time.sleep(.02)
    finally:
        ended.set()
        for t in threads:
            t.join(60)
    assert read(a.folder, "own.txt").split("\n")[:-1] == lines and not wrong, wrong[:3]
    assert not os.path.exists(os.path.join(a.folder, ".git", "index.lock"))


# ------------------------------------------------------------------- F --
def test_f_a_merge_by_hand_is_the_persons(tmp):
    """Notes was killed in a pull; the person merges the same commit himself and resolves for an hour. It was undone at the next start."""
    a, b = pair(tmp)
    write(a.folder, "own.txt", "old\n")
    git(a.folder, "add", ".")
    git(a.folder, "commit", "-qm", "own")
    git(a.folder, "push", "-q", "origin", "main")
    sync_all(a, b)
    for c, words in ((a, "ours\n"), (b, "theirs\n")):
        write(c.folder, "own.txt", words)
        git(c.folder, "commit", "-qam", "own")
    git(b.folder, "push", "-q")
    git(a.folder, "fetch", "-q")
    theirs, ours = git(a.folder, "rev-parse", "origin/main").strip(), git(a.folder, "rev-parse", "HEAD").strip()
    for words in ("", "put %s %s\n" % (theirs, ours), "%s %s\n" % (theirs, ours)):
        write(a.folder, ".git/" + sync.WORK, words)
        subprocess.run(["git", "merge", "origin/main"], cwd=a.folder, capture_output=True)
        write(a.folder, "own.txt", "an hour of work\n")
        git(a.folder, "add", "own.txt")
        a.git = sync.Git(a.folder)
        assert a.git.cut.finish(1) is None
        assert os.path.exists(os.path.join(a.folder, ".git", "MERGE_HEAD")) and read(a.folder, "own.txt") == "an hour of work\n"
        assert "a git merge is in progress" in a.git.pull()["error"] and git(a.folder, "diff", "--name-only") == ""
        git(a.folder, "merge", "--abort")
    write(b.folder, "own.txt", "ours\n")                # nothing to resolve: the merge that Notes had begun, made by hand and not committed
    git(b.folder, "commit", "-qam", "own")
    git(b.folder, "push", "-q")
    git(a.folder, "fetch", "-q")
    a.git = sync.Git(a.folder)
    plan = a.git.aside.prepare(a.git.head(), git(a.folder, "rev-parse", "origin/main").strip())
    git(a.folder, "merge", "--no-commit", "origin/main")
    write(a.folder, ".git/" + sync.WORK, "put %s %s\n" % (plan.commit, plan.onto))
    before = git(a.folder, "status", "--porcelain")
    assert a.git.cut.finish(1) is None and git(a.folder, "rev-parse", "HEAD").strip() == ours
    assert git(a.folder, "status", "--porcelain") == before and os.path.exists(os.path.join(a.folder, ".git", "MERGE_HEAD"))


# --------------------------------------------------------------- A and B --
def two_passwords(tmp, name=""):
    a, b = pair(tmp, name)
    pid = a.nb().page_ids[0]
    a.add(a.nb(), pid, text("t0", "old"))
    sync_all(a, b)
    for c, words in ((a, "words one"), (b, "words two")):
        nb = c.nb()
        c.add(nb, pid, text("t" + words[-3:], "by " + words), picture(nb, "p" + words[-3:], words.encode() * 99))
        nb.encrypt(words)
    assert a.go() == []
    b.git.commit([b.path], "x")
    return a, b, pid


def put_together(c, own, *others):
    """The window's way out, as somebody goes it who knows all the passwords."""
    twice = c.git.status()["passwords"]
    w = Window(c.nb(own), c.git)
    w.syncer = types_of(c)
    from kitenotes import dialogs, window
    was = window.kiteui.confirm, dialogs.ask_password
    window.kiteui.confirm, asked = lambda *_a, **_k: True, []

    def ask(_window, title, error=None, hint=None):
        asked.append((title, error))
        return others[len(asked) - 1]
    dialogs.ask_password = ask
    try:
        said = told(lambda: w._two_passwords(twice))
    finally:
        window.kiteui.confirm, dialogs.ask_password = was
    assert not said and len(asked) == len(others), (said, asked)
    return twice


def types_of(c):
    import types
    return types.SimpleNamespace(git=c.git, saved=lambda *_a: None, sync_now=lambda: None)


def test_a_two_passwords_wait_until_both_are_known(tmp):
    """Nothing of the other computer's comes in before: pages that nobody could open any more were committed as this one's."""
    a, b, _pid = two_passwords(tmp)
    before = git(b.folder, "rev-parse", "HEAD")
    for _again in range(2):
        assert "has two passwords" in b.git.pull()["error"] and b.git.status()["passwords"]["keep"] == "theirs"
        assert git(b.folder, "rev-parse", "HEAD") == before and git(b.folder, "status", "--porcelain") == ""
    assert b.words("words two") == ["by words two", "old", "ptwo"]
    b.add(b.nb("words two"), _pid, text("later", "later there"))        # both go on meanwhile
    a.add(a.nb("words one"), _pid, text("later too", "later here"))
    a.go()
    assert put_together(b, "words two", "a wrong one", "words one")["keep"] == "theirs"
    sync_all(b, a)
    for c in (a, b):
        assert c.words("words one") == ["by words one", "by words two", "later here", "later there", "old", "pone", "ptwo"]
        nb = c.nb("words one")
        for i in nb.page(_pid)["items"]:
            if i["type"] == "image":
                assert nb.asset_bytes(i["asset"]) == {"pone": b"words one", "ptwo": b"words two"}[i["id"]] * 99
        try:
            c.nb("words two")
            raise AssertionError("two passwords still")
        except AssertionError as e:
            assert "no password" in str(e)
        assert "by words" not in git(c.folder, "log", "-p", "-3", "--", c.path), "it never lay in git readable on the way"


def test_a_a_question_that_nobody_needs_any_more(tmp):
    """The password is taken off here while the question about the other one is open."""
    a, b, _pid = two_passwords(tmp)
    b.go()
    twice = b.git.status()["passwords"]
    b.nb("words two").decrypt()
    b.git.status = lambda: {"passwords": twice}
    put_together(b, "words two", "words one")
    sync_all(b, a)
    assert b.words("words one") == ["by words one", "by words two", "old", "pone", "ptwo"]


def test_a_ended_at_each_step_of_a_pull_with_two_passwords(tmp):
    lib = library(tmp)
    if lib is None:
        return
    a, b, _pid = two_passwords(tmp, "case")
    for c in (a, b):
        git(c.folder, "remote", "set-url", "origin", "../hub.git")
    now, code, rnd = os.path.join(tmp, "now"), SYNC.replace('"both" not in done["error"]', '"two passwords" not in done["error"]'), random.Random(9)
    case, name = os.path.dirname(a.folder), os.path.basename(a.path)

    def fresh():
        shutil.rmtree(now, ignore_errors=True)
        shutil.copytree(case, now, symlinks=True)
        return [Computer(os.path.join(now, n), name) for n in "ab"]
    _a, b = fresh()
    total, _ended = cut_at(lib, tmp, 0, code, b.folder, b.path)
    for step in steps(total, rnd):
        a, b = fresh()
        cut_at(lib, tmp, step, code, b.folder, b.path)
        a, b = (Computer(c.folder, os.path.basename(c.path)) for c in (a, b))
        b.git.cut.finish(sync.START_WAIT)
        assert b.words("words two") == ["by words two", "old", "ptwo"], step
        b.go()
        put_together(b, "words two", "words one")
        sync_all(b, a)
        assert a.words("words one") == b.words("words one") == ["by words one", "by words two", "old", "pone", "ptwo"], step


def test_b_what_was_written_with_the_first_password_still_opens(tmp):
    """Taken off, and later another one put on, while a computer that was away went on with the first."""
    for between in (False, True):
        for its_list_too in (True, False):              # (a page alone: Window._save_with_the_old_key)
            for who_pulls in "ab":
                a, b = pair(tmp, "%s%s%s" % (between, its_list_too, who_pulls))
                pid = a.nb().page_ids[0]
                nb = a.nb()
                a.add(nb, pid, text("t0", "old"))
                nb.encrypt("words one")
                sync_all(a, b)
                nb = a.nb("words one")
                nb.page(pid)["items"].append(text("t1", "written away"))
                nb.save_page(pid)
                if its_list_too:
                    nb.save_notebook()
                a.git.commit([a.path], "x")
                b.nb("words one").decrypt()
                if between:
                    b.go()
                b.nb().encrypt("words two")
                b.git.commit([b.path], "x")
                if who_pulls == "a":
                    b.go()
                    first, second, own, other, keep = a, b, "words one", "words two", "theirs"
                else:
                    a.git.push() if not between else None
                    first, second, own, other, keep = b, a, "words two", "words one", "ours"
                    if between:                         # (b was first at the server: a pulls and hears of it)
                        continue
                wrong = first.go()
                assert wrong and "two passwords" in wrong[0], (between, who_pulls, wrong)
                assert put_together(first, own, other)["keep"] == keep
                sync_all(first, second)
                for c in (a, b):
                    assert c.words("words two") == ["old", "written away"], (between, its_list_too, who_pulls)


def test_a_page_that_stays_has_its_pictures(tmp):
    """The notebook is deleted on one computer and comes back from another one, older than the picture; the third has written on
    the page with it: the page stayed, the picture's file went (the storm's seed 1059)."""
    for n, password in enumerate((None, "here", "there")):
        a, b = pair(tmp, "p%d" % n)
        first = a.nb().page_ids[0]
        old = git(a.folder, "rev-parse", "HEAD").strip()
        nb = a.nb()
        pid = nb.add_page()
        a.add(nb, pid, picture(nb), text("t", "beside it"))
        a.add(nb, first, picture(nb, "moved", b"another" * 99))
        sync_all(a, b)
        if password == "here":
            a.nb().encrypt("words one")
            sync_all(a, b)
        nb = a.nb("words one")
        a.add(nb, pid, text("new", "written on"))
        nb.page(first)["items"] = [dict(i, x=77, t=model.now_ms() + 5) if i["id"] == "moved" else i for i in nb.page(first)["items"]]
        nb.save_page(first)
        a.git.commit([a.path], "x")
        shutil.rmtree(b.path)                               # deleted, and as it was before the picture again
        b.git.commit([b.path], "x")
        git(b.folder, "checkout", "-q", old, "--", os.path.basename(b.path))
        b.add(b.nb(), first, text("other", "written there"))
        if password == "there":
            b.nb().encrypt("words one")
        b.git.commit([b.path], "x")
        sync_all(b, a)
        for c in (a, b):
            nb = c.nb("words one")
            seen = {i["id"]: nb.asset_bytes(i["asset"]) for p in nb.page_ids for i in nb.page(p)["items"] if i["type"] == "image"}
            assert seen == {"pic": b"a picture" * 99, "moved": b"another" * 99}, (password, seen)


def test_a_picture_that_was_sealed_there_comes_back_readable_nowhere(tmp):
    """A password is put on while the other computer moves the picture."""
    a, b = pair(tmp)
    nb = a.nb()
    pid = nb.page_ids[0]
    a.add(nb, pid, picture(nb))
    sync_all(a, b)
    b.nb().encrypt("words one")
    nb = a.nb()
    nb.page(pid)["items"] = [dict(i, x=77, t=model.now_ms() + 5) if i["id"] == "pic" else i for i in nb.page(pid)["items"]]
    a.add(nb, pid, text("t", "meanwhile"))
    sync_all(b, a)
    for c in (a, b):
        nb = c.nb("words one")
        assert [n for n in os.listdir(os.path.join(c.path, "assets"))] and not nb._plain_files()
        assert nb.asset_bytes(next(i["asset"] for i in nb.page(pid)["items"] if i["type"] == "image")) == b"a picture" * 99


def test_a_picture_that_was_sealed_there_is_shown_by_a_copy_here(tmp):
    """The copy has another page, or another name: the picture is the same, and must not come back readable."""
    for n, how in enumerate(("copied page", "copied PDF page", "pasted elsewhere", "deleted there, too", "deleted there in one go")):
        a, b = pair(tmp, "p%d" % n)
        nb = a.nb()
        pid = nb.page_ids[0]
        if "PDF" in how:
            pid = nb.add_page(background={"pdf": nb.add_asset(b"%PDF a statement" * 50, "pdf"), "page": 0, "w": 21000, "h": 29700})
        else:
            a.add(nb, pid, picture(nb))
        nb.add_page()
        sync_all(a, b)
        a.nb().encrypt("words one")
        if "deleted" in how:
            if "too" in how:
                a.git.commit([a.path], "x")
            nb = a.nb("words one")
            nb.page(pid)["items"] = []
            nb.save_page(pid)
        a.git.commit([a.path], "x")
        nb = b.nb()
        if "page" in how:
            nb.duplicate_page(pid)
        else:
            b.add(nb, nb.page_ids[-1], dict(nb.page(pid)["items"][0], id="pasted", t=model.now_ms() + 5))
        sync_all(a, b)
        nb = a.nb("words one")
        assert not nb._plain_files(), how
        shown = [i["asset"] for p in nb.page_ids for i in nb.page(p)["items"] if i["type"] == "image"]
        shown += [nb.page(p)["background"]["pdf"] for p in nb.page_ids if nb.page(p).get("background")]
        assert len(shown) == (1 if "deleted" in how else 2) and all(nb.asset_bytes(f) for f in shown), (how, shown)


def test_a_merge_is_no_sealing(tmp):
    """a goes back to a copy from before the picture and gives it a password; it never had the picture sealed, whatever it merges."""
    for n, how in enumerate(("then the password", "with the password", "sealed, and put back")):
        a, b = pair(tmp, "p%d" % n)
        nb = a.nb()
        first, second = nb.page_ids[0], nb.add_page()
        sync_all(a, b)
        if n == 2:
            a.nb().encrypt("words one")
            a.git.commit([a.path], "x")
        old = git(a.folder, "rev-parse", "HEAD").strip()
        where = b if n == 2 else a
        where.add(where.nb(), second, picture(where.nb()))
        if n == 2:
            b.go()
            a.go()
            nb = a.nb("words one")
            nb.seal_rest()
            a.git.commit([a.path], "sealed")
        else:
            sync_all(a, b)
        shutil.copytree(b.folder, os.path.join(tmp, "p%d" % n, "c"), symlinks=True)
        c = Computer(os.path.join(tmp, "p%d" % n, "c"), os.path.basename(b.path))
        shutil.rmtree(a.path)
        git(a.folder, "checkout", "-q", old, "--", os.path.basename(a.path))
        if n == 0:
            a.git.commit([a.path], "as it was")
        if n < 2:
            a.nb().encrypt("words one")
        a.git.commit([a.path], "x")
        b.add(b.nb(), first, text("b", "by b"))
        b.go()
        a.go()
        nb = c.nb()
        c.add(nb, first, dict(nb.page(second)["items"][0], id="copy", t=model.now_ms() + 5))
        sync_all(c, a, b)
        for one in (a, b, c):
            nb = one.nb("words one")
            shown = [i for p in nb.page_ids for i in nb.page(p)["items"] if i["type"] == "image"]
            assert "copy" in [i["id"] for i in shown] and all(nb.asset_bytes(i["asset"]) for i in shown), how


def test_notes_in_a_folder_of_the_repository_are_committed(tmp):
    """New pages and notebooks stayed out of git, "Pushed" it said: `git add` with something excluded passes over them, by the path."""
    for n, sub in enumerate(("Notes", "Meine Notizen", "Documents/notes", "a/b/c/d/e/f", "school/2026", "[x]*?", " \u00e9 \u6f22\n")):
        a, _b = pair(tmp, "p%d" % n)
        folder = os.path.join(a.folder, sub)
        os.makedirs(folder)
        nb = model.create(folder, "Sub")
        g = sync.Git(folder)
        assert g.commit([nb.path], "x")["committed"], sub
        pid = nb.add_page()
        nb.page(pid)["items"] = [picture(nb)]
        nb.save_page(pid)
        write(nb.path, "assets/half.part", "half")
        write(nb.path, "pages/.kite-notes-1234", "half")
        assert g.commit([nb.path], "x")["committed"] and g.push()["ok"], sub
        there = {p for p in git(a.folder, "ls-tree", "-r", "-z", "--name-only", "origin/main").split("\0") if p.startswith(sub + "/")}
        assert there == {os.path.relpath(os.path.join(top, f), a.folder) for top, _d, files in os.walk(nb.path) for f in files} - {
            os.path.relpath(nb.path + x, a.folder) for x in ("/assets/half.part", "/pages/.kite-notes-1234")}, (sub, there)
        nb.delete_page(pid)
        assert g.commit([nb.path], "x")["committed"] and "%s.json" % pid not in git(a.folder, "ls-tree", "-r", "--name-only", "HEAD"), sub


def test_pages_that_an_older_notes_left_out_are_sent(tmp):
    """Notes in a folder of the repository: the list is there, on the server too, its pages were never committed. Nobody has to write
    on them first."""
    a, _b = pair(tmp)
    folder = os.path.join(a.folder, "Meine Notizen")
    os.makedirs(folder)
    nb = model.create(folder, "Sub")
    page = os.path.relpath(nb.page_path(nb.page_ids[0]), a.folder)
    git(a.folder, "--literal-pathspecs", "add", "Meine Notizen/%s/notebook.json" % os.path.basename(nb.path))
    git(a.folder, "commit", "-q", "-m", "the list only")
    git(a.folder, "push", "-q", "origin", "HEAD:main")
    g = sync.Git(folder)
    assert g.pull()["ok"] and g.push()["ok"]
    assert git(a.folder, "--literal-pathspecs", "ls-tree", "-r", "-z", "--name-only", "origin/main", "--", page).strip("\0") == page


def test_a_picture_that_two_have_sealed_and_one_has_opened_again(tmp):
    """a and c sealed it, each with a password of their own and under a name of their own, and c took its password off: the page
    looked for c's file, which was gone, and a's was there."""
    a, b = pair(tmp)
    nb = a.nb()
    pid = nb.page_ids[0]
    a.add(nb, pid, picture(nb))
    sync_all(a, b)
    nb = b.nb()
    nb.encrypt("words two")
    b.git.commit([b.path], "x")
    there = dict(nb.data["encryption"])
    nb.decrypt()
    b.go()
    nb = a.nb()
    nb.encrypt("words one")
    a.git.commit([a.path], "x")
    a.go()
    nb = a.nb("words one")
    nb.join(there, crypt.unlock("words two", there, nb.id), "theirs")
    assert [nb.asset_bytes(i["asset"]) for i in a.nb("words two").page(pid)["items"]] == [b"a picture" * 99]
    first, second = {"assets/p.png": "assets/gone.png.enc"}, {"assets/p.png": "assets/there.png.enc", "assets/q.png": "assets/p.png"}
    params, key = crypt.new_params("w", "nb")
    for lists in ((first, second), (second, first)):
        names = [crypt.seal_names(key, "nb", one) for one in lists]
        found = crypt.former_names(key, "nb", dict(params, files=names[0], more_files=names[1:]), lambda name: "there" in name)
        assert found == {"assets/p.png": "assets/there.png.enc", "assets/q.png": "assets/there.png.enc"}


def test_a_file_that_became_a_folder_is_committed(tmp):
    """git gave up at it, and nothing of the notebook was committed any more."""
    a, b = pair(tmp)
    for n, how in enumerate(("file", "link", "folder linked")):
        at = os.path.join(a.path, "mine%d" % n)
        if how == "file":
            write(a.path, "mine%d" % n, "1")
        elif how == "link":
            os.symlink("pages", at)
        else:
            write(at, "in", "1")
        sync_all(a, b)
        if how == "folder linked":
            shutil.move(at, os.path.join(tmp, "elsewhere"))
            write(os.path.join(tmp, "elsewhere"), "in", "2")
            os.symlink(os.path.join(tmp, "elsewhere"), at)
        else:
            os.unlink(at)
            write(at, "in", "1")
        a.add(a.nb(), a.nb().page_ids[0], text("t%d" % n, how))
        sync_all(a, b)
        assert how in b.words(), how
        assert os.path.lexists(os.path.join(b.path, "mine%d" % n))


def test_a_notebook_that_is_deleted_while_git_looks_goes_whole(tmp):
    """Its list and pages were out of the commit, its pictures in it, and nobody thought of them any more."""
    a, b = pair(tmp)
    a.add(a.nb(), a.nb().page_ids[0], picture(a.nb()))
    sync_all(a, b)
    real, done = a.git._git, []

    def slow(args, **more):
        if "ls-files" in args and "-m" in args and len(done) < 2:
            done.append(1)
            if len(done) == 1:
                shutil.rmtree(a.path + "/pages")
                os.unlink(a.path + "/notebook.json")
                return real(args, **more)
            shutil.rmtree(a.path)
        return real(args, **more)
    a.git._git = slow
    a.git.commit([a.path], "x")
    assert len(done) == 2 and os.path.basename(a.path) not in git(a.folder, "ls-tree", "-r", "--name-only", "HEAD")
    sync_all(a, b)
    assert not os.path.exists(b.path)


def test_a_commit_never_has_a_page_without_its_picture(tmp):
    """The picture came after git had listed the files, and before it read the page."""
    a, _b = pair(tmp)
    real, done = a.git._git, []

    def slow(args, **more):
        said = real(args, **more)
        if "ls-files" in args and "-m" in args and not done:
            done.append(1)
            a.add(a.nb(), a.nb().page_ids[0], picture(a.nb()))
        return said
    a.git._git = slow
    a.add(a.nb(), a.nb().page_ids[0], text("t", "words"))
    a.git.commit([a.path], "x")
    names = git(a.folder, "ls-tree", "-r", "--name-only", "HEAD", "--", os.path.basename(a.path))
    page = git(a.folder, "show", "HEAD:%s/pages/%s.json" % (os.path.basename(a.path), a.nb().page_ids[0]))
    assert done and '"image"' in page and all(i["asset"] in names for i in json.loads(page)["items"] if i["type"] == "image")


def test_odd_pages_do_not_stop_the_sync(tmp):
    """A list that names a page without a file, items and names of another kind: whatever it is, it is no reason to stop."""
    for n, odd in enumerate((None, '{"items": [{"id": ["x"], "type": "image", "asset": "ASSET"}]}', '{"items": [{"id": "x", "asset": 5}, 7]}',
                             '{"background": "x", "items": []}', '{"id": "x"}', "", "\udcff{")):
        a, b = pair(tmp, "p%d" % n)
        nb = a.nb()
        pid, other, asset = nb.page_ids[0], nb.add_page(), nb.add_asset(b"pic" * 99, "png")
        a.add(nb, pid, picture(nb))
        sync_all(a, b)
        if odd is None:
            os.unlink(nb.page_path(other))
        else:
            with open(nb.page_path(other), "w", encoding="utf-8", errors="surrogateescape") as f:
                f.write(odd.replace("ASSET", asset))
        git(a.folder, "add", "-A")
        git(a.folder, "commit", "-q", "-m", "odd")
        b.nb().encrypt("words one")
        assert not a.go() and not b.go(), odd


def test_a_merge_that_was_cut_off_outlives_git_gc(tmp):
    """Nothing named the merge while its files got their names: `git gc` took it, and nothing was synced any more."""
    for n, taken_away in enumerate((False, True)):
        a, b = pair(tmp, "p%d" % n)
        pid = a.nb().page_ids[0]
        a.add(a.nb(), pid, text("ta", "by a"))
        b.add(b.nb(), pid, text("tb", "by b"))
        a.go()
        b.git.commit([b.path], "x")
        code = SYNC.replace("git = sync.Git(sys.argv[1])", "git = sync.Git(sys.argv[1])\nimport os\n"
                            "git.aside._put = lambda files, clean=None: os.kill(os.getpid(), 9)")
        ended = subprocess.run([sys.executable, "-c", "import sys\nsys.path[:0] = %r\n%s" % (sys.path[:3], code), b.folder, b.path])
        assert ended.returncode == -9 and read(b.folder, ".git/kite-notes-work").startswith("put ")
        os.unlink(b.folder + "/.git/index.lock")
        if taken_away:
            git(b.folder, "update-ref", "-d", "refs/worktree/kite-notes/merge")
        commit = read(b.folder, ".git/kite-notes-work").split()[1]
        git(b.folder, "gc", "-q", "--prune=now")
        there = subprocess.run(["git", "cat-file", "-e", commit], cwd=b.folder, capture_output=True).returncode == 0
        assert there != taken_away
        b = Computer(b.folder, os.path.basename(b.path))
        sync_all(b, a)
        assert a.words() == b.words() == ["by a", "by b"]
        assert not git(b.folder, "for-each-ref", "refs/worktree") and not os.path.exists(b.folder + "/.git/kite-notes-work")


def test_a_repository_with_long_names(tmp):
    """git init --object-format=sha256: no commit could be made."""
    at = os.path.join(tmp, "a")
    git(tmp, "init", "-q", "--bare", "-b", "main", "--object-format=sha256", "hub.git")
    git(tmp, "init", "-q", "-b", "main", "--object-format=sha256", "a")
    git(at, "remote", "add", "origin", "../hub.git")
    nb = model.create(at, "N")
    a = Computer(at, nb.id)
    assert a.git.commit([a.path], "x")["committed"] and a.git.push()["ok"], a.git.status()
    write(at, "staged.txt", "s\n")
    git(at, "add", "staged.txt")
    second = nb.add_page()
    assert a.git.commit([a.path], "x")["committed"]
    nb.delete_page(second)
    assert a.git.commit([a.path], "x")["committed"] and a.git.push()["ok"]
    assert git(at, "diff", "--cached", "--name-only").split() == ["staged.txt"]


def test_git_that_cannot_say_what_both_had_is_no_empty_past(tmp):
    """Then everything that was deleted would have come back."""
    a, b = pair(tmp)
    nb = a.nb()
    second = nb.add_page()
    a.add(nb, second, text("t", "deleted later"))
    sync_all(a, b)
    a.nb().delete_page(second)
    a.go()
    b.add(b.nb(), b.nb().page_ids[0], text("u", "here"))
    b.git.commit([b.path], "x")
    was, tried = b.git._git, []

    def broken(args, **more):
        if args[:2] == ["merge-base", "--all"]:
            tried.append(1)
            return None, "", "timed out"
        return was(args, **more)
    b.git._git = broken
    assert not b.git.pull()["ok"] and tried
    b.git._git = was
    sync_all(b, a)
    assert a.words() == b.words() == ["here"]


def test_what_the_person_does_in_the_moment_of_placing_stops_it(tmp):
    """The checks right before the files get their names; and what has its name already is taken back."""
    for how in ("saved", "staged", "in the way", "folder in the way"):
        a, b = pair(tmp, how)
        for c in (a, b):
            write(c.folder, "own.txt", "as it was\n")
        git(a.folder, "add", "own.txt")
        git(a.folder, "commit", "-q", "-m", "own")
        a.git.push()
        os.unlink(b.folder + "/own.txt")
        b.git.pull()
        pid = a.nb().page_ids[0]
        write(a.folder, "own.txt", "by a\n")
        write(a.folder, "new", "new\n")
        a.add(a.nb(), pid, text("ta", "by a"))
        git(a.folder, "add", "-A")
        git(a.folder, "commit", "-q", "-m", "more")
        a.git.push()
        b.add(b.nb(), pid, text("tb", "by b"))
        b.git.commit([b.path], "x")
        head, page = git(b.folder, "rev-parse", "HEAD"), read(b.folder, os.path.relpath(b.nb().page_path(pid), b.folder))
        if how == "saved":
            put = b.git.aside._put

            def late(files, clean=None):
                if clean is not None:
                    write(b.folder, "own.txt", "my work\n")
                return put(files, clean)
            b.git.aside._put = late
        elif how == "staged":
            write(b.folder, "own.txt", "my work\n")
            git(b.folder, "add", "own.txt")
            write(b.folder, "own.txt", "as it was\n")
        elif how == "in the way":
            write(b.folder, "new", "my work\n")
        else:
            write(b.folder, "new/thing", "my work\n")
        done = b.git.pull()
        assert not done["ok"] and "ot synced" in done["error"], (how, done)
        assert git(b.folder, "rev-parse", "HEAD") == head and read(b.folder, os.path.relpath(b.nb().page_path(pid), b.folder)) == page, how
        assert how != "saved" or not os.path.exists(b.folder + "/new"), "what had its name already is taken back"
        kept = {"saved": "own.txt", "in the way": "new", "folder in the way": "new/thing"}.get(how)
        assert (read(b.folder, kept) if kept else git(b.folder, "show", ":own.txt")).strip() == "my work", how


def test_a_former_password_is_known_and_asked_for_no_more(tmp):
    """Changed here, changed again, while the other computer writes with the first one: that needs no question."""
    a, b = pair(tmp)
    pid = a.nb().page_ids[0]
    a.nb().encrypt("words one")
    sync_all(a, b)
    a.nb("words one").change_password("words two")
    a.nb("words two").change_password("words three")
    b.add(b.nb("words one"), pid, text("t", "there"), picture(b.nb("words one")))
    sync_all(a, b)
    for c in (a, b):
        nb = c.nb("words three")
        assert c.words("words three") == ["pic", "there"] and nb.asset_bytes(nb.page(pid)["items"][1]["asset"])
        assert crypt.former_salts(nb.data["encryption"])[1:] and "" not in crypt.former_salts(nb.data["encryption"])


def test_a_what_only_the_older_settings_know_is_not_forgotten(tmp):
    """One computer put two passwords together, the other one changed its own meanwhile: that one knows the middle one, not the first."""
    a, b, pid = two_passwords(tmp)
    b.go()
    put_together(b, "words two", "words one")               # ("words one" knows "words two" now)
    b.git.commit([b.path], "x")
    a.nb("words one").change_password("words three")        # (knows "words one", nothing of "words two")
    sync_all(b, a)
    for c in (a, b):
        assert c.words("words three") == ["by words one", "by words two", "old", "pone", "ptwo"]
    nb = b.nb("words three")
    assert all(nb.asset_bytes(i["asset"]) for i in nb.page(pid)["items"] if i["type"] == "image")
    b.nb("words three").change_password("words four")
    sync_all(b, a)
    nb = a.nb("words four")
    assert a.words("words four") == ["by words one", "by words two", "old", "pone", "ptwo"] and "chains" not in nb.data["encryption"]
    nb.decrypt()
    assert a.words() == ["by words one", "by words two", "old", "pone", "ptwo"]


def test_a_page_read_before_its_new_password_was_known(tmp):
    """The file of a page is the other computer's already, the settings are not looked at yet: it was shown empty, and a copy of
    it could never be opened."""
    a, b = pair(tmp)
    pid = a.nb().page_ids[0]
    a.nb().encrypt("words one")
    a.add(a.nb("words one"), pid, text("t", "old"))
    sync_all(a, b)
    w = Window(b.nb("words one"), b.git)
    nb = a.nb("words one")
    nb.change_password("words two")
    a.add(nb, pid, text("u", "new"))
    a.go()
    assert b.git.pull()["ok"]
    own = w.nb.own_mark
    w.nb.own_mark = model.mark(w.nb.own_path)           # (as if git had put that file in its place a moment later)
    w._files_changed([])
    raw = [i for i in w.nb.page(pid)["items"] if "enc" in i]
    copied = a.nb("words two")                          # (somebody who cannot open them copies the page all the same)
    copied.pages[pid] = dict(copied.page(pid), items=raw)
    copied.duplicate_page(pid)
    w.nb.own_mark = own
    asked = answering("words two", lambda: w._files_changed([]))
    assert len(asked) == 1 and sorted(i["text"] for i in w.nb.page(pid)["items"]) == ["new", "old"]
    assert raw and w.save_now()
    sync_all(b, a)
    assert a.words("words two") == ["new", "new", "old", "old"], a.words("words two")


def test_b_a_window_with_something_to_save_does_not_put_the_old_password_back(tmp):
    """Another one was put on elsewhere, after the first had been taken off, while the list of pages waited to be written here."""
    a, b = pair(tmp)
    pid = a.nb().page_ids[0]
    a.nb().encrypt("words one")
    sync_all(a, b)
    w = Window(b.nb("words one"), b.git)
    a.nb("words one").decrypt()
    a.nb().encrypt("words two")
    a.add(a.nb("words two"), pid, text("t", "new"))
    a.go()
    assert b.git.pull()["ok"]
    w.dirty_nb = True
    w.write(pid, text("u", "mine"))
    asked = answering("words two", lambda: w.save_now() or 1 / 0)
    assert len(asked) == 1
    sync_all(b, a)
    assert a.words("words two") == b.words("words two") == ["mine", "new"]


# ------------------------------------------------------------------- D --
def test_d_a_picture_stays_with_the_password_that_stays(tmp):
    """The password is taken off here while the page is copied, or the picture moved, there."""
    for how in ("copied", "moved", "moved, and another password put on"):
        a, b = pair(tmp, how)
        nb = a.nb()
        pid = nb.page_ids[0]
        a.add(nb, pid, picture(nb))
        nb.encrypt("words one")
        sync_all(a, b)
        a.nb("words one").decrypt()
        if "another" in how:
            a.nb().encrypt("words two")
        nb = b.nb("words one")
        if how == "copied":
            nb.duplicate_page(pid)
        else:
            nb.page(pid)["items"] = [dict(nb.page(pid)["items"][0], x=500, t=model.now_ms())]
            nb.save_page(pid)
            nb.save_notebook()
        if "another" in how:
            b.go()
            a.go()
            put_together(a, "words two", "words one")
        sync_all(b, a)
        for c in (a, b):
            nb = c.nb("words one", "words two")
            pictures = [i for p in nb.page_ids for i in nb.page(p)["items"]]
            assert len(pictures) == (2 if how == "copied" else 1) and all(nb.asset_bytes(i["asset"]) == b"a picture" * 99 for i in pictures), how


def test_d_a_picture_added_in_the_moment_the_password_goes(tmp):
    """Sealed here, not saved with its page yet, as the news comes that there is no password any more."""
    a, b = pair(tmp)
    pid = a.nb().page_ids[0]
    a.nb().encrypt("words one")
    sync_all(a, b)
    w = Window(b.nb("words one"), b.git)
    a.nb("words one").decrypt()
    a.go()
    assert b.git.pull()["ok"]
    w.write(pid, picture(w.nb))
    assert w.save_now() and not w.nb.encrypted
    sync_all(b, a)
    for c in (a, b):
        nb = c.nb()
        assert nb.asset_bytes(nb.page(pid)["items"][0]["asset"]) == b"a picture" * 99


# ------------------------------------------------------------- 5, 6, 9, 10 --
def readable(folder, *words):
    return subprocess.run(["grep", "-rlE", "|".join(words), "--exclude-dir=.git", "."], cwd=folder, capture_output=True, text=True).stdout.split()


def test_nothing_stays_readable_in_a_notebook_with_a_password(tmp):
    """What the other computer wrote before it had heard of it (5), and what no page shows (6); an old Notes left both."""
    a, b = pair(tmp)
    pid = a.nb().page_ids[0]
    sync_all(a, b)
    nb = a.nb()
    a.add(nb, pid, picture(nb, "gone", b"RUBBED" * 99))
    nb.page(pid)["items"] = []
    nb.save_page(pid)
    model.write_text(nb.page_path("0123456789ab"), model.dumps_page({"id": "0123456789ab", "format": 1, "items": [text("o", "ORPHAN")]}))
    model.write_text(nb.page_path("0123456789ab")[:-5] + ".damaged-20261228-101010.json", '{"items": [ "HALF')
    nb.encrypt("words one")
    assert readable(a.path, "RUBBED", "ORPHAN", "HALF") == [], "6"
    nb = b.nb()
    b.add(nb, pid, text("t", "PLAIN"), picture(nb, "pic", b"PICTURE" * 99))
    nb.add_page(items=[text("u", "PLAIN TOO")])
    sync_all(b, a)
    assert readable(a.path, "PLAIN", "PICTURE")
    for c in (a, b):
        w = Window(c.nb("words one"), c.git)
        w._look_for_readable()                          # (as it is opened)
        assert w.save_now() and readable(c.path, "PLAIN", "PICTURE") == [] and not w.nb.look_for_readable(), "5"
        assert c.words("words one") == ["PLAIN", "PLAIN TOO", "pic"]
        c.git.commit([c.path], "x")                     # (both have sealed the same, each in its own way)
    sync_all(a, b)
    for c in (a, b):
        nb = c.nb("words one")
        assert c.words("words one") == ["PLAIN", "PLAIN TOO", "pic"], "10: twice"
        assert nb.asset_bytes(next(i["asset"] for i in nb.page(pid)["items"] if i["type"] == "image")) == b"PICTURE" * 99
        assert not nb.look_for_readable()
    nb.decrypt()
    assert len(readable(b.path, "HALF", "ORPHAN", "RUBBED")) == 3, "and it can be had again without the password"


def test_a_text_sealed_anew_by_both_is_there_once(tmp):
    a, b = pair(tmp)
    pid = a.nb().page_ids[0]
    a.nb().encrypt("words one")
    sync_all(a, b)
    b.add(b.nb("words one"), pid, text("t", "once"))
    a.nb("words one").change_password("words two")
    sync_all(a, b)
    for c in (a, b):
        c.add(c.nb("words two"), pid, stroke("by " + c.folder[-1]))
    sync_all(a, b)
    assert a.words("words two") == b.words("words two") == ["by a", "by b", "once"]


def test_two_computers_that_merge_the_same_make_the_same(tmp):
    """Both changed a text: the older one stays beside it, once, also when each computer merges for itself."""
    a, b = pair(tmp)
    pid = a.nb().page_ids[0]
    a.add(a.nb(), pid, text("t", "both had it", 1))
    sync_all(a, b)
    for c, t in ((a, 5), (b, 9)):
        nb = c.nb()
        nb.page(pid)["items"] = [text("t", "by " + c.folder[-1], t)]
        nb.save_page(pid)
        nb.save_notebook()
        c.git.commit([c.path], "x")
    for c, other in ((a, b), (b, a)):
        git(c.folder, "fetch", "-q", other.folder, "main:refs/remotes/other/main")
        c.git._merge(git(c.folder, "rev-parse", "other/main~0").strip())
    sync_all(a, b)
    assert a.words() == b.words() == ["by a", "by b"]


def test_pictures_that_the_repository_leaves_out_are_told(tmp):
    a, _b = pair(tmp)
    write(a.folder, ".gitignore", "*.png\n")
    git(a.folder, "add", ".")
    git(a.folder, "commit", "-qm", "own")
    nb = a.nb()
    a.add(nb, nb.page_ids[0], picture(nb))
    write(a.folder, "mine.png", "the person's own")
    a.go()
    assert a.git.status()["left_out"] == 1 and a.git.status()["state"] == "pushed"
    write(a.folder, ".gitignore", "")
    a.go()
    assert a.git.status()["left_out"] == 0


# ------------------------------------------------- the person's own files --
def test_the_repositorys_attributes_do_not_touch_pages(tmp):
    for n, line in enumerate(("*.json text eol=crlf", "*.json merge=union", "*.json -merge", "* text=auto")):
        a, b = pair(tmp, str(n))
        write(a.folder, ".gitattributes", line + "\n")
        git(a.folder, "add", ".")
        git(a.folder, "commit", "-qm", "own")
        git(a.folder, "push", "-q", "origin", "main")
        assert b.git.pull()["ok"]
        for c in (a, b):
            nb = c.nb()
            c.add(nb, nb.page_ids[0], stroke("by " + c.folder[-1]))
        sync_all(a, b)
        assert a.words() == b.words() == ["by a", "by b"], line


def test_folders_that_the_person_has_not_checked_out(tmp):
    a, b = pair(tmp)
    for name in ("big/one.txt", "near/two.txt"):
        write(a.folder, name, "first\n")
    git(a.folder, "add", ".")
    git(a.folder, "commit", "-qm", "own")
    git(a.folder, "push", "-q", "origin", "main")
    sync_all(a, b)
    git(a.folder, "sparse-checkout", "set", "near", os.path.basename(a.path))
    assert not os.path.exists(os.path.join(a.folder, "big"))
    for name in ("big/one.txt", "big/new.txt", "near/two.txt"):
        write(b.folder, name, "second\n")
    git(b.folder, "add", ".")
    git(b.folder, "commit", "-qm", "own")
    git(b.folder, "push", "-q", "origin", "main")
    for own in (False, True):                           # (only taken over, and merged)
        nb = b.nb()
        b.add(nb, nb.page_ids[0], stroke("theirs%s" % own))
        write(b.folder, "big/one.txt", "third %s\n" % own)
        git(b.folder, "commit", "-qam", "own")
        git(b.folder, "push", "-q", "origin", "main")
        nb = a.nb()
        a.add(nb, nb.page_ids[0], stroke("mine")) if own else None
        assert a.go() == [] and read(a.folder, "near/two.txt") == "second\n" and not os.path.exists(os.path.join(a.folder, "big"))
        assert git(a.folder, "show", "HEAD:big/one.txt") == "third %s\n" % own and git(a.folder, "status", "--porcelain") == ""
        assert b.go() == []


def test_the_persons_files_are_merged_by_git(tmp):
    """Renamed there and changed here, links, a program, a folder in place of a file, a file with odd names: as `git merge` would."""
    a, b = pair(tmp)
    lines = "".join("line %d\n" % n for n in range(40))
    for name, words in (("plan.txt", lines), ("tool.sh", "#!/bin/sh\n"), ("thing", "a file\n"), ("gone/deep/x.txt", "x\n"), ("a \"b\" ü.txt", "1\n")):
        write(a.folder, name, words)
    os.symlink("plan.txt", os.path.join(a.folder, "link"))
    git(a.folder, "add", ".")
    git(a.folder, "commit", "-qm", "own")
    git(a.folder, "push", "-q", "origin", "main")
    sync_all(a, b)
    git(b.folder, "mv", "plan.txt", "the plan.txt")
    os.chmod(os.path.join(b.folder, "tool.sh"), 0o755)
    os.unlink(os.path.join(b.folder, "link"))
    os.symlink("the plan.txt", os.path.join(b.folder, "link"))
    os.unlink(os.path.join(b.folder, "thing"))
    write(b.folder, "thing/inside.txt", "now a folder\n")
    shutil.rmtree(os.path.join(b.folder, "gone"))
    write(b.folder, "a \"b\" ü.txt", "2\n")
    git(b.folder, "add", "-A")
    git(b.folder, "commit", "-qm", "own")
    git(b.folder, "push", "-q", "origin", "main")
    write(a.folder, "plan.txt", lines.replace("line 7\n", "line 7 here\n"))
    git(a.folder, "commit", "-qam", "own")
    nb = a.nb()
    a.add(nb, nb.page_ids[0], stroke("mine"))
    a.git.commit([a.path], "x")
    assert a.git.pull()["ok"], a.git.error
    assert "line 7 here" in read(a.folder, "the plan.txt") and not os.path.exists(os.path.join(a.folder, "plan.txt"))
    assert os.access(os.path.join(a.folder, "tool.sh"), os.X_OK) and os.readlink(os.path.join(a.folder, "link")) == "the plan.txt"
    assert read(a.folder, "thing/inside.txt") == "now a folder\n" and not os.path.exists(os.path.join(a.folder, "gone"))
    assert read(a.folder, "a \"b\" ü.txt") == "2\n" and git(a.folder, "status", "--porcelain") == ""
    assert git(a.folder, "log", "-1", "--format=%P").count(" ") == 1


def test_the_window_waits_for_moments_only(tmp):
    """60 pages that both computers changed: adding a page meanwhile waited for the whole merge, 2.4 s."""
    import threading
    a, b = pair(tmp)
    nb = a.nb()
    for n in range(60):
        nb.add_page(items=[stroke("%d.%d" % (n, m)) for m in range(20)])
    sync_all(a, b)
    for c in (a, b):
        nb = c.nb()
        for pid in nb.page_ids:
            nb.page(pid)["items"].append(stroke("by " + c.folder[-1]))
            nb.save_page(pid)
        nb.save_notebook()
    assert a.go() == []
    b.git.commit([b.path], "x")
    w, done = Window(b.nb(), b.git), []
    b.git.on_changed = done.append
    worst, pull = 0, threading.Thread(target=b.git.pull)
    pull.start()
    while pull.is_alive():
        start = time.monotonic()
        assert w.add_page() is None
        worst = max(worst, time.monotonic() - start)
        time.sleep(.05)
    pull.join()
    assert done and worst < 1, worst
    w._files_changed(done[0])
    assert all({"by a", "by b"} <= {i["id"] for i in w.nb.page(p)["items"]} for p in a.nb().page_ids)




def test_a_notebook_deleted_there_comes_back_with_its_pictures(tmp):
    """It is open here, and somebody writes on in it: its pages were in memory, its pictures were gone."""
    a, b = pair(tmp)
    nb = a.nb()
    pid = nb.page_ids[0]
    a.add(nb, pid, picture(nb))
    a.go()
    w = Window(a.nb(), a.git)
    w.syncer = types_of(a)
    b.go()
    nb = b.nb()
    new = nb.add_page(items=[picture(nb, "new", b"another" * 99)])
    b.go()
    a.git.on_changed = w._files_changed
    a.go()
    shutil.rmtree(b.path)
    sync_all(b, a)
    assert not os.path.exists(a.path) and w.nb.page_ids == [pid, new]
    w.add_page()                                        # (not only a stroke brings it back)
    assert [i["id"] for p in model.open_notebook(a.path).page_ids for i in model.open_notebook(a.path).page(p)["items"]] == ["pic", "new"]
    w.write(pid, stroke("mine"))
    assert w.save_now()
    sync_all(a, b)
    for c in (a, b):
        nb = c.nb()
        assert c.words() == ["mine", "new", "pic"] and len(nb.page_ids) == 3
        assert all(nb.asset_bytes(i["asset"]) for p in nb.page_ids for i in nb.page(p)["items"] if i["type"] == "image")


def test_a_notebook_deleted_there_with_a_new_password_comes_back_as_it_is_open_here(tmp):
    """Its last state in git opens with a password that nobody here has: the pictures were gone."""
    for how in ("changed", "put on", "taken off"):
        a, b = pair(tmp, how)
        nb = a.nb()
        pid = nb.page_ids[0]
        a.add(nb, pid, text("t0", "old"), picture(nb))
        if how != "put on":
            a.nb().encrypt("words one")
        sync_all(a, b)
        nb = a.nb("words one")
        win = Window(nb, a.git, {nb.id: nb.codec.key} if nb.codec else {})
        win.syncer, win.folder = types_of(a), a.folder
        nb = b.nb("words one")
        nb.change_password("words two") if how == "changed" else nb.encrypt("words two") if how == "put on" else nb.decrypt()
        b.go()
        shutil.rmtree(b.path)
        b.go()
        a.go()
        assert not os.path.exists(a.path)
        win.write(pid, text("t1", "after"))
        win.save_now()
        sync_all(a, b)
        for c in (a, b):
            nb = c.nb("words one")
            assert c.words("words one") == ["after", "old", "pic"], how
            assert all(nb.asset_bytes(i["asset"]) for i in nb.page(pid)["items"] if i["type"] == "image"), how


def test_a_notebook_that_is_just_put_together_is_in_no_commit(tmp):
    """Notes is ended while a deleted notebook comes back: what lies there has no name yet."""
    a, b = pair(tmp)
    left = os.path.join(a.folder, ".kite-notes-back-" + os.path.basename(a.path))
    shutil.copytree(a.path, left)
    a.add(a.nb(), a.nb().page_ids[0], text("t", "words"))
    sync_all(a, b)
    a.git.commit([a.folder], "all of it")
    assert aside.place_of(os.path.basename(left) + "/notebook.json") == aside.place_of(os.path.basename(left) + "/pages/x.json") == (None, None)
    assert ".kite-notes-back" not in git(a.folder, "ls-files") and os.path.isdir(left)


def test_pages_without_a_list_are_no_hindrance(tmp):
    """What is left of a notebook that was being written as the battery went: the same notebook comes from the server."""
    a, b = pair(tmp)
    other = model.create(b.folder, "Other")
    pid = other.page_ids[0]
    write(a.folder, "%s/pages/%s.json" % (other.id, pid), model.dumps_page({"id": pid, "format": 1, "items": [stroke("here")]}))
    other.page(pid)["items"].append(stroke("there"))
    other.save_page(pid)
    b.git.commit([other.path], "x")
    sync_all(b, a)
    assert [i["id"] for i in model.open_notebook(os.path.join(a.folder, other.id)).page(pid)["items"]] == ["here", "there"]


def test_an_index_that_is_behind_is_no_hindrance(tmp):
    """Ended between the branch and git's index: `git status` shows changes that nobody has made."""
    a, b = pair(tmp)
    pid = a.nb().page_ids[0]
    old = git(a.folder, "rev-parse", "HEAD").strip()
    a.add(a.nb(), pid, stroke("one"))
    sync_all(a, b)
    git(a.folder, "reset", "-q", old, "--", os.path.basename(a.path))
    assert git(a.folder, "status", "--porcelain")
    b.add(b.nb(), pid, stroke("two"))
    sync_all(b, a)
    assert a.words() == ["one", "two"] and git(a.folder, "status", "--porcelain") == ""
    git(a.folder, "reset", "-q", old, "--", os.path.basename(a.path))
    assert a.git.pull()["ok"] and git(a.folder, "status", "--porcelain") == ""


def test_a_page_deleted_in_the_list_only_and_written_on_there(tmp):
    """The commit came between the two steps of a deletion: what the other computer wrote on that page was in no list any more."""
    a, b = pair(tmp)
    second = a.nb().add_page()
    sync_all(a, b)
    nb = a.nb()
    nb.data["pages"].remove(second)
    nb.save_notebook()
    a.git.commit([a.path], "x")
    b.add(b.nb(), second, text("t", "written there"))
    sync_all(b, a)
    assert a.words() == b.words() == ["written there"]
    nb = a.nb()                                         # (and nobody writes on it: its file goes, too)
    nb.data["pages"].remove(second)
    nb.save_notebook()
    a.git.commit([a.path], "x")
    b.add(b.nb(), b.nb().page_ids[0], text("u", "elsewhere"))
    sync_all(b, a)
    assert a.words() == b.words() == ["elsewhere"] and not os.path.exists(nb.page_path(second))


def test_what_the_person_has_staged_is_in_no_commit_of_notes(tmp):
    a, _b = pair(tmp)
    write(a.folder, "own.txt", "one\n")
    git(a.folder, "add", ".")
    git(a.folder, "commit", "-qm", "own")
    write(a.folder, "own.txt", "two\n")
    write(a.folder, "new.txt", "new\n")
    git(a.folder, "add", ".")
    write(a.folder, "own.txt", "three\n")
    a.nb().add_page()
    assert a.git.commit([a.path], "x")["committed"]
    assert git(a.folder, "show", "--name-only", "--format=", "HEAD").count("\n") == 2
    assert git(a.folder, "status", "--porcelain") == "A  new.txt\nMM own.txt\n"
    assert git(a.folder, "show", ":own.txt") == "two\n"


def test_a_page_deleted_while_git_merges(tmp):
    """Only that page went into a commit of its own, not the list that names it no more; what the other computer had written on it
    was in no list afterwards."""
    a, b = pair(tmp)
    second = a.nb().add_page(items=[stroke("old")])
    sync_all(a, b)
    b.add(b.nb(), second, stroke("theirs"))
    b.go()
    real, done = a.git.aside.prepare, []

    def prepare(*args):
        plan = real(*args)
        if not done:
            done.append(a.nb().delete_page(second))
        return plan
    a.git.aside.prepare = prepare
    assert a.git.pull()["ok"] and done
    for commit in git(a.folder, "rev-list", "HEAD").split():
        if git(a.folder, "ls-tree", commit, "--", os.path.basename(a.path)):
            listed = [p for p in (second,) if p in git(a.folder, "show", "%s:%s/notebook.json" % (commit, os.path.basename(a.path)))]
            assert bool(listed) == (second in git(a.folder, "ls-tree", "-r", commit)), commit
    assert a.words() == ["old", "theirs"], "written on there: it stays"


def test_a_file_written_twice_in_a_second_is_committed(tmp):
    """The same size, the same number on the disk, the same second: git looks at the time of its index to be sure."""
    a, _b = pair(tmp)
    path = os.path.join(a.path, "pages", a.nb().page_ids[0] + ".json")
    now = int(time.time()) - 5
    for n in range(4):
        with open(path, "r+", encoding="utf-8") as f:       # (in its place, so that the number is the same for certain)
            f.write(model.dumps_page({"id": a.nb().page_ids[0], "format": 1, "items": [stroke("s%d" % n)]}))
            f.truncate()
        os.utime(path, (now, now))
        if n < 3:
            assert a.git.commit([a.path], "x")["ok"]
            os.utime(os.path.join(a.folder, ".git", "index"), (now, now))
    assert a.git.commit([a.path], "x")["ok"] and "s3" in git(a.folder, "show", "HEAD:%s/pages/%s" % (os.path.basename(a.path), os.path.basename(path)))


def test_a_commit_never_has_a_page_without_its_file(tmp):
    """git looks for the pages first and reads the list then: one that is added in between was only in the list."""
    a, _b = pair(tmp)
    real, nb = a.git._git, a.nb()

    def slow(args, **more):
        if "ls-files" in args and "-m" in args and not later:
            done = real(args, **more)
            later.append(nb.add_page())                     # (the list, which is read next, names it already)
            return done
        return real(args, **more)
    later, a.git._git = [], slow
    nb.add_page()
    a.git.commit([a.path], "x")
    assert later
    assert len(git(a.folder, "ls-tree", "-r", "--name-only", "HEAD", "--", os.path.basename(a.path) + "/pages/").splitlines()) == 3
