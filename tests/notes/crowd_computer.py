"""One computer of crowd.py, a process of its own: the window's own code writes, another thread syncs with real git, without a pause.

    crowd_computer.py FOLDER NAME SEED SECONDS FLAGS LEDGER

FLAGS: pics, del (pages), books (made and deleted), pw (put on, changed, taken off), clock (this one's is a day ahead)."""
import contextlib
import json
import os
import random
import shutil
import sys
import threading
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.environ.get("KITE_NOTES_LIB") or os.path.join(HERE, "..", "..", "packages", "kite-notes", "usr", "lib", "kite", "notes"), HERE]
from test_saving import Window  # noqa: E402  (first: it finds the toolkit)
from kitenotes import dialogs, model, sync, window  # noqa: E402

folder, me, seed, seconds, flags, ledger = sys.argv[1], sys.argv[2], int(sys.argv[3]), float(sys.argv[4]), sys.argv[5].split(","), sys.argv[6]
rnd, book = random.Random(seed), open(ledger, "a", encoding="utf-8")


def log(**what):
    book.write(json.dumps(dict(what, who=me)) + "\n")
    book.flush()


PASSWORDS = os.path.join(os.path.dirname(ledger), "passwords")


def passwords():
    try:
        with open(PASSWORDS, encoding="ascii") as f:
            return f.read().split("\n")[:-1]
    except OSError:
        return []


tried = []


def ask(_window, _title, error=None, hint=None):
    """Whoever sits there knows every password that was ever given, not which one it is."""
    tried.append(1) if error else tried.clear()
    known = passwords()
    return known[-1 - len(tried)] if len(tried) < len(known) else None


class Writing(Window):
    def _committed(self, paths):
        pass

    def _save_failed(self, error, tell=True):
        log(op="FAILED", words=repr(error))
        return False

    def fill_library(self):
        pass


dialogs.ask_password = ask
window.kiteui.confirm = lambda *_a, **_k: True
window.kiteui.message = lambda _w, *words, **_k: log(op="told", words=[str(x) for x in words])
git = sync.Git(folder)
lock = sync.RepoLock(git)
OLD = not hasattr(git, "cut")           # a Notes before 1.1.10 (crowd.py: a capital letter): without a kill, which it does not survive
if OLD:
    git.files = contextlib.nullcontext()
elif git.cut.there():                     # as Syncer does it before the window opens anything
    if lock.acquire(timeout=5):
        git.cut.finish(5)
        lock.release()
stop, twice, news, turn = threading.Event(), [], [], threading.Lock()
keys, known = {}, set(os.listdir(folder)) - {".git"}


def changed(paths):
    with turn:
        news.extend(paths)


git.on_changed = changed


def worker():
    while not stop.is_set():
        lock.acquire()
        try:
            for work in (lambda: git.commit([os.path.join(folder, n) for n in list(known)], me), git.pull, git.push):
                done = work()
                if not done["ok"]:
                    log(op="git", words=done["error"])
                    if done.get("passwords"):
                        twice[:] = [done["passwords"]]
                if stop.is_set():
                    break
        except Exception:               # noqa: BLE001
            log(op="CRASH", words=traceback.format_exc())
        finally:
            lock.release()
        time.sleep(rnd.random() * .05)


def opened(nb):
    if nb.encrypted:
        for words in reversed(passwords()):
            try:
                keys[nb.id] = nb.unlock(words)
                break
            except ValueError:          # crypt.WrongPassword
                continue
        else:
            log(op="LOCKED OUT", words=nb.id)
            raise ValueError("no password opens it")
    w = Writing(nb, git, keys)
    w.syncer = type("S", (), {"git": git, "saved": lambda *_a: None, "sync_now": lambda *_a: None})()
    w.folder = folder
    if OLD:
        w.saved_nb, w.saved_items = model.copy.deepcopy(nb.data), {p: list(nb.page(p)["items"]) for p in nb.page_ids}
    else:
        w._look_for_readable()
    return w


def pick():
    books = model.list_notebooks(folder)
    nb = rnd.choice(books) if books else model.create(folder, "again")
    known.add(nb.id)
    return nb


def now():
    return model.now_ms() + (86400000 if "clock" in flags and me == "b" else 0)


def seen(nb, pages):
    return [[i["type"], i["id"], i.get("text", "")] for p in pages for i in nb.page(p)["items"]]


def write(w, pid, tok):
    """Something new, something else in place of what was there, or something less; what was made."""
    nb, items, r = w.nb, w.nb.page(pid)["items"], rnd.random()
    here = [i for i in items if "enc" not in i]
    if r < .45:
        made, items = ("id", tok), items + [{"id": tok, "type": "stroke", "tool": "pen", "colour": "#1d3a8a", "width": 60, "t": now(),
                                             "points": [rnd.randrange(9999) for _ in range(30)]}]
    elif r < .6:
        made, items = ("word", tok), items + [{"id": tok, "type": "text", "x": 0, "y": 9, "w": 99, "text": tok, "size": 120, "bold": False,
                                               "colour": "#000000", "t": now()}]
    elif r < .7 and "pics" in flags:
        made, items = ("pic", tok), items + [{"id": tok, "type": "image", "asset": nb.add_asset((tok * 99).encode(), "png"), "x": 0, "y": 0,
                                              "w": 9, "h": 9, "t": now()}]
    elif r < .82 and here:
        old, made = rnd.choice(here), None
        new = dict(old, t=now())
        if old["type"] == "text":
            new["text"], made = old["text"] + " " + tok, ("word", tok)
        elif old["type"] == "image":
            new["x"] = rnd.randrange(999)
        else:
            new["colour"] = "#%06x" % rnd.randrange(1 << 24)
        items = [new if i is old else i for i in items]
    elif r < .9 and items:
        old, made = rnd.choice(items), None
        log(op="gone", what=[[old["type"], old["id"], old.get("text", "")]])
        items = [i for i in items if i is not old]
    else:
        return None
    nb.page(pid)["items"] = items
    w.dirty.add(pid)
    return made


def rearrange(w, pid, tok):
    nb, do = w.nb, rnd.random()
    if do < .04:
        w.add_page()
    elif do < .06:
        w.duplicate_page(pid)
    elif do < .10 and "del" in flags and len(nb.page_ids) > 1:
        log(op="gone", what=seen(nb, [pid]))
        w.delete_page(pid)
    elif do < .13:
        w.move_page(pid, rnd.randrange(len(nb.page_ids)))
    elif do < .16:
        w.set_page_pattern(pid, rnd.choice(model.PATTERNS + (None,)))
    elif do < .175 and "books" in flags:
        known.add(model.create(folder, tok, password=rnd.choice(passwords() + [None]) if "pw" in flags else None).id)
    elif do < .18 and "books" in flags and len(model.list_notebooks(folder)) > 2:
        log(op="gone", what=seen(nb, nb.page_ids))
        with git.files:
            shutil.rmtree(nb.path)
        return None
    elif do < .195 and "pw" in flags:
        action, words = rnd.choice(("change", "remove")) if nb.encrypted else "encrypt", "%s words" % tok
        if action != "remove":
            with open(PASSWORDS, "a", encoding="ascii") as f:
                f.write(words + "\n")
        dialogs.new_password = lambda *_a, **_k: words
        log(op="password", words=action, nb=nb.id)
        w.encryption(None, action)
    return w


def main():
    w, n, start = None, 0, "%s%x" % (me, int(time.time() * 1000) & 0xffffff)
    end = time.time() + seconds
    while time.time() < end:
        n += 1
        if w is None or w.nb is None or rnd.random() < .04:
            if w is not None and w.nb is not None:
                w.save_now()
            try:
                w = opened(pick())
            except (OSError, ValueError) as e:
                log(op="open", words=repr(e))
                w = None
                continue
        if twice and rnd.random() < .3:                 # the question, some time after it came up
            log(op="put together", words=twice[0]["keep"])
            w._two_passwords(twice.pop())
        with turn:
            mine, news[:] = (list(news), []) if rnd.random() < .5 else ([], list(news))
        if mine and w.nb is not None:
            w._files_changed(mine)
        if w.nb is None or not os.path.exists(w.nb.path) and rnd.random() < .5:      # deleted elsewhere: the person closes it
            w = None
            continue
        if not w.nb.page_ids:
            w.add_page()
        nb, tok = w.nb, "%s_%d_" % (start, n)
        pid = rnd.choice(nb.page_ids[:6])
        made = write(w, pid, tok)
        if w.save_now() and w.nb is not None:
            if made:
                log(op="made", kind=made[0], what=made[1], nb=nb.id, page=pid)
        if w.nb is None:
            log(op="closed", words="")
            continue
        try:
            w = rearrange(w, pid, tok) if pid in nb.page_ids else w
        except (OSError, ValueError):
            log(op="CRASH", words=traceback.format_exc())
        time.sleep(rnd.random() * .03)
    if w is not None and w.nb is not None:
        w.save_now()
    return n


threading.Thread(target=worker, daemon=True).start()
try:
    log(op="rounds", words=main())
except Exception:                       # noqa: BLE001
    log(op="CRASH", words=traceback.format_exc())
stop.set()
lock.acquire(timeout=100)               # what git does is done
os._exit(0)
