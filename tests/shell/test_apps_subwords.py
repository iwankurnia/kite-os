"""Subtitles that are words: kiteapps/subwords.py (letters, .ass) and lines that are on together (no GTK, no GStreamer)."""
import os
import random
import sys

import pytest

SHELL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "packages", "kite-shell")
sys.path.insert(0, os.path.join(SHELL, "usr", "lib", "kite", "apps"))

from kiteapps import picsub, subwords  # noqa: E402

S = picsub.SECOND
HEAD = """[Script Info]
PlayResY: 720

[V4+ Styles]
Format: Name, Fontname, Fontsize, Alignment
Style: Default,Arial,20,2
Style: Note,Arial,20,8
Style: Sign,Arial,20,5

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def line(text, start=2, end=5, style="Default"):
    return "Dialogue: 0,0:00:%05.2f,0:00:%05.2f,%s,,0,0,0,,%s\n" % (start, end, style, text)


def on(steps, seconds):
    known = picsub.Timeline()
    known.add(steps)
    step, _after, change = known.at(int(seconds * S))
    return (step.picture.low, step.picture.high) if step else None, change


# --------------------------------------------------------------- styles --
@pytest.mark.parametrize("text, style, low, high", [
    (r"{\p1}m 0 0 l 100 0 100 100 0 100{\p0}", "Default", (), ()),
    (r"{\an5\p4}m 0 0 l 100 0", "Default", (), ()),
    (r"{\p1}m 0 0 l 1 1{\p0}said", "Default", ("said",), ()),
    (r"{\pbo5\fs20}said", "Default", ("said",), ()),                       # (not a drawing)
    (r"{\i1}one{\i0}\Ntwo\hthree {a remark}", "Default", ("one\ntwo three",), ()),
    (r"SHOP", "Sign", (), ("SHOP",)), (r"above", "Note", (), ("above",)), (r"{\an2}below", "Note", ("below",), ()),
    (r"{\an8}above", "Default", (), ("above",)), (r"{\pos(640,100)}SHOP", "Default", (), ("SHOP",)),
    (r"{\move(640,300,10,20)}CAR", "Default", (), ("CAR",)), (r"{\pos(640,650)}said a little higher", "Default", ("said a little higher",), ()),
    (r"a < b & c", "Default", ("a &lt; b &amp; c",), ()), (r"{\an8}", "Default", (), ()),
])
def test_what_is_said_and_what_is_written(text, style, low, high):
    steps = subwords.Styled().file(HEAD + line(text, style=style))
    assert (on(steps, 3)[0] or ((), ())) == (low, high)
    inside = subwords.Styled(HEAD).feed(("7,0,%s,,0,0,0,,%s" % (style, text)).encode(), 2 * S, 3 * S)      # as Matroska has it
    assert (on(inside, 3)[0] or ((), ())) == (low, high)


def test_a_sign_does_not_take_the_words_away():
    steps = subwords.Styled().file(HEAD + line("a long sentence", 2, 9) + line(r"{\pos(9,9)}SHOP", 3, 5) + line(r"{\p1}m 0 0 l 9 9", 3, 9) +
                                   line(r"{\pos(9,9)\bord5}SHOP", 3, 5))      # its shadow, a line of its own
    assert on(steps, 4) == ((("a long sentence",), ("SHOP",)), 5 * S)
    assert on(steps, 6) == ((("a long sentence",), ()), 9 * S)


def test_lines_that_are_on_together():
    words = subwords.Lines()
    steps = [s for text, start, long in ((b"long", 5, 4), (b"inside", 6, 1), (b"with it", 6, 2)) for s in words.feed(text, start * S, long * S)]
    known = picsub.Timeline()
    known.add(steps + steps)                            # told again after a jump
    said = [known.at(int(t * S)) for t in (5, 6.5, 7.5, 8.5, 9.5)]
    assert [s[0] and s[0].picture.text for s in said] == ["long", "long\ninside\nwith it", "long\nwith it", "long", None]
    assert [s[2] for s in said] == [6 * S, 7 * S, 8 * S, 9 * S, None]
    known.forget(int(8.5 * S))
    assert known.at(int(8.5 * S))[0].picture.text == "long"
    known.forget(20 * S)
    assert len(known.steps) == 1


def test_too_many_lines_are_a_few():
    steps = [picsub.Step(S + n, picsub.Words("line %d" % n, n % 2), 9 * S) for n in range(5000)]
    known = picsub.Timeline(9999)
    known.add(steps)
    words = known.at(5 * S)[0].picture
    low, high = words.low, words.high
    assert low[-1] == "line 4998" and len(low) == picsub.LOW and len(high) == picsub.HIGH


def test_orders_in_other_files():
    step = subwords.Lines().feed(br"{\an8}<i>above</i>", S, S)[0]
    assert step.picture.high == ("<i>above</i>",) and subwords.Lines().feed(b"{braces} stay", S, S)[0].picture.text == "{braces} stay"
    assert subwords.Lines().feed(b"nil\0 and \x01 bell", S, S)[0].picture.text == "nil and  bell"


WEB = """WEBVTT - a film
Language: en

STYLE
::cue(.loud) { color: red }

NOTE
a remark --> of
two lines

intro
00:02.000 --> 00:05.000 line:0 position:50% align:center
<v Roger Bingham>We are in <c.loud.x>New York</c> City

00:00:06.000 --> 00:00:09.000
- <i.foreign>Tom &amp; Jerry</i>
- <00:00:07.000>second&nbsp;line

3
00:00:11.000 --> 00:00:14.000 line:85%,end
<lang en><b>low</b></lang>

00:00:16.000 --> 00:00:18.000 line:10%
high
"""


def test_web_subtitles():
    for text in (WEB, WEB.replace("\n", "\r\n")):
        steps = subwords.Web().file(text)
        assert [on(steps, t)[0] for t in (3, 8, 12, 17)] == [
            ((), ("We are in New York City",)), (("- <i>Tom &amp; Jerry</i>\n- second line",), ()), (("<b>low</b>",), ()), ((), ("high",))]
        assert len(steps) == 4
    words = subwords.Web(headed=True).feed(b"intro\nline:0 align:start\n<v A>one\ntwo", S, S)[0].picture      # as ffmpeg has it
    assert (words.low, words.high) == ((), ("one\ntwo",))
    assert subwords.Web(headed=True).feed(b"\n\nwords", S, S)[0].picture.text == "words" and subwords.Web(True).feed(b"\n\n", S) == []
    assert subwords.Web().feed(b"a line\nof two", S, S)[0].picture.text == "a line\nof two"


def test_damaged_styles_never_raise():
    whole = HEAD + line(r"{\an8\pos(3,4)\p1}m 0 0{\p0}x", style="Sign") + line("a, b")
    dice = random.Random(2)
    for _ in range(3000):
        text = list(whole)
        for _n in range(dice.randint(1, 8)):
            text[dice.randrange(len(text))] = dice.choice("{}\\,:()0123456789\n[]pan\0\ud7a3")
        subwords.Styled().file("".join(text))
        subwords.Styled("".join(text)).feed("".join(text[-80:]).encode(), S, S)
        subwords.Web().file("".join(text) + WEB[dice.randrange(200):])


# -------------------------------------------------------------- letters --
TEXTS = {
    "cp1251": "Привет, как дела? Я не знаю, что это такое.", "koi8-r": "Привет, как дела? Я не знаю, что это такое.",
    "cp1253": "Καλημέρα, τι κάνεις σήμερα; Δεν ξέρω τι είναι αυτό.", "cp1255": "שלום, מה שלומך היום? אני לא יודע מה זה.",
    "cp1256": "مرحبا، كيف حالك اليوم؟ لا أعرف ما هذا.", "cp874": "สวัสดีครับ วันนี้เป็นอย่างไรบ้าง ผมไม่รู้ว่านี่คืออะไร",
    "gb18030": "你好，今天天气很好。我不知道这是什么。", "big5hkscs": "你好，今天天氣很好。我不知道這是什麼。",
    "cp932": "こんにちは、今日はいい天気ですね。これは何ですか。", "euc_jp": "こんにちは、今日はいい天気ですね。これは何ですか。",
    "cp949": "안녕하세요, 오늘 날씨가 좋네요. 이게 뭔지 모르겠어요.",
    "cp1250": "Příliš žluťoučký kůň úpěl ďábelské ódy. Dobrý den, co děláš?", "cp1254": "Günaydın, bugün nasılsın? Bunun ne olduğunu bilmiyorum, şimdi değil.",
    "cp1252": "Ça va très bien – où est la fenêtre ? Mañana, über, søster, «déjà vu»…",
}


@pytest.mark.parametrize("name", TEXTS)
def test_letters_are_guessed(name):
    for turn in (1, 40):
        text = "".join("%d\r\n00:00:%02d,000 --> 00:00:%02d,500\r\n%s\r\n\r\n" % (n + 1, n, n, TEXTS[name]) for n in range(turn))
        assert subwords.decoded(text.encode(name)) == text


def test_letters_that_say_what_they_are():
    text = "1\n00:00:01,000 --> 00:00:02,000\nПривет, café 你好\n\n"
    for data in (text.encode(), text.encode("utf-8-sig"), text.encode("utf-16"), text.encode("utf-16-le"), text.encode("utf-16-be")):
        assert subwords.decoded(data) == text
    assert subwords.decoded("ß é".encode("cp1252")) == "ß é" and subwords.decoded(b"") == ""
    assert isinstance(subwords.decoded(bytes(range(256)) * 9), str)
