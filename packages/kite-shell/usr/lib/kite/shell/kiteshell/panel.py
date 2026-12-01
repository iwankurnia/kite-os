"""The taskbar: a 40 px bar along the bottom of the first monitor.

    .............. Start | Task view | pinned and running apps ..... tray | (net vol bat) | clock

Start, Task view and the app buttons are one group in the true centre of the
bar (as on Windows 11); the tray, the quick-settings pill and the clock stay
at the right edge. When the group grows so wide that it would touch them, it
moves left just enough. `"taskbar_align": "left"` in ~/.config/kite/desktop.json
puts the group at the left end instead (re-read when the file changes).

Start activates the shell's own `start` action when the shell has one (Start
is a part of the shell), else it runs `kite-start`. Task view is the shell's
`task-view` action (kiteshell/taskview.py: search and desktops over the
compositor's `scale`), or `scale/toggle` alone without it. The
quick-settings pill always shows the network and volume icons, and the
battery's when there is one; the clock opens the calendar with the
notifications above it.

The bar is a layer-shell surface (namespace `kite-panel`, exclusive zone 40)
with a 1 px line along its top. When its monitor goes away it moves to the
one that is first then.

Costs while idle: the clock's wake once a minute; everything else waits for
signals (windows, tray items, network, battery, volume, desktop.json).
"""
import json
import os

ALIGNS = ("center", "left")


def config_path():
    home = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(home, "kite", "desktop.json")


def taskbar_align(path=None):
    """desktop.json's "taskbar_align": "center" (the default) or "left"."""
    try:
        with open(path or config_path(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return "center"
    value = data.get("taskbar_align") if isinstance(data, dict) else None
    value = value.strip().lower() if isinstance(value, str) else ""
    if value == "centre":
        value = "center"
    return value if value in ALIGNS else "center"


def status_icons(network, volume, battery):
    """The quick-settings pill's icons, left to right: the network and the
    volume always (offline or muted when there is no such service), the
    battery only with one."""
    icons = [network["icon"] if network else "network-offline-symbolic",
             volume["icon"] if volume else "audio-volume-muted-symbolic"]
    if battery:
        icons.append(battery["icon"])
    return icons


LANGUAGES = {"us": "ENG", "gb": "ENG", "au": "ENG", "ca": "ENG", "ie": "ENG", "nz": "ENG",
             "de": "DEU", "at": "DEU", "ch": "DEU", "fr": "FRA", "be": "FRA", "es": "ESP",
             "latam": "ESP", "it": "ITA", "pt": "POR", "br": "POR", "nl": "NLD", "id": "IND",
             "my": "MSA", "ru": "RUS", "ua": "UKR", "pl": "POL", "cz": "CES", "se": "SWE",
             "no": "NOR", "dk": "DAN", "fi": "FIN", "tr": "TUR", "gr": "ELL", "jp": "JPN",
             "kr": "KOR", "cn": "CHN", "th": "THA", "vn": "VIE", "ara": "ARA", "il": "HEB",
             "in": "HIN", "hu": "HUN", "ro": "RON"}


def layout_labels(value):
    """Wayfire's xkb_layout ("us,de") as the bar's short names (["ENG",
    "DEU"]), as Windows writes them."""
    out = []
    for code in (value or "").split(","):
        code = code.strip().lower()
        if code:
            out.append(LANGUAGES.get(code, code.upper()[:3]))
    return out


def wayfire_layouts(path=None):
    """The keyboard layouts the compositor was given (~/.config/kite/wayfire.ini)."""
    import configparser
    if path is None:
        home = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
        path = os.path.join(home, "kite", "wayfire.ini")
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read(path, encoding="utf-8")
        return parser.get("input", "xkb_layout", fallback="us")
    except (configparser.Error, OSError, UnicodeDecodeError):
        return "us"


def pick_icon(theme, names):
    """The first of NAMES the icon theme has (THEME: anything with
    has_icon()), else the last one."""
    for name in names:
        if theme.has_icon(name):
            return name
    return names[-1]


# ---------------------------------------------------------------- GTK

import gi  # noqa: E402
gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gdk, Gio, GLib, Gtk, GtkLayerShell  # noqa: E402

from . import popup  # noqa: E402

NAMESPACE = "kite-panel"
HEIGHT = 40
ICON = 16
APP_ICON = 24
STATUS_ICON = 18                # the quick-settings button's icons (16 looked small beside the clock)
# The group's own buttons look like the apps beside them: coloured 24 px
# icons from the KiteOS theme, the first of these names the theme has.
START_ICONS = ("kite-start", "kiteos", "kite-start-symbolic")
TASKVIEW_ICONS = ("kite-taskview", "kite-taskview-symbolic", "view-grid-symbolic")


def symbolic(name, size=ICON):
    image = Gtk.Image.new_from_icon_name(name, Gtk.IconSize.MENU)
    image.set_pixel_size(size)
    image.set_property("use-fallback", True)
    return image


def spawn(argv):
    try:
        GLib.spawn_async(argv, flags=GLib.SpawnFlags.SEARCH_PATH | GLib.SpawnFlags.STDOUT_TO_DEV_NULL |
                         GLib.SpawnFlags.STDERR_TO_DEV_NULL)
    except GLib.Error as e:
        print("kiteshell.panel: %s" % e.message)


class Panel:
    def __init__(self, app):
        self.app = app
        self.display = Gdk.Display.get_default()
        self.monitor = None
        self.taskbar = None
        self.tray = None
        self.clock = None
        self.status = None
        self.align = None
        self.config_monitor = None
        self.group_icons = []
        self.theme_handler = 0

        self.window = Gtk.Window()
        self.window.set_decorated(False)
        self.window.set_title("KiteOS taskbar")
        self.window.get_style_context().add_class("kite-panel")
        self.window.set_size_request(-1, HEIGHT)
        GtkLayerShell.init_for_window(self.window)
        GtkLayerShell.set_namespace(self.window, NAMESPACE)
        GtkLayerShell.set_layer(self.window, GtkLayerShell.Layer.TOP)
        for edge in (GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT, GtkLayerShell.Edge.BOTTOM):
            GtkLayerShell.set_anchor(self.window, edge, True)
        GtkLayerShell.set_exclusive_zone(self.window, HEIGHT)
        GtkLayerShell.set_keyboard_mode(self.window, GtkLayerShell.KeyboardMode.NONE)
        self.window.connect("delete-event", lambda *_a: True)

        # GtkBox's centre widget is centred on the whole bar and only pushed
        # aside when it would overlap the ends: just what the group needs.
        self.bar = Gtk.Box()
        self.bar.get_style_context().add_class("panel-bar")
        self.window.add(self.bar)

        self.group = Gtk.Box(spacing=2)
        self.group.get_style_context().add_class("panel-group")
        self.start_button = self.group_button(START_ICONS, "Start", self.on_start)
        self.start_button.get_style_context().add_class("start")
        self.taskview_button = self.group_button(TASKVIEW_ICONS, "Task view", self.on_task_view)
        self.group.pack_start(self.start_button, False, False, 0)
        self.group.pack_start(self.taskview_button, False, False, 0)
        try:
            from . import taskbar
            self.taskbar = taskbar.Taskbar(app)
            self.group.pack_start(self.taskbar.widget, False, False, 0)
        except Exception as e:
            self.part_failed("taskbar", e)

        right = Gtk.Box(spacing=6)
        right.get_style_context().add_class("panel-right")
        self.bar.pack_end(right, False, False, 0)
        try:
            from . import tray
            self.tray = tray.Tray(app)
            right.pack_start(self.tray.widget, False, False, 0)
        except Exception as e:
            self.part_failed("tray", e)

        # The keyboard layout, only when there is more than one (as Windows'
        # "ENG"). The compositor tells clients nothing about which one is in
        # use, so it shows the first and opens Settings > Keyboard.
        self.layout_button = Gtk.Button()
        self.layout_button.set_valign(Gtk.Align.CENTER)
        self.layout_button.get_style_context().add_class("panel-button")
        self.layout_button.get_style_context().add_class("layout")
        self.layout_label = Gtk.Label()
        self.layout_button.add(self.layout_label)
        self.layout_button.set_no_show_all(True)
        self.layout_label.show()
        self.layout_button.connect("clicked", lambda _b: spawn(["kite-settings", "keyboard"]))
        right.pack_start(self.layout_button, False, False, 0)
        self.layout_monitor = None
        self.show_layouts()
        try:
            home = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
            self.layout_monitor = Gio.File.new_for_path(os.path.join(home, "kite", "wayfire.ini")).monitor_file(
                Gio.FileMonitorFlags.NONE, None)
            self.layout_monitor.set_rate_limit(500)
            self.layout_monitor.connect("changed", lambda *_a: self.show_layouts())
        except GLib.Error as e:
            print("kiteshell.panel: %s" % e.message)

        self.quick_button = Gtk.Button()
        self.quick_button.set_valign(Gtk.Align.CENTER)
        self.quick_button.get_style_context().add_class("panel-button")
        self.quick_button.get_style_context().add_class("quick")
        self.icons_box = Gtk.Box(spacing=8)
        self.status_images = []
        self.quick_button.add(self.icons_box)
        self.quick_button.connect("clicked", self.on_quick)
        right.pack_start(self.quick_button, False, False, 0)

        self.clock_button = Gtk.Button()
        self.clock_button.set_valign(Gtk.Align.CENTER)
        self.clock_button.get_style_context().add_class("panel-button")
        self.clock_button.get_style_context().add_class("clock")
        lines = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        self.time_label = Gtk.Label(xalign=1)
        self.time_label.get_style_context().add_class("clock-time")
        self.date_label = Gtk.Label(xalign=1)
        self.date_label.get_style_context().add_class("clock-date")
        lines.pack_start(self.time_label, False, False, 0)
        lines.pack_start(self.date_label, False, False, 0)
        self.clock_button.add(lines)
        self.clock_button.connect("clicked", self.on_clock)
        right.pack_start(self.clock_button, False, False, 0)

        try:
            from . import clock
            self.clock = clock.Clock(self.on_time)
        except Exception as e:
            self.part_failed("clock", e)
        try:
            from . import quick
            self.status = quick.status()
            self.status.listen(self.on_status)
        except Exception as e:
            self.part_failed("quick settings", e)
        self.on_status()

        # A press anywhere on the bar closes an open pop-up; the button under
        # the pointer then acts as usual (see popup.pressed_on_bar).
        self.press = Gtk.GestureMultiPress.new(self.window)
        self.press.set_button(0)
        self.press.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        self.press.connect("pressed", lambda *_a: popup.pressed_on_bar())
        self.press.connect("released", lambda *_a: GLib.idle_add(self.press_over))
        self.press.connect("cancel", lambda *_a: GLib.idle_add(self.press_over))

        self.set_align(taskbar_align())
        self.watch_config()
        self.display.connect("monitor-added", lambda *_a: self.place())
        self.display.connect("monitor-removed", lambda *_a: self.place())
        self.bar.show_all()
        self.place()

    @staticmethod
    def part_failed(name, error):
        print("kiteshell.panel: %s left out (%s: %s)" % (name, type(error).__name__, error), flush=True)

    @staticmethod
    def press_over():
        popup.press_done()
        return False

    def group_button(self, names, tip, handler):
        """Start and Task view: the same button as an app's (class "task",
        a 24 px icon over the place of the mark)."""
        button = Gtk.Button()
        button.get_style_context().add_class("task")
        button.set_valign(Gtk.Align.CENTER)
        overlay = Gtk.Overlay()
        image = Gtk.Image()
        image.set_pixel_size(APP_ICON)
        overlay.add(image)
        mark = Gtk.Box(halign=Gtk.Align.CENTER, valign=Gtk.Align.END)
        mark.get_style_context().add_class("mark")
        overlay.add_overlay(mark)
        overlay.set_overlay_pass_through(mark, True)
        button.add(overlay)
        button.set_tooltip_text(tip)
        button.connect("clicked", handler)
        self.group_icons.append((image, names))
        self.set_group_icon(image, names)
        if self.theme_handler == 0:
            # The icon theme may gain kite-start later (or the theme change).
            theme = Gtk.IconTheme.get_default()
            self.theme_handler = theme.connect("changed", lambda *_a: self.refresh_group_icons())
        return button

    @staticmethod
    def set_group_icon(image, names):
        image.set_from_icon_name(pick_icon(Gtk.IconTheme.get_default(), names), Gtk.IconSize.LARGE_TOOLBAR)
        image.set_pixel_size(APP_ICON)

    def refresh_group_icons(self):
        for image, names in self.group_icons:
            self.set_group_icon(image, names)

    def button(self, icon, tip, handler):
        button = Gtk.Button()
        button.get_style_context().add_class("panel-button")
        button.set_valign(Gtk.Align.CENTER)
        button.add(symbolic(icon))
        button.set_tooltip_text(tip)
        button.connect("clicked", handler)
        return button

    def place(self):
        """On the first monitor; hidden while there is none."""
        first = self.display.get_monitor(0) if self.display.get_n_monitors() else None
        if first is None:
            self.monitor = None
            self.window.hide()
            return
        if first != self.monitor:
            self.monitor = first
            self.window.hide()
            GtkLayerShell.set_monitor(self.window, first)
        self.window.show()

    # ---- centre or left ----
    def set_align(self, align):
        if align == self.align:
            return
        self.align = align
        if self.group.get_parent() is not None:
            if self.bar.get_center_widget() is self.group:
                self.bar.set_center_widget(None)       # drops GTK's reference
            else:
                self.bar.remove(self.group)
        if align == "left":
            self.bar.pack_start(self.group, False, False, 0)
        else:
            self.bar.set_center_widget(self.group)
        self.group.show_all()

    def watch_config(self):
        """desktop.json: the wallpaper's watch tells us when it has one."""
        wallpaper = getattr(self.app, "parts", {}).get("wallpaper")
        listeners = getattr(wallpaper, "listeners", None)
        if isinstance(listeners, list):
            listeners.append(lambda: self.set_align(taskbar_align()))
            return
        path = config_path()
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            self.config_monitor = Gio.File.new_for_path(path).monitor_file(Gio.FileMonitorFlags.NONE, None)
            self.config_monitor.set_rate_limit(200)
            self.config_monitor.connect("changed", lambda *_a: self.set_align(taskbar_align()))
        except (OSError, GLib.Error) as e:
            print("kiteshell.panel: %s" % e)

    # ---- the buttons ----
    def on_start(self, _button):
        if self.app.lookup_action("start") is not None:
            self.app.activate_action("start", None)
        else:
            spawn(["kite-start"])

    def on_task_view(self, _button):
        from . import wf
        popup.close_all()
        if self.app.lookup_action("task-view") is not None:
            self.app.activate_action("task-view", None)
            return
        try:
            wf.call("scale/toggle")
        except wf.Error as e:
            print("kiteshell.panel: Task view: %s" % e)

    def on_quick(self, button):
        from . import quick
        quick.toggle(self.app, button)

    def on_clock(self, button):
        from . import clock
        clock.toggle(self.app, button)

    def show_layouts(self):
        labels = layout_labels(wayfire_layouts())
        self.layout_label.set_text(labels[0] if labels else "")
        self.layout_button.set_tooltip_text("Keyboard layouts: %s" % ", ".join(labels))
        self.layout_button.set_visible(len(labels) > 1)

    # ---- what the right end shows ----
    def on_time(self, time_text, date_text):
        self.time_label.set_text(time_text)
        self.date_label.set_text(date_text)

    def on_status(self):
        status = self.status
        names = status_icons(status.network if status else None, status.volume if status else None,
                             status.battery if status else None)
        while len(self.status_images) < len(names):
            image = symbolic("image-missing", STATUS_ICON)
            self.icons_box.pack_start(image, False, False, 0)
            self.status_images.append(image)
        for i, image in enumerate(self.status_images):
            if i < len(names):
                image.set_from_icon_name(names[i], Gtk.IconSize.MENU)
                image.set_pixel_size(STATUS_ICON)
                image.show()
            else:
                image.hide()
        self.quick_button.set_tooltip_text(status.tooltip() if status else "Quick settings")


def start(app):
    return Panel(app)


if __name__ == "__main__":
    import sys
    from kiteshell import app as _app
    sys.exit(_app.run_alone("panel"))
