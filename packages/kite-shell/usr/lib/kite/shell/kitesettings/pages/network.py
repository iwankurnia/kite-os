"""Settings > Network: Wi-Fi and wired connections, through NetworkManager.

libnm (gi.repository.NM) does the talking. The client object exists only
while the page is on screen: shown() makes it and asks for a scan (and again
every 20 seconds while the page stays up), hidden() drops it, so a closed
page receives none of NetworkManager's signals.

Besides joining a network with a password: a work or campus network
(WPA2/WPA3 Enterprise, 802.1X: PEAP, TTLS or TLS; the password kept with the
connection or asked for every time by the shell's secret agent, secret flags
0 or 2), a hidden network, the addresses and DNS of a connection (automatic
or fixed, IPv4 and IPv6, metered) and the proxy apps are told about (GNOME's
proxy settings, org.gnome.system.proxy). VPNs have their own page (vpn.py).

Flight mode (the shell's: `kite-shell-action flight-mode on|off`, its state
in shell.ini, watched with one Gio file monitor while the page is on screen)
and the mobile hotspot (a NetworkManager connection in mode "ap", shared
IPv4, WPA2; it never starts by itself) are at the top and the bottom.
"""
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

import kiteui  # noqa: E402

from .. import hotspot, net, netconf, netdialogs, widgets  # noqa: E402
from ..formdialog import FormDialog  # noqa: E402
from ..page import BasePage  # noqa: E402

try:
    gi.require_version("NM", "1.0")
    from gi.repository import NM
    from .. import nmconn
except (ValueError, ImportError):                   # libnm's bindings are not installed
    NM = None
    nmconn = None

SCAN_EVERY = 20             # seconds, only while the page is on screen


def ssid_text(ap):
    ssid = ap.get_ssid()
    if ssid is None:
        return ""
    return NM.utils_ssid_to_utf8(ssid.get_data())


def connection_ssid(conn):
    """The network name a saved connection is for; None when it is not Wi-Fi."""
    setting = conn.get_setting_wireless()
    if setting is None or setting.get_ssid() is None:
        return None
    return NM.utils_ssid_to_utf8(setting.get_ssid().get_data())


def is_secure(ap):
    return bool(ap.get_flags() & getattr(NM, "80211ApFlags").PRIVACY) or \
        ap.get_wpa_flags() != 0 or ap.get_rsn_flags() != 0


def key_management(ap):
    """What a new connection to this access point needs: "" (open), "wpa-psk",
    "sae" (WPA3 only), "none" (WEP) or "802.1x" (a sign-in we cannot do)."""
    sec = getattr(NM, "80211ApSecurityFlags")
    both = ap.get_wpa_flags() | ap.get_rsn_flags()
    if both & sec.KEY_MGMT_802_1X:
        return "802.1x"
    if both & sec.KEY_MGMT_PSK:
        return "wpa-psk"
    if both & sec.KEY_MGMT_SAE:
        return "sae"
    if both == 0 and ap.get_flags() & getattr(NM, "80211ApFlags").PRIVACY:
        return "none"
    return "" if both == 0 else "wpa-psk"


class Page(BasePage):
    id = "network"
    title = "Network"
    icon = "network-wireless-symbolic"
    keywords = ("wifi", "wi-fi", "wireless", "internet", "ethernet", "wired", "lan", "ip", "address",
                "password", "router", "dns", "hotspot", "connection", "flight", "airplane", "aeroplane",
                "tethering", "share")
    rows = (("flight", "Flight mode", "airplane aeroplane plane wireless off radio"),
            ("wifi", "Wi-Fi", "wireless on off"),
            ("networks", "Wi-Fi networks", "connect password forget work enterprise 802.1x peap eduroam"),
            ("hidden", "Join a hidden network", "hidden ssid name not shown"),
            ("wired", "Wired network", "ethernet cable lan"),
            ("details", "Connection details", "ip address router gateway dns hardware mac"),
            ("ip-settings", "IP settings", "fixed static ip address dns manual dhcp metered ipv6"),
            ("proxy", "Proxy", "proxy server pac script http"),
            ("hotspot", "Mobile hotspot", "share internet tethering access point phone"),
            ("hotspot-edit", "Hotspot name and password", "ssid password band 5 ghz"))

    def build(self):
        self.client = None
        self.handlers = []          # (object, handler id) to drop in hidden()
        self.scan_timer = 0
        self.refresh_queued = 0
        self.pending = None         # (ssid, connection or None, made here) while connecting
        self.busy_ssid = None

        self.message = Gtk.Box()
        widgets.show(self.message, False)
        self.monitor = None
        self.flight_busy = False

        self.flight_switch = widgets.switch(False, self.on_flight)
        self.flight_row = self.row("flight", "Off", control=self.flight_switch, icon="airplane-mode-symbolic")
        self.flight_card = kiteui.Card()
        self.flight_card.add_row(self.flight_row)

        self.wifi_switch = widgets.switch(False, self.on_wifi_switch)
        self.wifi_row = self.row("wifi", "", control=self.wifi_switch, icon="network-wireless-symbolic")
        wifi_card = kiteui.Card()
        wifi_card.add_row(self.wifi_row)
        self.wifi_section = wifi_card

        self.networks = kiteui.Card()
        hidden = kiteui.pill_button("Join…", compact=True)
        hidden.connect("clicked", self.on_hidden)
        self.hidden_card = kiteui.Card()
        self.hidden_card.add_row(self.row("hidden", "A network that does not show its name", hidden,
                                          icon="network-wireless-encrypted-symbolic"))
        self.networks_section = self.anchor("networks", widgets.section("Networks", self.networks,
                                                                        self.hidden_card))
        self.networks_section.set_spacing(8)
        widgets.show(self.networks_section, False)

        self.wired = kiteui.Card()
        self.wired_section = self.anchor("wired", widgets.section("Wired", self.wired))
        widgets.show(self.wired_section, False)

        self.details = kiteui.Card()
        self.details_section = self.anchor("details", widgets.section("Connection details", self.details))
        self.anchor("ip-settings", self.details_section)        # the row itself once connected
        widgets.show(self.details_section, False)

        self.proxy_value = kiteui.label("", "kite-muted")
        proxy_button = kiteui.pill_button("Edit", compact=True)
        proxy_button.connect("clicked", self.on_proxy)
        proxy_card = kiteui.Card()
        proxy_card.add_row(self.row("proxy", "Only where your network's owner asks for one",
                                    widgets.buttons(self.proxy_value, proxy_button),
                                    icon="preferences-system-network-symbolic"))
        self.proxy_section = widgets.section("Proxy", proxy_card)
        widgets.show(self.proxy_section, proxy_schema() is not None)

        self.hotspot_busy = False
        self.hotspot_switch = widgets.switch(False, self.on_hotspot)
        self.hotspot_row = self.row("hotspot", "", control=self.hotspot_switch,
                                    icon="network-wireless-hotspot-symbolic")
        self.hotspot_name = kiteui.label("", "kite-muted", ellipsize=True)
        self.hotspot_name.set_max_width_chars(24)
        hotspot_edit = kiteui.pill_button("Edit", compact=True)
        hotspot_edit.connect("clicked", self.on_hotspot_edit)
        self.hotspot_edit_row = self.row("hotspot-edit", "", widgets.buttons(self.hotspot_name, hotspot_edit),
                                         icon="dialog-password-symbolic", title="Name and password")
        hotspot_card = kiteui.Card()
        hotspot_card.add_row(self.hotspot_row)
        hotspot_card.add_row(self.hotspot_edit_row)
        self.hotspot_note = widgets.note("")
        self.hotspot_section = self.anchor("hotspot", widgets.section("Mobile hotspot", hotspot_card,
                                                                      self.hotspot_note))
        self.anchor("hotspot-edit", self.hotspot_section)
        widgets.show(self.hotspot_section, False)

        self.empty = Gtk.Box()
        widgets.show(self.empty, False)
        return widgets.column(self.message, self.flight_card, self.empty, self.wifi_section,
                              self.networks_section, self.wired_section, self.details_section,
                              self.hotspot_section, self.proxy_section)

    # ------------------------------------------------------------ life cycle --
    def shown(self):
        self.show_proxy()
        self.watch_flight()
        if NM is None:
            self.show_empty("network-offline-symbolic", "Network settings are not available",
                            "The NetworkManager library for Python (gir1.2-nm-1.0) is not installed.")
            return
        NM.Client.new_async(None, self.on_client)

    def on_client(self, _source, result):
        try:
            client = NM.Client.new_finish(result)
        except GLib.Error as e:
            if self.on_screen:
                self.show_empty("network-offline-symbolic", "The network service is not running",
                                e.message)
            return
        if not self.on_screen:
            return
        self.client = client
        for signal in ("device-added", "device-removed", "connection-added", "connection-removed",
                       "notify::wireless-enabled", "notify::wireless-hardware-enabled",
                       "notify::nm-running", "notify::primary-connection", "notify::active-connections"):
            self.watch(client, signal, self.queue_refresh)
        self.watch_devices()
        self.refresh()
        self.scan()
        self.scan_timer = GLib.timeout_add_seconds(SCAN_EVERY, self.scan)

    def watch(self, obj, signal, callback):
        self.handlers.append((obj, obj.connect(signal, callback)))

    def watch_devices(self):
        for dev in self.client.get_devices():
            if getattr(dev, "kite_watched", False):
                continue
            dev.kite_watched = True
            self.watch(dev, "state-changed", self.on_device_state)
            self.watch(dev, "notify::ip4-config", self.queue_refresh)
            if isinstance(dev, NM.DeviceWifi):
                for signal in ("access-point-added", "access-point-removed", "notify::active-access-point"):
                    self.watch(dev, signal, self.queue_refresh)
            elif isinstance(dev, NM.DeviceEthernet):
                self.watch(dev, "notify::carrier", self.queue_refresh)

    def hidden(self):
        if self.monitor is not None:
            self.monitor.cancel()
            self.monitor = None
        if self.scan_timer:
            GLib.source_remove(self.scan_timer)
            self.scan_timer = 0
        if self.refresh_queued:
            GLib.source_remove(self.refresh_queued)
            self.refresh_queued = 0
        for obj, handler in self.handlers:
            try:
                obj.disconnect(handler)
            except TypeError:
                pass
            if hasattr(obj, "kite_watched"):
                obj.kite_watched = False
        self.handlers = []
        self.client = None
        self.pending = None
        self.busy_ssid = None

    # ----------------------------------------------------------------- devices --
    def wifi_device(self):
        if self.client is None:
            return None
        return next((d for d in self.client.get_devices() if isinstance(d, NM.DeviceWifi)), None)

    def wired_devices(self):
        if self.client is None:
            return []
        return [d for d in self.client.get_devices() if isinstance(d, NM.DeviceEthernet)]

    def scan(self):
        wifi = self.wifi_device()
        if wifi is not None and self.client.wireless_get_enabled():
            try:
                wifi.request_scan_async(None, self.on_scanned)
            except GLib.Error:
                pass
        return True

    @staticmethod
    def on_scanned(wifi, result):
        try:
            wifi.request_scan_finish(result)
        except GLib.Error:
            pass                                    # "scanning not allowed right after a scan": fine

    # ----------------------------------------------------------------- showing --
    def queue_refresh(self, *_):
        if not self.refresh_queued and self.on_screen:
            self.refresh_queued = GLib.idle_add(self.refresh)

    def show_empty(self, icon, title, text=None):
        for child in self.empty.get_children():
            self.empty.remove(child)
        self.empty.pack_start(kiteui.empty_state(icon, title, text), True, True, 0)
        widgets.show(self.empty)
        for part in (self.wifi_section, self.networks_section, self.wired_section, self.details_section,
                     self.hotspot_section):
            widgets.show(part, False)

    def say(self, text, kind=None):
        text = net.tidy_error(text)
        for child in self.message.get_children():
            self.message.remove(child)
        if text:
            close = kiteui.round_button("window-close-symbolic", "Dismiss", compact=True)
            close.connect("clicked", lambda *_: self.say(""))
            self.message.pack_start(kiteui.banner(text, kind, close), True, True, 0)
        widgets.show(self.message, bool(text))

    def refresh(self, *_):
        self.refresh_queued = 0
        if self.client is None or not self.on_screen:
            return False
        if not self.client.get_nm_running():
            self.show_empty("network-offline-symbolic", "The network service is not running",
                            "NetworkManager has to be running to change network settings.")
            return False
        self.watch_devices()
        wifi, wired = self.wifi_device(), self.wired_devices()
        if wifi is None and not wired:
            self.show_empty("network-offline-symbolic", "No network devices",
                            "This computer has no Wi-Fi or wired network adapter that KiteOS can use.")
            return False
        widgets.show(self.empty, False)
        self.show_wifi(wifi)
        self.show_wired(wired)
        self.show_details(wifi, wired)
        self.show_hotspot(wifi, wired)
        return False

    def show_wifi(self, wifi):
        widgets.show(self.wifi_section, wifi is not None)
        if wifi is None:
            widgets.show(self.networks_section, False)
            return
        on = self.client.wireless_get_enabled()
        hardware = self.client.wireless_hardware_get_enabled()
        self.wifi_switch.set_quietly(on and hardware)
        self.wifi_switch.set_sensitive(hardware)
        active_name, active_path = self.active_network(wifi)
        if not hardware:
            self.wifi_row.set_subtitle("Switched off by the computer's Wi-Fi key or switch")
        elif not on:
            self.wifi_row.set_subtitle("Off")
        elif self.active_hotspot(wifi) is not None:
            self.wifi_row.set_subtitle("In use for the mobile hotspot")
        elif active_name is not None:
            self.wifi_row.set_subtitle("Connected to %s" % (active_name or "a hidden network"))
        elif self.busy_ssid:
            self.wifi_row.set_subtitle("Connecting to %s…" % self.busy_ssid)
        else:
            self.wifi_row.set_subtitle("Not connected")

        self.networks.clear()
        if not (on and hardware):
            widgets.show(self.networks_section, False)
            return
        saved = {connection_ssid(c) for c in self.client.get_connections()}
        points = []
        for ap in wifi.get_access_points():
            name = ssid_text(ap)
            is_active = active_name is not None and                 (ap.get_path() == active_path if active_path else name == active_name)
            points.append({"ssid": name, "strength": ap.get_strength(), "secure": is_secure(ap),
                           "active": is_active, "saved": name in saved, "ap": ap})
        merged = net.merge_networks(points)
        for point in merged:
            self.networks.add_row(self.network_row(wifi, point))
        if not merged:
            self.networks.add_row(kiteui.Row("Looking for networks…", icon="network-wireless-acquiring-symbolic"))
        widgets.show(self.networks_section)

    @staticmethod
    def active_network(wifi):
        """(name, access point path) of the network the Wi-Fi card is on;
        (None, None) when it is on none. The path is None when
        NetworkManager names the connection but not the access point."""
        if wifi.get_state() != NM.DeviceState.ACTIVATED:
            return None, None
        active = wifi.get_active_connection()
        if active is not None and active.get_connection() is not None and nmconn.is_hotspot(active.get_connection()):
            return None, None                       # this computer is the access point
        ap = wifi.get_active_access_point()
        if ap is not None:
            return ssid_text(ap), ap.get_path()
        active = wifi.get_active_connection()
        conn = active.get_connection() if active is not None else None
        return (connection_ssid(conn) or "") if conn is not None else "", None

    def saved_connections(self, ssid):
        return [c for c in self.client.get_connections() if connection_ssid(c) == ssid]

    def network_row(self, wifi, point):
        ssid, ap = point["ssid"], point["ap"]
        controls = Gtk.Box(spacing=8)
        if point["secure"]:
            lock = kiteui.icon_image("network-wireless-encrypted-symbolic", 16)
            lock.set_tooltip_text("Needs a password")
            controls.pack_start(lock, False, False, 0)
        if point["active"]:
            state = "Connected"
            button = kiteui.pill_button("Disconnect", compact=True)
            button.connect("clicked", lambda *_: self.disconnect(wifi))
        elif self.busy_ssid == ssid:
            state = "Connecting…"
            button = kiteui.pill_button("Cancel", compact=True)
            button.connect("clicked", lambda *_: self.disconnect(wifi))
        else:
            state = "Saved" if point["saved"] else ("Secured" if point["secure"] else "Open")
            button = kiteui.pill_button("Connect", compact=True, suggested=False)
            button.connect("clicked", lambda *_: self.connect_to(wifi, ap, ssid))
        controls.pack_start(button, False, False, 0)
        if point["saved"]:
            forget = kiteui.round_button("user-trash-symbolic", "Forget this network", compact=True)
            forget.connect("clicked", lambda *_: self.forget(wifi, ssid))
            controls.pack_start(forget, False, False, 0)
        row = kiteui.Row(ssid, "%s · %s" % (state, net.strength_words(point["strength"])),
                         icon=net.strength_icon(point["strength"]), control=controls)
        if point["active"]:
            kiteui.add_class(row.get_child().get_children()[0], "kite-accent-icon")
        return row

    def show_wired(self, devices):
        self.wired.clear()
        for dev in devices:
            state = dev.get_state()
            if state == NM.DeviceState.ACTIVATED:
                speed = dev.get_speed()
                words = "Connected" + (", %d Mb/s" % speed if speed else "")
            elif not dev.get_carrier():
                words = "Cable unplugged"
            elif state in (NM.DeviceState.PREPARE, NM.DeviceState.CONFIG, NM.DeviceState.IP_CONFIG,
                           NM.DeviceState.IP_CHECK, NM.DeviceState.SECONDARIES):
                words = "Connecting…"
            elif state == NM.DeviceState.UNMANAGED:
                words = "Not managed by KiteOS"
            else:
                words = "Not connected"
            title = "Wired" if len(devices) == 1 else "Wired (%s)" % dev.get_iface()
            self.wired.add_row(kiteui.Row(title, words, icon="network-wired-symbolic"))
        widgets.show(self.wired_section, bool(devices))

    def show_details(self, wifi, wired):
        self.details.clear()
        active = [d for d in ([wifi] if wifi is not None else []) + wired
                  if d.get_state() == NM.DeviceState.ACTIVATED]
        if not active:
            widgets.show(self.details_section, False)
            return
        dev = active[0]
        rows = [("Interface", dev.get_iface() or "")]
        ip4 = dev.get_ip4_config()
        if ip4 is not None:
            addresses = ["%s/%d" % (a.get_address(), a.get_prefix()) for a in ip4.get_addresses()]
            if addresses:
                rows.append(("IP address", "\n".join(addresses)))
            if ip4.get_gateway():
                rows.append(("Router", ip4.get_gateway()))
            if ip4.get_nameservers():
                rows.append(("DNS", "\n".join(ip4.get_nameservers())))
        ip6 = dev.get_ip6_config()
        if ip6 is not None:
            addresses = [a.get_address() for a in ip6.get_addresses()]
            if addresses:
                rows.append(("IPv6 address", "\n".join(addresses[:3])))
        if len(rows) == 1:
            rows.append(("IP address", "Not given yet"))
        if dev.get_hw_address():
            rows.append(("Hardware address", dev.get_hw_address()))
        active_conn = dev.get_active_connection()
        remote = active_conn.get_connection() if active_conn is not None else None
        if remote is not None:
            form = nmconn.ip_form(remote)
            words = "Automatic (DHCP)" if form["ip4"] == "auto" else "Fixed address"
            if form["dns_mode"] == "manual" and form["ip4"] == "auto":
                words += ", your own DNS"
            if form["metered"]:
                words += ", metered"
            edit = kiteui.pill_button("Edit", compact=True)
            edit.connect("clicked", lambda *_: self.edit_ip(dev, remote))
            self.details.add_row(self.row("ip-settings", words, edit, title="IP settings"))
        for title, value in rows:
            self.details.add_row(widgets.info_row(title, value))
        widgets.show(self.details_section)

    # ----------------------------------------------------------------- actions --
    def on_wifi_switch(self, on):
        if self.client is None:
            return
        self.client.dbus_set_property(NM.DBUS_PATH, NM.DBUS_INTERFACE, "WirelessEnabled",
                                      GLib.Variant("b", bool(on)), -1, None, self.on_property_set, None)

    def on_property_set(self, client, result, _data):
        try:
            client.dbus_set_property_finish(result)
        except GLib.Error as e:
            if self.on_screen:
                self.say("Wi-Fi could not be switched: %s" % e.message, "error")
        self.queue_refresh()

    def connect_to(self, wifi, ap, ssid):
        if self.client is None:
            return
        self.say("")
        known = self.saved_connections(ssid)
        if known:
            self.pending = (ssid, known[0], False)
            self.busy_ssid = ssid
            self.client.activate_connection_async(known[0], wifi, ap.get_path(), None, self.on_activated, ssid)
            self.queue_refresh()
            return
        management = key_management(ap)
        if management == "802.1x":
            enterprise = netdialogs.ask_enterprise(self.window, ssid)
            if enterprise is None or self.client is None:
                return
            connection = nmconn.wifi_connection(ssid, "wpa-eap", enterprise=enterprise)
            self.pending = (ssid, None, True)
            self.busy_ssid = ssid
            self.client.add_and_activate_connection_async(connection, wifi, ap.get_path(), None,
                                                          self.on_added, ssid)
            self.queue_refresh()
            return
        connection = NM.SimpleConnection.new()
        if management:
            password = kiteui.ask_text(self.window, "Password for “%s”" % ssid,
                                       "The Wi-Fi password is often on the router.", ok="Connect",
                                       placeholder="Password", password=True)
            if not password:
                return
            security = NM.SettingWirelessSecurity.new()
            security.set_property("key-mgmt", management)
            security.set_property("wep-key0" if management == "none" else "psk", password)
            connection.add_setting(security)
        self.pending = (ssid, None, True)
        self.busy_ssid = ssid
        self.client.add_and_activate_connection_async(connection, wifi, ap.get_path(), None,
                                                      self.on_added, ssid)
        self.queue_refresh()

    def on_added(self, client, result, ssid):
        try:
            active = client.add_and_activate_connection_finish(result)
            if self.pending and self.pending[0] == ssid and active is not None:
                self.pending = (ssid, active.get_connection(), True)
        except GLib.Error as e:
            self.failed(ssid, e.message)
        self.queue_refresh()

    def on_activated(self, client, result, ssid):
        try:
            client.activate_connection_finish(result)
        except GLib.Error as e:
            self.failed(ssid, e.message)
        self.queue_refresh()

    def failed(self, ssid, reason=None):
        if self.busy_ssid == ssid:
            self.busy_ssid = None
        self.pending = None
        if self.on_screen:
            self.say("Could not connect to “%s”%s" % (ssid, ": %s" % reason if reason else "."), "error")

    def on_device_state(self, dev, new, _old, reason):
        """A connection attempt ended: say so, and do not keep a network that
        was added here with a password that turned out wrong."""
        if isinstance(dev, NM.DeviceWifi) and self.pending:
            ssid, connection, made_here = self.pending
            if new == NM.DeviceState.ACTIVATED:
                self.pending = None
                self.busy_ssid = None
            elif new == NM.DeviceState.FAILED or \
                    (new == NM.DeviceState.DISCONNECTED and reason == NM.DeviceStateReason.NO_SECRETS):
                wrong = reason in (NM.DeviceStateReason.NO_SECRETS,
                                   NM.DeviceStateReason.SUPPLICANT_DISCONNECT,
                                   NM.DeviceStateReason.SUPPLICANT_TIMEOUT)
                self.pending = None
                self.busy_ssid = None
                if made_here and connection is not None:
                    connection.delete_async(None, None, None)
                self.say("Could not connect to “%s”.%s" % (ssid, " Check the password and try again."
                                                           if wrong else ""), "error")
        self.queue_refresh()

    def disconnect(self, wifi):
        self.pending = None
        self.busy_ssid = None
        wifi.disconnect_async(None, self.on_disconnected, None)

    def on_disconnected(self, wifi, result, _data):
        try:
            wifi.disconnect_finish(result)
        except GLib.Error as e:
            if self.on_screen:
                self.say("Could not disconnect: %s" % e.message, "error")
        self.queue_refresh()

    def forget(self, wifi, ssid):
        if self.client is None:
            return
        if not kiteui.confirm(self.window, "Forget “%s”?" % ssid,
                              "Its password is removed; this computer will no longer join it by itself.",
                              ok="Forget", destructive=True):
            return
        for conn in self.saved_connections(ssid):
            conn.delete_async(None, self.on_forgotten, None)

    def on_forgotten(self, conn, result, _data):
        try:
            conn.delete_finish(result)
        except GLib.Error as e:
            if self.on_screen:
                self.say("The network could not be forgotten: %s" % e.message, "error")
        self.queue_refresh()

    # ------------------------------------------------------ hidden networks --
    def on_hidden(self, _button):
        wifi = self.wifi_device()
        if self.client is None or wifi is None:
            return
        answer = netdialogs.ask_hidden(self.window)
        if answer is None or self.client is None:
            return
        ssid, security, password, enterprise = answer
        self.say("")
        connection = nmconn.wifi_connection(ssid, security, password, hidden=True, enterprise=enterprise)
        self.pending = (ssid, None, True)
        self.busy_ssid = ssid
        self.client.add_and_activate_connection_async(connection, wifi, None, None, self.on_added, ssid)
        self.queue_refresh()

    # ------------------------------------------------------ IP settings --
    def edit_ip(self, dev, remote):
        name = remote.get_id() or dev.get_iface()
        values = netdialogs.ask_ip(self.window, name, nmconn.ip_form(remote))
        if values is None or self.client is None:
            return
        try:
            nmconn.apply_ip_form(remote, values)
        except (GLib.Error, TypeError, ValueError) as e:
            self.say("The settings could not be made: %s" % e, "error")
            return
        remote.commit_changes_async(True, None, self.on_committed, dev)

    def on_committed(self, remote, result, dev):
        try:
            remote.commit_changes_finish(result)
        except GLib.Error as e:
            if self.on_screen:
                self.say("The settings were not saved: %s" % e.message, "error")
            return
        # Apply them now; a device that cannot take them while up connects again.
        dev.reapply_async(remote, 0, 0, None, self.on_reapplied, remote)

    def on_reapplied(self, dev, result, remote):
        try:
            dev.reapply_finish(result)
        except GLib.Error:
            if self.client is not None:
                self.client.activate_connection_async(remote, dev, None, None, self.on_activated, remote.get_id())
        if self.on_screen:
            self.say("The new IP settings are in use.")
        self.queue_refresh()

    # ------------------------------------------------------------- flight mode --
    def watch_flight(self):
        """Show flight mode as the shell has it, and follow it while the page
        is on screen (the quick-settings tile changes it too)."""
        self.show_flight()
        if self.monitor is None:
            try:
                self.monitor = Gio.File.new_for_path(hotspot.shell_ini()).monitor_file(Gio.FileMonitorFlags.NONE, None)
                self.monitor.connect("changed", lambda *_: self.show_flight())
            except GLib.Error:
                self.monitor = None

    def show_flight(self):
        if self.flight_busy:
            return
        self.later(hotspot.flight_mode, self.fill_flight)

    def fill_flight(self, on):
        self.flight_switch.set_quietly(bool(on))
        self.flight_row.set_subtitle("On: Wi-Fi, Bluetooth and mobile broadband are off" if on else
                                     "Off. Turn it on to stop all wireless communication, as on a plane.")

    def on_flight(self, on):
        self.flight_busy = True
        self.flight_row.set_subtitle("Turning on…" if on else "Turning off…")

        def done(result):
            ok, why = result
            self.flight_busy = False
            if not ok and self.on_screen:
                self.say("Flight mode could not be turned %s: %s." % ("on" if on else "off", why), "error")
            self.show_flight()
            self.queue_refresh()

        kiteui.run_async(lambda: hotspot.set_flight_mode(on), done,
                         lambda e: done((False, str(e))))

    # ---------------------------------------------------------- mobile hotspot --
    def hotspot_connections(self):
        if self.client is None:
            return []
        return [c for c in self.client.get_connections() if nmconn.is_hotspot(c)]

    def active_hotspot(self, wifi):
        active = wifi.get_active_connection() if wifi is not None else None
        conn = active.get_connection() if active is not None else None
        return active if conn is not None and nmconn.is_hotspot(conn) else None

    def show_hotspot(self, wifi, wired):
        can = wifi is not None and bool(wifi.get_capabilities() & NM.DeviceWifiCapabilities.AP)
        widgets.show(self.hotspot_section, can)
        if not can:
            return
        saved = self.hotspot_connections()
        form = nmconn.hotspot_form(saved[0]) if saved else None
        active = self.active_hotspot(wifi)
        running = active is not None and wifi.get_state() == NM.DeviceState.ACTIVATED
        starting = active is not None and not running
        radio = self.client.wireless_get_enabled() and self.client.wireless_hardware_get_enabled()
        self.hotspot_switch.set_quietly(active is not None)
        self.hotspot_switch.set_sensitive(radio and not self.hotspot_busy)
        if not radio:
            words = "Turn Wi-Fi on to share a connection"
        elif running:
            words = "On: phones and other devices can join “%s”" % (form["ssid"] if form else "")
        elif starting or self.hotspot_busy:
            words = "Starting…"
        else:
            words = "Off. Share this computer's internet connection with phones and other devices."
        self.hotspot_row.set_subtitle(words)
        if form:
            self.hotspot_name.set_text(form["ssid"])
            self.hotspot_edit_row.set_subtitle("Band: %s" % hotspot.band_words(form["band"]))
        else:
            self.hotspot_name.set_text(hotspot.default_name())
            self.hotspot_edit_row.set_subtitle("A password is made when you first turn it on")
        cable = any(d.get_state() == NM.DeviceState.ACTIVATED for d in wired)
        self.hotspot_note.set_text(
            "This computer's Wi-Fi becomes the hotspot, so its own Wi-Fi connection is left while it is on; "
            "the internet it shares comes from %s. A hotspot uses more battery." %
            ("the wired connection" if cable else "a cable or a mobile modem"))

    def on_hotspot(self, on):
        wifi = self.wifi_device()
        if self.client is None or wifi is None:
            return
        self.say("")
        if not on:
            active = self.active_hotspot(wifi)
            if active is not None:
                self.client.deactivate_connection_async(active, None, self.on_hotspot_stopped, None)
            return
        saved = self.hotspot_connections()
        self.hotspot_busy = True
        if saved:
            self.client.activate_connection_async(saved[0], wifi, None, None, self.on_hotspot_started, None)
        else:
            form = {"ssid": hotspot.default_name(), "password": hotspot.new_password(), "band": ""}
            self.client.add_and_activate_connection_async(nmconn.hotspot_connection(form), wifi, None, None,
                                                          self.on_hotspot_added, None)
        self.queue_refresh()

    def on_hotspot_added(self, client, result, _data):
        try:
            client.add_and_activate_connection_finish(result)
        except GLib.Error as e:
            self.hotspot_failed(e.message)
        self.hotspot_busy = False
        self.queue_refresh()

    def on_hotspot_started(self, client, result, _data):
        try:
            client.activate_connection_finish(result)
        except GLib.Error as e:
            self.hotspot_failed(e.message)
        self.hotspot_busy = False
        self.queue_refresh()

    def on_hotspot_stopped(self, client, result, _data):
        try:
            client.deactivate_connection_finish(result)
        except GLib.Error as e:
            if self.on_screen:
                self.say("The hotspot could not be turned off: %s" % e.message, "error")
        self.queue_refresh()

    def hotspot_failed(self, reason):
        if self.on_screen:
            self.say("The hotspot could not start: %s" % reason, "error")

    def on_hotspot_edit(self, _button):
        saved = self.hotspot_connections()
        if not saved:
            self.edit_hotspot(None, {"ssid": hotspot.default_name(), "password": hotspot.new_password(),
                                     "band": ""})
            return
        remote = saved[0]

        def got(conn, result, _data):
            form = nmconn.hotspot_form(conn)
            try:
                secrets = conn.get_secrets_finish(result)
                if secrets is not None:
                    conn.update_secrets(NM.SETTING_WIRELESS_SECURITY_SETTING_NAME, secrets)
                    form = nmconn.hotspot_form(conn)
            except GLib.Error:
                pass                                # the password is typed again
            if self.on_screen:
                self.edit_hotspot(conn, form)

        remote.get_secrets_async(NM.SETTING_WIRELESS_SECURITY_SETTING_NAME, None, got, None)

    def edit_hotspot(self, remote, current):
        form = FormDialog(self.window, "Mobile hotspot",
                          "Phones and other devices join the hotspot with this name and password.",
                          ok="Save")
        form.entry("ssid", "Network name", current["ssid"])
        form.entry("password", "Password", current["password"], password=True,
                   hint="At least 8 characters.")
        form.drop("band", "Band", list(hotspot.BANDS), current.get("band") or "")
        form.check = hotspot.check_hotspot
        values = form.ask()
        if values is None or self.client is None:
            return
        if remote is None:
            conn = nmconn.hotspot_connection(values)
            self.client.add_connection_async(conn, True, None, self.on_hotspot_saved, None)
            return
        nmconn.hotspot_connection(values, remote)
        remote.commit_changes_async(True, None, self.on_hotspot_committed, None)

    def on_hotspot_saved(self, client, result, _data):
        try:
            client.add_connection_finish(result)
        except GLib.Error as e:
            if self.on_screen:
                self.say("The hotspot settings were not saved: %s" % e.message, "error")
        self.queue_refresh()

    def on_hotspot_committed(self, remote, result, _data):
        try:
            remote.commit_changes_finish(result)
        except GLib.Error as e:
            if self.on_screen:
                self.say("The hotspot settings were not saved: %s" % e.message, "error")
            return
        wifi = self.wifi_device()
        if wifi is not None and self.active_hotspot(wifi) is not None and self.client is not None:
            # a running hotspot takes the new name and password by starting again
            self.client.activate_connection_async(remote, wifi, None, None, self.on_hotspot_started, None)
        self.queue_refresh()

    # ------------------------------------------------------------------ proxy --
    def show_proxy(self):
        settings = proxy_settings()
        if settings is None:
            return
        mode = settings.get_string("mode")
        if mode == "manual":
            http = settings.get_child("http")
            text = "%s:%d" % (http.get_string("host"), http.get_int("port")) if http.get_string("host") else "Manual"
        elif mode == "auto":
            text = "Setup script"
        else:
            text = "Off"
        self.proxy_value.set_text(text)

    def on_proxy(self, _button):
        settings = proxy_settings()
        if settings is None:
            return
        http = settings.get_child("http")
        current = {"mode": settings.get_string("mode") if settings.get_string("mode") in ("none", "auto", "manual")
                   else "none",
                   "url": settings.get_string("autoconfig-url"), "host": http.get_string("host"),
                   "port": str(http.get_int("port") or ""), "ignore": ", ".join(settings.get_strv("ignore-hosts"))}
        values = netdialogs.ask_proxy(self.window, current)
        if values is None:
            return
        mode = values["mode"]
        if mode == "auto":
            settings.set_string("autoconfig-url", values["url"].strip())
        elif mode == "manual":
            host, port = values["host"].strip(), int(values["port"])
            for child in ("http", "https", "ftp"):
                part = settings.get_child(child)
                part.set_string("host", host)
                part.set_int("port", port)
            settings.set_boolean("use-same-proxy", True)
            ignore = netconf.ignore_list(values.get("ignore"))
            settings.set_strv("ignore-hosts", ignore or ["localhost", "127.0.0.0/8", "::1"])
        settings.set_string("mode", mode)
        Gio.Settings.sync()
        self.show_proxy()


def proxy_schema():
    source = Gio.SettingsSchemaSource.get_default()
    return source.lookup("org.gnome.system.proxy", True) if source is not None else None


def proxy_settings():
    return Gio.Settings.new("org.gnome.system.proxy") if proxy_schema() is not None else None
