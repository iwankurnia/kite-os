import sys, os
from base import *
sys.path[:0] = [TREE + "/packages/kite-shell/usr/lib/kite/apps", TREE + "/packages/kite-shell/usr/lib/kite/ui"]
import gi; gi.require_version("Gtk","3.0")
from gi.repository import GLib, Gtk, Gdk
import kiteui
from kitenotes import prefs
def pump(ms):
    end=time.time()+ms/1000
    while time.time()<end:
        while Gtk.events_pending(): Gtk.main_iteration_do(False)
        time.sleep(.005)
def shot(win, name):
    pump(300); g=win.get_window(); Gdk.pixbuf_get_from_window(g,0,0,g.get_width(),g.get_height()).savev("/out/log/"+name+".png","png",[],[])
def start(folder):
    p=prefs.load(); p["folder"]=folder; prefs.save(p)
    win=window.NotesWindow(); win.set_default_size(1100,700); win.show_all() if not win.get_visible() else None; win.present(); pump(1500); return win
W = TREE + "/packages"
def run(folder, f):
    app = Gtk.Application(application_id="org.kiteos.A26")
    def act(app):
        kiteui.init("org.kiteos.Notes", extra_css=W+"/kite-notes/usr/share/kite/notes/notes.css")
        p=prefs.load(); p["folder"]=folder; prefs.save(p)
        win=window.NotesWindow(app); win.present(); GLib.timeout_add(1500, go, win)
    def go(win):
        try: f(win)
        except Exception: traceback.print_exc()
        sys.stdout.flush(); os._exit(0)
    app.connect("activate", act); app.register(None); app.activate(); Gtk.main()
