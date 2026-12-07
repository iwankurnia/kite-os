"""KiteOS Phone's phone, for the taskbar's quick-settings pill (owner,
2026-12-08: "the phone connection status also on the taskbar, grouped with
Wi-Fi, sound and power").

Nothing at all without KiteOS Phone (kite-phone) and a paired phone: the
paired-phones file is watched (inotify), and only with a phone in it is the
phone agent's bus name watched. While the agent runs its Changed signal says
when to look again (GetState, and GetPhoneStatus for the battery, which the
agent answers from what it last read and reads again at most every 10 s).
No timer of its own.
"""
import json
import os

PHONES = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"),
                      "kite", "phone", "phones.json")
NAME, PATH = "org.kiteos.Phone1", "/org/kiteos/Phone1"
ICON = "phone-symbolic"


def paired(path=None):
    try:
        with open(path or PHONES, encoding="utf-8") as f:
            return bool(json.load(f).get("phones"))
    except (OSError, ValueError, AttributeError):
        return False


def tooltip_line(state):
    """"Iwan's HOT 60 Pro+: connected by Wi-Fi, battery 82 %" or "...: not connected"."""
    if not state:
        return ""
    name = state.get("name") or "Phone"
    if not state.get("connected"):
        return "%s: not connected" % name
    line = "%s: connected by %s" % (name, "Wi-Fi" if state.get("wifi") else "cable")
    if state.get("battery") is not None:
        line += ", battery %d %%%s" % (state["battery"], ", charging" if state.get("charging") else "")
    return line


class PhoneLink:
    """state: None (no phone paired), else {name, connected, wifi, battery,
    charging}. CALLBACK() after every change."""

    def __init__(self, callback):
        self.callback = callback
        self.state = None
        self.watch = 0
        self.proxy = None
        self.monitor = None
        if not os.path.isdir("/usr/lib/kite/phone") and not os.environ.get("KITE_PHONE_ANYWAY"):
            return                                  # KiteOS Phone not installed
        from gi.repository import Gio, GLib
        try:
            self.monitor = Gio.File.new_for_path(PHONES).monitor_file(Gio.FileMonitorFlags.NONE, None)
            self.monitor.connect("changed", lambda *_a: self.on_paired())
        except GLib.Error:
            self.monitor = None
        self.on_paired()

    def on_paired(self):
        from gi.repository import Gio
        if paired():
            if not self.watch:
                self.watch = Gio.bus_watch_name(Gio.BusType.SESSION, NAME, Gio.BusNameWatcherFlags.NONE,
                                                self.on_agent, self.on_no_agent)
            if self.state is None:
                self.state = {"name": "Phone", "connected": False}
                self.callback()
        else:
            if self.watch:
                Gio.bus_unwatch_name(self.watch)
                self.watch = 0
            self.proxy = None
            if self.state is not None:
                self.state = None
                self.callback()

    def on_agent(self, *_a):
        from gi.repository import Gio, GLib

        def got(_src, res):
            try:
                self.proxy = Gio.DBusProxy.new_for_bus_finish(res)
            except GLib.Error:
                return
            self.proxy.connect("g-signal", lambda _p, _s, signal, _x: signal == "Changed" and self.ask())
            self.ask()
        Gio.DBusProxy.new_for_bus(Gio.BusType.SESSION, Gio.DBusProxyFlags.DO_NOT_LOAD_PROPERTIES, None,
                                  NAME, PATH, NAME, None, got)

    def on_no_agent(self, *_a):
        self.proxy = None
        if self.state is not None and self.state.get("connected"):
            self.state = dict(self.state, connected=False)
            self.callback()

    def call(self, method, args, done):
        from gi.repository import Gio, GLib
        if not self.proxy:
            return

        def finish(proxy, res):
            try:
                done(json.loads(proxy.call_finish(res).unpack()[0]))
            except (GLib.Error, ValueError):
                pass
        self.proxy.call(method, args, Gio.DBusCallFlags.NO_AUTO_START, 5000, None, finish)

    def ask(self):
        self.call("GetState", None, self.on_state)

    def on_state(self, state):
        from gi.repository import GLib
        phones = state.get("phones") or []
        if not phones:
            return
        ph = phones[0]
        new = {"name": ph.get("name") or "Phone", "connected": ph.get("state") == "device",
               "wifi": bool(ph.get("wifi"))}
        old = self.state or {}
        new["battery"], new["charging"] = old.get("battery"), old.get("charging")
        if new != self.state:
            self.state = new
            self.callback()
        if new["connected"]:
            self.call("GetPhoneStatus", GLib.Variant("(s)", (ph["id"],)), self.on_status)

    def on_status(self, st):
        if not self.state:
            return
        new = dict(self.state, battery=st.get("battery"), charging=bool(st.get("charging")))
        if new != self.state:
            self.state = new
            self.callback()
