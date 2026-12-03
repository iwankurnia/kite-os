"""The on-screen keyboard's logic, without GTK or Wayland (part of kite-shell;
drawn by oskview.py, wired to the compositor by oskwl.py, started by osk.py).

Four small pieces, each tested on its own (tests/shell/test_osk_model.py):

    layout(page)         the keys of a page as rows of Key (QWERTY letters,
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
    stop, Hide keyboard, Enter. Ten units wide, like the rows above."""
    return [Key(PAGE, label=first_label, width=1.5, page=first_page),
            Key(CHAR, ",", width=1.0),
            Key(SPACE, label="", width=3.5),
            Key(CHAR, ".", width=1.0),
            Key(HIDE, width=1.0),
            Key(ENTER, width=2.0)]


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
def board_size(screen_w, screen_h):
    """(key height, gap, board width, board height) in px for a screen of
    SCREEN_W x SCREEN_H: keys about a thirteenth of the screen's height
    (a phone's proportion), at least 44 px and at most 76, and the board no
    wider than 1180 px (a wide screen gets a centred keyboard, not a
    stretched one)."""
    key_h = max(44, min(76, int(screen_h / 13)))
    gap = max(5, key_h // 8)
    width = min(max(screen_w, 320), 1180)
    pad = gap + 3
    height = 4 * key_h + 3 * gap + 2 * pad
    return key_h, gap, width, height
