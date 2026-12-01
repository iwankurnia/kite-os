"""The Gtk.Application: org.kiteos.Files, one process for all windows, gone
when the last window closes (no background service)."""
import faulthandler
import os
import signal

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

import kiteui  # noqa: E402

from . import places  # noqa: E402
from .clipboard import Clipboard  # noqa: E402

CSS = os.environ.get("KITE_FILES_CSS", "/usr/share/kite/apps/files.css")
USAGE = """Usage: kite-files [FOLDER|FILE|URI ...]

KiteOS Files, the file manager. Opens a window on each FOLDER (your home
folder when none is given). A FILE opens its folder with the file selected.
computer:/// opens Computer (your folders and drives), trash:/// the Trash,
recent:/// the files you opened lately.

  -h, --help     show this help
  --new-window   always open a new window (the default)
"""


class FilesApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="org.kiteos.Files",
                         flags=Gio.ApplicationFlags.HANDLES_OPEN)
        self.clipboard = None
        nw = Gio.SimpleAction.new("new-window", None)
        nw.connect("activate", lambda *_: self.open_window(None))
        self.add_action(nw)

    def do_startup(self):
        Gtk.Application.do_startup(self)
        kiteui.init("kite-files", CSS)
        self.clipboard = Clipboard()

    def do_activate(self):
        self.open_window(None)

    def do_open(self, files, _n, _hint):
        for f in files:
            special = places.special_location(f.get_uri())
            if special:
                self.open_window(special)
                continue
            path = f.get_path()
            if path is None:
                uri = f.get_uri()
                win = self.open_window(None)
                win.sidebar._mount_uri(uri)
                continue
            self.open_window(path)

    def stop_now(self):
        """SIGTERM: stop running copies (each removes its temporary file),
        close every window and dialog (also one inside a nested run loop),
        then quit; at most about 3 seconds."""
        windows = [w for w in self.get_windows() if hasattr(w, "jobs")]
        for w in windows:
            w.jobs.cancel_all()
        # Answer every open question with "cancel" (a copy waiting on a clash
        # then stops and cleans up; a nested run loop returns).
        for top in Gtk.Window.list_toplevels():
            if isinstance(top, Gtk.Dialog):
                top.response(Gtk.ResponseType.DELETE_EVENT)
        state = {"left": 30}

        def finish():
            state["left"] -= 1
            if state["left"] > 0 and any(w.jobs.busy() for w in windows):
                return True
            for top in Gtk.Window.list_toplevels():
                top.destroy()
            self.quit()
            return False
        GLib.timeout_add(100, finish)

    def open_window(self, location):
        from .window import FilesWindow
        select = None
        if location and location not in places.SPECIAL and os.path.lexists(location) and not os.path.isdir(location):
            select = [location]
            location = os.path.dirname(location)
        win = FilesWindow(self, location, select)
        win.present()
        return win


def main(argv):
    args = argv[1:]
    if any(a in ("-h", "--help") for a in args):
        print(USAGE, end="")
        return 0
    args = [a for a in args if a != "--new-window"]
    # Paths relative to where we were started, before GApplication sees them.
    fixed = [argv[0]]
    for a in args:
        special = places.special_location(a)
        if special:
            fixed.append(special + "///")           # computer: -> computer:/// (a URI GApplication keeps)
        elif "://" in a:
            fixed.append(a)
        else:
            fixed.append(os.path.abspath(os.path.expanduser(a)))
    app = FilesApp()
    # `kill -USR2 PID` prints every thread's Python stack to stderr (the
    # session log): how a hang is found on a real computer. Costs nothing.
    faulthandler.register(signal.SIGUSR2, all_threads=True)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, lambda: (app.stop_now(), False)[1])
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, lambda: (app.stop_now(), False)[1])
    return app.run(fixed)

