"""The on-screen keyboard's logic (kiteshell/oskmodel.py): layouts, Shift and
Caps Lock, when the keyboard shows and hides, sizes. No display."""
import os
import sys

ROOT = os.path.join(os.path.dirname(__file__), "..", "..", "packages", "kite-shell")
sys.path.insert(0, os.path.join(ROOT, "usr", "lib", "kite", "shell"))
from kiteshell import oskmodel as M  # noqa: E402


def text_of(rows):
    return ["".join(k.text for k in row if k.kind == M.CHAR) for row in rows]


def test_letters_are_qwerty_with_the_special_keys():
    rows = M.layout(M.LETTERS)
    assert len(rows) == 4
    assert text_of(rows)[:3] == ["qwertyuiop", "asdfghjkl", "zxcvbnm"]
    assert rows[2][0].kind == M.SHIFT and rows[2][-1].kind == M.BACKSPACE
    kinds = [k.kind for k in rows[3]]
    assert kinds == [M.PAGE, M.CHAR, M.SPACE, M.CHAR, M.HIDE, M.ENTER]
    assert rows[3][0].page == M.NUMBERS


def test_every_row_is_ten_units_wide_or_centred():
    for page in M.PAGES:
        for row in M.layout(page):
            assert M.row_units(row) <= 10.0 + 1e-6, (page, row)
            assert abs(M.row_units(row) + 2 * M.row_padding(row) - 10.0) < 1e-6


def test_number_and_symbol_pages_lead_back_and_forth():
    numbers, symbols = M.layout(M.NUMBERS), M.layout(M.SYMBOLS)
    assert text_of(numbers)[0] == "1234567890"
    assert numbers[2][0].page == M.SYMBOLS and symbols[2][0].page == M.NUMBERS
    assert numbers[3][0].page == M.LETTERS and symbols[3][0].page == M.LETTERS
    for rows in (numbers, symbols):
        assert any(k.kind == M.BACKSPACE for k in rows[2])
        assert any(k.kind == M.ENTER for k in rows[3]) and any(k.kind == M.HIDE for k in rows[3])
        assert any(k.kind == M.SPACE for k in rows[3])


def test_a_key_types_its_text_capital_only_with_shift():
    q = M.layout(M.LETTERS)[0][0]
    assert q.types() == "q" and q.types(True) == "Q" and q.shown(True) == "Q"
    one = M.layout(M.NUMBERS)[0][0]
    assert one.types(True) == "1"                       # digits have no capital
    space = [k for k in M.layout(M.LETTERS)[3] if k.kind == M.SPACE][0]
    assert space.types() == " "
    assert M.layout(M.LETTERS)[2][0].types() is None    # Shift types nothing


def test_shift_once_then_off_after_a_letter():
    s = M.Shift()
    assert s.tap(10.0) == M.ONCE and s.on
    assert s.typed() is True and not s.on
    assert s.typed() is False


def test_double_tap_is_caps_lock_and_stays_until_tapped():
    s = M.Shift()
    s.tap(10.0)
    assert s.tap(10.2) == M.CAPS
    assert s.typed() is False and s.state == M.CAPS     # caps survives typing
    assert s.tap(20.0) == M.OFF


def test_two_slow_taps_do_not_make_caps():
    s = M.Shift()
    s.tap(10.0)
    assert s.tap(10.0 + M.DOUBLE_TAP_S + 0.5) == M.OFF   # on, then off
    assert s.tap(30.0) == M.ONCE


def test_visibility_shows_while_a_field_is_active():
    v = M.Visibility()
    assert v.shown is False
    assert v.activate() is True
    assert v.deactivate() is False


def test_hide_key_hides_until_the_next_field():
    v = M.Visibility()
    v.activate()
    assert v.hide_key() is False and v.shown is False
    v.deactivate()
    assert v.activate() is True                         # focus left, then a field: back


def test_page_for_purpose():
    assert M.page_for(M.PURPOSE_DIGITS) == M.NUMBERS
    assert M.page_for(M.PURPOSE_NUMBER) == M.NUMBERS
    assert M.page_for(M.PURPOSE_PHONE) == M.NUMBERS
    assert M.page_for(0) == M.LETTERS and M.page_for(8) == M.LETTERS and M.page_for(None) == M.LETTERS


def test_row_rects_fill_the_width():
    row = M.layout(M.LETTERS)[0]
    rects = M.row_rects(row, 1000, 8)
    assert abs(rects[0][0]) < 1e-6
    assert abs(rects[-1][0] + rects[-1][1] - 1000) < 1e-6
    home = M.row_rects(M.layout(M.LETTERS)[1], 1000, 8)
    assert home[0][0] > 0                                # centred, not flush


def test_key_at_finds_keys_and_forgives_gaps():
    row = M.layout(M.LETTERS)[0]
    cells = M.row_rects(row, 1000, 10)
    rows = [(0, 60, cells), (70, 60, cells)]
    assert M.key_at(rows, cells[3][0] + 5, 30) == (0, 3)
    gap_x = cells[3][0] + cells[3][1] + 2                # in the gap after key 3
    assert M.key_at(rows, gap_x, 30)[0] == 0
    assert M.key_at(rows, 100, 65)[0] in (0, 1)          # vertical gap: nearest row
    assert M.key_at(rows, 100, 300) is None              # far below: nothing
    assert M.key_at([], 1, 1) is None


def test_board_size_scales_and_is_capped():
    key_h, gap, width, height = M.board_size(1366, 768)
    assert 44 <= key_h <= 76 and width == 1180 and height > 4 * key_h
    assert M.board_size(800, 480)[2] == 800
    assert M.board_size(3840, 2160)[0] == 76 and M.board_size(3840, 2160)[2] == 1180
    assert M.board_size(1000, 300)[0] == 44
