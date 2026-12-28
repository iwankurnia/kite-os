"""Two computers write into one notebook at once, page after page, with real git going back and forth without a pause: strokes,
new and duplicated pages, other paper, another order, names, a password put on, changed and taken off. Every stroke of both is
there at the end, on both, and what was rubbed out is not.

KITE_STORM: so many rounds (each writes on both computers; 60 without it), KITE_SEED: another storm."""
import os
import random
import threading
import time

from kitenotes import dialogs, model, sync, window
from test_saving import Window, stroke
from test_sync import git, two_computers

ROUNDS, SEED = int(os.environ.get("KITE_STORM", "60")), int(os.environ.get("KITE_SEED", "7"))


class Side:
    def __init__(self, folder, name, nb_id):
        self.folder, self.name, self.made, self.gone, self.wrong = folder, name, {}, set(), []
        self.git = sync.Git(folder)
        self.w = Window(model.open_notebook(os.path.join(folder, nb_id)), self.git)
        self.news, self.lock = [], threading.Lock()
        self.git.on_changed = self.changed

    def changed(self, paths):
        with self.lock:
            self.news += paths

    def take(self, rnd):
        """The window hears of a merge some time after it: sometimes only when it has saved."""
        with self.lock:
            if not self.news or rnd.random() < .5:
                return
            news, self.news = self.news, []
        self.w._files_changed(news)

    def exchange(self):
        for each in (self.git.commit([self.w_path], self.name), self.git.pull(), self.git.push()):
            if not each["ok"] and "Couldn't push" not in each["error"]:     # (the other one was quicker, twice)
                self.wrong.append("%s: %s" % (self.name, each["error"]))


def open_with(path, passwords):
    nb = model.open_notebook(path)
    if nb.encrypted:
        for words in passwords:
            try:
                nb.unlock(words)
                break
            except ValueError:              # crypt.WrongPassword
                continue
        assert nb.codec is not None, "no password opens it"
    return nb


def storm(tmp, passwords, rounds, seed):
    _bare, a, b, nb_id = two_computers(tmp)
    rnd = random.Random(seed)
    sides = [Side(a, "a", nb_id), Side(b, "b", nb_id)]
    used, tried = [], []
    ended = threading.Event()

    def ask(_window, _title, error=None):   # the person knows them all, not which one it is
        tried.append(1) if error else tried.clear()
        return used[-1 - len(tried) % len(used)]

    def work(side):
        while not ended.is_set() and not side.wrong:
            side.exchange()
    was = dialogs.ask_password, dialogs.new_password, window.kiteui.confirm, window.kiteui.message
    told = []
    dialogs.ask_password, window.kiteui.confirm = ask, lambda *_a, **_k: True
    window.kiteui.message = lambda _w, *words, **_k: told.append(words)
    for side in sides:
        side.w_path = side.w.nb.path
    threads = [threading.Thread(target=work, args=(side,)) for side in sides]
    for t in threads:
        t.start()
    pages, order = 1, 0
    try:
        for n in range(rounds):
            for side in sides:
                w = side.w
                side.take(rnd)
                pid = rnd.choice(w.nb.page_ids[:3])
                item = stroke("%s%d" % (side.name, n), 100 * (n % 90))
                w.write(pid, item)
                side.made[item["id"]] = pid
                mine = [i for i in side.made if i not in side.gone and i != item["id"]]
                if mine and rnd.random() < .2:      # rubbed out again
                    page, old = w.nb.page(pid), rnd.choice(mine)
                    if any(i["id"] == old for i in page["items"]):
                        page["items"] = [i for i in page["items"] if i["id"] != old]
                        side.gone.add(old)
                assert w.save_now(), w.failed
                do = rnd.random()
                if do < .03:
                    w.add_page()
                    pages += 1
                elif do < .1:
                    w.set_page_pattern(rnd.choice(w.nb.page_ids), rnd.choice(model.PATTERNS + (None,)))
                elif do < .13:
                    w.move_page(rnd.choice(w.nb.page_ids), rnd.randrange(len(w.nb.page_ids)))
                    order += 1
                elif passwords and do < .17 and side is sides[0]:
                    action = rnd.choice(("change", "remove")) if w.nb.encrypted else "encrypt"
                    words = "password %d" % len(used)
                    if action != "remove":
                        used.append(words)
                    dialogs.new_password = lambda *_a, words=words, **_k: words
                    w.encryption(None, action)
                assert w.nb is not None and not told, told
            assert not (sides[0].wrong or sides[1].wrong), (n, sides[0].wrong, sides[1].wrong)
            time.sleep(rnd.random() * .05)
    finally:
        ended.set()
        for t in threads:
            t.join(120)
    try:
        for _round in range(4):
            for side in sides:
                side.exchange()
                side.w._files_changed([side.w_path])
                assert side.w.save_now()
        assert not (sides[0].wrong or sides[1].wrong), (sides[0].wrong, sides[1].wrong)
    finally:
        dialogs.ask_password, dialogs.new_password, window.kiteui.confirm, window.kiteui.message = was
    for side in sides:
        nb = open_with(side.w_path, used)
        there = {i["id"] for p in nb.page_ids for i in nb.page(p)["items"]}
        assert not any("enc" in i for p in nb.page_ids for i in nb.page(p)["items"]) and not nb.damaged
        for one in sides:
            lost = [i for i in one.made if i not in one.gone and i not in there]
            assert not lost, "on %s: %d of %d are gone: %s" % (side.name, len(lost), 2 * rounds, lost[:9])
            back = [i for i in one.gone if i in there]
            assert not back, "on %s: rubbed out and there again: %s" % (side.name, back[:9])
        assert len(nb.page_ids) == pages == len(set(nb.page_ids)), (len(nb.page_ids), pages)
        shown = {i["id"] for p in side.w.nb.page_ids for i in side.w.nb.page(p)["items"]}
        assert shown == there, "the window shows something else than there is"
        assert git(side.folder, "status", "--porcelain") == ""
    return git(a, "rev-list", "--count", "HEAD").strip(), len(used)


def test_two_computers_at_once(tmp):
    storm(tmp, False, ROUNDS, SEED)


def test_two_computers_and_passwords(tmp):
    storm(tmp, True, ROUNDS, SEED)


def test_a_crowd_of_three_with_everything(tmp):
    """Each a process of its own, killed now and then: crowd.py, which also makes a hundred long ones."""
    from crowd import crowd
    wrong, words = crowd(tmp, SEED, float(os.environ.get("KITE_SECONDS", "10")), "pics,del,books,pw", "abc", True)
    print(words)
    assert not wrong, "\n".join(wrong)
