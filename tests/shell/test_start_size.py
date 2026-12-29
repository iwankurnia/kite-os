"""Start's edges can be dragged (owner, 29 December 2026): its size, and what stands in it at each width:
the pinned cards grow until one more fits, Recent and All Apps go from one column to several. No screen."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SHELL = os.path.join(HERE, "..", "..", "packages", "kite-shell", "usr", "lib", "kite", "shell")
sys.path.insert(0, os.path.abspath(SHELL))

from kiteshell import start, startdata as data  # noqa: E402

AROUND = 42             # startapps.AROUND, which needs GTK
ROOMS = range(start.LEAST[0] - AROUND, 3000)


# ------------------------------------------------------------- the size --
def test_as_it_comes_nothing_has_changed():
    assert data.cards_in(start.WIDTH - AROUND) == (data.COLUMNS, 98, 42)
    assert data.lines_in(start.WIDTH - AROUND)[0] == 2


def test_an_edge_follows_the_pointer():
    size, most = (580, 600), (1350, 712)
    assert start.dragged_size(size, "e", 40, 99, "left", most) == (620, 600)
    assert start.dragged_size(size, "e", 40, 0, "center", most) == (660, 600)      # both sides go
    assert start.dragged_size(size, "w", -40, 0, "center", most) == (660, 600)
    assert start.dragged_size(size, "n", 50, -30, "center", most) == (580, 630)    # the height only
    assert start.dragged_size(size, "ne", 10, -30, "center", most) == (600, 630)
    assert start.dragged_size(size, "nw", 10, 30, "center", most) == (560, 570)
    for width in (580, 581):                    # the held edge moves as far as the pointer
        for dx in (7, 40, -33):
            new = start.dragged_size((width, 600), "e", dx, 0, "center", most)[0]
            assert start.drawer_x("center", 1366, new) + new - (start.drawer_x("center", 1366, width) + width) == dx


def test_no_larger_than_the_room_and_no_smaller_than_it_reads():
    most = (1350, 712)
    assert start.dragged_size((580, 600), "ne", 5000, -5000, "center", most) == most
    assert start.dragged_size((580, 600), "ne", -5000, 5000, "center", most) == start.LEAST
    assert start.dragged_size((580, 300), "n", 0, 5000, "center", (1350, 300)) == (580, 300)      # a very low screen
    assert start.drawer_width(1366) == start.WIDTH and start.drawer_width(1366, 4000) == 1366 - 2 * start.GAP
    assert start.drawer_width(500) == 500 - 2 * start.GAP


def test_the_size_is_kept(tmp_path):
    path = str(tmp_path / "start.json")
    cfg = {"order": ["a.desktop"], "folders": {}, "known": [], "recent": [], "pinned": [], "pins_made": True, "size": [720, 640]}
    start.save_config(cfg, path)
    assert start.load_config(path)["size"] == [720, 640]
    app = {"id": "a.desktop", "name": "A", "categories": [], "exec": "a", "keywords": [], "generic": ""}
    kept = data.sync_config(start.load_config(path), [app])
    assert kept["size"] == [720, 640] and data.pin(kept, "a.desktop")["size"] == [720, 640]
    for bad in ("720", [720], [720, "640"], [720, None], [0, 600], [-5, 600], [True, 600], {"w": 1}):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(dict(cfg, size=bad), f)
        assert "size" not in start.load_config(path)


# ------------------------------------------------------- the pinned cards --
def test_the_cards_grow_until_one_more_has_room():
    before = None
    for room in ROOMS:
        count, card, icon = data.cards_in(room)
        assert card >= data.CARD_LEAST and count * card + (count - 1) * data.CARD_GAP <= room
        assert (count + 1) * data.CARD_LEAST + count * data.CARD_GAP > room        # no room for one more
        assert 42 <= icon <= card - 40 and icon % 2 == 0
        if before is not None:
            assert count == before[0] and card >= before[1] and icon >= before[2] \
                or count == before[0] + 1 and card < before[1] and icon <= before[2]
        before = (count, card, icon)
    assert data.cards_in(start.LEAST[0] - AROUND)[0] == 3


# -------------------------------------------------- Recent and All Apps --
def test_one_column_when_narrow_and_more_when_wide():
    counts = [data.lines_in(room)[0] for room in ROOMS]
    assert counts[0] == 1 and counts == sorted(counts) and set(range(1, 6)) <= set(counts)
    for room in ROOMS:
        count, wide = data.lines_in(room)
        assert wide >= (data.LINE_LEAST if count > 2 else data.PAIR_LEAST if count == 2 else 300)
        assert count * wide + (count - 1) * data.LINE_GAP <= room


def groups(*sizes):
    return [(chr(65 + n), [("app", "%d.%d" % (n, k), "x") for k in range(size)]) for n, size in enumerate(sizes)]


def high(side):
    return sum(data.HEAD_H if line[0] == "letter" else data.ROW_H for line in side)


def test_every_app_once_and_in_order_in_any_number_of_columns():
    for some in (groups(), groups(1), groups(2, 1, 5, 2, 1, 1, 4, 3), groups(1, 60, 1), groups(*[3] * 26), groups(40)):
        every = [row for _x, rows in some for row in rows]
        for across in range(1, 8):
            sides = data.columns(some, across)
            assert len(sides) == across
            assert [line for side in sides for line in side if line[0] != "letter"] == every
            assert all(side[0][0] == "letter" and side[-1][0] != "letter" for side in sides if side)


def test_the_columns_are_about_as_high():
    for some in (groups(*[3] * 26), groups(1, 60, 1), groups(2, 1, 5, 2, 1, 1, 4, 3, 2, 6, 1, 3)):
        for across in (2, 3, 4):
            sides = [high(side) for side in data.columns(some, across)]
            # a letter is taken apart only where that saves SPLIT_FROM rows
            assert max(sides) <= sum(sides) / across + data.SPLIT_FROM * data.ROW_H


def test_recent_has_two_lines_and_four_apps_at_least():
    cfg = {"recent": list("abcdefghij")}
    have = set("abcdefghij")
    assert [len(data.recent(cfg, have, n)) for n in (1, 2, 3, 4, 5, 6)] == [4, 4, 6, 8, 10, 10]


def test_a_phones_apps():
    assert data.shares(list("abcde")) == [["a", "b", "c"], ["d", "e"]]
    assert data.shares(list("abcde"), 3) == [["a", "b"], ["c", "d"], ["e"]]
    assert data.shares([], 3) == [[], [], []] and data.shares(["a"], 1) == [["a"]]


def test_a_folder_in_a_narrow_start():
    assert data.folder_shape(9, most_columns=2) == (2, 4, 2)
    for count in range(1, 40):
        for most in (1, 2, 3, 4):
            columns, rows, pages = data.folder_shape(count, 3, most)
            assert columns <= max(2, most) and columns * rows * pages >= count
