"""kiteshell.mica: the desktop's wallpaper, frosted, under KiteOS Phone's
column (owner, 2026-12-12: "for kite-phone use the blur from wallpaper one").
No compositor, no screen: the picture's size, the blur, the cache key, where
a window lies on its output, and the phone app's use of it.

Runs with pytest or plain python (python3 tests/shell/test_mica.py)."""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
SHELL = os.path.join(REPO, "packages", "kite-shell", "usr", "lib", "kite", "shell")
PHONE = os.path.join(REPO, "packages", "kite-phone", "usr", "lib", "kite", "phone", "kite-phone")
sys.path.insert(0, SHELL)

from gi.repository import GLib  # noqa: E402  (here, as in every app: two threads must not be the first to ask for it)
from kiteshell import mica  # noqa: E402


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def test_worked_out_small():
    assert mica.small_size(1536, 864) == (213, 120)
    assert mica.small_size(1920, 1080) == (213, 120)
    assert mica.small_size(200, 100) == (200, 100)        # never enlarged


def test_frost_blurs_and_keeps_colour():
    """A sharp black and white edge comes out as a ramp; a flat colour stays
    (more saturated, never shifted to another hue)."""
    width, height = 40, 10
    data = bytearray()
    for _y in range(height):
        for x in range(width):
            v = 0 if x < width // 2 else 255
            data += bytes((v, v, v, 255))
    out = mica.frost(bytes(data), width, height, 3.0)
    row = [out[(5 * width + x) * 4] for x in range(width)]
    assert row[0] < 20 and row[-1] > 235, row
    assert len([v for v in row if 20 <= v <= 235]) >= 6, row
    flat = mica.frost(bytes((40, 120, 200, 255)) * (8 * 8), 8, 8, 2.0)   # BGRx: an orange
    b, g, r = flat[0], flat[1], flat[2]
    assert r > g > b, (b, g, r)                          # still the same orange ...
    assert r >= 200 and b <= 40, (b, g, r)               # ... a touch more colourful


def test_the_frost_is_even_up_to_the_edges():
    """1366 x 768 held upright: rounding left a part of the last row free, and the blur drew a dark foot."""
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "grey.png")
        grey = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 320, 180)
        grey.fill(0xc0c0c0ff)
        grey.savev(path, "png", [], [])
        for width, height in ((768, 1366), (360, 740), (1366, 768)):
            data = bytes(mica.make(path, "fill", width, height).get_data())
            assert min(data[0::4]) >= 190, (width, height, min(data[0::4]))


def test_title_bars_and_columns_look_as_windows_settings_does():
    """Settings on Windows 11 26H2, in front, over one wallpaper: the title bar
    lay over its (76, 154, 204), the side column over its (72, 56, 51)."""
    seen = {("light", (76, 154, 204)): (0xED, 0xF5, 0xF9), ("light", (72, 56, 51)): (0xF7, 0xF1, 0xEF),
            ("dark", (76, 154, 204)): (0x1A, 0x22, 0x27), ("dark", (72, 56, 51)): (0x22, 0x1F, 0x1E)}
    for (scheme, (r, g, b)), want in seen.items():
        level, opacity = mica.LEVELS[scheme]
        blue, green, red, _x = mica.at_level(bytes((b, g, r, 255)), level)
        made = [level * opacity + c * (1 - opacity) for c in (red, green, blue)]
        assert max(abs(a - c) for a, c in zip(made, want)) <= 2, (scheme, made, want)


def test_the_level_is_the_same_whatever_the_wallpaper():
    pixels = bytes((0, 0, 0, 255, 255, 255, 255, 255, 40, 120, 200, 255, 255, 0, 0, 255))
    for level in (32, 243):
        out = mica.at_level(pixels, level)
        assert len(out) == len(pixels) and out[3::4] == pixels[3::4]
        for i in range(0, len(out), 4):
            assert abs(0.11 * out[i] + 0.59 * out[i + 1] + 0.30 * out[i + 2] - level) <= 1.5
        assert out[0] == out[1] == out[2] == level         # black and white have no colour to show


def test_a_picture_per_lightness_is_kept():
    keep = dict(mica._frosted)
    try:
        mica._frosted.clear()
        for key in ("a", "a-light", "a-dark", "b-light"):
            mica._keep(key, 100, 50, object())
        assert {k[0] for k in mica._frosted} == {"a", "a-dark", "b-light"}     # a new wallpaper takes the old one's place
    finally:
        mica._frosted.clear()
        mica._frosted.update(keep)


def test_picture_key_follows_the_file_and_fit():
    with tempfile.NamedTemporaryFile(suffix=".jpg") as f:
        a = mica.picture_key(f.name, "fill")
        assert a == mica.picture_key(f.name, "fill")
        assert a != mica.picture_key(f.name, "fit")
        f.write(b"x")
        f.flush()
        os.utime(f.name, ns=(1, 1))
        assert a != mica.picture_key(f.name, "fill")


class FakeWindow:
    def __init__(self, title="Phone"):
        self.title = title

    def get_title(self):
        return self.title


def follow_for(view, output):
    f = mica.Follow.__new__(mica.Follow)
    f.window, f.changed, f.watch, f.ids = FakeWindow(), None, None, []
    f.drag_watch, f.dragged = None, None
    f.view, f.output = view, output
    f.outputs = {output[0]: output} if output else {}
    return f


def test_origin_is_the_window_corner_on_its_desktop():
    """The compositor's geometry (no shadow), never its bbox: seen on the
    Chromebook, a restarted Phone window at (173, 74) had its bbox at (424, 74)
    and then (23, 441) while it opened."""
    out = ("eDP-1", 1536, 864)
    f = follow_for({"geometry": {"x": 173, "y": 74}, "bbox": {"x": 23, "y": 441}}, out)
    assert f.origin() == (173, 74)
    # off the left edge (seen dragging the Phone window: x -117): it keeps its
    # place, never wrapped to the screen's right side
    f = follow_for({"geometry": {"x": -117, "y": 40, "width": 1202, "height": 676}}, out)
    assert f.origin() == (-117, 40)
    f = follow_for({"geometry": {"x": 1536 + 200, "y": 40, "width": 600, "height": 400}}, out)
    assert f.origin() == (200, 40)                        # on the next desktop
    f = follow_for({"geometry": {"x": -1536 + 10, "y": 40, "width": 600, "height": 400}}, out)
    assert f.origin() == (10, 40)                         # on the one before
    assert follow_for(None, out).origin() is None
    assert follow_for({"geometry": {}}, None).origin() is None


def test_a_drag_report_moves_the_picture_with_the_window():
    """Wayfire moves a dragged window only at the drop; kite-place's
    drag-watch reports where it is drawn meanwhile (plug-ins 0.5.25)."""
    calls = []
    out = ("eDP-1", 1536, 864)
    f = follow_for({"id": 7, "geometry": {"x": 100, "y": 50, "width": 1202, "height": 676}}, out)
    f.changed = lambda: calls.append(f.origin())
    f.refresh = lambda: None
    f.on_drag({"event": "view-drag", "view-id": 8, "x": 1, "y": 1})      # another window
    assert calls == [] and f.origin() == (100, 50)
    f.on_drag({"event": "view-drag", "view-id": 7, "x": 300, "y": 220})
    assert calls == [(300, 220)]
    f.on_drag({"event": "view-drag", "view-id": 7, "x": -40, "y": 230})
    assert f.origin() == (-40, 230)                       # partly off the left edge
    f.on_drag({"event": "view-drag-done", "view-id": 7})
    assert f.dragged is None and f.origin() == (100, 50)  # its geometry again (moved by then)


def test_a_drag_over_another_screen_shows_that_screens_wallpaper():
    f = follow_for({"id": 7, "geometry": {"x": 100, "y": 50, "width": 600, "height": 400}}, ("eDP-1", 1536, 960))
    f.outputs["HDMI-A-1"] = ("HDMI-A-1", 1920, 1080)
    f.refresh = lambda: None
    f.on_drag({"event": "view-drag", "view-id": 7, "output": "HDMI-A-1", "x": 1500, "y": 900})
    assert f.output[0] == "HDMI-A-1" and f.origin() == (1500, 900)       # low on the screen above: not wrapped


def test_kite_place_reports_drags():
    src = os.path.join(REPO, "compositor", "kite-wayfire", "src", "kite-place.cpp")
    code = read(src)
    assert 'ipc->register_method("kite-place/drag-watch", on_drag_watch);' in code
    assert "drag_helper->connect(&on_drag_motion);" in code
    assert "get_transformer<wf::move_drag::scale_around_grab_t>()" in code
    assert "if (drag_watchers.empty() || !view || !out)" in code      # nothing unless watched
    meson = read(os.path.join(REPO, "compositor", "kite-wayfire", "meson.build"))
    assert "place_args += ['-DKITE_HAVE_IPC']" in meson
    assert mica.DRAG_WATCH == "kite-place/drag-watch"


def test_a_window_is_painted_again_once_its_place_is_known():
    """Seen on 2026-12-28: a title bar painted before the compositor had said where the
    window is stayed plain, but for the part that was drawn again by itself."""
    calls = []
    f = follow_for(None, None)
    f.changed = lambda: calls.append(f.output)
    f.watch = f.drag_watch = object()               # no compositor here

    def refresh():
        f.output = ("eDP-1", 1536, 864)
    f.refresh = lambda: None
    f.start()
    assert calls == []                              # not known yet: its map event tells
    f.refresh = refresh
    f.start()
    assert calls == [("eDP-1", 1536, 864)]
    f.watch = f.drag_watch = None
    f.stop()
    assert mica._watch.callbacks == [] and mica._watch.monitors == []


def small(shade):
    import cairo
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, 4, 4)
    cr = cairo.Context(surface)
    cr.set_source_rgb(shade, shade, shade)
    cr.paint()
    return surface


class Alike:
    """PyGObject says that the queue_draw of two widgets are equal; these are, too."""

    def __init__(self, calls, name):
        self.calls, self.name = calls, name

    def __eq__(self, _other):
        return True

    __hash__ = None

    def __call__(self):
        self.calls.append(self.name)


def made_when(monkeypatch):
    """The picture is made in its thread, but only from the moment this Event is set."""
    import threading
    go = threading.Event()
    monkeypatch.setattr(mica, "make", lambda *_a: go.wait(20) and small(0.5))
    return go


def loop_until(done, seconds=5):
    import time
    end = time.monotonic() + seconds
    while not done() and time.monotonic() < end:
        GLib.MainContext.default().iteration(False)
        time.sleep(0.005)
    assert done()


def test_everybody_who_waits_for_the_picture_is_drawn(tmp_path, monkeypatch):
    """Settings on a new account: only the side column got the colour, its title bar stayed plain (audit, 2026-12-28)."""
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    monkeypatch.setattr(mica, "_frosted", {})
    monkeypatch.setattr(mica, "picture_for", lambda _name: ("/one.png", "fill"))
    go = made_when(monkeypatch)
    calls = []
    for name in ("bar", "column", "rows"):
        assert mica.frosted("o", 100, 80, ready=Alike(calls, name)) is None
    go.set()
    loop_until(lambda: len(calls) == 3)
    assert calls == ["bar", "column", "rows"]


def test_the_picture_before_stays_until_the_new_one_is_made(tmp_path, monkeypatch):
    """No plain title bar for a third of a second at each slide; but nobody who keeps what he gets is given an old one."""
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    monkeypatch.setattr(mica, "_frosted", {})
    shown = ["/one.png"]
    monkeypatch.setattr(mica, "picture_for", lambda _name: (shown[0], "fill"))
    go = made_when(monkeypatch)
    calls = []
    go.set()
    mica.frosted("o", 100, 80, ready=lambda: calls.append(1), old=True)
    loop_until(lambda: calls)
    first = mica.frosted("o", 100, 80)
    go.clear()
    shown[0] = "/two.png"
    assert mica.frosted("o", 100, 80) is None
    assert mica.frosted("o", 100, 80, ready=lambda: calls.append(2), old=True) is first
    assert mica.frosted("o", 100, 80, scheme="dark", old=True) is None      # the other lightness is no stand-in
    go.set()
    loop_until(lambda: len(calls) == 2)
    assert mica.frosted("o", 100, 80) not in (None, first)


def test_the_cache_keeps_the_newest_pictures(tmp_path, monkeypatch):
    monkeypatch.setattr(mica, "KEPT", 3)
    for n in range(6):
        (tmp_path / ("mica-%d.png" % n)).write_text("")
        os.utime(tmp_path / ("mica-%d.png" % n), (n, n))
    (tmp_path / "accent").write_text("")
    mica._tidy(str(tmp_path))
    assert sorted(os.listdir(tmp_path)) == ["accent", "mica-3.png", "mica-4.png", "mica-5.png"]


def test_windows_hear_of_a_new_wallpaper_and_of_each_slide(tmp_path, monkeypatch):
    """With an accent of one's own nothing redrew the windows: the old colour, and patches of the new one (audit, 2026-12-28)."""
    import json
    from kiteshell import shellconf, wallpaper
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    monkeypatch.setattr(shellconf, "_watch", None)
    folder = tmp_path / "config" / "kite"
    folder.mkdir(parents=True)
    (tmp_path / "run").mkdir()                                  # (the shell has not made "kite" in it yet)
    pictures = []
    for name in ("a.png", "b.png", "c \udce9.png"):            # (a name that is no UTF-8)
        pictures.append(str(tmp_path / name))
        open(pictures[-1], "w").close()

    def wallpaper_is(path):
        (folder / "desktop.json").write_text(json.dumps({"wallpaper": path}))
    wallpaper_is(pictures[0])
    (folder / "shell.ini").write_text("[kite-shell]\n")
    follows, seen = [], []
    for n in range(2):
        f = follow_for(None, None)
        f.watch = f.drag_watch = None
        f.changed = lambda n=n: seen.append(n)
        follows.append(f)
        mica.watch(f.new_picture)
    try:
        wallpaper_is(pictures[1])
        loop_until(lambda: seen == [0, 1])
        assert mica.picture_for("eDP-1")[0] == pictures[1]
        (folder / "desktop.json").write_text(json.dumps({"wallpaper": pictures[1], "icons": 1}))    # nothing to do with it
        with open(pictures[1], "w") as f:                       # Paint saves over it, and it is chosen again
            f.write("another picture")
        wallpaper_is(pictures[1])
        loop_until(lambda: seen == [0, 1] * 2)
        (folder / "shell.ini").write_text("[kite-shell]\nslideshow_folder = %s\nslideshow_minutes = 5\n" % tmp_path)
        loop_until(lambda: seen == [0, 1] * 3)
        wallpaper.note_slide(pictures[2])
        loop_until(lambda: seen == [0, 1] * 4)
        assert mica.picture_for("eDP-1")[0] == pictures[2]
        follows[0].pause()                                      # it lost the focus
        wallpaper.note_slide(pictures[0])
        loop_until(lambda: seen == [0, 1] * 4 + [1])
        (folder / "shell.ini").write_text("[kite-shell]\n")     # the slideshow is off; a file left behind says nothing
        assert mica.picture_for("eDP-1")[0] == pictures[1]
        wallpaper.note_slide(None)
        wallpaper.note_slide(None)
    finally:
        for f in follows:
            f.stop()
    assert mica._watch.monitors == [] and mica._watch.callbacks == []


def test_the_picture_before_is_what_a_title_bar_shows_and_the_cache_is_kept_small():
    text = read(os.path.join(SHELL, "kiteshell", "mica.py"))
    for name in ("paint", "paint_at"):
        body = text[text.index("def %s(" % name):]
        assert "old=True)" in body[:body.index("\ndef ")], name
    assert "old=True" not in text[text.index("def screen_surface("):]       # (that one keeps what it gets)
    assert "                _tidy(os.path.dirname(file))\n" in text


def test_the_tablets_status_bar_hears_of_a_new_wallpaper():
    text = read(os.path.join(SHELL, "kiteshell", "statusbar.py"))
    assert "            mica.watch(self.new_picture)\n" in text and "        self.follow_wallpaper()\n" in text
    assert "        mica.unwatch(self.new_picture)\n" in text


def test_the_shell_writes_each_slide_down():
    text = read(os.path.join(SHELL, "kiteshell", "wallpaper.py"))
    setup = text[text.index("    def setup_slideshow("):text.index("    def stop_slideshow(")]
    assert "note_slide(None)" in setup and "note_slide(self.slide)" in setup
    assert "note_slide(nxt)" in text[text.index("    def on_slide_frame("):]


def test_pause_keeps_the_drag_reports():
    closed = []

    class W:
        def __init__(self, name):
            self.name = name

        def close(self):
            closed.append(self.name)
    f = follow_for({"id": 7, "geometry": {"x": 0, "y": 0, "width": 10, "height": 10}}, ("o", 100, 100))
    f.watch, f.drag_watch = W("events"), W("drags")
    f.pause()
    assert closed == ["events"] and f.watch is None and f.drag_watch is not None
    f.dragged = (5, 5)
    assert f.dragging()
    f.stop()
    assert closed == ["events", "drags"] and not f.dragging()


def test_only_this_process_window_is_followed():
    f = follow_for(None, None)
    me = {"pid": os.getpid(), "type": "toplevel", "title": "Phone"}
    assert f.mine(me)
    assert not f.mine(dict(me, pid=os.getpid() + 1))
    assert not f.mine(dict(me, title="X"))               # a phone app's own window
    assert not f.mine(dict(me, type="panel"))


def test_every_kite_window_has_mica_and_phone_uses_it():
    """Owner: "now apply the same to all kite apps": kiteui.Window paints Mica
    under every title bar; side columns opt in with kiteui.mica_side."""
    ui = read(os.path.join(REPO, "packages", "kite-shell", "usr", "lib", "kite", "ui", "kiteui.py"))
    assert "        self._mica_setup()\n" in ui
    assert 'self.header.connect("draw", self._draw_header)' in ui
    assert "Gtk.STYLE_PROVIDER_PRIORITY_USER + 5" in ui and "headerbar.kite-header.kite-mica" in ui
    # the wallpaper's colour, then the bar's own at Windows' strength; none of it with high contrast
    assert "_paint_mica(cr, header, self, colour)" in ui and "_paint_mica(cr, widget, win, colour)" in ui
    assert "if win.mica_now() and not _high_contrast(widget):" in ui
    assert "_mica_lib().paint(cr, widget, win._mica_follow, scheme)" in ui      # at the lightness of the bar's own colour
    assert ".kite-window .kite-mica-side { background-color: transparent; }" in ui
    # the bar's own colour: the tab row's in a tabbed window, dark in dark mode
    assert 'name = ("kite_dark_" if dark else "kite_") + ("tabbar" if tabbed else "page")' in ui
    # only focused or dragged (the compositor's drag takes the focus)
    assert "return f is not None and (self.is_active() or f.dragging())" in ui
    assert "self._mica_follow.pause()" in ui
    code = read(PHONE)
    assert "self.side = kiteui.mica_side(side)" in code
    assert "draw_header" not in code and "mica.Follow" not in code     # kiteui's now
    assert ".kite-phone-side { background-color: alpha(mix(@theme_bg_color, @theme_fg_color, 0.03), 0.90);" in code
    # no empty notice strip above it: the notice boxes hide while empty
    assert 'box.connect("remove", lambda b, _child: b.set_visible(bool(b.get_children())))' in code
    assert "self.other_box.show_all()" not in code      # show_all skips a no-show-all box


def test_app_side_columns_opt_in():
    usr = os.path.join(REPO, "packages", "kite-shell", "usr")
    for path, css, rule in (
            ("lib/kite/apps/kitefiles/sidebar.py", "share/kite/apps/files.css",
             ".kite-files-side { background-color: alpha(@kf_surface, 0.90); }"),
            ("bin/kite-tasks", "share/kite/apps/tasks.css",
             "background-color: alpha(@kite_page, 0.90); }"),
            ("lib/kite/apps/kite-music", "share/kite/apps/music.css",
             ".kite-music-side { background-color: alpha(@kite_page, 0.90); }"),
            ("lib/kite/shell/kitesettings/app.py", "share/kite/shell/settings.css",
             ".kite-settings-side { background-color: alpha(@kite_page, 0.90); }"),
            # "in camera give this bar mica as well": the shutter bar
            ("lib/kite/apps/kite-camera", "share/kite/apps/camera.css",
             ".kite-camera-bar { background-color: alpha(@kite_page, 0.90);")):
        assert "kiteui.mica_side(" in read(os.path.join(usr, path)), path
        assert rule in read(os.path.join(usr, css)), css


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn) and not fn.__code__.co_argcount:      # (pytest gives those their folder)
            fn()
            print("ok", name)
