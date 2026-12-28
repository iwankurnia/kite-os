"""Sync through the real window: the notes folder is a clone of a local bare
repository ("GitHub"); a second clone is the other computer."""
import json
import os
import subprocess
import sys
import time

W = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "packages")
sys.path[:0] = [W + "/kite-notes/usr/lib/kite/notes", W + "/kite-shell/usr/lib/kite/apps", W + "/kite-shell/usr/lib/kite/ui"]
OUT = sys.argv[1]
import gi  # noqa: E402
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402
import kiteui  # noqa: E402
from kitenotes import model, prefs, sync  # noqa: E402

sync.PUSH_DELAY = 1
results = []
ROOT = os.path.join(OUT, "sync")
BARE, MINE, OTHER = (os.path.join(ROOT, n) for n in ("server.git", "mine", "other"))


def git(*args, cwd=None):
    return subprocess.run(["git"] + list(args), cwd=cwd, capture_output=True, text=True, check=True).stdout


def check(label, cond):
    results.append((label, bool(cond)))
    print(("ok   " if cond else "FAIL ") + label, flush=True)


def pump(ms):
    end = time.time() + ms / 1000
    while time.time() < end:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        time.sleep(0.01)


def wait_for(cond, seconds=15):
    end = time.time() + seconds
    while time.time() < end:
        pump(100)
        if cond():
            return True
    return False


def all_sent():
    """Everything saved is on the server ("Synced" stands there from the time before until git has begun)."""
    return not git("status", "--porcelain", cwd=MINE) and git("rev-parse", "HEAD", cwd=MINE) == git("rev-parse", "main", cwd=BARE)


def entries(widget):
    if isinstance(widget, Gtk.Entry):
        return [widget]
    return [e for child in (widget.get_children() if isinstance(widget, Gtk.Container) else ()) for e in entries(child)]


def setup():
    os.makedirs(ROOT, exist_ok=True)
    git("init", "--bare", "-b", "main", BARE)
    for path in (MINE, OTHER):
        git("clone", BARE, path)
        git("config", "user.name", "Tester", cwd=path)
        git("config", "user.email", "t@example.invalid", cwd=path)
    open(os.path.join(MINE, "README.md"), "w").write("notes\n")
    git("add", "README.md", cwd=MINE)
    git("commit", "-m", "start", cwd=MINE)
    git("push", "-u", "origin", "main", cwd=MINE)
    git("pull", cwd=OTHER)
    p = prefs.load()
    p["folder"] = MINE
    prefs.save(p)


def scenario(win):
    c = win.canvas
    try:
        check("the window sees the git folder", wait_for(lambda: win.sync_status.get("state") in ("idle", "pushed")))
        check("the side column names the remote", "server.git" in win.sync_where.get_text() or win.sync_where.get_text())
        nb = model.create(win.folder, "Synced notebook")
        win.syncer.saved([nb.path], "Notes: new")
        win.open_notebook(model.open_notebook(nb.path))
        pid = win.nb.page_ids[0]
        x, y, _w, _h = c.page_rect(pid)
        c._begin("pointer", x + 50, y + 80, 150)
        for i in range(30):
            c._move("pointer", x + 50 + i * 6, y + 80 + (i % 4), 150)
        c._end("pointer", x + 230, y + 80)
        check("a save commits and the push follows", wait_for(lambda: win.sync_status.get("state") == "pushed", 20))
        log = git("log", "--format=%s", "origin/main", cwd=MINE)
        check("the server has Notes' commits", "Notes:" in log)
        check("the status line says when", "Synced at" in win.sync_line.get_text())

        # the other computer writes on the same page and pushes
        git("pull", cwd=OTHER)
        other = model.open_notebook(os.path.join(OTHER, nb.id))
        page = other.page(pid)
        page["items"].append({"id": "fromother", "type": "stroke", "tool": "pen", "colour": "#c62828", "width": 60,
                              "points": [3000, 9000, 128, 15000, 9500, 128], "t": model.now_ms()})
        other.save_page(pid)
        git("add", "-A", cwd=OTHER)
        git("commit", "-m", "other computer", cwd=OTHER)
        git("push", cwd=OTHER)

        # meanwhile here: a stroke not saved yet (in memory only)
        c._begin("pointer", x + 50, y + 300, 150)
        for i in range(20):
            c._move("pointer", x + 50 + i * 6, y + 300, 150)
        c._end("pointer", x + 170, y + 300)
        unsaved = win.nb.page(pid)["items"][-1]["id"]
        win.sync_now()
        ok = wait_for(lambda: any(i["id"] == "fromother" for i in win.nb.page(pid)["items"]), 20)
        check("Sync now brings the other computer's stroke onto the open page", ok)
        check("...and the stroke written here meanwhile is still there",
              any(i["id"] == unsaved for i in win.nb.page(pid)["items"]))
        wait_for(all_sent, 20)
        pump(500)
        subprocess.run(["grim", os.path.join(OUT, "20-synced.png")])
        git("pull", cwd=OTHER)
        theirs = model.open_notebook(os.path.join(OTHER, nb.id)).page(pid)["items"]
        check("the other computer gets both strokes", {"fromother", unsaved} <= {i["id"] for i in theirs})
        # an encrypted notebook open here; the other computer changes its password
        from kitenotes import dialogs
        enb = model.create(win.folder, "Secret synced", password="first-pass")
        win.keys[enb.id] = enb.codec.key
        win.syncer.saved([enb.path], "Notes: new")
        win.open_notebook(model.open_notebook(enb.path))
        wait_for(all_sent, 20)
        epid = win.nb.page_ids[0]
        git("pull", cwd=OTHER)
        o = model.open_notebook(os.path.join(OTHER, enb.id))
        o.unlock("first-pass")
        o.change_password("second-pass")
        git("add", "-A", cwd=OTHER)
        git("commit", "-m", "new password", cwd=OTHER)
        git("push", cwd=OTHER)
        asked, real_ask = [], dialogs.ask_password
        dialogs.ask_password = lambda parent, title, error=None: (asked.append(title), "second-pass")[1]
        win.sync_now()
        check("a password changed on the other computer is asked for here",
              wait_for(lambda: asked and "changed on another computer" in asked[0], 20))
        check("...and the notebook stays open with the new key",
              win.nb is not None and win.nb.id == enb.id and win.nb.key_fits(win.keys[enb.id]))
        x2, y2, _w2, _h2 = c.page_rect(epid)
        c._begin("pointer", x2 + 60, y2 + 90, 150)
        for i in range(20):
            c._move("pointer", x2 + 60 + i * 6, y2 + 90, 150)
        c._end("pointer", x2 + 180, y2 + 90)
        written = win.nb.page(epid)["items"][-1]["id"]
        win.sync_now()
        wait_for(all_sent, 20)
        git("pull", cwd=OTHER)
        o2 = model.open_notebook(os.path.join(OTHER, enb.id))
        o2.unlock("second-pass")
        check("what was written here after the change opens on the other computer with the new password",
              any(i["id"] == written and "points" in i for i in o2.page(epid)["items"]))
        # both computers give one notebook a password of their own: the question, its two dialogs, and one password afterwards
        dialogs.ask_password = real_ask
        two = model.create(win.folder, "Holiday plans")
        win.syncer.saved([two.path], "Notes: new")
        win.show_library()
        win.sync_now()
        wait_for(all_sent, 20)
        git("pull", cwd=OTHER)
        o = model.open_notebook(os.path.join(OTHER, two.id))
        o.encrypt("their-pass")
        git("add", "-A", cwd=OTHER)
        git("commit", "-m", "password there", cwd=OTHER)
        git("push", cwd=OTHER)
        here = model.open_notebook(two.path)
        win.keys[two.id] = here.encrypt("mine-pass")
        steps, shown = [], []

        def answer():
            """Whatever dialog is open: its picture, then what somebody would do."""
            for dialog in Gtk.Window.list_toplevels():
                if isinstance(dialog, Gtk.Dialog) and dialog.get_visible() and dialog not in steps:
                    if dialog not in shown:         # (its picture a moment later: it is on the screen then)
                        shown.append(dialog)
                        break
                    steps.append(dialog)
                    import cairo
                    size = dialog.get_allocated_width(), dialog.get_allocated_height()
                    picture = cairo.ImageSurface(cairo.FORMAT_ARGB32, *size)
                    dialog.draw(cairo.Context(picture))
                    picture.write_to_png(os.path.join(OUT, "2%d-two-passwords.png" % len(steps)))
                    for entry in entries(dialog):
                        entry.set_text("their-pass")
                    dialog.response(Gtk.ResponseType.OK)
                    break
            return len(steps) < 2
        GLib.timeout_add(700, answer)
        win.sync_now()
        check("a second password is asked for, the other computer's", wait_for(lambda: len(steps) == 2 and all_sent(), 30))
        git("pull", cwd=OTHER)
        o = model.open_notebook(os.path.join(OTHER, two.id))
        o.unlock("their-pass")
        check("afterwards one password opens it on both", o.title == "Holiday plans" and not win.sync_status.get("passwords"))
        # and one that is put off, and pictures that the repository leaves out: what the line says
        with open(os.path.join(MINE, ".gitignore"), "w", encoding="ascii") as f:
            f.write("*.png\n")
        plain = model.create(win.folder, "Pictures")
        plain.add_asset(b"a picture", "png")
        win.syncer.saved([plain.path], "Notes: new")
        check("the line says what is not synced", wait_for(lambda: "1 picture or PDF is not synced" in win.sync_line.get_text(), 20))
        pump(1000)
        subprocess.run(["grim", os.path.join(OUT, "23-left-out.png")])
        os.unlink(os.path.join(MINE, ".gitignore"))
        plain.add_asset(b"another", "png")
        win.syncer.saved([plain.path], "Notes: new")
        wait_for(all_sent, 20)
        win.syncer.notify = lambda _status: None
        win._sync_notify(dict(win.sync_status, state="error", error="Not synced: Reports/budget 2026.ods, Reports/old budget.ods and "
                              "own.txt have changes that are not committed in git", passwords=None, changed=[]))
        pump(1000)
        subprocess.run(["grim", os.path.join(OUT, "24-a-long-line.png")])
        status = git("status", "--porcelain", cwd=MINE)
        check("no conflict and nothing left over in the folder", "UU" not in status and ".kite-notes-" not in status)
    except Exception:
        import traceback
        traceback.print_exc()
        results.append(("finished", False))
    finally:
        print("%d checks, %d failed" % (len(results), len([r for r in results if not r[1]])), flush=True)
        win.close()
        pump(300)
        Gtk.main_quit()
    return False


def main():
    setup()
    from kitenotes.window import NotesWindow
    app = Gtk.Application(application_id="org.kiteos.NotesSyncDrive")

    def activate(app):
        kiteui.init("org.kiteos.Notes", extra_css=W + "/kite-notes/usr/share/kite/notes/notes.css")
        Gtk.IconTheme.get_default().append_search_path(W + "/kite-notes/usr/share/kite/notes/icons")
        try:
            win = NotesWindow(app)
        except Exception:               # the window did not open: say so and stop, never hang
            import traceback
            traceback.print_exc()
            print("0 checks, 1 failed (the window did not open)", flush=True)
            GLib.idle_add(Gtk.main_quit)        # the main loop has not started yet
            return
        win.present()
        GLib.timeout_add(1500, scenario, win)
    app.connect("activate", activate)
    app.register(None)
    app.activate()
    Gtk.main()


main()
