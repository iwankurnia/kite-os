"""PDFs with forms, written by hand for the tests of Preview's forms (no reportlab): objects as text, a true cross
reference table. python3 tests/shell/formpdf.py FOLDER writes them all, to look at."""
import os
import sys
import zlib


def text(s):
    """A PDF string: plain where it can be, else UTF-16 as programs write names and values."""
    if all(32 <= ord(c) < 127 and c not in "()\\" for c in s):
        return "(%s)" % s
    return "<%s>" % (b"\xfe\xff" + s.encode("utf-16-be")).hex()


class Pdf:
    def __init__(self):
        self.objects = []                   # bytes, number 1 first

    def add(self, body):
        self.objects.append(body if isinstance(body, bytes) else body.encode("latin-1"))
        return len(self.objects)

    def put(self, number, body):
        self.objects[number - 1] = body if isinstance(body, bytes) else body.encode("latin-1")

    def stream(self, data, entries="", pack=False):
        data = data if isinstance(data, bytes) else data.encode("latin-1")
        if pack:
            data, entries = zlib.compress(data), entries + " /Filter /FlateDecode"
        return self.add(b"<< /Length %d %s >>\nstream\n" % (len(data), entries.encode("latin-1")) + data + b"\nendstream")

    def data(self, root, extra=""):
        out, at = [b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n"], []
        size = len(out[0])
        for n, body in enumerate(self.objects, 1):
            at.append(size)
            out.append(b"%d 0 obj\n" % n + body + b"\nendobj\n")
            size += len(out[-1])
        out.append(b"xref\n0 %d\n0000000000 65535 f \n" % (len(at) + 1) + b"".join(b"%010d 00000 n \n" % a for a in at) +
                   b"trailer\n<< /Size %d /Root %d 0 R %s >>\nstartxref\n%d\n%%%%EOF\n" % (len(at) + 1, root, extra.encode("latin-1"), size))
        return b"".join(out)


class Form(Pdf):
    """Pages with a form. field() takes the PDF's own keys as text, so that a test can write what it likes."""

    def __init__(self, pages=1, size=(595, 842), rotate=0, box=None, words="A form", form="", catalog="", tabs=""):
        super().__init__()
        self.catalog = self.add("")
        self.tree = self.add("")
        self.font = self.add("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        self.signs = self.add("<< /Type /Font /Subtype /Type1 /BaseFont /ZapfDingbats >>")
        self.more, self.root_more = form, catalog
        self.fields, self.annots, self.pages = [], [[] for _ in range(pages)], []
        x0, y0 = (box or (0, 0))[:2]
        for n in range(pages):
            shown = self.stream("BT /Helv 14 Tf %d %d Td (%s, page %d) Tj ET" % (x0 + 40, y0 + size[1] - 40, words, n + 1))
            self.pages.append(self.add(""))
            self.put(self.pages[-1], "<< /Type /Page /Parent %d 0 R /MediaBox [%g %g %g %g] /Rotate %d /Contents %d 0 R "
                     "/Resources << /Font << /Helv %d 0 R >> >> /Annots @%d@ %s >>" % (
                         self.tree, x0, y0, x0 + size[0], y0 + size[1], rotate, shown, self.font, n, tabs))

    def field(self, rect, entries, page=0, top=True, looks=""):
        """A field that is its own widget. Its number."""
        n = self.add("<< /Type /Annot /Subtype /Widget /Rect [%g %g %g %g] /P %d 0 R /F 4 %s %s >>" % (
            *rect, self.pages[page], entries, looks))
        self.annots[page].append(n)
        if top:
            self.fields.append(n)
        return n

    def parent(self, entries, kids, top=True):
        n = self.add("<< %s /Kids [%s] >>" % (entries, " ".join("%d 0 R" % k for k in kids)))
        for k in kids:
            self.objects[k - 1] = self.objects[k - 1][:-2] + b"/Parent %d 0 R >>" % n
        if top:
            self.fields.append(n)
        return n

    def text(self, rect, name, value=None, entries="", da="/Helv 12 Tf 0 g", page=0, top=True):
        return self.field(rect, "/FT /Tx /T %s %s %s %s" % (
            text(name), "/V " + text(value) if value is not None else "", "/DA (%s)" % da if da else "", entries), page, top,
            "/MK << /BC [0.6 0.6 0.6] >>")

    def _looks(self, on, w, h, sign="4"):
        yes = self.stream("q 0 0 1 rg BT /ZaDb %g Tf 2 3 Td (%s) Tj ET Q" % (h, sign), "/Type /XObject /Subtype /Form /BBox [0 0 %g %g] "
                          "/Resources << /Font << /ZaDb %d 0 R >> >>" % (w, h, self.signs))
        no = self.stream("0.5 G 0.5 0.5 %g %g re S" % (w - 1, h - 1), "/Type /XObject /Subtype /Form /BBox [0 0 %g %g]" % (w, h))
        return "/AP << /N << /%s %d 0 R /Off %d 0 R >> >> /MK << /CA (%s) /BC [0 0 0] >> /DA (/ZaDb 0 Tf 0 g)" % (on, yes, no, sign)

    def check(self, rect, name, on="Yes", checked=False, entries="", page=0, top=True):
        state = on if checked else "Off"
        return self.field(rect, "/FT /Btn %s /V /%s /AS /%s %s" % ("/T " + text(name) if name else "", state, state, entries), page, top,
                          self._looks(on, rect[2] - rect[0], rect[3] - rect[1]))

    def radio(self, name, places, chosen=None, flags=(1 << 15) | (1 << 14), page=0):
        """PLACES: (rect, state)."""
        kids = [self.field(r, "/AS /%s" % (on if on == chosen else "Off"), page, False,
                           self._looks(on, r[2] - r[0], r[3] - r[1], "l")) for r, on in places]
        return self.parent("/FT /Btn /Ff %d /T %s /V /%s" % (flags, text(name), chosen or "Off"), kids)

    def choice(self, rect, name, options, value=None, flags=1 << 17, entries="", page=0):
        """OPTIONS: words, or (what the file keeps, what is shown)."""
        opt = " ".join("[%s %s]" % (text(o[0]), text(o[1])) if isinstance(o, tuple) else text(o) for o in options)
        return self.field(rect, "/FT /Ch /T %s /Ff %d /Opt [%s] %s /DA (/Helv 12 Tf 0 g) %s" % (
            text(name), flags, opt, "/V " + text(value) if value is not None else "", entries), page, True, "/MK << /BC [0.6 0.6 0.6] >>")

    def done(self, extra=""):
        for n, page in enumerate(self.pages):
            self.objects[page - 1] = self.objects[page - 1].replace(b"@%d@" % n, b"[%s]" % b" ".join(b"%d 0 R" % a for a in self.annots[n]))
        self.put(self.tree, "<< /Type /Pages /Count %d /Kids [%s] >>" % (len(self.pages), " ".join("%d 0 R" % p for p in self.pages)))
        self.put(self.catalog, "<< /Type /Catalog /Pages %d 0 R /AcroForm << /Fields [%s] /DA (/Helv 0 Tf 0 g) "
                 "/DR << /Font << /Helv %d 0 R /ZaDb %d 0 R >> >> %s >> %s >>" % (
                     self.tree, " ".join("%d 0 R" % f for f in self.fields), self.font, self.signs, self.more, self.root_more))
        return self.data(self.catalog, extra)


def ordinary(**more):
    """Every kind of field on one page."""
    f = Form(words="An application", **more)
    y = 740
    f.text((160, y, 400, y + 20), "name", entries="/TU (Your full name) /Ff 2")
    f.text((160, y - 30, 400, y - 10), "email", "a@example.org", entries="/Q 1")
    f.text((160, y - 60, 340, y - 40), "code", entries="/Ff %d /MaxLen 8" % (1 << 24))
    f.text((160, y - 130, 460, y - 70), "remarks", entries="/Ff %d" % (1 << 12))
    f.text((160, y - 160, 300, y - 140), "secret", entries="/Ff %d" % (1 << 13))
    f.text((160, y - 190, 300, y - 170), "number", "A-1001", entries="/Ff 1")
    f.text((320, y - 190, 460, y - 170), "auto", da="/Helv 0 Tf 0 0 1 rg", entries="/Q 2")
    f.check((160, y - 220, 176, y - 204), "news", on="On#20it#20is")
    f.check((200, y - 220, 216, y - 204), "terms", checked=True, entries="/TU (I agree)")
    f.radio("colour", [((160 + 40 * n, y - 250, 176 + 40 * n, y - 234), on) for n, on in enumerate(("red", "green", "1"))])
    f.choice((160, y - 280, 300, y - 260), "country", [("DE", "Germany"), ("FR", "France"), ("ID", "Indonesia")], "FR")
    f.choice((320, y - 280, 460, y - 260), "city", ["Berlin", "Paris", "Jakarta"], flags=(1 << 17) | (1 << 18))
    f.choice((160, y - 350, 300, y - 290), "languages", ["Dutch", "English", "French", "German", "Greek", "Malay"], flags=1 << 21)
    f.field((320, y - 350, 460, y - 300), "/FT /Sig /T (signature)")
    f.field((160, y - 390, 260, y - 366), "/FT /Btn /Ff %d /T (send) /MK << /CA (Send) /BG [0.9 0.9 0.9] >> /DA (/Helv 12 Tf 0 g) "
            "/A << /S /SubmitForm /F (http://example.org/) >>" % (1 << 16))
    return f


def nested():
    """Names and kinds from the parents; one field shown twice."""
    f = Form(pages=2, words="Nested")
    a = f.text((100, 700, 300, 720), "first", top=False)
    b = f.text((100, 660, 300, 680), "last", top=False)
    person = f.parent("/T (person) /TU (About you)", [a, b], top=False)
    f.parent("/T (form1)", [person])
    one = f.field((100, 620, 300, 640), "", 0, False)
    two = f.field((100, 620, 300, 640), "", 1, False)
    f.parent("/FT /Tx /T (both) /V (twice) /DA (/Helv 11 Tf 1 0 0 rg) /MaxLen 12 /Q 1", [one, two])
    return f


def many(count=300):
    f = Form(words="Many")
    for n in range(count):
        x, y = 30 + 90 * (n % 6), 780 - 15 * (n // 6)
        f.text((x, y, x + 84, y + 13), "field %d" % n, da="/Helv 9 Tf 0 g")
    return f


FILES = {"ordinary": ordinary, "nested": nested, "many": many,
         "turned": lambda: ordinary(rotate=90), "offset": lambda: ordinary(box=(50, 100))}

if __name__ == "__main__":
    os.makedirs(sys.argv[1], exist_ok=True)
    for name, make in FILES.items():
        with open(os.path.join(sys.argv[1], name + ".pdf"), "wb") as out:
            out.write(make().done())
