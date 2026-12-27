"""Subtitles that are words, for Video: what is said, and what is only written in the picture. No GTK, no GStreamer.

    decoded(data)               the text of a file, by its mark or by guess
    plain(text)                 (the words without orders in braces, whether they belong to the top)
    Lines()                     .feed(data, pts, duration): one line a packet, with Pango's markup if it is any
    Styled(head)                the same for .ass and .ssa; .file(text) reads a whole file
    Web(headed)                 the same for WebVTT, inside a film and as a file

.ass and .ssa can place, turn and animate every letter, and draw. Here they are read to be able to follow the film:
what is said stands whole at the foot, signs (what has a place of its own) at the top, out of its way, and drawings are left out.
"""
import re

from kiteapps.picsub import SECOND, Step, Words

LONGEST = 2000                          # letters of one line
SAMPLE = 200000                         # bytes a guess is made by
NEVER_SAID = 4 * SECOND                 # how long a line is on that does not say so
ORDER = ("layer", "start", "end", "style", "name", "marginl", "marginr", "marginv", "effect", "text")

# --------------------------------------------------------------- letters --
# The commonest letters of the languages that use an encoding, as their bytes there: about two thirds of a text.
COMMON = {
    "cp1251": bytes.fromhex("eee5e0e8edf2f1ebe2f0"),            # Russian, and near enough its neighbours
    "koi8-r": bytes.fromhex("cfc5c1c9ced4d3ccd7d2"),
    "cp1253": bytes.fromhex("e1efe9e5f4f3ede7f5f1f0ea"),
    "cp1255": bytes.fromhex("e9e5e4ece0f8faeef9e1"),
    "cp1256": bytes.fromhex("c7e1ede3e6e4d1cac8dae5"),
    "cp874": bytes.fromhex("d2b9c3e0cda1e8e9a7c1d5c2"),
}


def _pairs(data, name):
    try:
        text = data.decode(name)
    except (UnicodeDecodeError, LookupError):
        return ""
    return [c for c in text if ord(c) > 127]


def _asian(data):
    """An encoding of two bytes a letter in which all of DATA makes sense, or None."""
    def share(letters, *ranges):
        return sum(any(a <= c <= b for a, b in ranges) for c in letters) / max(1, len(letters))
    kana, hangul, han = ("\u3040", "\u30ff"), ("\uac00", "\ud7a3"), ("\u4e00", "\u9fff")
    for name in ("cp932", "euc_jp"):
        if share(_pairs(data, name), kana) > 0.25:
            return name
    if share(_pairs(data, "cp949"), hangul) > 0.9:
        return "cp949"
    # the common signs come first in both tables: other letters taken for Chinese make rare ones
    pairs = re.findall(rb"[\x81-\xfe][\x40-\xfe]", data)
    simple = [p for p in pairs if 0xb0 <= p[0] <= 0xd7 or p[0] in (0xa1, 0xa3)]
    older = [p for p in pairs if 0xa4 <= p[0] <= 0xc6 or p[0] == 0xa1]
    if share(_pairs(data, "gb18030"), han) > 0.6 and len(simple) > 0.7 * len(pairs) and all(p[1] > 0xa0 for p in pairs):
        return "gb18030"                                        # both bytes are high there; not so in Big5
    if share(_pairs(data, "big5hkscs"), han) > 0.6 and len(older) > 0.7 * len(pairs):
        return "big5hkscs"
    return None


def guessed(data):
    """The encoding of a text that is not UTF-8. By the bytes themselves: files do not say it."""
    data = data[:SAMPLE] if len(data) <= SAMPLE else data[:data.rfind(b"\n", 0, SAMPLE) + 1 or SAMPLE]
    high = [b for b in data if b > 127]
    if not high:
        return "cp1252"
    alone = len(re.findall(rb"(?<![\x80-\xff])[\x80-\xff](?![\x80-\xff])", data))
    if alone < 0.6 * len(high):                                 # not single accents between plain letters
        found = _asian(data)
        if found:
            return found
        mixed = len(re.findall(rb"[A-Za-z][\x80-\xff]+|[\x80-\xff]+[A-Za-z]", data))
        shares = {name: sum(b in common for b in high) / len(high) for name, common in COMMON.items()}
        best = max(shares, key=shares.get)
        if shares[best] > 0.4 and mixed < 0.1 * len(high):      # (words are of one kind of letters)
            return best
    # Latin letters: the west, unless there are letters where the west has signs
    inside = re.findall(rb"(?<=[a-z])[\x80-\xff]|[\x80-\xff](?=[a-z])", data)
    count = lambda *which: sum(b[0] in which for b in inside)                                 # noqa: E731
    if count(0xb9, 0xb3, 0x9a, 0x9e, 0x9f, 0xbe, 0x9d) > 0.05 * len(high):
        return "cp1250"
    if count(0xfd, 0xfe, 0xf0) > 0.3 * len(high) and count(0xe6, 0xe1) <= 0.05 * len(high):
        return "cp1254"
    return "cp1252"


def decoded(data):
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", "replace")
    part = data[:4096]
    even, odd = part[0::2].count(0), part[1::2].count(0)        # UTF-16 without its mark: figures and signs have a nil
    if even + odd > 0.05 * len(part) and max(even, odd) > 10 * min(even, odd):
        return data.decode("utf-16-le" if odd > even else "utf-16-be", "replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode(guessed(data), "replace")


# ----------------------------------------------------------------- lines --
def plain(text, bottom=True, height=288):
    """TEXT with orders in braces ({\\an8}, {\\pos(100,20)}, {\\p1}). BOTTOM: where it belongs without any; HEIGHT: of the
    canvas that places count in. -> (words, does it belong to the top?)"""
    words, drawing, place = [], False, None
    for piece in re.split(r"(\{[^{}]*\})", text):
        if not (piece.startswith("{") and piece.endswith("}") and len(piece) > 1):
            if not drawing:
                words.append(piece)
            continue
        if "\\" not in piece:                                   # a remark, or words that are in braces: not to be known
            continue
        for number in re.findall(r"\\p(\d{1,3})(?!\d)", piece):
            drawing = int(number) > 0
        for old, number in re.findall(r"\\a(n?)(\d{1,2})", piece):
            number = int(number)
            bottom = number in (1, 2, 3)
        found = re.search(r"\\(?:pos|move)\(\s*[-\d.]+\s*,\s*(-?\d{1,6}(?:\.\d*)?)", piece)
        if found:
            place = float(found.group(1)) / max(1, height)
    if place is not None:
        bottom = bottom and place >= 0.75                       # (what is said is sometimes put a little higher)
    return "".join(words).strip(), not bottom


class Lines:
    """The decoder of streams that are words already."""

    def reset(self):
        pass

    def feed(self, data, pts, duration=None):
        text = data[:4 * LONGEST].decode("utf-8", "replace").strip("\x00").strip()
        if pts is None or not text:
            return []
        text, top = plain(text) if "{\\" in text else (text, False)
        text = text.replace("\\h", " ")                          # (a space of .ass, left there by ffmpeg)
        return [Step(pts, Words(text[:LONGEST], top), pts + (duration or NEVER_SAID))] if text else []

    def learn(self, _older):
        return []


class Web(Lines):
    """WebVTT. HEADED: a cue has its name and its place in two lines before its words (D_WEBVTT, as ffmpeg writes it);
    otherwise (S_TEXT/WEBVTT, as mkvmerge does) the words are all there is."""

    def __init__(self, headed=False):
        self.headed = headed

    @staticmethod
    def _words(text, place):
        def tag(found):
            close, name = found.group(1), found.group(2)
            return "<%s%s>" % (close, name) if name in ("i", "b", "u") else ""
        text = re.sub(r"<(/?)([a-z0-9:]*)[^<>\n]*>", tag, text)           # who speaks, classes, times: not shown
        for name, sign in (("\\h", " "), ("&nbsp;", " "), ("&lrm;", ""), ("&rlm;", "")):
            text = text.replace(name, sign)
        line = re.search(r"(?:^|\s)line:(-?\d{1,4})(?:\.\d*)?(%?)", place)
        top = line is not None and (int(line.group(1)) < 50 if line.group(2) else int(line.group(1)) in range(8))
        text = text.strip()[:LONGEST]
        return Words(text, top) if text else None

    def feed(self, data, pts, duration=None):
        text, place = data[:4 * LONGEST].decode("utf-8", "replace").replace("\r\n", "\n").strip("\0"), ""
        if self.headed:
            _name, place, text = (text.split("\n", 2) + ["", ""])[:3]
        words = self._words(text, place) if pts is not None else None
        return [Step(pts, words, pts + (duration or NEVER_SAID))] if words else []

    def file(self, text):
        steps = []
        for block in re.split(r"\n{2,}", text.replace("\r\n", "\n").replace("\r", "\n")):
            lines = block.strip("\n").split("\n")
            at = next((n for n, line in enumerate(lines[:2]) if "-->" in line), None)
            if at is None:                                          # the head, a remark, styles
                continue
            start, _arrow, rest = lines[at].partition("-->")
            end, _space, place = rest.strip().partition(" ")
            start, end = _when(start), _when(end)
            words = self._words("\n".join(lines[at + 1:]), place)
            if words and start is not None and end is not None and end > start:
                steps.append(Step(start, words, end))
        return steps


def _when(value):
    value = "0:" + value.strip() if value.count(":") == 1 else value        # (WebVTT leaves the hours out)
    m = re.fullmatch(r"\s*(\d{1,3}):(\d{1,2}):(\d{1,2})(?:[.:,](\d{1,3}))?\s*", value, re.ASCII)
    return None if m is None else round((int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3)) + float("0." + (m.group(4) or "0"))) * SECOND)


class Styled(Lines):
    """HEAD: the file's beginning, with the styles."""

    def __init__(self, head=""):
        self.height, self.low, self.steps = 288, {}, []         # low: {style: does it stand at the foot?}
        self._read(head)

    def file(self, text):
        self.steps = []
        self._read(text)
        steps, self.steps = self.steps, []
        return steps

    def feed(self, data, pts, duration=None):
        """In Matroska: number, layer, style, name, three margins, effect, text."""
        fields = data[:8 * LONGEST].decode("utf-8", "replace").strip("\x00").split(",", 8)
        if pts is None or len(fields) < 9:
            return []
        words = self._words(fields[2], fields[8])
        return [Step(pts, words, pts + (duration or NEVER_SAID))] if words else []

    def _words(self, style, text):
        text = text.replace("\\N", "\n").replace("\\n", "\n").replace("\\h", " ")
        text, top = plain(text, self.low.get(style.strip().lstrip("*"), True), self.height)
        text = re.sub(r"\n\s*\n+", "\n", text)[:LONGEST]
        return Words(text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"), top) if text else None

    def _read(self, text):
        part, order = "", ORDER
        for line in text.splitlines():
            kind, _colon, rest = line.partition(":")
            kind, rest = kind.strip().lower(), rest.strip()
            if kind.startswith("["):
                part, order = kind.strip("[]"), ORDER
            elif kind == "playresy" and re.fullmatch(r"\d{1,5}", rest, re.ASCII):
                self.height = int(rest) or 288
            elif kind == "format":
                order = [name.strip().lower() for name in rest.split(",")]
            elif kind == "style" and "styles" in part:
                fields = dict(zip(order, rest.split(",")))
                number = fields.get("alignment", "").strip()
                if "name" in fields and number.isdigit():       # (the older kind counts otherwise, but 1 to 3 is the foot)
                    self.low[fields["name"].strip().lstrip("*")] = int(number) in (1, 2, 3)
            elif kind == "dialogue" and part == "events":
                fields = dict(zip(order, rest.split(",", max(0, len(order) - 1))))
                start, end = _when(fields.get("start", "")), _when(fields.get("end", ""))
                words = self._words(fields.get("style", ""), fields.get("text", ""))
                if words and start is not None and end is not None and end > start:
                    self.steps.append(Step(start, words, end))
