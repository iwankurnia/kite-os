"""What another computer did comes in with a pull while Notes writes: its pages,
strokes and password stay, as does everything written here."""
import inspect
import json
import os
import sys
import types

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "packages", "kite-shell", "usr", "lib",
                                "kite", "ui"))
import gi  # noqa: E402

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from kitenotes import canvas, dialogs, model, sync, window  # noqa: E402


def stroke(name, x=0, y=500):
    return {"id": name, "type": "stroke", "tool": "pen", "colour": "#1d3a8a", "width": 60, "t": 1,
            "points": [v for n in range(30) for v in (x + 90 * n, y + (n % 5) * 60, 128)]}


class Window:
    """The window's own saving, without a window: whatever is not here is NotesWindow's."""

    def __init__(self, nb, git=None, keys=None):
        self.nb, self.dirty, self.dirty_nb, self.save_source, self.save_error = nb, set(), False, 0, ""
        self.asking, self.failed, self.commits = False, [], []
        self.files = git.files if git else sync.Files(None)
        self.syncer, self.sync_status, self.keys, self.thumbs, self.thumb_stale = None, {}, keys or {}, {}, set()
        self.to_seal, self.offered = False, set()
        nothing = lambda *_a: None                  # noqa: E731
        self.canvas = types.SimpleNamespace(
            page_changed=nothing, forget_history=nothing, finish_text=nothing, clear_selection=nothing,
            pages_changed=nothing, show_page=nothing, current=None, cache={}, zoom=1, set_notebook=nothing,
            active=None)
        for name in ("erasing", "came_in"):
            setattr(self.canvas, name, types.MethodType(getattr(canvas.Canvas, name), self.canvas))
        self.nb_title = types.SimpleNamespace(get_text=lambda: "Test", set_text=nothing)
        self.main_stack = types.SimpleNamespace(get_visible_child_name=lambda: "notebook")
        self._refresh_thumbs = self.set_title = self._fill_pages = self._schedule_save = nothing
        for pid in nb.page_ids:
            nb.page(pid)

    def __getattr__(self, name):
        what = inspect.getattr_static(window.NotesWindow, name)
        return what.__func__ if isinstance(what, staticmethod) else types.MethodType(what, self)

    def _committed(self, paths):
        self.commits.append(paths)

    def _save_failed(self, error, tell=True):
        self.failed.append(error)
        return False

    def show_library(self):
        self.nb = None
        return True

    def write(self, pid, item):
        page = self.nb.page(pid)
        page["items"] = page["items"] + [item]
        self.dirty.add(pid)


def notebook(tmp, *names, password=None):
    nb = model.create(str(tmp), "Test", password=password)
    pid = nb.page_ids[0]
    nb.page(pid)["items"] = [stroke(n) for n in names]
    nb.save_page(pid)
    return nb, pid


def on_disk(nb, pid, password=None):
    """The page's items as a computer that knows PASSWORD sees them."""
    again = model.open_notebook(nb.path)
    assert again.encrypted == bool(password)
    if password:
        again.unlock(password)
    items = again.page(pid)["items"]
    assert pid not in again.damaged and not any("enc" in i for i in items), items
    return sorted(i["id"] for i in items)


def answering(answer, work):
    """WORK() while whoever is asked for a password says ANSWER (or what it returns)."""
    asked = []

    def ask(_window, title, error=None):
        asked.append(title)
        assert len(asked) < 9
        return answer() if callable(answer) else answer
    was, dialogs.ask_password = dialogs.ask_password, ask
    try:
        work()
    finally:
        dialogs.ask_password = was
    return asked


def told(work):
    """What WORK() says in messages."""
    words, was = [], window.kiteui.message
    window.kiteui.message = lambda _w, title, text="", **_k: words.append((title, text))
    try:
        work()
    finally:
        window.kiteui.message = was
    return words


def test_a_page_another_computer_added_stays(tmp):
    """Each save writes the list of pages, too: one that came with a pull a moment before was gone from it."""
    nb, pid = notebook(tmp)
    w = Window(nb)
    w.write(pid, stroke("mine"))
    new = model.open_notebook(nb.path).add_page()
    assert w.save_now() and not w.failed
    assert model.open_notebook(nb.path).page_ids == [pid, new] == nb.page_ids and on_disk(nb, pid) == ["mine"]


def test_every_way_to_write_the_list_of_pages_takes_the_news_first(tmp):
    def add(w, _pid):
        w.add_page()

    def duplicate(w, pid):
        w.duplicate_page(pid)

    def move(w, pid):
        w.move_page(pid, 1)

    def delete(w, pid):
        was, window.kiteui.confirm = window.kiteui.confirm, lambda *_a, **_k: True
        try:
            w.delete_page(pid)
        finally:
            window.kiteui.confirm = was

    def rename(w, _pid):
        was, window.kiteui.ask_text = window.kiteui.ask_text, lambda *_a, **_k: "Another name"
        try:
            w.rename_notebook(w.nb)
        finally:
            window.kiteui.ask_text = was

    def paper(w, _pid):
        was, dialogs.notebook_dialog = dialogs.notebook_dialog, lambda *_a: {
            "title": "Test", "paper": model.check_paper({"size": "A5"}), "cover": "#123456"}
        try:
            w.notebook_settings()
        finally:
            dialogs.notebook_dialog = was
    for work, pages in ((add, 4), (duplicate, 4), (move, 3), (delete, 2), (rename, 3), (paper, 3)):
        for its_own in (True, False):               # the open notebook, and for what can be done there one in the library
            if not its_own and work not in (rename, paper):
                continue
            nb, pid = notebook(os.path.join(str(tmp), work.__name__, str(its_own)), "old")
            nb.add_page()
            w = Window(nb)
            other = model.open_notebook(nb.path)
            other.page(pid)["items"].append(stroke("theirs"))
            other.save_page(pid)
            new = other.add_page()
            if its_own:
                work(w, pid)
            else:
                w.nb, w.fill_library = None, lambda: None
                work(types.SimpleNamespace(nb=nb, rename_notebook=w.rename_notebook,
                                           notebook_settings=lambda nb=nb: w.notebook_settings(nb)), pid)
            again = model.open_notebook(nb.path)
            assert new in again.page_ids and len(again.page_ids) == pages, (work.__name__, its_own, again.page_ids)
            if work is not delete:
                assert on_disk(nb, pid) == ["old", "theirs"], work.__name__
            if work is rename:
                assert again.title == "Another name"
            if work is paper:
                assert again.data["paper"]["size"] == "A5"


def test_a_password_put_on_by_another_computer_is_not_written_away(tmp):
    """Without what notebook.json says about it nobody could ever open the pages again."""
    nb, pid = notebook(tmp)
    w = Window(nb)
    w.write(pid, stroke("mine"))
    other = model.open_notebook(nb.path)
    other.page(pid)["items"] = [stroke("theirs")]
    other.encrypt("secret words")
    asked = answering("secret words", lambda: w.save_now() or 1 / 0)
    assert len(asked) == 1 and on_disk(nb, pid, "secret words") == ["mine", "theirs"]
    with open(nb.page_path(pid), encoding="utf-8") as f:
        assert "points" not in f.read()


def test_strokes_that_a_pull_has_just_brought_are_not_written_away(tmp):
    """Git has merged, its news is still on its way to the window, and whole pages are written: other paper, a password."""
    for what in ("paper", "password", "another password", "password off"):
        password = "first words" if what in ("another password", "password off") else None
        nb, pid = notebook(os.path.join(str(tmp), what), "old", password=password)
        w = Window(nb)
        w.write(pid, stroke("mine"))
        assert w.save_now()
        other = model.open_notebook(nb.path)
        if password:
            other.unlock(password)
        other.page(pid)["items"].append(stroke("theirs"))
        other.save_page(pid)
        new = other.add_page()
        if what == "paper":
            w.set_page_pattern(pid, "dotted")
            assert model.open_notebook(nb.path).page(pid)["pattern"] == "dotted"
        else:
            was = dialogs.new_password, window.kiteui.confirm
            dialogs.new_password, window.kiteui.confirm = lambda *_a, **_k: "secret words", lambda *_a, **_k: True
            try:
                w.encryption(None, {"password": "encrypt", "another password": "change", "password off": "remove"}[what])
            finally:
                dialogs.new_password, window.kiteui.confirm = was
        assert on_disk(nb, pid, None if what in ("paper", "password off") else "secret words") == ["mine", "old", "theirs"], what
        assert model.open_notebook(nb.path).page_ids == [pid, new], what


def test_what_comes_while_the_eraser_is_down_is_not_undone_with_it(tmp):
    """Undo went back to the page before the gesture, and deleted what had come in meanwhile, on every computer."""
    for touched in (True, False):
        nb, pid = notebook(tmp, "one", "two")
        win, items = Window(nb), nb.page(pid)["items"]
        win.canvas.active = {"kind": "erase", "page": pid, "before": list(items), "changed": touched}
        if touched:
            nb.page(pid)["items"] = items[1:]                       # "one" is rubbed out, the pen still down
        other = model.open_notebook(nb.path)
        other.page(pid)["items"] = [i for i in other.page(pid)["items"] if i["id"] != "two"] + [stroke("there", y=9000)]
        other.save_page(pid)
        win._take_news()
        assert [i["id"] for i in nb.page(pid)["items"]] == (["there"] if touched else ["one", "there"])
        assert [i["id"] for i in win.canvas.active["before"]] == ["one", "there"], "what Undo goes back to"


def test_a_password_changed_elsewhere_is_asked_for_once(tmp):
    """While the question is open the save's time is over, and more news comes."""
    nb, pid = notebook(tmp, "old", password="first words")
    w = Window(nb)
    w.write(pid, stroke("mine"))
    other = model.open_notebook(nb.path)
    other.unlock("first words")
    other.change_password("other words")
    other.page(pid)["items"].append(stroke("theirs"))
    other.save_page(pid)

    def answer():                       # what the dialog's own loop does meanwhile
        w._save_due()
        if other.page(pid)["items"][-1]["id"] != "later":
            other.page(pid)["items"].append(stroke("later"))
            other.save_page(pid)
        w._files_changed([nb.own_path, nb.page_path(pid)])
        return "other words"
    asked = answering(answer, lambda: (w._files_changed([nb.own_path]), w.save_now() or 1 / 0))
    assert len(asked) == 1 and on_disk(nb, pid, "other words") == ["later", "mine", "old", "theirs"]
    assert sorted(i["id"] for i in nb.page(pid)["items"]) == ["later", "mine", "old", "theirs"] and not w.failed


def test_what_was_written_last_is_kept_without_the_new_password(tmp):
    """Nobody here knows it, or the session ends while it is asked for: whoever knows it opens the old one's strokes, too."""
    for ends in (False, True):
        nb, pid = notebook(os.path.join(str(tmp), str(ends)), "old", password="first words")
        w = Window(nb)
        w.write(pid, stroke("mine"))
        other = model.open_notebook(nb.path)
        other.unlock("first words")
        other.page(pid)["items"].append(stroke("theirs"))
        other.change_password("other words")
        answering(lambda: w.save_for_good() if ends else None, lambda: w._files_changed([nb.own_path]))     # (None: Cancel)
        assert w.nb is None and w.commits and on_disk(nb, pid, "other words") == ["mine", "old", "theirs"]


def test_a_key_that_fits_no_longer_changes_nothing(tmp):
    """In the library, the dialog for a new password is open while a pull brings another one."""
    nb, pid = notebook(tmp, "old", password="first words")
    w = Window(nb)
    w.nb, w.fill_library = None, lambda: None
    other = model.open_notebook(nb.path)
    other.unlock("first words")

    def change(*_a, **_k):
        other.change_password("other words")
        return "third words"
    was, dialogs.new_password = dialogs.new_password, change
    try:
        said = told(lambda: w.encryption(nb, "change"))
    finally:
        dialogs.new_password = was
    assert len(said) == 1 and "another computer" in said[0][1] and on_disk(nb, pid, "other words") == ["old"]
    try:
        nb.set_title("Readable")
        raise AssertionError("a title in clear")
    except ValueError:
        pass


def test_a_page_deleted_elsewhere_that_was_written_on_here_stays(tmp):
    nb, pid = notebook(tmp, "old")
    second = nb.add_page()
    third = nb.add_page()
    w = Window(nb)
    w.write(second, stroke("mine"))
    other = model.open_notebook(nb.path)
    other.delete_page(second)
    w._files_changed([nb.own_path])
    assert w.save_now()
    assert model.open_notebook(nb.path).page_ids == [pid, second, third] and on_disk(nb, second) == ["mine"]


def test_a_notebook_deleted_elsewhere_comes_back_whole(tmp):
    """Only the page written on had a file again, and the others were empty."""
    import shutil
    nb, pid = notebook(tmp, "old")
    second = nb.add_page()
    w = Window(nb)
    shutil.rmtree(nb.path)
    assert w.save_now() and not os.path.exists(nb.path), "nothing was written: it is not brought back"
    w.write(second, stroke("mine"))
    assert w.save_now()
    assert on_disk(nb, pid) == ["old"] and on_disk(nb, second) == ["mine"]


def test_a_file_damaged_by_somebody_is_kept_beside_the_whole_one(tmp):
    for name in ("notebook.json", "page"):
        nb, pid = notebook(os.path.join(str(tmp), name), "old")
        w = Window(nb)
        w.write(pid, stroke("mine"))
        path = nb.own_path if name == "notebook.json" else nb.page_path(pid)
        with open(path, "w", encoding="utf-8") as f:
            f.write("<<<<<<< HEAD\n")
        assert w.save_now() and on_disk(nb, pid) == ["mine", "old"], w.failed
        aside, = [n for n in os.listdir(os.path.dirname(path)) if ".damaged-" in n]
        with open(os.path.join(os.path.dirname(path), aside), encoding="utf-8") as f:
            assert f.read() == "<<<<<<< HEAD\n"


def test_another_program_writes_while_the_disk_is_waited_for(tmp):
    """Somebody's own `git pull` does not wait its turn: seen at the last moment, merged, written again."""
    nb, pid = notebook(tmp, "old")
    w = Window(nb)
    w.write(pid, stroke("mine"))
    real, times = os.fsync, []

    def fsync(fd):
        real(fd)
        if not times:
            times.append(1)
            other = model.open_notebook(nb.path)
            other.page(pid)["items"].append(stroke("theirs"))
            other.save_page(pid)
            other.add_page()
    os.fsync = fsync
    try:
        assert w.save_now() and not w.failed
    finally:
        os.fsync = real
    assert on_disk(nb, pid) == ["mine", "old", "theirs"] and len(model.open_notebook(nb.path).page_ids) == 2


def test_a_full_disk_is_told_and_nothing_is_half_done(tmp):
    nb, pid = notebook(tmp, "old")
    second = nb.add_page()
    w = Window(nb)
    real = os.fsync

    def full(_fd):
        raise OSError(28, "No space left on device")
    os.fsync = full
    try:
        w.write(pid, stroke("mine"))
        assert not w.save_now() and w.dirty == {pid} and len(w.failed) == 1
        w.dirty_nb = False
        said = told(lambda: (w.move_page(second, 0), nb.page(pid) and w._try("x", nb.add_page),
                             w._try("x", lambda: nb.delete_page(second)), w._try("x", lambda: nb.duplicate_page(pid)),
                             w.set_page_pattern(second, "grid"), w._try("x", lambda: nb.add_asset(b"a picture", "png"))))
        assert len(said) == 6 and all("No space" in text for _title, text in said), said
    finally:
        os.fsync = real
    assert nb.page_ids == [pid, second] and "pattern" not in nb.page(second)
    left = [n for _top, _dirs, files in os.walk(nb.path) for n in files]
    assert sorted(left) == sorted(["notebook.json", pid + ".json", second + ".json"]), left
    assert w.save_now() and on_disk(nb, pid) == ["mine", "old"]


def test_the_pen_does_not_wait_for_a_merge(tmp):
    """git has its turn: the save that is due comes back later, and what must be saved at once waits."""
    import threading
    nb, pid = notebook(tmp)
    w = Window(nb)
    w.write(pid, stroke("mine"))
    go, there = threading.Event(), threading.Event()

    def merge():
        with w.files:
            there.set()
            go.wait(5)
    other = threading.Thread(target=merge)
    other.start()
    there.wait(5)
    was, window.GLib.timeout_add = window.GLib.timeout_add, lambda ms, work: (ms, work)
    try:
        w._save_due()
        assert w.save_source == (window.TURN_MS, w._save_due) and on_disk(nb, pid) == []
    finally:
        window.GLib.timeout_add = was
    w.save_source = 0
    threading.Timer(.1, go.set).start()
    assert w.save_now() and go.is_set() and on_disk(nb, pid) == ["mine"]
    other.join()


def test_leftovers_of_a_cut_save_go(tmp):
    nb, pid = notebook(tmp, "old")
    asset = nb.add_asset(b"a picture", "png")
    old = [os.path.join(nb.path, "pages", ".kite-notes-abc"), nb.asset_path(asset) + ".part"]
    for path in old + [os.path.join(nb.path, ".kite-notes-new")]:
        open(path, "w").close()
    for path in old:
        os.utime(path, (1, 1))
    nb.sweep()
    assert not any(map(os.path.exists, old)) and os.path.exists(os.path.join(nb.path, ".kite-notes-new"))
    assert nb.asset_bytes(asset) == b"a picture" and on_disk(nb, pid) == ["old"]


def test_two_new_passwords_are_not_merged(tmp):
    """Either computer's pages would be left with a password that nothing in the notebook knows."""
    nb, _pid = notebook(tmp)
    base = json.loads(model.dumps_notebook(nb.data))
    sides = []
    for words in ("mine", "theirs"):
        one = model.create(os.path.join(str(tmp), words), "x", password=words).data
        sides.append(dict(base, encryption=one["encryption"], enc_title=one["enc_title"], title="", modified=len(sides) + 5))
    ours, theirs = sides
    for a, b in ((ours, theirs), (theirs, ours)):
        try:
            model.merge_notebook(base, a, b)
            raise AssertionError("merged")
        except model.TwoPasswords:
            pass
        assert model.merge_notebook(base, a, dict(base, title="Renamed"))["encryption"] == a["encryption"]
        # taken off here: it stays on while the other computer has written something with it, and goes otherwise
        assert model.merge_notebook(a, base, dict(a, modified=99))["encryption"] == a["encryption"]
        assert model.merge_notebook(a, dict(a, modified=99), base)["enc_title"] == a["enc_title"]
        assert "encryption" not in model.merge_notebook(a, base, a, (True, False))


def test_a_notebook_opened_while_git_writes_it(tmp):
    """Git writes its files bit by bit: half a page, or half a list of pages, is not what there is."""
    for name in ("notebook.json", "page"):
        nb, pid = notebook(os.path.join(str(tmp), name), "old")
        path = nb.own_path if name == "notebook.json" else nb.page_path(pid)
        with open(path, encoding="utf-8") as f:
            whole = f.read()
        w = Window(nb)
        w.nb, turns = None, []

        class Merging:                              # its turn is over when the file is whole
            def __enter__(self):
                turns.append(1)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(whole)

            def __exit__(self, *_why):
                pass
        w.files, w.prefs = Merging(), {}
        w.side_stack = w.main_stack = w.centre = types.SimpleNamespace(set_visible_child_name=lambda _n: None)
        w._save_prefs = w._show_mode = w._update_state = w._tell_damaged = lambda *_a: None
        w.canvas.area = types.SimpleNamespace(grab_focus=lambda: None)
        with open(path, "w", encoding="utf-8") as f:
            f.write(whole[:40])
        w.open_notebook(model.Notebook(nb.path, nb.data))
        assert w.nb is not None and turns and not w.nb.damaged and [i["id"] for i in w.nb.page(pid)["items"]] == ["old"]
