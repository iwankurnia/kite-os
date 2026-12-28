#!/usr/bin/python3
"""The auditor's storm (28 December 2026): two or three computers, each a process of its own, on one server. They write strokes,
texts and pictures, change and rub out, add, copy, move and delete pages, make and delete notebooks, put passwords on, change them
and take them off on any side, and are killed in the middle, git with them or not. What each has written goes into a list; at the
end all of it has to be there, on every computer, and to open, unless somebody has deleted it who had seen it.

    tests/notes/run.py crowd                                      a short one (test_storm.py)
    tests/notes/crowd.py SEED SECONDS FLAGS SIDES [kill]          one, with what came out of it
    tests/notes/crowd.py --runs N --jobs J SECONDS FLAGS SIDES [kill]      N of them, the seeds from KITE_SEED on

FLAGS: pics,del,books,pw,clock. SIDES: ab or abc. KITE_KEEP: a folder for what a failure leaves."""
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))


def start(at, folder, name, seed, seconds, flags):
    env = dict(os.environ)
    if name.isupper() and env.get("KITE_NOTES_OLD"):        # (a capital: that one has another Notes)
        env["KITE_NOTES_LIB"] = env["KITE_NOTES_OLD"]
    with open(at + "/stderr", "a", encoding="utf-8") as err:
        return subprocess.Popen([sys.executable, "-B", "-W", "ignore", os.path.join(HERE, "crowd_computer.py"), folder, name.lower(), str(seed),
                                 str(seconds), flags, at + "/ledger"], env=env, start_new_session=True, stderr=err, stdout=subprocess.DEVNULL)


def kill_git(folder):
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            with open("/proc/%s/comm" % pid, encoding="ascii", errors="replace") as f:
                if f.read().startswith("git") and os.readlink("/proc/%s/cwd" % pid).startswith(folder):
                    os.kill(int(pid), 9)
        except OSError:
            continue


def crowd(tmp, seed, seconds, flags, names, kill=False):
    """[what is wrong], and what happened, in words."""
    from kitenotes import model, sync
    from test_sync import clone, git, two_computers
    rnd = random.Random(seed)
    bare, a, b, _nb_id = two_computers(tmp)
    sides = {"a": a, "b": b}
    if len(names) > 2:
        sides["c"] = clone(tmp, "c", bare)
    open(tmp + "/ledger", "w").close()
    end, count, kills = time.time() + seconds, len(names), 0
    running = {n: start(tmp, sides[n.lower()], n, seed * 100 + k, seconds, flags) for k, n in enumerate(names)}
    wrong = []
    while time.time() < end:
        time.sleep(rnd.random() * 3 if kill else 1)
        if kill and time.time() < end - 1:
            n = rnd.choice(names)
            running[n].kill()
            if rnd.random() < .5:
                kill_git(sides[n.lower()])
            running[n].wait()
            kills, count = kills + 1, count + 1
            running[n] = start(tmp, sides[n.lower()], n, seed * 100 + count, max(1, end - time.time()), flags)
    for it in running.values():
        try:
            it.wait(150)
        except subprocess.TimeoutExpired:
            wrong.append("hangs")
            it.kill()
    with open(tmp + "/ledger", encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.endswith("\n")]
    passwords = []
    if os.path.exists(tmp + "/passwords"):
        with open(tmp + "/passwords", encoding="ascii") as f:
            passwords = f.read().split("\n")[:-1]
    gits, last = {n: sync.Git(f) for n, f in sides.items()}, []

    def opened(nb):
        for words in passwords if nb.encrypted else ():
            try:
                nb.unlock(words)
                break
            except ValueError:              # crypt.WrongPassword
                continue
        return not nb.locked
    for _round in range(4 + 3 * len(sides)):
        last = []
        for n, g in gits.items():
            for done in (g.commit([os.path.join(sides[n], y) for y in os.listdir(sides[n]) if y != ".git"], "z"), g.pull(), g.push()):
                if not done["ok"]:
                    last.append((n, done["error"]))
                twice = done.get("passwords")
                if twice:
                    nb = model.open_notebook(os.path.join(sides[n], twice["folder"]))
                    if opened(nb):
                        from kitenotes import crypt
                        for words in passwords:
                            try:
                                nb.join(twice["theirs"], crypt.unlock(words, twice["theirs"], nb.id), twice["keep"])
                                break
                            except ValueError:
                                continue
        if not last and len({git(f, "rev-parse", "HEAD") for f in sides.values()}) == 1:
            break
    if last:
        wrong.append("does not sync: %s" % last[-2:])
    if len({git(f, "rev-parse", "HEAD") for f in sides.values()}) != 1:
        wrong.append("not the same everywhere")
    gone = set()
    for row in rows:
        for _kind, ident, words in row.get("what", ()) if row["op"] == "gone" else ():
            gone |= {ident} | set(words.split())
    made = [r for r in rows if r["op"] == "made" and r["what"] not in gone]
    for n, folder in sides.items():
        there = {"id": set(), "word": set(), "pic": set()}
        for nb in model.list_notebooks(folder):
            if not opened(nb):
                wrong.append("%s: no password opens %s" % (n, nb.id))
                continue
            if len(set(nb.page_ids)) != len(nb.page_ids):
                wrong.append("%s: a page is twice in %s" % (n, nb.id))
            for page in nb.page_ids:
                if not os.path.exists(nb.page_path(page)):
                    wrong.append("%s: page %s of %s has no file" % (n, page, nb.id))
                for item in nb.page(page)["items"]:
                    there["id"].add(item["id"])
                    if "enc" in item:
                        wrong.append("%s: %s on page %s of %s opens with no password" % (n, item["id"], page, nb.id))
                    elif item["type"] == "text":
                        there["word"].update(item["text"].split())
                    elif item["type"] == "image":
                        data = nb.asset_bytes(item["asset"])
                        there["pic"] |= {data.decode()[:len(data) // 99]} if data else set()
                        if not data:
                            wrong.append("%s: the picture %s (%s) on page %s of %s is gone" % (n, item["id"], item["asset"], page, nb.id))
            if nb.damaged:
                wrong.append("%s: damaged: %s" % (n, nb.damaged))
        lost = [(r["kind"], r["what"], r["nb"], r["page"]) for r in made if r["what"] not in there[r["kind"]]]
        if lost:
            wrong.append("%s: %d of %d lost: %s" % (n, len(lost), len(made), lost[:4]))
        rest = [x for x in git(folder, "status", "--porcelain", "--untracked-files=all").splitlines() if "/.kite-notes-" not in x and not x.endswith(".part")]
        if rest:                            # (those of a save that was cut off go a day later)
            wrong.append("%s: not committed: %s" % (n, rest[:3]))
    odd = Counter((r["op"], str(r["words"])[-900:]) for r in rows if r["op"] in ("CRASH", "FAILED", "LOCKED OUT"))
    wrong += ["%d times %s %s" % (v, op, words) for (op, words), v in odd.items()]
    with open(tmp + "/stderr", encoding="utf-8") as f:
        said = f.read()
    if len({r["who"] for r in rows if r["op"] == "made"}) != len(names) or "Traceback" in said:
        wrong.append("one of them did not write: %s" % said[-900:])
    other = Counter((r["op"], str(r["words"])[:150]) for r in rows if r["op"] in ("git", "told", "open", "closed", "put together"))
    return wrong, "seed %d: %d written, %s rounds, %d commits, %d passwords, %d kills%s" % (
        seed, len(made), [r["words"] for r in rows if r["op"] == "rounds"], int(git(a, "rev-list", "--count", "HEAD")), len(passwords), kills,
        "".join("\n    %4d %s: %s" % (v, op, words) for (op, words), v in other.most_common(8)))


def main(argv):
    if argv[1] != "--runs":
        sys.path[:0] = [os.path.join(HERE, "..", "..", "packages", "kite-notes", "usr", "lib", "kite", "notes"), HERE]
        home = tempfile.mkdtemp(prefix="kite-crowd-")
        os.environ.update(HOME=home, XDG_CONFIG_HOME=home, XDG_DATA_HOME=home, XDG_CACHE_HOME=home, GIT_CONFIG_GLOBAL=home + "/.gitconfig",
                          GIT_CONFIG_NOSYSTEM="1")
        try:
            os.mkdir(home + "/work")
            wrong, words = crowd(home + "/work", int(argv[1]), float(argv[2]), argv[3], argv[4], "kill" in argv)
            print(words + "".join("\n  WRONG " + w for w in wrong[:6]) + ("\n  and %d more" % (len(wrong) - 6) if len(wrong) > 6 else ""))
            if wrong and os.environ.get("KITE_KEEP"):
                shutil.copytree(home + "/work", os.path.join(os.environ["KITE_KEEP"], argv[1]), symlinks=True, dirs_exist_ok=True)
        finally:
            shutil.rmtree(home, ignore_errors=True)
        return 1 if wrong else 0
    runs, jobs, rest, first = int(argv[2]), int(argv[4]), argv[5:], int(os.environ.get("KITE_SEED", "1"))
    running, bad, seeds = {}, 0, list(range(first, first + runs))
    while seeds or running:
        while seeds and len(running) < jobs:
            seed = seeds.pop(0)
            running[seed] = subprocess.Popen([sys.executable, "-B", os.path.abspath(__file__), str(seed)] + rest, stdout=subprocess.PIPE, text=True)
        seed, it = next(iter(running.items()))
        said = it.communicate()[0]
        del running[seed]
        bad += it.returncode != 0
        print(said if it.returncode else said.split("\n")[0], flush=True)
    print("%d runs, %d with something wrong" % (runs, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
