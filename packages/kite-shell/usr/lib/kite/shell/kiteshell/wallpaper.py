"""The wallpaper: one background surface per monitor.

The picture is the "wallpaper" of ~/.config/kite/desktop.json (Settings
writes that file), scaled to cover the monitor and cut to its middle.
Monitors that come and go get or lose their surface. A Gio file monitor on
desktop.json brings a new picture in at once; after such a change
/usr/lib/kite/desktop/kite-accent is run so the accent colour follows the
picture.

Each monitor's surface holds a Gtk.Overlay: the picture is its child, and
the desktop icons (kiteshell.desktop) put their layer over it on the first
monitor. `hooks` are called as HOOK(monitor, overlay, window, added) when a
monitor's surface comes or goes. A press on the bare wallpaper (any
monitor) closes the shell's pop-ups and Start.

Costs nothing while idle: the picture is decoded once per monitor size, kept
as one surface, and drawn only when the compositor asks for the background.
One inotify watch on ~/.config/kite.
"""
import json
import os

DEFAULT = "/usr/share/backgrounds/kite/bloom.jpg"
NAMESPACE = "kite-wallpaper"
ACCENT = "/usr/lib/kite/desktop/kite-accent"


def config_path():
    home = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(home, "kite", "desktop.json")


def wallpaper_path(config=None, default=DEFAULT):
    """The picture desktop.json names, or the default one."""
    try:
        with open(config or config_path(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    value = data.get("wallpaper") if isinstance(data, dict) else None
    if isinstance(value, str) and value.strip():
        return os.path.expanduser(value.strip())
    return default


def cover(image_width, image_height, width, height):
    """How to fill WIDTH x HEIGHT with the picture: (scaled width, scaled
    height, left cut, top cut). The picture keeps its shape, nothing of the
    monitor stays empty, and what does not fit is cut evenly on both sides."""
    if image_width <= 0 or image_height <= 0 or width <= 0 or height <= 0:
        return max(width, 0), max(height, 0), 0, 0
    scale = max(width / image_width, height / image_height)
    scaled_width = max(width, int(round(image_width * scale)))
    scaled_height = max(height, int(round(image_height * scale)))
    return scaled_width, scaled_height, (scaled_width - width) // 2, (scaled_height - height) // 2


def stamp(path):
    """Something that changes when the picture does."""
    try:
        info = os.stat(path)
        return (path, info.st_mtime_ns, info.st_size)
    except OSError:
        return (path, 0, 0)


class Wallpaper:
    def __init__(self, app):
        import gi
        gi.require_version("Gdk", "3.0")
        gi.require_version("Gtk", "3.0")
        gi.require_version("GtkLayerShell", "0.1")
        from gi.repository import Gdk, Gio
        self.app = app
        self.config = config_path()
        self.path = wallpaper_path(self.config)
        self.stamp = stamp(self.path)
        self.listeners = []                     # called when desktop.json changes
        self.hooks = []                         # HOOK(monitor, overlay, window, added)
        self.windows = {}                       # monitor -> window
        self.overlays = {}                      # monitor -> Gtk.Overlay
        self.cache = {}                         # (width, height, scale) -> surface
        self.display = Gdk.Display.get_default()
        self.display.connect("monitor-added", lambda _d, m: self.add(m))
        self.display.connect("monitor-removed", lambda _d, m: self.remove(m))
        for i in range(self.display.get_n_monitors()):
            self.add(self.display.get_monitor(i))
        try:
            os.makedirs(os.path.dirname(self.config), exist_ok=True)
        except OSError:
            pass
        self.monitor = Gio.File.new_for_path(self.config).monitor_file(Gio.FileMonitorFlags.NONE, None)
        self.monitor.set_rate_limit(200)
        self.monitor.connect("changed", self.on_config_changed)
        # At login kite-accent is run by the session's set-up (kite-shell-init),
        # so it is not run again here (A1-7).

    # ---- monitors ----
    def add(self, monitor):
        from gi.repository import Gtk, GtkLayerShell
        if monitor is None or monitor in self.windows:
            return
        win = Gtk.Window()
        win.set_decorated(False)
        win.get_style_context().add_class("kite-wallpaper")
        GtkLayerShell.init_for_window(win)
        GtkLayerShell.set_namespace(win, NAMESPACE)
        GtkLayerShell.set_layer(win, GtkLayerShell.Layer.BACKGROUND)
        GtkLayerShell.set_monitor(win, monitor)
        for edge in (GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT,
                     GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM):
            GtkLayerShell.set_anchor(win, edge, True)
        GtkLayerShell.set_exclusive_zone(win, -1)       # under the bar as well
        GtkLayerShell.set_keyboard_mode(win, GtkLayerShell.KeyboardMode.NONE)
        from gi.repository import Gdk
        area = Gtk.DrawingArea()
        area.connect("draw", self.on_draw)
        area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        area.connect("button-press-event", lambda *_a: close_popups(self.app) and False)
        overlay = Gtk.Overlay()
        overlay.add(area)
        win.add(overlay)
        win.connect("delete-event", lambda *_a: True)
        self.windows[monitor] = win
        self.overlays[monitor] = overlay
        win.show_all()
        self.run_hooks(monitor, True)

    def remove(self, monitor):
        win = self.windows.pop(monitor, None)
        overlay = self.overlays.pop(monitor, None)
        if win is not None:
            self.run_hooks(monitor, False, overlay, win)
            win.destroy()
        self.trim_cache()

    def run_hooks(self, monitor, added, overlay=None, win=None):
        overlay = overlay or self.overlays.get(monitor)
        win = win or self.windows.get(monitor)
        for hook in list(self.hooks):
            try:
                hook(monitor, overlay, win, added)
            except Exception as e:
                print("kiteshell.wallpaper: %s" % e)

    @staticmethod
    def picture_area(win):
        overlay = win.get_child()
        return overlay.get_child() if overlay is not None else None

    def trim_cache(self):
        """Forget pictures in sizes no monitor has any more."""
        sizes = set()
        for win in self.windows.values():
            child = self.picture_area(win)
            if child is not None:
                sizes.add((child.get_allocated_width(), child.get_allocated_height(),
                           child.get_scale_factor()))
        for key in [k for k in self.cache if k not in sizes]:
            del self.cache[key]

    # ---- the picture ----
    def render(self, width, height, scale, window):
        from gi.repository import Gdk, GdkPixbuf, GLib
        for path in (self.path, DEFAULT):
            try:
                info = GdkPixbuf.Pixbuf.get_file_info(path)
                if info is None or info[0] is None:
                    continue
                _format, image_width, image_height = info
                w, h, x, y = cover(image_width, image_height, width * scale, height * scale)
                pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, w, h, False)
                x = min(x, max(0, pixbuf.get_width() - width * scale))
                y = min(y, max(0, pixbuf.get_height() - height * scale))
                pixbuf = pixbuf.new_subpixbuf(x, y, min(width * scale, pixbuf.get_width()),
                                              min(height * scale, pixbuf.get_height()))
                return Gdk.cairo_surface_create_from_pixbuf(pixbuf, scale, window)
            except GLib.Error as e:
                print("kiteshell.wallpaper: %s: %s" % (path, e.message))
        return None

    def on_draw(self, area, cr):
        width, height = area.get_allocated_width(), area.get_allocated_height()
        key = (width, height, area.get_scale_factor())
        if key not in self.cache:
            self.cache[key] = self.render(width, height, key[2], area.get_window())
            self.trim_cache()
        surface = self.cache.get(key)
        if surface is not None:
            cr.set_source_surface(surface, 0, 0)
        else:
            # No picture at all: the theme's accent, darkened.
            found, colour = area.get_style_context().lookup_color("theme_selected_bg_color")
            if found:
                cr.set_source_rgb(colour.red * 0.45, colour.green * 0.45, colour.blue * 0.45)
            else:
                cr.set_source_rgb(0.11, 0.16, 0.23)
        cr.paint()
        return True

    # ---- changes ----
    def on_config_changed(self, _monitor, _file, _other, _event):
        for listener in list(self.listeners):     # the panel reads taskbar_align
            try:
                listener()
            except Exception as e:
                print("kiteshell.wallpaper: %s" % e)
        path = wallpaper_path(self.config)
        new = stamp(path)
        if new == self.stamp:
            return
        self.path, self.stamp = path, new
        self.cache.clear()
        for win in self.windows.values():
            win.queue_draw()
        self.run_accent()

    @staticmethod
    def run_accent():
        from gi.repository import Gio, GLib
        if not os.access(ACCENT, os.X_OK):
            return
        try:
            Gio.Subprocess.new([ACCENT], Gio.SubprocessFlags.STDOUT_SILENCE |
                               Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error:
            pass


def close_popups(app):
    """A press on the bare wallpaper: the panel's pop-ups and Start close
    (they also have their own click catchers; this covers other monitors
    and anything that slips past them)."""
    try:
        from . import popup
        popup.close_all()
    except Exception as e:
        print("kiteshell.wallpaper: %s" % e)
    start = getattr(app, "parts", {}).get("start")
    if start is not None and getattr(start, "is_open", False):
        try:
            start.close()
        except Exception as e:
            print("kiteshell.wallpaper: %s" % e)
    return True


def start(app):
    return Wallpaper(app)


if __name__ == "__main__":
    import sys
    from kiteshell import app as _app
    sys.exit(_app.run_alone("wallpaper"))
