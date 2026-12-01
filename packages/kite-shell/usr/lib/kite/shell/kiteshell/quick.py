"""Quick settings: the card behind the network, volume and battery icons.

    Wi-Fi tile        state, on/off, and a way into Settings > Network
                      (NetworkManager; shown only with a Wi-Fi device)
    Bluetooth tile    only with an adapter (BlueZ)
    Do not disturb    only when the shell has a `do-not-disturb` action
    Volume            slider and mute        } through kiteshell.media;
    Brightness        slider                 } hidden when it has none
    Power mode        Batt / Bal / Pow, read from /run/kite/power and set
                      with `pkexec kite-power saver|balanced|full`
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
SETTLE_MS = 350                 # a drag passes the middle stop: wait for it to end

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
    """BlueZ on the system bus, listened to only between start() and stop()."""

    def __init__(self, on_change):
        self.on_change = on_change
        self.bus = None
        self.subscriptions = []
        self.objects = {}
        self.state = bluetooth_state({})
        self.active = False

    def start(self):
        from gi.repository import Gio
        self.active = True
        if self.bus is None:
            Gio.bus_get(Gio.BusType.SYSTEM, None, self.on_bus)
        else:
            self.subscribe()

    def stop(self):
        self.active = False
        for sub in self.subscriptions:
            self.bus.signal_unsubscribe(sub)
        self.subscriptions = []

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
                lambda *_a: self.read()))
        self.read()

    def read(self):
        from gi.repository import Gio, GLib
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
        if state != self.state:
            self.state = state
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


def _make_card(app):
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
        """A pill: the left part switches, the arrow opens Settings."""

        def __init__(self, title, on_toggle, on_more=None):
            super().__init__()
            self.get_style_context().add_class("tile")
            self.main = Gtk.Button()
            self.main.get_style_context().add_class("tile-main")
            row = Gtk.Box(spacing=10)
            self.icon = image("image-missing")
            text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
            self.title = Gtk.Label(label=title, xalign=0)
            self.title.get_style_context().add_class("tile-title")
            self.detail = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END, max_width_chars=12)
            self.detail.get_style_context().add_class("tile-detail")
            text.pack_start(self.title, False, False, 0)
            text.pack_start(self.detail, False, False, 0)
            row.pack_start(self.icon, False, False, 0)
            row.pack_start(text, True, True, 0)
            self.main.add(row)
            self.main.connect("clicked", lambda _b: on_toggle())
            self.pack_start(self.main, True, True, 0)
            if on_more is not None:
                more = Gtk.Button()
                more.get_style_context().add_class("tile-more")
                more.add(image("go-next-symbolic"))
                more.set_tooltip_text("%s settings" % title)
                more.connect("clicked", lambda _b: on_more())
                self.pack_start(more, False, False, 0)

        def set(self, icon, detail, on):
            self.icon.set_from_icon_name(icon, Gtk.IconSize.MENU)
            self.detail.set_text(detail)
            context = self.get_style_context()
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
            self.settle = 0
            self.brightness = None
            self.brightness_handler = 0
            self.power_monitor = None
            self.dnd_handler = 0
            self.switching = False
            self.laid_out = None

        # ---- the card ----
        def build(self):
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            box.get_style_context().add_class("quick-box")
            self.tiles = Gtk.Grid(column_spacing=8, row_spacing=8, column_homogeneous=True)
            self.wifi = Tile("Wi-Fi", self.toggle_wifi, lambda: self.launch(["kite-settings", "network"]))
            self.bt = Tile("Bluetooth", self.toggle_bluetooth,
                           lambda: self.launch(["kite-settings", "bluetooth"]))
            self.dnd = Tile("Do not disturb", self.toggle_dnd)
            box.pack_start(self.tiles, False, False, 0)

            self.sliders = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            self.mute = Gtk.Button()
            self.mute.get_style_context().add_class("round")
            self.mute_icon = image("audio-volume-high-symbolic")
            self.mute.add(self.mute_icon)
            self.mute.set_tooltip_text("Mute")
            self.mute.connect("clicked", self.on_mute)
            self.volume = self.scale(0, 100, 5)
            self.volume.connect("value-changed", self.on_volume)
            self.volume_row = self.slider_row(self.mute, self.volume)
            self.sliders.pack_start(self.volume_row, False, False, 0)
            sun = Gtk.Box()
            sun.get_style_context().add_class("round-space")
            sun.pack_start(image("display-brightness-symbolic"), True, True, 0)
            self.bright = self.scale(1, 100, 5)
            self.bright.connect("value-changed", self.on_brightness)
            self.bright_row = self.slider_row(sun, self.bright)
            self.sliders.pack_start(self.bright_row, False, False, 0)
            box.pack_start(self.sliders, False, False, 0)

            self.power_row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            head = Gtk.Box(spacing=8)
            label = Gtk.Label(label="Power mode", xalign=0)
            label.get_style_context().add_class("quick-label")
            self.mode_label = Gtk.Label(xalign=1)
            self.mode_label.get_style_context().add_class("quick-value")
            head.pack_start(label, False, False, 0)
            head.pack_end(self.mode_label, False, False, 0)
            self.power = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, SAVER, PERFORMANCE, 1)
            self.power.set_draw_value(False)
            self.power.set_round_digits(0)
            self.power.add_mark(SAVER, Gtk.PositionType.BOTTOM, "Batt")
            self.power.add_mark(BALANCED, Gtk.PositionType.BOTTOM, "Bal")
            self.power.add_mark(PERFORMANCE, Gtk.PositionType.BOTTOM, "Pow")
            self.power.connect("value-changed", self.on_power)
            self.power_row.pack_start(head, False, False, 0)
            self.power_row.pack_start(self.power, False, False, 0)
            box.pack_start(self.power_row, False, False, 0)

            line = Gtk.Box()
            line.get_style_context().add_class("kite-line")
            box.pack_start(line, False, False, 0)

            foot = Gtk.Box(spacing=6)
            self.battery_box = Gtk.Box(spacing=8)
            self.battery_icon = image("battery-level-100-symbolic")
            self.battery_label = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
            self.battery_label.get_style_context().add_class("quick-value")
            self.battery_box.pack_start(self.battery_icon, False, False, 0)
            self.battery_box.pack_start(self.battery_label, True, True, 0)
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
            box.pack_start(foot, False, False, 0)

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
            return box

        @staticmethod
        def scale(low, high, step):
            scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, low, high, 1)
            scale.set_draw_value(False)
            scale.set_increments(step, step * 2)
            scale.set_hexpand(True)
            return scale

        @staticmethod
        def slider_row(first, scale):
            row = Gtk.Box(spacing=6)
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
                    self.power_monitor.connect("changed", lambda *_a: self.refresh_power())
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
            if self.settle:
                GLib.source_remove(self.settle)
                self.settle = 0
                self.switch_mode()
            self.menu.popdown()

        # ---- showing what is ----
        def refresh(self):
            self.refresh_tiles()
            self.refresh_sliders()
            self.refresh_power()
            battery = self.status.battery
            self.battery_box.set_opacity(1.0 if battery else 0.0)
            if battery:
                self.battery_icon.set_from_icon_name(battery["icon"], Gtk.IconSize.MENU)
                self.battery_label.set_text(battery["text"])

        def refresh_bluetooth(self):
            self.refresh_tiles()

        def dnd_state(self):
            """None when the shell has no do-not-disturb, else whether it is on."""
            if self.app.lookup_action("do-not-disturb") is None:
                return None
            state = self.app.get_action_state("do-not-disturb")
            return bool(state.unpack()) if state is not None and state.is_of_type(GLib.VariantType.new("b")) else False

        def refresh_tiles(self):
            wanted = []
            network = self.status.network
            if network and network["wifi"]:
                self.wifi.set(network["icon"] if network["wifi_on"] else "network-wireless-disabled-symbolic",
                              network["detail"], network["wifi_on"])
                wanted.append(self.wifi)
            bluetooth = self.bluetooth.state
            if bluetooth["adapters"]:
                self.bt.set("bluetooth-active-symbolic" if bluetooth["powered"] else "bluetooth-disabled-symbolic",
                            bluetooth_detail(bluetooth), bluetooth["powered"])
                wanted.append(self.bt)
            dnd = self.dnd_state()
            if dnd is not None:
                self.dnd.set("notifications-disabled-symbolic" if dnd else "preferences-system-notifications-symbolic",
                             "On" if dnd else "Off", dnd)
                wanted.append(self.dnd)
            if wanted != self.laid_out:
                self.laid_out = wanted
                for child in self.tiles.get_children():
                    self.tiles.remove(child)
                for i, tile in enumerate(wanted):
                    self.tiles.attach(tile, i % 2, i // 2, 1, 1)
                    tile.show_all()
                # one tile alone keeps the width of a column
                if len(wanted) == 1:
                    filler = Gtk.Box()
                    self.tiles.attach(filler, 1, 0, 1, 1)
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

        def refresh_power(self):
            mode = power_mode()
            usable = mode is not None and os.access(KITE_POWER, os.X_OK)
            self.power_row.set_visible(usable)
            if usable:
                self.mode_label.set_text(mode_name(mode))
                if not self.settle and not self.switching:
                    self.busy = True
                    self.power.set_value(mode_stop(mode))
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

        def on_power(self, _scale):
            if self.busy:
                return
            if self.settle:
                GLib.source_remove(self.settle)
            self.settle = GLib.timeout_add(SETTLE_MS, self.switch_mode)

        def switch_mode(self):
            """The slider has come to rest: switch to the mode it stands on."""
            self.settle = 0
            value = int(round(self.power.get_value()))
            if value == mode_stop(power_mode()):
                return False
            try:
                process = Gio.Subprocess.new(["pkexec", KITE_POWER, WANT[value]],
                                             Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE)
            except GLib.Error as e:
                print("kiteshell.quick: power mode: %s" % e.message)
                self.refresh_power()
                return False
            self.switching = True
            process.wait_async(None, self.on_mode_switched)
            return False

        def on_mode_switched(self, process, result):
            try:
                process.wait_finish(result)
            except GLib.Error:
                pass
            self.switching = False
            if self.is_open:
                self.refresh_power()            # the knob goes where the mode is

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
