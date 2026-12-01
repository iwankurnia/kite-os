"""Keyboard layouts from xkeyboard-config's list, and the keyboard shortcuts
of the compositor in plain words. No GTK here.

    layouts()             # [("us", "English (US)"), ...] by name
    variants("us")        # [("", "Default"), ("dvorak", "English (Dvorak)"), ...]
    shortcuts(ini_text)   # [("Windows", "Close the window", "Alt + F4"), ...]
"""
import os

from . import util


def rules_file():
    return os.environ.get("KITE_XKB_RULES", "/usr/share/X11/xkb/rules/evdev.lst")


def parse_rules(text):
    """({layout: name}, {layout: [(variant, name)]}) from an evdev.lst text."""
    layouts, variants, section = {}, {}, None
    for line in text.splitlines():
        if line.startswith("!"):
            section = line[1:].strip()
            continue
        parts = line.split(None, 1)
        if len(parts) < 2:
            continue
        code, rest = parts[0], parts[1].strip()
        if section == "layout":
            layouts[code] = rest
        elif section == "variant" and ":" in rest:
            layout, name = rest.split(":", 1)
            variants.setdefault(layout.strip(), []).append((code, name.strip()))
    return layouts, variants


def _rules():
    return parse_rules(util.read_text(rules_file()))


def layouts():
    """[(code, name)] sorted by name; "custom" is left out."""
    found, _ = _rules()
    return sorted(((c, n) for c, n in found.items() if c != "custom"), key=lambda i: i[1].lower())


def variants(layout):
    """[(variant, name)] of a layout, the plain one ("") first."""
    _, found = _rules()
    return [("", "Default")] + sorted(found.get(layout, []), key=lambda i: i[1].lower())


def layout_name(code, variant=""):
    names, found = _rules()
    for v, name in found.get(code, []):
        if variant and v == variant:
            return name
    return names.get(code, code or "")


# --------------------------------------------------------------- shortcuts --
MODIFIERS = {"<super>": "Super", "<ctrl>": "Ctrl", "<alt>": "Alt", "<shift>": "Shift"}
KEYS = {"SPACE": "Space", "TAB": "Tab", "ESC": "Esc", "ENTER": "Enter", "SYSRQ": "Print Screen",
        "PRINT": "Print Screen", "LEFTBRACE": "[", "RIGHTBRACE": "]", "MINUS": "-", "EQUAL": "=",
        "UP": "Up", "DOWN": "Down", "LEFT": "Left", "RIGHT": "Right", "DELETE": "Delete",
        "BACKSPACE": "Backspace", "COMMA": ",", "DOT": ".", "SLASH": "/", "GRAVE": "`",
        "VOLUMEUP": "Volume up key", "VOLUMEDOWN": "Volume down key", "MUTE": "Mute key",
        "MICMUTE": "Microphone mute key", "BRIGHTNESSUP": "Brightness up key",
        "BRIGHTNESSDOWN": "Brightness down key", "PAGEUP": "Page Up", "PAGEDOWN": "Page Down",
        "HOME": "Home", "END": "End"}
BUTTONS = {"BTN_LEFT": "left mouse button", "BTN_RIGHT": "right mouse button",
           "BTN_MIDDLE": "middle mouse button"}

WINDOWS, DESKTOP, MEDIA = "Windows", "Apps and desktop", "Sound and screen"
# (section, option) of the compositor -> (group, what it does)
ACTIONS = {
    ("core", "close_top_view"): (WINDOWS, "Close the window"),
    ("switcher", "next_view"): (WINDOWS, "Switch to the next window"),
    ("switcher", "prev_view"): (WINDOWS, "Switch to the window before"),
    ("grid", "slot_c"): (WINDOWS, "Make the window fill the screen"),
    ("grid", "slot_l"): (WINDOWS, "Put the window on the left half"),
    ("grid", "slot_r"): (WINDOWS, "Put the window on the right half"),
    ("grid", "restore"): (WINDOWS, "Give the window its own size back"),
    ("wm-actions", "minimize"): (WINDOWS, "Minimise the window"),
    ("wm-actions", "toggle_fullscreen"): (WINDOWS, "Full screen"),
    ("wm-actions", "toggle_showdesktop"): (DESKTOP, "Show the desktop"),
    ("move", "activate"): (WINDOWS, "Move a window by dragging it"),
    ("resize", "activate"): (WINDOWS, "Resize a window by dragging it"),
}
# [command] names -> (group, what it does)
COMMANDS = {
    "start": (DESKTOP, "Open Start"),
    "taskview": (DESKTOP, "Task view: every window side by side"),
    "lock": (DESKTOP, "Lock the screen"),
    "files": (DESKTOP, "Open Files"),
    "terminal": (DESKTOP, "Open Terminal"),
    "tasks": (DESKTOP, "Open Task Manager"),
    "settings": (DESKTOP, "Open Settings"),
    "screenshot": (DESKTOP, "Take a picture of the screen"),
    "screenshot_area": (DESKTOP, "Take a picture of part of the screen"),
    "volume_up": (MEDIA, "Volume up"),
    "volume_down": (MEDIA, "Volume down"),
    "volume_mute": (MEDIA, "Mute the sound"),
    "mic_mute": (MEDIA, "Mute the microphone"),
    "brightness_up": (MEDIA, "Screen brighter"),
    "brightness_down": (MEDIA, "Screen dimmer"),
}
GROUPS = (WINDOWS, DESKTOP, MEDIA)


def parse_ini(text):
    """A Wayfire ini text as {section: {key: value}}."""
    out, section, pending = {}, None, ""
    for raw in text.splitlines():
        line = pending + raw.strip()
        pending = ""
        if line.endswith("\\"):
            pending = line[:-1]
            continue
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            out.setdefault(section, {})
        elif "=" in line and section is not None:
            key, value = line.split("=", 1)
            out[section][key.strip()] = value.strip()
    return out


def key_words(binding):
    """A Wayfire binding in words: "<super> KEY_SPACE" -> "Super + Space";
    alternatives ("a | b") are joined with "or". "" for none."""
    spoken = []
    for alternative in binding.split("|"):
        parts = []
        for token in alternative.split():
            low = token.lower()
            if low in MODIFIERS:
                parts.append(MODIFIERS[low])
            elif token in BUTTONS:
                parts.append(BUTTONS[token])
            elif token.startswith("KEY_"):
                name = token[4:]
                parts.append(KEYS.get(name, name if len(name) <= 3 else name.capitalize()))
            elif low in ("none", "disabled"):
                parts = []
                break
            else:
                parts.append(token)
        if parts:
            spoken.append(" + ".join(parts))
    return " or ".join(spoken)


def shortcuts(text):
    """[(group, what it does, keys in words)] from the compositor's settings
    file, grouped and in a steady order."""
    config = parse_ini(text)
    found = []
    for (section, option), (group, words) in ACTIONS.items():
        keys = key_words(config.get(section, {}).get(option, ""))
        if keys:
            found.append((group, words, keys))
    commands = config.get("command", {})
    for key, binding in commands.items():
        for prefix in ("repeatable_binding_", "binding_"):
            if not key.startswith(prefix):
                continue
            name = key[len(prefix):]
            keys = key_words(binding)
            if not keys:
                break
            if name in COMMANDS:
                group, words = COMMANDS[name]
            elif commands.get("command_" + name):
                group, words = DESKTOP, "Run “%s”" % commands["command_" + name]
            else:
                break
            found.append((group, words, keys))
            break
    order = {g: i for i, g in enumerate(GROUPS)}
    found.sort(key=lambda f: order.get(f[0], len(order)))        # stable: order within a group is kept
    return found


def shortcuts_file():
    return os.path.join(util.config_dir(), "wayfire.ini")
