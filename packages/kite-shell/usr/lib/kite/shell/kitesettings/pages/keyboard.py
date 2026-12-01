"""Settings > Keyboard: the layout, how keys repeat, the window keys, and the
list of shortcuts the compositor knows.

Choices go to the compositor through `kite-shell-config set input ...`, which
Wayfire applies at once. The shortcut list is read, never edited, from the
file Wayfire reads (~/.config/kite/wayfire.ini).
"""
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

import kiteui  # noqa: E402

from .. import util, widgets, xkb  # noqa: E402
from ..page import BasePage  # noqa: E402

KEY_STYLES = (("auto", "Automatic"), ("chromebook", "Chromebook"), ("standard", "Standard"))
KEY_STYLE_WORDS = {
    "auto": "Chosen from this computer's keyboard.",
    "chromebook": "The Search key opens Start, and the top row keys are the media keys.",
    "standard": "The Super key (the Windows key) opens Start; F1 to F12 keep their own names.",
}


def gather():
    """The current choices, read off the main loop (each is a call to
    kite-shell-config)."""
    layout = util.wf_get("input", "xkb_layout", "us") or "us"
    variant = util.wf_get("input", "xkb_variant", "") or ""
    try:
        delay = int(float(util.wf_get("input", "kb_repeat_delay", "400")))
        rate = int(float(util.wf_get("input", "kb_repeat_rate", "40")))
    except ValueError:
        delay, rate = 400, 40
    return {"layout": layout.split(",")[0].strip(), "variant": variant.split(",")[0].strip(),
            "delay": delay, "rate": rate, "chosen": util.keys_chosen(), "in_use": util.wf_keys(),
            "layouts": xkb.layouts(), "shortcuts": xkb.shortcuts(util.read_text(xkb.shortcuts_file()))}


class Page(BasePage):
    id = "keyboard"
    title = "Keyboard"
    icon = "input-keyboard-symbolic"
    keywords = ("layout", "language", "typing", "repeat", "shortcuts", "keys", "hotkeys", "chromebook",
                "super", "windows key", "search key")
    rows = (("layout", "Keyboard layout", "language qwerty azerty dvorak"),
            ("variant", "Variant", "dvorak colemak"),
            ("repeat", "Key repeat", "delay rate hold"),
            ("window-keys", "Window keys", "chromebook standard super search"),
            ("shortcuts", "Keyboard shortcuts", "keys hotkeys list"))

    def build(self):
        self.layouts = []
        self.layout = ""
        self.variant = ""
        self.loaded = False

        self.layout_button = kiteui.pill_button("…")
        self.layout_button.connect("clicked", self.on_choose_layout)
        self.variant_drop = widgets.dropdown([("", "Default")], "", self.on_variant, width=240)
        layout_card = kiteui.Card()
        layout_card.add_row(self.row("layout", "The letters your keys type", self.layout_button,
                                     icon="input-keyboard-symbolic"))
        self.variant_row = self.row("variant", "A different arrangement of the same language",
                                    self.variant_drop)
        layout_card.add_row(self.variant_row)
        widgets.show(self.variant_row, False)

        self.delay = widgets.slider(150, 1000, 50, 400, self.on_delay, settle_ms=400, width=200)
        self.rate = widgets.slider(5, 80, 5, 40, self.on_rate, settle_ms=400, width=200)
        self.delay_value = widgets.value_label("")
        self.delay_value.set_size_request(64, -1)
        self.rate_value = widgets.value_label("")
        self.rate_value.set_size_request(64, -1)
        repeat_card = kiteui.Card()
        repeat_card.add_row(self.row("repeat", "How long a key is held before it starts repeating",
                                     widgets.buttons(self.delay, self.delay_value), title="Delay before repeat"))
        repeat_card.add_row(kiteui.Row("Repeat speed", "How fast it repeats once it has started",
                                       control=widgets.buttons(self.rate, self.rate_value)))
        self.test = Gtk.Entry(placeholder_text="Hold a key here to try the speed")
        kiteui.add_class(self.test, "kite-field")
        self.test.set_margin_top(2)
        test_box = Gtk.Box()
        test_box.pack_start(self.test, True, True, 0)

        self.keys_pill = kiteui.pill_group(KEY_STYLES, self.on_keys, active="auto")
        self.keys_note = widgets.note("")
        keys_card = kiteui.Card()
        keys_card.add_row(self.row("window-keys", "Which keys open Start and do the window actions",
                                   self.keys_pill, title="Window keys"))

        self.shortcuts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self.shortcuts_section = self.anchor("shortcuts", self.shortcuts)
        return widgets.column(widgets.section("Layout", layout_card),
                              widgets.section("Typing", repeat_card), test_box,
                              widgets.section("Window keys", keys_card), self.keys_note,
                              widgets.section("Shortcuts", self.shortcuts_section))

    def shown(self):
        self.later(gather, self.fill)

    # ----------------------------------------------------------------- showing --
    def fill(self, info):
        self.loaded = True
        self.layouts = info["layouts"]
        self.layout, self.variant = info["layout"], info["variant"]
        self.show_layout()
        widgets.set_quietly(self.delay, lambda: self.delay.set_value(info["delay"]))
        widgets.set_quietly(self.rate, lambda: self.rate.set_value(info["rate"]))
        self.delay_value.set_text("%d ms" % info["delay"])
        self.rate_value.set_text("%d / s" % info["rate"])
        self.keys_pill.set_active_id(info["chosen"])
        self.show_keys_note(info["chosen"], info["in_use"])
        self.fill_shortcuts(info["shortcuts"])

    def show_layout(self):
        name = xkb.layout_name(self.layout, self.variant) if self.layouts else self.layout
        self.layout_button.set_label(name)
        variants = xkb.variants(self.layout) if self.layouts else [("", "Default")]
        self.variant_drop.set_items(variants, self.variant)
        widgets.show(self.variant_row, len(variants) > 1)

    def show_keys_note(self, chosen, in_use):
        text = KEY_STYLE_WORDS.get(chosen, "")
        if chosen == "auto" and in_use:
            text = "Automatic: this computer gets the %s keys. %s" % (in_use, KEY_STYLE_WORDS.get(in_use, ""))
        self.keys_note.set_text(text)

    def fill_shortcuts(self, found):
        for child in self.shortcuts.get_children():
            self.shortcuts.remove(child)
        if not found:
            self.shortcuts.pack_start(widgets.note("The shortcut list could not be read."), False, False, 0)
        for group in xkb.GROUPS:
            items = [f for f in found if f[0] == group]
            if not items:
                continue
            card = kiteui.Card()
            for _group, words, keys in items:
                holder = Gtk.Box(spacing=6)
                for alternative in keys.split(" or "):
                    holder.pack_start(kiteui.label(alternative, "kite-keys"), False, False, 0)
                card.add_row(kiteui.Row(words, control=holder))
            self.shortcuts.pack_start(widgets.section(group, card), False, False, 0)
        self.shortcuts.show_all()

    # ----------------------------------------------------------------- changes --
    def on_choose_layout(self, _button):
        if not self.layouts:
            return
        picked = widgets.choose_from_list(self.window, "Keyboard layout",
                                          [(c, n) for c, n in self.layouts], self.layout,
                                          placeholder="Search layouts")
        if picked is None or picked == self.layout:
            return
        self.layout, self.variant = picked, ""
        self.show_layout()
        kiteui.run_async(lambda: (util.wf_set("input", "xkb_layout", picked),
                                  util.wf_set("input", "xkb_variant", "")))

    def on_variant(self, variant):
        self.variant = variant
        kiteui.run_async(lambda: util.wf_set("input", "xkb_variant", variant))

    def on_delay(self, value):
        self.delay_value.set_text("%d ms" % value)
        kiteui.run_async(lambda: util.wf_set("input", "kb_repeat_delay", int(value)))

    def on_rate(self, value):
        self.rate_value.set_text("%d / s" % value)
        kiteui.run_async(lambda: util.wf_set("input", "kb_repeat_rate", int(value)))

    def on_keys(self, style):
        def done(in_use):
            self.show_keys_note(style, in_use)
            self.later(lambda: xkb.shortcuts(util.read_text(xkb.shortcuts_file())), self.fill_shortcuts)

        self.keys_note.set_text("Changing…")
        kiteui.run_async(lambda: util.wf_keys(style), done, lambda e: self.keys_note.set_text(str(e)))
