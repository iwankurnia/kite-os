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
    n = 0
    for mode in ("partial", "whole"):
        for end in ("undo", "cancel", "save+undo", "save+cancel", "moved there+undo", "two pulls+undo", "undo+redo"):
            n += 1; c.prefs["eraser"]["mode"] = mode; pid = win.nb.add_page(items=[S("one", 1000, 3000), S("two", 1000, 6000)]); win._pages_changed(pid); win.save_now(); wait_for(all_sent, 20); pump(300); wait_for(all_sent, 20)
            git("pull", cwd=OTHER); o = model.open_notebook(os.path.join(OTHER, nb.id)); o.page(pid)["items"].append(S("fromother", 1000, 12000))
            if "moved" in end: o.page(pid)["items"][0] = dict(o.page(pid)["items"][0], colour="#00ff00", t=model.now_ms() + 50)
            o.save_page(pid); push_other("x%d" % n)
            c.scroll_to_page(pid) if hasattr(c, "scroll_to_page") else None; pump(200); vx, vy = c.to_view(pid, 2000, 3000)
            c._begin("pointer", vx, vy - 40, 150, True); c._move("pointer", vx, vy, 150); did = bool(c.active and c.active["changed"])
            if "save" in end: win.dirty.add(pid); win.save_now(); pump(400)
            win.syncer.pull(); came = wait_for(lambda: "fromother" in [i["id"] for i in win.nb.page(pid)["items"]], 15)
            if "two" in end: o.page(pid)["items"].append(S("later", 1000, 15000)); o.save_page(pid); git("pull", "--rebase", cwd=OTHER, check=False) if 0 else None; push_other("z"); win.syncer.pull(); wait_for(lambda: "later" in [i["id"] for i in win.nb.page(pid)["items"]], 15)
            c._move("pointer", vx + 5, vy, 150); mid = len(win.nb.page(pid)["items"])
            if "cancel" in end: c._cancel()
            else:
                c._end("pointer", vx + 5, vy); pump(200); c.undo()
                if "redo" in end: c.redo()
            pump(1500); wait_for(all_sent, 20); git("pull", cwd=OTHER); here, far = [i["id"] for i in win.nb.page(pid)["items"]], there(nb.id, pid)
            want = {"two", "fromother"} | ({"later"} if "two" in end else set()) | (set() if "redo" in end else {"one"})
            print("OK " if want <= set(here) and set(here) == set(far) and len(here) == len(set(here)) and (len(here) == len(want) or "redo" in end) else "BAD", mode, end, "erased", did, "came", came, "during", mid, "here", here, "there", far if far != here else "same", flush=True)
'''
exec(compile(src[:a] + new + src[b:], "drive", "exec"))
