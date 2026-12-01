"""Sound devices from `pactl list sinks|sources` as plain text. No GTK.

Why not `pactl -f json`: pactl 17's JSON writer refuses every byte above
ASCII ("Invalid non-ASCII character" on stderr) and writes "(null)" in place
of the whole string, so "Lautsprecher (Kopfhörer)", "内置扬声器" and
"Iwan’s AirPods" (a phone's curly apostrophe) all came out as "(null)". The
plain listing prints the names as they are (UTF-8) in every locale; run it
with LC_ALL=C (ENV below) so its labels ("Name:", "Mute:") are not translated.

Shared by Settings > Sound (kitesettings/sound.py) and the quick-settings
output chooser (kiteshell/quick.py):

    from kitesettings import pactl
    devices = pactl.parse_listing(text)   # text of `LC_ALL=C pactl list sinks`
    # [{"name", "description", "mute", "percent", "properties"}], in pactl's
    # order; "description" falls back to device.description, then the name.
"""
import os
import re

# The labels pactl prints are only stable untranslated; C keeps the names
# themselves as raw UTF-8 bytes, which is what we want.
ENV_OVERRIDES = {"LC_ALL": "C"}

_HEADER = re.compile(r"^(Sink|Source|Sink Input|Source Output) #(\d+)\s*$")
_FIELD = re.compile(r"^\t([A-Za-z][A-Za-z ]*):\s?(.*)$")
_PROP = re.compile(r'^\t\t([^\s=]+) = "(.*)"\s*$')
_PERCENT = re.compile(r"(\d+)%")


def env():
    """The environment to run pactl's plain listing in (os.environ + C)."""
    e = dict(os.environ)
    e.update(ENV_OVERRIDES)
    return e


def text(data):
    """pactl's output as text, whatever it came as: bytes are decoded as
    UTF-8 with any broken byte replaced, never an exception."""
    if isinstance(data, (bytes, bytearray)):
        return bytes(data).decode("utf-8", "replace")
    return data or ""


def _unquote(value):
    # pa_proplist_to_string escapes a double quote and a backslash.
    return value.replace('\\"', '"').replace("\\\\", "\\")


def volume_percent(line):
    """The channels' average from a "Volume:" line
    ("front-left: 65536 / 100% / 0.00 dB,   front-right: ..."), 0 if none."""
    values = [int(v) for v in _PERCENT.findall(line or "")]
    return int(round(sum(values) / len(values))) if values else 0


def _blocks(data):
    """Every "Sink #N", "Source #N", "Sink Input #N" ... block of pactl's
    plain listing as {"kind", "index", "name", "description", "mute",
    "percent", "properties", "sink", "corked"}."""
    devices = []
    current = None
    in_props = False
    for raw in text(data).splitlines():
        line = raw.rstrip("\r")
        head = _HEADER.match(line)
        if head:
            current = {"kind": head.group(1), "index": int(head.group(2)), "name": "", "description": "",
                       "mute": False, "percent": 0, "properties": {}, "sink": None, "corked": False}
            devices.append(current)
            in_props = False
            continue
        if current is None:
            continue
        if in_props:
            prop = _PROP.match(line)
            if prop:
                current["properties"][prop.group(1)] = _unquote(prop.group(2))
                continue
            if line.startswith("\t\t"):
                continue
            in_props = False
        field = _FIELD.match(line)
        if not field:
            continue
        key, value = field.group(1).strip(), field.group(2).strip()
        if key == "Name":
            current["name"] = value
        elif key == "Description":
            current["description"] = value
        elif key == "Mute":
            current["mute"] = value.lower() == "yes"
        elif key == "Volume" and not current.get("_volume_seen"):
            current["percent"] = volume_percent(value)
            current["_volume_seen"] = True
        elif key == "Properties":
            in_props = True
        elif key == "Sink":
            current["sink"] = value
        elif key == "Corked":
            current["corked"] = value.lower() == "yes"
    for device in devices:
        device.pop("_volume_seen", None)
    return devices


def parse_listing(data):
    """Every sink or source in `pactl list sinks|sources` (plain text)."""
    out = []
    for device in _blocks(data):
        if device["kind"] not in ("Sink", "Source"):
            continue
        if not device["name"]:
            continue
        props = device["properties"]
        description = device["description"]
        if not description or description == "(null)":
            description = props.get("device.description") or ""
        if not description or description == "(null)":
            description = device["name"]
        device["description"] = description
        out.append(device)
    return out


def is_monitor(device):
    """A sink's monitor is a source that records what is played, not a
    microphone."""
    props = device.get("properties") or {}
    return props.get("device.class") == "monitor" or str(device.get("name", "")).endswith(".monitor")


# Streams of KiteOS's own that are not an app's sound (the microphone level
# meter of Settings > Sound, an event sound of the desktop).
OWN_STREAMS = ("KiteOS Settings",)


def parse_streams(data):
    """The apps playing sound, from `LC_ALL=C pactl list sink-inputs`:
    [{"index", "app", "title", "icon", "mute", "percent", "sink", "corked"}]
    in pactl's order. "app" is the app's own name (application.name), else
    its program; "title" what it plays (media.name), "" when it says nothing
    more than its name."""
    out = []
    for block in _blocks(data):
        if block["kind"] != "Sink Input":
            continue
        props = block["properties"]
        app = (props.get("application.name") or props.get("application.process.binary")
               or props.get("node.name") or "").strip()
        if not app or app in OWN_STREAMS or props.get("media.role") == "event":
            continue
        title = (props.get("media.name") or "").strip()
        if title.lower() in (app.lower(), "playback", "audio stream", "playstream", "(null)", "-"):
            title = ""
        out.append({"index": block["index"], "app": app, "title": title,
                    "icon": props.get("application.icon_name") or "",
                    "binary": props.get("application.process.binary") or "",
                    "mute": block["mute"], "percent": block["percent"], "sink": block["sink"],
                    "corked": block["corked"]})
    return out
