"""The screens, as wlr-randr reports them. No GTK here.

    outputs = read_outputs()          # [] when the compositor cannot be asked
    out = outputs[0]
    out["name"], out["enabled"], out["scale"], out["transform"], out["position"]
    resolutions(out)                  # [(1920, 1080), (1366, 768), ...] largest first
    refresh_rates(out, 1920, 1080)    # [60.0, 48.0]
    mode_value(1920, 1080, 60.0)      # "1920x1080@60000": what Wayfire's [output:NAME] mode takes

`wlr-randr --json` is used where this version has it; otherwise its text is
parsed. Changes are not made here: the page calls kite-shell-config.
"""
import json
import os
import re

from . import util

TRANSFORMS = (("normal", "Landscape"), ("90", "Portrait (turned right)"),
              ("180", "Landscape (upside down)"), ("270", "Portrait (turned left)"))
SCALES = (1.0, 1.25, 1.5, 1.75, 2.0)
MIN_LOGICAL_WIDTH = 800           # a scale that leaves less than this is not offered


def _output(name):
    return {"name": name, "description": "", "make": "", "model": "", "enabled": True, "modes": [],
            "position": (0, 0), "transform": "normal", "scale": 1.0, "physical": (0, 0)}


def parse_json(text):
    """The outputs from `wlr-randr --json`; raises ValueError on other text."""
    data = json.loads(text)
    if not isinstance(data, list):
        raise ValueError("not a list of outputs")
    outputs = []
    for item in data:
        out = _output(str(item.get("name", "")))
        out["description"] = item.get("description") or ""
        out["make"] = item.get("make") or ""
        out["model"] = item.get("model") or ""
        out["enabled"] = bool(item.get("enabled", True))
        size = item.get("physical_size") or {}
        out["physical"] = (int(size.get("width", 0) or 0), int(size.get("height", 0) or 0))
        for m in item.get("modes") or []:
            out["modes"].append({"width": int(m.get("width", 0)), "height": int(m.get("height", 0)),
                                 "refresh": float(m.get("refresh", 0) or 0),
                                 "preferred": bool(m.get("preferred")), "current": bool(m.get("current"))})
        pos = item.get("position") or {}
        out["position"] = (int(pos.get("x", 0) or 0), int(pos.get("y", 0) or 0))
        out["transform"] = str(item.get("transform") or "normal")
        out["scale"] = float(item.get("scale") or 1.0)
        outputs.append(out)
    return outputs


_MODE = re.compile(r"^\s+(\d+)x(\d+)(?: px)?(?:, ([\d.]+) Hz)?(?: \(([^)]*)\))?\s*$")


def parse_text(text):
    """The outputs from wlr-randr's plain listing."""
    outputs, out, in_modes = [], None, False
    for line in text.splitlines():
        if not line.strip():
            continue
        if not line[0].isspace():
            name, _, rest = line.partition(" ")
            out = _output(name)
            out["description"] = rest.strip().strip('"')
            outputs.append(out)
            in_modes = False
            continue
        if out is None:
            continue
        mode = _MODE.match(line)
        if in_modes and mode:
            flags = [f.strip() for f in (mode.group(4) or "").split(",")]
            out["modes"].append({"width": int(mode.group(1)), "height": int(mode.group(2)),
                                 "refresh": float(mode.group(3) or 0), "preferred": "preferred" in flags,
                                 "current": "current" in flags})
            continue
        key, _, value = line.strip().partition(":")
        value = value.strip()
        in_modes = key == "Modes"
        if key == "Enabled":
            out["enabled"] = value == "yes"
        elif key == "Make":
            out["make"] = "" if value == "(null)" else value
        elif key == "Model":
            out["model"] = "" if value == "(null)" else value
        elif key == "Physical size":
            m = re.match(r"(\d+)x(\d+)", value)
            if m:
                out["physical"] = (int(m.group(1)), int(m.group(2)))
        elif key == "Position":
            m = re.match(r"(-?\d+),\s*(-?\d+)", value)
            if m:
                out["position"] = (int(m.group(1)), int(m.group(2)))
        elif key == "Transform":
            out["transform"] = value or "normal"
        elif key == "Scale":
            try:
                out["scale"] = float(value)
            except ValueError:
                pass
    return outputs


def parse(text):
    """Either form of wlr-randr's output."""
    if text.lstrip().startswith("["):
        try:
            return parse_json(text)
        except (ValueError, TypeError, AttributeError):
            return []
    return parse_text(text)


def read_outputs():
    rc, text = util.run(["wlr-randr", "--json"])
    if rc == 0 and text.lstrip().startswith("["):
        return parse(text)
    rc, text = util.run(["wlr-randr"])
    return parse_text(text) if rc == 0 else []


# ------------------------------------------------------------------ modes --
def current_mode(out):
    """The mode in use, else the preferred one, else the first; None without modes."""
    for flag in ("current", "preferred"):
        for mode in out["modes"]:
            if mode[flag]:
                return mode
    return out["modes"][0] if out["modes"] else None


def resolutions(out):
    """Every (width, height) the screen offers, largest first."""
    sizes = {(m["width"], m["height"]) for m in out["modes"]}
    return sorted(sizes, key=lambda s: (s[0] * s[1], s[0]), reverse=True)


def refresh_rates(out, width, height):
    """The refresh rates (Hz) offered at a resolution, highest first; rates
    that read the same to a person (59.94 and 59.95) are listed once."""
    seen, rates = set(), []
    for m in sorted(out["modes"], key=lambda m: m["refresh"], reverse=True):
        if (m["width"], m["height"]) != (width, height):
            continue
        label = rate_label(m["refresh"])
        if label not in seen:
            seen.add(label)
            rates.append(m["refresh"])
    return rates


def rate_label(hz):
    text = ("%.2f" % hz).rstrip("0").rstrip(".")
    return "%s Hz" % text


def mode_value(width, height, refresh=None):
    """A mode as Wayfire's [output:NAME] `mode` option takes it (the rate in
    mHz, so 59.94 Hz is not mistaken for 60)."""
    if refresh:
        return "%dx%d@%d" % (width, height, round(refresh * 1000))
    return "%dx%d" % (width, height)


def parse_mode_value(value):
    """(width, height, Hz or None) from a Wayfire mode value; None for
    "auto", "off", "mirror X" and anything else."""
    m = re.match(r"^\s*(\d+)\s*x\s*(\d+)(?:@(\d+))?\s*$", value or "")
    if not m:
        return None
    rate = int(m.group(3)) if m.group(3) else None
    if rate is not None:
        rate = rate / 1000.0 if rate >= 1000 else float(rate)
    return int(m.group(1)), int(m.group(2)), rate


def scale_label(scale):
    return "%d %%" % round(scale * 100)


def scale_choices(width, height=0):
    """The scales worth offering for a screen of this many pixels."""
    choices = [s for s in SCALES if width / s >= MIN_LOGICAL_WIDTH]
    return choices or [1.0]


def logical_size(out, mode=None):
    """The room the screen takes on the desktop: pixels over scale, turned."""
    mode = mode or current_mode(out)
    if not mode:
        return 0, 0
    w, h = mode["width"] / out["scale"], mode["height"] / out["scale"]
    if out["transform"] in ("90", "270", "flipped-90", "flipped-270"):
        w, h = h, w
    return int(round(w)), int(round(h))


# ----------------------------------------------------------- two screens --
def arrangement(first, second, second_mode_value=None):
    """Where SECOND is against FIRST: "mirror", "left" or "right"."""
    if (second_mode_value or "").strip().startswith("mirror"):
        return "mirror"
    return "left" if second["position"][0] < first["position"][0] else "right"


def arrange(first, second, where):
    """The settings that put SECOND to the "left" or "right" of FIRST, or
    make it "mirror" FIRST: {output name: {key: value}}."""
    if where == "mirror":
        return {second["name"]: {"mode": "mirror %s" % first["name"]}}
    fw, _fh = logical_size(first)
    sw, _sh = logical_size(second)
    if where == "left":
        return {second["name"]: {"position": "0,0"}, first["name"]: {"position": "%d,0" % sw}}
    return {first["name"]: {"position": "0,0"}, second["name"]: {"position": "%d,0" % fw}}


def title(out):
    """A screen's name for people: make and model, else the description,
    else the connector."""
    text = " ".join(p for p in (out["make"], out["model"]) if p and p.lower() != "unknown")
    if text:
        return text
    return out["description"] or out["name"]


# --------------------------------------------- one screen only (Win+P) --
# As Windows' "PC screen only" / "Second screen only": the other screen is
# switched off (`mode off`), and what its own mode was is kept so that it
# comes back as it was (~/.config/kite/display-off.json).
INTERNAL = ("eDP", "LVDS", "DSI")


def is_internal(name):
    """A laptop's own panel, by its connector name (as kiteshell/lid.py;
    KITE_LID_INTERNAL names one for tests)."""
    override = os.environ.get("KITE_LID_INTERNAL")
    return name in override.split(",") if override else name.split("-")[0] in INTERNAL


def in_order(outputs):
    """The built-in screen first, the others as they come (the compositor
    may list the newest first): "the second screen" is the one plugged in,
    and in Duplicate that one shows the built-in screen's picture."""
    return sorted(outputs, key=lambda out: not is_internal(out["name"]))


def is_off(out, mode_value=None):
    return (mode_value or "").strip() == "off" or not out.get("enabled", True)


def arrangement_choice(first, second, settings):
    """Which of the arrangement choices is in force: "left", "right",
    "mirror", "first-only" or "second-only". SETTINGS: {name: the mode
    setting in force (kite-shell-config get output:NAME mode) or None}."""
    first_mode, second_mode = settings.get(first["name"]), settings.get(second["name"])
    if any((mode or "").strip().startswith("mirror") for mode in (first_mode, second_mode)):
        return "mirror"
    if is_off(second, second_mode) and not is_off(first, first_mode):
        return "first-only"
    if is_off(first, first_mode) and not is_off(second, second_mode):
        return "second-only"
    return arrangement(first, second, second_mode)


def only_label(out):
    """"Only the built-in screen" / "Only DELL U2419H" for the list."""
    return "Only the built-in screen" if is_internal(out["name"]) else "Only %s" % title(out)


def arrangement_items(first, second):
    return [("right", "Extend to the right"), ("left", "Extend to the left"), ("mirror", "Show the same on both"),
            ("first-only", only_label(first)), ("second-only", only_label(second))]


def arrange_with_off(first, second, where, settings, kept):
    """{output name: {key: value or None}} for any choice, None meaning
    "back to KiteOS's own value", and the new KEPT ({name: mode it had
    before it was switched off here, or None})."""
    kept = dict(kept or {})
    changes = {}

    def switch_off(out):
        had = settings.get(out["name"])
        if (had or "").strip() != "off":
            kept[out["name"]] = had if had and not had.strip().startswith("mirror") else None
        changes.setdefault(out["name"], {})["mode"] = "off"

    def switch_on(out):
        had = (settings.get(out["name"]) or "").strip()
        if had.startswith("mirror"):              # its own picture again, not the other's
            changes.setdefault(out["name"], {})["mode"] = None
        elif is_off(out, had):
            changes.setdefault(out["name"], {})["mode"] = kept.pop(out["name"], None)

    def nowhere():
        """No fixed places: the compositor puts whatever is on side by side
        (another screen may come beside the only one)."""
        for out in (first, second):
            changes.setdefault(out["name"], {})["position"] = None

    if where == "first-only":
        switch_on(first)
        switch_off(second)
        nowhere()
        return changes, kept
    if where == "second-only":
        switch_on(second)
        switch_off(first)
        nowhere()
        return changes, kept
    switch_on(first)
    if where == "mirror":
        kept.pop(second["name"], None)            # it mirrors now; its old mode is not wanted back
    else:
        switch_on(second)
    for name, keys in arrange(first, second, where).items():
        changes.setdefault(name, {}).update(keys)
    return changes, kept
