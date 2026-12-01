"""Settings > Appearance: the wallpaper, text size, pointer size, icons.

The wallpaper goes into ~/.config/kite/desktop.json, which the shell
watches; the shell then takes the accent colour from the picture. The other
choices are GSettings keys (org.gnome.desktop.interface), which GTK reads at
once; the pointer size is also given to the compositor.
"""
import os

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

import kiteui  # noqa: E402

from .. import looks, util, widgets  # noqa: E402
from ..page import BasePage  # noqa: E402

SCHEMA = "org.gnome.desktop.interface"
THUMB = (136, 77)


def interface_settings():
    source = Gio.SettingsSchemaSource.get_default()
    if source is None or source.lookup(SCHEMA, True) is None:
        return None
    return Gio.Settings.new(SCHEMA)


class Page(BasePage):
    id = "appearance"
    title = "Appearance"
    icon = "preferences-desktop-wallpaper-symbolic"
    keywords = ("wallpaper", "background", "picture", "theme", "colour", "color", "accent", "font", "text size",
                "cursor", "pointer", "icons", "look")
    rows = (("wallpaper", "Wallpaper", "background picture desktop"),
            ("accent", "Accent colour", "color theme highlight"),
            ("text-size", "Text size", "font bigger larger smaller"),
            ("cursor-size", "Pointer size", "cursor mouse arrow bigger"),
            ("icons", "Icons", "icon theme papirus"),
            ("taskbar-align", "Taskbar alignment", "taskbar start centre center left panel"))

    def build(self):
        self.settings = interface_settings()
        self.children = {}              # wallpaper path -> its flow box child
        self.current = None
        self.loaded = False

        self.flow = Gtk.FlowBox()
        kiteui.add_class(self.flow, "kite-pictures")
        self.flow.set_selection_mode(Gtk.SelectionMode.NONE)
        self.flow.set_activate_on_single_click(True)
        self.flow.set_homogeneous(True)
        self.flow.set_min_children_per_line(2)
        self.flow.set_max_children_per_line(4)
        self.flow.set_column_spacing(4)
        self.flow.set_row_spacing(4)
        self.flow.connect("child-activated", self.on_wallpaper)
        choose = kiteui.pill_button("Choose a picture…", icon="folder-pictures-symbolic")
        choose.connect("clicked", self.on_choose)
        choose.set_halign(Gtk.Align.START)
        choose.set_margin_start(14)
        choose.set_margin_bottom(14)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.pack_start(self.flow, False, False, 0)
        box.pack_start(choose, False, False, 0)
        kiteui.add_class(box, "kite-card")
        self.anchor("wallpaper", box)

        accent = kiteui.Card()
        accent.add_row(self.row("accent", "Buttons, switches and highlights take their colour from the "
                                "wallpaper. Choose another picture to change it.",
                                icon="applications-graphics-symbolic"))

        self.text_size = widgets.dropdown([("%.2f" % v, label) for v, label in looks.TEXT_SIZES], None,
                                          self.on_text_size, width=170)
        self.cursor_size = widgets.dropdown([(str(v), label) for v, label in looks.CURSOR_SIZES], None,
                                            self.on_cursor_size, width=170)
        self.icons = widgets.dropdown([], None, self.on_icons, width=220)
        sizes = kiteui.Card()
        sizes.add_row(self.row("text-size", "For every app that follows the system's setting", self.text_size))
        sizes.add_row(self.row("cursor-size", "New windows show the new size", self.cursor_size))
        sizes.add_row(self.row("icons", "The pictures of apps and files", self.icons))
        self.align = kiteui.pill_group((("center", "Centre"), ("left", "Left")), self.on_align,
                                       active=util.read_desktop().get("taskbar_align", "center"))
        taskbar = kiteui.Card()
        taskbar.add_row(self.row("taskbar-align", "Where Start and the apps sit on the taskbar", self.align))
        parts = [widgets.section("Wallpaper", box), accent, widgets.section("Taskbar", taskbar),
                 widgets.section("Text, pointer and icons", sizes)]
        if self.settings is None:
            for control in (self.text_size, self.cursor_size, self.icons):
                control.set_sensitive(False)
            parts.append(widgets.note("The desktop's settings store (gsettings-desktop-schemas) is not "
                                      "installed, so sizes and icons cannot be changed here."))
        return widgets.column(*parts)

    # ----------------------------------------------------------------- showing --
    def shown(self):
        self.current = util.read_desktop().get("wallpaper")
        self.align.set_active_id(util.read_desktop().get("taskbar_align", "center"))
        if not self.loaded:
            self.loaded = True
            self.later(self.load_thumbnails, self.fill_wallpapers)
        else:
            self.mark_current()
        if self.settings is not None:
            scale = self.settings.get_double("text-scaling-factor")
            self.text_size.set_quietly("%.2f" % looks.nearest(looks.TEXT_SIZES, scale))
            self.cursor_size.set_quietly(str(looks.nearest(looks.CURSOR_SIZES, self.settings.get_int("cursor-size"))))
            self.later(looks.icon_themes, self.fill_icons)

    def load_thumbnails(self):
        """[(path, name, pixbuf)] for KiteOS's wallpapers and, if it is not
        one of them, the picture in use. Runs off the main loop."""
        items = looks.wallpapers()
        if self.current and self.current not in [p for p, _ in items] and os.path.isfile(self.current):
            items.append((self.current, "Your picture"))
        out = []
        for path, name in items:
            try:
                out.append((path, name, widgets.load_cover(path, *THUMB)))
            except GLib.Error:
                continue
        return out

    def fill_wallpapers(self, items):
        for path, name, pixbuf in items:
            self.add_thumbnail(path, name, pixbuf)
        if not items:
            self.flow.add(kiteui.label("No wallpapers are installed. Choose a picture of your own.",
                                       "kite-muted", wrap=True))
        self.flow.show_all()
        self.mark_current()

    def add_thumbnail(self, path, name, pixbuf):
        picture = widgets.Picture(THUMB[0], THUMB[1], radius=4)
        picture.set_pixbuf(pixbuf)
        child = Gtk.FlowBoxChild()
        child.add(picture)
        child.path = path
        child.set_tooltip_text(name)
        child.set_halign(Gtk.Align.CENTER)
        self.children[path] = child
        self.flow.add(child)
        return child

    def mark_current(self):
        for path, child in self.children.items():
            context = child.get_style_context()
            if path == self.current:
                context.add_class("kite-chosen")
            else:
                context.remove_class("kite-chosen")

    def fill_icons(self, themes):
        current = self.settings.get_string("icon-theme")
        if current and current not in [t[0] for t in themes]:
            themes = [(current, current)] + themes
        self.icons.set_items(themes, current)
        self.icons.set_sensitive(len(themes) > 1)

    # ----------------------------------------------------------------- changes --
    def set_wallpaper(self, path):
        try:
            util.write_desktop(wallpaper=path)
        except OSError as e:
            kiteui.message(self.window, "The wallpaper could not be saved", str(e), error=True)
            return
        self.current = path
        self.mark_current()

    def on_wallpaper(self, _flow, child):
        if getattr(child, "path", None):
            self.set_wallpaper(child.path)

    def on_choose(self, _button):
        path = widgets.choose_picture(self.window, "Choose a wallpaper")
        if not path:
            return
        if path not in self.children:
            try:
                self.add_thumbnail(path, "Your picture", widgets.load_cover(path, *THUMB)).show_all()
            except GLib.Error as e:
                kiteui.message(self.window, "That picture could not be opened", e.message, error=True)
                return
        self.set_wallpaper(path)

    def on_text_size(self, value):
        self.settings.set_double("text-scaling-factor", float(value))

    def on_cursor_size(self, value):
        self.settings.set_int("cursor-size", int(value))
        kiteui.run_async(lambda: util.wf_set("input", "cursor_size", int(value)))

    def on_icons(self, theme):
        self.settings.set_string("icon-theme", theme)

    def on_align(self, value):
        try:
            util.write_desktop(taskbar_align=value)
        except OSError as e:
            kiteui.message(self.window, "The setting could not be saved", str(e), error=True)
