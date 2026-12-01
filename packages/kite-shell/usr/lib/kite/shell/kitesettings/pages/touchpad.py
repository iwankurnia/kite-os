"""Settings > Mouse and touchpad: tap to click, scrolling, pointer speed.

What is shown follows what the computer has (a laptop's touchpad, a mouse);
a desktop without either gets a short note. Choices go through
`kite-shell-config set input ...`; Wayfire applies them at once. The option
names are those of /usr/share/wayfire/metadata/input.xml.
"""
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

import kiteui  # noqa: E402

from .. import sysinfo, util, widgets  # noqa: E402
from ..page import BasePage  # noqa: E402

BOOLS = {"tap_to_click": True, "natural_scroll": True, "disable_touchpad_while_typing": True,
         "mouse_natural_scroll": False, "left_handed_mode": False}
SPEEDS = ("touchpad_cursor_speed", "mouse_cursor_speed")


def gather():
    values = {name: util.wf_bool("input", name, default) for name, default in BOOLS.items()}
    for name in SPEEDS:
        try:
            values[name] = float(util.wf_get("input", name, "0") or 0)
        except ValueError:
            values[name] = 0.0
    values["devices"] = sysinfo.pointing_devices()
    return values


def speed_words(value):
    """-1 .. 1 as the 0 to 100 % scale people see."""
    return "%d %%" % round((value + 1) * 50)


class Page(BasePage):
    id = "touchpad"
    title = "Mouse and touchpad"
    icon = "input-touchpad-symbolic"
    keywords = ("touchpad", "trackpad", "mouse", "tap", "click", "scroll", "natural", "pointer", "speed",
                "left-handed", "left handed", "cursor")
    rows = (("tap", "Tap to click", "touchpad tap"),
            ("touch-scroll", "Natural scrolling", "touchpad reverse scroll direction"),
            ("typing", "Pause while typing", "touchpad palm disable"),
            ("touch-speed", "Touchpad pointer speed", "touchpad cursor"),
            ("mouse-scroll", "Natural scrolling (mouse)", "mouse wheel reverse"),
            ("mouse-speed", "Mouse pointer speed", "mouse cursor"),
            ("left-handed", "Left-handed", "buttons swap"))

    def build(self):
        self.switches = {}
        self.sliders = {}
        self.value_labels = {}

        touch = kiteui.Card()
        touch.add_row(self.switch_row("tap", "tap_to_click", "A light tap counts as a click"))
        touch.add_row(self.switch_row("touch-scroll", "natural_scroll", "Content follows your fingers, as on a phone",
                                      "Natural scrolling"))
        touch.add_row(self.switch_row("typing", "disable_touchpad_while_typing",
                                      "Stops the pointer jumping while you type", "Pause while typing"))
        touch.add_row(self.slider_row("touch-speed", "touchpad_cursor_speed", "How far the pointer moves",
                                      "Pointer speed"))
        self.touch_section = widgets.section("Touchpad", touch)

        mouse = kiteui.Card()
        mouse.add_row(self.switch_row("mouse-scroll", "mouse_natural_scroll", "The wheel moves the content, not the view",
                                      "Natural scrolling"))
        mouse.add_row(self.slider_row("mouse-speed", "mouse_cursor_speed", "How far the pointer moves", "Pointer speed"))
        self.mouse_section = widgets.section("Mouse", mouse)

        both = kiteui.Card()
        both.add_row(self.switch_row("left-handed", "left_handed_mode", "The left and right buttons swap places"))
        self.both_section = widgets.section("Buttons", both)

        self.empty = Gtk.Box()
        self.empty.pack_start(kiteui.empty_state("input-mouse-symbolic", "No mouse or touchpad found",
                                                 "Plug in a mouse and its settings appear here."),
                              True, True, 0)
        for part in (self.touch_section, self.mouse_section, self.both_section, self.empty):
            widgets.show(part, False)
        return widgets.column(self.empty, self.touch_section, self.mouse_section, self.both_section)

    def switch_row(self, key, option, subtitle, title=None):
        switch = widgets.switch(BOOLS[option], lambda on: self.set_option(option, "true" if on else "false"))
        self.switches[option] = switch
        return self.row(key, subtitle, switch, title=title)

    def slider_row(self, key, option, subtitle, title=None):
        slider = widgets.slider(-1.0, 1.0, 0.1, 0.0, lambda v: self.set_speed(option, v), settle_ms=250,
                                width=200)
        label = widgets.value_label(speed_words(0.0))
        label.set_size_request(48, -1)
        self.sliders[option] = slider
        self.value_labels[option] = label
        return self.row(key, subtitle, widgets.buttons(slider, label), title=title)

    def shown(self):
        self.later(gather, self.fill)

    def fill(self, values):
        for option, switch in self.switches.items():
            switch.set_quietly(values[option])
        for option, slider in self.sliders.items():
            widgets.set_quietly(slider, lambda s=slider, o=option: s.set_value(values[o]))
            self.value_labels[option].set_text(speed_words(values[option]))
        have = values["devices"]
        touchpad, mouse = have["touchpad"], have["mouse"]
        widgets.show(self.touch_section, touchpad)
        widgets.show(self.mouse_section, mouse)
        widgets.show(self.both_section, touchpad or mouse)
        widgets.show(self.empty, not (touchpad or mouse))

    def set_option(self, option, value):
        kiteui.run_async(lambda: util.wf_set("input", option, value))

    def set_speed(self, option, value):
        value = round(value, 2)
        self.value_labels[option].set_text(speed_words(value))
        kiteui.run_async(lambda: util.wf_set("input", option, value))
