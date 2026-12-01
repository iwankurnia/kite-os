"""Sound devices, as `pactl -f json` reports them (PipeWire's or PulseAudio's
server). No GTK here.

    state = read_state()
    state["available"]            # False without a sound server
    state["sinks"], state["sources"]   # [{"name", "description", "percent", "muted"}]
    state["default_sink"], state["default_source"]
"""
import json

from . import util


def percent(volume):
    """One number for a device's channels: their average, in per cent."""
    values = []
    for channel in (volume or {}).values():
        if not isinstance(channel, dict):
            continue
        text = str(channel.get("value_percent", "")).strip().rstrip("%")
        try:
            values.append(float(text))
        except ValueError:
            if isinstance(channel.get("value"), (int, float)):
                values.append(channel["value"] * 100.0 / 65536)
    return int(round(sum(values) / len(values))) if values else 0


def is_monitor(item):
    """A sink's monitor is a source that records what is played: not a
    microphone, so it is not listed as an input."""
    props = item.get("properties") or {}
    return props.get("device.class") == "monitor" or str(item.get("name", "")).endswith(".monitor")


def parse_devices(text, inputs=False):
    """The sinks (or, with INPUTS, the sources without monitors) from
    `pactl -f json list sinks|sources`."""
    try:
        data = json.loads(text)
    except ValueError:
        return []
    if not isinstance(data, list):
        return []
    devices = []
    for item in data:
        if not isinstance(item, dict) or not item.get("name"):
            continue
        if inputs and is_monitor(item):
            continue
        props = item.get("properties") or {}
        devices.append({"name": item["name"],
                        "description": item.get("description") or props.get("device.description") or item["name"],
                        "percent": percent(item.get("volume")),
                        "muted": bool(item.get("mute"))})
    return devices


def parse_info(text):
    """(default sink name, default source name) from `pactl -f json info`."""
    try:
        data = json.loads(text)
    except ValueError:
        return "", ""
    if not isinstance(data, dict):
        return "", ""
    return data.get("default_sink_name") or "", data.get("default_source_name") or ""


def read_state():
    rc, info = util.run(["pactl", "-f", "json", "info"], timeout=5)
    if rc != 0:
        return {"available": False, "sinks": [], "sources": [], "default_sink": "", "default_source": ""}
    sink, source = parse_info(info)
    sinks = parse_devices(util.run(["pactl", "-f", "json", "list", "sinks"], timeout=5)[1])
    sources = parse_devices(util.run(["pactl", "-f", "json", "list", "sources"], timeout=5)[1], inputs=True)
    return {"available": True, "sinks": sinks, "sources": sources,
            "default_sink": sink, "default_source": source}


def chosen(devices, default_name):
    """The device in use: the server's default, else the first one."""
    for device in devices:
        if device["name"] == default_name:
            return device
    return devices[0] if devices else None


def volume_icon(percent_value, muted, inputs=False):
    if inputs:
        return "microphone-sensitivity-muted-symbolic" if muted or percent_value == 0 \
            else "audio-input-microphone-symbolic"
    if muted or percent_value == 0:
        return "audio-volume-muted-symbolic"
    if percent_value < 34:
        return "audio-volume-low-symbolic"
    if percent_value < 67:
        return "audio-volume-medium-symbolic"
    return "audio-volume-high-symbolic"


# ----------------------------------------------------------------- changes --
def set_default(name, inputs=False):
    return util.run(["pactl", "set-default-source" if inputs else "set-default-sink", name], timeout=5)[0] == 0


def set_volume(name, percent_value, inputs=False):
    value = "%d%%" % max(0, min(100, int(percent_value)))
    return util.run(["pactl", "set-source-volume" if inputs else "set-sink-volume", name, value], timeout=5)[0] == 0


def set_mute(name, muted, inputs=False):
    return util.run(["pactl", "set-source-mute" if inputs else "set-sink-mute", name,
                     "1" if muted else "0"], timeout=5)[0] == 0
