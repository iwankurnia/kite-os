"""The taskbar: a 40 px bar along the bottom of the first monitor.

    Start | Task view | pinned and running apps ......... tray | network volume battery | clock

Start activates the shell's own `start` action when the shell has one (Start
is a part of the shell), else it runs `kite-start`. Task view is the
compositor's (`scale/toggle`). The three icons open quick settings, the clock
opens the calendar.

The bar is a layer-shell surface (namespace `kite-panel`, exclusive zone 40)
with a 1 px line along its top. When its monitor goes away it moves to the
one that is first then.

Costs while idle: the clock's wake once a minute; everything else waits for
signals (windows, tray items, network, battery, volume).
"""
import gi
gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gdk, GLib, Gtk, GtkLayerShell  # noqa: E402

from . import popup  # noqa: E402

NAMESPACE = "kite-panel"
HEIGHT = 40
ICON = 16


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

        bar = Gtk.Box()
        bar.get_style_context().add_class("panel-bar")
        self.window.add(bar)

        left = Gtk.Box(spacing=2)
        left.get_style_context().add_class("panel-left")
        self.start_button = self.button("kite-start-symbolic", "Start", self.on_start)
        self.start_button.get_style_context().add_class("start")
        self.taskview_button = self.button("kite-taskview-symbolic", "Task view", self.on_task_view)
        left.pack_start(self.start_button, False, False, 0)
        left.pack_start(self.taskview_button, False, False, 0)
        bar.pack_start(left, False, False, 0)

        try:
            from . import taskbar
            self.taskbar = taskbar.Taskbar(app)
            bar.pack_start(self.taskbar.widget, True, True, 0)
        except Exception as e:
            self.part_failed("taskbar", e)

        right = Gtk.Box(spacing=2)
        right.get_style_context().add_class("panel-right")
        bar.pack_end(right, False, False, 0)
        try:
            from . import tray
            self.tray = tray.Tray(app)
            right.pack_start(self.tray.widget, False, False, 0)
        except Exception as e:
            self.part_failed("tray", e)

        self.quick_button = Gtk.Button()
        self.quick_button.set_valign(Gtk.Align.CENTER)
        self.quick_button.get_style_context().add_class("panel-button")
        self.quick_button.get_style_context().add_class("quick")
        icons = Gtk.Box(spacing=10)
        self.network_icon = symbolic("network-offline-symbolic")
        self.volume_icon = symbolic("audio-volume-high-symbolic")
        self.battery_icon = symbolic("battery-level-100-symbolic")
        for image in (self.network_icon, self.volume_icon, self.battery_icon):
            image.set_no_show_all(True)
            icons.pack_start(image, False, False, 0)
        # shown when the computer has none of the three, so there is a button
        self.plain_icon = symbolic("emblem-system-symbolic")
        self.plain_icon.set_no_show_all(True)
        icons.pack_start(self.plain_icon, False, False, 0)
        self.quick_button.add(icons)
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

        self.display.connect("monitor-added", lambda *_a: self.place())
        self.display.connect("monitor-removed", lambda *_a: self.place())
        bar.show_all()
        self.place()

    @staticmethod
    def part_failed(name, error):
        print("kiteshell.panel: %s left out (%s: %s)" % (name, type(error).__name__, error), flush=True)

    @staticmethod
    def press_over():
        popup.press_done()
        return False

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

    # ---- the buttons ----
    def on_start(self, _button):
        if self.app.lookup_action("start") is not None:
            self.app.activate_action("start", None)
        else:
            spawn(["kite-start"])

    def on_task_view(self, _button):
        from . import wf
        popup.close_all()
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

    # ---- what the right end shows ----
    def on_time(self, time_text, date_text):
        self.time_label.set_text(time_text)
        self.date_label.set_text(date_text)

    def on_status(self):
        status = self.status
        shown = 0
        for image, state in ((self.network_icon, status.network if status else None),
                             (self.volume_icon, status.volume if status else None),
                             (self.battery_icon, status.battery if status else None)):
            if state:
                image.set_from_icon_name(state["icon"], Gtk.IconSize.MENU)
                shown += 1
            image.set_visible(bool(state))
        self.plain_icon.set_visible(shown == 0)
        self.quick_button.set_tooltip_text(status.tooltip() if status else "Quick settings")


def start(app):
    return Panel(app)


if __name__ == "__main__":
    import sys
    from kiteshell import app as _app
    sys.exit(_app.run_alone("panel"))
