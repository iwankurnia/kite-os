"""A finger's touch that the compositor takes back (its edge swipe, a hold
that becomes the right click) ends what it began, in the views with press
handlers of their own (found on the desktop, 2026-12-23, then looked for
everywhere): Preview's picture and PDF page, KiteOS Phone's key editor.

GDK hands a cancel only to a window with TOUCH_MASK (a GTK gesture on the
widget sets it, add_events otherwise), and a GtkGestureDrag ends a cancelled
drag with "drag-end", as a lift does. No screen: the handlers are called with
events made here, and the wiring is read from the source."""
import ast
import os
import sys
from types import SimpleNamespace as NS

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
PREVIEW = os.path.join(ROOT, "packages", "kite-shell", "usr", "lib", "kite", "apps", "kite-preview")
PHONE = os.path.join(ROOT, "packages", "kite-phone", "usr", "lib", "kite", "phone")
EDITOR = os.path.join(PHONE, "kitephone", "client", "editor.py")

gi = pytest.importorskip("gi")
try:
    gi.require_version("Gdk", "3.0")
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk
except (ImportError, ValueError):
    pytest.skip("GTK 3 is not there", allow_module_level=True)

CANCEL = NS(type=Gdk.EventType.TOUCH_CANCEL)
BEGIN = NS(type=Gdk.EventType.TOUCH_BEGIN)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def method(cls, name):
    """The method NAME of Preview's class CLS (made inside make_app())."""
    for node in ast.walk(ast.parse(read(PREVIEW))):
        if isinstance(node, ast.ClassDef) and node.name == cls:
            for f in node.body:
                if isinstance(f, ast.FunctionDef) and f.name == name:
                    space = {"Gdk": Gdk}
                    exec(compile(ast.Module([f], []), PREVIEW, "exec"), space)
                    return space[name]
    raise AssertionError("no %s.%s" % (cls, name))


def test_preview_picture_keeps_nothing_of_a_cancelled_drag():
    cancelled = method("ImageView", "_cancelled")
    view = NS(drag_mode="shape", draft={"kind": "pen"}, win=NS(selection=None))
    cancelled(view)
    assert view.drag_mode is None and view.draft is None        # drag-end, next, adds no mark
    view = NS(drag_mode="new-selection", draft=None, before=(1, 2, 3, 4), win=NS(selection=(0, 0, 30, 9)))
    cancelled(view)
    assert view.win.selection == (1, 2, 3, 4)
    view = NS(drag_mode=("handle", "se", (5, 6, 7, 8)), draft=None, win=NS(selection=(5, 6, 40, 40)))
    cancelled(view)
    assert view.win.selection == (5, 6, 7, 8) and view.drag_mode is None
    assert 'self.drag.connect("cancel", self._cancelled)' in read(PREVIEW)


def test_preview_pdf_page_lets_go_of_a_cancelled_press():
    touch = method("PdfView", "_touch")
    win = NS(text_selection="new")
    win.set_text_selection = lambda s: setattr(win, "text_selection", s)
    view = NS(press=(0, (1, 1)), before="old", win=win)
    assert touch(view, None, BEGIN) is False and view.press is not None
    assert touch(view, None, CANCEL) is False
    assert view.press is None and win.text_selection == "old"
    win.text_selection = "kept"
    touch(view, None, CANCEL)                                   # nothing pressed: nothing changes
    assert win.text_selection == "kept"
    source = read(PREVIEW)
    pdf = source[source.index("class PdfView("):source.index("class Sidebar(")]
    assert "Gdk.EventMask.TOUCH_MASK" in pdf and 'self.area.connect("touch-event", self._touch)' in pdf


def key_editor():
    sys.path.insert(0, PHONE)
    from kitephone.client import editor, keymap as km
    e = editor.KeyEditor.__new__(editor.KeyEditor)
    e.keymap = km.Keymap(bindings=[km.Binding.swipe(30, (0.5, 0.5), (0.6, 0.6))])
    e.canvas = NS(queue_draw=lambda: None)
    e.picture_rect = lambda: (0, 0, 1000, 1000)
    e.hit = lambda x, y: (0, "at") if x == 500 else None
    e.mode, e.step = "tap", ("pick",)
    e.moving = e.before = e.drag_start = e.drag_now = e.record_start = None
    e.recorded, e.record_path = [], []
    return e


def event(x, y, t=0, kind=Gdk.EventType.BUTTON_PRESS):
    return NS(x=x, y=y, time=t, button=1, type=kind, state=Gdk.ModifierType.BUTTON1_MASK)


def test_key_editor_puts_the_key_back():
    e = key_editor()
    b = e.keymap.bindings[0]
    e.on_press(None, event(500, 500))
    e.on_motion(None, event(530, 500))
    assert b.at.x == pytest.approx(0.53)
    e.on_touch(None, CANCEL)
    assert (b.at.x, b.to.x) == (0.5, 0.6) and e.moving is None
    e.on_motion(None, event(900, 900))                          # the mouse, later, takes nothing along
    assert b.at.x == 0.5
    e.on_press(None, event(500, 500))
    e.on_motion(None, event(530, 500))
    e.on_release(None, event(530, 500))
    e.on_touch(None, CANCEL)                                    # lifted before: the key stays there
    assert b.at.x == pytest.approx(0.53)


def test_key_editor_drops_a_half_recorded_touch():
    e = key_editor()
    e.mode, e.step = "macro", ("recording", 32)
    e.on_press(None, event(100, 100, 0))
    e.on_touch(None, CANCEL)
    assert e.recorded == [] and e.record_path == [] and e.record_start is None
    e.on_press(None, event(100, 100, 1000))
    e.on_release(None, event(100, 100, 1100))
    e.on_press(None, event(200, 200, 2000))
    e.on_motion(None, event(260, 200, 2100))
    e.on_touch(None, CANCEL)
    assert [s.phase for s in e.recorded] == ["down", "up"] and len(e.record_path) == 2
    e.mode, e.step = "joystick", ("pick",)
    e.on_press(None, event(100, 100))
    e.on_touch(None, CANCEL)
    assert e.drag_start is None and e.drag_now is None


def test_key_editor_asks_for_touch_events():
    source = read(EDITOR)
    mask = source[source.index("self.canvas.add_events("):source.index('self.canvas.connect("draw"')]
    assert "Gdk.EventMask.TOUCH_MASK" in mask and 'self.canvas.connect("touch-event", self.on_touch)' in source
