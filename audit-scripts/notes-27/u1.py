"""The real window (Xvfb), a pull that lands in the middle of a gesture. u1.py  (OLD26=1: v2026.12.26)"""
import os, sys, tempfile
SB = tempfile.mkdtemp(prefix="u1-"); 
for v, s in (("HOME","home"),("XDG_CONFIG_HOME","home/.config"),("XDG_DATA_HOME","home/.local/share"),("XDG_CACHE_HOME","home/.cache"),("XDG_RUNTIME_DIR","run")):
    os.environ[v] = os.path.join(SB, s); os.makedirs(os.environ[v], exist_ok=True)
os.chmod(SB + "/run", 0o700); os.environ["GIT_CONFIG_GLOBAL"] = SB + "/home/.gitconfig"; os.environ["KITE_NOTES_INPUTS"] = "touch,pen"
src = open("/w/tests/notes-ui/drive_sync.py").read()
src = src.replace('W = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "packages")', 'W = "/w/packages"')
if os.environ.get("OLD26"): src = src.replace('W + "/kite-notes/usr/lib', '"/keep/old26/packages/kite-notes/usr/lib')
a, b = src.index("def scenario(win):"), src.index("def main():")
sys.argv = [sys.argv[0], SB]
new = '''
def scenario(win):
    try: play(win)
    except Exception:
        import traceback; traceback.print_exc()
    finally:
        print("done", flush=True); win.destroy(); Gtk.main_quit()
    return False
S = lambda n, x, y: {"id": n, "type": "stroke", "tool": "pen", "colour": "#c62828", "width": 60, "points": [v for i in range(40) for v in (x + 60 * i, y, 128)], "t": model.now_ms()}
def there(nb_id, pid, f=OTHER): return [i["id"] for i in model.open_notebook(os.path.join(f, nb_id)).page(pid)["items"]]
def push_other(msg):
    git("add", "-A", cwd=OTHER); git("commit", "-m", msg, cwd=OTHER); git("push", cwd=OTHER)
def play(win):
    c = win.canvas; wait_for(lambda: win.sync_status.get("state") in ("idle", "pushed"))
    nb = model.create(win.folder, "Synced"); pid = nb.page_ids[0]; nb.page(pid)["items"] = [S("one", 1000, 3000), S("two", 1000, 6000)]; nb.save_page(pid)
    win.syncer.saved([nb.path], "Notes: new"); win.open_notebook(model.open_notebook(nb.path)); wait_for(all_sent, 20)
    git("pull", cwd=OTHER); o = model.open_notebook(os.path.join(OTHER, nb.id)); o.page(pid)["items"].append(S("fromother", 1000, 12000)); o.save_page(pid); push_other("x")
    # rubbing out "one" with the pen's eraser; the pull lands before the pen is lifted
    ux, uy = 2000, 3000; vx, vy = c.to_view(pid, ux, uy)
    c._begin("pointer", vx, vy - 40, 150, True); c._move("pointer", vx, vy, 150); print("erased:", [i["id"] for i in win.nb.page(pid)["items"]], c.active["changed"])
    win.syncer.pull(); print("came:", wait_for(lambda: "fromother" in [i["id"] for i in win.nb.page(pid)["items"]], 15))
    c._move("pointer", vx + 5, vy, 150); c._end("pointer", vx + 5, vy); pump(300)
    print("after the gesture:", [i["id"] for i in win.nb.page(pid)["items"]])
    c.undo(); print("after Undo:", [i["id"] for i in win.nb.page(pid)["items"]])
    pump(2000); wait_for(all_sent, 20); git("pull", cwd=OTHER); print("ERASER+UNDO: the other computer has now", there(nb.id, pid))
    # typing in a text box while a stroke comes from there
    git("pull", cwd=OTHER); o = model.open_notebook(os.path.join(OTHER, nb.id)); 
    item = {"id": "box", "type": "text", "x": 2000, "y": 15000, "w": 8000, "text": "", "size": 120, "bold": False, "colour": "#000000", "t": model.now_ms()}
    c.start_text(pid, item, True); pump(300); buf = c.editor.get_buffer(); buf.insert_at_cursor("Dear Anna, I am"); pump(200)
    o.page(pid)["items"].append(S("second", 1000, 20000)); o.save_page(pid); push_other("y"); win.syncer.pull()
    wait_for(lambda: "second" in [i["id"] for i in win.nb.page(pid)["items"]], 15); print("TYPING: the box is still open:", c.editing is not None, "| on the page:", [i.get("text") for i in win.nb.page(pid)["items"] if i["type"] == "text"], "| focus:", type(win.get_focus()).__name__)
    wait_for(all_sent, 20); pump(1500)
    # the page somebody is drawing on is deleted there: the stroke in the making
    if not os.environ.get("OLD26"):
        second = win.nb.add_page(); win._pages_changed(second); wait_for(all_sent, 20); pump(1500)
        git("pull", cwd=OTHER); o = model.open_notebook(os.path.join(OTHER, nb.id)); o.delete_page(second); push_other("del")
        x, y, w, h = c.page_rect(second); c._begin("pointer", x + 40, y + 40, 150)
        for i in range(20): c._move("pointer", x + 40 + 6 * i, y + 40, 150)
        win.syncer.pull(); print("deleted here:", wait_for(lambda: second not in win.nb.page_ids, 15)); c._end("pointer", x + 160, y + 40)
        pump(2500); print("DRAWN ON A PAGE DELETED THERE:", win.nb.page_ids.count(second), "still in memory:", len(win.nb.page(second)["items"]), "dirty", win.dirty)

'''
exec(compile(src[:a] + new + src[b:], "drive", "exec"))
