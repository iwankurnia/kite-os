"""Preview: kinds, settings, export choices, crop and resize maths, colour,
edit history, PDF page list and coordinates, search order and EXIF (no GTK)."""
import configparser
import os
import struct
import sys

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
PKG = os.path.join(ROOT, "packages", "kite-shell")
sys.path.insert(0, os.path.join(PKG, "usr", "lib", "kite", "apps"))
from kiteapps import preview as pv  # noqa: E402


# ---------------------------------------------------------------- kinds --
def test_kind_by_content_then_extension(tmp_path):
    pdf = tmp_path / "scan.png"
    pdf.write_bytes(b"%PDF-1.7\n...")
    assert pv.kind_of(str(pdf)) == "pdf"                   # the bytes win over the name
    png = tmp_path / "x.pdf"
    png.write_bytes(b"\x89PNG\r\n\x1a\n....")
    assert pv.kind_of(str(png)) == "image"
    webp = tmp_path / "w.bin"
    webp.write_bytes(b"RIFF\x00\x00\x00\x00WEBPVP8 ")
    assert pv.kind_of(str(webp)) == "image"
    junk = tmp_path / "a.svg"
    junk.write_bytes(b"<svg xmlns='http://www.w3.org/2000/svg'/>")
    assert pv.kind_of(str(junk)) == "image"                # by extension
    assert pv.kind_of(str(tmp_path / "notes.txt"), head=b"hello") is None
    assert pv.kind_of(str(tmp_path / "missing.pdf")) == "pdf"


def test_siblings(tmp_path):
    for n in ("b.png", "a.jpg", "c.txt", "doc.pdf"):
        (tmp_path / n).write_bytes(b"x")
    got = [os.path.basename(p) for p in pv.siblings(str(tmp_path / "b.png"), "image")]
    assert got == ["a.jpg", "b.png"]
    assert pv.siblings(str(tmp_path / "doc.pdf"), "pdf") == [str(tmp_path / "doc.pdf")]
    odd = tmp_path / "picture.weird"
    odd.write_bytes(b"x")
    assert pv.siblings(str(odd), "image")[-1] == str(odd)   # an unusual name is still shown


def test_desktop_file_and_defaults_agree():
    entry = configparser.ConfigParser(interpolation=None)
    entry.read(os.path.join(PKG, "usr", "share", "applications", "kite-preview.desktop"))
    d = entry["Desktop Entry"]
    assert d["Name"] == "Preview"
    assert d["Exec"].startswith("kite-preview ")
    assert set(filter(None, d["MimeType"].split(";"))) == set(pv.MIME_TYPES)
    with open(os.path.join(PKG, "etc", "xdg", "mimeapps.list"), encoding="utf-8") as f:
        lines = [ln.strip() for ln in f if "=" in ln]
    defaults = dict(ln.split("=", 1) for ln in lines)
    for mime in pv.MIME_TYPES:
        assert defaults.get(mime) == "kite-preview.desktop", mime
    assert "kite-images.desktop" not in defaults.values()
    assert not os.path.exists(os.path.join(PKG, "usr", "share", "applications", "kite-images.desktop"))


def test_launchers():
    with open(os.path.join(PKG, "usr", "bin", "kite-preview"), encoding="utf-8") as f:
        text = f.read()
    assert text.startswith("#!") and "/usr/lib/kite/apps/kite-preview" in text
    with open(os.path.join(PKG, "usr", "bin", "kite-images"), encoding="utf-8") as f:
        assert "kite-preview" in f.read()                  # old name kept for scripts and pins


def test_packages():
    """Poppler's typelib (PDFs), the WebP loader and qpdf are on the ISO and
    kite-shell depends on them; the old Image Viewer is gone from the app host."""
    with open(os.path.join(PKG, "DEBIAN", "control"), encoding="utf-8") as f:
        control = f.read()
    depends = control.split("Depends:", 1)[1].split("\nRecommends:", 1)[0]
    with open(os.path.join(ROOT, "live", "config", "package-lists", "kite-desktop.list.chroot"),
              encoding="utf-8") as f:
        listed = {ln.strip() for ln in f if ln.strip() and not ln.startswith("#")}
    for pkg in ("gir1.2-poppler-0.18", "webp-pixbuf-loader", "qpdf"):
        assert pkg in depends and pkg in listed, pkg
    from kiteapps import apphost
    assert "images" not in apphost.APPS
    assert not os.path.exists(os.path.join(PKG, "usr", "lib", "kite", "apps", "kite-images"))


# ------------------------------------------------------------- settings --
def test_settings_clean_and_round_trip(tmp_path):
    path = str(tmp_path / "preview.json")
    assert pv.load_settings(path) == pv.DEFAULTS
    bad = {"sidebar": "yes", "jpeg_quality": 5, "export_format": "gif", "markup_colour": "#123456",
           "markup_width": 3, "slideshow_seconds": 7, "extra": 1, "inspector": True}
    clean = pv.clean_settings(bad)
    assert clean == dict(pv.DEFAULTS, inspector=True)
    s = dict(pv.DEFAULTS, export_format="jpeg", jpeg_quality=75, markup_colour="#30A46C", markup_width=8)
    pv.save_settings(s, path)
    assert pv.load_settings(path) == s
    assert pv.clean_settings(None) == pv.DEFAULTS
    assert pv.clean_settings({"jpeg_quality": True})["jpeg_quality"] == 90   # a bool is not a number


def test_hex_to_rgb():
    assert pv.hex_to_rgb("#FF8000") == (1.0, 128 / 255.0, 0.0)


# --------------------------------------------------------------- export --
def test_export_formats():
    writable = {"png", "jpeg", "tiff", "bmp", "ico"}
    assert pv.export_formats("image", writable) == ["png", "jpeg", "tiff", "bmp", "pdf"]
    assert "webp" in pv.export_formats("image", writable | {"webp"})
    assert pv.export_formats("pdf", writable) == ["pdf", "png", "jpeg"]


def test_names_and_options():
    assert pv.with_extension("/p/photo.jpeg", "jpeg") == "/p/photo.jpeg"
    assert pv.with_extension("/p/photo.jpeg", "png") == "/p/photo.png"
    assert pv.with_extension("/p/report.pdf", "jpeg") == "/p/report.jpg"
    assert pv.format_of_path("A.TIFF") == "tiff"
    assert pv.format_of_path("a.gif") is None
    assert pv.saver_options("jpeg", 85) == (["quality"], ["85"])
    assert pv.saver_options("jpeg", 500) == (["quality"], ["100"])
    assert pv.saver_options("bmp", 85) == ([], [])
    assert pv.needs_flatten("jpeg", True) and not pv.needs_flatten("png", True)
    assert not pv.needs_flatten("jpeg", False)


def test_save_in_place():
    w = {"png", "jpeg"}
    assert pv.can_save_in_place("/a/b.png", "image", w)
    assert not pv.can_save_in_place("/a/b.gif", "image", w)        # GIF: Save becomes Export
    assert not pv.can_save_in_place("/a/b.webp", "image", w)       # no WebP saver here
    assert pv.can_save_in_place("/a/b.pdf", "pdf", w)


# ----------------------------------------------------------------- crop --
def test_rects():
    assert pv.normalise_rect(10, 20, 4, 2) == (4, 2, 6, 18)
    assert pv.clamp_rect((-5, -5, 20, 20), 10, 8) == (0, 0, 10, 8)
    assert pv.clamp_rect((12, 3, 5, 5), 10, 8) == (10, 3, 0, 5)
    assert not pv.rect_usable(pv.clamp_rect((12, 3, 5, 5), 10, 8))
    assert pv.rect_usable((0, 0, 2, 2)) and not pv.rect_usable(None)


def test_view_image_round_trip():
    x, y = pv.view_to_image(110, 70, 0.5, 10, 20)
    assert (x, y) == (200, 100)
    assert pv.image_to_view(x, y, 0.5, 10, 20) == (110, 70)


def test_handles():
    r = (100, 100, 200, 100)
    assert pv.handle_at(r, 100, 100, 6) == "nw"
    assert pv.handle_at(r, 302, 199, 6) == "se"
    assert pv.handle_at(r, 200, 100, 6) == "n"
    assert pv.handle_at(r, 200, 150, 6) == "move"
    assert pv.handle_at(r, 20, 20, 6) is None


def test_drag_handle_stays_inside():
    r = (10, 10, 50, 40)
    assert pv.drag_handle(r, "move", 1000, 1000, 100, 80) == (50, 40, 50, 40)
    assert pv.drag_handle(r, "se", 5, 5, 100, 80) == (10, 10, 55, 45)
    assert pv.drag_handle(r, "nw", -100, -100, 100, 80) == (0, 0, 60, 50)
    x, y, w, h = pv.drag_handle(r, "w", 500, 0, 100, 80)
    assert w >= 1 and x + w == 60                           # the right edge stays put


# --------------------------------------------------------------- resize --
def test_resize():
    assert pv.resize_dims(4000, 3000, new_w=1000) == (1000, 750)
    assert pv.resize_dims(4000, 3000, new_h=300) == (400, 300)
    assert pv.resize_dims(4000, 3000, new_w=1000, keep=False) == (1000, 3000)
    assert pv.resize_dims(3, 3, new_w=0) == (1, 1)
    assert pv.percent_dims(4000, 3000, 25) == (1000, 750)
    assert pv.fit_into(4000, 3000, 1920, 1080) == (1440, 1080)
    assert pv.fit_into(800, 600, 1920, 1080) == (800, 600)  # never made bigger


# --------------------------------------------------------------- colour --
def test_adjust():
    assert pv.adjust_is_identity(pv.ADJUST_NONE)
    assert pv.adjust_lut(0, 0) == list(range(256))
    brighter = pv.adjust_lut(1, 0)
    assert brighter[64] == 128 and brighter[200] == 255
    flat = pv.adjust_lut(0, -1)
    assert flat[0] == flat[255] == 128
    assert pv.apply_adjust_rgb((200, 100, 50), (0, 0, -1))[0] == pv.apply_adjust_rgb((200, 100, 50), (0, 0, -1))[2]
    r, g, b = pv.apply_adjust_rgb((200, 100, 50), (0, 0, 0.5))
    assert r > 200 and b < 50                                # more colourful
    assert pv.apply_adjust_rgb((10, 20, 30), pv.ADJUST_NONE) == (10, 20, 30)


# --------------------------------------------------------------- markup --
def test_markup_geometry():
    (ax, ay), (bx, by) = pv.arrow_head(0, 0, 100, 0, 4)
    assert ax < 100 and bx < 100 and ay == -by               # symmetric about the line
    shape = pv.make_shape("rect", [(10, 10), (50, 30)], "#E5484D", 4)
    assert pv.shape_bounds(shape) == (8, 8, 44, 24)
    text = pv.make_shape("text", [(0, 0)], "#000000", 0, text="Hello", size=20)
    assert pv.shape_bounds(text)[2] >= 50
    assert pv.simplify_stroke([(0, 0), (0.2, 0.2), (5, 5), (5.1, 5)]) == [(0, 0), (5, 5), (5.1, 5)]


# -------------------------------------------------------------- editing --
def test_steps():
    steps = [("shape", "s1"), ("rotate", 90), ("shape", "s2"), ("crop", 0, 0, 10, 20), ("shape", "s3")]
    assert pv.size_after(400, 300, steps) == (10, 20)
    assert pv.size_after(400, 300, [("rotate", 90)]) == (300, 400)
    assert pv.size_after(400, 300, [("rotate", 180), ("resize", 40, 30)]) == (40, 30)
    segments, tail = pv.split_steps(steps)
    assert segments == [(["s1"], ("rotate", 90)), (["s2"], ("crop", 0, 0, 10, 20))]
    assert tail == ["s3"]


def test_history():
    h = pv.History(())
    assert not h.dirty and not h.can_undo
    h.push((1,))
    h.push((1,))                                            # no change, no step
    h.push((1, 2))
    assert h.dirty and h.can_undo
    assert h.undo() == (1,)
    assert h.can_redo
    assert h.redo() == (1, 2)
    h.mark_saved()
    assert not h.dirty
    h.undo()
    assert h.dirty
    h.push((9,))
    assert not h.can_redo                                   # a new edit drops the redo list
    h.reset(())
    assert not h.can_undo and not h.dirty


# ------------------------------------------------------------ PDF pages --
def test_page_list():
    p = pv.pages_identity(4)
    assert pv.pages_unchanged(p, 4)
    moved = pv.pages_move(p, [0], 3)
    assert [i for _s, i, _r in moved] == [1, 2, 0, 3]
    moved = pv.pages_move(p, [3], 0)
    assert [i for _s, i, _r in moved] == [3, 0, 1, 2]
    moved = pv.pages_move(p, [1, 2], 4)
    assert [i for _s, i, _r in moved] == [0, 3, 1, 2]
    assert not pv.pages_unchanged(moved, 4)
    assert pv.pages_move(p, [9], 0) == p
    gone = pv.pages_delete(p, [1, 3])
    assert gone == ((0, 0, 0), (0, 2, 0))
    turned = pv.pages_rotate(p, [0], 90)
    assert turned[0] == (0, 0, 90) and pv.pages_rotate(turned, [0], -90) == p
    assert pv.pages_rotate(turned, [0], 270)[0] == (0, 0, 0)
    merged = pv.pages_insert(p, 2, 1, 2)
    assert merged[2:4] == ((1, 0, 0), (1, 1, 0)) and len(merged) == 6
    assert pv.pages_insert(p, 99, 1, 1)[-1] == (1, 0, 0)
    assert pv.rotated_size(100, 200, 90) == (200, 100)
    assert pv.page_rotation_total(270, 180) == 90


def test_turned_page_points():
    w, h = 600, 800
    for r in (0, 90, 180, 270):
        for x, y in ((0, 0), (600, 0), (123, 456)):
            X, Y = pv.rotate_point(x, y, r, w, h)
            assert pv.unrotate_point(X, Y, r, w, h) == (x, y)
    assert pv.rotate_point(0, 0, 90, w, h) == (800, 0)         # top left goes to the top right
    assert pv.rotate_point(0, 0, 270, w, h) == (0, 600)        # ... or to the bottom left


def test_qpdf_command():
    assert pv.page_ranges([1, 2, 3, 5, 7, 8]) == "1-3,5,7-8"
    assert pv.page_ranges([]) == ""
    pages = ((0, 0, 0), (0, 1, 90), (0, 2, 90), (1, 0, 0), (0, 4, 180))
    assert pv.qpdf_args(pages, ["/a.pdf", "/b.pdf"], "/out.pdf") == [
        "qpdf", "--rotate=+90:2-3", "--rotate=+180:5", "--empty", "--pages",
        "/a.pdf", "1-3", "/b.pdf", "1", "/a.pdf", "5", "--", "/out.pdf"]
    back = ((0, 2, 0), (0, 0, 0), (0, 1, 0))
    assert pv.qpdf_args(back, ["/a.pdf"], "/o.pdf")[3:6] == ["/a.pdf", "3,1,2", "--"]


def _qpdf_info():
    """qpdf --json=2 of a two-page file: page 1 has its own MediaBox and no
    annotations, page 2 inherits a MediaBox from the page tree and keeps its
    annotations in an array object of its own."""
    return {"pages": [{"object": "3 0 R"}, {"object": "4 0 R"}],
            "qpdf": [{"jsonversion": 2, "maxobjectid": 9},
                     {"obj:2 0 R": {"value": {"/Type": "/Pages", "/Kids": ["3 0 R", "4 0 R"],
                                              "/MediaBox": [10, 20, 622, 812]}},
                      "obj:3 0 R": {"value": {"/Type": "/Page", "/Parent": "2 0 R",
                                              "/MediaBox": [0, 0, 612, 792]}},
                      "obj:4 0 R": {"value": {"/Type": "/Page", "/Parent": "2 0 R", "/Annots": "8 0 R"}},
                      "obj:8 0 R": {"value": ["7 0 R"]}}]}


def test_annotations_by_qpdf_json():
    """Highlights and notes become real PDF annotations: new objects after
    the highest one, page /Annots extended (in place or in its own array),
    coordinates moved from Poppler's top-left to the file's bottom-left."""
    marks = [(0, ("highlight", "#FFD54A", [(72, 100, 200, 12), (72, 114, 120, 12)], "")),
             (0, ("note", "#FFD54A", [(300, 50)], "Check this")),
             (1, ("strike", "#E5484D", [(10, 10, 50, 10)], ""))]
    up = pv.annot_update(_qpdf_info(), marks, {0: 792, 1: 792}, "D:20261203100000Z")
    head, objs = up["qpdf"]
    assert head["maxobjectid"] == 12 and head["jsonversion"] == 2
    hl = objs["obj:10 0 R"]["value"]
    assert hl["/Subtype"] == "/Highlight" and hl["/P"] == "3 0 R" and hl["/F"] == 4
    assert hl["/QuadPoints"][:8] == [72, 692, 272, 692, 72, 680, 272, 680]
    assert hl["/Rect"] == [72, 666, 272, 692]
    assert hl["/C"] == [round(v, 4) for v in pv.hex_to_rgb("#FFD54A")]
    note = objs["obj:11 0 R"]["value"]
    assert note["/Subtype"] == "/Text" and note["/Contents"] == "u:Check this"
    assert note["/Rect"] == [300, 724, 318, 742] and note["/Open"] is False
    assert objs["obj:3 0 R"]["value"]["/Annots"] == ["10 0 R", "11 0 R"]
    assert objs["obj:3 0 R"]["value"]["/MediaBox"] == [0, 0, 612, 792]    # the rest of the page kept
    st = objs["obj:12 0 R"]["value"]
    assert st["/Subtype"] == "/StrikeOut" and st["/QuadPoints"][:2] == [20, 792 - 10 + 20]   # inherited box origin
    assert objs["obj:8 0 R"]["value"] == ["7 0 R", "12 0 R"]              # the page's own array object
    assert "obj:4 0 R" not in objs


def test_annotation_kinds_and_dates():
    import pytest
    with pytest.raises(ValueError):
        pv.annot_objects("scribble", "#000000", [], "", "3 0 R", 792, (0, 0), "D:1")
    assert pv.pdf_date(0) == "D:19700101000000Z"
    assert pv.page_box_origin({}, "3 0 R") == (0.0, 0.0)
    both = {"obj:3 0 R": {"value": {"/MediaBox": [0, 0, 10, 10], "/CropBox": [5, 6, 9, 9]}}}
    assert pv.page_box_origin(both, "3 0 R") == (5.0, 6.0)              # the visible box wins


def test_pdf_coordinates():
    # a word 100 pt from the left and 50 pt from the top of an A4 page
    assert pv.pdf_to_view(100, 782, 160, 792, 842, 2.0) == (200, 100, 120, 20)
    assert pv.view_to_pdf(200, 100, 120, 20, 842, 2.0) == (100, 782, 160, 792)
    (ul, ur, ll, lr), = pv.quads_for([(100, 50, 60, 10)], 842)
    assert ul == (100, 792) and ur == (160, 792) and ll == (100, 782) and lr == (160, 782)


def test_merge_line_rects():
    words = [(10, 100, 30, 12), (45, 100.5, 40, 12), (10, 120, 50, 12)]
    lines = pv.merge_line_rects(words)
    assert len(lines) == 2
    assert lines[0][0] == 10 and lines[0][0] + lines[0][2] == 85


def test_search_order_and_steps():
    assert pv.search_order(5, 3) == [3, 4, 0, 1, 2]
    assert pv.search_order(0, 0) == []
    assert pv.search_order(3, 99) == [2, 0, 1]
    assert pv.step_hit(4, 5, 1) == 0
    assert pv.step_hit(0, 5, -1) == 4
    assert pv.step_hit(-1, 5, -1) == 4
    assert pv.step_hit(0, 0, 1) == -1


def test_open_failure_is_short_and_path_free():
    damaged = pv.open_failure("Error interpreting JPEG image file (Not a JPEG file: starts with 0x00 0x01)")
    assert damaged == "The file is damaged or incomplete."
    assert pv.open_failure("Failed to open file “/home/kite/x.png”: Permission denied") == \
        "You are not allowed to read it."
    assert pv.open_failure("Couldn’t recognize the image file format for file “/a/b.xyz”") == \
        "The file is damaged or incomplete."
    assert pv.open_failure("Unrecognized image file format") == "It is not a kind of picture Preview can read."
    assert pv.open_failure("", exists=False) == "The file is no longer there."
    assert pv.open_failure("whatever", readable=False) == "You are not allowed to read it."
    for reason in (damaged, pv.open_failure("Unrecognized image file format")):
        assert "/" not in reason


def test_header_subtitle_drops_the_size_first():
    bits = [("1 of 8", 1), ("1600 × 1000", 3), ("61 KB", 2), ("Edited", 0)]
    assert pv.header_subtitle(bits, 80) == "1 of 8  ·  1600 × 1000  ·  61 KB  ·  Edited"
    assert pv.header_subtitle(bits, 30) == "1 of 8  ·  61 KB  ·  Edited"
    assert pv.header_subtitle(bits, 18) == "1 of 8  ·  Edited"
    assert pv.header_subtitle(bits, 7) == "Edited"
    assert pv.header_subtitle(bits, 2) == ""
    assert pv.header_subtitle([("", 1), ("A", 2)], 10) == "A"


def test_page_sizes():
    assert pv.describe_page_size(595, 842) == "A4 (210 × 297 mm)"
    assert pv.describe_page_size(792, 612) == "Letter, landscape (279 × 216 mm)"
    assert pv.describe_page_size(300, 300) == "106 × 106 mm"


# ----------------------------------------------------------------- EXIF --
def _exif_jpeg():
    """A tiny JPEG header with an EXIF block: make, model, orientation, the
    EXIF IFD (exposure 1/125, f/2.8, ISO 200, focal 4.2 mm, taken) and GPS."""
    e = "<"
    entries0, entries1, gps = [], [], []
    data = bytearray()

    def ifd(entries, start):
        # 2 + 12n + 4 bytes; values that do not fit go after it
        head = struct.pack(e + "H", len(entries))
        extra = bytearray()
        body = bytearray()
        offset = start + 2 + 12 * len(entries) + 4
        for tag, typ, count, value in entries:
            if isinstance(value, bytes) and len(value) > 4:
                body += struct.pack(e + "HHII", tag, typ, count, offset + len(extra))
                extra += value
            else:
                v = value if isinstance(value, bytes) else struct.pack(e + "I", value)
                body += struct.pack(e + "HHI", tag, typ, count) + v.ljust(4, b"\x00")
        return head + body + struct.pack(e + "I", 0) + extra

    rat = lambda n, d: struct.pack(e + "II", n, d)  # noqa: E731
    # IFD0 at 8; EXIF IFD at 200; GPS IFD at 400
    entries0 = [(0x010F, 2, 6, b"Canon\x00"), (0x0110, 2, 12, b"Canon EOS R\x00"),
                (0x0112, 3, 1, struct.pack(e + "H", 6)), (0x8769, 4, 1, 200), (0x8825, 4, 1, 400)]
    entries1 = [(0x829A, 5, 1, rat(1, 125)), (0x829D, 5, 1, rat(28, 10)), (0x8827, 3, 1, struct.pack(e + "H", 200)),
                (0x920A, 5, 1, rat(42, 10)), (0x9003, 2, 20, b"2026:11:30 14:05:09\x00"),
                (0x9209, 3, 1, struct.pack(e + "H", 0))]
    gps = [(1, 2, 2, b"S\x00"), (2, 5, 3, rat(6, 1) + rat(12, 1) + rat(0, 1)),
           (3, 2, 2, b"E\x00"), (4, 5, 3, rat(106, 1) + rat(49, 1) + rat(30, 1))]
    tiff = bytearray(b"II*\x00" + struct.pack(e + "I", 8))
    tiff += ifd(entries0, 8)
    tiff = tiff.ljust(200, b"\x00") + ifd(entries1, 200)
    tiff = tiff.ljust(400, b"\x00") + ifd(gps, 400)
    app1 = b"Exif\x00\x00" + bytes(tiff)
    data += b"\xff\xd8" + b"\xff\xe1" + struct.pack(">H", len(app1) + 2) + app1 + b"\xff\xd9"
    return bytes(data)


def test_exif(tmp_path):
    jpg = tmp_path / "photo.jpg"
    jpg.write_bytes(_exif_jpeg())
    exif = pv.read_exif(str(jpg))
    assert exif["make"] == "Canon" and exif["orientation"] == [6]
    rows = dict(pv.describe_exif(exif))
    assert rows["Camera"] == "Canon EOS R"                   # the make is not said twice
    assert rows["Exposure"] == "1/125 s"
    assert rows["Aperture"] == "f/2.8"
    assert rows["ISO"] == "200"
    assert rows["Focal length"] == "4.2 mm"
    assert rows["Taken"] == "30 November 2026, 14:05"
    assert rows["Flash"] == "Did not fire"
    assert rows["Location"] == "-6.20000, 106.82500"


def test_exif_bad_files(tmp_path):
    for name, data in (("a.jpg", b"\xff\xd8\xff\xe1\x00"), ("b.png", b"\x89PNG"), ("c.jpg", b""),
                       ("d.tif", b"II*\x00\xff\xff\xff\xff")):
        p = tmp_path / name
        p.write_bytes(data)
        assert pv.read_exif(str(p)) == {}
    assert pv.read_exif(str(tmp_path / "missing.jpg")) == {}
    assert pv.describe_exif({}) == []
