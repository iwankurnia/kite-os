"""Light, dark and mixed mode for KiteOS's own surfaces: the shell and the
KiteOS apps (phase 2, owner 2026-12-02).

The choice is two keys of ~/.config/kite/shell.ini, section [kite-shell],
written by the engine (Settings > Appearance, the quick-settings tile)
through `kite-shell-config set kite-shell KEY VALUE`:

    theme_mode    light | dark | mixed
    theme_shell   light | dark      (dark for both dark and mixed; when it
                                     is missing it follows theme_mode)

What each mode darkens (mixed is Windows 11's "custom" mode, with the title
bars dark too):

                      light   dark    mixed
    shell             light   dark    dark    taskbar, Start, pop-ups, menus,
                                              notifications, OSD, Task view,
                                              system dialogs, polkit prompt
    app title bar     light   dark    dark    header bar, title-bar tabs,
                                              caption buttons
    app content       light   dark    light   pages, cards, menus, dialogs

How: the colours are named once (/usr/share/kite/ui/kite-palette.css) and
style sheets are put on the screen or taken off as the mode changes, above
every other KiteOS style sheet (and above the account's gtk.css, which
imports gtk-apps.css at GTK's user priority):

    kite-dark.css          the theme's colour names and KiteOS's own pointed
                           at the dark palette (+ the few rules a name
                           cannot reach); GTK's dark theme variant is asked
                           for too (gtk-application-prefer-dark-theme), so
                           the theme's own widgets (scroll bars, fields,
                           menus, file choosers) are dark as well
    kite-chrome-dark.css   mixed mode in an app: the title bar only
    shell-dark.css         the shell's own surfaces (with kite-dark.css)
    (accent)               @kite_dark_accent / @kite_dark_on_accent: the
                           wallpaper's accent lightened until it reads on the
                           dark base (dark_accent()), black or white on it

A change of the keys is seen through one Gio file monitor on shell.ini per
process (the shell passes its own shellconf.watch, so it has one in all);
the accent is looked at again when the GTK theme changes (kite-accent
writes a new copy of the theme for a new wallpaper). Nothing polls.

The colour sums at the top need no GTK and are tested on their own
(tests/shell/test_theme_modes.py).
"""
import os
import re

MODES = ("light", "dark", "mixed")
SECTION = "kite-shell"
UI_SHARE = os.environ.get("KITE_UI_SHARE", "/usr/share/kite/ui")
SHELL_SHARE = os.environ.get("KITE_SHELL_SHARE", "/usr/share/kite/shell")
PALETTE = "kite-palette.css"
DARK = "kite-dark.css"
CHROME = "kite-chrome-dark.css"
SHELL_DARK = "shell-dark.css"
# Above GTK's user priority (the account's gtk.css imports gtk-apps.css
# there), in this order: the shell's names over kite-dark.css's, the accent
# over everything.
PRIORITY = {DARK: 1, CHROME: 1, SHELL_DARK: 2, "accent": 3}

DARK_PAGE = (0x20, 0x20, 0x20)
DARK_CARD = (0x2b, 0x2b, 0x2b)
DARK_RAISED2 = (0x32, 0x32, 0x32)
# The accent must read as text on every dark surface it sits on (links, the
# chosen side-bar row's icon, a focus ring): 4.5:1 is the floor, a little
# more keeps it clear of the edge after rounding.
ACCENT_TEXT_CONTRAST = 4.8
FLUENT_DARK_ACCENT = "#3281ea"          # Fluent's own blue in gtk-dark.css: not ours


# ------------------------------------------------------------- the keys --
def parse_ini(text, section=SECTION):
    """The keys of SECTION in an ini text (kite-shell-config's format)."""
    out, current = {}, None
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith(";"):
            continue
        if line.startswith("[") and line.endswith("]"):
            current = line[1:-1].strip()
        elif current == section and "=" in line:
            key, value = line.split("=", 1)
            out[key.strip()] = value.strip()
    return out


def config_path():
    home = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(home, "kite", "shell.ini")


def read_values(path=None):
    try:
        with open(path or config_path(), encoding="utf-8") as f:
            return parse_ini(f.read())
    except (OSError, UnicodeDecodeError):
        return {}


def modes(values):
    """(theme_mode, theme_shell) from the [kite-shell] keys: unknown or
    missing values are light; theme_shell follows the mode when it is not
    set (dark for dark and mixed)."""
    mode = str(values.get("theme_mode") or "").strip().lower()
    if mode not in MODES:
        mode = "light"
    shell = str(values.get("theme_shell") or "").strip().lower()
    if shell not in ("light", "dark"):
        shell = "light" if mode == "light" else "dark"
    return mode, shell


def layers(scope, mode, shell):
    """What a process puts on the screen for a mode: (prefer_dark, [files]).
    SCOPE is "shell" (the shell process) or "app" (a KiteOS app)."""
    if scope == "shell":
        return (True, [DARK, SHELL_DARK]) if shell == "dark" else (False, [])
    if mode == "dark":
        return True, [DARK]
    if mode == "mixed":
        return False, [CHROME]
    return False, []


# ---------------------------------------------------------- colour sums --
def parse_colour(text):
    """'#rrggbb', '#rgb', 'rgb(r, g, b)', 'rgba(r, g, b, a)' or 'white'/'black'
    -> (r, g, b) in 0..255, or None."""
    t = (text or "").strip().lower().rstrip(";")
    if t in ("white", "#fff"):
        return (255, 255, 255)
    if t in ("black", "#000"):
        return (0, 0, 0)
    m = re.fullmatch(r"#([0-9a-f]{6})", t)
    if m:
        v = m.group(1)
        return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))
    m = re.fullmatch(r"#([0-9a-f]{3})", t)
    if m:
        return tuple(int(c * 2, 16) for c in m.group(1))
    m = re.fullmatch(r"rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*(?:,\s*[\d.]+\s*)?\)", t)
    if m:
        return tuple(max(0, min(255, int(round(float(v))))) for v in m.groups())
    return None


def hexc(rgb):
    return "#%02x%02x%02x" % tuple(int(round(c)) for c in rgb)


def mix(a, b, t):
    """A moved T (0..1) of the way to B."""
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def over(fg, alpha, bg):
    """FG at ALPHA over BG (what a see-through fill looks like)."""
    return mix(bg, fg, alpha)


def luminance(rgb):
    def lin(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def dark_accent(light, dark=None, floor=ACCENT_TEXT_CONTRAST):
    """The accent on a dark base, as Windows 11 lightens its accent in dark
    mode: the theme's own dark accent when the engine gave one (DARK, not
    Fluent's stock blue), else LIGHT (the wallpaper's accent, which
    kite-accent darkened until white reads on it); then lightened towards
    white, in small steps, until it reads as text on the darkest and the
    lightest dark surface (page, card, raised 2) at FLOOR:1."""
    base = parse_colour(dark) if dark else None
    if base is not None and hexc(base) == FLUENT_DARK_ACCENT:
        base = None
    if base is None:
        base = parse_colour(light) if isinstance(light, str) else light
    if base is None:
        base = (0x00, 0x78, 0xd4)
    rgb = tuple(float(c) for c in base)
    white = (255.0, 255.0, 255.0)
    for step in range(0, 101):
        t = step / 100.0
        c = mix(rgb, white, t)
        if min(contrast(c, s) for s in (DARK_PAGE, DARK_CARD, DARK_RAISED2)) >= floor:
            return hexc(c)
    return "#ffffff"


def on_colour(bg):
    """Black or white, whichever reads better on BG (Windows 11 puts black
    on its light dark-mode accents)."""
    rgb = parse_colour(bg) if isinstance(bg, str) else bg
    return "#000000" if contrast(rgb, (0, 0, 0)) >= contrast(rgb, (255, 255, 255)) else "#ffffff"


def accent_css(accent):
    """The style sheet that puts the dark accent above the palette."""
    return ("/* kitetheme.py: the wallpaper's accent on a dark base */\n"
            "@define-color kite_dark_accent %s;\n"
            "@define-color kite_dark_on_accent %s;\n" % (accent, on_colour(accent)))


# ------------------------------------------------- the theme's accents --
_ACCENT_RE = re.compile(r"@define-color\s+theme_selected_bg_color\s+([^;]+);")
# kite-accent's copies name both accents (the engine's thememode.dark_accent
# made the dark one): used before anything worked out here, so the shell,
# the apps and the theme's own widgets show the same dark accent.
_NAMED_RE = re.compile(r"@define-color\s+(kite_accent_light|kite_accent_dark)\s+([^;]+);")


def theme_dirs():
    data = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    dirs = [os.path.join(data, "themes"), os.path.expanduser("~/.themes")]
    for d in (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":"):
        if d:
            dirs.append(os.path.join(d, "themes"))
    return dirs


def accent_in(path):
    """theme_selected_bg_color as a theme's CSS file defines it (the last
    definition wins, as in GTK), or None."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            found = _ACCENT_RE.findall(f.read())
    except OSError:
        return None
    for value in reversed(found):
        rgb = parse_colour(value)
        if rgb is not None:
            return hexc(rgb)
    return None


def named_accents(path):
    """{"kite_accent_light": "#..", "kite_accent_dark": "#.."} as a
    kite-accent copy defines them (empty for any other theme)."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            found = _NAMED_RE.findall(f.read())
    except OSError:
        return {}
    out = {}
    for key, value in found:
        rgb = parse_colour(value)
        if rgb is not None:
            out[key] = hexc(rgb)
    return out


def theme_accents(name, dirs=None):
    """(light accent, dark accent) of the GTK theme NAME: kite-accent's two
    named accents when the theme is one of its copies (light or dark copy
    alike), else the accent of its gtk.css and gtk-dark.css; either None
    when not found."""
    for d in dirs or theme_dirs():
        folder = os.path.join(d, name or "", "gtk-3.0")
        if os.path.isfile(os.path.join(folder, "gtk.css")):
            named = named_accents(os.path.join(folder, "gtk.css"))
            if named.get("kite_accent_light"):
                return named["kite_accent_light"], named.get("kite_accent_dark")
            return accent_in(os.path.join(folder, "gtk.css")), accent_in(os.path.join(folder, "gtk-dark.css"))
    return None, None


# ------------------------------------------------------------- GTK side --
class Follower:
    """Keeps one process's style sheets in step with the mode. SCOPE "shell"
    or "app"; WATCH(callback(keys)) is the shell's shellconf.watch, else
    a Gio file monitor of our own is made."""

    def __init__(self, scope, screen, watch=None, getter=None):
        from gi.repository import Gtk
        self.scope = scope
        self.screen = screen
        self.getter = getter
        self.providers = {}         # file name -> provider (loaded once, added/removed)
        self.on = []                # file names on the screen now
        self.accent_provider = None
        self.accent = None
        self.light = None           # the theme's own (light-mode) accent: the wallpaper's
        self.state = None
        self.monitor = None
        self.callbacks = []
        self._settings = Gtk.Settings.get_default()
        self._load(PALETTE, UI_SHARE, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION, add=True)
        if watch is not None:
            watch(self._keys_changed)
        else:
            self._watch_file()
        if self._settings is not None:
            self._settings.connect("notify::gtk-theme-name", lambda *_: self._theme_changed())
        self.apply()

    # -- reading
    def values(self):
        if self.getter is not None:
            try:
                return self.getter()
            except Exception:
                pass
        return read_values()

    def _watch_file(self):
        from gi.repository import Gio, GLib
        try:
            path = config_path()
            os.makedirs(os.path.dirname(path), exist_ok=True)
            self.monitor = Gio.File.new_for_path(path).monitor_file(Gio.FileMonitorFlags.NONE, None)
            self.monitor.set_rate_limit(200)
            self.monitor.connect("changed", self._file_changed)
        except (OSError, GLib.Error) as e:
            print("kitetheme: %s" % e, flush=True)

    def _file_changed(self, _monitor, _file, _other, event):
        from gi.repository import Gio
        if event in (Gio.FileMonitorEvent.CHANGES_DONE_HINT, Gio.FileMonitorEvent.CREATED,
                     Gio.FileMonitorEvent.DELETED, Gio.FileMonitorEvent.MOVED_IN,
                     Gio.FileMonitorEvent.RENAMED):
            self.apply()

    def _keys_changed(self, keys):
        if not keys or keys & {"theme_mode", "theme_shell"}:
            self.apply()

    # -- style sheets
    def _load(self, name, folder, priority, add=False):
        from gi.repository import GLib, Gtk
        provider = self.providers.get(name)
        if provider is None:
            path = os.path.join(folder, name)
            if not os.path.isfile(path):
                return None
            provider = Gtk.CssProvider()
            try:
                provider.load_from_path(path)
            except GLib.Error as e:
                print("kitetheme: %s: %s" % (name, e.message), flush=True)
                return None
            self.providers[name] = (provider, priority)
        else:
            provider = provider[0]
        if add:
            Gtk.StyleContext.add_provider_for_screen(self.screen, provider, priority)
        return provider

    def _theme_changed(self):
        # a new wallpaper accent (kite-accent's next theme copy); in light
        # mode nothing needs it until the mode changes
        if self.on:
            self.refresh_accent()
        else:
            self.accent = None

    def refresh_accent(self):
        """The dark accent from the GTK theme in use (kite-accent's copy for
        the wallpaper), above the palette."""
        from gi.repository import GLib, Gtk
        name = self._settings.get_property("gtk-theme-name") if self._settings is not None else None
        light, dark = theme_accents(name)
        self.light = light
        accent = dark_accent(light or "#0078d4", dark)
        if accent == self.accent and self.accent_provider is not None:
            return
        self.accent = accent
        if self.accent_provider is None:
            self.accent_provider = Gtk.CssProvider()
            Gtk.StyleContext.add_provider_for_screen(self.screen, self.accent_provider,
                                                     Gtk.STYLE_PROVIDER_PRIORITY_USER + PRIORITY["accent"])
        try:
            self.accent_provider.load_from_data(accent_css(accent).encode())
        except GLib.Error as e:
            print("kitetheme: accent: %s" % e.message, flush=True)

    def apply(self):
        from gi.repository import Gtk
        mode, shell = modes(self.values())
        state = (mode, shell)
        if state == self.state:
            return
        self.state = state
        prefer_dark, wanted = layers(self.scope, mode, shell)
        if wanted:
            self.refresh_accent()
        for name in list(self.on):
            if name not in wanted:
                Gtk.StyleContext.remove_provider_for_screen(self.screen, self.providers[name][0])
                self.on.remove(name)
        for name in wanted:
            if name in self.on:
                continue
            folder = SHELL_SHARE if name == SHELL_DARK else UI_SHARE
            if self._load(name, folder, Gtk.STYLE_PROVIDER_PRIORITY_USER + PRIORITY[name], add=True) is not None:
                self.on.append(name)
        if self._settings is not None:
            if bool(self._settings.get_property("gtk-application-prefer-dark-theme")) != prefer_dark:
                self._settings.set_property("gtk-application-prefer-dark-theme", prefer_dark)
        for callback in list(self.callbacks):
            try:
                callback(mode, shell)
            except Exception as e:                    # one part must not stop the others
                print("kitetheme: %s" % e, flush=True)

    def dark_content(self):
        """True when this process's content is dark now (apps: dark mode;
        the shell: theme_shell dark). For code that draws its own colours."""
        mode, shell = self.state or ("light", "light")
        return shell == "dark" if self.scope == "shell" else mode == "dark"


_follower = None


def follow(scope, screen=None, watch=None, getter=None):
    """Start following the mode in this process (once; later calls return
    the same Follower). None when there is no screen."""
    global _follower
    if _follower is not None:
        return _follower
    from gi.repository import Gdk
    screen = screen or Gdk.Screen.get_default()
    if screen is None:
        return None
    _follower = Follower(scope, screen, watch=watch, getter=getter)
    return _follower


def follower():
    return _follower


def is_dark():
    """This process's content is dark now (False before follow())."""
    return _follower.dark_content() if _follower is not None else False


def connect(callback):
    """CALLBACK(mode, shell) after every change of mode (and not before)."""
    if _follower is not None and callback not in _follower.callbacks:
        _follower.callbacks.append(callback)
