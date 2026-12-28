"""Mica: the desktop's wallpaper, frosted, behind part of a window.

Owner, 2026-12-12: KiteOS Phone's side column shows "the blur from
wallpaper": as Windows 11's Mica, the picture the screen shows, blurred, lies
under the column's tint wherever the window is, whatever windows are behind
it. The compositor's live blur (wayfire.ini [blur]) blurs what is behind a
surface instead; this one never shows other windows.

    follow = mica.Follow(window, changed)   where WINDOW is on its screen,
                                            CHANGED() called when it moves
    mica.paint(cr, widget, follow)          the frosted wallpaper under WIDGET,
                                            into CR at WIDGET's origin; False
                                            when it cannot (paint nothing)
    mica.paint(cr, widget, follow, "light")  the same as Windows' Mica has it: the
                                            wallpaper's colour alone, at one
                                            lightness (kiteui, under every
                                            title bar and side column)
    follow.close()
    mica.paint_at(cr, widget, monitor, x, y, alpha)
                                            the same for a shell surface whose
                                            place on its screen is known (the
                                            tablet layout's status bar and
                                            shades): WIDGET's corner at X, Y

Where a window is: under Wayland an app does not know where its window is;
the compositor does. Follow asks it once (window-rules/list-views: this
process's view and its `geometry`, the window without its shadow; a widget's
place on the output is that corner plus its place from the window's title bar,
as GTK draws a window's shadow round it; the view's `bbox` moves with the open
animation, so it is not used) and
then listens for the compositor's window events while the window is mapped,
re-reading on a move, a resize or a change of desktop. Desktops lie side by
side: a window is on the desktop under its middle, and its place is taken
from that desktop's corner (one hanging off a screen edge keeps its place). While the window is
dragged Wayfire does not move it (its drag helper draws it at the pointer and
moves it at the drop), so kite-place's drag reports (kite-place/drag-watch,
plug-ins 0.5.25) give its place as drawn until then; without them the
picture follows at the drop.

The frosted picture: the screen's picture and fit (kiteshell.wallpaper's
rules: shell.ini's per-screen picture, desktop.json's, the default), drawn
WORK_HEIGHT rows high, blurred with the lock screen's Gaussian (three box
blurs, kitelock.wallpaper.blur) and a touch more colour, kept in memory and
in ~/.cache/kite/mica-<key>-<W>x<H>.png. It is made once per picture and
screen size, in a thread (about 0.3 s on the Chromebook; the column shows its
plain tint meanwhile), and only read afterwards; the picture before it stays up until then. A
slideshow's current picture is written down by the shell (wallpaper.note_slide).
watch(CALLBACK) tells when the desktop shows another picture; a Follow does so
while its window has the focus.

Costs: nothing while the window is unmapped; while it is mapped one IPC
connection, read only when the compositor sends a window event (a Python
wake per event), and one scaled paint of a small picture per redraw. The
wallpaper is watched by inotify on three files, only while somebody asks. A
slide costs 0.22 s of a processor for each lightness that is on the screen.
"""
import hashlib
import os

WORK_HEIGHT = 120           # rows the blur is worked out at
SIGMA = 0.03                # the blur's sigma, of the screen height
SATURATION = 1.2            # a touch more colour, as acrylic and the compositor's blur
VERSION = 2                 # part of the cache key
PREFIX = "mica-"
KEPT = 40                   # pictures in the cache folder; a slideshow would fill it
BACKDROP = (0.11, 0.16, 0.23)   # round a picture that does not fill the screen
# An app's title bar and side column (kiteui) as Windows 11's Mica, worked out from
# Settings on Windows 11 26H2 (owner, 2026-12-28): the wallpaper's colour at one
# lightness, whatever the wallpaper's own is, under the window's grey at this opacity.
LEVELS = {"light": (243, 0.50), "dark": (32, 0.80)}
DRAG_WATCH = "kite-place/drag-watch"     # where a dragged window is drawn (KiteOS plug-ins 0.5.25)
EVENTS = ["view-geometry-changed", "view-mapped", "view-workspace-changed",
          "wset-workspace-changed", "view-set-output", "view-tiled", "view-fullscreen"]

_frosted = {}               # (picture key, width, height) -> (small surface, width, height)
_making = {}                # the same key -> callbacks waiting while a thread makes it


# ------------------------------------------------------------ the picture --
def picture_for(output_name):
    """(picture, fit) the desktop shows on output OUTPUT_NAME."""
    from . import shellconf, wallpaper
    try:
        choices = shellconf.values()
    except Exception:
        choices = {}
    fallback = wallpaper.slide_now(choices) or wallpaper.wallpaper_path()
    if not os.path.isfile(fallback):
        fallback = wallpaper.DEFAULT
    return (wallpaper.screen_picture(choices, output_name, fallback),
            wallpaper.fit_mode(choices, output_name))


def _shown():
    """All that decides which picture is up, and whether it is still the same one: a picture can be saved again under its name."""
    from . import shellconf, wallpaper
    choices = shellconf.read()
    own = sorted(i for i in choices.items() if i[0].startswith((wallpaper.SCREEN_KEY, "slideshow_")))
    pictures = [wallpaper.wallpaper_path(), wallpaper.slide_now(choices)] + [value for _key, value in own]
    return own, [path and wallpaper.stamp(path) for path in pictures]


class _Watch:
    """inotify on the files that say which picture is up, while anybody listens."""

    def __init__(self):
        self.callbacks, self.monitors, self.shown = [], [], None

    def start(self):
        from gi.repository import Gio, GLib
        from . import shellconf, wallpaper
        self.shown = _shown()
        try:                                    # (GLib looks for a folder that is not there every four seconds)
            os.makedirs(os.path.dirname(wallpaper.slide_file()), mode=0o700, exist_ok=True)
        except OSError:
            pass
        for path in (wallpaper.config_path(), shellconf.path(), wallpaper.slide_file()):
            try:
                monitor = Gio.File.new_for_path(path).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
            except GLib.Error as e:
                print("kiteshell.mica: %s" % e.message)
                continue
            monitor.connect("changed", self.on_changed)
            self.monitors.append(monitor)

    def stop(self):
        for monitor in self.monitors:
            monitor.cancel()
        self.monitors = []

    def on_changed(self, _monitor, _file, _other, event):
        from gi.repository import Gio
        if event not in (Gio.FileMonitorEvent.CHANGES_DONE_HINT, Gio.FileMonitorEvent.DELETED,
                         Gio.FileMonitorEvent.MOVED_IN, Gio.FileMonitorEvent.RENAMED):
            return                              # (a file that is being written says nothing yet)
        shown = _shown()
        if shown == self.shown:
            return
        self.shown = shown
        for callback in list(self.callbacks):
            try:
                callback()
            except Exception as e:              # one window must not stop the others
                print("kiteshell.mica: %s" % e)


_watch = _Watch()


def watch(callback):
    """CALLBACK() in the main loop when the desktop shows another picture."""
    if callback not in _watch.callbacks:
        _watch.callbacks.append(callback)
        if len(_watch.callbacks) == 1:
            _watch.start()


def unwatch(callback):
    if callback in _watch.callbacks:
        _watch.callbacks.remove(callback)
        if not _watch.callbacks:
            _watch.stop()


def picture_key(path, mode):
    try:
        info = os.stat(path)
        stamp = "%s|%d|%d" % (path, info.st_mtime_ns, info.st_size)
    except OSError:
        stamp = path
    text = "%d|%s|%s" % (VERSION, mode, stamp)
    return hashlib.sha1(text.encode("utf-8", "replace")).hexdigest()[:16]


def at_level(data, level):
    """DATA (BGRx bytes) with every pixel's colour at the lightness LEVEL (0 to
    255): as far from grey as before, or as far as black and white allow."""
    out = bytearray(data)
    known = {}
    for i in range(0, len(data), 4):
        pixel = data[i:i + 3]
        made = known.get(pixel)
        if made is None:
            b, g, r = pixel
            luma = 0.30 * r + 0.59 * g + 0.11 * b
            high, low = max(pixel) - luma, luma - min(pixel)
            k = min(1.0, (255 - level) / high if high > 0 else 1.0, level / low if low > 0 else 1.0)
            made = known[pixel] = bytes(max(0, min(255, int(level + (c - luma) * k + 0.5))) for c in pixel)
        out[i:i + 3] = made
    return bytes(out)


def cache_path(key, width, height):
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, "kite", "%s%s-%dx%d.png" % (PREFIX, key, width, height))


def small_size(width, height):
    factor = max(1.0, height / float(WORK_HEIGHT))
    return max(2, int(round(width / factor))), max(2, int(round(height / factor)))


def frost(data, width, height, sigma, saturation=SATURATION):
    """DATA (BGRx bytes, WIDTH x HEIGHT) blurred with a Gaussian of SIGMA
    pixels and a touch more colour: new BGRx bytes."""
    import sys
    lib = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if lib not in sys.path:
        sys.path.insert(0, lib)
    from kitelock import wallpaper as lock
    b, g, r = list(data[0::4]), list(data[1::4]), list(data[2::4])
    (r, g, b), divisor = lock.blur([r, g, b], width, height, sigma)
    inv = 1.0 / divisor
    s = saturation

    def channel(values, lumas):
        return bytes(255 if v > 255 else 0 if v < 0 else int(v + 0.5)
                     for v in ((y + (c - y) * s) * inv for c, y in zip(values, lumas)))
    luma = [0.2126 * rr + 0.7152 * gg + 0.0722 * bb for rr, gg, bb in zip(r, g, b)]
    out = bytearray(len(data))
    out[0::4], out[1::4], out[2::4] = channel(b, luma), channel(g, luma), channel(r, luma)
    out[3::4] = b"\xff" * (width * height)
    return bytes(out)


def make(path, mode, width, height, scheme=None):
    """The frosted picture for a WIDTH x HEIGHT screen showing PATH with fit
    MODE: a small cairo ImageSurface (RGB24), or None. SCHEME ("light" or
    "dark"): at that one's lightness (LEVELS)."""
    import cairo
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, GdkPixbuf
    from . import wallpaper
    sw, sh = small_size(width, height)
    k = sw / float(width)
    canvas = cairo.ImageSurface(cairo.FORMAT_RGB24, sw, sh)
    cr = cairo.Context(canvas)
    cr.set_source_rgb(*BACKDROP)
    cr.paint()
    try:
        info = GdkPixbuf.Pixbuf.get_file_info(path)
        if info is None or info[0] is None:
            return None
        _fmt, iw, ih = info
        if mode in ("fill", "tile"):
            w, h, x, y = wallpaper.cover(iw, ih, width, height)
            x, y = -x, -y
        else:
            w, h, x, y = wallpaper.placement(mode, iw, ih, width, height)
        pw, ph = max(1, int(round(w * k))), max(1, int(round(h * k)))
        pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, pw, ph, False)
    except Exception:            # GLib.Error, or a file that is no picture
        return None
    Gdk.cairo_set_source_pixbuf(cr, pixbuf, x * k, y * k)
    if mode in ("fill", "tile", "stretch"):
        # Rounding may leave a part of the last row or column free: a line of
        # the backdrop, which the blur would spread over the screen's edge.
        cr.get_source().set_extend(cairo.EXTEND_PAD)
    cr.paint()
    canvas.flush()
    stride = canvas.get_stride()
    raw = bytes(canvas.get_data())
    if stride != sw * 4:
        raw = b"".join(raw[y * stride:y * stride + sw * 4] for y in range(sh))
    if scheme is None:
        data = frost(raw, sw, sh, SIGMA * sh)
    else:
        data = at_level(frost(raw, sw, sh, SIGMA * sh, 1.0), LEVELS[scheme][0])
    return cairo.ImageSurface.create_for_data(bytearray(data), cairo.FORMAT_RGB24, sw, sh, sw * 4)


def frosted(output_name, width, height, ready=None, scheme=None, old=False):
    """The frosted picture of output OUTPUT_NAME (WIDTH x HEIGHT logical px):
    (small surface, WIDTH, HEIGHT), from memory or the cache. When it has to
    be made it is made in a thread and this returns None (OLD: the one before
    it, if there is one); READY() is called in the main loop once it is there.
    SCHEME: as for make()."""
    import cairo
    path, mode = picture_for(output_name)
    key = picture_key(path, mode) + ("-" + scheme if scheme else "")
    found = _frosted.get((key, width, height))
    if found is not None:
        return found
    file = cache_path(key, width, height)
    try:
        surface = cairo.ImageSurface.create_from_png(file)
    except Exception:
        surface = None
    if surface is not None:
        return _keep(key, width, height, surface)
    before = next((v for k, v in _frosted.items() if k[1:] == (width, height) and _kind(k[0]) == _kind(key)), None) if old else None
    waiting = _making.get((key, width, height))
    if waiting is not None:
        if ready is not None:           # (never "not in": PyGObject says that two widgets' queue_draw are equal)
            waiting.append(ready)
        return before
    _making[(key, width, height)] = [ready] if ready is not None else []

    def work():
        surface = make(path, mode, width, height, scheme)
        if surface is not None:
            try:
                os.makedirs(os.path.dirname(file), exist_ok=True)
                part = "%s.%d.tmp" % (file, os.getpid())
                surface.write_to_png(part)
                os.replace(part, file)
                _tidy(os.path.dirname(file))
            except OSError:
                pass
        from gi.repository import GLib
        GLib.idle_add(done, surface)

    def done(surface):
        callbacks = _making.pop((key, width, height), [])
        if surface is not None:
            _keep(key, width, height, surface)
            for callback in callbacks:
                try:
                    callback()
                except Exception:
                    pass
        return False
    import threading
    threading.Thread(target=work, name="kite-mica", daemon=True).start()
    return before


def _tidy(folder):
    """The oldest pictures beyond KEPT go."""
    with os.scandir(folder) as entries:
        found = sorted((e.stat().st_mtime, e.path) for e in entries if e.name.startswith(PREFIX))
    for _time, path in found[:-KEPT]:
        os.unlink(path)


def _kind(key):
    return key.partition("-")[2]


def _keep(key, width, height, surface):
    for old in [k for k in _frosted if k[1:] == (width, height) and _kind(k[0]) == _kind(key)]:
        del _frosted[old]                    # one picture per screen size (and lightness) in memory
    _frosted[(key, width, height)] = (surface, width, height)
    return _frosted[(key, width, height)]


# --------------------------------------------------------- where it is --
class Follow:
    """Where WINDOW (a Gtk.Window of this process) is on its output, from
    the compositor, kept up to date while it is mapped; CHANGED() after a
    move."""

    def __init__(self, window, changed=None):
        self.window = window
        self.changed = changed
        self.view = None         # the compositor's view dict for WINDOW
        self.output = None       # (name, width, height)
        self.outputs = {}        # the same of every screen, by name
        self.watch = None
        self.drag_watch = None   # kite-place's drag reports
        self.dragged = None      # (x, y) while the window is dragged, output-local
        self.ids = [window.connect("map-event", lambda *_a: self.start()),
                    window.connect("unmap-event", lambda *_a: self.stop()),
                    # a window that is destroyed gets no unmap-event any more
                    window.connect("destroy", lambda *_a: self.stop())]
        if window.get_mapped():
            self.start()

    def start(self):
        from . import wf
        self.refresh()
        if self.watch is None:
            self.watch = wf.Watch(self.on_event, EVENTS, again=self.refresh)
        if self.drag_watch is None:
            self.drag_watch = wf.Watch(self.on_drag, method=DRAG_WATCH, again=self.drag_again)
        watch(self.new_picture)
        if self.output is not None and self.changed is not None:
            self.changed()       # what was painted before its place was known has no wallpaper in it
        return False

    def new_picture(self):
        if self.changed is not None:
            self.changed()

    def drag_again(self):
        """The drag's end may have been lost with the old connection."""
        self.dragged = None
        self.refresh()

    def pause(self):
        """Stop following window events but keep the drag reports: a window
        loses the focus to the compositor's drag the moment it is grabbed, so
        a drag would otherwise never be seen. Reports come only during drags."""
        if self.watch is not None:
            self.watch.close()
            self.watch = None
        unwatch(self.new_picture)       # (without the focus it shows no wallpaper; start() paints it anew)
        return False

    def stop(self):
        unwatch(self.new_picture)
        for name in ("watch", "drag_watch"):
            watch = getattr(self, name)
            if watch is not None:
                watch.close()
                setattr(self, name, None)
        self.dragged = None
        return False

    def dragging(self):
        """The window is being dragged now (kite-place's reports)."""
        return self.dragged is not None

    def close(self):
        self.stop()
        for i in self.ids:
            try:
                self.window.disconnect(i)
            except Exception:
                pass
        self.ids = []

    def mine(self, view):
        """VIEW is this window: this process, and the same title when the
        process has several windows."""
        return (isinstance(view, dict) and view.get("pid") == os.getpid()
                and view.get("type") == "toplevel"
                and (view.get("title") or "") == (self.window.get_title() or ""))

    def refresh(self):
        from . import wf
        try:
            views = wf.call("window-rules/list-views")
            outputs = wf.call("window-rules/list-outputs")
        except Exception:
            return
        mine = [v for v in views or [] if self.mine(v)]
        if len(mine) > 1:
            # several windows of this process with this title (two Files
            # windows on one folder, kite-apphost's apps): the one it was,
            # else the focused one when this window has the focus
            same = [v for v in mine if self.view is not None and v.get("id") == self.view.get("id")]
            focused = [v for v in mine if v.get("activated")]
            mine = same or (focused if self.window.is_active() and focused else mine)
        self.view = mine[0] if mine else None
        if self.view is None:
            return
        self.outputs = {}
        for out in outputs or []:
            geo = out.get("geometry") or {}
            found = (out.get("name"), int(geo.get("width", 0)), int(geo.get("height", 0)))
            self.outputs[found[0]] = found
            if out.get("id") == self.view.get("output-id") or out.get("name") == self.view.get("output-name"):
                self.output = found

    def on_drag(self, event):
        """kite-place's report of a dragged window: while it is this one, its
        place as drawn (the compositor moves it only at the drop)."""
        if not isinstance(event, dict) or self.view is None or event.get("view-id") != self.view.get("id"):
            return
        if event.get("event") == "view-drag":
            try:
                self.dragged = (int(event["x"]), int(event["y"]))
            except (KeyError, TypeError, ValueError):
                return
            # its place counts from the screen it is dragged over
            self.output = self.outputs.get(event.get("output"), self.output)
        elif event.get("event") == "view-drag-done":
            self.dragged = None
            self.refresh()
        else:
            return
        if self.changed is not None:
            self.changed()

    def on_event(self, event):
        view = event.get("view") if isinstance(event, dict) else None
        if view is not None and not self.mine(view):
            if (event.get("event") or "") != "wset-workspace-changed":
                return
        self.refresh()
        if self.changed is not None:
            self.changed()

    def origin(self):
        """The window's corner on its output (x, y), without its shadow (the
        compositor's `geometry`; its `bbox` moves with the open animation and
        other effects), or None."""
        if self.view is None or self.output is None:
            return None
        _name, width, height = self.output
        if width <= 0 or height <= 0:
            return None
        box = self.view.get("geometry") or {}
        w = int(box.get("width", 0))
        if self.dragged is not None:
            x, y = self.dragged
        else:
            x, y = int(box.get("x", 0)), int(box.get("y", 0))
        # The desktop it is on is the one under its middle; a window hanging
        # off a screen edge keeps its place (not wrapped to the other side).
        # Desktops are side by side only.
        return x - ((x + w // 2) // width) * width, y


def window_corner(window):
    """Where the window proper starts in WINDOW's surface (x, y): its title
    bar's corner (GTK draws a client-side window's shadow round it), else 0, 0."""
    try:
        bar = window.get_titlebar()
        if bar is not None and bar.get_mapped():
            spot = bar.translate_coordinates(window, 0, 0)
            if spot is not None:
                return spot
    except Exception:
        pass
    return 0, 0


def paint(cr, widget, follow, scheme=None):
    """The frosted wallpaper that lies under WIDGET on its screen, into CR
    (WIDGET's own coordinates), over its whole allocation. False when where
    it is, or the picture, is not known (nothing is painted). SCHEME: as for
    make()."""
    import cairo
    if follow is None or follow.output is None:
        return False
    origin = follow.origin()
    toplevel = widget.get_toplevel()
    spot = widget.translate_coordinates(toplevel, 0, 0) if toplevel is not None else None
    if origin is None or spot is None:
        return False
    # The surface also holds the window's own shadow; the window proper (the
    # compositor's geometry) starts where its title bar does.
    corner = window_corner(toplevel)
    spot = (spot[0] - corner[0], spot[1] - corner[1])
    name, width, height = follow.output
    found = frosted(name, width, height, ready=widget.queue_draw, scheme=scheme, old=True)
    if found is None:
        return False
    surface, sw_logical, _sh = found
    scale = sw_logical / float(surface.get_width())
    x, y = origin[0] + spot[0], origin[1] + spot[1]
    cr.save()
    cr.rectangle(0, 0, widget.get_allocated_width(), widget.get_allocated_height())
    cr.clip()
    cr.translate(-x, -y)
    cr.scale(scale, scale)
    pattern = cairo.SurfacePattern(surface)
    pattern.set_filter(cairo.FILTER_GOOD)
    pattern.set_extend(cairo.EXTEND_PAD)
    cr.set_source(pattern)
    cr.paint()
    cr.restore()
    return True


def monitor_output(monitor):
    """(output name, width, height) of a Gdk.Monitor, or None."""
    if monitor is None:
        return None
    from . import screens
    geo = monitor.get_geometry()
    name = screens.output_name(monitor)
    if not name or geo.width <= 0 or geo.height <= 0:
        return None
    return name, geo.width, geo.height


def paint_at(cr, widget, monitor, x, y, alpha=1.0):
    """The frosted wallpaper of MONITOR under WIDGET, whose corner lies at
    X, Y on that screen (a layer-shell surface knows its place: no Follow),
    into CR over WIDGET's allocation, at ALPHA. False when it cannot (the
    picture is being made: WIDGET is redrawn when it is there)."""
    import cairo
    output = monitor_output(monitor)
    if output is None or alpha <= 0:
        return False
    name, width, height = output
    found = frosted(name, width, height, ready=widget.queue_draw, old=True)
    if found is None:
        return False
    surface, sw_logical, _sh = found
    scale = sw_logical / float(surface.get_width())
    cr.save()
    cr.rectangle(0, 0, widget.get_allocated_width(), widget.get_allocated_height())
    cr.clip()
    cr.translate(-x, -y)
    cr.scale(scale, scale)
    pattern = cairo.SurfacePattern(surface)
    pattern.set_filter(cairo.FILTER_GOOD)
    pattern.set_extend(cairo.EXTEND_PAD)
    cr.set_source(pattern)
    if alpha >= 1:
        cr.paint()
    else:
        cr.paint_with_alpha(alpha)
    cr.restore()
    return True


_screens = {}               # (picture key, output name, width, height, y, dim) -> a full-size surface


def screen_surface(monitor, width, height, y=0, dim=0.0, ready=None, scale=1):
    """The frosted wallpaper of MONITOR for an area WIDTH x HEIGHT px whose
    top is Y px down the screen, darkened by DIM (0..1), as a surface of that
    size: worked out once and kept (one per screen), so a full-screen
    backdrop that fades in only blends it each frame instead of scaling the
    small picture up again (about 55 ms a frame on the Fujitsu). It is made
    at SCALE device pixels a point (the window's scale factor: 2 on a 1.25x
    screen, where GTK draws at 2x), so blending it is a straight copy, not a
    stretch (43 ms a frame at 1x on the Fujitsu). None while the picture is
    being made (READY() is called when it is there)."""
    import cairo
    output = monitor_output(monitor)
    if output is None or width <= 0 or height <= 0:
        return None
    name, sw, sh = output
    path, mode = picture_for(name)
    scale_factor = max(1, int(scale))
    key = (picture_key(path, mode), name, int(width), int(height), int(y), round(dim, 3), scale_factor)
    found = _screens.get(key)
    if found is not None:
        return found
    small = frosted(name, sw, sh, ready=ready)
    if small is None:
        return None
    surface, sw_logical, _sh = small
    target = cairo.ImageSurface(cairo.FORMAT_RGB24, int(width) * scale_factor, int(height) * scale_factor)
    target.set_device_scale(scale_factor, scale_factor)
    cr = cairo.Context(target)
    scale = sw_logical / float(surface.get_width())
    cr.translate(0, -y)
    cr.scale(scale, scale)
    pattern = cairo.SurfacePattern(surface)
    pattern.set_filter(cairo.FILTER_GOOD)
    pattern.set_extend(cairo.EXTEND_PAD)
    cr.set_source(pattern)
    cr.paint()
    if dim > 0:
        cr.identity_matrix()
        cr.set_source_rgba(0, 0, 0, dim)
        cr.paint()
    for old in [k for k in _screens if k[1] == name]:
        del _screens[old]                     # one per screen in memory
    _screens[key] = target
    return target
