"""Forms and signatures in Preview (27 December 2026): reading a PDF's fields, filling them in, saving them so that other
programs see the same, and the marks and signatures that are put on a page. The PDFs are written by formpdf.py. The
windows run in a compositor without a screen, as in test_print.py; in a desk:
tests/desk/desk sh NAME 'python3 /tests/shell/test_preview_forms.py all'."""
import json
import os
import shutil
import stat
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import formpdf  # noqa: E402
import test_print  # noqa: E402
from test_print import poppler, program, pytest, until  # noqa: E402

from kiteapps import pdfform, preview as pv, signatures  # noqa: E402

DATE = "D:20261227120000Z"
WORDS = {"name": "Żółć 日本 €–’", "email": "ann@example.com", "code": "日本AB", "auto": "مرحبا بالعالم", "city": "Łódź", "country": 2,
         "remarks": "A long line that has to go on in the next one, as it is long\nعربي مرحبا 😀", "languages": (1, 3)}
INK = ("ink", (100.0, 40.0), (((2.0, 20.0, 3.0), (50.0, 2.0, 3.0), (98.0, 38.0, 3.0)),))


def write(folder, name, data):
    path = os.path.join(str(folder), name)
    with open(path, "wb") as f:
        f.write(data)
    return path


def doc(path, password=None):
    return poppler().Document.new_from_file("file://" + path, password)


def fields(form):
    """{name: field}, the first of each name."""
    out = {}
    for f in form.fields():
        out.setdefault(f.name.split(".")[-1], f)
    return out


def picture(document, n=0, draw=None, scale=1.3):
    import cairo
    page = document.get_page(n)
    w, h = page.get_size()
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, int(w * scale), int(h * scale))
    cr = cairo.Context(surface)
    cr.set_source_rgb(1, 1, 1)
    cr.paint()
    cr.scale(scale, scale)
    page.render(cr)
    if draw:
        draw(cr)
    surface.flush()
    return surface


def unlike(a, b):
    """How many dots are not nearly the same."""
    return sum(abs(x - y) > 70 for x, y in zip(bytes(a.get_data())[::4], bytes(b.get_data())[::4]))


def filled(path, out, words, marks=()):
    """The PDF at PATH with WORDS ({name: value}) in its form and MARKS on its pages, saved as Preview does it: the form,
    its values, and what the pages looked like in the window."""
    d = doc(path)
    form = pdfform.read(d, path)
    known = fields(form)
    values = {known[k].group: (v(form) if callable(v) else v) for k, v in words.items()}
    pdfform.put(d, form, values)
    shown = []
    for n in range(d.get_n_pages()):
        def draw(cr, n=n):
            pdfform.draw_values(cr, form, values, n)
            for page, mark in marks:
                if page == n and mark[0] in pdfform.PLACED:
                    pdfform.draw_mark(cr, mark)
        shown.append(picture(d, n, draw))
    d.save("file://" + out + ".1")
    sizes = {n: tuple(d.get_page(n).get_size()) for n in range(d.get_n_pages())}
    pv.update_pdf(out + ".1", pdfform.changes(pv.pdf_objects(out + ".1"), marks, sizes, DATE, form, values), out)
    return form, values, shown


def sound(path):
    r = subprocess.run(["qpdf", "--check", path], capture_output=True, text=True)
    return r.returncode == 0, r.stdout + r.stderr


# ----------------------------------------------------------- reading a form --
def test_what_is_known_of_the_fields(tmp_path):
    path = write(tmp_path, "a.pdf", formpdf.ordinary().done())
    form = pdfform.read(doc(path), path)
    f = fields(form)
    assert [x.name for x in form.pages[0]][:5] == ["name", "email", "code", "remarks", "secret"]          # the document's order
    assert f["name"].words() == "Your full name" and f["name"].required and not f["email"].required
    assert (f["email"].align, f["auto"].align, f["auto"].size, f["auto"].colour) == (1, 2, 0, (0, 0, 1))
    assert f["code"].comb and f["code"].maxlen == 8 and f["remarks"].multiline and f["secret"].password and f["number"].readonly
    assert f["news"].on == "/On it is" and f["news"].value == 0 and f["terms"].value == f["terms"].id
    assert f["country"].exports == ["DE", "FR", "ID"] and f["country"].options[f["country"].value] == "France"
    assert f["city"].editable and not f["country"].editable and f["languages"].several and f["signature"].kind == "sign"
    x, y, w, h = f["name"].area
    assert (round(x), round(y), round(w), round(h)) == (160, 82, 240, 20)                                    # from the top left
    path = write(tmp_path, "b.pdf", formpdf.nested().done())
    form = pdfform.read(doc(path), path)
    assert [x.name for x in form.pages[0]] == ["form1.person.first", "form1.person.last", "both"]
    assert len(form.groups["text:both"]) == 2 and form.pages[1][0].value == "twice" and form.pages[1][0].maxlen == 12
    assert form.pages[0][0].words() == "first"                          # not its parent's "About you", which all of them would have


def test_the_order_of_tab_by_rows(tmp_path):
    f = formpdf.Form(tabs="/Tabs /R")
    for name, x, y in (("d", 300, 600), ("a", 50, 702), ("c", 50, 600), ("b", 300, 700)):
        f.text((x, y, x + 100, y + 20), name)
    path = write(tmp_path, "a.pdf", f.done())
    assert [x.name for x in pdfform.read(doc(path), path).pages[0]] == ["a", "b", "c", "d"]


def test_a_pdf_without_a_form_costs_nothing(tmp_path, monkeypatch):
    path = str(tmp_path / "a.pdf")
    test_print.make_pdf(path, [test_print.A4] * 3)
    monkeypatch.setattr(pv, "pdf_objects", lambda *_a, **_k: pytest.fail("the file was taken apart"))
    assert pdfform.read(doc(path), path) is None


@pytest.mark.parametrize("kind", sorted(formpdf.DAMAGED))
def test_a_damaged_form_ends_nothing(tmp_path, kind):
    path = write(tmp_path, "a.pdf", formpdf.damaged(kind))
    form = pdfform.read(doc(path), path)
    assert form is None or form.fields() == [] or form.groups
    info = pv.pdf_objects(path)
    pdfform.widgets(info)
    pdfform.changes(info, [(0, ("sign", "#1C1C1C", ((10, 10, 100, 40),), "", (INK, 0)))], {0: (595, 842)}, DATE, form, {})


def test_scripts_are_not_run_but_said(tmp_path):
    f = formpdf.Form()
    f.text((100, 700, 300, 720), "day", entries="/AA << /F << /S /JavaScript /JS (AFDate_FormatEx\\(\"dd/mm/yyyy\"\\);) >> >>")
    path = write(tmp_path, "a.pdf", f.done())
    form = pdfform.read(doc(path), path)
    assert form.fields()[0].words() == "day (dd/mm/yyyy)" and not form.calculates
    f = formpdf.Form()
    f.text((100, 600, 300, 620), "sum", entries="/AA << /C << /S /JavaScript /JS (AFSimple_Calculate\\(\"SUM\", 1\\);) >> >>")
    path = write(tmp_path, "b.pdf", f.done())
    assert pdfform.read(doc(path), path).calculates


def test_adobes_own_kind_of_form(tmp_path):
    f = formpdf.Form(words="Please wait... Adobe Reader", form="/XFA (x)")
    path = write(tmp_path, "a.pdf", f.done())
    assert pdfform.read(doc(path), path).xfa == "only"
    f = formpdf.ordinary(form="/XFA (x)")                               # beside an ordinary form: it goes, with the old values
    path, out = write(tmp_path, "b.pdf", f.done()), str(tmp_path / "c.pdf")
    form, values, _shown = filled(path, out, {"email": "new"})
    assert form.xfa == "too" and pdfform.needs_changes(form, values)
    assert "/XFA" not in pdfform.the_form(pv.pdf_objects(out)["qpdf"][1])[2]


def test_what_whoever_made_it_allows(tmp_path):
    path = write(tmp_path, "a.pdf", formpdf.ordinary().done())
    got = {}
    for name, args in (("none", ("--form=n", "--annotate=n")), ("form", ("--modify=form",)), ("all", ())):
        out = str(tmp_path / (name + ".pdf"))
        subprocess.run(["qpdf", "--encrypt", "", "own", "256", *args, "--", path, out], check=True)
        got[name] = pdfform.permissions(doc(out))
    assert got == {"none": {"fill": False, "mark": False}, "form": {"fill": True, "mark": False}, "all": {"fill": True, "mark": True}}


# ------------------------------------------------------- filling in, saving --
@pytest.mark.parametrize("name", ["ordinary", "turned", "offset"])
def test_saved_as_it_was_seen(tmp_path, name):
    """The values come back from the file, and any program draws what the window showed: also letters that the form's
    font does not have, on a page that is turned in the file, and on one that does not begin at 0, 0."""
    path, out = write(tmp_path, "a.pdf", formpdf.FILES[name]().done()), str(tmp_path / "b.pdf")
    words = dict(WORDS, news=lambda form: fields(form)["news"].id, colour=lambda form: form.groups[fields(form)["colour"].group][2].id)
    marks = [(0, ("text", "#1C1C1C", ((60, 520) + pdfform.text_size("Free words\nمرحبا 日本 😀", 14),), "Free words\nمرحبا 日本 😀", (14, 0))),
             (0, ("sign", "#1B3F9C", ((60, 420, 40, 100),), "", (INK, 90)))]
    form, _values, shown = filled(path, out, words, marks)
    assert unlike(shown[0], picture(doc(out))) < 1200, name             # (smoothing at the letters' edges)
    assert unlike(shown[0], picture(doc(path))) > 4000                  # and it is not the empty form
    again = pdfform.read(doc(out), out)
    got = fields(again)
    for key, value in WORDS.items():
        assert got[key].value == value, key
    assert got["news"].value == got["news"].id and got["number"].value == "A-1001"
    assert got["colour"].value == [f.id for f in again.groups[got["colour"].group]][2]
    assert sound(out)[0], sound(out)[1]
    assert os.path.getsize(out) < 300000                                # the letters that are used, not all of a font
    assert [f.kind for f in again.fields()] == [f.kind for f in form.fields()]


def test_odd_forms(tmp_path):
    path, out = write(tmp_path, "a.pdf", formpdf.odd().done()), str(tmp_path / "b.pdf")
    form = pdfform.read(doc(path), path)
    f = fields(form)
    assert "hidden" not in f and f["side"].turn == 270 and "Größe 日本" in f and f[""].words() == "Field"
    twin, unison = form.groups[f["twin"].group], form.groups[f["unison"].group]
    assert [form.is_on(b, twin[0].id) for b in twin] == [True, True]                    # one state's name: on together
    assert [form.is_on(b, unison[0].id) for b in unison] == [True, True, False]
    either = form.groups[f["either"].group]
    assert [form.is_on(b, either[1].id) for b in either] == [False, True]
    names = [n for n, x in f.items() if x.kind == "text"]
    words = {n: "Text " + str(k) for k, n in enumerate(names)}
    words.update(side="日本", nolooks=f["nolooks"].id, twin=twin[1].id, unison=unison[1].id, either=either[1].id)
    _form, _values, shown = filled(path, out, words)
    got = pdfform.read(doc(out), out)
    for n in names:
        assert {x.value for x in got.fields() if x.name.split(".")[-1] == n} == {words[n]}, n               # "same" both times
    assert unlike(shown[0], picture(doc(out))) < 1200
    objects = pv.pdf_objects(out)["qpdf"][1]
    assert not any("/RV" in (o.get("value") or {}) for o in objects.values() if isinstance(o.get("value"), dict))
    d = doc(out)
    on = {x.id: d.get_form_field(x.id).button_get_state() for x in got.fields() if x.kind in ("check", "radio")}
    assert [on[b.id] for b in twin + unison + either] == [True, True, True, True, False, False, True]


def test_nothing_else_is_lost(tmp_path):
    """Bookmarks, attachments, links, tags, the title and somebody else's note are there after filling in, signing, and
    after moving and deleting pages; what was on a deleted page is not in the file any more."""
    f = formpdf.ordinary(pages=3)
    top = f.add("")
    mark = f.add("<< /Title (Chapter) /Parent %d 0 R /Dest [%d 0 R /Fit] >>" % (top, f.pages[1]))
    f.put(top, "<< /Type /Outlines /First %d 0 R /Last %d 0 R /Count 1 >>" % (mark, mark))
    title = f.add("<< /Title (My title) >>")
    f.annots[0].append(f.add("<< /Type /Annot /Subtype /Link /Rect [0 0 50 50] /A << /S /URI /URI (http://example.org/) >> >>"))
    f.annots[0].append(f.add("<< /Type /Annot /Subtype /Text /Rect [0 60 20 80] /Contents (a note) >>"))
    f.root_more = "/Outlines %d 0 R /Lang (en-GB) /MarkInfo << /Marked true >>" % top
    path = write(tmp_path, "a.pdf", f.done("/Info %d 0 R" % title))
    (tmp_path / "x.txt").write_text("attached")
    subprocess.run(["qpdf", path, "--add-attachment", str(tmp_path / "x.txt"), "--", str(tmp_path / "b.pdf")], check=True)
    out = str(tmp_path / "c.pdf")
    filled(str(tmp_path / "b.pdf"), out, {"name": "日本", "email": "x"}, [(0, ("sign", "#1C1C1C", ((10, 10, 100, 40),), "", (INK, 0)))])
    moved = str(tmp_path / "d.pdf")
    subprocess.run(pv.qpdf_args(((0, 2, 0), (0, 0, 90)), [out], moved), check=True)

    def has(path):
        info = json.loads(subprocess.run(["qpdf", "--json=2", path], capture_output=True, text=True, check=True).stdout)
        whole = json.dumps(info["qpdf"][1])
        return [o["title"] for o in info["outlines"]], list(info["attachments"]), "u:My title" in whole, "http://example.org/" in whole, \
            "u:a note" in whole, '"/Marked": true' in whole, len(info["acroform"]["fields"])
    assert has(out) == (["Chapter"], ["x.txt"], True, True, True, True, 17)
    assert has(moved) == (["Chapter"], ["x.txt"], True, True, True, True, 17)
    assert [p[2].split(",")[1].strip()[:6] for p in test_print.read(moved)] == ["page 3", "page 1"]
    plain = subprocess.run(["qpdf", "--qdf", "--object-streams=disable", moved, "-"], capture_output=True, check=True).stdout
    assert b"page 2) Tj" not in plain and b"page 1) Tj" in plain


def test_marks_on_a_page_that_is_turned_in_the_file(tmp_path):
    """A highlight was saved a quarter of a turn away from its words there."""
    for turn in (0, 90, 180, 270):
        path, out = write(tmp_path, "a.pdf", formpdf.Form(rotate=turn, box=(30, 40)).done()), str(tmp_path / "b.pdf")
        d = doc(path)
        size = tuple(d.get_page(0).get_size())
        found = d.get_page(0).find_text("form")[0]
        rect = pv.pdf_to_view(found.x1, found.y1, found.x2, found.y2, size[1], 1.0)
        info = pv.pdf_objects(path)
        pv.update_pdf(path, pdfform.changes(info, [(0, ("highlight", "#FFE066", (rect,), ""))], {0: size}, DATE), out)
        surface = picture(doc(out), scale=1)
        data, dots = bytes(surface.get_data()), []
        for y in range(int(rect[1]) + 1, int(rect[1] + rect[3]) - 1):
            row = data[y * surface.get_stride():]
            dots += [row[x * 4 + 2] > 200 and row[x * 4] < 150 for x in range(int(rect[0]) + 1, int(rect[0] + rect[2]) - 1)]
        assert sum(dots) > len(dots) * 0.4, (turn, sum(dots), len(dots))     # yellow between its letters


# ----------------------------------------------------- digital signatures --
def test_who_signed_and_whether_it_was_changed(tmp_path):
    pytest.importorskip("cryptography")
    path = write(tmp_path, "a.pdf", formpdf.signed())
    form = pdfform.read(doc(path), path)
    assert form.signed and fields(form)["signature"].signed
    assert pdfform.check_signatures(path) == [("Ann Example", "same")]
    with open(path, "rb") as f:
        data = f.read()
    other = write(tmp_path, "b.pdf", data.replace(b"An application", b"An Application"))
    assert pdfform.check_signatures(other) == [("Ann Example", "changed")]
    d, out = doc(path), str(tmp_path / "c.pdf")
    pdfform.put(d, form, {fields(form)["email"].group: "x"})
    d.save("file://" + out)
    assert pdfform.check_signatures(out) == [("Ann Example", "added")]
    hidden = write(tmp_path, "f.pdf", data.replace(b"/Contents <30", b"/Contents (3", 1))      # it leaves out more than itself
    assert pdfform.check_signatures(hidden)[0][1] == "unknown"
    broken = write(tmp_path, "d.pdf", data.replace(b"/Contents <3", b"/Contents <0"))
    assert pdfform.check_signatures(broken)[0][1] == "unknown"
    assert not pdfform.read(doc(write(tmp_path, "e.pdf", formpdf.ordinary().done())), str(tmp_path / "e.pdf")).signed
    words = pdfform.signed_words
    assert words([]) is None and words([("", "unknown")]).startswith("Signed. ")
    assert words([("A", "same"), ("B", "same")]).startswith("Signed by A and B, and not changed since")
    assert "changed since" in words([("A", "changed")]) and "added since" in words([("A", "added")])


def test_a_file_whose_table_is_wrong(tmp_path):
    """Poppler and qpdf find their way in it all the same, and what is saved is sound."""
    data = formpdf.ordinary().done()
    path, out = write(tmp_path, "a.pdf", data.replace(b"startxref\n", b"startxref\n9")), str(tmp_path / "b.pdf")
    filled(path, out, {"name": "日本", "email": "x"}, [(0, ("text", "#1C1C1C", ((9, 9, 50, 20),), "x", (12, 0)))])
    got = fields(pdfform.read(doc(out), out))
    assert (got["name"].value, got["email"].value) == ("日本", "x") and sound(out)[0], sound(out)[1]


# ------------------------------------------------------------- signatures --
def test_signatures_are_kept_for_this_account_only(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert signatures.kept() == []
    old = os.umask(0)
    try:
        path = signatures.save(INK, "#1B3F9C")
    finally:
        os.umask(old)
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600 and stat.S_IMODE(os.stat(os.path.dirname(path)).st_mode) == 0o700
    second = signatures.save(("picture", (4.0, 2.0), tiny_png()), "#1C1C1C")
    assert [(p, a) for p, a, _c in signatures.kept()] == [(second, ("picture", (4.0, 2.0), tiny_png())), (path, INK)]
    for name, words in (("9.json", "{"), ("8.json", '{"kind": "ink", "size": [1, 1], "body": [[["x"]]]}'), ("7.json", "[]"),
                        ("6.json", '{"kind": "picture", "size": [9, 9], "body": "AAAA"}'), ("5.json", '{"kind": "ink", "size": [0, 0], "body": []}')):
        (tmp_path / "kite" / "signatures" / name).write_text(words)
    assert len(signatures.kept()) == 2                                   # what cannot be drawn is not offered
    signatures.forget(path)
    signatures.forget(path)
    assert [p for p, _a, _c in signatures.kept()] == [second]


def tiny_png():
    import cairo
    import io
    out = io.BytesIO()
    cairo.ImageSurface(cairo.FORMAT_ARGB32, 4, 2).write_to_png(out)
    return out.getvalue()


def test_a_photographed_signature_loses_its_paper(tmp_path):
    import cairo
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, 1600, 1000)
    cr = cairo.Context(surface)
    shade = cairo.LinearGradient(0, 0, 1600, 1000)                       # light from one side
    shade.add_color_stop_rgb(0, 0.95, 0.93, 0.88)
    shade.add_color_stop_rgb(1, 0.42, 0.41, 0.40)
    cr.set_source(shade)
    cr.paint()
    empty = str(tmp_path / "empty.png")
    surface.write_to_png(empty)
    cr.set_source_rgb(0.1, 0.1, 0.35)
    cr.set_line_width(9)
    cr.move_to(400, 600)
    cr.curve_to(500, 200, 700, 900, 900, 450)
    cr.stroke()
    surface.write_to_png(str(tmp_path / "a.png"))
    kind, (w, h), png = signatures.from_picture(str(tmp_path / "a.png"))
    assert kind == "picture" and 340 < w < 420 and 80 < h < 330          # cut to the writing (made smaller, 1200 across)
    page = cairo.ImageSurface(cairo.FORMAT_RGB24, int(w), int(h))
    cr = cairo.Context(page)
    cr.set_source_rgb(1, 1, 1)
    cr.paint()
    signatures.draw(cr, (kind, (w, h), png), "#1B3F9C", int(w), int(h))
    page.flush()
    blue = bytes(page.get_data())[0::4]
    assert blue.count(255) > len(blue) * 0.8 and min(blue) < 0xA8        # white paper is nothing, the ink has its colour
    with pytest.raises(signatures.NoSignature):
        signatures.from_picture(empty)
    cr = cairo.Context(surface)
    cr.set_source_rgb(0.1, 0.1, 0.1)
    for n in range(0, 1600, 30):
        cr.rectangle(n, 0, 15, 1000)
    cr.fill()
    surface.write_to_png(str(tmp_path / "wall.png"))
    with pytest.raises(signatures.NoSignature):
        signatures.from_picture(str(tmp_path / "wall.png"))


def test_a_drawn_signature_stays_lines(tmp_path):
    art = signatures.from_strokes([[(10, 10, 2), (10.2, 10.1, 2), (60, 40, 3)], [(80, 20, 2)], []])
    assert art[0] == "ink" and art[1] == (76.0, 36.0) and [len(s) for s in art[2]] == [2, 1]
    assert signatures.from_strokes([]) is None and signatures.from_strokes([[]]) is None
    path, out = write(tmp_path, "a.pdf", formpdf.Form().done()), str(tmp_path / "b.pdf")
    pv.update_pdf(path, pdfform.changes(pv.pdf_objects(path), [(0, ("sign", "#1C1C1C", ((10, 10, 76, 36),), "", (art, 0)))],
                                        {0: (595, 842)}, DATE), out)
    kinds = [o["stream"]["dict"].get("/Subtype") for o in pv.pdf_objects(out)["qpdf"][1].values() if "stream" in o]
    assert "/Form" in kinds and "/Image" not in kinds
    path = write(tmp_path, "c.pdf", formpdf.ordinary().done())          # in the box to sign in: the next one who opens it sees that
    pv.update_pdf(path, pdfform.changes(pv.pdf_objects(path), [(0, ("sign", "#1C1C1C", ((330, 410, 76, 36),), "", (art, 0)))],
                                        {0: (595, 842)}, DATE), out)
    assert [fields(pdfform.read(doc(p), p))["signature"].covered for p in (path, out)] == [False, True]
    if signatures.have_hand_font():
        assert signatures.from_name("Ann Example")[0] == "path" and signatures.from_name("  ") is None


# ---------------------------------------------------------------- the window --
def key(win, name, state=0):
    """A key as the window gets it; what on_key() says."""
    from gi.repository import Gdk
    event = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
    event.key.keyval, event.key.state, event.key.window = getattr(Gdk, "KEY_" + name), Gdk.ModifierType(state), win.get_window()
    return win.on_key(win, event.key)


def opened(path):
    app = program("kite-preview").make_app()
    app.register(None)
    win = app.new_window([path])
    until(lambda: win.kind == "pdf" and win.pdf_view.layout)
    return app, win, win.pdf_view.layer


def body_fill(files):
    """Through the form by the keyboard, Undo, saving while somebody types, Undo after saving."""
    _app, win, layer = opened(files["form"])
    out = {"first": [key(win, "Tab"), layer.live.field.name], "role": layer.live.entry.get_accessible().get_name()}
    entry = layer.live.entry
    small = entry.get_style_context().get_property("font-size", 0)
    win.pdf_view.set_mode(None, 3.0)
    now = time.monotonic()
    until(lambda: entry.get_style_context().get_property("font-size", 0) > 30 or time.monotonic() - now > 3)     # with the next frame
    out["zoomed"] = [entry.get_style_context().get_property("font-size", 0), small < 30]
    for text in ("A", "An", "Ann", "Ann ", "Ann E", "Ann Ex"):
        entry.set_text(text)
    out["typed"] = list(win.pdf_values().values())
    win.undo()
    out["a word back"] = entry.get_text()
    win.undo()
    out["empty again"] = [entry.get_text(), win.dirty()]
    win.redo()
    win.redo()
    out["redone"] = entry.get_text()
    order = []
    while layer.live is not None:
        order.append(layer.live.field.name)
        if layer.live.field.name == "news":
            layer._press_button(layer.live.field)
        if layer.live.field.name == "colour":
            key(win, "Right")
        if layer.live.field.name == "country":
            key(win, "Down")
        if not layer.step(1):
            break
    out["order"], out["left"] = order, layer.live is None
    win.save()
    layer.focus(0, layer.form(0).groups["text:email"][0])
    layer.live.entry.set_text("while it was saved")
    out["taken"] = win.writing is not None
    until(lambda: win.writing is None)
    out["still to save"] = [win.dirty(), layer.live.entry.get_text()]
    form = pdfform.read(doc(files["form"]), files["form"])
    got = fields(form)
    out["in the file"] = [got["name"].value, got["email"].value, got["news"].value == got["news"].id, got["country"].value, len(form.fields())]
    win.save()
    until(lambda: win.writing is None)
    size = os.path.getsize(files["form"])
    win.undo()
    out["undone after saving"] = [win.dirty(), layer.live.entry.get_text()]
    win.save()
    until(lambda: win.writing is None)
    out["saved again"] = [fields(pdfform.read(doc(files["form"]), files["form"]))["email"].value, abs(os.path.getsize(files["form"]) - size) < 600]
    win.insert_files([files["more"]], 1)
    win.save()
    until(lambda: win.writing is None)
    os.unlink(files["more"])                                # it is not needed any more
    win.rotate_pages(90, [1])
    win.save()
    until(lambda: win.writing is None)
    out["pages added"] = [win.dirty(), [p[0] > p[1] for p in test_print.read(files["form"])]]
    printed = []
    win.print_document(export=files["out"], ended=printed.append)
    until(lambda: printed)
    out["printed"] = [printed[0] is None, "AnnEx" in test_print.read(files["out"])[0][2].replace(" ", "")]
    out["left behind"] = [n for n in os.listdir(os.path.dirname(files["form"])) if n.startswith(".kite")]
    return out


def body_marks(files):
    """Words and a signature put on a page, moved, made larger, taken away; in a box of the form; in a PDF with a password."""
    from gi.repository import Gtk
    import kiteui
    kiteui.ask_text = lambda *_a, **_k: "geheim"
    _app, win, layer = opened(files["locked"])
    layer.write(0, (100, 300))
    view = layer.live.entry
    out = {"nothing yet": [len(win.pdf_annots()), win.dirty()]}
    view.get_buffer().set_text("Some words")
    layer.leave()
    out["words"] = [a[2][3] for a in win.pdf_annots()]
    layer.write(0, (100, 400))
    layer.leave()
    out["no words, no mark"] = len(win.pdf_annots())
    sign = fields(layer.form(0))["signature"]
    layer.place_signature(INK, "#1C1C1C", 0, sign)
    x, y, w, h = win.pdf_annots()[1][2][2][0]
    a = sign.area
    out["in its box"] = a[0] <= x and a[1] <= y and x + w <= a[0] + a[2] and y + h <= a[1] + a[3] and w * h > 0.3 * a[2] * a[3]
    out["proportions"] = round(w / h, 2)
    key(win, "Down")
    key(win, "Right", 1)
    x2, y2, w2, h2 = win.pdf_annots()[1][2][2][0]
    out["moved and larger"] = [round(y2 - y), w2 > w, round(w2 / h2, 2)]
    win.undo()
    win.undo()
    out["back"] = win.pdf_annots()[1][2][2][0] == (x, y, w, h)
    layer.choose(1)
    key(win, "Delete")
    out["deleted"] = len(win.pdf_annots())
    win.undo()
    win.save()
    until(lambda: win.writing is None)
    out["locked still"] = subprocess.run(["qpdf", "--check", files["locked"]], capture_output=True).returncode != 0
    kinds = [m.annot.get_annot_type().value_nick for m in doc(files["locked"], "geheim").get_page(0).get_annot_mapping()]
    out["in the file"] = sorted(k for k in kinds if k in ("free-text", "stamp"))
    layer.choose(1)
    key(win, "Left")
    out["moved after saving"] = win.dirty()
    out["left behind"] = [n for n in os.listdir(os.path.dirname(files["locked"])) if n.startswith(".kite")]
    assert Gtk
    return out


def body_signed(files):
    """A PDF that somebody signed: said at the top, asked before it is written over."""
    _app, win, layer = opened(files["signed"])
    until(lambda: win.notices)
    out = {"said": win.notices["signed"]}
    field = fields(layer.form(0))["email"]
    layer.fill(field, "x")
    out["warned"] = "breaks" in win.notices
    asked = []
    win.ask_break = lambda: asked.append(1) or "cancel"
    before = os.path.getsize(files["signed"])
    win.save()
    out["cancel"] = [win.writing is None, os.path.getsize(files["signed"]) == before, win.dirty()]
    win.ask_break = lambda: asked.append(1) or "break"
    win.save()
    until(lambda: win.writing is None)
    until(lambda: "added" in win.notices.get("signed", ""))
    out["asked"] = len(asked)
    out["saved"] = [win.dirty(), "breaks" in win.notices]
    return out


def body_forbidden(files):
    _app, win, layer = opened(files["none"])
    said = []
    win.say = lambda text, stay=False: said.append(text)
    out = {"notice": win.notices.get("form", "")}
    layer.click(0, fields(layer.form(0))["name"], (0, 0))
    layer.write(0, (10, 10))
    win.sign()
    out.update(said=len(said), live=layer.live is None, dirty=win.dirty(), button=win.sign_button.get_sensitive())
    return out


def check(name, got):
    print(name, got)
    if name == "fill":
        assert got["first"] == [True, "name"] and got["role"] == "Your full name", got
        assert got["zoomed"] == [36.0, True], got                       # 12 points at 3 pixels each
        assert got["typed"] == ["Ann Ex"] and got["a word back"] == "Ann " and got["empty again"] == ["", False] and got["redone"] == "Ann Ex", got
        assert got["order"] == ["name", "email", "code", "remarks", "secret", "auto", "news", "terms", "colour", "country", "city",
                                "languages", "signature"] and got["left"], got
        assert got["taken"] and got["still to save"] == [True, "while it was saved"], got
        assert got["in the file"] == ["Ann Ex", "a@example.org", True, 2, 17], got
        assert got["undone after saving"] == [True, "a@example.org"] and got["saved again"] == ["a@example.org", True], got
        assert got["pages added"] == [False, [False, True]], got
        assert got["printed"] == [True, True] and got["left behind"] == [], got
    elif name == "marks":
        assert got["nothing yet"] == [0, False] and got["words"] == ["Some words"] and got["no words, no mark"] == 1, got
        assert got["in its box"] and got["proportions"] == 2.5 and got["moved and larger"] == [2, True, 2.5] and got["back"], got
        assert got["deleted"] == 1 and got["locked still"] and got["in the file"] == ["free-text", "stamp"], got
        assert got["moved after saving"] and got["left behind"] == [], got
    elif name == "signed":
        assert got["said"].startswith("Signed by Ann Example, and not changed") and got["warned"] and got["cancel"] == [True, True, True], got
        assert got["asked"] == 2 and got["saved"] == [False, False], got
    elif name == "forbidden":
        assert "does not allow" in got["notice"] and got["said"] == 3 and got["live"] and not got["dirty"] and not got["button"], got


def made(folder):
    os.makedirs(folder, exist_ok=True)
    form = formpdf.ordinary().done()
    files = {"form": write(folder, "form.pdf", form), "signed": write(folder, "signed.pdf", formpdf.signed()),
             "locked": os.path.join(folder, "locked.pdf"), "none": os.path.join(folder, "none.pdf"), "out": os.path.join(folder, "out.pdf"),
             "more": write(folder, "more.pdf", form)}
    subprocess.run(["qpdf", "--encrypt", "geheim", "own", "256", "--", files["form"], files["locked"]], check=True)
    subprocess.run(["qpdf", "--encrypt", "", "own", "256", "--form=n", "--annotate=n", "--", files["form"], files["none"]], check=True)
    return files


@pytest.mark.parametrize("name", ["fill", "marks", "signed", "forbidden"])
def test_in_the_window(tmp_path, name):
    pytest.importorskip("cryptography")
    files = made(str(tmp_path / "files"))
    check(name, test_print.in_a_window(name, tmp_path, here=__file__, **files))


if __name__ == "__main__":
    if sys.argv[1] == "all":
        for name in sys.argv[2:] or ("fill", "marks", "signed", "forbidden"):
            folder = "/tmp/forms-%s-%d" % (name, time.time())
            check(name, globals()["body_" + name](made(folder)))
            shutil.rmtree(folder)
    else:
        test_print.answer(globals()["body_" + sys.argv[1]], sys.argv[2], sys.argv[3])
