"""Settings > Sound: the output and input device, and volume and mute for
each, through pactl (PipeWire's or PulseAudio's server).

While the page is on screen one `pactl subscribe` runs and tells it about
changes made elsewhere (the volume keys, another app); hidden() ends it.
Nothing is polled.
"""
import time

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

import kiteui  # noqa: E402

from .. import sound, widgets  # noqa: E402
from ..page import BasePage  # noqa: E402

HANDS_OFF = 0.6             # seconds a slider is left alone after the person moved it


class Side:
    """One half of the page: output (sinks) or input (sources)."""

    def __init__(self, page, inputs):
        self.page = page
        self.inputs = inputs
        self.device = None          # name of the device the controls act on
        self.touched = 0.0
        self.icon = kiteui.icon_image(sound.volume_icon(0, False, inputs), 20)
        self.devices = widgets.dropdown([], None, self.on_device, width=260)
        self.slider = widgets.slider(0, 100, 1, 0, self.on_volume, settle_ms=30)
        self.percent = kiteui.label("0 %", "kite-muted", xalign=1.0)
        self.percent.set_width_chars(5)
        self.mute = widgets.switch(False, self.on_mute)
        volume = Gtk.Box(spacing=10)
        volume.pack_start(self.slider, False, False, 0)
        volume.pack_start(self.percent, False, False, 0)
        prefix = "input" if inputs else "output"
        self.card = kiteui.Card()
        self.device_row = self.card.add_row(page.row(prefix + "-device", control=self.devices))
        self.volume_row = self.card.add_row(page.row(prefix + "-volume", control=volume, icon=self.icon))
        self.mute_row = self.card.add_row(page.row(prefix + "-mute", control=self.mute))
        self.none = kiteui.Card()
        self.none.add_row(kiteui.Row("No microphone was found" if inputs else "No speakers or headphones were found",
                                     "Plug one in, or connect one with Bluetooth."))
        self.section = widgets.section("Input" if inputs else "Output", self.card, self.none)

    def fill(self, devices, default_name):
        devices = [d for d in devices if d["name"] != "auto_null"]
        chosen = sound.chosen(devices, default_name)
        widgets.show(self.card, chosen is not None)
        widgets.show(self.none, chosen is None)
        if chosen is None:
            self.device = None
            return
        self.device = chosen["name"]
        self.devices.set_items([(d["name"], d["description"]) for d in devices], chosen["name"])
        self.devices.set_sensitive(len(devices) > 1)
        if time.monotonic() - self.touched > HANDS_OFF and not self.slider.is_settling():
            self.slider.set_quietly(min(100, chosen["percent"]))
            self.show_level(chosen["percent"], chosen["muted"])
        self.mute.set_quietly(chosen["muted"])

    def show_level(self, percent, muted):
        self.percent.set_text("%d %%" % percent)
        self.icon.set_from_icon_name(sound.volume_icon(percent, muted, self.inputs), Gtk.IconSize.BUTTON)
        self.icon.set_pixel_size(20)

    def on_device(self, name):
        kiteui.run_async(lambda: sound.set_default(name, self.inputs), lambda _ok: self.page.queue_refresh())

    def on_volume(self, value):
        if self.device is None:
            return
        self.touched = time.monotonic()
        percent, device = int(round(value)), self.device
        self.show_level(percent, self.mute.get_active())
        kiteui.run_async(lambda: sound.set_volume(device, percent, self.inputs))

    def on_mute(self, muted):
        if self.device is None:
            return
        device = self.device
        self.show_level(int(self.slider.get_value()), muted)
        kiteui.run_async(lambda: sound.set_mute(device, muted, self.inputs))


class Page(BasePage):
    id = "sound"
    title = "Sound"
    icon = "audio-volume-high-symbolic"
    keywords = ("volume", "audio", "speakers", "headphones", "microphone", "mic", "mute", "output", "input",
                "loud", "quiet")
    rows = (("output-device", "Output device", "speakers headphones hdmi"),
            ("output-volume", "Volume", "loud quiet"),
            ("output-mute", "Mute", "silent"),
            ("input-device", "Input device", "microphone mic"),
            ("input-volume", "Microphone volume", "mic level"),
            ("input-mute", "Mute the microphone", "mic silent"))

    def build(self):
        self.watcher = None
        self.stream = None
        self.refresh_queued = 0
        self.output = Side(self, inputs=False)
        self.input = Side(self, inputs=True)
        self.empty = Gtk.Box()
        self.empty.pack_start(kiteui.empty_state(
            "audio-volume-muted-symbolic", "No sound devices",
            "The sound service is not running, so there is nothing to set here."), True, True, 0)
        widgets.show(self.empty, False)
        self.parts = widgets.column(self.output.section, self.input.section)
        return widgets.column(self.empty, self.parts)

    # ------------------------------------------------------------ life cycle --
    def shown(self):
        self.refresh()
        self.watch()

    def hidden(self):
        if self.refresh_queued:
            GLib.source_remove(self.refresh_queued)
            self.refresh_queued = 0
        if self.watcher is not None:
            self.watcher.force_exit()
            self.watcher = None
            self.stream = None

    def watch(self):
        """Hear about changes made elsewhere: one `pactl subscribe`."""
        if self.watcher is not None:
            return
        try:
            self.watcher = Gio.Subprocess.new(["pactl", "subscribe"], Gio.SubprocessFlags.STDOUT_PIPE
                                              | Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error:
            self.watcher = None
            return
        self.stream = Gio.DataInputStream.new(self.watcher.get_stdout_pipe())
        self.stream.read_line_async(GLib.PRIORITY_DEFAULT, None, self.on_event, self.watcher)

    def on_event(self, stream, result, watcher):
        try:
            line, _length = stream.read_line_finish_utf8(result)
        except GLib.Error:
            line = None
        if watcher is not self.watcher:
            return                                  # the page was hidden meanwhile
        if line is None:                            # the sound server went away
            self.watcher = None
            self.stream = None
            self.queue_refresh()
            return
        if any(word in line for word in ("sink", "source", "server", "card")) and "-input" not in line \
                and "-output" not in line:
            self.queue_refresh()
        stream.read_line_async(GLib.PRIORITY_DEFAULT, None, self.on_event, watcher)

    # ----------------------------------------------------------------- showing --
    def queue_refresh(self, *_):
        if not self.refresh_queued and self.on_screen:
            self.refresh_queued = GLib.timeout_add(120, self.refresh)

    def refresh(self):
        self.refresh_queued = 0
        self.later(sound.read_state, self.fill)
        return False

    def fill(self, state):
        widgets.show(self.empty, not state["available"])
        if not state["available"]:
            widgets.show(self.parts, False)
            return
        widgets.show(self.parts)
        self.output.fill(state["sinks"], state["default_sink"])
        self.input.fill(state["sources"], state["default_source"])
        if self.watcher is None:
            self.watch()
