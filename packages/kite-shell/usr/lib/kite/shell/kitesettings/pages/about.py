"""Settings > About: which KiteOS this is and what the computer is."""
import subprocess

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

import kiteui  # noqa: E402

from .. import sysinfo, widgets  # noqa: E402
from ..page import BasePage  # noqa: E402


def gather():
    """Everything the page shows; slow parts (dpkg) included, so call it off
    the main loop."""
    release = sysinfo.os_release()
    total, free = sysinfo.disk("/")
    return {"name": sysinfo.os_name(release), "version": release.get("VERSION") or release.get("VERSION_ID") or "",
            "packages": sysinfo.kite_packages(), "model": sysinfo.model(), "processor": sysinfo.processor(),
            "memory": sysinfo.memory_label(sysinfo.memory_bytes()), "disk": (total, free),
            "kernel": sysinfo.kernel()}


class Page(BasePage):
    id = "about"
    title = "About"
    icon = "help-about-symbolic"
    keywords = ("version", "kiteos", "update", "upgrade", "model", "processor", "cpu", "memory", "ram",
                "disk", "storage", "kernel", "linux", "system", "information")
    rows = (("updates", "Check for updates", "upgrade new version"),
            ("version", "KiteOS version"),
            ("model", "Computer"),
            ("processor", "Processor", "cpu"),
            ("memory", "Memory", "ram"),
            ("disk", "Disk", "storage space free"),
            ("kernel", "Linux kernel"))

    def build(self):
        self.values = {}
        head = Gtk.Box(spacing=16)
        logo = kiteui.icon_image("distributor-logo-kite", 56)
        if not Gtk.IconTheme.get_default().has_icon("distributor-logo-kite"):
            logo = kiteui.icon_image("computer-symbolic", 40)
        head.pack_start(logo, False, False, 0)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        text.set_valign(Gtk.Align.CENTER)
        self.name = kiteui.label("KiteOS", "kite-big-value")
        self.model_line = kiteui.label("", "kite-muted", wrap=True)
        text.pack_start(self.name, False, False, 0)
        text.pack_start(self.model_line, False, False, 0)
        head.pack_start(text, True, True, 0)
        self.update_button = kiteui.pill_button("Check for updates", suggested=True)
        self.update_button.connect("clicked", self.on_update)
        head.pack_end(self.update_button, False, False, 0)
        top = self.anchor("updates", kiteui.card_box(head, padding=16))

        system = kiteui.Card()
        for key in ("version", "kernel"):
            self.values[key] = widgets.value_label("…")
            system.add_row(self.row(key, control=self.values[key]))
        self.packages = kiteui.Row("KiteOS packages", "")
        system.add_row(self.packages)

        computer = kiteui.Card()
        for key in ("model", "processor", "memory", "disk"):
            self.values[key] = widgets.value_label("…")
            computer.add_row(self.row(key, control=self.values[key]))
        self.status = widgets.note("")
        self.status.set_no_show_all(True)
        return widgets.column(top, self.status, widgets.section("KiteOS", system),
                              widgets.section("This computer", computer))

    def shown(self):
        self.later(gather, self.fill)

    def fill(self, info):
        self.name.set_text(info["name"])
        self.model_line.set_text(info["model"] or "This computer")
        self.values["version"].set_text(info["version"] or info["name"])
        self.values["kernel"].set_text(info["kernel"])
        self.values["model"].set_text(info["model"] or "Not known")
        self.values["processor"].set_text(info["processor"] or "Not known")
        self.values["memory"].set_text(info["memory"] or "Not known")
        total, free = info["disk"]
        self.values["disk"].set_text("%s, %s free" % (kiteui.format_size(total), kiteui.format_size(free))
                                     if total else "Not known")
        if info["packages"]:
            self.packages.set_subtitle(",  ".join("%s %s" % p for p in info["packages"]))
        else:
            self.packages.set_subtitle("No KiteOS packages are installed here.")

    def on_update(self, _button):
        argv = sysinfo.terminal_command(
            "sudo kite-update; echo; printf 'Press Enter to close this window. '; read _")
        if argv is None:
            self.say("No terminal app was found. Run “sudo kite-update” in a terminal.")
            return
        try:
            subprocess.Popen(argv, stdin=subprocess.DEVNULL, start_new_session=True)
            self.say("")
        except OSError as e:
            self.say("The terminal could not be started: %s" % e)

    def say(self, text):
        self.status.set_text(text)
        self.status.set_visible(bool(text))
