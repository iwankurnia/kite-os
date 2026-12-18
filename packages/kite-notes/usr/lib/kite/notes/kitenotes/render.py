"""Drawing a page with cairo: the canvas, the page pictures in the side
column, PNG export and (vector) PDF export all draw through draw_page, so a
page looks the same everywhere.

Coordinates: the caller translates cairo to the page's top-left corner and
passes SCALE, device units per millimetre (pixels on screen, points in a
PDF: 72 / 25.4). Page items are in model.UNIT (hundredths of a millimetre).

Layers, bottom to top: paper colour, the imported PDF page, the pattern,
pictures, highlighter (all highlighter strokes of the page as one layer, so
where two overlap the colour does not get darker), typed text, ink. Within
a layer, items keep their order on the page.
"""
import math
import os

import cairo
import gi

gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Pango, PangoCairo  # noqa: E402

from . import model  # noqa: E402

PT_MM = 25.4 / 72                       # one typographic point in millimetres
HIGHLIGHTER_ALPHA = 0.38
FONT = "Inter"
LINE_MM = 8.0                           # lined paper: line spacing
TOP_MM = 30.0                           # lined paper: first line
MARGIN_MM = 25.0                        # lined paper: the red margin
GRID_MM = 5.0
CORNER_MM = 3.0                         # samples further apart than this are corners (snapped shapes)
TEXT_SIZES = (110, 140, 200, 280)       # pt x 10: Normal, Large, Heading, Title

_main = {"pixbufs": {}, "pdfs": {}}
_threads = __import__("threading").local()


def _caches():
    """Pictures and PDFs opened once per thread: Poppler documents must not be
    shared with the export thread (not thread-safe)."""
    import threading
    if threading.current_thread() is threading.main_thread():
        return _main
    if not hasattr(_threads, "caches"):
        _threads.caches = {"pixbufs": {}, "pdfs": {}}
    return _threads.caches


def hex_rgb(colour, default=(0, 0, 0)):
    try:
        c = colour.lstrip("#")
        return tuple(int(c[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except (AttributeError, ValueError):
        return default


def is_dark(colour):
    r, g, b = hex_rgb(colour, (1, 1, 1))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b < 0.45


def width_factor(p):
    """How pressure changes a pen's width: half the width at the lightest
    touch, the nominal width at half pressure, 1.4 x at full."""
    return 0.5 + 0.9 * (p / model.PRESSURE_MAX)


# ------------------------------------------------------------- pieces --
def draw_pattern(cr, pattern, w_mm, h_mm, scale, paper_colour="#ffffff"):
    dark = is_dark(paper_colour)
    line = max(0.6, 0.15 * scale)
    cr.save()
    cr.set_line_width(line)
    if pattern == "lined":
        cr.set_source_rgba(*((0.55, 0.62, 0.72, 0.45) if dark else (0.70, 0.79, 0.90, 0.85)))
        y = TOP_MM
        while y < h_mm - 6:
            cr.move_to(0, y * scale)
            cr.line_to(w_mm * scale, y * scale)
            y += LINE_MM
        cr.stroke()
        cr.set_source_rgba(*((0.85, 0.45, 0.45, 0.45) if dark else (0.93, 0.62, 0.62, 0.85)))
        cr.move_to(MARGIN_MM * scale, 0)
        cr.line_to(MARGIN_MM * scale, h_mm * scale)
        cr.stroke()
    elif pattern == "grid":
        cr.set_source_rgba(*((0.55, 0.60, 0.68, 0.35) if dark else (0.75, 0.80, 0.87, 0.75)))
        x = GRID_MM
        while x < w_mm:
            cr.move_to(x * scale, 0)
            cr.line_to(x * scale, h_mm * scale)
            x += GRID_MM
        y = GRID_MM
        while y < h_mm:
            cr.move_to(0, y * scale)
            cr.line_to(w_mm * scale, y * scale)
            y += GRID_MM
        cr.stroke()
    elif pattern == "dotted":
        cr.set_source_rgba(*((0.65, 0.68, 0.74, 0.6) if dark else (0.55, 0.60, 0.68, 0.75)))
        r = max(0.5, 0.28 * scale)
        y = GRID_MM
        while y < h_mm:
            x = GRID_MM
            while x < w_mm:
                cr.new_sub_path()       # or cairo joins each dot to the last with a sliver
                cr.arc(x * scale, y * scale, r, 0, 2 * math.pi)
                cr.close_path()
                x += GRID_MM
            y += GRID_MM
        cr.fill()
    cr.restore()


def pdf_document(path, opener=None):
    """An imported PDF, opened once (Poppler). An encrypted one (.enc) is
    opened from OPENER's bytes in memory: its plain form never touches the
    disk."""
    _pdfs = _caches()["pdfs"]
    doc = _pdfs.get(path)
    if doc is None and os.path.exists(path):
        data = None
        if path.endswith(".enc"):
            data = opener() if opener else None
            if data is None:
                return None             # locked: try again once it is open
        try:
            gi.require_version("Poppler", "0.18")
            from gi.repository import Gio, GLib, Poppler
            if data is not None:
                doc = Poppler.Document.new_from_bytes(GLib.Bytes.new(data), None)
            else:
                doc = Poppler.Document.new_from_gfile(Gio.File.new_for_path(path), None, None)
        except Exception:               # noqa: BLE001  (a damaged PDF draws as an empty page)
            doc = None
        _pdfs[path] = doc
    return doc


def draw_pdf_page(cr, path, index, scale, opener=None):
    doc = pdf_document(path, opener)
    if doc is None or not 0 <= index < doc.get_n_pages():
        return False
    page = doc.get_page(index)
    cr.save()
    k = scale * PT_MM
    cr.scale(k, k)
    page.render(cr)
    cr.restore()
    return True


def pixbuf(path, opener=None):
    _pixbufs = _caches()["pixbufs"]
    pb = _pixbufs.get(path)
    if pb is None and os.path.exists(path):
        data = None
        if path.endswith(".enc"):
            data = opener() if opener else None
            if data is None:
                return None             # locked: try again once it is open
        try:
            gi.require_version("GdkPixbuf", "2.0")
            from gi.repository import GdkPixbuf
            if data is not None:        # an encrypted picture: decoded in memory
                loader = GdkPixbuf.PixbufLoader()
                loader.write(data)
                loader.close()
                pb = loader.get_pixbuf()
            else:
                pb = GdkPixbuf.Pixbuf.new_from_file(path)
            pb = pb.apply_embedded_orientation() or pb
        except Exception:               # noqa: BLE001  (an unreadable picture draws as a grey box)
            pb = None
        _pixbufs[path] = pb
    return pb


def forget_caches():
    _main["pixbufs"].clear()
    _main["pdfs"].clear()


def draw_image(cr, nb, item, scale):
    k = scale / model.UNIT
    x, y, w, h = item.get("x", 0) * k, item.get("y", 0) * k, item.get("w", 1) * k, item.get("h", 1) * k
    asset = item.get("asset", "")
    pb = pixbuf(nb.asset_path(asset), lambda: nb.asset_bytes(asset)) if nb else None
    cr.save()
    if pb is None or pb.get_width() < 1 or pb.get_height() < 1:
        cr.set_source_rgba(0.5, 0.55, 0.6, 0.25)
        cr.rectangle(x, y, w, h)
        cr.fill()
    else:
        gi.require_version("Gdk", "3.0")
        from gi.repository import Gdk
        cr.rectangle(x, y, w, h)
        cr.clip()
        cr.translate(x, y)
        cr.scale(w / pb.get_width(), h / pb.get_height())
        Gdk.cairo_set_source_pixbuf(cr, pb, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_GOOD)
        cr.paint()
    cr.restore()


def text_layout(cr, item, scale):
    layout = PangoCairo.create_layout(cr)
    desc = Pango.FontDescription(FONT)
    desc.set_absolute_size(item.get("size", 120) / 10 * PT_MM * scale * Pango.SCALE)
    desc.set_weight(Pango.Weight.BOLD if item.get("bold") else Pango.Weight.NORMAL)
    layout.set_font_description(desc)
    layout.set_width(int(max(1, item.get("w", 10000) / model.UNIT * scale) * Pango.SCALE))
    layout.set_wrap(Pango.WrapMode.WORD_CHAR)
    layout.set_text(item.get("text", ""), -1)
    return layout


def text_height_units(item, scale=4.0):
    """How tall a text box is on the page (model units), measured at SCALE."""
    surface = cairo.ImageSurface(cairo.FORMAT_A8, 1, 1)
    cr = cairo.Context(surface)
    layout = text_layout(cr, item, scale)
    _w, h = layout.get_pixel_size()
    return int(h / scale * model.UNIT)


def draw_text(cr, item, scale):
    cr.save()
    k = scale / model.UNIT
    cr.move_to(item.get("x", 0) * k, item.get("y", 0) * k)
    cr.set_source_rgb(*hex_rgb(item.get("colour", "#1b1b1f")))
    PangoCairo.show_layout(cr, text_layout(cr, item, scale))
    cr.restore()


def _runs(pts, base, k):
    """Split a stroke into runs of near-equal width (within 12 % of the run's
    first width), each drawn as one smooth path: fewer, smoother paths than
    a segment per sample, and a small PDF."""
    runs = []
    current, run_w = [], None
    for i in range(0, len(pts) - 2, 3):
        x, y, w = pts[i] * k, pts[i + 1] * k, base * width_factor(pts[i + 2])
        if current and abs(w - run_w) > 0.12 * run_w:
            runs.append((run_w, current))
            current = [current[-1]]
            run_w = w
        if run_w is None:
            run_w = w
        current.append((x, y))
    if current:
        runs.append((run_w, current))
    return runs


def smooth_path(cr, points, corner=None):
    """A curve through the midpoints of the samples: smooth handwriting
    without overshoot. A sample further than CORNER (device units) from the
    next is a corner and is kept sharp: a snapped rectangle or triangle is a
    few far-apart points, and rounding them would turn it into a blob."""
    if corner is not None and len(points) > 2:
        sharp = [math.hypot(points[i + 1][0] - points[i][0], points[i + 1][1] - points[i][1]) > corner
                 for i in range(len(points) - 1)]
        if sum(sharp) * 2 >= len(sharp):
            cr.move_to(*points[0])
            for x, y in points[1:]:
                cr.line_to(x, y)
            return
    if len(points) == 1:
        x, y = points[0]
        cr.move_to(x, y)
        cr.line_to(x + 0.01, y)
        return
    cr.move_to(*points[0])
    if len(points) == 2:
        cr.line_to(*points[1])
        return
    for i in range(1, len(points) - 1):
        x0, y0 = points[i]
        x1, y1 = points[i + 1]
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        cx, cy = cr.get_current_point()
        # quadratic (cx,cy) -> control (x0,y0) -> (mx,my), as a cubic
        cr.curve_to(cx + 2 / 3 * (x0 - cx), cy + 2 / 3 * (y0 - cy),
                    mx + 2 / 3 * (x0 - mx), my + 2 / 3 * (y0 - my), mx, my)
    cr.line_to(*points[-1])


def draw_stroke(cr, item, scale, colour=None):
    pts = item.get("points") or []
    if len(pts) < 3:
        return
    k = scale / model.UNIT
    base = item.get("width", 50) * k
    cr.save()
    cr.set_source_rgb(*hex_rgb(colour or item.get("colour", "#000000")))
    if item.get("tool") == "highlighter":
        cr.set_line_cap(cairo.LINE_CAP_SQUARE if item.get("flat") else cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.set_line_width(base)
        smooth_path(cr, [(pts[i] * k, pts[i + 1] * k) for i in range(0, len(pts) - 2, 3)], CORNER_MM * scale)
        cr.stroke()
    else:
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        for w, points in _runs(pts, base, k):
            cr.set_line_width(max(w, 0.3))
            smooth_path(cr, points, CORNER_MM * scale)
            cr.stroke()
    cr.restore()


def draw_items(cr, nb, items, scale, skip=None):
    """Page items in their layers (see the module notes). SKIP: ids not to
    draw (the selection while it is being moved, a text box being typed)."""
    skip = skip or ()
    shown = [i for i in items if i.get("id") not in skip]
    for item in shown:
        if item.get("type") == "image":
            draw_image(cr, nb, item, scale)
    highlights = [i for i in shown if i.get("type") == "stroke" and i.get("tool") == "highlighter"]
    if highlights:
        cr.push_group()
        for item in highlights:
            draw_stroke(cr, item, scale)
        cr.pop_group_to_source()
        cr.paint_with_alpha(HIGHLIGHTER_ALPHA)
    for item in shown:
        if item.get("type") == "text":
            draw_text(cr, item, scale)
    for item in shown:
        if item.get("type") == "stroke" and item.get("tool") != "highlighter":
            draw_stroke(cr, item, scale)


def draw_page(cr, nb, page_id, scale, pattern=True, background=True, skip=None, paper=True):
    """One whole page at SCALE (device units per millimetre), its top-left
    corner at cairo's origin."""
    page = nb.page(page_id)
    w_mm, h_mm = nb.size_mm(page_id)
    colour = (nb.data.get("paper") or {}).get("colour", "#ffffff")
    cr.save()
    cr.rectangle(0, 0, w_mm * scale, h_mm * scale)
    cr.clip()
    if paper:
        cr.set_source_rgb(*hex_rgb(colour, (1, 1, 1)))
        cr.paint()
    bg = page.get("background") or {}
    if background and bg.get("pdf"):
        draw_pdf_page(cr, nb.asset_path(bg["pdf"]), int(bg.get("page", 0)), scale,
                      lambda: nb.asset_bytes(bg["pdf"]))
    if pattern and not bg.get("pdf"):
        draw_pattern(cr, nb.pattern(page_id), w_mm, h_mm, scale, colour)
    draw_items(cr, nb, page.get("items", []), scale, skip)
    cr.restore()


# ------------------------------------------------------------- geometry --
def item_bounds(item):
    """(x0, y0, x1, y1) of an item in model units, ink width included."""
    kind = item.get("type")
    if kind == "stroke":
        pts = item.get("points") or [0, 0, 0]
        xs, ys = pts[0::3], pts[1::3]
        pad = item.get("width", 50) * 0.75 + 1
        return (min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad)
    x, y = item.get("x", 0), item.get("y", 0)
    if kind == "text":
        h = item.get("h") or text_height_units(item)
        return (x, y, x + item.get("w", 10000), y + max(h, item.get("size", 120) * 4))
    return (x, y, x + item.get("w", 1), y + item.get("h", 1))


def union(a, b):
    if a is None:
        return b
    if b is None:
        return a
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))
