"""Quick settings: the card behind the network, volume and battery icons.

    Wi-Fi tile        state, on/off, and a way into Settings > Network
                      (NetworkManager; shown only with a Wi-Fi device)
    Bluetooth tile    only with an adapter (BlueZ)
    Do not disturb    only when the shell has a `do-not-disturb` action
    Volume            slider and mute        } through kiteshell.media;
    Brightness        slider                 } hidden when it has none
    Power mode        a tile stepping Battery saver / Balanced / Best performance,
                      read from /run/kite/power, set with `pkexec kite-power ...`
    Battery           percentage and time left (UPower), hidden without one
    Settings, Lock and a power menu (Sleep, Restart, Shut down, Sign out)

`Status` is the small always-on part: it tells the panel which three icons
to show. It only waits for signals (NetworkManager, UPower, the volume's
`changed`). Everything else (Bluetooth, brightness, the power mode file, the
do-not-disturb state) is listened to only while the card is open.

Costs while idle: no timer. Wakes when the network, the battery's numbers or
the volume change.
"""
import os

POWER_STATE = os.environ.get("KITE_POWER_STATE", "/run/kite/power")
KITE_POWER = os.environ.get("KITE_POWER", "/usr/sbin/kite-power")
SAVER, BALANCED, PERFORMANCE = 0, 1, 2
WANT = {SAVER: "saver", BALANCED: "balanced", PERFORMANCE: "full"}
MODES = ("saving", "balanced", "ac", "full")

BLUEZ = "org.bluez"


# ---------------------------------------------------------------- data

def wifi_icon(strength):
    """The icon for a Wi-Fi signal of STRENGTH per cent."""
    if strength is None:
        return "network-wireless-signal-none-symbolic"
    if strength >= 75:
        return "network-wireless-signal-excellent-symbolic"
    if strength >= 50:
        return "network-wireless-signal-good-symbolic"
    if strength >= 25:
        return "network-wireless-signal-ok-symbolic"
    if strength > 0:
        return "network-wireless-signal-weak-symbolic"
    return "network-wireless-signal-none-symbolic"


def network_state(has_wifi, wifi_on, kind=None, name=None, ssid=None, strength=None,
                  connecting=False):
    """What to show for the network. KIND is the type of the connection the
    computer is using ("802-11-wireless", "802-3-ethernet", ... or None)."""
    state = {"wifi": bool(has_wifi), "wifi_on": bool(has_wifi and wifi_on)}
    if kind == "802-11-wireless":
        state.update(icon=wifi_icon(strength), detail=ssid or name or "Connected",
                     tooltip="Wi-Fi: %s" % (ssid or name or "connected"))
    elif kind:
        wired = kind == "802-3-ethernet"
        label = "Wired network" if wired else (name or "Connected")
        state.update(icon="network-wired-symbolic",
                     detail="On" if state["wifi_on"] else "Off", tooltip=label)
    elif connecting:
        state.update(icon="network-wireless-acquiring-symbolic" if state["wifi_on"]
                     else "network-wired-acquiring-symbolic",
                     detail="Connecting", tooltip="Connecting")
    elif has_wifi and not wifi_on:
        state.update(icon="network-wireless-disabled-symbolic", detail="Off", tooltip="Wi-Fi is off")
    elif has_wifi:
        state.update(icon="network-wireless-offline-symbolic", detail="Not connected",
                     tooltip="Not connected")
    else:
        state.update(icon="network-offline-symbolic", detail="Not connected",
                     tooltip="Not connected")
    return state


def volume_icon(percent, muted):
    if muted or percent <= 0:
        return "audio-volume-muted-symbolic"
    if percent < 34:
        return "audio-volume-low-symbolic"
    if percent < 67:
        return "audio-volume-medium-symbolic"
    return "audio-volume-high-symbolic"


def battery_icon(percent, charging=False, full=False):
    """battery-level-N0[-charging]-symbolic, as the icon themes name them."""
    level = max(0, min(100, int(round(percent / 10.0)) * 10))
    if full or (charging and level >= 100):
        return "battery-level-100-charged-symbolic"
    return "battery-level-%d%s-symbolic" % (level, "-charging" if charging else "")


def duration_text(seconds):
    """"3 h 20 min", "45 min"; "" when there is nothing sensible to say."""
    minutes = int(round(seconds / 60.0))
    if minutes <= 0 or minutes > 60 * 99:
        return ""
    hours, minutes = divmod(minutes, 60)
    if hours and minutes:
        return "%d h %d min" % (hours, minutes)
    if hours:
        return "%d h" % hours
    return "%d min" % minutes


def battery_text(percent, state, seconds=0):
    """STATE: "charging", "discharging", "full" or anything else."""
    text = "%d %%" % int(round(percent))
    left = duration_text(seconds)
    if state == "full":
        return text + " · Fully charged"
    if state == "charging":
        return text + (" · %s until full" % left if left else " · Charging")
    if state == "discharging":
        return text + (" · %s left" % left if left else "")
    return text + " · Plugged in"


def power_mode(path=None):
    """The mode kite-power wrote, or None when this computer has none."""
    try:
        with open(path or POWER_STATE, encoding="utf-8") as f:
            mode = f.read().strip()
    except OSError:
        return None
    return mode if mode in MODES else "ac"


def mode_stop(mode):
    """Where the Batt / Bal / Pow slider stands for a mode."""
    return {"saving": SAVER, "balanced": BALANCED}.get(mode, PERFORMANCE)


def mode_name(mode):
    return {"saving": "Battery saver", "balanced": "Balanced"}.get(mode, "Best performance")


def stop_name(stop):
    return ("Battery saver", "Balanced", "Best performance")[stop]


def stop_icon(stop):
    return ("power-profile-power-saver-symbolic", "power-profile-balanced-symbolic",
            "power-profile-performance-symbolic")[stop]


def next_stop(stop):
    """The power-mode tile steps Battery saver -> Balanced -> Best performance
    -> Battery saver."""
    return (stop + 1) % 3


def bluetooth_state(objects):
    """From BlueZ's GetManagedObjects: {"adapters": [paths], "powered": bool,
    "connected": [device names]}."""
    adapters, powered, connected = [], False, []
    for path, interfaces in sorted((objects or {}).items()):
        adapter = interfaces.get("org.bluez.Adapter1")
        if adapter is not None:
            adapters.append(path)
            powered = powered or bool(adapter.get("Powered"))
        device = interfaces.get("org.bluez.Device1")
        if device is not None and device.get("Connected"):
            connected.append(device.get("Alias") or device.get("Name") or device.get("Address") or "Device")
    return {"adapters": adapters, "powered": powered, "connected": connected}


def bluetooth_detail(state):
    if not state["powered"]:
        return "Off"
    if len(state["connected"]) == 1:
        return state["connected"][0]
    if state["connected"]:
        return "%d devices" % len(state["connected"])
    return "On"


def session_end_commands(session_id):
    """What "Sign out" runs, in order, until one works."""
    commands = []
    if session_id:
        commands.append(["loginctl", "terminate-session", session_id])
    return commands


# ---- the Wi-Fi and Bluetooth choosers (data only) ----

def ap_secured(flags=0, wpa_flags=0, rsn_flags=0):
    """An access point asks for a key when it has the privacy flag or any
    WPA/RSN flags (NetworkManager's NM80211ApFlags / ApSecurityFlags)."""
    return bool((flags or 0) & 0x1 or wpa_flags or rsn_flags)


def merge_networks(aps, active_ssid=None):
    """APS: [{"ssid", "strength", "secured", "path"}], one per access point
    (several per network for meshes and 2.4/5 GHz pairs). One entry per
    network name, with the strongest access point's path and strength,
    secured when any of its access points is. Hidden networks (no name) are
    left out. The network in use first, then by strength, then by name."""
    best = {}
    for ap in aps:
        ssid = ap.get("ssid") or ""
        if not ssid.strip():
            continue
        strength = int(ap.get("strength") or 0)
        net = best.get(ssid)
        if net is None:
            net = best[ssid] = {"ssid": ssid, "strength": strength, "secured": bool(ap.get("secured")),
                                "path": ap.get("path"), "active": False}
        else:
            net["secured"] = net["secured"] or bool(ap.get("secured"))
            if strength > net["strength"]:
                net["strength"], net["path"] = strength, ap.get("path")
    for net in best.values():
        net["active"] = active_ssid is not None and net["ssid"] == active_ssid
        net["icon"] = wifi_icon(net["strength"])
    return sorted(best.values(), key=lambda n: (not n["active"], -n["strength"], n["ssid"].casefold()))


def network_subtitle(net, connecting=False):
    if net.get("active"):
        return "Connected, secured" if net.get("secured") else "Connected"
    if connecting:
        return "Connecting…"
    return "Secured" if net.get("secured") else "Open"


def password_ok(text, secured):
    """WPA keys are 8 to 63 characters (or 64 hexadecimal digits)."""
    if not secured:
        return True
    text = text or ""
    return 8 <= len(text) <= 63 or (len(text) == 64 and all(c in "0123456789abcdefABCDEF" for c in text))


BT_ICONS = {
    "audio-headphones": "audio-headphones-symbolic", "audio-headset": "audio-headset-symbolic",
    "audio-card": "audio-speakers-symbolic", "input-keyboard": "input-keyboard-symbolic",
    "input-mouse": "input-mouse-symbolic", "input-tablet": "input-tablet-symbolic",
    "input-gaming": "input-gaming-symbolic", "phone": "smartphone-symbolic",
    "computer": "computer-symbolic",
}


def bluetooth_devices(objects):
    """From BlueZ's GetManagedObjects: [{"path", "name", "icon", "paired",
    "connected"}], connected first, then paired, then the others, by name.
    Devices nearby without a name (only an address) come last."""
    out = []
    for path, interfaces in (objects or {}).items():
        dev = interfaces.get("org.bluez.Device1")
        if dev is None:
            continue
        name = dev.get("Alias") or dev.get("Name") or dev.get("Address") or "Device"
        named = bool(dev.get("Name") or (dev.get("Alias") and dev.get("Alias") != dev.get("Address")))
        out.append({"path": path, "name": name, "named": named,
                    "icon": BT_ICONS.get(dev.get("Icon") or "", "bluetooth-symbolic"),
                    "paired": bool(dev.get("Paired")), "connected": bool(dev.get("Connected"))})
    return sorted(out, key=lambda d: (not d["connected"], not d["paired"], not d["named"],
                                      d["name"].casefold()))


def device_state_text(dev, busy=None):
    if busy:
        return busy
    if dev.get("connected"):
        return "Connected"
    if dev.get("paired"):
        return "Paired"
    return "Not paired"


def device_action(dev):
    """The button an expanded device row offers."""
    if dev.get("connected"):
        return "Disconnect"
    if dev.get("paired"):
        return "Connect"
    return "Pair"


# ---------------------------------------------------------------- always on

class Status:
    """Network, volume and battery, for the panel's button and the card."""

    def __init__(self):
        self.listeners = []
        self.network = None             # dict from network_state(), None without NetworkManager
        self.battery = None             # {"icon", "text", "percent"}, None without a battery
        self.volume = None              # {"icon", "percent", "muted"}, None without sound
        self.client = None              # NM.Client
        self.nm_handlers = {}           # NM object -> [handler ids]
        self.ap = None
        self.upower = None
        self.device = None
        self.level = None               # media.volume()
        self.level_handler = 0
        self.start_network()
        self.start_battery()
        self.start_volume()

    def listen(self, callback):
        self.listeners.append(callback)

    def unlisten(self, callback):
        if callback in self.listeners:
            self.listeners.remove(callback)

    def tell(self):
        for callback in list(self.listeners):
            try:
                callback()
            except Exception as e:
                print("kiteshell.quick: %s" % e)

    # ---- network ----
    def start_network(self):
        try:
            import gi
            gi.require_version("NM", "1.0")
            from gi.repository import NM
            NM.Client.new_async(None, self.on_client)
        except (ImportError, ValueError) as e:
            print("kiteshell.quick: no NetworkManager library (%s)" % e)

    def on_client(self, _source, result):
        from gi.repository import GLib, NM
        try:
            self.client = NM.Client.new_finish(result)
        except GLib.Error as e:
            print("kiteshell.quick: NetworkManager: %s" % e.message)
            return
        for signal in ("notify::nm-running", "notify::primary-connection",
                       "notify::activating-connection", "notify::wireless-enabled",
                       "device-added", "device-removed"):
            self.client.connect(signal, lambda *_a: self.update_network())
        self.update_network()

    def watch(self, obj, *signals):
        if obj in self.nm_handlers:
            return
        self.nm_handlers[obj] = [obj.connect(s, lambda *_a: self.update_network()) for s in signals]

    def unwatch(self, obj):
        for handler in self.nm_handlers.pop(obj, []):
            obj.disconnect(handler)

    def update_network(self):
        from gi.repository import NM
        client = self.client
        state = None
        if client is not None and client.get_nm_running():
            wifi = [d for d in client.get_devices() if d.get_device_type() == NM.DeviceType.WIFI]
            for device in [o for o in self.nm_handlers if o not in wifi and o is not self.ap]:
                self.unwatch(device)
            ap = None
            for device in wifi:
                self.watch(device, "notify::active-access-point")
                ap = ap or device.get_active_access_point()
            if ap is not self.ap:
                if self.ap is not None:
                    self.unwatch(self.ap)
                self.ap = ap
                if ap is not None:
                    self.watch(ap, "notify::strength")
            ssid = strength = None
            if ap is not None:
                raw = ap.get_ssid()
                ssid = NM.utils_ssid_to_utf8(raw.get_data()) if raw is not None else None
                strength = ap.get_strength()
            primary = client.get_primary_connection()
            state = network_state(bool(wifi), client.wireless_get_enabled(),
                                  primary.get_connection_type() if primary else None,
                                  primary.get_id() if primary else None, ssid, strength,
                                  client.get_activating_connection() is not None)
        if state != self.network:
            self.network = state
            self.tell()

    def set_wifi(self, on):
        from gi.repository import GLib, NM
        if self.client is None:
            return
        try:
            self.client.dbus_set_property(NM.DBUS_PATH, NM.DBUS_INTERFACE, "WirelessEnabled",
                                          GLib.Variant("b", bool(on)), -1, None, None, None)
        except (AttributeError, TypeError):
            self.client.wireless_set_enabled(bool(on))

    # ---- battery ----
    def start_battery(self):
        try:
            import gi
            gi.require_version("UPowerGlib", "1.0")
            from gi.repository import UPowerGlib
            UPowerGlib.Client.new_async(None, self.on_upower)
        except (ImportError, ValueError, AttributeError) as e:
            print("kiteshell.quick: no UPower library (%s)" % e)

    def on_upower(self, _source, result):
        from gi.repository import GLib, UPowerGlib
        try:
            self.upower = UPowerGlib.Client.new_finish(result)
            self.device = self.upower.get_display_device()
        except GLib.Error as e:
            print("kiteshell.quick: UPower: %s" % e.message)
            return
        if self.device is None:
            return
        self.device.connect("notify", lambda *_a: self.update_battery())
        self.update_battery()

    def update_battery(self):
        from gi.repository import UPowerGlib
        d = self.device
        state = None
        if d is not None and d.props.is_present and d.props.kind == UPowerGlib.DeviceKind.BATTERY:
            kind = d.props.state
            charging = kind in (UPowerGlib.DeviceState.CHARGING, UPowerGlib.DeviceState.PENDING_CHARGE)
            full = kind == UPowerGlib.DeviceState.FULLY_CHARGED
            if full:
                word, seconds = "full", 0
            elif kind == UPowerGlib.DeviceState.CHARGING:
                word, seconds = "charging", d.props.time_to_full
            elif kind in (UPowerGlib.DeviceState.DISCHARGING, UPowerGlib.DeviceState.PENDING_DISCHARGE,
                          UPowerGlib.DeviceState.EMPTY):
                word, seconds = "discharging", d.props.time_to_empty
            else:
                word, seconds = "plugged", 0
            percent = d.props.percentage
            state = {"icon": battery_icon(percent, charging, full), "percent": int(round(percent)),
                     "text": battery_text(percent, word, seconds)}
        if state != self.battery:
            self.battery = state
            self.tell()

    # ---- volume ----
    def start_volume(self):
        try:
            from . import media
            self.level = media.volume()
            self.level_handler = self.level.connect("changed", lambda *_a: self.update_volume())
        except Exception as e:
            self.level = None
            print("kiteshell.quick: no volume control (%s)" % e)
            return
        self.update_volume()

    def update_volume(self):
        state = None
        level = self.level
        if level is not None and level.available:
            state = {"icon": volume_icon(level.percent, level.muted), "percent": int(level.percent),
                     "muted": bool(level.muted)}
        if state != self.volume:
            self.volume = state
            self.tell()

    def tooltip(self):
        parts = []
        if self.network:
            parts.append(self.network["tooltip"])
        if self.volume:
            parts.append("Volume: muted" if self.volume["muted"] else "Volume: %d %%" % self.volume["percent"])
        if self.battery:
            parts.append("Battery: " + self.battery["text"])
        return "\n".join(parts) or "Quick settings"


_status = None


def status():
    global _status
    if _status is None:
        _status = Status()
    return _status


# ---------------------------------------------------------------- while open

class Bluetooth:
    """BlueZ on the system bus, listened to only between start() and stop().
    Discovery (looking for new devices) runs only while the Bluetooth page
    of the card is shown (discover(True) / discover(False))."""

    def __init__(self, on_change):
        self.on_change = on_change
        self.bus = None
        self.subscriptions = []
        self.objects = {}
        self.state = bluetooth_state({})
        self.devices = []
        self.active = False
        self.discovering = False
        self.reading = 0

    def start(self):
        from gi.repository import Gio
        self.active = True
        if self.bus is None:
            Gio.bus_get(Gio.BusType.SYSTEM, None, self.on_bus)
        else:
            self.subscribe()

    def stop(self):
        from gi.repository import GLib
        self.discover(False)
        self.active = False
        for sub in self.subscriptions:
            self.bus.signal_unsubscribe(sub)
        self.subscriptions = []
        if self.reading:
            GLib.source_remove(self.reading)
            self.reading = 0

    def on_bus(self, _source, result):
        from gi.repository import Gio, GLib
        try:
            self.bus = Gio.bus_get_finish(result)
        except GLib.Error:
            return
        if self.active:
            self.subscribe()

    def subscribe(self):
        from gi.repository import Gio
        if self.subscriptions:
            return
        for iface, signal in (("org.freedesktop.DBus.ObjectManager", "InterfacesAdded"),
                              ("org.freedesktop.DBus.ObjectManager", "InterfacesRemoved"),
                              ("org.freedesktop.DBus.Properties", "PropertiesChanged")):
            self.subscriptions.append(self.bus.signal_subscribe(
                BLUEZ, iface, signal, None, None, Gio.DBusSignalFlags.NONE,
                lambda *_a: self.read_soon()))
        self.read()

    def read_soon(self):
        """While discovering, devices report their signal strength often:
        read the whole list at most every 300 ms."""
        from gi.repository import GLib
        if not self.reading:
            self.reading = GLib.timeout_add(300, self.on_read_due)

    def on_read_due(self):
        self.reading = 0
        self.read()
        return False

    def read(self):
        from gi.repository import Gio, GLib
        if self.bus is None:
            return
        self.bus.call(BLUEZ, "/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects", None,
                      GLib.VariantType.new("(a{oa{sa{sv}}})"), Gio.DBusCallFlags.NO_AUTO_START,
                      2000, None, self.on_objects)

    def on_objects(self, bus, result):
        from gi.repository import GLib
        try:
            self.objects = bus.call_finish(result).unpack()[0]
        except GLib.Error:
            self.objects = {}                   # no BlueZ: no tile
        state = bluetooth_state(self.objects)
        devices = bluetooth_devices(self.objects)
        if state != self.state or devices != self.devices:
            self.state, self.devices = state, devices
            if self.active:
                self.on_change()

    def set_powered(self, on):
        from gi.repository import Gio, GLib
        if self.bus is None:
            return
        for path in self.state["adapters"]:
            self.bus.call(BLUEZ, path, "org.freedesktop.DBus.Properties", "Set",
                          GLib.Variant("(ssv)", ("org.bluez.Adapter1", "Powered", GLib.Variant("b", bool(on)))),
                          None, Gio.DBusCallFlags.NO_AUTO_START, 5000, None, self.on_set)

    def on_set(self, bus, result):
        from gi.repository import GLib
        try:
            bus.call_finish(result)
        except GLib.Error as e:
            print("kiteshell.quick: Bluetooth: %s" % e.message)
        self.read()

    def discover(self, on):
        from gi.repository import Gio
        if self.bus is None or on == self.discovering or (on and not self.state["powered"]):
            return
        self.discovering = on
        for path in self.state["adapters"]:
            self.bus.call(BLUEZ, path, "org.bluez.Adapter1", "StartDiscovery" if on else "StopDiscovery",
                          None, None, Gio.DBusCallFlags.NO_AUTO_START, 5000, None, self.on_quiet)

    @staticmethod
    def on_quiet(bus, result):
        from gi.repository import GLib
        try:
            bus.call_finish(result)
        except GLib.Error:
            pass                                # not discovering, or no adapter: nothing to do

    def device_call(self, path, method, done):
        """Connect, Disconnect or Pair a device; DONE(error text or None)."""
        from gi.repository import Gio, GLib

        def finish(bus, result):
            try:
                bus.call_finish(result)
                error = None
            except GLib.Error as e:
                error = e.message.split(":")[-1].strip() or "It did not work"
            self.read()
            done(error)
        self.bus.call(BLUEZ, path, "org.bluez.Device1", method, None, None,
                      Gio.DBusCallFlags.NO_AUTO_START, 30000, None, finish)


def run(argv):
    """Start a program and forget it. False when it is not there."""
    from gi.repository import GLib
    try:
        GLib.spawn_async(argv, flags=GLib.SpawnFlags.SEARCH_PATH | GLib.SpawnFlags.STDOUT_TO_DEV_NULL |
                         GLib.SpawnFlags.STDERR_TO_DEV_NULL)
        return True
    except GLib.Error as e:
        print("kiteshell.quick: %s" % e.message)
        return False


def compositor_pid():
    """The compositor's process, asked of its own socket."""
    import socket
    import struct
    from . import wf
    path = wf.socket_path()
    if not path:
        return None
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(1.0)
            s.connect(path)
            raw = s.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
            pid, uid, _gid = struct.unpack("3i", raw)
    except OSError:
        return None
    return pid if pid > 1 and uid == os.getuid() else None


def sign_out():
    """End the session: logind's way, else by ending the compositor."""
    import signal
    import subprocess
    for command in session_end_commands(os.environ.get("XDG_SESSION_ID")):
        try:
            if subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=5).returncode == 0:
                return
        except (OSError, subprocess.SubprocessError):
            pass
    pid = compositor_pid()
    if pid:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError as e:
            print("kiteshell.quick: sign out: %s" % e)


_card = None
TILE_COLUMNS = 3
MODE_SETTLE_MS = 700            # clicks on the power tile settle before kite-power runs


def _make_card(app):
    """The card, laid out like Windows 11's quick settings: a grid of tiles,
    the brightness and volume sliders, and a footer strip with the battery
    on the left and Settings, Lock and Power on the right."""
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gio, GLib, Gtk, Pango
    from . import popup

    def image(name, size=16):
        img = Gtk.Image.new_from_icon_name(name, Gtk.IconSize.MENU)
        img.set_pixel_size(size)
        img.set_property("use-fallback", True)
        return img

    class Tile(Gtk.Box):
        """A pill with the icon (a click switches) and, for Wi-Fi and
        Bluetooth, a chevron into Settings; the name under it."""

        def __init__(self, title, on_toggle, on_more=None):
            super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            self.get_style_context().add_class("tile")
            self.title = title
            self.pill = Gtk.Box()
            self.pill.get_style_context().add_class("tile-pill")
            self.main = Gtk.Button()
            self.main.get_style_context().add_class("tile-main")
            self.icon = image("image-missing")
            self.main.add(self.icon)
            self.main.connect("clicked", lambda _b: on_toggle())
            self.pill.pack_start(self.main, True, True, 0)
            if on_more is not None:
                self.pill.get_style_context().add_class("split")
                more = Gtk.Button()
                more.get_style_context().add_class("tile-more")
                more.add(image("pan-end-symbolic", 12))
                more.set_tooltip_text("%s settings" % title)
                more.connect("clicked", lambda _b: on_more())
                self.pill.pack_start(more, False, False, 0)
            self.label = Gtk.Label(label=title, ellipsize=Pango.EllipsizeMode.END,
                                   max_width_chars=12, width_chars=12, justify=Gtk.Justification.CENTER)
            self.label.get_style_context().add_class("tile-title")
            self.pack_start(self.pill, False, False, 0)
            self.pack_start(self.label, False, False, 0)

        def set(self, icon, label, on, tip=None):
            self.icon.set_from_icon_name(icon, Gtk.IconSize.MENU)
            self.icon.set_pixel_size(16)
            self.label.set_text(label)
            self.main.set_tooltip_text(tip or label)
            context = self.pill.get_style_context()
            if on:
                context.add_class("on")
            else:
                context.remove_class("on")

    class Card(popup.Popup):
        name = "quick"

        def __init__(self, app):
            super().__init__(app)
            self.status = status()
            self.bluetooth = Bluetooth(self.refresh_bluetooth)
            self.busy = False
            self.brightness = None
            self.brightness_handler = 0
            self.power_monitor = None
            self.dnd_handler = 0
            self.mode_wanted = None         # the stop the power tile shows before kite-power ran
            self.mode_timer = 0
            self.switching = False
            self.laid_out = None

        # ---- the card ----
        def build(self):
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
            body.get_style_context().add_class("quick-body")
            self.tiles = Gtk.Grid(column_spacing=12, row_spacing=12, column_homogeneous=True)
            self.wifi = Tile("Wi-Fi", self.toggle_wifi, lambda: self.launch(["kite-settings", "network"]))
            self.bt = Tile("Bluetooth", self.toggle_bluetooth,
                           lambda: self.launch(["kite-settings", "bluetooth"]))
            self.dnd = Tile("Do not disturb", self.toggle_dnd)
            self.mode = Tile("Power mode", self.step_mode)
            body.pack_start(self.tiles, False, False, 0)

            self.sliders = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            sun = Gtk.Box()
            sun.get_style_context().add_class("round-space")
            sun.pack_start(image("display-brightness-symbolic"), True, True, 0)
            sun.set_tooltip_text("Brightness")
            self.bright = self.scale(1, 100, 5)
            self.bright.connect("value-changed", self.on_brightness)
            self.bright_row = self.slider_row(sun, self.bright)
            self.sliders.pack_start(self.bright_row, False, False, 0)
            self.mute = Gtk.Button()
            self.mute.get_style_context().add_class("round")
            self.mute.get_style_context().add_class("flat-round")
            self.mute_icon = image("audio-volume-high-symbolic")
            self.mute.add(self.mute_icon)
            self.mute.set_tooltip_text("Mute")
            self.mute.connect("clicked", self.on_mute)
            self.volume = self.scale(0, 100, 5)
            self.volume.connect("value-changed", self.on_volume)
            self.volume_row = self.slider_row(self.mute, self.volume)
            self.sliders.pack_start(self.volume_row, False, False, 0)
            body.pack_start(self.sliders, False, False, 0)
            card.pack_start(body, False, False, 0)

            foot = Gtk.Box(spacing=6)
            foot.get_style_context().add_class("quick-foot")
            self.battery_box = Gtk.Box(spacing=8)
            self.battery_icon = image("battery-level-100-symbolic")
            self.battery_label = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
            self.battery_label.get_style_context().add_class("quick-value")
            self.battery_box.pack_start(self.battery_icon, False, False, 0)
            self.battery_box.pack_start(self.battery_label, True, True, 0)
            self.battery_box.set_no_show_all(True)
            foot.pack_start(self.battery_box, True, True, 0)
            # packed from the right: Settings, Lock, Power from left to right
            for icon, tip, handler in (("system-shutdown-symbolic", "Power", self.on_power_menu),
                                       ("system-lock-screen-symbolic", "Lock", lambda _b: self.launch(["kite-lock"])),
                                       ("emblem-system-symbolic", "Settings", lambda _b: self.launch(["kite-settings"]))):
                button = Gtk.Button()
                button.get_style_context().add_class("round")
                button.add(image(icon))
                button.set_tooltip_text(tip)
                button.connect("clicked", handler)
                foot.pack_end(button, False, False, 0)
                if tip == "Power":
                    self.power_button = button
            card.pack_start(foot, False, False, 0)

            self.menu = Gtk.Popover.new(self.power_button)
            self.menu.get_style_context().add_class("kite-popover")
            self.menu.set_position(Gtk.PositionType.TOP)
            rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            for icon, text, action in (
                    ("weather-clear-night-symbolic", "Sleep", lambda: run(["systemctl", "suspend"])),
                    ("system-reboot-symbolic", "Restart", lambda: run(["systemctl", "reboot"])),
                    ("system-shutdown-symbolic", "Shut down", lambda: run(["systemctl", "poweroff"])),
                    ("system-log-out-symbolic", "Sign out", sign_out)):
                item = Gtk.Button()
                item.get_style_context().add_class("menu-row")
                inner = Gtk.Box(spacing=10)
                inner.pack_start(image(icon), False, False, 0)
                inner.pack_start(Gtk.Label(label=text, xalign=0), True, True, 0)
                item.add(inner)
                item.connect("clicked", self.on_power_item, action)
                rows.pack_start(item, False, False, 0)
            rows.show_all()
            self.menu.add(rows)
            return card

        @staticmethod
        def scale(low, high, step):
            scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, low, high, 1)
            scale.set_draw_value(False)
            scale.set_increments(step, step * 2)
            scale.set_hexpand(True)
            return scale

        @staticmethod
        def slider_row(first, scale):
            row = Gtk.Box(spacing=8)
            row.pack_start(first, False, False, 0)
            row.pack_start(scale, True, True, 0)
            return row

        # ---- opening and closing ----
        def shown(self):
            self.status.listen(self.refresh)
            self.bluetooth.start()
            try:
                from . import media
                self.brightness = media.brightness()
                self.brightness_handler = self.brightness.connect("changed", lambda *_a: self.refresh_sliders())
            except Exception:
                self.brightness = None
            if os.path.exists(POWER_STATE):
                try:
                    self.power_monitor = Gio.File.new_for_path(POWER_STATE).monitor_file(
                        Gio.FileMonitorFlags.NONE, None)
                    self.power_monitor.connect("changed", lambda *_a: self.refresh_tiles())
                except GLib.Error:
                    self.power_monitor = None
            if self.app.lookup_action("do-not-disturb") is not None:
                self.dnd_handler = self.app.connect("action-state-changed::do-not-disturb",
                                                    lambda *_a: self.refresh_tiles())
            self.refresh()

        def hidden(self):
            self.status.unlisten(self.refresh)
            self.bluetooth.stop()
            if self.brightness is not None and self.brightness_handler:
                self.brightness.disconnect(self.brightness_handler)
            self.brightness = None
            self.brightness_handler = 0
            if self.power_monitor is not None:
                self.power_monitor.cancel()
                self.power_monitor = None
            if self.dnd_handler:
                self.app.disconnect(self.dnd_handler)
                self.dnd_handler = 0
            if self.mode_timer:                 # a step still waiting: do it now
                GLib.source_remove(self.mode_timer)
                self.switch_mode()
            self.menu.popdown()

        # ---- showing what is ----
        def refresh(self):
            self.refresh_tiles()
            self.refresh_sliders()
            battery = self.status.battery
            self.battery_box.set_visible(bool(battery))
            if battery:
                self.battery_icon.set_from_icon_name(battery["icon"], Gtk.IconSize.MENU)
                self.battery_label.set_text(battery["text"])
                self.battery_icon.show()
                self.battery_label.show()

        def refresh_bluetooth(self):
            self.refresh_tiles()

        def dnd_state(self):
            """None when the shell has no do-not-disturb, else whether it is on."""
            if self.app.lookup_action("do-not-disturb") is None:
                return None
            state = self.app.get_action_state("do-not-disturb")
            return bool(state.unpack()) if state is not None and state.is_of_type(GLib.VariantType.new("b")) else False

        def mode_usable(self):
            return power_mode() is not None and os.access(KITE_POWER, os.X_OK)

        def refresh_tiles(self):
            wanted = []
            network = self.status.network
            if network and network["wifi"]:
                on = network["wifi_on"]
                label = network["detail"] if on and network["detail"] not in ("On", "Not connected") else "Wi-Fi"
                self.wifi.set(network["icon"] if on else "network-wireless-disabled-symbolic", label, on,
                              "Wi-Fi: %s" % network["detail"])
                wanted.append(self.wifi)
            bluetooth = self.bluetooth.state
            if bluetooth["adapters"]:
                on = bluetooth["powered"]
                label = bluetooth_detail(bluetooth) if on and bluetooth["connected"] else "Bluetooth"
                self.bt.set("bluetooth-active-symbolic" if on else "bluetooth-disabled-symbolic", label, on,
                            "Bluetooth: %s" % bluetooth_detail(bluetooth))
                wanted.append(self.bt)
            dnd = self.dnd_state()
            if dnd is not None:
                self.dnd.set("notifications-disabled-symbolic" if dnd else "preferences-system-notifications-symbolic",
                             "Do not disturb", dnd, "Do not disturb: %s" % ("on" if dnd else "off"))
                wanted.append(self.dnd)
            if self.mode_usable():
                stop = self.mode_wanted if self.mode_wanted is not None else mode_stop(power_mode())
                self.mode.set(stop_icon(stop), stop_name(stop), stop == SAVER,
                              "Power mode: %s (click for the next)" % stop_name(stop))
                wanted.append(self.mode)
            if wanted != self.laid_out:
                self.laid_out = wanted
                for child in self.tiles.get_children():
                    self.tiles.remove(child)
                for i, tile in enumerate(wanted):
                    self.tiles.attach(tile, i % TILE_COLUMNS, i // TILE_COLUMNS, 1, 1)
                    tile.show_all()
                # fewer tiles than columns keep a column's width
                for i in range(len(wanted), TILE_COLUMNS):
                    filler = Gtk.Box()
                    self.tiles.attach(filler, i, 0, 1, 1)
                    filler.show()
            self.tiles.set_visible(bool(wanted))

        def refresh_sliders(self):
            self.busy = True
            volume = self.status.volume
            self.volume_row.set_visible(bool(volume))
            if volume:
                self.mute_icon.set_from_icon_name(volume["icon"], Gtk.IconSize.MENU)
                self.mute.set_tooltip_text("Unmute" if volume["muted"] else "Mute")
                self.volume.set_value(volume["percent"])
            level = self.brightness
            usable = bool(level is not None and level.available)
            self.bright_row.set_visible(usable)
            if usable:
                self.bright.set_value(level.percent)
            self.sliders.set_visible(bool(volume) or usable)
            self.busy = False

        # ---- doing ----
        def launch(self, argv):
            self.close()
            run(argv)

        def toggle_wifi(self):
            network = self.status.network
            if network:
                self.status.set_wifi(not network["wifi_on"])

        def toggle_bluetooth(self):
            self.bluetooth.set_powered(not self.bluetooth.state["powered"])

        def toggle_dnd(self):
            if self.app.lookup_action("do-not-disturb") is None:
                return
            if self.app.get_action_parameter_type("do-not-disturb") is None:
                self.app.activate_action("do-not-disturb", None)        # it toggles itself
            else:
                self.app.change_action_state("do-not-disturb", GLib.Variant("b", not self.dnd_state()))
            self.refresh_tiles()

        def on_mute(self, _button):
            if self.status.level is not None:
                self.status.level.toggle_mute()

        def on_volume(self, scale):
            if not self.busy and self.status.level is not None:
                value = int(round(scale.get_value()))
                if not self.status.volume or value != self.status.volume["percent"]:
                    self.status.level.set_percent(value)

        def on_brightness(self, scale):
            if not self.busy and self.brightness is not None:
                value = int(round(scale.get_value()))
                if value != self.brightness.percent:
                    self.brightness.set_percent(value)

        def step_mode(self):
            """Show the next mode at once; switch when the clicks have settled
            (one pkexec, not one per click)."""
            if self.switching:
                return
            current = self.mode_wanted if self.mode_wanted is not None else mode_stop(power_mode())
            self.mode_wanted = next_stop(current)
            if self.mode_timer:
                GLib.source_remove(self.mode_timer)
            self.mode_timer = GLib.timeout_add(MODE_SETTLE_MS, self.switch_mode)
            self.refresh_tiles()

        def switch_mode(self):
            self.mode_timer = 0
            value, self.mode_wanted = self.mode_wanted, None
            if value is None or value == mode_stop(power_mode()):
                if self.is_open:
                    self.refresh_tiles()
                return False
            try:
                process = Gio.Subprocess.new(["pkexec", KITE_POWER, WANT[value]],
                                             Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE)
            except GLib.Error as e:
                print("kiteshell.quick: power mode: %s" % e.message)
                return False
            self.switching = True
            self.mode_wanted = value            # keep showing it while pkexec asks
            process.wait_async(None, self.on_mode_switched)
            return False

        def on_mode_switched(self, process, result):
            try:
                process.wait_finish(result)
            except GLib.Error:
                pass
            self.switching = False
            self.mode_wanted = None
            if self.is_open:
                self.refresh_tiles()            # the tile shows the mode that is

        def on_power_menu(self, _button):
            self.menu.popup()

        def on_power_item(self, _button, action):
            self.menu.popdown()
            self.close(animate=False)
            action()

    return Card(app)


def card(app):
    global _card
    if _card is None:
        _card = _make_card(app)
    return _card


def toggle(app, anchor=None):
    """Open or close quick settings (by its button when the panel is there)."""
    if anchor is None:
        panel = getattr(app, "parts", {}).get("panel")
        anchor = getattr(panel, "quick_button", None)
    card(app).toggle(anchor)


def start(app):
    """Run alone (python3 -m kiteshell.quick): just the card."""
    toggle(app)
    return card(app)


if __name__ == "__main__":
    import sys
    from kiteshell import app as _app
    sys.exit(_app.run_alone("quick"))
