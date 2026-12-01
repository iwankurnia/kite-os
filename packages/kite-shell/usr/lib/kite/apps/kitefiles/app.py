"""The Gtk.Application: org.kiteos.Files, one process for all windows, gone
when the last window closes (no background service)."""
import os
import signal

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

import kiteui  # noqa: E402

from .clipboard import Clipboard  # noqa: E402

CSS = os.environ.get("KITE_FILES_CSS", "/usr/share/kite/apps/files.css")
USAGE = """Usage: kite-files [FOLDER|FILE|URI ...]

KiteOS Files, the file manager. Opens a window on each FOLDER (your home
folder when none is given). A FILE opens its folder with the file selected.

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
            path = f.get_path()
            if path is None:
                uri = f.get_uri()
                win = self.open_window(None)
                win.sidebar._mount_uri(uri)
                continue
            self.open_window(path)

    def open_window(self, location):
        from .window import FilesWindow
        select = None
        if location and os.path.lexists(location) and not os.path.isdir(location):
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
        if "://" in a:
            fixed.append(a)
        else:
            fixed.append(os.path.abspath(os.path.expanduser(a)))
    app = FilesApp()
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, lambda: (app.quit(), False)[1])
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, lambda: (app.quit(), False)[1])
    return app.run(fixed)

