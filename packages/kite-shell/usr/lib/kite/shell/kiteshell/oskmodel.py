"""The on-screen keyboard's logic, without GTK or Wayland (part of kite-shell;
drawn by oskview.py, wired to the compositor by oskwl.py, started by osk.py).

Four small pieces, each tested on its own (tests/shell/test_osk_model.py):

    layout(page)         the keys (the Hide button is not one: it is in the taskbar) of a page as rows of Key (QWERTY letters,
                         numbers and symbols, a second symbols page)
    Shift                off -> once (one capital) -> off; a second tap inside
                         DOUBLE_TAP_S makes Caps Lock; a tap turns it off
    Visibility           whether the keyboard should be on screen, from the
                         input method's activate/deactivate and the Hide key
    page_for(purpose)    the page a field starts on (a number field opens the
                         numbers)

Nothing here reads a clock, a file or the display: times are passed in.
"""

# ---------------------------------------------------------------- keys --
CHAR, SPACE, SHIFT, BACKSPACE, ENTER, PAGE, HIDE = ("char", "space", "shift", "backspace", "enter",
                                                    "page", "hide")
LETTERS, NUMBERS, SYMBOLS = "letters", "numbers", "symbols"
PAGES = (LETTERS, NUMBERS, SYMBOLS)

DOUBLE_TAP_S = 0.40          # Shift tapped twice inside this: Caps Lock
REPEAT_DELAY_MS = 420        # a held Backspace: first repeat after this ...
REPEAT_MS = 55               # ... then every this many


class Key:
    """One key. KIND is one of the constants above; TEXT is what a CHAR key
    types (its lower-case form; shifted() gives the capital); LABEL what it
    shows when that is not the text (the page keys: "123", "ABC", "#+=");
    WIDTH is in key units (a letter is 1)."""

    __slots__ = ("kind", "text", "label", "width", "page")

    def __init__(self, kind, text="", label="", width=1.0, page=None):
        self.kind, self.text, self.label, self.width, self.page = kind, text, label, width, page

    def shown(self, shift_on=False):
        """The text on the key cap."""
        if self.kind == CHAR:
            return self.shifted() if shift_on else self.text
        return self.label or self.text

    def shifted(self):
        return self.text.upper() if self.text.isalpha() else self.text

    def types(self, shift_on=False):
        """What a CHAR or SPACE key sends: the text, or None for the others."""
        if self.kind == CHAR:
            return self.shifted() if shift_on else self.text
        if self.kind == SPACE:
            return " "
        return None

    def __repr__(self):
        return "Key(%s %r %.1f)" % (self.kind, self.shown(), self.width)


def _chars(text, width=1.0):
    return [Key(CHAR, c, width=width) for c in text]


def _bottom(first_label, first_page):
    """The bottom row every page shares: the page key, comma, space, full
    stop, Enter. Ten units wide and symmetric: the keys left of the space
    bar (page key + comma) are as wide as those right of it (full stop +
    Enter), so the space bar is exactly in the middle. Enter is as wide as
    Backspace. Hide keyboard is not a key: its button is at the
    left end of the taskbar (hide_button_visible())."""
    return [Key(PAGE, label=first_label, width=1.5, page=first_page),
            Key(CHAR, ",", width=1.0),
            Key(SPACE, label="", width=5.0),
            Key(CHAR, ".", width=1.0),
            Key(ENTER, width=1.5)]


def layout(page):
    """The rows of PAGE: a list of rows, each a list of Key. Every row is
    ten units wide (the second letter row has half a unit of padding each
    side, which the view adds: row_padding())."""
    if page == NUMBERS:
        return [
            _chars("1234567890"),
            _chars("-/:;()$&@\""),
            [Key(PAGE, label="#+=", width=1.5, page=SYMBOLS)] + _chars(".,?!'", 1.4) + [Key(BACKSPACE, width=1.5)],
            _bottom("ABC", LETTERS),
        ]
    if page == SYMBOLS:
        return [
            _chars("[]{}#%^*+="),
            _chars("_\\|~<>€£¥•"),
            [Key(PAGE, label="123", width=1.5, page=NUMBERS)] + _chars(".,?!'", 1.4) + [Key(BACKSPACE, width=1.5)],
            _bottom("ABC", LETTERS),
        ]
    return [
        _chars("qwertyuiop"),
        _chars("asdfghjkl"),
        [Key(SHIFT, width=1.5)] + _chars("zxcvbnm", 1.0) + [Key(BACKSPACE, width=1.5)],
        _bottom("123", NUMBERS),
    ]


def row_units(row):
    return sum(k.width for k in row)


def row_padding(row):
    """Units of empty space at each side of ROW, so that a short row (the
    nine home-row letters) sits in the middle of a ten-unit keyboard."""
    return max(0.0, (10.0 - row_units(row)) / 2.0)


def row_rects(row, width, gap):
    """[(x, w)] for each key of ROW in a keyboard WIDTH px wide with GAP px
    between keys: the ten units share the width left after the gaps of a
    full row, so rows line up."""
    unit = (width - 9 * gap) / 10.0           # a ten-key row has nine gaps
    x = row_padding(row) * (unit + gap)
    out = []
    for key in row:
        w = key.width * unit + (key.width - 1) * gap
        out.append((x, w))
        x += w + gap
    return out


def key_at(rows_rects, x, y):
    """The (row, column) of the key under (x, y), or None. ROWS_RECTS is
    [(y, h, [(x, w)])]. A point in a gap belongs to the nearest key (a
    finger between two keys never hits nothing, as on a phone), but a point
    outside the keyboard's rows, above the first or below the last by more
    than half a row, hits nothing."""
    if not rows_rects:
        return None
    best_row, best_rd = None, None
    for r, (ry, rh, _cells) in enumerate(rows_rects):
        d = 0 if ry <= y < ry + rh else min(abs(y - ry), abs(y - (ry + rh)))
        if best_rd is None or d < best_rd:
            best_row, best_rd = r, d
    ry, rh, cells = rows_rects[best_row]
    if best_rd > rh / 2:
        return None
    best, best_d = None, None
    for c, (cx, cw) in enumerate(cells):
        d = 0 if cx <= x < cx + cw else min(abs(x - cx), abs(x - (cx + cw)))
        if best_d is None or d < best_d:
            best, best_d = c, d
    return (best_row, best) if best is not None else None


# ---------------------------------------------------------------- shift --
OFF, ONCE, CAPS = "off", "once", "caps"


class Shift:
    """Shift as on a phone. One tap: the next letter is a capital, then it
    is off again. A second tap within DOUBLE_TAP_S: Caps Lock. A tap while
    it is on (once or caps): off."""

    def __init__(self):
        self.state = OFF
        self.last_tap = None

    @property
    def on(self):
        return self.state != OFF

    def tap(self, now):
        double = self.last_tap is not None and 0 <= now - self.last_tap <= DOUBLE_TAP_S
        if self.state == OFF:
            self.state = ONCE
        elif self.state == ONCE and double:
            self.state = CAPS
        else:
            self.state = OFF
        self.last_tap = now
        return self.state

    def typed(self):
        """A letter was typed: a single capital is used up."""
        if self.state == ONCE:
            self.state = OFF
            return True
        return False

    def reset(self, state=OFF):
        self.state = state
        self.last_tap = None


# ----------------------------------------------------------- visibility --
class Visibility:
    """When the keyboard is on screen: while a text field is active (the
    input method got `activate`) and the Hide key has not been pressed for
    it. Hide stays in force until the focus leaves the field (deactivate)
    and a field is entered again, which is the Android and iOS behaviour
    (the keyboard comes back when you tap into a field after leaving it).

    Each method returns whether the keyboard should be shown after it."""

    def __init__(self):
        self.active = False
        self.dismissed = False

    @property
    def shown(self):
        return self.active and not self.dismissed

    def activate(self):
        self.active = True
        self.dismissed = False
        return self.shown

    def deactivate(self):
        self.active = False
        self.dismissed = False
        return self.shown

    def hide_key(self):
        self.dismissed = True
        return self.shown


# input-method-v1's content purpose (text-input-v1/v3 content_purpose)
PURPOSE_DIGITS, PURPOSE_NUMBER, PURPOSE_PHONE = 2, 3, 4


def page_for(purpose):
    """The page a field starts on: numbers for a digits, number or phone
    field, letters for anything else (including a password)."""
    return NUMBERS if purpose in (PURPOSE_DIGITS, PURPOSE_NUMBER, PURPOSE_PHONE) else LETTERS


# ------------------------------------------------------------- sizes --
MAX_SHARE = 0.40             # the keyboard never takes more than this of the screen's height, as on phones
MIN_KEY, MAX_KEY = 40, 60    # px: a touch target at least, and no more on a screen of unknown size
MAX_BOARD_W = 1180
KEY_ASPECT = 1.4             # a key is never taller than this times its width (narrow portrait screens)
FALLBACK_DIV = 18            # size unknown: a key is this fraction of the screen's height (was 13)
PHONE_KEY_MM, TABLET_KEY_MM = 7.5, 9.0   # key height on a phone-sized screen, on a tablet or bigger
PHONE_DIAG_MM, TABLET_DIAG_MM = 190.0, 300.0   # screen diagonal (mm) up to which a screen counts as a phone / from which a tablet
POPUP_BELOW_MM = 8.0         # a key narrower than this gets the pop-up preview (phones); wider ones do not
POPUP_FONT_RATIO = 2.2       # size unknown: pop-up when a key is narrower than this many font heights
FONT_SHARE = 0.42            # the key font's size as a share of the key height
STROKE_SHARE = 0.085         # a line's width, as a share of the font size (the font's own stems), for the key icons


def side_margin(gap):
    """px between the board's edge and the first and last key, each side."""
    return max(4, gap)


def stroke_width(key_h):
    """Line width of the Shift, Backspace, Enter and Hide icons: as thin as
    the key font's strokes (both follow the key height)."""
    return max(1.2, key_h * FONT_SHARE * STROKE_SHARE)


def physical(screen_w, screen_h, mm_w=0, mm_h=0):
    """(px per mm across, px per mm down) when the output reports a plausible
    size (between 40 and 600 dpi), else None."""
    try:
        if mm_w and mm_h and mm_w > 0 and mm_h > 0:
            px_x, px_y = screen_w / float(mm_w), screen_h / float(mm_h)
            if 40 / 25.4 <= px_x <= 600 / 25.4 and 40 / 25.4 <= px_y <= 600 / 25.4:
                return px_x, px_y
    except (TypeError, ZeroDivisionError):
        pass
    return None


def key_height_mm(mm_w, mm_h):
    """The key height (mm) wanted on a screen of MM_W x MM_H mm: 7.5 mm on a
    phone-sized screen (diagonal up to 190 mm, about 7.5 inches), 9 mm from a
    300 mm diagonal (about 12 inches), in between on a straight line."""
    diag = (mm_w * mm_w + mm_h * mm_h) ** 0.5
    if diag <= PHONE_DIAG_MM:
        return PHONE_KEY_MM
    if diag >= TABLET_DIAG_MM:
        return TABLET_KEY_MM
    t = (diag - PHONE_DIAG_MM) / (TABLET_DIAG_MM - PHONE_DIAG_MM)
    return PHONE_KEY_MM + t * (TABLET_KEY_MM - PHONE_KEY_MM)


def popup_wanted(key_w, key_h, px_per_mm_x=None):
    """Whether pressing a key shows the magnified preview: on phones, where
    the finger hides the key, not on a key big enough to read under a
    finger. By physical width when known (narrower than 8 mm), else by the
    key's pixel width against its font size (narrower than 2.2 font heights)."""
    if px_per_mm_x:
        return key_w / float(px_per_mm_x) < POPUP_BELOW_MM
    return key_w < POPUP_FONT_RATIO * FONT_SHARE * key_h


def board_size(screen_w, screen_h, mm_w=0, mm_h=0):
    """(key height, gap, board width, board height) in px for a screen of
    SCREEN_W x SCREEN_H px, landscape or portrait, MM_W x MM_H mm when the
    output reports its size (0 when it does not).

    Key height: by physical size when known (key_height_mm(): 7.5 mm on a
    phone-sized screen up to 9 mm on a tablet or bigger), else a
    eighteenth of the screen's height (40 to 60 px). Then it is held to: at
    most MAX_SHARE of the screen's height for the whole keyboard, at most
    KEY_ASPECT times a key's width (a narrow portrait screen does not get tall
    thin keys), and at least 40 px (a touch target; on a screen under about 480
    px high this floor wins over the share). The board is no wider than 1180 px
    (a wide screen gets a centred keyboard, not a stretched one)."""
    width = min(max(screen_w, 320), MAX_BOARD_W)
    ppmm = physical(screen_w, screen_h, mm_w, mm_h)
    if ppmm:
        key_h = int(round(key_height_mm(mm_w, mm_h) * ppmm[1]))
        key_h = min(key_h, 160)
    else:
        key_h = min(screen_h // FALLBACK_DIV, MAX_KEY)

    def height_for(k, g):
        # A gap, four rows with three gaps, then the bottom pad (no strip: Hide is in the taskbar)
        return g + 4 * k + 3 * g + (g + 3)

    while key_h > MIN_KEY and height_for(key_h, max(5, key_h // 8)) > MAX_SHARE * screen_h:
        key_h -= 1
    gap = max(5, key_h // 8)
    unit = (width - 2 * side_margin(gap) - 9 * gap) / 10.0
    key_h = max(MIN_KEY, min(key_h, int(unit * KEY_ASPECT)))
    gap = max(5, key_h // 8)
    return key_h, gap, width, height_for(key_h, gap)


# ------------------------------------------------- taskbar order (shell) --
# Wayfire puts bottom-anchored layer-shell surfaces that reserve space
# (exclusive zone > 0) in the order they REGISTERED, the first at the screen's
# edge, whatever their layer; a surface with zone 0 sits above them all; one
# with zone -1 ignores them and sits at the screen's edge. The taskbar
# registered first, so a keyboard that registered later would sit above it.
# Wanted, bottom up: keyboard, taskbar, windows. So the keyboard slides in
# with zone -1 (at the bottom edge, over the taskbar, reserving nothing) and,
# once it is fully up, says OPENING; the shell drops the taskbar's zone to 0;
# the keyboard takes its zone (windows and taskbar make room once); it says
# SHOWN and the taskbar takes its zone back, registering last, above the
# keyboard. Closing: the keyboard drops its zone to -1 as it begins to slide
# down; the taskbar returns to the edge underneath it. Nothing runs while idle.
OPENING, SHOWN, HIDDEN = "opening", "shown", "hidden"
SETTLE_MS = 60               # between the steps of opening, so the compositor sees each


def state_path(env):
    """Where kite-osk says OPENING/SHOWN/HIDDEN (env is os.environ): the user's runtime dir."""
    base = env.get("XDG_RUNTIME_DIR") or "/tmp"
    return base.rstrip("/") + "/kite/osk-state"


def parse_state(text):
    """OPENING, SHOWN or HIDDEN from the state file's text (anything else is HIDDEN)."""
    word = (text or "").strip()
    return word if word in (OPENING, SHOWN) else HIDDEN


def hide_button_visible(state):
    """Whether the taskbar shows its Hide-keyboard button: while the keyboard
    is opening or shown, not when it is hidden (or died)."""
    return state in (OPENING, SHOWN)


def taskbar_zone(state, zone):
    """The exclusive zone the taskbar should hold for a keyboard in STATE, ZONE
    being its own (its height, or 0 when it auto-hides): 0 while the keyboard
    is opening, so that the keyboard registers before it, else its own."""
    return 0 if state == OPENING else zone
