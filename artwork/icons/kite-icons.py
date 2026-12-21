#!/usr/bin/env python3
"""The KiteOS icon theme, drawn by this one script.

    python3 artwork/icons/kite-icons.py packages/kite-shell/usr/share/icons/KiteOS --copies

writes every SVG and index.theme of the theme "KiteOS" into the directory and
removes SVGs it no longer draws. Standard library only; the output is the same
on every run, so the committed theme must equal a fresh run (tests check it).

Options:  --copies   aliases become small copies, not symlinks (a Windows
                     checkout does not keep symlinks; the committed theme is
                     written this way)
          --list     print "directory/name" of every icon and alias, no files

The look is the one of the taskbar's Start and Task view (owner, 2026-12-15),
professional rather than playful: every coloured icon is the object itself in a
few big rounded shapes, each a diagonal gradient between two neighbouring hues
(TONES), at most one paler layer behind with a white gap round the front one,
details in white, a light rim and a faint contact shadow about 1 px deep. Each
app has its own tone (TONE_OF); folders are amber, devices slate and grey; file
types are a white page with a thin outline, a folded corner and ONE coloured
sign. The set goes as far as Windows' own (apps, Windows Tools, pages of
Settings, devices, file types), also for apps KiteOS does not have: a program
from App Centre that asks the theme for such a name gets it. The well-known apps
of other makers are drawn in the same style (brand(), near the end); the names
and trademarks are their owners', and an app not listed keeps its own icon.
Bars and buttons use the symbolic set: 16 x 16, one colour, 1 px lines with
round ends on the pixel grid, so it stays crisp at scale 1 (1366 x 768). GTK
recolours only FILLS of a symbolic icon, so every line here is filled geometry
(a capsule per segment, a ring sector per arc), never a stroke.

Adding an icon is a few lines in one of the sections below: sym() for a
symbolic one, app()/place()/device()/mime() for a coloured one, alias() for
another name of the same picture. Judge it with contact-sheet.py beside this
file; tests/shell/test_icons_theme.py checks the output.
"""
import argparse
import math
import os
import sys

THEME = "KiteOS"
INHERITS = "Adwaita,hicolor"


# ───────────────────────────── geometry ─────────────────────────────
# Every helper returns SVG path data. Shapes are wound clockwise on screen and
# holes anticlockwise, so that pieces which overlap simply join (fill-rule
# nonzero) and a hole only opens the one body it sits in.

def f(v):
    """A number as short text (three decimals at most)."""
    s = f"{v:.3f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def pt(x, y):
    return f"{f(x)} {f(y)}"


def circle(cx, cy, r, hole=False):
    s = 0 if hole else 1
    a = f"A{f(r)} {f(r)} 0 1 {s} "
    return f"M{pt(cx - r, cy)}{a}{pt(cx + r, cy)}{a}{pt(cx - r, cy)}Z"


def ellipse(cx, cy, rx, ry, rot=0):
    a = f"A{f(rx)} {f(ry)} {f(rot)} 1 1 "
    t = math.radians(rot)
    dx, dy = rx * math.cos(t), rx * math.sin(t)
    return f"M{pt(cx - dx, cy - dy)}{a}{pt(cx + dx, cy + dy)}{a}{pt(cx - dx, cy - dy)}Z"


def rrect(x, y, w, h, r=0.0, hole=False):
    """A filled rectangle with rounded corners."""
    r = max(0.0, min(r, w / 2, h / 2))
    if r < 1e-6:
        pts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
        if hole:
            pts.reverse()
        return "M" + "L".join(pt(*p) for p in pts) + "Z"
    q = f"A{f(r)} {f(r)} 0 0 "
    if hole:
        return (f"M{pt(x + r, y)}{q}0 {pt(x, y + r)}V{f(y + h - r)}{q}0 {pt(x + r, y + h)}"
                f"H{f(x + w - r)}{q}0 {pt(x + w, y + h - r)}V{f(y + r)}{q}0 {pt(x + w - r, y)}Z")
    return (f"M{pt(x + r, y)}H{f(x + w - r)}{q}1 {pt(x + w, y + r)}V{f(y + h - r)}"
            f"{q}1 {pt(x + w - r, y + h)}H{f(x + r)}{q}1 {pt(x, y + h - r)}V{f(y + r)}{q}1 {pt(x + r, y)}Z")


W = 2.0          # line weight of the symbolic set

# The symbolic set is drawn on the 16-pixel grid, because at scale 1 (1366 x 768,
# the owner's main case) a 16 px icon is shown pixel for pixel: while GRID is on,
# every line weight becomes a whole number of pixels (1 or 2) and the ends of
# straight lines and the edges of outlines are moved to pixel boundaries, so a
# horizontal or vertical line is solid ink instead of two grey half-pixels. The
# coloured sets switch GRID off: they are drawn in larger units and scaled.
GRID = True


def wt(w):
    """The weight a line is really drawn with."""
    if not GRID:
        return w
    return 1.0 if w < 2.75 else float(math.floor(w + 0.5) - 1)


def snap(v, w):
    """A line's middle moved so that both its edges fall on pixel boundaries."""
    if not GRID:
        return v
    return math.floor(v - w / 2 + 0.5) + w / 2


def snapp(pts, w):
    return [(snap(x, w), snap(y, w)) for x, y in pts]


def line(x1, y1, x2, y2, w=W, hole=False):
    """A straight line of weight w with round ends, as a filled capsule."""
    w = wt(w)
    (x1, y1), (x2, y2) = snapp([(x1, y1), (x2, y2)], w)
    return _capsule(x1, y1, x2, y2, w, hole)


def _capsule(x1, y1, x2, y2, w, hole=False):
    h = w / 2
    dx, dy = x2 - x1, y2 - y1
    n = math.hypot(dx, dy)
    if n < 1e-9:
        return circle(x1, y1, h, hole)
    nx, ny = dy / n * h, -dx / n * h
    a, b, c, d = (x1 + nx, y1 + ny), (x2 + nx, y2 + ny), (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)
    q = f"A{f(h)} {f(h)} 0 0 "
    if hole:
        return f"M{pt(*a)}{q}0 {pt(*d)}L{pt(*c)}{q}0 {pt(*b)}Z"
    return f"M{pt(*a)}L{pt(*b)}{q}1 {pt(*c)}L{pt(*d)}{q}1 {pt(*a)}Z"


def pline(pts, w=W, closed=False):
    """Lines through the points, round joins and ends."""
    w = wt(w)
    pts = snapp(pts, w)
    pairs = list(zip(pts, pts[1:])) + ([(pts[-1], pts[0])] if closed else [])
    return "".join(_capsule(a[0], a[1], b[0], b[1], w) for a, b in pairs)


def polar(cx, cy, r, a):
    """The point at angle a: 0 is up, angles grow clockwise."""
    t = math.radians(a)
    return (cx + r * math.sin(t), cy - r * math.cos(t))


def ang(c, p):
    return math.degrees(math.atan2(p[0] - c[0], -(p[1] - c[1])))


def ring(cx, cy, r, w=W):
    """A circle line of weight w; r is the middle of the line."""
    w = wt(w)
    return circle(cx, cy, r + w / 2) + circle(cx, cy, r - w / 2, hole=True)


def arc(cx, cy, r, a0, a1, w=W, cap=True):
    """Part of a circle line, clockwise from angle a0 to a1, round ends."""
    while a1 <= a0:
        a1 += 360
    if a1 - a0 >= 359.999:
        return ring(cx, cy, r, w)
    w = wt(w)
    h = w / 2
    ro, ri = r + h, r - h
    big = 1 if a1 - a0 > 180 else 0
    p0o, p1o = polar(cx, cy, ro, a0), polar(cx, cy, ro, a1)
    p1i, p0i = polar(cx, cy, ri, a1), polar(cx, cy, ri, a0)
    e = f"A{f(h)} {f(h)} 0 0 1 " if cap else "L"
    return (f"M{pt(*p0o)}A{f(ro)} {f(ro)} 0 {big} 1 {pt(*p1o)}{e}{pt(*p1i)}"
            f"A{f(ri)} {f(ri)} 0 {big} 0 {pt(*p0i)}{e}{pt(*p0o)}Z")


def arcp(c, p, q, w=W):
    """The arc around centre c that runs clockwise from point p to point q."""
    return arc(c[0], c[1], math.hypot(p[0] - c[0], p[1] - c[1]), ang(c, p), ang(c, q), w)


def box(x, y, w, h, r, sw=W):
    """The outline of a rounded rectangle; x, y, w, h are its outer edge."""
    sw = wt(sw)
    if GRID:
        x2, y2 = math.floor(x + w + 0.5), math.floor(y + h + 0.5)
        x, y = math.floor(x + 0.5), math.floor(y + 0.5)
        w, h = x2 - x, y2 - y
    return rrect(x, y, w, h, r) + rrect(x + sw, y + sw, w - 2 * sw, h - 2 * sw, max(r - sw, 0.0), hole=True)


def _area(pts):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1])) / 2


def _orient(pts, hole=False):
    pts = list(pts)
    if (_area(pts) > 0) == hole:      # positive area is clockwise on screen
        pts.reverse()
    return pts


def poly(pts, hole=False):
    return "M" + "L".join(pt(*p) for p in _orient(pts, hole)) + "Z"


def _corner(p0, p1, p2, r):
    """Where a corner of radius r meets its two sides: (T1, T2, centre, r, clockwise)."""
    ax, ay, bx, by = p1[0] - p0[0], p1[1] - p0[1], p2[0] - p1[0], p2[1] - p1[1]
    la, lb = math.hypot(ax, ay), math.hypot(bx, by)
    if la < 1e-9 or lb < 1e-9 or r <= 0:
        return None
    ux, uy, vx, vy = ax / la, ay / la, bx / lb, by / lb
    cross = ux * vy - uy * vx
    phi = math.atan2(abs(cross), ux * vx + uy * vy)
    if phi < 1e-4 or phi > math.pi - 1e-4:
        return None
    k = math.tan(phi / 2)
    t = min(r * k, la / 2, lb / 2)
    rr = t / k
    t1, t2 = (p1[0] - ux * t, p1[1] - uy * t), (p1[0] + vx * t, p1[1] + vy * t)
    nx, ny = (-uy, ux) if cross > 0 else (uy, -ux)
    return t1, t2, (t1[0] + nx * rr, t1[1] + ny * rr), rr, cross > 0


def rpoly(pts, r, hole=False):
    """A filled polygon with rounded corners (r: one radius, or one per point)."""
    pts = list(pts)
    n = len(pts)
    rs = list(r) if isinstance(r, (list, tuple)) else [r] * n
    if (_area(pts) > 0) == hole:      # turn it the right way round, radii with it
        pts.reverse()
        rs.reverse()
    d = ""
    for i in range(n):
        c = _corner(pts[i - 1], pts[i], pts[(i + 1) % n], rs[i])
        cmd = "L" if d else "M"
        if c is None:
            d += cmd + pt(*pts[i])
        else:
            t1, t2, _, rr, cw = c
            d += f"{cmd}{pt(*t1)}A{f(rr)} {f(rr)} 0 0 {1 if cw else 0} {pt(*t2)}"
    return d + "Z"


def rline(pts, r, w=W, closed=False):
    """Lines through the points with corners of radius r, round ends."""
    w = wt(w)
    pts = snapp(pts, w)
    n = len(pts)
    idx = range(n) if closed else range(1, n - 1)
    cs = {i: _corner(pts[i - 1], pts[i], pts[(i + 1) % n], r) for i in idx}
    out = []
    for i in range(n if closed else n - 1):
        j = (i + 1) % n
        a = cs[i][1] if cs.get(i) else pts[i]
        b = cs[j][0] if cs.get(j) else pts[j]
        if math.hypot(b[0] - a[0], b[1] - a[1]) > 1e-6:
            out.append(_capsule(a[0], a[1], b[0], b[1], w))
    for i in idx:
        if cs[i]:
            t1, t2, c, rr, cw = cs[i]
            p, q = (t1, t2) if cw else (t2, t1)
            out.append(arcp(c, p, q, w))
    return "".join(out)


def rotp(pts, a, c=(8, 8)):
    """The points turned clockwise by a degrees around c."""
    t = math.radians(a)
    cs, sn = math.cos(t), math.sin(t)
    # rounded: cos(90) is 6e-17, and 7.9999... would snap a whole pixel off (a tilted line)
    return [(round(c[0] + (x - c[0]) * cs - (y - c[1]) * sn, 6), round(c[1] + (x - c[0]) * sn + (y - c[1]) * cs, 6))
            for x, y in pts]


def inflate(pts, g):
    """The points pushed outwards from the middle of their box by g on every side."""
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    kx, ky = 1 + 2 * g / (max(xs) - min(xs)), 1 + 2 * g / (max(ys) - min(ys))
    return [(cx + (x - cx) * kx, cy + (y - cy) * ky) for x, y in pts]


def circles_meet(c1, r1, c2, r2):
    """The two points where two circles cross."""
    d = math.hypot(c2[0] - c1[0], c2[1] - c1[1])
    a = (r1 * r1 - r2 * r2 + d * d) / (2 * d)
    h = math.sqrt(max(r1 * r1 - a * a, 0))
    ux, uy = (c2[0] - c1[0]) / d, (c2[1] - c1[1]) / d
    mx, my = c1[0] + ux * a, c1[1] + uy * a
    return (mx - uy * h, my + ux * h), (mx + uy * h, my - ux * h)


def cookie(cx, cy, r, amp, lobes, n=120):
    """The family's scalloped disc (the Weather sun)."""
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        rr = r + amp * math.cos(lobes * t)
        pts.append((cx + rr * math.cos(t), cy + rr * math.sin(t)))
    return poly(pts)


def gear(cx, cy, ro, rr, teeth, hole_r, top=0.42, root=0.72, r=0.5, turn=0.0):
    """A cog: outer radius ro, radius between the teeth rr, a round hole."""
    step = 360 / teeth
    pts = []
    for i in range(teeth):
        a = turn + i * step
        for rad, off in ((rr, -root), (ro, -top), (ro, top), (rr, root)):
            pts.append(polar(cx, cy, rad, a + off * step / 2))
    return rpoly(pts, r) + (circle(cx, cy, hole_r, hole=True) if hole_r else "")


# ───────────────────────────── registry ─────────────────────────────
# FILES[(directory, name)] = SVG text;  ALIASES[(directory, name)] = (directory, name)
FILES = {}
ALIASES = {}
DIRS = {
    # directory: (Context, nominal size, smallest size)
    "scalable/apps": ("Applications", 64, 16),
    "scalable/places": ("Places", 64, 16),
    "scalable/devices": ("Devices", 64, 16),
    "scalable/mimetypes": ("MimeTypes", 64, 16),
    "scalable/categories": ("Categories", 64, 16),
    "scalable/emblems": ("Emblems", 64, 16),
    "scalable/status": ("Status", 64, 16),
    "symbolic/actions": ("Actions", 16, 8),
    "symbolic/apps": ("Applications", 16, 8),
    "symbolic/categories": ("Categories", 16, 8),
    "symbolic/devices": ("Devices", 16, 8),
    "symbolic/emblems": ("Emblems", 16, 8),
    "symbolic/mimetypes": ("MimeTypes", 16, 8),
    "symbolic/places": ("Places", 16, 8),
    "symbolic/status": ("Status", 16, 8),
}
MAX_SIZE = 512


NAMES = {}       # name: directory, so that no name is drawn twice


def _claim(directory, name):
    assert directory in DIRS, directory
    assert name not in NAMES, f"{name} is in {NAMES[name]} and {directory}"
    NAMES[name] = directory


def _add(directory, name, svg):
    _claim(directory, name)
    FILES[(directory, name)] = svg


def alias(target, *names):
    """Other names for one picture. target and names are "directory/name";
    a name without a directory lands beside its target."""
    tdir, tname = target.rsplit("/", 1)
    for n in names:
        ndir, nname = n.rsplit("/", 1) if "/" in n else (tdir, n)
        if ndir not in DIRS:                  # "mimetypes/x" beside a scalable target
            ndir = tdir.split("/")[0] + "/" + ndir
        _claim(ndir, nname)
        ALIASES[(ndir, nname)] = (tdir, tname)


# ───────────────────────────── symbolic set ─────────────────────────────
SYM_COLOUR = "#2e3436"          # GTK replaces it with the text colour


def dim(d, o=0.35):
    """A part shown faintly (the bars a weak signal does not reach)."""
    return ("dim", d, o)


def cut(layers, *cutters):
    """The layers with the cutters' shapes taken out of them."""
    return ("cut", layers, cutters)


def xf(layers, transform):
    return ("xf", layers, transform)


MIRROR = "matrix(-1 0 0 1 16 0)"


def _sym_body(layer, defs):
    if isinstance(layer, str):
        return f'<path d="{layer}"/>' if layer else ""
    if isinstance(layer, list):
        return "".join(_sym_body(x, defs) for x in layer)
    kind = layer[0]
    if kind == "dim":
        return f'<path d="{layer[1]}" opacity="{f(layer[2])}"/>'
    if kind == "xf":
        return f'<g transform="{layer[2]}">{_sym_body(layer[1], defs)}</g>'
    if kind == "cut":
        body = _sym_body(layer[1], defs)
        for c in layer[2]:
            cid = f"c{len(defs)}"
            defs.append(f'<clipPath id="{cid}"><path clip-rule="evenodd" d="M-1-1H17V17H-1Z{c}"/></clipPath>')
            body = f'<g clip-path="url(#{cid})">{body}</g>'
        return body
    raise ValueError(kind)


SYM_LAYERS = {}                 # name (without -symbolic) -> its layers, so a tile can reuse the drawing


def sym_d(name):
    """The plain path data of a symbolic drawing (dim parts drawn in full, cuts ignored),
    following aliases: for reusing a symbolic glyph in white on a coloured tile."""
    def flat(x):
        if isinstance(x, str):
            return x
        if isinstance(x, list):
            return "".join(flat(y) for y in x)
        return {"dim": lambda: x[1], "cut": lambda: flat(x[1])}.get(x[0], lambda: "")()
    if name not in SYM_LAYERS:
        key = (NAMES[name + "-symbolic"], name + "-symbolic")
        while key in ALIASES:
            key = ALIASES[key]
        name = key[1][:-len("-symbolic")]
    return flat(list(SYM_LAYERS[name]))


def sym(directory, name, *layers):
    SYM_LAYERS[name] = layers
    defs = []
    body = _sym_body(list(layers), defs)
    head = f'<defs>{"".join(defs)}</defs>' if defs else ""
    _add("symbolic/" + directory, name + "-symbolic",
         '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">'
         f'{head}<g fill="{SYM_COLOUR}">{body}</g></svg>\n')


def salias(target, *names):
    """alias() for symbolic names: "actions/go-home" stands for symbolic/actions/go-home-symbolic."""
    def full(n):
        return ("symbolic/" + n if "/" in n else n) + "-symbolic"
    alias(full(target), *[full(n) for n in names])


# Parts that several symbolic icons share.
SLASH = line(2.6, 2.6, 13.4, 13.4)
SLASH_GAP = line(2.6, 2.6, 13.4, 13.4, 3.7)


def slashed(*layers):
    return [cut(list(layers), SLASH_GAP), SLASH]


def turn_on_centres(pts, a):
    """PTS turned A degrees round the icon's centre (8, 8), staying on the same
    pixel row or column as the unturned shape. A shape drawn on pixel centres
    (x 8.5) lands on 7.5 after a half or three-quarter turn, so Back sat a row
    above Forward and Down a column left of Up (owner, 2026-12-04): those two
    turns move back by 1 px across the shape. The turned points are rounded
    first: rotp gives 7.9999..., which snapped a whole pixel off."""
    dx, dy = {180: (1, 0), 270: (0, 1)}.get(a % 360, (0, 0))
    return [(round(x, 6) + dx, round(y, 6) + dy) for x, y in rotp(pts, a)]


def s_arrow(a):
    # Drawn on pixel centres (x 8.5) so the 1 px shaft and both arms of the head
    # are symmetric after snapping (owner, 2026-12-04: the head was a pixel wider
    # on one side).
    return (pline(turn_on_centres([(8.5, 13.5), (8.5, 2.5)], a))
            + pline(turn_on_centres([(4.5, 6.5), (8.5, 2.5), (12.5, 6.5)], a)))


def s_chevron(a):
    # on pixel centres, both arms 4 px (the snapped 4.25/11.75 gave arms of 4 and 3)
    return pline(turn_on_centres([(4.5, 10.5), (8.5, 6.5), (12.5, 10.5)], a))


def s_page():
    return rline([(3.25, 2.25), (9, 2.25), (12.75, 6), (12.75, 13.75), (3.25, 13.75)], 1.4, closed=True)


S_FOLDER_PTS = [(1.75, 3), (6, 3), (7.75, 4.9), (14.25, 4.9), (14.25, 13), (1.75, 13)]


def s_folder():
    return rline(S_FOLDER_PTS, 1.5, closed=True)


def s_home():
    return (pline([(1.9, 7.9), (8, 2.4), (14.1, 7.9)])
            + rline([(3.6, 7.2), (3.6, 13.5), (12.4, 13.5), (12.4, 7.2)], 1.2)
            + rline([(6.6, 13.5), (6.6, 10.1), (9.4, 10.1), (9.4, 13.5)], 0.5, 1.3))


def s_bin(full=False):
    lid = line(2.6, 4.4, 13.4, 4.4) + rline([(6, 4.4), (6, 2.6), (10, 2.6), (10, 4.4)], 0.9)
    if full:
        return lid + rpoly([(3.6, 4.4), (12.4, 4.4), (11.8, 14.25), (4.2, 14.25)], [0.3, 0.3, 1.6, 1.6])
    return (lid + rline([(4.1, 4.4), (4.65, 13.5), (11.35, 13.5), (11.9, 4.4)], 1.3)
            + line(6.5, 7.5, 6.5, 10.5, 1) + line(9.5, 7.5, 9.5, 10.5, 1))


def s_lens(r=4.4):
    return ring(6.9, 6.9, r) + line(10.35, 10.35, 13.6, 13.6)


def s_refresh():
    return (arc(8, 8, 5.25, 95, 400) + pline([(13.4, 2.6), (13.4, 6.1), (9.9, 6.1)]))


def s_padlock(open_=False):
    body = box(3, 6.9, 10, 7.6, 2) + line(8, 10, 8, 11.4, 1.6)
    if open_:
        return body + arc(8, 4.9, 2.75, -90, 90) + line(5.25, 4.9, 5.25, 7.2) + line(10.75, 4.9, 10.75, 5.4)
    return body + arc(8, 5.4, 2.75, -90, 90) + line(5.25, 5.4, 5.25, 7.2) + line(10.75, 5.4, 10.75, 7.2)


def s_wifi(lit=4):
    parts = [circle(8, 12.6, 1.2)] + [arc(8, 12.8, r, -45, 45) for r in (3.5, 6.5, 9.5)]
    on = "".join(parts[:lit])
    off = "".join(parts[lit:])
    return [on] + ([dim(off)] if off else [])


def s_net(left=True, right=True, links=True):
    """Three 1 px boxes on whole pixels joined by 1 px links (a box can be left out)."""
    d = box(5, 1, 6, 5, 1.5, 1)
    if left:
        d += box(1, 10, 5, 5, 1.5, 1)
    if right:
        d += box(10, 10, 5, 5, 1.5, 1)
    if links:
        x0, x1 = (3 if left else 7), (13 if right else 8)
        d += rrect(7, 6, 1, 2, 0) + rrect(x0, 8, x1 - x0, 1, 0)
        d += (rrect(3, 9, 1, 1, 0) if left else "") + (rrect(12, 9, 1, 1, 0) if right else "")
    return d


S_SPEAKER = rpoly([(1.25, 5.9), (3.7, 5.9), (7, 2.9), (7, 13.1), (3.7, 10.1), (1.25, 10.1)], 0.9)


def s_volume(level):
    waves = [arc(6, 8, r, 48, 132, 1.4) for r in (3.1, 5.5, 7.9)]
    on, off = "".join(waves[:level]), "".join(waves[level:])
    return [S_SPEAKER + on] + ([dim(off)] if off else [])


def s_mic():
    return (rrect(5.6, 1.4, 4.8, 8.3, 2.4) + arc(8, 7.3, 4.6, 90, 270, 1.4)
            + line(8, 11.9, 8, 13.9, 1.4) + line(5.6, 14.25, 10.4, 14.25, 1.4))


S_BOLT = [(8.5, 1.9), (4.3, 8.7), (6.9, 8.7), (5.9, 14.1), (10.4, 7.1), (7.7, 7.1)]


def s_battery(level=None, charging=False):
    # pixel plan: a 2 px case from x 0 to 14 and y 3 to 13, a 1 px gap, then
    # the charge: up to 8 px wide and 4 px high, in whole pixels
    # Charging: a small bolt stands in the right half and the charge keeps the
    # left half (up to 4 px), so 20 % and 80 % charging still differ at 16 px.
    body = box(0, 3, 14, 10, 2.5) + rrect(14, 6, 2, 4, 1)
    room = 4 if charging else 8
    if level:
        body += rrect(3, 6, max(round(room * level / 100), 1), 4, 0.6)
    if charging:
        return [cut([body], poly(inflate(S_BOLT_SMALL, 0.9))), rpoly(S_BOLT_SMALL, 0.3)]
    return [body]


S_BOLT_SMALL = [(11.9, 2.3), (8.6, 8.4), (10.4, 8.4), (9.7, 13.7), (12.9, 7.3), (11.1, 7.3)]


def s_bell():
    return (arc(8, 7, 3.9, -90, 90) + line(4.1, 7, 4.1, 9.6) + line(11.9, 7, 11.9, 9.6)
            + pline([(4.1, 9.6), (2.7, 11.9), (13.3, 11.9), (11.9, 9.6)])
            + line(8, 1.9, 8, 3) + arc(8, 12.3, 1.7, 100, 260, 1.4))


def s_shield():
    return rline([(8, 1.9), (13.3, 3.9), (13.3, 8.2), (11.7, 11.6), (8, 14.2), (4.3, 11.6), (2.7, 8.2), (2.7, 3.9)],
                 1.1, closed=True)


def s_person(cx=8.0, k=1.0):
    return ring(cx, 4.9, 2.4 * k) + arc(cx, 15.2, 5.4 * k, -68, 68)


def s_screen(y=2.5, h=8.75):
    return box(1.5, y, 13, h, 1.9)


def s_picture():
    return (box(1.75, 2.5, 12.5, 11, 2.1) + circle(5.4, 6, 1.15)
            + pline([(3.1, 12.1), (6.5, 8.7), (8.5, 10.6), (10.3, 8.9), (12.9, 11.5)], 1.3))


def s_keyboard():
    keys = "".join(rrect(x, 5, 2, 2, 0.5) for x in (3, 7, 11))
    return box(0, 2, 16, 12, 2.5) + keys + rrect(5, 9, 6, 2, 0.8)


def s_printer():
    return (rline([(4.6, 6), (4.6, 2.5), (11.4, 2.5), (11.4, 6)], 0.9)
            + rline([(4.6, 11.9), (2.4, 11.9), (2.4, 6.1), (13.6, 6.1), (13.6, 11.9), (11.4, 11.9)], 1.6)
            + rline([(4.6, 9.6), (11.4, 9.6), (11.4, 13.6), (4.6, 13.6)], 0.9, closed=True))


def s_globe():
    east = arcp((2.4, 8), (8, 3), (8, 13), 1)
    west = arcp((13.6, 8), (8, 13), (8, 3), 1)
    return ring(8, 8, 6) + east + west + line(2.5, 8.5, 13.5, 8.5, 1)


def s_clock():
    return ring(8, 8, 5.75) + pline([(8, 4.7), (8, 8), (10.3, 9.5)], 1.4)


def s_moon(cx=8.0, cy=8.0, r=5.6):
    """A crescent opening to the top right: the outer rim of one circle, the
    bite of another (both arcs run clockwise from p to q)."""
    c1, c2, r2 = (cx - 0.4, cy + 0.4), (cx + 2.7, cy - 2.7), r * 0.82
    p, q = circles_meet(c1, r, c2, r2)
    return arcp(c1, p, q) + arcp(c2, p, q)


def s_gear_ring():
    """A gear in outline, 1 px like the rest of the set: the gear with a gear 1 unit
    smaller taken out of it (a solid gear looked heavier than its neighbours)."""
    return cut([gear(8, 8, 6.9, 5.2, 8, 0, top=0.36, root=0.66, r=0.45)],
               gear(8, 8, 5.9, 4.2, 8, 0, top=0.32, root=0.66, r=0.35))


def s_gear():
    return [s_gear_ring(), ring(8, 8, 2, 1)]


def s_info(mark):
    return ring(8, 8, 5.75) + mark


def s_film():
    return box(1.5, 3.75, 9.5, 8.5, 2) + rpoly([(10.9, 7.3), (14.4, 4.9), (14.4, 11.1), (10.9, 8.7)], 0.7)


def s_pencil():
    return (rline([(10.6, 2.6), (13.4, 5.4), (5.5, 13.3), (2.7, 13.3), (2.7, 10.5)], 0.8, closed=True)
            + line(8.6, 4.6, 11.4, 7.4, 1.3))


# actions ---------------------------------------------------------------
for _n, _a in (("go-up", 0), ("go-next", 90), ("go-down", 180), ("go-previous", 270)):
    sym("actions", _n, s_arrow(_a))
for _n, _a in (("pan-up", 0), ("pan-end", 90), ("pan-down", 180), ("pan-start", 270)):
    sym("actions", _n, s_chevron(_a))
sym("actions", "go-home", s_home())
sym("actions", "list-add", line(8, 2.9, 8, 13.1) + line(2.9, 8, 13.1, 8))
sym("actions", "list-remove", line(2.9, 8, 13.1, 8))
sym("actions", "window-close", line(3.9, 3.9, 12.1, 12.1) + line(12.1, 3.9, 3.9, 12.1))
# The caption glyphs share one 10 px box (3..13), as Windows 11's do: the
# minimise line in its middle (not at its foot), the restore pair filling it.
sym("actions", "window-minimize", line(3.5, 8, 12.5, 8))
sym("actions", "window-maximize", box(3, 3, 10, 10, 2.1))
sym("actions", "window-restore", box(3, 5, 8, 8, 1.6) + rline([(5.5, 3.5), (12.5, 3.5), (12.5, 10.5)], 1.6))
sym("actions", "edit-copy", box(5.25, 5.25, 9, 9, 2) + rline([(10.4, 2.75), (2.75, 2.75), (2.75, 10.4)], 1.7))
sym("actions", "edit-cut", ring(4.1, 11.9, 1.9) + ring(11.9, 11.9, 1.9)
    + line(5.3, 10.4, 11.4, 2.6) + line(10.7, 10.4, 4.6, 2.6))
sym("actions", "edit-paste", box(2.75, 3, 10.5, 11.75, 2.1) + rrect(5.25, 1.6, 5.5, 3.4, 1.1)
    + line(5.75, 8, 10.25, 8, 1.3) + line(5.75, 10.8, 8.75, 10.8, 1.3))
sym("actions", "edit-delete", s_bin())
sym("actions", "edit-find", s_lens())
sym("actions", "edit-select-all",
    "".join(rline(rotp([(2.5, 5.6), (2.5, 2.5), (5.6, 2.5)], a), 1.5) for a in (0, 90, 180, 270))
    + pline([(5.4, 8.2), (7.2, 10), (10.7, 6.2)]))
S_UNDO = (pline([(5.9, 9.2), (2.75, 6), (5.9, 2.8)]) + line(2.75, 6, 9.6, 6)
          + arc(9.6, 9.65, 3.65, 0, 180) + line(9.6, 13.3, 7, 13.3))
sym("actions", "edit-undo", S_UNDO)
sym("actions", "edit-redo", xf(S_UNDO, MIRROR))
sym("actions", "edit-clear", ring(8, 8, 5.75) + line(6, 6, 10, 10, 1.4) + line(10, 6, 6, 10, 1.4))
sym("actions", "document-new", s_page() + line(8, 7.2, 8, 11.4, 1.3) + line(5.9, 9.3, 10.1, 9.3, 1.3))
sym("actions", "document-open",
    rline([(12.6, 7.4), (12.6, 4.9), (7.75, 4.9), (6, 3), (1.75, 3), (1.75, 13)], 1.5)
    + rline([(4.4, 7.4), (15, 7.4), (12.9, 13), (1.75, 13)], 1.3, closed=True))
sym("actions", "document-save",
    rline([(2.4, 2.4), (10.6, 2.4), (13.6, 5.4), (13.6, 13.6), (2.4, 13.6)], 1.5, closed=True)
    + rline([(5.2, 2.6), (5.2, 5.6), (9.6, 5.6), (9.6, 2.6)], 0.5, 1.3)
    + rline([(5, 13.4), (5, 9.6), (11, 9.6), (11, 13.4)], 0.6, 1.3))
sym("actions", "document-print", s_printer())
sym("actions", "document-send",
    rline([(2.3, 2.7), (14, 8), (2.3, 13.3), (4.6, 8)], 1, closed=True) + line(4.6, 8, 8.6, 8))
sym("actions", "document-edit", s_pencil())
sym("actions", "folder-new", s_folder() + line(8, 6.9, 8, 11.1, 1.3) + line(5.9, 9, 10.1, 9, 1.3))
sym("actions", "view-grid", "".join(box(x, y, 5.4, 5.4, 1.6) for x in (1.9, 8.7) for y in (1.9, 8.7)))
sym("actions", "view-list", "".join(circle(2.9, y, 1.05) + line(6, y, 13.2, y) for y in (3.75, 8, 12.25)))
sym("actions", "view-refresh", s_refresh())
sym("actions", "view-more", "".join(circle(8, y, 1.3) for y in (3, 8, 13)))
sym("actions", "view-more-horizontal", "".join(circle(x, 8, 1.3) for x in (3, 8, 13)))
sym("actions", "view-sort-ascending",
    line(2.75, 3.75, 6, 3.75) + line(2.75, 8, 9.6, 8) + line(2.75, 12.25, 13.25, 12.25))
sym("actions", "view-sort-descending",
    line(2.75, 3.75, 13.25, 3.75) + line(2.75, 8, 9.6, 8) + line(2.75, 12.25, 6, 12.25))
sym("actions", "view-fullscreen",
    "".join(rline(rotp([(2.6, 6.2), (2.6, 2.6), (6.2, 2.6)], a), 1.4) for a in (0, 90, 180, 270)))
sym("actions", "view-restore",
    "".join(rline(rotp([(2.4, 6.3), (6.3, 6.3), (6.3, 2.4)], a), 1.4) for a in (0, 90, 180, 270)))
sym("actions", "open-menu", "".join(line(2.75, y, 13.25, y) for y in (3.75, 8, 12.25)))
sym("actions", "system-search", s_lens())
sym("actions", "zoom-in", s_lens(4.6) + line(4.9, 6.9, 8.9, 6.9, 1.3) + line(6.9, 4.9, 6.9, 8.9, 1.3))
sym("actions", "zoom-out", s_lens(4.6) + line(4.9, 6.9, 8.9, 6.9, 1.3))
sym("actions", "zoom-fit-best",
    "".join(rline(rotp([(2.4, 5.6), (2.4, 2.4), (5.6, 2.4)], a), 1.4) for a in (0, 90, 180, 270))
    + rrect(5.6, 5.6, 4.8, 4.8, 1.2))
sym("actions", "zoom-original", box(1.75, 3, 12.5, 10, 2.1) + line(5.4, 6.2, 5.4, 9.8, 1.3)
    + line(10.6, 6.2, 10.6, 9.8, 1.3) + circle(8, 6.9, 0.7) + circle(8, 9.3, 0.7))
S_ROTATE = arc(8, 9, 5, 95, 360) + pline([(8, 1.5), (10.5, 4), (8, 6.5)])
sym("actions", "object-rotate-right", S_ROTATE)
sym("actions", "object-rotate-left", xf(S_ROTATE, MIRROR))
sym("actions", "object-select", pline([(2.9, 8.4), (6.4, 11.9), (13.1, 4.6)]))
sym("actions", "media-playback-start", rpoly([(4.4, 2.6), (13.4, 8), (4.4, 13.4)], 1.4))
sym("actions", "media-playback-pause", rrect(3, 3, 3, 10, 1) + rrect(10, 3, 3, 10, 1))
sym("actions", "media-playback-stop", rrect(3, 3, 10, 10, 2))
sym("actions", "media-record", circle(8, 8, 5))
S_SKIP = rpoly([(2.9, 3.1), (10.2, 8), (2.9, 12.9)], 1.1) + rrect(11, 3, 2, 10, 1)
sym("actions", "media-skip-forward", S_SKIP)
sym("actions", "media-skip-backward", xf(S_SKIP, MIRROR))
S_SEEK = rpoly([(1.6, 3.6), (8, 8), (1.6, 12.4)], 1) + rpoly([(8, 3.6), (14.4, 8), (8, 12.4)], 1)
sym("actions", "media-seek-forward", S_SEEK)
sym("actions", "media-seek-backward", xf(S_SEEK, MIRROR))
sym("actions", "media-view-subtitles", box(1.5, 3, 13, 10, 2)                       # Video: subtitles menu
    + line(4.5, 8.5, 8, 8.5, 1) + line(9.8, 8.5, 11.5, 8.5, 1) + line(4.5, 10.5, 6, 10.5, 1) + line(7.8, 10.5, 11.5, 10.5, 1))
# Preview (kite-preview): its sidebar, markup tools and page actions.
sym("actions", "kite-preview-sidebar", box(1.5, 2.5, 13, 11, 2) + line(6, 3, 6, 13))
# Files' Sort and View menus (2026-12-15): one picture per layout, sort key and pane.
sym("actions", "kite-files-view-xlarge", box(2, 2, 12, 12, 2.6))
sym("actions", "kite-files-view-medium",
    "".join(box(x, y, 3.6, 3.6, 1.1, 1) for x in (1.6, 6.2, 10.8) for y in (1.6, 6.2, 10.8)))
sym("actions", "kite-files-view-details",
    "".join(line(2.75, y, 7.5, y) + line(10, y, 13.25, y) for y in (3.75, 8, 12.25)))
sym("actions", "kite-files-view-tiles",
    "".join(box(1.5, y, 5, 5, 1.4, 1) + line(8.75, y + 1.5, 13.25, y + 1.5, 1) + line(8.75, y + 3.5, 11.5, y + 3.5, 1)
            for y in (2, 9)))
sym("actions", "kite-files-compact",
    pline([(5, 2.5), (8, 5), (11, 2.5)], 1) + pline([(5, 13.5), (8, 11), (11, 13.5)], 1) + line(2.75, 8, 13.25, 8))
sym("actions", "kite-files-preview-pane", box(1.5, 2.5, 13, 11, 2) + line(10, 3, 10, 13))
sym("actions", "kite-files-check-boxes", box(2, 2, 12, 12, 2.6) + pline([(5, 8.2), (7.2, 10.4), (11.2, 5.9)], 1.3))
sym("actions", "kite-files-extensions",
    rline([(3.25, 2.25), (9, 2.25), (12.75, 6), (12.75, 13.75), (3.25, 13.75)], 1.4, closed=True)
    + circle(5.9, 10.9, 0.85) + line(7.9, 10.9, 10.1, 10.9, 1))
sym("actions", "kite-files-sort-name",
    pline([(3.5, 13.5), (8, 2.5), (12.5, 13.5)]) + line(5.4, 9.5, 10.6, 9.5))
sym("actions", "kite-files-sort-size", rrect(2, 9, 3, 5, 0.8) + rrect(6.5, 5.5, 3, 8.5, 0.8) + rrect(11, 2, 3, 12, 0.8))
salias("actions/kite-preview-sidebar", "kite-files-navigation-pane")
sym("actions", "kite-files-menu-dot", circle(8, 8, 3))   # the chosen one of a menu's choices
sym("actions", "kite-preview-crop",
    pline([(4.5, 1.5), (4.5, 11.5), (14.5, 11.5)]) + pline([(1.5, 4.5), (11.5, 4.5), (11.5, 14.5)]))
# the pen and the highlighter are outlines like the other tools, with only the
# tip filled (as the arrow's head is); audit 2026-12-03 item 30
sym("actions", "kite-preview-select",                   # a marquee: the corners and a dash on each side
    pline([(2.5, 5.5), (2.5, 2.5), (5.5, 2.5)]) + pline([(10.5, 2.5), (13.5, 2.5), (13.5, 5.5)])
    + pline([(13.5, 10.5), (13.5, 13.5), (10.5, 13.5)]) + pline([(5.5, 13.5), (2.5, 13.5), (2.5, 10.5)])
    + line(7.5, 2.5, 8.5, 2.5) + line(7.5, 13.5, 8.5, 13.5) + line(2.5, 7.5, 2.5, 8.5) + line(13.5, 7.5, 13.5, 8.5))
sym("actions", "kite-preview-pen",
    rline([(11.3, 1.6), (14.4, 4.7), (6.6, 12.5), (3.5, 9.4)], 0.6, closed=True)
    + rpoly([(3.0, 10.4), (5.6, 13.0), (2.0, 14.0)], 0.4))
sym("actions", "kite-preview-line", line(2.75, 13.25, 13.25, 2.75))
sym("actions", "kite-preview-arrow",
    line(2.75, 13.25, 10.5, 5.5) + rpoly([(14.2, 1.8), (12.9, 8.4), (7.6, 3.1)], 0.6))
sym("actions", "kite-preview-rect", box(2, 3.5, 12, 9, 1.5))
sym("actions", "kite-preview-ellipse",
    pline([(8 + 6 * math.cos(math.radians(a)), 8 + 4.6 * math.sin(math.radians(a))) for a in range(0, 360, 10)],
          closed=True))
sym("actions", "kite-preview-note",
    rline([(2, 2.5), (14, 2.5), (14, 11), (7.5, 11), (4.5, 13.8), (4.5, 11), (2, 11)], 1.2, closed=True)
    + line(5, 5.5, 11, 5.5, 1.3) + line(5, 8, 9, 8, 1.3))
sym("actions", "kite-preview-highlight",
    rline([(10.5, 1.5), (14.5, 5.5), (9.5, 10.5), (5.5, 6.5)], 0.6, closed=True)
    + rpoly([(4.6, 7.6), (8.4, 11.4), (5.4, 12.4), (3.6, 10.6)], 0.4) + line(1.5, 14.5, 14.5, 14.5))
sym("actions", "kite-preview-textselect",
    line(5.25, 2.75, 10.75, 2.75) + line(5.25, 13.25, 10.75, 13.25) + line(8, 2.75, 8, 13.25))
sym("actions", "kite-preview-adjust",
    "".join(line(2.25, y, 13.75, y, 1.3) for y in (4, 8, 12))
    + circle(5, 4, 1.9) + circle(11, 8, 1.9) + circle(7, 12, 1.9))
sym("actions", "kite-preview-resize",                   # a frame with a two-way arrow across it (not "open in a window")
    box(1, 1, 14, 14, 2.5) + line(4.5, 11.5, 11.5, 4.5)
    + pline([(4.5, 8.5), (4.5, 11.5), (7.5, 11.5)]) + pline([(8.5, 4.5), (11.5, 4.5), (11.5, 7.5)]))
sym("actions", "kite-preview-slideshow",
    box(1.5, 2.5, 13, 9, 2) + rpoly([(6.6, 5), (10.2, 7), (6.6, 9)], 0.4) + line(5.5, 14, 10.5, 14))
# Paint (kite-paint, 2026-12-20): its tools, brushes, shapes and ribbon groups,
# outlines like Preview's markup tools, with only a tip or a bristle filled.
sym("actions", "kite-paint-pencil",
    rline([(11.3, 1.6), (14.4, 4.7), (6.6, 12.5), (3.5, 9.4)], 0.6, closed=True)
    + line(9.6, 3.4, 12.6, 6.4, 1) + rpoly([(3.0, 10.4), (5.6, 13.0), (2.0, 14.0)], 0.4))
sym("actions", "kite-paint-brush",
    line(14, 2, 8.6, 7.4) + rpoly([(7.4, 6.2), (9.8, 8.6), (8.6, 11.6), (5.2, 13.4), (2, 14),
                                   (2.6, 10.8), (4.4, 7.4)], 0.9))
sym("actions", "kite-paint-calligraphy",
    rline([(8, 1.5), (12.5, 7), (8, 14.5), (3.5, 7)], 0.8, closed=True) + line(8, 7.5, 8, 14) + circle(8, 6.6, 1.2))
sym("actions", "kite-paint-airbrush",
    box(5, 6, 7, 9, 1.6) + rrect(7, 3.5, 3, 2.5, 0.6)
    + circle(2.5, 2.5, 0.9) + circle(4.5, 1.5, 0.9) + circle(2, 5, 0.9) + circle(4.6, 4, 0.9))
sym("actions", "kite-paint-marker",
    rline([(10.4, 1.6), (14.4, 5.6), (8.6, 11.4), (4.6, 7.4)], 0.6, closed=True)
    + rpoly([(4.4, 8.6), (7.4, 11.6), (4.6, 13.4), (2.6, 11.4)], 0.4) + line(1.5, 14.5, 4.5, 14.5))
sym("actions", "kite-paint-natural",
    rline([(11.3, 1.6), (14.4, 4.7), (8.2, 10.9), (5.1, 7.8)], 0.6, closed=True)
    + rpoly([(4.6, 8.8), (7.2, 11.4), (3.8, 12.2)], 0.4)
    + circle(2, 14, 0.75) + circle(4.4, 14.2, 0.75) + circle(6.8, 13.9, 0.75))
sym("actions", "kite-paint-eraser",
    rline([(9.4, 1.8), (14.2, 6.6), (7.6, 13.2), (2.8, 8.4)], 0.8, closed=True)
    + rpoly([(2.8, 8.4), (5.2, 6), (10, 10.8), (7.6, 13.2)], 0.8) + line(7.5, 14, 14, 14, 1))
sym("actions", "kite-paint-fill",
    rline([(7, 2), (12.5, 7.5), (7.5, 12.5), (2, 7)], 0.8, closed=True) + line(4, 4.5, 10, 4.5, 1)
    + "M13.6 9.8C14.6 11.3 15 12.2 15 12.9A1.5 1.5 0 0 1 12 12.9C12 12.2 12.5 11.3 13.6 9.8Z")
sym("actions", "kite-paint-picker",
    line(2.5, 13.5, 9, 7) + rpoly([(8.2, 4.6), (11.4, 7.8), (9.8, 9.4), (6.6, 6.2)], 0.5)
    + circle(11.7, 4.3, 2.6))
sym("actions", "kite-paint-text",
    pline([(3, 14), (8, 2), (13, 14)]) + line(5.1, 9.5, 10.9, 9.5))
sym("actions", "kite-paint-magnifier", ring(6.5, 6.5, 4.5) + line(10, 10, 14, 14, 2.8))
salias("actions/kite-preview-select", "kite-paint-select")
sym("actions", "kite-paint-select-free",               # a dashed loop with its lasso's tail
    "".join(arc(8, 6.5, 5, a, a + 24) for a in range(0, 360, 45) if a != 225)
    + pline([(4.2, 10), (4.2, 12), (2.5, 14.5)], 1))
salias("actions/kite-preview-crop", "kite-paint-crop")
salias("actions/kite-preview-resize", "kite-paint-resize")
salias("actions/object-rotate-right", "kite-paint-rotate")
salias("actions/object-flip-horizontal", "kite-paint-flip")
salias("actions/kite-preview-line", "kite-paint-line")
sym("actions", "kite-paint-curve",                    # a wave: the curve tool bends a line
    arc(5, 9, 3, 270, 90) + arc(11, 9, 3, 90, 270) + line(1.5, 9, 2, 9) + line(14, 9, 14.5, 9))
sym("actions", "kite-paint-rectangle", box(1.5, 3.5, 13, 9, 0.5))
sym("actions", "kite-paint-rounded", box(1.5, 3, 13, 10, 3.5))
salias("actions/kite-preview-ellipse", "kite-paint-ellipse")
sym("actions", "kite-paint-triangle", rline([(8, 2.5), (14, 13.5), (2, 13.5)], 0.6, closed=True))
sym("actions", "kite-paint-arrow",
    rline([(1.5, 5.5), (8.5, 5.5), (8.5, 2), (14.5, 8), (8.5, 14), (8.5, 10.5), (1.5, 10.5)], 0.5, closed=True))
sym("actions", "kite-paint-star",
    rline([(8 + 6.6 * math.sin(math.radians(36 * i)) * (1 if i % 2 == 0 else 0.42),
            8.6 - 6.6 * math.cos(math.radians(36 * i)) * (1 if i % 2 == 0 else 0.42)) for i in range(10)],
          0.5, closed=True))
sym("actions", "kite-paint-polygon",
    rline([(5, 2), (13.5, 4), (14, 10.5), (7, 14), (2, 8.5)], 0.5, closed=True))
sym("actions", "kite-paint-outline", box(2, 2, 12, 12, 2.5, 2) + line(5.5, 8, 10.5, 8, 1))
sym("actions", "kite-paint-shape-fill", rrect(2, 2, 12, 12, 2.5))
sym("actions", "kite-paint-size", line(2.5, 3.5, 13.5, 3.5, 1) + line(2.5, 7.5, 13.5, 7.5, 3.5)
    + rrect(2, 11, 12, 3.5, 1.2))
salias("categories/preferences-desktop-appearance", "actions/kite-paint-colours")
sym("actions", "kite-paint-image",
    box(1.5, 2.5, 13, 11, 2) + circle(10.5, 6, 1.5)
    + rpoly([(3, 12), (6.5, 7.5), (9.5, 11), (11, 9.5), (13, 12)], 0.6))
sym("actions", "media-eject",rpoly([(8, 2.6), (13.4, 9), (2.6, 9)], 1.1) + rrect(3, 11, 10, 2, 1))
sym("actions", "pin", line(5.1, 2.6, 10.9, 2.6)
    + rline([(6.1, 2.6), (6.1, 6.6), (3.9, 9.6), (12.1, 9.6), (9.9, 6.6), (9.9, 2.6)], 0.7)
    + line(8, 9.6, 8, 14))
sym("actions", "system-shutdown", arc(8, 8.5, 5.4, 35, 325) + line(8, 2.1, 8, 7.4))
sym("actions", "system-reboot", xf(s_refresh(), MIRROR))
sym("actions", "system-suspend", s_moon())
sym("actions", "system-hibernate",
    line(8, 2, 8, 14, 1.3) + line(2.8, 5, 13.2, 11, 1.3) + line(13.2, 5, 2.8, 11, 1.3)
    + pline([(6.4, 2.6), (8, 4.2), (9.6, 2.6)], 1.2) + pline([(6.4, 13.4), (8, 11.8), (9.6, 13.4)], 1.2))
sym("actions", "system-lock-screen", s_padlock())
sym("actions", "system-log-out",
    rline([(6.6, 2.6), (2.6, 2.6), (2.6, 13.4), (6.6, 13.4)], 1.7)
    + line(6.6, 8, 13.4, 8) + pline([(10.3, 4.9), (13.4, 8), (10.3, 11.1)]))
sym("actions", "system-switch-user",
    ring(5.2, 5.4, 2.1) + arc(5.2, 14.4, 4.4, -66, 66)
    + line(10.2, 6.3, 14.2, 6.3, 1.3) + pline([(12.5, 4.6), (14.2, 6.3), (12.5, 8)], 1.3))
sym("actions", "system-run", s_gear_ring(), rpoly([(6.9, 6), (10.3, 8), (6.9, 10)], 0.4))
sym("actions", "kite-start", "".join(circle(x, y, 1.6) for y in (3, 8, 13) for x in (3, 8, 13)))
sym("actions", "kite-search", s_lens())
sym("actions", "kite-taskview", box(1.5, 4.5, 9.5, 9.5, 2.1) + rline([(5.3, 2.4), (13.6, 2.4), (13.6, 10.7)], 1.9))
sym("actions", "view-reveal",
    arcp((8, 12.6), (1.9, 8), (14.1, 8)) + arcp((8, 3.4), (14.1, 8), (1.9, 8)) + ring(8, 8, 1.9, 1.4))
sym("actions", "view-conceal",
    slashed(arcp((8, 12.6), (1.9, 8), (14.1, 8)) + arcp((8, 3.4), (14.1, 8), (1.9, 8)) + ring(8, 8, 1.9, 1.4)))
sym("apps", "applets-screenshooter",
    "".join(rline(rotp([(2.4, 5.8), (2.4, 2.4), (5.8, 2.4)], a), 1.5) for a in (0, 90, 180, 270))
    + ring(8, 8, 2.3))
sym("actions", "document-properties",
    "".join(line(2.75, y, 13.25, y, 1.3) for y in (4, 8, 12))
    + "".join(circle(x, y, 1.75) for x, y in ((5.5, 4), (10.5, 8), (6.75, 12))))
sym("actions", "bookmark-new", rline([(4, 2.4), (12, 2.4), (12, 13.7), (8, 10.6), (4, 13.7)], 1.1, closed=True))
S_STAR = [polar(8, 8.4, r, a) for a, r in zip(range(0, 360, 36), [6.6, 2.9] * 5)]
sym("actions", "starred", rpoly(S_STAR, 0.7))
sym("actions", "non-starred", rline([polar(8, 8.4, r, a) for a, r in zip(range(0, 360, 36), [6.3, 3] * 5)],
                                    0.6, 1.3, closed=True))
salias("actions/edit-find", "edit-find-replace")
salias("actions/list-add", "tab-new", "value-increase", "zoom-in-plain")
salias("actions/list-remove", "value-decrease")
salias("actions/window-close", "process-stop", "edit-delete-remove")
salias("actions/view-grid", "view-app-grid")
salias("actions/view-refresh", "emblems/emblem-synchronizing")
salias("actions/document-edit", "edit-rename", "document-edit-sign")
salias("actions/document-send", "mail-send", "send-to")
salias("actions/document-save", "document-save-as")
salias("actions/document-new", "kite-preview-page-insert")
salias("actions/pin", "view-pin")
# a map marker (Settings > Network > Wi-Fi channels: the country): a circle
# line that runs into a point, lines tangent to it, and a dot in its middle
_mc, _mr, _tip = (8, 6.4), 4.6, (8, 14.6)
_mt = math.degrees(math.acos(_mr / math.hypot(_tip[0] - _mc[0], _tip[1] - _mc[1])))
sym("actions", "mark-location", arc(*_mc, _mr, 180 + _mt, 180 - _mt)
    + line(*polar(*_mc, _mr, 180 - _mt), *_tip) + line(*polar(*_mc, _mr, 180 + _mt), *_tip)
    + circle(*_mc, 1.7))
salias("actions/starred", "places/user-bookmarks")
salias("apps/applets-screenshooter", "screenshooter", "kite-screenshot")

# emblems ---------------------------------------------------------------
sym("emblems", "emblem-ok", cut([circle(8, 8, 6.6)], line(4.9, 8.3, 7.1, 10.5, 1.5), line(7.1, 10.5, 11.2, 5.9, 1.5)))
S_HEART = (arc(5.15, 5.9, 2.65, -128, 90) + arc(10.85, 5.9, 2.65, -90, 128)
           + pline([polar(5.15, 5.9, 2.65, -128), (8, 13.2), polar(10.85, 5.9, 2.65, 128)]))
sym("emblems", "emblem-favorite", S_HEART)
sym("emblems", "emblem-system", s_gear())
sym("emblems", "emblem-important", cut([circle(8, 8, 6.6)], line(8, 4.4, 8, 8.4, 1.6), circle(8, 11.2, 0.95)))
sym("emblems", "emblem-shared",
    circle(4, 8, 2.1) + circle(11.8, 3.9, 2.1) + circle(11.8, 12.1, 2.1)
    + line(4, 8, 11.8, 3.9, 1.3) + line(4, 8, 11.8, 12.1, 1.3))
salias("emblems/emblem-ok", "emblem-default", "emblem-checked")

# status ----------------------------------------------------------------
for _i, _n in enumerate(("none", "weak", "ok", "good", "excellent")):
    sym("status", "network-wireless-signal-" + _n, s_wifi(_i))
sym("status", "network-wireless-offline",
    cut([dim("".join(s_wifi(4)[:1]))], circle(11.9, 11.9, 3.9)),
    line(10.2, 10.2, 13.6, 13.6, 1.4) + line(13.6, 10.2, 10.2, 13.6, 1.4))
sym("status", "network-wireless-disabled", slashed(s_wifi(4)))
sym("status", "network-wireless-encrypted",
    cut(s_wifi(4), rrect(8.2, 6.3, 7.8, 9, 1)),
    rrect(9.4, 10.6, 5.6, 4.2, 1.1) + arc(12.2, 9.6, 1.55, -90, 90, 1.2)
    + line(10.65, 9.6, 10.65, 10.8, 1.2) + line(13.75, 9.6, 13.75, 10.8, 1.2))
sym("status", "network-wireless-acquiring", dim("".join(s_wifi(4)[:1])))
sym("status", "network-wired", s_net())
sym("status", "network-wired-disconnected",
    s_net(right=False) + line(10.5, 10.5, 14.5, 14.5) + line(14.5, 10.5, 10.5, 14.5))
sym("status", "network-offline", box(5, 1, 6, 5, 1.5, 1) + rrect(7, 6, 1, 3, 0)
    + line(5.5, 10.5, 9.5, 14.5) + line(9.5, 10.5, 5.5, 14.5))
sym("status", "network-vpn", s_shield() + rrect(5.6, 7.3, 4.8, 3.7, 0.9)
    + arc(8, 6.6, 1.4, -90, 90, 1.1) + line(6.6, 6.6, 6.6, 7.5, 1.1) + line(9.4, 6.6, 9.4, 7.5, 1.1))
S_PLANE = [(8, 0.9), (9.1, 2.3), (9.1, 5.7), (14.9, 9.3), (14.9, 10.9), (9.1, 9.3), (9.1, 12.1), (10.9, 13.5),
           (10.9, 14.7), (8, 13.9), (5.1, 14.7), (5.1, 13.5), (6.9, 12.1), (6.9, 9.3), (1.1, 10.9), (1.1, 9.3),
           (6.9, 5.7), (6.9, 2.3)]
sym("status", "airplane-mode", xf(rpoly(S_PLANE, 0.5), "rotate(45 8 8)"))
# Rotation lock (quick settings, kiteshell/tablet.py; redrawn 2026-12-04, owner: the
# tablet with an arrow over its corner looked odd): a phone between two turning arrows
# that run over and under it (rotation allowed); the same arrows round a padlock (locked).
def s_turn_arrow(a0, a1, r=6.5):
    """A clockwise arc round the middle with an arrow head at its end."""
    tip = polar(8, 8, r, a1)
    t = math.radians(a1)
    back = (-math.cos(t), -math.sin(t))          # against the clockwise direction
    arms = []
    for turn in (40, -40):
        c, sn = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        d = (back[0] * c - back[1] * sn, back[0] * sn + back[1] * c)
        arms.append((tip[0] + 2.3 * d[0], tip[1] + 2.3 * d[1]))
    return arc(8, 8, r, a0, a1) + pline([arms[0], tip, arms[1]])


S_TURN_ARROWS = s_turn_arrow(305, 50) + s_turn_arrow(125, 230)
sym("status", "rotation-allowed", S_TURN_ARROWS + box(5, 4, 6, 8, 1.3) + line(7.3, 10.3, 8.7, 10.3))
# the padlock in the middle of the arrows' rows 1-14: rows 4-11, as the phone above
sym("status", "rotation-locked", S_TURN_ARROWS + box(5, 7, 6, 5, 1.1)
    + arc(8, 6.0, 1.5, 270, 90) + line(6.5, 6.0, 6.5, 7.4) + line(9.5, 6.0, 9.5, 7.4))
# Mobile hotspot (Settings > Network): a point sending out waves to both sides, as Windows 11's
sym("status", "network-wireless-hotspot", circle(8, 8, 1.6),
    arc(8, 8, 4.1, 225, 315), arc(8, 8, 4.1, 45, 135), arc(8, 8, 6.7, 232, 308), arc(8, 8, 6.7, 52, 128))
S_RUNE = pline([(4.4, 4.9), (11.4, 10.9), (8, 13.9), (8, 2.1), (11.4, 5.1), (4.4, 11.1)], 1.4)
sym("status", "bluetooth-active", S_RUNE)
sym("status", "bluetooth-disabled", slashed(S_RUNE))
sym("status", "audio-volume-muted", S_SPEAKER + line(10, 5.9, 14.2, 10.1, 1.4) + line(14.2, 5.9, 10, 10.1, 1.4))
for _i, _n in enumerate(("low", "medium", "high"), 1):
    sym("status", "audio-volume-" + _n, s_volume(_i))
sym("status", "microphone-sensitivity-high", s_mic())
sym("status", "microphone-sensitivity-muted", slashed(s_mic()))
for _l in range(0, 101, 10):
    sym("status", f"battery-level-{_l}", s_battery(_l))
    sym("status", f"battery-level-{_l}-charging", s_battery(_l, True))
sym("status", "battery-missing", s_battery(), line(5.5, 6.5, 8.5, 9.5, 1) + line(8.5, 6.5, 5.5, 9.5, 1))
sym("status", "display-brightness",
    ring(8, 8, 2.9) + "".join(line(*polar(8, 8, 5.5, a), *polar(8, 8, 6.7, a)) for a in range(0, 360, 45)))
# Automatic brightness (quick settings, owner 2026-12-04: it shared the sun with Light
# mode): a bigger sun with an "A" in it, as phones mark it.
sym("status", "kite-brightness-auto",
    ring(8, 8, 4.6) + "".join(line(*polar(8, 8, 6.4, a), *polar(8, 8, 7.4, a)) for a in range(0, 360, 45))
    + pline([(6.1, 10.7), (8, 5.3), (9.9, 10.7)]) + line(6.9, 9.0, 9.1, 9.0))
_p, _q = circles_meet((7.2, 9), 5.4, (10.2, 6), 4.4)
sym("status", "night-light", arcp((7.2, 9), _p, _q) + arcp((10.2, 6), _p, _q)
    + line(12.9, 1.7, 12.9, 4.7, 1.2) + line(11.4, 3.2, 14.4, 3.2, 1.2))
# Light, dark and mixed mode (quick settings' tile, Settings > Appearance):
# the sun (an alias below), a crescent, and a ring half filled.
sym("status", "kite-theme-dark", s_moon())
sym("status", "kite-theme-mixed", ring(8, 8, 5.75), cut([circle(8, 8, 4.25)], poly([(2, 2), (8, 2), (8, 14), (2, 14)])))
# The Layout switch in quick settings (kiteshell/tabletlayout.py): a screen
# with the taskbar along its bottom, a tablet with the status bar along its
# top, and Auto as the ring with an A of Auto brightness.
sym("status", "kite-layout-desktop", s_screen() + line(4.5, 8.5, 11.5, 8.5) + line(8, 11.2, 8, 13.4)
    + line(5.2, 13.6, 10.8, 13.6))
sym("status", "kite-layout-tablet", box(1, 3, 14, 10, 2) + line(4, 5.5, 12, 5.5) + circle(8, 10.3, 0.75))
sym("status", "kite-layout-auto", ring(8, 8, 6.25)
    + pline([(6.1, 10.7), (8, 5.3), (9.9, 10.7)]) + line(6.9, 9.0, 9.1, 9.0))
sym("status", "notifications", s_bell())
sym("status", "notifications-disabled", slashed(s_bell()))
sym("status", "power-profile-power-saver",
    arcp((11.5, 11.5), (2.9, 12.6), (12.6, 2.9)) + arcp((4.3, 4.3), (12.6, 2.9), (2.9, 12.6))
    + line(2.6, 13.4, 8.6, 7.4, 1.4))
sym("status", "power-profile-balanced",
    arc(8, 9.6, 6, -100, 100) + line(8, 9.6, 8, 5.4) + circle(8, 9.6, 1.3))
# a full-size bolt in outline like the other two modes (owner, 2026-12-04: too small;
# rpoly's rounding is for convex shapes and ate the bolt's two inner corners)
S_BOLT_BIG = [(9.6, 1.5), (3.4, 9.2), (7.6, 9.2), (6.4, 14.5), (12.6, 6.8), (8.4, 6.8)]
sym("status", "power-profile-performance", rline(S_BOLT_BIG, 0.5, closed=True))
sym("status", "changes-prevent", s_padlock())
sym("status", "changes-allow", s_padlock(True))
# The warning triangle off the grid, so its point stays on the middle line
# (snapping moves it half a pixel and bends the "!"); the "!" 2 px wide and
# centred, the triangle filling the box from 2 to 14 (Camera, Video, dialogs).
GRID = False
sym("status", "dialog-warning",
    rline([(8, 2.0), (14.5, 13.5), (1.5, 13.5)], 1.3, 1.0, closed=True) + line(8, 6.3, 8, 9.2, 2.0)
    + circle(8, 11.85, 1.0))
GRID = True
sym("status", "dialog-error", s_info(line(6, 6, 10, 10) + line(10, 6, 6, 10)))
sym("status", "dialog-information", s_info(line(8, 7.5, 8, 11) + circle(8, 5.1, 0.9)))
sym("status", "dialog-question",
    s_info(arc(8, 6.4, 1.8, -90, 130, 1.4) + line(*polar(8, 6.4, 1.8, 130), 8, 8.9, 1.4) + circle(8, 11.1, 0.85)))
sym("status", "dialog-password",
    ring(4.9, 11.1, 2.6) + line(6.8, 9.2, 13.3, 2.7) + line(10.6, 5.4, 12.3, 7.1) + line(12.4, 3.6, 13.6, 4.8))
sym("status", "avatar-default", s_person())
sym("status", "caps-lock",
    rline([(8, 1.9), (13.4, 7.4), (10.4, 7.4), (10.4, 10.6), (5.6, 10.6), (5.6, 7.4), (2.6, 7.4)], 0.8, closed=True)
    + line(5.6, 13.5, 10.4, 13.5))
sym("status", "content-loading", dim(circle(3, 8, 1.5), 0.35), dim(circle(8, 8, 1.5), 0.65), circle(13, 8, 1.5))
sym("status", "software-update-available",
    ring(8, 8, 5.75) + line(8, 10.9, 8, 5.4) + pline([(5.6, 7.6), (8, 5.2), (10.4, 7.6)]))
sym("status", "security-high", s_shield() + pline([(5.5, 8), (7.3, 9.8), (10.6, 6.2)], 1.4))
sym("status", "security-medium", s_shield() + line(5.7, 8, 10.3, 8, 1.4))
sym("status", "security-low", s_shield() + line(8, 5.2, 8, 8.4, 1.4) + circle(8, 10.6, 0.85))
sym("status", "user-available", cut([circle(8, 8, 6.6)], line(4.9, 8.3, 7.1, 10.5, 1.5), line(7.1, 10.5, 11.2, 5.9, 1.5)))
sym("status", "printer-printing", s_printer())
salias("status/network-wireless-signal-excellent", "network-wireless", "network-wireless-connected")
salias("status/network-wireless-signal-none", "network-wireless-no-route")
salias("status/network-wired", "network-idle", "network-transmit-receive", "places/network-workgroup")
salias("status/network-offline", "network-error", "network-wired-offline", "network-wired-no-route")
salias("status/network-wired-disconnected", "network-wired-unavailable")
salias("status/network-wireless-offline", "network-wireless-hardware-disabled")
salias("status/network-vpn", "network-vpn-acquiring")
salias("status/bluetooth-active", "bluetooth", "bluetooth-connected", "bluetooth-paired",
       "categories/preferences-system-bluetooth")
salias("status/bluetooth-disabled", "bluetooth-hardware-disabled")
salias("status/audio-volume-high", "audio-volume-overamplified", "categories/preferences-desktop-sound",
       "apps/multimedia-volume-control")
salias("status/microphone-sensitivity-high", "microphone-sensitivity-medium", "microphone-sensitivity-low",
       "devices/audio-input-microphone")
salias("status/microphone-sensitivity-muted", "microphone-disabled")
salias("status/battery-level-100", "battery", "battery-full")
salias("status/battery-level-100-charging", "battery-full-charging", "battery-full-charged",
       "battery-level-100-charged")
salias("status/battery-level-70", "battery-good")
salias("status/battery-level-70-charging", "battery-good-charging")
salias("status/battery-level-30", "battery-low")
salias("status/battery-level-30-charging", "battery-low-charging")
salias("status/battery-level-10", "battery-caution")
salias("status/battery-level-10-charging", "battery-caution-charging")
salias("status/battery-level-0", "battery-empty")
salias("status/battery-level-0-charging", "battery-empty-charging")
salias("status/battery-level-60", "categories/preferences-system-power")
salias("status/display-brightness", "display-brightness-high", "display-brightness-medium",
       "display-brightness-low", "weather-clear", "kite-theme-light")
salias("status/night-light", "night-light-disabled", "weather-clear-night")
salias("status/notifications", "notification",
       "categories/preferences-system-notifications")
salias("status/notifications-disabled", "notification-disabled", "notifications-disabled-dnd")
salias("status/changes-prevent", "locked")
salias("status/dialog-information", "actions/help-about", "actions/help-contents", "apps/help-browser")
salias("status/dialog-question", "actions/help-faq")
salias("status/dialog-password", "apps/preferences-desktop-user-password", "key")
salias("status/avatar-default", "user-info", "places/user-identity")
salias("status/content-loading", "process-working")
salias("status/software-update-available", "software-update-urgent", "apps/system-software-update")

# places and devices ----------------------------------------------------
sym("places", "folder", s_folder())
sym("places", "user-home", s_home())
sym("places", "user-desktop", box(1, 2, 14, 12, 2.5) + rrect(3, 9, 10, 1, 0))
sym("places", "folder-documents", s_page() + line(5.9, 8.3, 10.1, 8.3, 1.3) + line(5.9, 11, 10.1, 11, 1.3))
sym("places", "folder-download",
    line(8, 2.4, 8, 10.2) + pline([(4.6, 6.9), (8, 10.3), (11.4, 6.9)])
    + rline([(2.6, 10.9), (2.6, 13.5), (13.4, 13.5), (13.4, 10.9)], 1.2))
sym("places", "folder-music",
    circle(4.5, 11.9, 2.15) + circle(11.3, 10.3, 2.15)
    + line(5.9, 11.9, 5.9, 4.3) + line(12.7, 10.3, 12.7, 2.7) + line(5.9, 4.4, 12.7, 2.8, 1.9))
sym("places", "folder-pictures", s_picture())
sym("places", "folder-videos", s_film())
sym("places", "folder-templates", s_page() + rline([(5.8, 11.2), (5.8, 8.2), (10.2, 8.2), (10.2, 11.2)], 0.4, 1.2, closed=True))
sym("places", "folder-publicshare",
    circle(4, 8, 2.1) + circle(11.8, 3.9, 2.1) + circle(11.8, 12.1, 2.1)
    + line(4, 8, 11.8, 3.9, 1.3) + line(4, 8, 11.8, 12.1, 1.3))
sym("places", "folder-remote", s_globe())
sym("places", "user-trash", s_bin())
sym("places", "user-trash-full", s_bin(True))
S_SERVER = (rrect(1, 2, 14, 5, 1.6) + rrect(1, 9, 14, 5, 1.6)
            + circle(4, 4.5, 1, hole=True) + circle(4, 11.5, 1, hole=True)
            + rrect(7, 4, 5, 1, 0.5, hole=True) + rrect(7, 11, 5, 1, 0.5, hole=True))
sym("places", "network-server", S_SERVER)
sym("places", "start-here",
    rline([(8, 1.5), (12.9, 6.4), (8, 13.6), (3.1, 6.4)], 0.9, closed=True)
    + line(3.4, 6.4, 12.6, 6.4, 1.2) + line(8, 2, 8, 13, 1.2))
sym("devices", "drive-harddisk", box(1, 4, 14, 8, 2.5) + circle(11, 8, 1) + rrect(4, 7.5, 4, 1, 0.5))
sym("devices", "drive-removable-media",
    box(4, 5.6, 8, 8.9, 1.9) + rline([(5.75, 5.6), (5.75, 2.25), (10.25, 2.25), (10.25, 5.6)], 0.6)
    + circle(8, 10, 1))
sym("devices", "media-optical", ring(8, 8, 5.75) + ring(8, 8, 1.6, 1.3))
sym("devices", "media-flash",
    rline([(3.75, 2.25), (9.6, 2.25), (12.25, 4.9), (12.25, 13.75), (3.75, 13.75)], 1.4, closed=True)
    + line(6.1, 4.9, 6.1, 6.6, 1.2) + line(8.4, 4.9, 8.4, 6.6, 1.2))
sym("devices", "computer", box(2.75, 2.75, 10.5, 8, 1.9) + line(1.4, 12.9, 14.6, 12.9))
sym("devices", "phone", box(4, 1.25, 8, 13.5, 2.2) + line(7, 12, 9, 12, 1.2))
sym("devices", "printer", s_printer())
sym("devices", "input-keyboard", s_keyboard())
sym("devices", "input-mouse", box(4.1, 1.5, 7.8, 13, 3.9) + line(8, 4.4, 8, 6.6, 1.4))
sym("devices", "input-touchpad", box(1.5, 2.5, 13, 11, 2.1) + line(2.3, 9.6, 13.7, 9.6, 1.2) + line(8, 9.6, 8, 12.9, 1.2))
sym("devices", "video-display", s_screen() + line(8, 11.2, 8, 13.4) + line(5.2, 13.6, 10.8, 13.6))
# "Your screen is being shared" (kiteshell/screenshare.py, drawn red in the tray): the
# screen with an arrow going up out of its middle, as Windows' share-screen sign
sym("status", "kite-screen-share", s_screen() + line(8, 11.2, 8, 13.4) + line(5.2, 13.6, 10.8, 13.6)
    + pline([(8.5, 8.5), (8.5, 5.5)]) + pline([(6.5, 7.5), (8.5, 5.5), (10.5, 7.5)]))
# The microphone and the camera in use (kiteshell/privacy.py, red in the tray beside
# it, as Windows 11's): the plain microphone, and a video camera (a body and its
# lens cone) where the camera's own icon is a still camera
# Cast (kiteshell/castui.py: the Quick settings tile, Super+K, the tray while
# casting), as Windows' cast glyph: a screen whose bottom-left corner is open,
# with a dot and two waves coming out of that corner
# (the waves' ends on pixel centres, so they meet the edges crisply)
S_CAST_WAVES = circle(2, 13, 1.0) + arc(1.5, 13.5, 3, 0, 90) + arc(1.5, 13.5, 6, 0, 90)
sym("status", "kite-cast", rline([(1.5, 5.5), (1.5, 2.5), (14.5, 2.5), (14.5, 13.5), (9.5, 13.5)], 1.9)
    + S_CAST_WAVES)
# Its projection modes, as Windows' Win+P: two screens, one in front of the
# other (Duplicate: both alike; Second screen only: the one behind faint), and
# one wide screen in two halves (Extend: one picture across both)
S_SCREEN_FRONT = box(1, 6, 10, 8, 1.4)
S_SCREEN_BEHIND = cut([box(5, 2, 10, 8, 1.4)], rrect(0, 5, 12, 10, 1.4))
sym("status", "kite-cast-duplicate", S_SCREEN_BEHIND, S_SCREEN_FRONT)
sym("status", "kite-cast-extend", box(0, 3, 16, 9, 1.4) + line(8, 4, 8, 11) + line(5, 13.5, 11, 13.5))
sym("status", "kite-cast-second", cut([dim(box(5, 2, 10, 8, 1.4))], rrect(0, 5, 12, 10, 1.4)), S_SCREEN_FRONT)
sym("status", "kite-microphone-in-use", s_mic())
sym("status", "kite-camera-in-use", box(1, 3.5, 9.5, 9, 2)
    + poly([(11.5, 6.6), (15, 4.4), (15, 11.6), (11.5, 9.4)]))
sym("devices", "audio-speakers", box(3, 1, 10, 14, 2.5) + circle(8, 10, 2) + circle(8, 5, 1))
sym("devices", "audio-headphones",
    arc(8, 8.6, 5.35, -90, 90) + rrect(1.9, 8.4, 3.3, 5.6, 1.4) + rrect(10.8, 8.4, 3.3, 5.6, 1.4))
sym("devices", "camera",
    rline([(1.5 + 0.75, 4.75), (5, 4.75), (6.2, 2.9), (9.8, 2.9), (11, 4.75), (13.75, 4.75), (13.75, 12.75),
           (2.25, 12.75)], 1.4, closed=True) + ring(8, 8.6, 2.2, 1.4))
sym("devices", "fingerprint",
    arc(8, 9, 6.5, -58, 58, 1) + arc(8, 9, 4, -90, 90, 1)
    + line(4.5, 9, 4.5, 12.5, 1) + line(11.5, 9, 11.5, 13.5, 1)
    + arc(8, 9, 1.5, -90, 90, 1) + line(6.5, 9, 6.5, 14.5, 1) + line(9.5, 9, 9.5, 12.5, 1))
salias("places/folder", "folder-open", "mimetypes/inode-directory", "folder-drag-accept")
salias("places/user-home", "actions/go-home-alt")
salias("places/folder-download", "folder-downloads", "actions/document-save-download")
salias("places/folder-pictures", "apps/image-viewer", "mimetypes/image-x-generic",
       "categories/preferences-desktop-wallpaper", "actions/insert-image")
salias("places/folder-videos", "mimetypes/video-x-generic", "devices/camera-video", "devices/camera-web")
salias("places/folder-music", "mimetypes/audio-x-generic")
salias("places/folder-documents", "mimetypes/text-x-generic", "mimetypes/x-office-document")
salias("places/folder-remote", "categories/preferences-system-network")
salias("places/start-here", "apps/kiteos", "distributor-logo")
salias("devices/drive-harddisk", "drive-harddisk-solidstate", "drive-harddisk-system", "drive-multidisk")
salias("devices/drive-removable-media", "drive-removable-media-usb", "media-removable")
salias("devices/media-optical", "drive-optical", "media-optical-cd-audio")
salias("devices/computer", "computer-laptop")
salias("devices/phone", "phone-apple-iphone", "smartphone")
salias("devices/video-display", "display", "categories/preferences-desktop-display")
salias("devices/input-keyboard", "categories/preferences-desktop-keyboard")
salias("devices/input-mouse", "categories/preferences-desktop-peripherals")
salias("devices/audio-speakers", "audio-card")
salias("devices/audio-headphones", "audio-headset")
salias("devices/camera", "camera-photo")
salias("devices/fingerprint", "auth-fingerprint")
salias("devices/printer", "printer-network")

# Settings pages and apps -----------------------------------------------
sym("categories", "preferences-system-time", s_clock())
# Region and language: a globe (outline, one meridian, the equator)
sym("categories", "preferences-desktop-locale", ring(8, 8, 6.2),
    cut([ellipse(8, 8, 3.0, 6.2)], ellipse(8, 8, 1.6, 4.8)), line(2.2, 8, 13.8, 8))
salias("categories/preferences-desktop-locale", "globe")
# A calendar page with two rings and two days marked (Region > Short date)
sym("apps", "office-calendar", box(2, 2.5, 12, 11.5, 2), line(2.6, 6.3, 13.4, 6.3),
    line(5, 1.3, 5, 3.6), line(11, 1.3, 11, 3.6), rrect(4.6, 8.6, 2, 2, 0.5), rrect(9.4, 8.6, 2, 2, 0.5))
sym("categories", "preferences-system-users",
    ring(5.6, 5.2, 2.2) + arc(5.6, 14.6, 4.9, -64, 64)
    + arc(11.1, 5.2, 2.2, -20, 200) + arc(11.1, 14.6, 4.9, 8, 64))
sym("categories", "preferences-desktop-apps",
    "".join(box(x, y, 5.4, 5.4, 1.6) for x, y in ((1.9, 1.9), (8.7, 1.9), (1.9, 8.7)))
    + line(11.4, 9, 11.4, 13.8, 1.4) + line(9, 11.4, 13.8, 11.4, 1.4))
sym("categories", "preferences-system-drivers",
    box(3.6, 3.6, 8.8, 8.8, 1.9) + rrect(6.4, 6.4, 3.2, 3.2, 0.7)
    + "".join(line(*a, *b, 1.3) for v in (6.25, 9.75)
              for a, b in (((v, 1.5), (v, 3.2)), ((v, 12.8), (v, 14.5)), ((1.5, v), (3.2, v)), ((12.8, v), (14.5, v)))))
def s_palette():
    """A painter's palette: a round board with a thumb notch at the lower right."""
    p, q = polar(8, 8, 5.75, 112), polar(8, 8, 5.75, 168)
    n = polar(8, 8, 6.9, 140)
    # the notch runs round n on the side that faces the middle of the board
    a, b = ang(n, q), ang(n, p)
    mid = polar(n[0], n[1], 1, (a + ((b - a) % 360) / 2))
    notch = arcp(n, q, p) if math.hypot(mid[0] - 8, mid[1] - 8) < math.hypot(n[0] - 8, n[1] - 8) else arcp(n, p, q)
    return (arc(8, 8, 5.75, 168, 472) + notch
            + circle(5.1, 8.6, 1) + circle(6.3, 5.3, 1) + circle(9.7, 5.1, 1))


sym("categories", "preferences-desktop-appearance", s_palette())
sym("categories", "applications-system", s_gear())
salias("categories/applications-system", "apps/kite-shell-settings")
sym("apps", "utilities-terminal",
    box(1.25, 2.5, 13.5, 11, 2.1) + pline([(4.2, 6), (6.4, 8), (4.2, 10)], 1.3) + line(8, 10.2, 11.2, 10.2, 1.3))
sym("apps", "accessories-text-editor",
    xf(s_pencil(), "translate(0.6 -1.2)") , line(2.6, 14.1, 13.4, 14.1, 1.3))
sym("apps", "accessories-calculator",
    box(2.9, 1.5, 10.2, 13, 2.1) + rrect(5.2, 3.9, 5.6, 2.5, 0.7)
    + "".join(circle(x, y, 0.85) for x in (6, 10) for y in (8.9, 11.6)))
sym("apps", "utilities-system-monitor",
    box(1.25, 2.5, 13.5, 11, 2.1) + pline([(3.6, 8.6), (5.6, 8.6), (7, 5.6), (9, 10.6), (10.3, 8.6), (12.4, 8.6)], 1.2))
sym("apps", "system-software-install",
    rline([(3.2, 5.4), (12.8, 5.4), (12.1, 13.6), (3.9, 13.6)], 1.4, closed=True)
    + arc(8, 5.4, 2.6, -90, 90, 1.3) + line(8, 7.6, 8, 11.2, 1.2) + pline([(6.4, 9.7), (8, 11.3), (9.6, 9.7)], 1.2))
salias("categories/preferences-system-time", "actions/document-open-recent", "apps/clock")
salias("categories/preferences-system-users", "apps/system-users")
salias("categories/applications-system", "apps/preferences-system", "preferences-other",
       "apps/preferences-desktop")
salias("categories/preferences-desktop-appearance", "apps/preferences-desktop-theme")
salias("apps/utilities-terminal", "kite-terminal", "terminal")
salias("apps/accessories-text-editor", "kite-text", "text-editor")
salias("apps/accessories-calculator", "kite-calc")
salias("apps/utilities-system-monitor", "kite-tasks")
salias("apps/system-software-install", "kite-apps", "categories/applications-other")
salias("categories/preferences-system-drivers", "apps/kite-drivers", "devices/cpu")

# symbolic file types (compact lists)
sym("mimetypes", "package-x-generic",
    rline([(8, 1.9), (13.5, 4.8), (13.5, 11.2), (8, 14.1), (2.5, 11.2), (2.5, 4.8)], 0.9, closed=True)
    + pline([(2.9, 5), (8, 7.8), (13.1, 5)], 1.3) + line(8, 7.8, 8, 13.6, 1.3))
sym("mimetypes", "application-x-executable", s_gear())
sym("mimetypes", "text-x-script", s_page() + pline([(5.7, 8.3), (7.5, 9.9), (5.7, 11.5)], 1.2) + line(8.6, 11.6, 10.4, 11.6, 1.2))
sym("mimetypes", "application-pdf", s_page() + line(5.9, 8.3, 10.1, 8.3, 1.3) + line(5.9, 11, 8.4, 11, 1.3))
salias("mimetypes/package-x-generic", "application-x-archive", "application-zip")


# ───────────────────────── symbolic: the rest of the standard set ─────────────────────────
# Names from the freedesktop Icon Naming Specification and GTK 3 that KiteOS did
# not draw yet (see COVERAGE.md). Same hand: 1 px lines on the pixel grid.

def s_calendar():
    return box(1.5, 2.5, 13, 12, 2) + line(2, 6, 14, 6, 1) + line(5, 1, 5, 3.5, 1) + line(11, 1, 11, 3.5, 1)


def s_mail():
    return box(1, 3, 14, 10, 2) + pline([(2.5, 4.5), (8, 9), (13.5, 4.5)])


def s_phone():
    return box(4, 1, 8, 14, 2) + line(7, 12, 9, 12, 1)


def s_cloud(ox=0.0, oy=0.0):
    """A cloud outline: three bumps on a flat base (base y = 12.5 + oy)."""
    lc, tc, rc = (4.5 + ox, 10 + oy), (8.5 + ox, 7.5 + oy), (11.8 + ox, 10 + oy)
    lr, tr, rr = 2.5, 3.6, 2.5
    lt = min(circles_meet(lc, lr, tc, tr), key=lambda p: p[1])
    trp = min(circles_meet(tc, tr, rc, rr), key=lambda p: p[1])
    base_l, base_r = (lc[0], lc[1] + lr), (rc[0], rc[1] + rr)
    return (arcp(lc, base_l, lt, 1) + arcp(tc, lt, trp, 1) + arcp(rc, trp, base_r, 1)
            + _capsule(base_l[0], base_l[1], base_r[0], base_r[1], 1))


def s_lines(rows):
    """Text lines: rows of (x0, x1) at y 3.5, 6.5, 9.5, 12.5."""
    return "".join(line(a, y, b, y, 1) for (a, b), y in zip(rows, (3.5, 6.5, 9.5, 12.5)))


# actions
sym("actions", "contact-new", s_person(6.5, 0.9) + line(12.5, 2.5, 12.5, 7.5, 1) + line(10, 5, 15, 5, 1))
sym("actions", "appointment-new", s_calendar() + line(8, 8.5, 8, 12.5, 1) + line(6, 10.5, 10, 10.5, 1))
sym("actions", "window-new", box(1.5, 2.5, 13, 11, 2) + line(2, 5.5, 14, 5.5, 1)
    + line(8, 7.5, 8, 11.5, 1) + line(6, 9.5, 10, 9.5, 1))
sym("actions", "document-print-preview", s_page() + ring(7.5, 9, 2.2, 1) + line(9.2, 10.7, 11, 12.5, 1))
sym("actions", "folder-move", s_folder() + line(5, 9, 10.5, 9, 1) + pline([(8.5, 7), (10.5, 9), (8.5, 11)], 1))
sym("actions", "folder-copy", s_folder() + line(8, 7, 8, 11, 1) + line(6, 9, 10, 9, 1))
for _n, _rows in (("format-justify-left", [(2, 14), (2, 10), (2, 14), (2, 9)]),
                  ("format-justify-center", [(2, 14), (4, 12), (2, 14), (5, 11)]),
                  ("format-justify-right", [(2, 14), (6, 14), (2, 14), (7, 14)]),
                  ("format-justify-fill", [(2, 14), (2, 14), (2, 14), (2, 14)])):
    sym("actions", _n, s_lines(_rows))
sym("actions", "format-indent-more", s_lines([(2, 14), (7, 14), (7, 14), (2, 14)])
    + pline([(2.5, 6), (4.5, 8), (2.5, 10)], 1))
sym("actions", "format-indent-less", s_lines([(2, 14), (7, 14), (7, 14), (2, 14)])
    + pline([(4.5, 6), (2.5, 8), (4.5, 10)], 1))
sym("actions", "format-text-direction-ltr", line(3, 3.5, 13, 3.5, 1) + line(3, 7, 10, 7, 1)
    + line(3, 11.5, 13, 11.5, 1) + pline([(11, 9.5), (13, 11.5), (11, 13.5)], 1))
sym("actions", "format-text-direction-rtl", line(3, 3.5, 13, 3.5, 1) + line(6, 7, 13, 7, 1)
    + line(3, 11.5, 13, 11.5, 1) + pline([(5, 9.5), (3, 11.5), (5, 13.5)], 1))
sym("actions", "format-text-bold", box(3, 2, 8, 6.5, 2.5, 3) + box(3, 7, 9.5, 7, 2.5, 3))
sym("actions", "format-text-italic", line(9.5, 3, 6.5, 13, 1) + line(7, 2.5, 12, 2.5, 1) + line(4, 13.5, 9, 13.5, 1))
sym("actions", "format-text-underline", line(4.5, 2, 4.5, 8, 1) + line(11.5, 2, 11.5, 8, 1)
    + arc(8, 8, 3.5, 90, 270, 1) + line(3, 14.5, 13, 14.5, 1))
sym("actions", "format-text-strikethrough", arc(8, 5.25, 2.75, 180, 420, 1) + arc(8, 10.75, 2.75, 0, 240, 1)
    + line(2.5, 8, 13.5, 8, 1))
sym("actions", "go-top", line(2.5, 2.5, 13.5, 2.5, 1) + line(8, 5, 8, 14, 1) + pline([(4, 9), (8, 5), (12, 9)], 1))
sym("actions", "go-bottom", line(2.5, 13.5, 13.5, 13.5, 1) + line(8, 2, 8, 11, 1) + pline([(4, 7), (8, 11), (12, 7)], 1))
sym("actions", "go-first", line(2.5, 2.5, 2.5, 13.5, 1) + line(5, 8, 14, 8, 1) + pline([(9, 4), (5, 8), (9, 12)], 1))
sym("actions", "go-last", line(13.5, 2.5, 13.5, 13.5, 1) + line(2, 8, 11, 8, 1) + pline([(7, 4), (11, 8), (7, 12)], 1))
sym("actions", "insert-link", xf(box(0.5, 5.5, 8.5, 5, 2.5) + box(7, 5.5, 8.5, 5, 2.5), "rotate(-45 8 8)"))
sym("actions", "insert-object", box(2, 2, 12, 12, 2) + line(8, 5, 8, 11, 1) + line(5, 8, 11, 8, 1))
sym("actions", "insert-text", line(3, 3, 13, 3, 1) + line(8, 3, 8, 13.5, 1) + line(6, 13.5, 10, 13.5, 1))
sym("actions", "mail-message-new", s_mail())
sym("actions", "mail-send-receive", line(5, 2.5, 5, 13.5, 1) + pline([(2.5, 5), (5, 2.5), (7.5, 5)], 1)
    + line(11, 2.5, 11, 13.5, 1) + pline([(8.5, 11), (11, 13.5), (13.5, 11)], 1))
sym("actions", "mail-reply-all", xf(S_UNDO, "translate(2 0)"), pline([(4.5, 9.5), (1.5, 6), (4.5, 2.5)], 1))
salias("actions/edit-delete", "mail-mark-junk")
sym("actions", "object-flip-horizontal", rline([(6.5, 3), (6.5, 13), (1.5, 13)], 0.5, 1, closed=True)
    + rpoly([(9.5, 3), (9.5, 13), (14.5, 13)], 0.5) + "".join(rrect(7.5, y, 1, 1, 0) for y in (2, 5, 8, 11, 14)))
# upside down: a wedge and its mirror image across the dotted line, their long
# sides away from it. Turning the drawing above a quarter, as before, made the
# two halves one big "play" arrow (audit 2026-12-03 item 30).
sym("actions", "object-flip-vertical", rline([(2.5, 1.5), (13.5, 1.5), (2.5, 6.5)], 0.5, 1, closed=True)
    + rpoly([(2, 15), (14, 15), (2, 9)], 0.5) + "".join(rrect(x, 7.5, 1, 1, 0) for x in (2, 5, 8, 11, 14)))
sym("actions", "tools-check-spelling", pline([(1.5, 10), (4.5, 2), (7.5, 10)], 1) + line(2.7, 7, 6.3, 7, 1)
    + pline([(7.5, 12), (9.5, 14), (14.5, 8.5)], 1))
salias("actions/contact-new", "address-book-new")
salias("actions/system-log-out", "application-exit")
salias("devices/phone", "actions/call-start")
sym("actions", "call-stop", slashed(s_phone()))
salias("actions/document-properties", "document-page-setup")
salias("actions/edit-undo", "document-revert", "mail-reply-sender", "status/mail-replied")
salias("actions/edit-redo", "go-jump", "mail-forward")
salias("emblems/emblem-important", "actions/mail-mark-important")
salias("emblems/emblem-ok", "actions/mail-mark-notjunk")

# status
sym("status", "mail-unread", cut([s_mail()], circle(13, 3.5, 3.4)), circle(13, 3.5, 2.2))
sym("status", "mail-read", rline([(1.5, 7), (8, 2.5), (14.5, 7), (14.5, 13.5), (1.5, 13.5)], 1.5, 1, closed=True)
    + pline([(2.5, 7.5), (8, 11), (13.5, 7.5)], 1))
sym("status", "mail-attachment", line(10.5, 4, 10.5, 11, 1) + arc(8, 11, 2.5, 90, 270, 1) + line(5.5, 11, 5.5, 5, 1)
    + arc(7.25, 5, 1.75, 270, 450, 1) + line(9, 5, 9, 10.5, 1))
salias("status/mail-unread", "actions/mail-mark-unread")
salias("status/mail-read", "actions/mail-mark-read")
salias("status/security-high", "mail-signed", "mail-signed-verified")
sym("status", "appointment-missed", s_calendar() + line(6, 8.5, 10, 12.5, 1) + line(10, 8.5, 6, 12.5, 1))
sym("status", "appointment-soon", s_calendar() + pline([(8, 8), (8, 10.5), (10, 11.5)], 1))
sym("status", "task-due", s_calendar() + pline([(5, 10.5), (7, 12.5), (11, 8.5)], 1))
sym("status", "task-past-due", s_calendar() + line(8, 8, 8, 10.5, 1) + circle(8, 12.6, 0.8))
sym("status", "media-playlist-repeat", rline([(2.5, 9), (2.5, 4.5), (12.5, 4.5)], 2, 1)
    + pline([(10.5, 2.5), (12.5, 4.5), (10.5, 6.5)], 1)
    + rline([(13.5, 7), (13.5, 11.5), (3.5, 11.5)], 2, 1) + pline([(5.5, 9.5), (3.5, 11.5), (5.5, 13.5)], 1))
sym("status", "media-playlist-repeat-song", *SYM_LAYERS["media-playlist-repeat"],    # Music: repeat this song
    pline([(6.8, 7.2), (8.2, 6.2), (8.2, 9.8)], 1))
sym("status", "media-playlist-shuffle", pline([(1.5, 4.5), (4.5, 4.5), (10.5, 11.5), (13.5, 11.5)], 1)
    + pline([(1.5, 11.5), (4.5, 11.5), (10.5, 4.5), (13.5, 4.5)], 1)
    + pline([(11.5, 2.5), (13.5, 4.5), (11.5, 6.5)], 1) + pline([(11.5, 9.5), (13.5, 11.5), (11.5, 13.5)], 1))
salias("actions/go-down", "status/network-receive")
salias("actions/go-up", "status/network-transmit")
sym("status", "network-wired-acquiring", dim(s_net()))
sym("status", "bluetooth-acquiring", dim(S_RUNE))
sym("status", "printer-error", cut([s_printer()], circle(12.5, 12.5, 3.6)),
    line(11, 11, 14, 14, 1) + line(14, 11, 11, 14, 1))
salias("actions/view-refresh", "status/sync-synchronizing")
salias("status/dialog-error", "sync-error")
sym("status", "user-away", cut([circle(8, 8, 6.5)], pline([(8, 4.5), (8, 8.5), (10.5, 10)], 1.4)))
salias("status/user-away", "user-idle")
sym("status", "user-offline", ring(8, 8, 5.5, 1))
sym("status", "image-missing", slashed(s_picture()))
salias("status/content-loading", "image-loading")
salias("places/folder", "status/folder-visiting")
salias("status/dialog-warning", "weather-severe-alert")
sym("status", "weather-overcast", s_cloud(0, -0.5))
sym("status", "weather-few-clouds", cut([ring(5.5, 5.5, 2.5, 1)
                                         + "".join(line(*polar(5.5, 5.5, 4, a), *polar(5.5, 5.5, 5, a), 1)
                                                   for a in (270, 315, 0, 45))], circle(10, 10.5, 5)),
    s_cloud(1.5, 1))
sym("status", "weather-few-clouds-night", cut([s_moon(5, 5, 3.6)], circle(10, 10.5, 5)), s_cloud(1.5, 1))
sym("status", "weather-fog", line(2, 4.5, 14, 4.5, 1) + line(3.5, 8, 12.5, 8, 1) + line(2, 11.5, 14, 11.5, 1))
sym("status", "weather-showers", s_cloud(0, -2.5) + "".join(line(x, 12.5, x - 1, 14.5, 1) for x in (5.5, 8.5, 11.5)))
sym("status", "weather-showers-scattered", s_cloud(0, -2.5) + line(6.5, 12.5, 5.5, 14.5, 1)
    + line(10.5, 12.5, 9.5, 14.5, 1))
sym("status", "weather-snow", s_cloud(0, -2.5) + "".join(circle(x, y, 0.8) for x, y in ((5, 13), (8, 14.3), (11, 13))))
sym("status", "weather-storm", s_cloud(0, -2.5) + rpoly([(8.5, 10.5), (6.5, 13), (8, 13), (7, 15.5), (10, 12.3), (8.5, 12.3)],
                                                       0.2))

# devices
sym("devices", "input-gaming", box(0.5, 4, 15, 8.5, 4) + line(3.5, 8.5, 6.5, 8.5, 1) + line(5, 7, 5, 10, 1)
    + circle(10.5, 7.5, 0.8) + circle(12, 9.5, 0.8))
sym("devices", "input-tablet", box(1, 3, 14, 10, 2) + line(9, 10, 13.5, 1.5, 1) + line(4, 10, 7.5, 10, 1))
sym("devices", "media-floppy", rline([(2.5, 2.5), (11, 2.5), (13.5, 5), (13.5, 13.5), (2.5, 13.5)], 1.5, 1, closed=True)
    + box(5, 2, 5, 4, 0.5) + box(4.5, 9, 7, 5, 0.5))
sym("devices", "media-tape", box(1, 3.5, 14, 9, 2) + ring(5.5, 7.5, 1.5, 1) + ring(10.5, 7.5, 1.5, 1)
    + line(4, 10.5, 12, 10.5, 1))
sym("devices", "modem", box(1, 7.5, 14, 6, 2) + "".join(circle(x, 10.5, 0.8) for x in (4.5, 7, 9.5))
    + line(12.5, 7.5, 12.5, 2.5, 1))
sym("devices", "scanner", box(1, 7.5, 14, 6, 2) + line(1.5, 5.5, 13.5, 2.5, 1) + line(4, 10.5, 9, 10.5, 1))
salias("devices/phone", "pda", "multimedia-player")
sym("devices", "auth-face", "".join(rline(rotp([(1.5, 5), (1.5, 1.5), (5, 1.5)], a), 1.5, 1) for a in (0, 90, 180, 270))
    + circle(6, 6.5, 0.8) + circle(10, 6.5, 0.8) + arc(8, 8, 3.5, 115, 245, 1))

# emblems
sym("emblems", "emblem-symbolic-link", box(1.5, 1.5, 13, 13, 2) + line(5, 11, 11, 5, 1) + pline([(6.5, 5), (11, 5), (11, 9.5)], 1))
sym("emblems", "emblem-unreadable", ring(8, 8, 6, 1) + line(4, 12, 12, 4, 1))
salias("places/folder-documents", "emblems/emblem-documents")
salias("places/folder-download", "emblems/emblem-downloads")
salias("actions/mail-message-new", "emblems/emblem-mail")
salias("places/folder-pictures", "emblems/emblem-photos")
salias("status/changes-prevent", "emblems/emblem-readonly")
salias("actions/view-refresh", "emblems/emblem-synchronized")

# categories and apps (also the white glyphs of the coloured tiles)
sym("categories", "applications-engineering", pline([(3.5, 14), (8, 4), (12.5, 14)], 1) + ring(8, 3.5, 1.5, 1)
    + line(4.5, 10.5, 11.5, 10.5, 1))
sym("categories", "applications-science", rline([(6, 2), (6, 6.5), (2.5, 13.5), (13.5, 13.5), (10, 6.5), (10, 2)], 1, 1)
    + line(5, 2, 11, 2, 1) + line(4.5, 10, 11.5, 10, 1))
sym("categories", "accessories-dictionary", box(2.5, 1.5, 11, 13, 1.5) + line(5.5, 2, 5.5, 14, 1)
    + line(7.5, 5, 11, 5, 1) + line(7.5, 7.5, 11, 7.5, 1))
sym("categories", "preferences-desktop-accessibility", circle(8, 3, 1.5) + line(2.5, 6, 13.5, 6, 1)
    + line(8, 6, 8, 10, 1) + line(8, 10, 5, 14, 1) + line(8, 10, 11, 14, 1))
salias("categories/preferences-desktop-appearance", "categories/applications-graphics")

sym("categories", "emoji-people", ring(8, 8, 6, 1) + circle(6, 6.5, 0.8) + circle(10, 6.5, 0.8)
    + arc(8, 8.5, 3, 115, 245, 1))
sym("categories", "emoji-food", rline([(3, 5), (3, 11), (5, 13.5), (9, 13.5), (11, 11), (11, 5)], 1.5, 1, closed=True)
    + arc(11, 8.5, 2, 0, 180, 1))
sym("categories", "emoji-objects", arc(8, 6.5, 4.5, 225, 495, 1) + line(6, 10, 6, 12, 1) + line(10, 10, 10, 12, 1)
    + line(6, 12.5, 10, 12.5, 1) + line(7, 14.5, 9, 14.5, 1))
sym("categories", "emoji-flags", line(3.5, 2, 3.5, 14.5, 1)
    + rline([(3.5, 2.5), (12.5, 2.5), (10.5, 5.5), (12.5, 8.5), (3.5, 8.5)], 0.5, 1, closed=True))
salias("categories/preferences-system-time", "categories/emoji-recent")
salias("status/avatar-default", "categories/emoji-body")
salias("status/power-profile-power-saver", "categories/emoji-nature")
salias("status/airplane-mode", "categories/emoji-travel")
salias("places/folder-remote", "categories/emoji-activities")
salias("emblems/emblem-favorite", "categories/emoji-symbols")


# ───────────────────────────── coloured sets ─────────────────────────────
# A coloured icon is a list of shapes, each {d, fill, ...}; fill is a colour
# or lg(...). Shapes marked cast (by default those with a gradient) also cast
# a faint contact shadow (one translucent copy about 1 px lower). Apps, places
# and devices are drawn in a 108-unit frame centred on 54,54 (the frame of the
# owner's Android family generator, so shapes and ideas carry over), scaled
# into the 64-unit box; file types are drawn straight in the 64-unit box.
GRID = False

# VIVIDNESS turns the whole coloured set up from calm (0) towards lively (3):
# richer hues, a stronger two-tone gradient, a light edge along the top and left
# of each object, a stronger contact shadow and more contrast between layers.
# Try another level without touching the default: KITE_ICONS_VIVIDNESS=2 kite-icons.py DIR
VIVIDNESS = int(os.environ.get("KITE_ICONS_VIVIDNESS", "3"))      # the owner chose 3 on 2026-12-01


def vivid(c):
    """A colour with the VIVIDNESS boost: more saturated and a touch deeper."""
    if not VIVIDNESS or not (isinstance(c, str) and c.startswith("#") and len(c) == 7):
        return c
    import colorsys
    h, l, s = colorsys.rgb_to_hls(*(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)))
    if s < 0.22:                           # greys: mid and dark ones lean towards the accent blue
        return mix(c, "#3D6FD0", 0.07 * VIVIDNESS) if 0.18 < l < 0.75 else c
    s, l = min(1.0, s * (1 + 0.3 * VIVIDNESS)), max(0.0, l - 0.02 * VIVIDNESS)
    if 0.58 < h < 0.8:                     # blue to violet goes electric first: hold it back (owner's level 3)
        s = min(s, 0.62)
    if h < 0.045 or h > 0.97:              # so do red and coral
        s = min(s, 0.72)
    return "#" + "".join(f"{round(v * 255):02X}" for v in colorsys.hls_to_rgb(h, l, s))


def lg(x1, y1, x2, y2, c1, c2):
    """A top-left to bottom-right gradient (or any direction) in user units."""
    return ("lg", x1, y1, x2, y2, c1, c2)


def shp(d, fill, opacity=1.0, transform=None, clip=None, stroke=None, sw=0.0, evenodd=False, cast=None,
        band=None, joined=False):
    """One shape. band: the soft white highlight along the top of a pop() surface;
    None leaves it to coloured_svg() (main layers get it), False keeps it off.
    joined: the path is several pieces that overlap, so its light edge is drawn
    from the whole silhouette (a stroke would show the seams)."""
    return {"d": d, "fill": fill, "opacity": opacity, "transform": transform, "clip": clip,
            "stroke": stroke, "sw": sw, "evenodd": evenodd, "cast": cast, "band": band,
            "joined": joined}


# ── The folder's pop, for every colour (owner, 2026-12-02: "I want all icon in
# same pop as folder icon"). What the folder does, made general:
#   * a gentle two-stop vertical gradient per surface: a little lighter and
#     warmer at the top, a little deeper and richer at the bottom. The bottom
#     keeps its saturation and, for orange to yellow, a floor under its
#     lightness, so it never goes brown or muddy (mixing with black did);
#   * a back layer slightly darker and calmer than the front layer;
#   * a soft white band (35 %) along the top edge of each main surface;
#   * the existing caps on blue-violet and red, and a new one on green to cyan,
#     so a lighter gradient never turns neon.
# The stops are final colours: _paint does not boost them again.
POP_TOP_L, POP_BOTTOM_L = 0.07, 0.06       # lighter at the top, deeper at the bottom
POP_TOP_TURN, POP_BOTTOM_TURN = 4.0, 2.0   # degrees of hue towards / away from the light
POP_BACK_L, POP_BACK_S = 0.08, 0.88        # a back layer: darker, a touch calmer
POP_LIGHTS = (55.0, 195.0)                 # the "light" hues a top turns towards: yellow, sky
BAND_ALPHA, BAND_UNITS = 0.35, 2.2         # the highlight along the top, as on the folder
BAND_MIN = 14                              # surfaces lower than this get no band


def _hls(c):
    import colorsys
    h, l, s = colorsys.rgb_to_hls(*(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)))
    return h * 360, l, s


def _hex(h, l, s):
    import colorsys
    r = colorsys.hls_to_rgb((h % 360) / 360, max(0.0, min(1.0, l)), max(0.0, min(1.0, s)))
    return "#" + "".join(f"{round(v * 255):02X}" for v in r)


def _turn(h, deg):
    """The hue moved deg degrees towards the nearest light hue (away when negative)."""
    def dist(a):
        return (a - h + 180) % 360 - 180
    to = min((dist(a) for a in POP_LIGHTS), key=abs)
    if abs(to) < 1e-6:
        return h
    if deg > 0:                            # towards the light, never past it
        return h + math.copysign(min(deg, abs(to)), to)
    return h - math.copysign(-deg, to)


def _pop_cap(h, s):
    if 210 < h < 290:                      # blue to violet: vivid()'s cap
        return min(s, 0.62)
    if h < 16 or h > 349:                  # red and coral: vivid()'s cap
        return min(s, 0.72)
    if 80 < h < 200:                       # green to cyan goes neon when lighter
        return min(s, 0.70)
    if 16 <= h < 34:                       # so does orange (amber and yellow may stay full, as the folder)
        return min(s, 0.88)
    return s


def pop_stops(c, back=False):
    """The top and bottom colours of a surface of colour c, the folder's way."""
    h, l, s = _hls(c)
    vh, _vl, vs = _hls(vivid(c))
    if s < 0.22:                           # greys: vivid()'s lean to the accent blue, own lightness
        top, bot = (vh, min(l + POP_TOP_L + 0.01, 0.97), vs), (vh, l - POP_BOTTOM_L, vs)
    else:
        s = _pop_cap(h, min(1.0, vs + 0.04))
        floor = 0.47 if 15 < h < 75 else 0.0          # orange to yellow: never brown
        top = (_turn(h, POP_TOP_TURN), min(l + POP_TOP_L, 0.95), s)
        bot = (_turn(h, -POP_BOTTOM_TURN), max(l - POP_BOTTOM_L, floor), s)
    if back:
        top, bot = [(a, b - POP_BACK_L, cc * POP_BACK_S) for a, b, cc in (top, bot)]
    return _hex(*top), _hex(*bot)


def pop(c, y1, y2, back=False):
    """A surface of colour c from y1 to y2 (its top and bottom), the folder's way."""
    return ("pop", y1, y2) + pop_stops(c, back)


def _paint(fill, defs):
    if not isinstance(fill, tuple):
        return vivid(fill)
    if fill[0] == "pop":                   # final colours; a fifth item is the band's depth
        _, y1, y2, c1, c2, *band = fill
        key = fill
        for gid, k in defs["grads"]:
            if k == key:
                return f"url(#{gid})"
        gid = f"g{len(defs['grads'])}"
        defs["grads"].append((gid, key))
        stops = f'<stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/>'
        if band and y2 - y1 > 0:
            t = min(band[0] / (y2 - y1), 0.3)
            under = mix(c1, c2, t)
            stops = (f'<stop offset="0" stop-color="{mix(c1, "#FFFFFF", BAND_ALPHA)}"/>'
                     f'<stop offset="{f(t)}" stop-color="{mix(under, "#FFFFFF", BAND_ALPHA)}"/>'
                     f'<stop offset="{f(t)}" stop-color="{under}"/><stop offset="1" stop-color="{c2}"/>')
        defs["out"].append(f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="0" y1="{f(y1)}" '
                           f'x2="0" y2="{f(y2)}">{stops}</linearGradient>')
        return f"url(#{gid})"
    for gid, key in defs["grads"]:
        if key == fill:
            return f"url(#{gid})"
    gid = f"g{len(defs['grads'])}"
    defs["grads"].append((gid, fill))
    if fill[0] == "hl":                    # the light edge: white fading out from the top left
        defs["out"].append(f'<linearGradient id="{gid}" x1="0" y1="0" x2=".35" y2="1">'
                           f'<stop offset="0" stop-color="#FFFFFF" stop-opacity="{f(fill[1])}"/>'
                           '<stop offset=".6" stop-color="#FFFFFF" stop-opacity="0"/></linearGradient>')
        return f"url(#{gid})"
    kind, x1, y1, x2, y2, c1, c2 = fill
    if kind == "lg":                       # "final" (the apps' tones) is not boosted
        c1, c2 = vivid(c1), vivid(c2)
    defs["out"].append(f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="{f(x1)}" y1="{f(y1)}" '
                       f'x2="{f(x2)}" y2="{f(y2)}"><stop offset="0" stop-color="{c1}"/>'
                       f'<stop offset="1" stop-color="{c2}"/></linearGradient>')
    return f"url(#{gid})"


def _clip(d, defs):
    cid = f"c{defs['clips']}"
    defs["clips"] += 1
    defs["out"].append(f'<clipPath id="{cid}"><path d="{d}"/></clipPath>')
    return cid


def _shape_el(s, defs, override=None):
    fill = override if override and s["fill"] != "none" else _paint(s["fill"], defs)
    attrs = f'd="{s["d"]}" fill="{fill}"'
    if s["evenodd"]:
        attrs += ' fill-rule="evenodd"'
    if s["stroke"]:
        stroke = override or _paint(s["stroke"], defs)
        attrs += f' stroke="{stroke}" stroke-width="{f(s["sw"])}" stroke-linejoin="round" stroke-linecap="round"'
    if s["opacity"] != 1 and not override:
        attrs += f' opacity="{f(s["opacity"])}"'
    if s["clip"]:
        attrs += f' clip-path="url(#{_clip(s["clip"], defs)})"'
    el = f"<path {attrs}/>"
    if s["transform"]:
        el = f'<g transform="{s["transform"]}">{el}</g>'
    return el


# The work-desktop look (owner, 2026-12-01: "more professional than playful"):
# every coloured icon is the object itself, two or three flat layers, each a
# subtle top-to-bottom gradient of two close tones of ONE calm hue plus
# neutrals, small corner radii and a faint contact shadow about 1 px deep.
SHADOW_ALPHA = 0.16
SHADOW_DY = 0.85                                   # in the 108-unit frame: about 1 px of 64
SHADOW_TINT = "#1F2633"
BIG_FRAME = "translate(32 32) scale(1.2) translate(-54 -54)"     # 108-unit frame into the 64 box


def coloured(directory, name, shapes, tint=SHADOW_TINT, frame=BIG_FRAME, offset=(0, 0), dy=SHADOW_DY,
             shadow=None):
    """Write one coloured icon. The shapes with cast=True (by default those with a
    gradient fill) also cast the contact shadow."""
    _add(directory, name, coloured_svg(shapes, tint, frame, offset, dy, shadow))


def coloured_svg(shapes, tint=SHADOW_TINT, frame=BIG_FRAME, offset=(0, 0), dy=SHADOW_DY, shadow=None):
    """The SVG text of a coloured icon, without adding it to the theme."""
    defs = {"out": [], "grads": [], "clips": 0}
    if shadow is None:
        shadow = [s for s in shapes
                  if s["cast"] or (s["cast"] is None and (isinstance(s["fill"], tuple) or isinstance(s["stroke"], tuple)))]
    casting = [any(s is t for t in shadow) for s in shapes]
    # The folder's highlight: every main surface (one that casts the shadow, in a
    # pop() fill, at least BAND_MIN units high) gets the soft white band along its
    # top. Small parts and inner details do not: at 16 px they would be noise.
    def banded(s, cast):
        fill = s["fill"]
        if not (isinstance(fill, tuple) and fill[0] == "pop" and len(fill) == 5) or s["band"] is False:
            return s
        if s["band"] or (cast and fill[2] - fill[1] >= BAND_MIN):
            return dict(s, fill=fill + (BAND_UNITS * (1 if frame else 0.6),))
        return s
    shapes = [banded(s, c) for s, c in zip(shapes, casting)]
    shadow = [s for s, c in zip(shapes, casting) if c]
    body = ""
    if shadow:
        body += (f'<g opacity="{f(SHADOW_ALPHA + 0.05 * VIVIDNESS)}" '
                 f'transform="translate(0 {f(dy * (1 + 0.3 * VIVIDNESS))})">'
                 + "".join(_shape_el(s, defs, tint) for s in shadow) + "</g>")
    for s in shapes:
        body += _shape_el(s, defs)
        if VIVIDNESS and s in shadow and not s["clip"] and s["fill"] != "none":
            if s["joined"]:            # white over it, then the shape again a little lower: the rim stays light
                body += _shape_el(dict(s, fill=("hl", (0, 0.45, 0.6, 0.75)[VIVIDNESS]), opacity=1), defs)
                body += (f'<g clip-path="url(#{_clip(s["d"], defs)})"><g transform="translate(0.9 1.5)">'
                         f'{_shape_el(s, defs)}</g></g>')
                continue
            edge = dict(s, fill="none", stroke=("hl", (0, 0.45, 0.6, 0.75)[VIVIDNESS]), sw=3.4 if frame else 2.6,
                        clip=s["d"], opacity=1)
            body += _shape_el(edge, defs)
    if offset != (0, 0):
        body = f'<g transform="translate({f(offset[0])} {f(offset[1])})">{body}</g>'
    if frame:
        body = f'<g transform="{frame}">{body}</g>'
    head = f'<defs>{"".join(defs["out"])}</defs>' if defs["out"] else ""
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">'
            f"{head}{body}</svg>\n")


def app(name, shapes, offset=(0, 0)):
    coloured("scalable/apps", name, toned(shapes, TONE_OF.get(name, "kite")), offset=offset)


def qpoly(points, r):
    """A rounded polygon with quadratic corners (as in the Android family's generator)."""
    out = []
    n = len(points)
    for i in range(n):
        p0, p1, p2 = points[i - 1], points[i], points[(i + 1) % n]

        def toward(a, b, dd):
            dx, dy = b[0] - a[0], b[1] - a[1]
            ln = math.hypot(dx, dy)
            return (a[0] + dx * dd / ln, a[1] + dy * dd / ln)
        out.append((toward(p1, p0, r), p1, toward(p1, p2, r)))
    d = f"M{pt(*out[0][0])}"
    for i, (a, c, b) in enumerate(out):
        if i:
            d += f"L{pt(*a)}"
        d += f"Q{pt(*c)} {pt(*b)}"
    return d + "Z"


def bezier(p0, p1, p2, p3, n=16):
    """Points along a cubic curve (for a tail drawn as filled capsules)."""
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        out.append(tuple(u ** 3 * a + 3 * u * u * t * b + 3 * u * t * t * c + t ** 3 * e
                         for a, b, c, e in zip(p0, p1, p2, p3)))
    return out


def mix(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02X}" for x, y in zip(a, b))


def hue(c, y1, y2, back=False):
    """One hue as a surface from y1 (its top) to y2 (its bottom): the folder's pop
    (pop() above). It used to mix towards white and black by VIVIDNESS, which made
    warm colours brown at the bottom."""
    return pop(c, y1, y2, back)


W_ = "#FFFFFF"
PAPER = "#FFFFFF"
PAPER2 = "#F3F5F8"
LINE = "#C3CAD5"
LIGHT = "#E4E8EE"

SLATE = "#3B4252"
GREY = "#7C8799"
BLUE = "#3D7BD9"
GREEN = "#2E9E63"
RED = "#D64545"
VIOLET = "#6B5BD6"
TEAL = "#1E9C8B"
CORAL = "#D9644F"
ORANGE = "#D9762E"

# Apps -------------------------------------------------------------------
# ── The apps, in the style of Start and Task view (owner, 2026-12-15: "redefine
# all kite os app icon so it match kite os icon style like start menu and task
# viewer", then "not the same color, I mean the vibe is the same", professional).
# One recipe for every one of them:
#   * the object itself, in a few big shapes with generous corners (R_APP), never
#     a picture on a coloured tile;
#   * each main shape runs from the top left to the bottom right between two
#     neighbouring hues, as Start's blue to violet (front()); which pair is the
#     app's own, from TONE_OF below;
#   * at most one layer behind it, 45 % paler (behind()), with a white gap where
#     the front covers it (gap()), as Task view's two cards;
#   * details in white, at least 3 units thick, so they are there at 16 px; a
#     second tone only where the thing has one (the sun behind the cloud);
#   * everything inside 28 to 80, the frame Start's dots use.
R_APP = 6.5
WHOLE = (28, 28, 80, 80)
TONES = {                                  # top left, bottom right: final colours, vivid() leaves them alone
    "kite": ("#3D78D1", "#5340D2"),        # Start and Task view
    "blue": ("#3F97E6", "#2C5CD0"),
    "sky": ("#35B3E8", "#2470D2"),
    "teal": ("#27B9A4", "#13759F"),
    "green": ("#45BF74", "#128577"),
    "amber": ("#FBC448", "#EE9127"),
    "orange": ("#F79D43", "#DC5733"),
    "coral": ("#F47E60", "#D0416A"),
    "red": ("#F0655A", "#C22F50"),
    "pink": ("#E36FA9", "#8C49CE"),
    "violet": ("#9B72EA", "#5A3FCC"),
    "slate": ("#5F6F8F", "#323B5A"),
    "grey": ("#93A1B9", "#5B6888"),
}
TONE_OF = {name: tone for tone, names_ in {
    "kite": "kite-automation kite-code kite-apps kite-todo preferences-desktop-font system-users",
    "blue": "kite-scheduler kite-system-info kite-cloud kite-writer kite-cast kite-text kite-screenshot kite-weather kite-phone kite-firewall nm-device-wireless "
            "web-browser help-browser utilities-log-viewer preferences-desktop-accessibility blueman "
            "preferences-system-network preferences-desktop-remote-desktop",
    "sky": "kite-screen-recorder kite-run internet-mail system-software-update preferences-desktop-display",
    "teal": "kite-resources kite-3d-viewer kite-optimise kite-database kite-tasks kite-config kite-cleanup preferences-desktop-locale preferences-desktop-wallpaper "
            "preferences-system-privacy",
    "green": "kite-memory kite-recovery kite-performance kite-sheets kite-finance kite-calc kite-security kite-backup kite-games internet-group-chat preferences-system-power",
    "amber": "kite-files kite-lock kite-notes kite-tips utilities-file-archiver preferences-desktop-notification",
    "orange": "kite-slides kite-wallet kite-radio kite-clock preferences-system-time kite-contacts kite-paint fwupd",
    "coral": "kite-preview kite-calendar kite-fonts accessories-dictionary",
    "red": "kite-tools kite-power kite-maps kite-recorder internet-news-reader",
    "pink": "kite-photos kite-music preferences-desktop-theme preferences-desktop-multimedia",
    "violet": "kite-notebook kite-podcasts kite-assistant kite-video kite-login-settings kite-feedback accessories-character-map multimedia-volume-control "
              "preferences-desktop-screensaver preferences-system-network-vpn",
    "slate": "kite-terminal kite-camera kite-drivers kiteos-install kite-magnifier preferences-desktop-keyboard "
             "system-config-printer",
    "grey": "kite-settings kite-generic kite-disks preferences-system-services preferences-desktop-mouse "
            "preferences-desktop-touchpad",
}.items() for name in names_.split()}


def front(d, box_=WHOLE, tone=None, **kw):
    """A main shape in the app's tone (or another: a name of TONES, or two colours) across its box (x1, y1, x2, y2)."""
    return shp(d, ("tone", box_, tone, 0.0), **kw)


def behind(d, box_=WHOLE, tone=None, pale=0.45, **kw):
    """The layer behind: the same, 45 % paler."""
    return shp(d, ("tone", box_, tone, pale), **kw)


def toned(shapes, tone):
    """The shapes with every "tone" fill worked out: an app's own is `tone`."""
    def fill(v):
        if not (isinstance(v, tuple) and v[0] == "tone"):
            return v
        pair = v[2] or tone
        c1, c2 = pair if isinstance(pair, tuple) else TONES[pair]
        return ("final", *v[1], mix(c1, "#FFFFFF", v[3]), mix(c2, "#FFFFFF", v[3]))
    return [dict(s, fill=fill(s["fill"])) for s in shapes]


def gap(d, back, w=2.5):
    """The white gap round the front shape d, only where it covers the layer behind."""
    return shp(d, W_, stroke=W_, sw=2 * w, clip=back, cast=False)


def white(d, opacity=1.0, **kw):
    """A detail on a main shape."""
    return shp(d, W_, opacity, cast=False, **kw)


def contacts(d):
    """Gold contacts, of a card or a plug."""
    return shp(d, "#FFC94F", cast=False)


def layered(back, back_box, d, d_box, *details):
    """The usual pair: a paler layer, the gap, the main shape, its white details."""
    return [behind(back, back_box), gap(d, back), front(d, d_box), *details]


_back = rpoly([(29, 31), (47, 31), (53, 37.5), (79, 37.5), (79, 70), (29, 70)], [6, 3.5, 3.5, 6, 6, 6])
app("kite-files", layered(_back, (29, 31, 79, 70), rrect(28, 46, 52, 31.5, R_APP), (28, 46, 80, 77.5),
                          white(line(47, 69, 61, 69, 3.4))))
app("kite-terminal", [
    front(rrect(28, 32, 52, 44, 8), (28, 32, 80, 76)),
    white(pline([(38, 45.5), (46.5, 54), (38, 62.5)], 5) + line(53, 62.5, 67, 62.5, 5))])
# Text Editor: a page and the pencil that writes on it.
_page = rrect(30, 28, 40, 52, R_APP)
_pencil = rotp([(-5.2, -19), (5.2, -19), (5.2, 12), (0, 20.5), (-5.2, 12)], 45, (0, 0))
_pencil = rpoly([(x + 65, y + 57) for x, y in _pencil], [3, 3, 1.5, 1.6, 1.5])
app("kite-text", [
    behind(_page, (30, 28, 70, 80)),
    white(line(39, 40, 61, 40, 4) + line(39, 50, 55, 50, 4) + line(39, 60, 47, 60, 4)),
    gap(_pencil, _page), front(_pencil, (50, 42, 79, 72), tone="orange")])
app("kite-calc", [
    front(rrect(32, 28, 44, 52, 8), (32, 28, 76, 80)),
    white(rrect(39, 35, 30, 11, 3.2)),
    white("".join(circle(x, y, 3.7) for x in (42.7, 54, 65.3) for y in (55.5, 67.5)))])
# Font Viewer (kite-fonts, 2026-12-20): a page of text and the letter A in
# front of it, the one place a letter is the picture (Windows' font files too).
_fv_page = rrect(29, 28, 36, 46, R_APP)
_fv_a = pline([(49.5, 76.5), (63.5, 37), (77.5, 76.5)], 7.5) + line(54.5, 64.5, 72.5, 64.5, 6.5)
app("kite-fonts", [
    behind(_fv_page, (29, 28, 65, 74)), white(line(36.5, 38, 52, 38, 3.6) + line(36.5, 47, 46, 47, 3.6)),
    gap(_fv_a, _fv_page), front(_fv_a, (45, 33, 81, 80), joined=True)])
_corners = "".join(rline(rotp([(31, 42.5), (31, 31), (42.5, 31)], a, (54, 54)), 5, 6) for a in (0, 90, 180, 270))
app("kite-screenshot", [
    behind(_corners, joined=True), front(rrect(39, 41, 30, 26, R_APP), (39, 41, 69, 67)), white(circle(54, 54, 6))])
app("kite-settings", [front(gear(54, 54, 26, 20, 8, 8.5, top=0.42, root=0.68, r=2.4, turn=22.5))])
app("kite-tasks", [
    behind(rrect(49.5, 64, 9, 12, 0) + line(43, 77, 65, 77, 6), (40, 64, 68, 80), tone="grey", pale=0.2, joined=True),
    front(rrect(28, 29, 52, 39, 8), (28, 29, 80, 68)),
    white(pline([(36, 49.5), (43, 49.5), (48.5, 39.5), (57, 58.5), (62, 49.5), (72, 49.5)], 4.2))])
app("kite-apps", [
    behind(arc(54, 43, 10.5, -90, 90, 5.5) + rrect(40.75, 43, 5.5, 8, 0) + rrect(61.75, 43, 5.5, 8, 0),
           (40, 29, 68, 50), joined=True),
    front(rpoly([(29.5, 44), (78.5, 44), (75.5, 80), (32.5, 80)], [5, 5, 8, 8]), (29.5, 44, 78.5, 80)),
    white(line(54, 52.5, 54, 70.5, 5) + pline([(46, 63), (54, 71), (62, 63)], 5))])
app("kite-drivers", [
    behind("".join(line(*a, *b, 5) for v in (44, 54, 64)
                   for a, b in (((v, 30.5), (v, 77.5)), ((30.5, v), (77.5, v)))), tone="grey", pale=0.2, joined=True),
    front(rrect(35.5, 35.5, 37, 37, 7), (35.5, 35.5, 72.5, 72.5)),
    front(rrect(45.5, 45.5, 17, 17, 4), (45, 45, 63, 63), tone="orange", cast=False)])
app("kite-lock", [
    behind(arc(54, 42, 11.5, -90, 90, 6) + rrect(39.5, 42, 6, 12, 0) + rrect(62.5, 42, 6, 12, 0), (39, 28, 69, 52), tone="grey", pale=0.1, joined=True),
    front(rrect(31, 48, 46, 32, 8), (31, 48, 77, 80)),
    white(circle(54, 61, 4.4) + line(54, 62, 54, 69, 4))])
app("kite-power", [front(arc(54, 55, 20.5, 38, 322, 8) + line(54, 32, 54, 52, 8), joined=True)])
# The account behind the sign-in page: a person on a paler disc.
_disc = circle(54, 54, 26)
_bust = "M28,86 C28,70 40,62.5 54,62.5 C68,62.5 80,70 80,86 Z"
PERSON = [behind(_disc), front(circle(54, 46, 10), (36, 36, 78, 80), cast=False),
          front(_bust, (36, 36, 78, 80), clip=_disc, cast=False)]
app("kite-login-settings", PERSON)
# Any app without an icon of its own: Start's four, as app tiles, the last one paler.
app("kite-generic", [
    front("".join(rrect(x, y, 23.5, 23.5, R_APP) for x, y in ((29, 29), (55.5, 29), (29, 55.5)))),
    behind(rrect(55.5, 55.5, 23.5, 23.5, R_APP), (55.5, 55.5, 79, 79))])
# Preview (kite-preview, 2026-12-03: pictures and PDFs in one app): a page with
# a picture in front of it. The old name kite-images, and image-viewer, too.
_pv_page = rrect(43, 28, 36, 44, R_APP)
_pv_photo = rrect(28, 44, 43, 35, R_APP)
app("kite-preview", [
    behind(_pv_page, (43, 28, 79, 72), tone="blue"), white(line(51, 36.5, 70, 36.5, 3.6)),
    gap(_pv_photo, _pv_page), front(_pv_photo, (28, 44, 71, 79)),
    white("M26,82 L26,74.5 L38.5,62.5 Q40.5,60.8 42.5,62.6 L49,68.5 L52.6,65.3 Q54.6,63.8 56.6,65.4 L73,79 L73,82 Z",
          clip=_pv_photo),
    white(circle(58.5, 54.5, 4))])
_sun = circle(45, 43, 13)
_cloud = circle(43, 64, 11) + circle(57.5, 57, 14.5) + circle(70, 65.5, 9.5) + rrect(43, 60, 27, 15, 0)
app("kite-weather", [front(_sun, (32, 30, 58, 56), tone="amber"), gap(_cloud, _sun), front(_cloud, (32, 43, 80, 75), joined=True)])
app("kite-music", [
    front(ellipse(39, 70, 9.5, 8, -18) + ellipse(68, 64.5, 9.5, 8, -18)
          + rrect(42.6, 38, 6, 32, 0) + rrect(71.6, 33, 6, 32, 0)
          + rpoly([(42.6, 35.5), (77.6, 28.8), (77.6, 41.5), (42.6, 48.2)], [4, 4, 1, 1]), (29, 29, 78, 78), joined=True)])
_reel = rrect(28, 31, 52, 46, 8)
app("kite-video", [
    front(_reel, (28, 31, 80, 77)),
    white("".join(rrect(x, y, 5.5, 5.5, 1.7) for x in (32, 70.5) for y in (37, 51.25, 65.5)), 0.85),
    white(rpoly([(46.5, 42.5), (46.5, 65.5), (65.5, 54)], 3))])
# Phone (kite-phone, an extra): the phone in front of one of its apps as a
# window. Here, not in kite-phone, so App Centre shows it before it is installed.
_ph_win = rrect(28, 32, 42, 38, R_APP)
_ph = rrect(51, 28, 28, 52, 7.5)
app("kite-phone", layered(_ph_win, (28, 32, 70, 70), _ph, (51, 28, 79, 80), white(line(60.5, 72, 69.5, 72, 3.6)),
                          white(line(35.5, 40.5, 42, 40.5, 3.6))))
_paper_in = rrect(38, 28, 32, 24, 5)
_prn = rrect(28, 42, 52, 29, 7.5)
_paper_out = rrect(38, 58, 32, 22, 5)
app("system-config-printer", [
    behind(_paper_in, (38, 28, 70, 52), tone="blue"), gap(_prn, _paper_in), front(_prn, (28, 42, 80, 71)),
    gap(_paper_out, _prn), behind(_paper_out, (38, 58, 70, 80), tone="blue", pale=0.3),
    white(line(45.5, 66, 62.5, 66, 3.4) + line(45.5, 73, 56, 73, 3.4)), white(circle(71.5, 50, 2.6))])
app("nm-device-wireless", [
    behind(arc(54, 74, 33.5, -43, 43, 7.5), (30, 36, 78, 52), joined=True),
    front(circle(54, 71.5, 6.5) + arc(54, 74, 19, -43, 43, 7.5), (40, 50, 68, 78), joined=True)])

# The rest of a complete set, name for name what Windows ships (owner, 2026-12-15:
# "make the icon as complete as windows"): its accessories, its tools, the pages
# of its Settings. KiteOS has no app yet for some of them; the freedesktop names
# mean that an app from App Centre which asks the theme for one gets it.
def disc(r=25.5, **kw):
    return front(circle(54, 54, r), **kw)


def monitor(*details):
    """A screen on its paler stand."""
    return [behind(rrect(49.5, 64, 9, 12, 0) + line(43, 77, 65, 77, 6), (40, 64, 68, 80), tone="grey", pale=0.2, joined=True),
            front(rrect(28, 29, 52, 39, 8), (28, 29, 80, 68)), *details]


def bubble(x, y, w, h, r, tail):
    """A speech bubble; tail is the x of its point, under the bottom edge."""
    d = 1 if tail > x + w / 2 else -1
    return rrect(x, y, w, h, r) + rpoly([(tail - 11 * d, y + h - 4), (tail, y + h - 4), (tail, y + h + 8)], [0, 1, 1.5])


def spark(cx, cy, r, k=0.3):
    """A four-pointed star with hollow sides."""
    p = [polar(cx, cy, r, a) for a in (0, 90, 180, 270)]
    q = [polar(cx, cy, r * k, a) for a in (45, 135, 225, 315)]
    return "M" + pt(*p[0]) + "".join(f"Q{pt(*q[i])} {pt(*p[(i + 1) % 4])}" for i in range(4)) + "Z"


SHIELD = rpoly([(54, 27.5), (78, 35), (78, 55), (71, 69), (54, 80.5), (37, 69), (30, 55), (30, 35)],
               [6, 7, 9, 10, 8, 10, 9, 7])
TICK = pline([(43, 54.5), (51, 62.5), (66, 46.5)], 6)


def shield(*details):
    return [front(SHIELD, (30, 28, 78, 80)), *details]


# accessories
_cal = rrect(28, 33, 52, 46, 8)
app("kite-calendar", [
    front(_cal, (28, 33, 80, 79)), behind("M28 46V41A8 8 0 0 1 36 33H72A8 8 0 0 1 80 41V46Z", (28, 33, 80, 46), cast=False),
    front(line(41, 30.5, 41, 38, 5) + line(67, 30.5, 67, 38, 5), (38, 28, 70, 41)),
    white("".join(circle(x, y, 3.5) for x, y in ((54, 56), (67, 56), (41, 68), (54, 68))))])
# Clock: an alarm clock, its two bells behind the face (Windows' Clock is a face too).
_bells = circle(37, 38, 9) + circle(71, 38, 9)
_face = circle(54, 57.5, 22.5)
app("kite-clock", [behind(_bells, (28, 29, 80, 47)), gap(_face, _bells), front(_face, (31.5, 35, 76.5, 80)),
                   white(pline([(54, 45.5), (54, 58), (63, 63.2)], 5.2))])
# Date and time (Settings), and a plain "clock": the face alone, as Clock's was until 2026-12-20.
app("preferences-system-time", [disc(), white(pline([(54, 39.5), (54, 55), (64.5, 61)], 5.5))])
_env = rrect(28, 34, 52, 41, 8)
app("internet-mail", [
    front(_env, (28, 34, 80, 75)),
    behind("M28 42A8 8 0 0 1 36 34H72A8 8 0 0 1 80 42L58.5 58.5Q54 62 49.5 58.5Z", (28, 34, 80, 61), cast=False),
    white(pline([(28, 42), (49.8, 58.8)], 3) + pline([(58.2, 58.8), (80, 42)], 3) + arc(54, 53.4, 6.9, 142, 218, 3),
          clip=_env)])
_book = rrect(33, 28, 44, 52, 8)
app("kite-contacts", [
    behind("".join(line(31, y, 39, y, 5) for y in (40, 54, 68)), (28, 37, 40, 71)),
    front(_book, (33, 28, 77, 80)),
    white(circle(55, 46.5, 6.8) + "M41.5 69.5C42 61.5 47.5 57.5 55 57.5C62.5 57.5 68 61.5 68.5 69.5Q68.5 71 67 71H43Q41.5 71 41.5 69.5Z")])
_map = rpoly([(28, 44), (45, 39), (63, 45), (80, 40), (80, 74), (63, 79), (45, 73), (28, 78)], [4, 1, 1, 4, 4, 1, 1, 4])
_pin = "M54 70C46 60.5 39 53 39 43.5A15 15 0 0 1 69 43.5C69 53 62 60.5 54 70Z"
app("kite-maps", [behind(_map, (28, 39, 80, 79), tone="green", pale=0.35), gap(_pin, _map), front(_pin, (39, 28.5, 69, 70)), white(circle(54, 43.5, 5.6))])
app("web-browser", [
    disc(), white(ring(54, 54, 19.5, 3.4) + line(35, 54, 73, 54, 3.4)
                  + arc(40.5, 54, 23.6, 34.5, 145.5, 3.4) + arc(67.5, 54, 23.6, 214.5, 325.5, 3.4))])
app("internet-group-chat", [
    behind(bubble(28, 30, 38, 28, 8, 35), (28, 30, 66, 66), joined=True),
    gap(bubble(40, 42, 40, 29, 8, 73), bubble(28, 30, 38, 28, 8, 35)),
    front(bubble(40, 42, 40, 29, 8, 73), (40, 42, 80, 79), joined=True),
    white("".join(circle(x, 56.5, 3.1) for x in (50.5, 60, 69.5)))])
app("internet-news-reader", [
    behind(rrect(60, 40, 20, 38, R_APP), (60, 40, 80, 78)), gap(rrect(28, 30, 44, 48, 8), rrect(60, 40, 20, 38, R_APP)),
    front(rrect(28, 30, 44, 48, 8), (28, 30, 72, 78)),
    white(rrect(36, 38, 28, 13, 3) + line(38, 59, 62, 59, 4) + line(38, 68.5, 54, 68.5, 4))])
_note = "M36 29H72A8 8 0 0 1 80 37V60L61 79H36A8 8 0 0 1 28 71V37A8 8 0 0 1 36 29Z"
app("kite-notes", [
    front(_note, (28, 29, 80, 79)), behind("M80 60L61 79V67A7 7 0 0 1 68 60Z", (61, 60, 80, 79), cast=False),
    white(line(39, 43, 69, 43, 4.4) + line(39, 54, 57, 54, 4.4))])
app("kite-todo", [
    front(rrect(29, 29, 50, 50, 9), (29, 29, 79, 79)),
    white(pline([(37.5, 43), (42, 47.5), (49, 39)], 4.6) + line(56.5, 43.5, 70, 43.5, 4.6)
          + pline([(37.5, 62), (42, 66.5), (49, 58)], 4.6) + line(56.5, 62.5, 70, 62.5, 4.6))])
PALETTE = ("M54 28.5C38.5 28.5 28 39.5 28 54C28 68.5 39 79.5 53 79.5C58 79.5 60 76.6 59.5 73C58.8 68.5 61.5 65.5 66 65.5"
           "H71C77 65.5 80 61 80 55C80 39.5 69 28.5 54 28.5Z")
_wells = "".join(circle(x, y, 4.3) for x, y in ((40, 56), (44.5, 43), (57.5, 38.8), (69, 47.5)))
app("kite-paint", [
    behind(PALETTE, tone="violet"), white(circle(39.5, 56, 4) + circle(43.5, 43.5, 4) + circle(55.5, 38.8, 4)),
    gap(line(75.5, 36, 60, 56, 7) + "M62 53.5C55.5 50.5 49.5 55 49.5 62C49.5 66 47.5 68.5 45 69.5C55 73.5 67 69 66.5 57Z", PALETTE),
    front(line(75.5, 36, 60, 56, 7) + "M62 53.5C55.5 50.5 49.5 55 49.5 62C49.5 66 47.5 68.5 45 69.5C55 73.5 67 69 66.5 57Z",
          (45, 32, 79, 72), joined=True)])
app("kite-recorder", [
    behind(arc(54, 50, 20, 90, 270, 6) + line(54, 70, 54, 77, 6) + line(45, 77, 63, 77, 6), (31, 47, 77, 80), tone="grey", pale=0.2, joined=True),
    front(rrect(43, 28, 22, 35, 11), (43, 28, 65, 63))])
app("accessories-dictionary", [
    behind(rrect(32, 30, 45, 50, 8), (32, 30, 77, 80)), white(line(42, 74, 77, 74, 4)),
    front("M40 28H70A7 7 0 0 1 77 35V68H40A8 8 0 0 0 32 76V36A8 8 0 0 1 40 28Z", (32, 28, 77, 76)),
    white(pline([(46, 58.5), (54.5, 38), (63, 58.5)], 4.6) + line(49.5, 52, 59.5, 52, 4))])
app("accessories-character-map", [
    front(rrect(29, 29, 50, 50, 9), (29, 29, 79, 79)),
    white(arc(54, 51, 12.5, 205, 515, 5.4) + pline([polar(54, 51, 12.5, 205), (48.5, 67.5), (40, 67.5)], 5.4)
          + pline([polar(54, 51, 12.5, 155), (59.5, 67.5), (68, 67.5)], 5.4))])
_zip = rrect(28, 46, 52, 31.5, R_APP)
app("utilities-file-archiver", layered(
    _back, (29, 31, 79, 70), _zip, (28, 46, 80, 77.5),
    white("".join(rrect(x, y, 5, 4.2, 1) for x, y in ((49, 46), (54, 50.2), (49, 54.4), (54, 58.6))) + rrect(49, 64, 10, 9, 3))))
_pad = ("M41 37H67C75 37 80 46 80 63C80 70 77.5 73 73.5 73C68 73 66 64 61.5 64H46.5C42 64 40 73 34.5 73"
        "C30.5 73 28 70 28 63C28 46 33 37 41 37Z")
app("kite-games", [
    front(_pad, (28, 37, 80, 73)), white(line(37.5, 50.5, 47.5, 50.5, 4.4) + line(42.5, 45.5, 42.5, 55.5, 4.4)
                                         + circle(64, 54, 3.2) + circle(70, 47, 3.2))])
app("kite-tips", [
    behind(rrect(45, 66, 18, 14, 5), (45, 66, 63, 80), tone="grey", pale=0.1),
    gap("M54 28A19.5 19.5 0 0 0 42 62.8C43.8 64.3 44.5 66 44.5 68H63.5C63.5 66 64.2 64.3 66 62.8A19.5 19.5 0 0 0 54 28Z",
        rrect(45, 66, 18, 14, 5)),
    front("M54 28A19.5 19.5 0 0 0 42 62.8C43.8 64.3 44.5 66 44.5 68H63.5C63.5 66 64.2 64.3 66 62.8A19.5 19.5 0 0 0 54 28Z",
          (34, 28, 74, 68)), white(arc(54, 47.5, 11, -80, -10, 4.4))])
app("help-browser", [disc(), white(arc(54, 47.5, 8.2, -85, 140, 5.6) + pline([polar(54, 47.5, 8.2, 140), (54, 57.5)], 5.6)
                                   + circle(54, 67, 3.6))])
_fb = bubble(28, 31, 52, 38, 9, 41)
app("kite-feedback", [front(_fb, (28, 31, 80, 77), joined=True), white(spark(54, 50, 14.5))])

# tools
_wall = "".join(rrect(x, y, w, 7, 1.8) for x, y, w in (
    (39, 39.5, 13), (55, 39.5, 14), (39, 49.5, 6), (48, 49.5, 12), (63, 49.5, 6), (41.5, 59.5, 10.5), (55, 59.5, 11.5)))
# KiteOS Firewall (kite-firewall, an extra): here, so App Centre shows it before it is installed.
app("kite-firewall", shield(white(_wall)))
# KiteOS Machines (kite-machines, an extra, 2026-12-21): a virtual machine's
# screen behind, a shipping container (its ribs) in front.
_mc_screen, _mc_box = rrect(28, 28, 44, 33, 8), rrect(44, 45, 36, 32, 7)
TONE_OF["kite-machines"] = "kite"
app("kite-machines", [
    behind(_mc_screen, (28, 28, 72, 61)), white(line(35.5, 36.5, 44, 36.5, 3.4)),
    gap(_mc_box, _mc_screen), front(_mc_box, (44, 45, 80, 77), tone="teal"),
    white("".join(line(x, 52.5, x, 69.5, 3.6) for x in (53, 62, 71)))])
app("kite-security", shield(white(TICK)))
app("preferences-system-network-vpn", shield(white(circle(54, 49.5, 6) + rpoly([(51, 52), (57, 52), (59.5, 66), (48.5, 66)], 1.8))))
app("kite-disks", [
    behind(rpoly([(37, 33), (71, 33), (80, 56), (28, 56)], [6, 6, 3, 3]), (28, 33, 80, 56)),
    gap(rrect(28, 51, 52, 25, 8), rpoly([(37, 33), (71, 33), (80, 56), (28, 56)], [6, 6, 3, 3])),
    front(rrect(28, 51, 52, 25, 8), (28, 51, 80, 76)), white(line(37.5, 63.5, 54, 63.5, 4.4) + circle(70, 63.5, 3.4))])
_head = rpoly(rotp([(45, 52), (63, 52), (70, 79), (38, 79)], 40, (54, 54)), [4, 4, 5, 5])
app("kite-cleanup", [
    behind(line(74, 31, 58, 50, 7), (55, 28, 78, 53), tone="orange", pale=0.1), gap(_head, line(74, 31, 58, 50, 7)), front(_head, (28, 46, 66, 80)),
    white(pline(rotp([(50, 62), (47.5, 73)], 40, (54, 54)), 3.4) + pline(rotp([(58, 62), (60.5, 73)], 40, (54, 54)), 3.4)),
    front(spark(38, 39, 10.5), (29, 30, 48, 48), tone="amber")])
app("kite-backup", [
    front(arc(55, 54, 21.5, -62, 225, 7) + rpoly([(28.5, 34.5), (46.5, 37.5), (33, 52.5)], 2), joined=True),
    behind(pline([(55, 42.5), (55, 55), (63.5, 60)], 6), (50, 40, 67, 63), joined=True)])
def _turning(a0, a1, r=20, w=7.5, tip=11, half=10):
    """A turning arrow round the middle, clockwise from a0 to its head's foot at a1."""
    e, t = polar(54, 54, r, a1), math.radians(a1)
    d, n = (math.cos(t), math.sin(t)), (math.sin(t), -math.cos(t))
    return arc(54, 54, r, a0, a1, w) + rpoly([(e[0] + tip * d[0], e[1] + tip * d[1]), (e[0] + half * n[0], e[1] + half * n[1]),
                                              (e[0] - half * n[0], e[1] - half * n[1])], [2, 2, 2])


app("system-software-update", [
    front(_turning(-70, 62), (32, 28, 80, 70), joined=True), behind(_turning(110, 242), (28, 38, 76, 80), pale=0.35, joined=True)])
app("fwupd", [
    behind("".join(line(*a, *b, 5) for v in (44, 54, 64)
                   for a, b in (((v, 30.5), (v, 77.5)), ((30.5, v), (77.5, v)))), tone="grey", pale=0.2, joined=True),
    front(rrect(35.5, 35.5, 37, 37, 7), (35.5, 35.5, 72.5, 72.5)),
    white(line(54, 46, 54, 63.5, 5) + pline([(46.5, 52.5), (54, 45), (61.5, 52.5)], 5))])
app("utilities-log-viewer", [
    behind(rrect(30, 28, 40, 50, R_APP), (30, 28, 70, 78)),
    white(line(39, 39.5, 61, 39.5, 4) + line(39, 49.5, 48, 49.5, 4) + line(39, 59.5, 45, 59.5, 4)),
    gap(circle(62, 60, 14) + line(71, 69, 77, 75, 7), rrect(30, 28, 40, 50, R_APP)),
    front(circle(62, 60, 14) + circle(62, 60, 7.8, hole=True) + line(72, 70, 76.5, 74.5, 7), (48, 46, 80, 78), tone="slate", joined=True)])
_sg = gear(66, 65, 13.5, 9.8, 7, 4.4, top=0.42, root=0.68, r=1.4)
_bg = gear(47, 47, 19, 14, 8, 6.2, top=0.42, root=0.68, r=1.8, turn=22.5)
app("preferences-system-services", [behind(_sg, (52, 51, 80, 79)), gap(_bg, _sg), front(_bg, (28, 28, 66, 66))])
app("kite-config", [
    front(rrect(29, 29, 50, 50, 9), (29, 29, 79, 79)),
    white("".join(line(x, 39.5, x, 68.5, 4) for x in (41, 54, 67)) + circle(41, 60, 5.6) + circle(54, 47, 5.6) + circle(67, 57, 5.6))])
app("preferences-desktop-remote-desktop", monitor(
    white(pline([(40, 38.5), (47.5, 46), (40, 53.5)], 5) + pline([(67, 43.5), (59.5, 51), (67, 58.5)], 5))))
app("kite-magnifier", [
    behind(circle(48.5, 48.5, 14.5), (34, 34, 63, 63), tone="sky", cast=False),
    front(ring(48.5, 48.5, 17, 7) + line(62.5, 62.5, 75, 75, 8.5), joined=True)])

# the pages of Settings
app("multimedia-volume-control", [
    front(rpoly([(28, 45), (38, 45), (53, 32), (53, 76), (38, 63), (28, 63)], [5, 2, 4, 4, 2, 5]), (28, 32, 53, 76)),
    behind(arc(52, 54, 13, 48, 132, 6) + arc(52, 54, 24.5, 46, 134, 6), (58, 34, 80, 74), joined=True)])
app("preferences-desktop-accessibility", [
    disc(), white(circle(54, 39.5, 4.6) + line(40, 48.5, 68, 48.5, 5) + line(54, 49, 54, 57, 7)
                  + line(52.8, 57, 47, 69.5, 5) + line(55.2, 57, 61, 69.5, 5))])
app("preferences-desktop-font", [
    front(pline([(31.5, 74), (43.5, 34), (55.5, 74)], 7.5) + line(37, 61, 50, 61, 7), (28, 30, 60, 78), joined=True),
    behind(ring(68.5, 68, 6, 5) + line(75.5, 60.5, 75.5, 75.5, 5), (59, 58, 79, 79), joined=True)])
app("preferences-desktop-keyboard", [
    front(rrect(26.5, 36, 55, 36, 8), (27, 36, 81, 72)),
    white("".join(rrect(x, y, 5.6, 5.6, 1.7) for y in (43, 51.5) for x in (33.5, 42.3, 51.2, 60.1, 68.9))
          + rrect(42.3, 60, 23.4, 5.4, 2))])
_la, _lb = bubble(28, 29, 36, 30, 8, 35), bubble(43, 43, 37, 29, 8, 73)
app("preferences-desktop-locale", [
    behind(_la, (28, 29, 64, 67), joined=True), white(line(36, 38, 56, 38, 3.8)),
    gap(_lb, _la), front(_lb, (43, 43, 80, 80), joined=True),
    white(pline([(54, 65.5), (61.5, 49.5), (69, 65.5)], 4.4) + line(57, 60.5, 66, 60.5, 3.8))])
app("preferences-desktop-multimedia", [disc(), white(rpoly([(46.5, 41), (46.5, 67), (68, 54)], 3.4))])
_moon = "M57.5 38.5A11.5 11.5 0 1 0 64 53A9.5 9.5 0 0 1 57.5 38.5Z"
app("preferences-desktop-screensaver", monitor(white(_moon, transform="translate(1.5 -1)")))
app("preferences-desktop-display", monitor(
    white(circle(54, 48.5, 5.6) + "".join(line(*polar(54, 48.5, 10.5, a), *polar(54, 48.5, 12.8, a), 3.4) for a in range(0, 360, 45)))))
_scr = rrect(28, 29, 52, 39, 8)
app("preferences-desktop-wallpaper", monitor(
    white("M26,70 L26,62 L40.5,49.5 Q42.5,48 44.5,49.6 L52,56 L57,51.8 Q59,50.4 61,51.8 L82,66 L82,70 Z", clip=_scr),
    white(circle(66, 40.5, 4.2))))
app("preferences-desktop-theme", [front(PALETTE), white(_wells)])
app("blueman", [
    front(rrect(35, 28, 38, 52, 19), (35, 28, 73, 80)),
    white(pline([(45, 45.5), (63, 62.5), (54, 70.5), (54, 37.5), (63, 45.5), (45, 62.5)], 4.4))])
app("preferences-system-network", [
    behind(line(54, 40, 39, 66, 5.5) + line(54, 40, 69, 66, 5.5) + line(39, 68, 69, 68, 5.5), joined=True),
    front(circle(54, 38.5, 10.5) + circle(38.5, 68.5, 10.5) + circle(69.5, 68.5, 10.5))])
_u2 = circle(66.5, 45, 8) + "M54 72C54 62.5 59 57.5 66.5 57.5C74.5 57.5 80 62.5 80 70Q80 73 77 73H54Z"
_u1 = circle(46, 42, 11) + "M28 75C28 64 35 58 46 58C57 58 64 64 64 75Q64 79 60 79H32Q28 79 28 75Z"
app("system-users", [behind(_u2, (54, 37, 80, 73)), gap(_u1, _u2), front(_u1, (28, 31, 64, 79))])
app("preferences-desktop-notification", [
    behind(circle(54, 73, 7), (47, 66, 61, 80), tone="orange", pale=0.1), gap("M32 69H76V72H32Z", circle(54, 73, 7), 1),
    front("M54 28C43.5 28 37 35.5 37 45.5V55L31 64.5C29.2 67.5 30.8 70.5 34 70.5H74C77.2 70.5 78.8 67.5 77 64.5L71 55V45.5"
          "C71 35.5 64.5 28 54 28Z", (30, 28, 78, 71))])
app("preferences-system-power", [
    behind(rrect(70, 46.5, 10.5, 15, 4), (70, 46, 81, 62)), gap(rrect(27.5, 37, 48, 34, 9), rrect(70, 46.5, 10.5, 15, 4), 1.4),
    front(rrect(27.5, 37, 48, 34, 9), (27, 37, 76, 71)),
    white(rpoly([(54.5, 41), (42, 56), (50, 56), (48.5, 67), (61, 52), (53, 52)], 1.4))])
app("preferences-desktop-mouse", [
    front(rrect(36, 28, 36, 52, 18), (36, 28, 72, 80)), white(line(54, 39, 54, 47.5, 5))])
app("preferences-desktop-touchpad", [
    front(rrect(28, 32, 52, 44, 8), (28, 32, 80, 76)), white(line(28, 62.5, 80, 62.5, 3.6) + line(54, 62.5, 54, 76, 3.6))])
_eye = "M27.5 54C33 43.5 42.5 37 54 37C65.5 37 75 43.5 80.5 54C75 64.5 65.5 71 54 71C42.5 71 33 64.5 27.5 54Z"
app("preferences-system-privacy", [front(_eye, (28, 37, 80, 71)), white(circle(54, 54, 11.5)), front(circle(54, 54, 6), (48, 48, 60, 60), cast=False)])

# the remaining tools of the Windows Tools folder and its inbox apps
_sheet = rrect(31, 28, 46, 52, 8)
_small = circle(66.5, 66.5, 13.5)
app("kite-scheduler", [
    front(rrect(28, 31, 44, 42, 8), (28, 31, 72, 73)), white(line(37, 43, 63, 43, 4) + "".join(circle(x, 56, 3) for x in (39, 50))),
    gap(_small, rrect(28, 31, 44, 42, 8)), front(_small, (53, 53, 80, 80), tone="orange"),
    white(pline([(66.5, 59.5), (66.5, 67), (71.5, 69.5)], 3.6))])
app("kite-performance", [
    front(rrect(28, 30, 52, 48, 8), (28, 30, 80, 78)),
    white(rpoly([(36, 70), (36, 60), (47, 50), (57, 57), (72, 41), (72, 70)], [2, 2, 2, 2, 2, 2]), 0.35),
    white(pline([(37, 59), (47, 49.5), (57, 56.5), (71, 41)], 4.4))])
app("kite-resources", [
    behind(arc(54, 59, 21, -105, 105, 9), (28, 34, 80, 70)), front(arc(54, 59, 21, -105, 25, 9), (28, 34, 70, 70)),
    front(line(54, 60, 64, 47, 5) + circle(54, 60, 6.5), (46, 44, 67, 67), tone="slate", joined=True)])
app("kite-memory", [
    front(rrect(28, 36, 52, 32, 6), (28, 36, 80, 68)), contacts("".join(rrect(x, 61, 5, 7, 0) for x in (34, 43, 60, 69))),
    white("".join(rrect(x, 43, 10, 12, 2.4) for x in (34.5, 49, 63.5)))])
app("kite-system-info", monitor(white(circle(54, 39.5, 3.4) + line(54, 48.5, 54, 58.5, 5.4))))
_usb = rrect(34, 40, 30, 40, 8)
app("kite-recovery", [
    behind(rrect(39, 28, 20, 18, 4), (39, 28, 59, 46), tone="grey"), gap(_usb, rrect(39, 28, 20, 18, 4)),
    front(_usb, (34, 40, 64, 80), tone="slate"), gap(circle(65, 65, 14), _usb), front(circle(65, 65, 14), (51, 51, 79, 79)),
    white(arc(65, 65, 6.4, -50, 210, 3.6) + rpoly([(55.5, 59), (64, 56.5), (62.6, 65)], 0.8))])
app("kite-run", [
    front(rrect(28, 32, 52, 44, 8), (28, 32, 80, 76)),
    behind("M28 43V40A8 8 0 0 1 36 32H72A8 8 0 0 1 80 40V43Z", (28, 32, 80, 43), cast=False),
    white(rpoly([(47.5, 49), (47.5, 70), (65, 59.5)], 2.6))])
app("kite-screen-recorder", monitor(front(circle(54, 48.5, 9.5), (44, 39, 64, 58), tone="red", cast=False),
                                    white(ring(54, 48.5, 11.5, 3.4))))
_grip = rline([(44, 42), (44, 33.5), (64, 33.5), (64, 42)], 4, 6)
app("kite-tools", [
    behind(_grip, (40, 30, 68, 44), tone="grey", pale=0.1, joined=True), front(rrect(28, 41, 52, 37, 8), (28, 41, 80, 78)),
    white(line(28, 57.5, 80, 57.5, 3.4)), white(rrect(48.5, 52, 11, 12, 3.2))])
app("kite-optimise", [
    front(circle(54, 54, 26), tone="grey"), white(circle(54, 54, 18), 0.35),
    front(arc(54, 54, 18, -90, 60, 9, cap=False), (36, 36, 72, 72), cast=False), front(arc(54, 54, 18, 95, 165, 9, cap=False), (36, 36, 72, 72), tone="amber", cast=False),
    white(circle(54, 54, 6))])
app("kite-automation", [
    behind(rline([(38, 40), (38, 68), (68, 68)], 8, 5.5) + line(38, 40, 68, 40, 5.5), joined=True),
    front(rrect(28, 30, 20, 20, 6), (28, 30, 48, 50)), front(circle(69, 40, 10), (59, 30, 79, 50)),
    front(rpoly([(68, 55.5), (80, 67.5), (68, 79.5), (56, 67.5)], 3), (56, 55, 80, 80), tone="amber")])
app("kite-code", [
    front(rrect(28, 31, 52, 46, 8), (28, 31, 80, 77)),
    white(pline([(43.5, 44.5), (35.5, 54), (43.5, 63.5)], 4.8) + pline([(64.5, 44.5), (72.5, 54), (64.5, 63.5)], 4.8) + line(57, 42, 51, 66, 4.4))])
app("kite-database", [
    front("M31 37C31 31 41 28 54 28S77 31 77 37V71C77 77 67 80 54 80S31 77 31 71Z", (31, 28, 77, 80)),
    white(ellipse(54, 37.5, 17.5, 5), 0.9), white(arc(54, 25, 31, 138, 222, 3.4) + arc(54, 39, 31, 138, 222, 3.4))])
_cl = circle(41, 62, 13) + circle(54, 50, 17) + circle(69, 63.5, 11.5) + rrect(41, 58, 28, 17, 0)
app("kite-cloud", [front(_cl, (28, 33, 80, 75), joined=True)])
app("kite-notebook", [
    front(rrect(34, 28, 43, 52, 8), (34, 28, 77, 80)), behind("M34 28H42V80H42A8 8 0 0 1 34 72V36A8 8 0 0 1 42 28Z", (34, 28, 42, 80), cast=False),
    front("".join(line(30.5, y, 38, y, 4.6) for y in (40, 54, 68)), (28, 37, 41, 71), tone="slate"),
    white(line(51, 42, 68, 42, 4.4) + line(51, 53, 62, 53, 4.4))])
_wal = "M36 37H70A8 8 0 0 1 78 45V70A8 8 0 0 1 70 78H36A8 8 0 0 1 28 70V45A8 8 0 0 1 36 37Z"
_card = rrect(34, 29, 38, 22, 5)
app("kite-wallet", [
    behind(_card, (34, 29, 72, 51), tone="green"), gap(_wal, _card), front(_wal, (28, 37, 78, 78)),
    white(rrect(62, 51.5, 18, 12.5, 5)), front(circle(69, 57.7, 2.8), tone="slate", cast=False)])
_cube = [(54, 28), (77, 40.5), (77, 67), (54, 80), (31, 67), (31, 40.5)]
app("kite-3d-viewer", [
    front(rpoly(_cube, 5), (31, 28, 77, 80)), behind(rpoly([(54, 28), (77, 40.5), (54, 53.5), (31, 40.5)], [5, 5, 1, 5]), (31, 28, 77, 54), cast=False),
    white(line(54, 54, 54, 80, 3) + line(54, 54, 31, 41, 3) + line(54, 54, 77, 41, 3), clip=rpoly(_cube, 5))])
app("kite-cast", [
    front(rrect(28, 31, 52, 46, 8), (28, 31, 80, 77)),
    white(circle(38, 67.5, 3.4) + arc(36.5, 69, 11.5, 0, 90, 4.6) + arc(36.5, 69, 21, 0, 90, 4.6))])
app("kite-podcasts", [
    behind(arc(54, 52, 21, 215, 505, 6), (30, 28, 78, 72)), front(arc(54, 52, 11.5, 225, 495, 5.5), (40, 36, 68, 60)),
    front(circle(54, 52, 5.2) + rpoly([(48, 61), (60, 60), (57.5, 80), (50.5, 80)], 3.4), (46, 44, 62, 80), joined=True)])
app("kite-radio", [
    behind(line(38, 43, 66, 30.5, 5), (36, 28, 68, 45), tone="grey", pale=0.1), front(rrect(28, 42, 52, 36, 8), (28, 42, 80, 78)),
    white(circle(44, 60, 9.5)), front(circle(44, 60, 4.2), cast=False), white(line(60, 53.5, 71.5, 53.5, 4) + circle(61.5, 66, 3) + circle(70, 66, 3))])
app("kite-assistant", [front(spark(50, 57, 25, 0.34), (28, 32, 75, 82)), behind(spark(71, 36, 10.5, 0.34), (60, 26, 80, 47))])
app("kite-finance", [
    behind(rrect(30, 54, 13, 26, 4.5), (30, 54, 43, 80)), front(rrect(47.5, 42, 13, 38, 4.5), (47, 42, 61, 80)),
    front(rrect(65, 28, 13, 52, 4.5), (65, 28, 78, 80))])
app("kite-photos", [
    behind(rrect(39, 28, 41, 38, 8), (39, 28, 80, 66)), gap(rrect(28, 39, 43, 39, 8), rrect(39, 28, 41, 38, 8)),
    front(rrect(28, 39, 43, 39, 8), (28, 39, 71, 78)), white(circle(41, 51, 4.2)),
    white("M26,82 L26,74 L38,65 Q40,63.6 42,65 L46,68 L54.5,59.5 Q56.4,57.8 58.3,59.5 L73,73 L73,82 Z", clip=rrect(28, 39, 43, 39, 8))])
for _name, _sign in (
        ("kite-writer", white(line(41, 44, 67, 44, 4.2) + line(41, 54, 67, 54, 4.2) + line(41, 64, 57, 64, 4.2))),
        ("kite-sheets", white(rrect(39.5, 41, 29, 27, 4) + rrect(43, 44.5, 9.2, 8.2, 1, hole=True) + rrect(55.8, 44.5, 9.2, 8.2, 1, hole=True)
                              + rrect(43, 56.3, 9.2, 8.2, 1, hole=True) + rrect(55.8, 56.3, 9.2, 8.2, 1, hole=True))),
        ("kite-slides", white(line(42, 66, 42, 56, 6) + line(54, 66, 54, 43, 6) + line(66, 66, 66, 50, 6)))):
    app(_name, [front(_sheet, (31, 28, 77, 80)), _sign])


# The weather, as the Weather app and forecasts show it: sun, moon, cloud and what falls.
def _cloud_at(y=0.0, x=0.0):
    return (circle(43 + x, 58 + y, 11) + circle(57 + x, 51 + y, 14.5) + circle(69.5 + x, 59.5 + y, 9.5) + rrect(43 + x, 54 + y, 26.5, 15, 0))


def weather(name, *shapes):
    coloured("scalable/status", "weather-" + name, toned(shapes, "blue"))


_RAYS = "".join(line(*polar(54, 54, 20.5, a), *polar(54, 54, 23.5, a), 5) for a in range(0, 360, 45))
_MOON = "M58 29C44 29 31 39.5 31 54.5C31 69 42.5 79.5 56 79.5C66 79.5 74 74 77.5 65.5C62 70 47.5 57 58 29Z"
_c, _lo = _cloud_at(6), _cloud_at(-8)
_small_moon = circle(44, 42, 13)
weather("clear", front(circle(54, 54, 14), (40, 40, 68, 68), tone="amber"), front(_RAYS, tone="amber"))
weather("clear-night", front(_MOON, (31, 29, 78, 80), tone="violet"))
weather("few-clouds", front(_sun, (32, 30, 58, 56), tone="amber"), gap(_c, _sun), front(_c, (32, 43, 80, 75), joined=True))
weather("few-clouds-night", front(_small_moon, (31, 29, 57, 55), tone="violet"), gap(_c, _small_moon),
        front(_c, (32, 43, 80, 75), joined=True))
_far = circle(60, 40, 11) + circle(70.5, 46, 8.5) + rrect(48, 42, 22, 12, 6)
weather("overcast", behind(_far, (48, 28, 80, 56), tone="grey", joined=True), gap(_c, _far), front(_c, (32, 43, 80, 75), tone="grey", joined=True))
weather("fog", front(_lo, (32, 29, 80, 61), tone="grey", joined=True),
        behind(line(34, 69, 62, 69, 5) + line(70, 69, 74, 69, 5) + line(42, 78, 72, 78, 5), (32, 66, 76, 80), tone="grey"))
_drop = [(43, 66), (55, 66), (67, 66)]
weather("showers", front(_lo, (32, 29, 80, 61), joined=True),
        front("".join(line(x, y, x - 4, y + 10, 5) for x, y in _drop), (36, 64, 70, 80), tone="sky"))
weather("showers-scattered", front(circle(44, 39.5, 11), (33, 28, 55, 51), tone="amber"), gap(_cloud_at(-3), circle(44, 39.5, 11)),
        front(_cloud_at(-3), (32, 34, 80, 66), joined=True), front("".join(line(x, y + 4, x - 3, y + 11, 5) for x, y in _drop[::2]), (36, 64, 70, 80), tone="sky"))
weather("snow", front(_lo, (32, 29, 80, 61), joined=True),
        front("".join(circle(x, y, 3.6) for x, y in ((42, 68), (55, 74), (68, 68))), (38, 64, 72, 78), tone="sky"))
_bolt = rpoly([(57, 56), (45, 70), (53, 70), (50.5, 82), (64, 66.5), (56, 66.5)], 1.6)
weather("storm", front(_lo, (32, 29, 80, 61), tone="slate", joined=True), gap(_bolt, _lo), front(_bolt, (45, 56, 64, 82), tone="amber"))
weather("severe-alert", front(rpoly([(54, 28), (81, 78), (27, 78)], [8, 8, 8]), (28, 28, 80, 78), tone="red"),
        white(line(54, 46, 54, 59, 5.6) + circle(54, 68.5, 3.5)))

alias("scalable/apps/kite-calendar", "office-calendar", "calendar")
alias("scalable/apps/kite-clock", "alarm-clock")
alias("scalable/apps/preferences-system-time", "clock")
alias("scalable/apps/internet-mail", "mail-client")
alias("scalable/apps/kite-contacts", "contacts", "address-book")
alias("scalable/apps/kite-maps", "maps")
alias("scalable/apps/web-browser", "internet-web-browser")
alias("scalable/apps/kite-recorder", "audio-recorder", "sound-recorder")
alias("scalable/apps/kite-security", "preferences-system-security")
alias("scalable/apps/kite-config", "preferences-other-settings")
alias("scalable/apps/kite-disks", "utilities-disk-utility")
alias("scalable/apps/kite-backup", "system-backup")
alias("scalable/apps/kite-magnifier", "accessories-magnifier")
alias("scalable/apps/multimedia-volume-control", "preferences-desktop-sound")
alias("scalable/apps/system-users", "preferences-system-users")


# Camera (kite-camera, 2026-12-03): the body in front of its paler finder, a
# white lens ring. Its symbolic set: the shutter bar's timer and camera switch, and
# the no-camera page's crossed-out camera.
_cam_top = rrect(41, 30, 26, 18, R_APP)
_cam_body = rrect(28, 38, 52, 39, 8)
app("kite-camera", layered(_cam_top, (41, 30, 67, 48), _cam_body, (28, 38, 80, 77),
                           white(ring(54, 57.5, 10.5, 5)), front(circle(54, 57.5, 8.2), (46, 49, 62, 66), tone="sky", cast=False), white(circle(72.5, 45.5, 2.6))))
# The symbolic set is drawn on the pixel grid like the rest of it (the
# coloured set above turned GRID off): 1 px lines.
GRID = True
_CAM_SYM = rline([(2.25, 4.75), (5, 4.75), (6.2, 2.9), (9.8, 2.9), (11, 4.75), (13.75, 4.75), (13.75, 12.75),
                  (2.25, 12.75)], 1.4, closed=True)


def _cam_turn(a0, a1, c=(8, 9), r=2.75, w=1.2, tip=1.6, half=1.45):
    """One of the switch's two turning arrows: an arc clockwise from a0 to
    a1 and a large head."""
    e = polar(c[0], c[1], r, a1)
    t = math.radians(a1)
    d, n = (math.cos(t), math.sin(t)), (math.sin(t), -math.cos(t))
    head = [(e[0] + tip * d[0], e[1] + tip * d[1]), (e[0] + half * n[0], e[1] + half * n[1]),
            (e[0] - half * n[0], e[1] - half * n[1])]
    return arc(c[0], c[1], r, a0, a1 - 6, w) + poly(head)


# Switch camera, as phones and Windows draw it: a camera body (a little
# taller than the plain one, for room) with two turning arrows inside it.
# Shown at 20 px beside the shutter.
_CAM_TALL = rline([(1.75, 4.25), (4.75, 4.25), (5.95, 2.25), (10.05, 2.25), (11.25, 4.25), (14.25, 4.25),
                   (14.25, 13.75), (1.75, 13.75)], 1.4, closed=True)
sym("actions", "kite-camera-switch", _CAM_TALL + _cam_turn(300, 75) + _cam_turn(120, 255))
sym("actions", "kite-camera-timer",
    ring(8, 9, 4.9, 1.4) + line(8, 9, 8, 6.3, 1.4) + line(6.2, 1.5, 9.8, 1.5, 1.6) + line(8, 1.5, 8, 3.4, 1.4)
    + line(12.2, 4.3, 13.2, 5.3, 1.4))
sym("status", "camera-disabled", slashed(_CAM_SYM + ring(8, 8.6, 2.2, 1.4)))
# Clock's tabs (as Windows 11's Clock): an hourglass for Timer, an alarm clock
# with its two bells for Alarm, the camera's stopwatch for Stopwatch (the
# globe is World clock), and a flag for a stopwatch's lap.
sym("actions", "kite-clock-timer",
    line(3.5, 1.75, 12.5, 1.75, 1.5) + line(3.5, 14.25, 12.5, 14.25, 1.5)
    + rline([(4.75, 2.5), (4.75, 4.6), (8, 8), (11.25, 4.6), (11.25, 2.5)], 1.2, 1.3)
    + rline([(4.75, 13.5), (4.75, 11.4), (8, 8), (11.25, 11.4), (11.25, 13.5)], 1.2, 1.3)
    + poly([(6.2, 12.75), (9.8, 12.75), (8, 10.9)]))
sym("actions", "kite-clock-alarm",
    ring(8, 8.9, 5.1, 1.4) + pline([(8, 6.2), (8, 8.9), (9.9, 10.1)], 1.4)
    + arc(3.1, 3.4, 2.1, 285, 75, 1.4) + arc(12.9, 3.4, 2.1, 285, 75, 1.4)
    + line(4.6, 13.2, 3.6, 14.4, 1.4) + line(11.4, 13.2, 12.4, 14.4, 1.4))
salias("actions/kite-camera-timer", "actions/kite-clock-stopwatch")
sym("actions", "kite-clock-lap",
    line(3.75, 1.75, 3.75, 14.25, 1.5) + rpoly([(3.75, 2.25), (12.75, 2.25), (10.5, 5.6), (12.75, 8.9), (3.75, 8.9)], 0.6))
GRID = False

# The KiteOS mark, flat and calm: the logo's four facets and tail (artwork/logo.svg), in its 512 units.
KITE_FACETS = [
    ([(256, 36), (404, 186), (256, 186)], "#86BDE8"),
    ([(404, 186), (256, 420), (256, 186)], "#4B5AC4"),
    ([(256, 420), (108, 186), (256, 186)], "#6A52C0"),
    ([(108, 186), (256, 36), (256, 186)], "#4A8FD6"),
]
KITE_TAIL = pline(bezier((256, 424), (226, 450), (292, 462), (258, 490)), 14)


def kite_mark(cx, cy, size, tail=True):
    """The KiteOS kite, `size` units from its nose to the end of its tail, centred on cx, cy."""
    k = size / 454
    t = f"translate({f(cx)} {f(cy)}) scale({f(k)}) translate(-256 -263)"
    out = [shp(poly(pts), c, transform=t, stroke=c, sw=10, cast=True) for pts, c in KITE_FACETS]
    if tail:
        out.append(shp(KITE_TAIL, "#7E68CF", transform=t, cast=True))
    return out


app("kiteos", kite_mark(54, 54, 56))
app("kiteos-install", kite_mark(54, 43, 38)
    + [front(rline([(32, 62), (32, 76.5), (76, 76.5), (76, 62)], 5, 6.5), (28, 58, 80, 80), joined=True)])

# Candidates for the taskbar's Start button (owner, 2026-12-01: not the faceted
# kite). Each returns shapes in the 108-unit frame. The owner chose D, "App
# grid", on 2026-12-01; A, B, C and E are kept unused for a later rethink.
def _kite_pts(top=28, height=52, widen=1.0):
    """The logo's kite outline as a plain diamond: nose, spar ends, tail point."""
    k = height / 384
    cross, half = top + 150 * k, 148 * k * widen
    return [(54, top), (54 + half, cross), (54, top + height), (54 - half, cross)], cross, half


def start_four_panes():                            # A
    return [shp("".join(rrect(x, y, 23, 23, 3) for x in (29, 56) for y in (29, 56)), hue(BLUE, 29, 79))]


def start_kite_tile():                             # B
    pts, cross, half = _kite_pts(35, 38, 1.12)
    return [shp(rrect(29, 29, 50, 50, 5), hue(BLUE, 29, 79)),
            shp(rpoly(pts, 1.6), W_, cast=False),
            shp(line(54 - half + 3, cross, 54 + half - 3, cross, 1.5) + line(54, 39, 54, 69, 1.5),
                mix(BLUE, "#FFFFFF", 0.45), cast=False)]


def start_kite_outline():                          # C
    pts, cross, half = _kite_pts(27, 54, 1.2)
    return [shp(rpoly(pts, 2.2), hue(SLATE, 27, 81)),
            shp(line(54 - half + 4, cross, 54 + half - 4, cross, 2.2) + line(54, 32, 54, 76, 2.2), "#9AA3B2",
                cast=False)]


def start_app_grid():                              # D
    dots = "".join(circle(x, y, 6) for x in (34, 54, 74) for y in (34, 54, 74))
    if VIVIDNESS >= 3:                             # livelier levels: the accent blue, then blue to violet
        return [shp(dots, lg(28, 28, 80, 80, mix(BLUE, "#FFFFFF", 0.1), VIOLET))]
    return [shp(dots, hue(BLUE if VIVIDNESS >= 2 else SLATE, 28, 80))]


def start_kite_duotone():                          # E
    (n, r, t, l), cross, _half = _kite_pts(27, 54, 1.2)
    return [shp(rpoly([n, t, l], [1.5, 1.5, 2.2]), hue(mix(BLUE, "#FFFFFF", 0.3), 27, 81), cast=True),
            shp(rpoly([n, r, t], [1.5, 2.2, 1.5]), hue(mix(BLUE, "#000000", 0.08), 27, 81), cast=True)]


START_OPTIONS = {"A": ("Four panes", start_four_panes), "B": ("Kite tile", start_kite_tile),
                 "C": ("Kite outline", start_kite_outline), "D": ("App grid", start_app_grid),
                 "E": ("Kite duotone", start_kite_duotone)}


# The taskbar's Start and Task view buttons, shown at 24 px beside the app icons:
# the app grid (candidate D, the owner's choice), and two window cards, a slate
# one behind a calm blue one.
app("kite-start", start_app_grid())


def start_launcher():
    """The taskbar's Start (owner, 2026-12-15: as Android 17's desktop taskbar
    shows its apps, "make it kiteos style"): three dots and a magnifier for the
    fourth, in the app grid's blue to violet."""
    shape = (circle(41, 41, 12) + circle(67, 41, 12) + circle(41, 67, 12)
             + ring(67, 67, 7.5, 5) + line(73.2, 73.2, 76.6, 76.6, 5))
    if VIVIDNESS >= 3:
        return [shp(shape, lg(28, 28, 80, 80, mix(BLUE, "#FFFFFF", 0.1), VIOLET))]
    return [shp(shape, hue(BLUE if VIVIDNESS >= 2 else SLATE, 28, 80))]


app("kite-launcher", start_launcher())
# Task view in Start's style (owner, 2026-12-15: "make task view icon kiteos
# style like start"): two window cards in the same blue to violet, the one
# behind paler, a gap between them.
app("kite-taskview", [
    shp(rrect(30, 31, 37, 30, 6.5), lg(30, 31, 67, 61, mix(BLUE, "#FFFFFF", 0.45), mix(VIOLET, "#FFFFFF", 0.45))),
    shp(rrect(37, 38.5, 43.5, 38, 9), W_, cast=False),
    shp(rrect(39.5, 41, 38.5, 33, 6.5), lg(39.5, 41, 78, 74, mix(BLUE, "#FFFFFF", 0.1), VIOLET))])

alias("scalable/apps/kite-files", "system-file-manager", "org.xfce.thunar", "thunar", "kite-file-manager")
alias("scalable/apps/kite-terminal", "utilities-terminal", "org.xfce.terminal")
alias("scalable/apps/kite-text", "accessories-text-editor", "org.xfce.mousepad")
alias("scalable/apps/kite-calc", "accessories-calculator")
alias("scalable/apps/kite-settings", "preferences-system", "preferences-desktop", "org.xfce.settings.manager")
alias("scalable/apps/kite-tasks", "utilities-system-monitor", "kite-task-manager")
alias("scalable/apps/kite-apps", "system-software-install", "kite-app-centre")
alias("scalable/apps/kite-screenshot", "accessories-screenshot-tool", "applets-screenshooter", "org.xfce.screenshooter")
alias("scalable/apps/kite-preview", "kite-images", "image-viewer", "org.xfce.ristretto")
alias("scalable/apps/kite-video", "multimedia-video-player")
alias("scalable/apps/kite-music", "multimedia-audio-player")
alias("scalable/apps/kite-generic", "application-default-icon", "application-x-executable-app")
alias("scalable/apps/kite-lock", "system-lock-screen")
alias("scalable/apps/kite-power", "system-shutdown", "system-log-out")
alias("scalable/apps/kite-login-settings", "preferences-system-login")
alias("scalable/apps/kiteos-install", "calamares", "system-installer")


# places: the Files app's folder with a sign in a deep amber ------------------
FOLDER = layered(_back, (29, 31, 79, 70), rrect(28, 46, 52, 31.5, R_APP), (28, 46, 80, 77.5))


def place(name, sign=None, shapes=None, tone="amber"):
    shapes = shapes or FOLDER
    if sign:
        shapes = shapes + [shp(sign, "#A8550F", 0.85, cast=False, stroke="#A8550F", sw=0.7)]
    coloured("scalable/places", name, toned(shapes, tone))


SW = 2.6                         # weight of the signs on a folder
SY = 61.8                        # middle of the folder's front
place("folder")
place("folder-documents", line(46.5, SY - 5.5, 61.5, SY - 5.5, SW) + line(46.5, SY, 61.5, SY, SW)
      + line(46.5, SY + 5.5, 56, SY + 5.5, SW))
place("folder-download", line(54, SY - 7, 54, SY + 5.5, 3) + pline([(48.5, SY), (54, SY + 5.5), (59.5, SY)], 3))
place("folder-music", circle(50.5, SY + 4.5, 3.2) + line(53, SY + 4.5, 53, SY - 6.5, 2.4)
      + rpoly([(51.8, SY - 7.8), (59.6, SY - 5.8), (59.6, SY - 2.2), (51.8, SY - 4.2)], 0.8))
place("folder-pictures", rpoly([(44.5, SY + 7), (50.5, SY - 3), (55, SY + 3), (58.2, SY - 1), (63.5, SY + 7)], 1)
      + circle(59.5, SY - 6.3, 2.3))
place("folder-videos", qpoly([(50, SY - 7), (50, SY + 7), (62, SY)], 1.6))
place("folder-templates", box(45.5, SY - 7.5, 17, 15, 2.5, 2.2) + line(49.5, SY - 3, 58.5, SY - 3, 2.2))
place("folder-publicshare", circle(47.5, SY, 2.7) + circle(60, SY - 6, 2.7) + circle(60, SY + 6, 2.7)
      + line(47.5, SY, 60, SY - 6, 2) + line(47.5, SY, 60, SY + 6, 2))
place("folder-remote", ring(54, SY, 6.6, 2) + line(47.5, SY, 60.5, SY, 1.8)
      + arcp((49.6, SY), (54, SY - 6.1), (54, SY + 6.1), 1.8) + arcp((58.4, SY), (54, SY + 6.1), (54, SY - 6.1), 1.8))
place("network-workgroup", rrect(51, SY - 7.5, 6, 5, 1.2) + rrect(44.5, SY + 3, 6, 5, 1.2)
      + rrect(57.5, SY + 3, 6, 5, 1.2) + line(54, SY - 3, 54, SY + 0.5, 1.8)
      + rline([(47.5, SY + 3.5), (47.5, SY + 0.3), (60.5, SY + 0.3), (60.5, SY + 3.5)], 1, 1.8))
place("user-home", rpoly([(54, SY - 8.5), (62.8, SY - 1), (62.8, SY + 7.5), (45.2, SY + 7.5), (45.2, SY - 1)], 1.2)
      + rrect(52, SY + 1.8, 4, 5.7, 1, hole=True))
place("user-desktop", box(44.5, SY - 8, 19, 12.5, 2.2, 2.2) + line(49.5, SY + 7.5, 58.5, SY + 7.5, 2.2))
_open = rpoly([(38, 48), (82, 48), (75.5, 77.5), (28.5, 77.5)], [6, 5, 6.5, 6.5])
place("folder-open", shapes=[behind(_back, (29, 31, 79, 70), pale=0.3), white(rrect(35, 41, 38, 20, 3.5), 0.9),
                             gap(_open, _back), front(_open, (28, 46, 80, 77.5))], )

_bin = rpoly([(33.5, 44), (74.5, 44), (71, 80), (37, 80)], [2, 2, 8, 8])
_ribs = white(line(46, 54, 46.8, 69.5, 4) + line(54, 54, 54, 69.5, 4) + line(62, 54, 61.2, 69.5, 4))
_lid_ = line(32, 39.5, 76, 39.5, 6)
place("user-trash", tone="grey", shapes=[
    behind(rline([(46, 38), (46, 31), (62, 31), (62, 38)], 3, 5), (43, 28, 65, 38), pale=0.2, joined=True), front(_lid_, (29, 36, 79, 43)),
    front(_bin, (33, 45, 75, 80)), _ribs])
place("user-trash-full", tone="grey", shapes=[
    behind(rrect(37, 31, 18, 24, 4), (37, 31, 55, 55), tone="blue", transform="rotate(-10 46 43)"),
    behind(rrect(51, 28.5, 18, 26, 4), (51, 28, 69, 54), tone="blue", pale=0.65, transform="rotate(9 60 41)"),
    front(_bin, (33, 45, 75, 80)), _ribs])
coloured("scalable/places", "start-here", kite_mark(54, 54, 76))
alias("scalable/places/folder", "folder-drag-accept", "mimetypes/inode-directory")
alias("scalable/places/folder-download", "folder-downloads")
alias("scalable/places/folder-publicshare", "folder-public")
alias("scalable/places/folder-remote", "folder-network")
alias("scalable/places/start-here", "distributor-logo", "debian-logo", "kiteos-logo")


# devices: plain slate objects ----------------------------------------------
# Devices: the apps' recipe (front(), behind(), white()) in slate and grey, with
# a lit screen in sky, contacts in amber and a green light where the thing has one.
def device(name, shapes, directory="scalable/devices", tone="grey"):
    coloured(directory, name, toned(shapes, tone))


def lit(d, box_):
    """A screen that is on."""
    return front(d, box_, tone="sky", cast=False)


def light(*xy, r=2.8):
    return shp("".join(circle(x, y, r) for x, y in xy), "#5FE08C", cast=False)


device("computer", [
    front(rrect(32, 31, 44, 34, 6), (32, 31, 76, 65), tone="slate"), lit(rrect(36, 35, 36, 25, 3), (36, 35, 72, 60)),
    front("M28 66H80V68A7 7 0 0 1 73 75H35A7 7 0 0 1 28 68Z", (28, 66, 80, 75)), white(line(49, 68.2, 59, 68.2, 2.6), 0.7)])
device("video-display", [
    behind(rrect(49.5, 64, 9, 12, 0) + line(43, 77, 65, 77, 6), (40, 64, 68, 80), pale=0.2, joined=True),
    front(rrect(28, 29, 52, 39, 8), (28, 29, 80, 68), tone="slate"), lit(rrect(32.5, 33.5, 43, 30, 4), (32, 33, 76, 64))])
_top = rpoly([(37, 35), (71, 35), (80, 56), (28, 56)], [6, 6, 3, 3])
device("drive-harddisk", [
    behind(_top, (28, 35, 80, 56)), gap(rrect(28, 51, 52, 24, 8), _top), front(rrect(28, 51, 52, 24, 8), (28, 51, 80, 75)),
    white(line(37.5, 63, 54, 63, 4)), light((70, 63), r=3.2)])
device("drive-harddisk-solidstate", [
    front(rrect(28, 34, 52, 40, 8), (28, 34, 80, 74), tone="slate"), white(rrect(35.5, 41.5, 37, 13, 3.4), 0.95),
    contacts("".join(rrect(x, 62, 5, 12, 0) for x in (37, 46.7, 56.3, 66)))])
device("drive-removable-media", [
    behind(rrect(43.5, 28, 21, 20, 4), (43, 28, 65, 48)), white(rrect(48, 33, 4, 4.6, 1) + rrect(56, 33, 4, 4.6, 1)),
    gap(rrect(38, 41, 32, 39, 8), rrect(43.5, 28, 21, 20, 4)), front(rrect(38, 41, 32, 39, 8), (38, 41, 70, 80), tone="slate"),
    light((54, 68), r=3.4)])
device("media-flash", [
    front("M41 28H61.5Q64 28 65.8 29.8L73.2 37.2Q75 39 75 41.5V72A8 8 0 0 1 67 80H41A8 8 0 0 1 33 72V36A8 8 0 0 1 41 28Z",
          (33, 28, 75, 80), tone="slate"),
    contacts("".join(rrect(x, 33.5, 4.6, 11, 1.6) for x in (40.5, 48.3, 56.1))), white(rrect(40.5, 56, 27, 16.5, 3.6))])
device("media-optical", [
    behind(circle(54, 54, 26) + circle(54, 54, 4.4, hole=True)),
    shp(arc(54, 54, 17, 15, 75, 11, cap=False), "#8FD0F5", 0.75, cast=False),
    shp(arc(54, 54, 17, 195, 255, 11, cap=False), "#C3A6F2", 0.75, cast=False), white(ring(54, 54, 7.6, 3.4))])
device("phone", [
    front(rrect(38, 28, 32, 52, 8), (38, 28, 70, 80), tone="slate"), lit(rrect(42, 32, 24, 44, 4.5), (42, 32, 66, 76)),
    white(line(50, 71, 58, 71, 2.8))])
device("printer", [
    behind(_paper_in, (38, 28, 70, 52), tone="blue"), gap(_prn, _paper_in), front(_prn, (28, 42, 80, 71)),
    gap(_paper_out, _prn), behind(_paper_out, (38, 58, 70, 80), tone="blue", pale=0.3),
    white(line(45.5, 66, 62.5, 66, 3.4) + line(45.5, 73, 56, 73, 3.4)), light((71.5, 50))])
device("camera-photo", [
    behind(_cam_top, (41, 30, 67, 48)), gap(_cam_body, _cam_top), front(_cam_body, (28, 38, 80, 77), tone="slate"),
    white(ring(54, 57.5, 10.5, 5)), lit(circle(54, 57.5, 8.2), (46, 49, 62, 66)), white(circle(72.5, 45.5, 2.6))])
device("audio-headphones", [
    behind(arc(54, 55, 21.5, -100, 100, 6.5), (30, 30, 78, 60), pale=0.15, joined=True),
    front(rrect(28, 52, 15, 26, 7) + rrect(65, 52, 15, 26, 7), (28, 52, 80, 78), tone="slate")])
device("input-keyboard", [
    front(rrect(27, 36, 54, 36, 8), (27, 36, 81, 72)),
    white("".join(rrect(x, y, 5.6, 5.6, 1.7) for y in (43, 51.5) for x in (33.5, 42.3, 51.2, 60.1, 68.9))
          + rrect(42.3, 60, 23.4, 5.4, 2))])
device("input-mouse", [
    front(rrect(36, 28, 36, 52, 18), (36, 28, 72, 80)), lit(rrect(51.2, 36.5, 5.6, 13, 2.8), (51, 36, 57, 50))])
device("input-touchpad", [
    front(rrect(28, 32, 52, 44, 8), (28, 32, 80, 76)), white(line(28, 62.5, 80, 62.5, 3.4) + line(54, 62.5, 54, 76, 3.4))])
device("network-wired", [
    front(rrect(47, 62, 14, 18, 4), (47, 62, 61, 80), tone="slate"), front(rrect(34, 29, 40, 38, 8), (34, 29, 74, 67)),
    contacts("".join(rrect(x, 29, 4, 12, 0) for x in (42.5, 49, 55, 61.5))), white(rrect(45.5, 52.5, 17, 7.5, 3))])
device("network-wireless", [
    behind(arc(54, 60, 25, -42, 42, 5.6), (36, 32, 72, 44), tone="sky", joined=True),
    front(arc(54, 60, 14, -42, 42, 5.6), (44, 42, 64, 52), tone="sky"),
    front(rrect(28, 55, 52, 22, 8), (28, 55, 80, 77)), light((39, 66), (48, 66)), white(line(59, 66, 70, 66, 4))])
device("battery", [
    behind(rrect(70, 46.5, 10.5, 15, 4), (70, 46, 81, 62)), gap(rrect(27.5, 37, 48, 34, 9), rrect(70, 46.5, 10.5, 15, 4), 1.4),
    front(rrect(27.5, 37, 48, 34, 9), (27, 37, 76, 71), tone="slate"),
    front(rrect(33, 42.5, 26, 23, 4.5), (33, 42, 59, 66), tone="green", cast=False)])
device("network-server", [
    front(rrect(29, 29, 50, 23.5, 7), (29, 29, 79, 52)), front(rrect(29, 55.5, 50, 23.5, 7), (29, 55, 79, 79)),
    light((39, 40.7), (39, 67.2), r=3), white(line(53, 40.7, 69.5, 40.7, 4) + line(53, 67.2, 69.5, 67.2, 4))],
       directory="scalable/places")
device("audio-speakers", [
    front(rrect(34, 28, 40, 52, 8), (34, 28, 74, 80), tone="slate"), white(circle(54, 39, 4.2)), white(ring(54, 61, 10, 4.4)),
    lit(circle(54, 61, 4.6), (49, 56, 59, 66))])
device("audio-input-microphone", [
    behind(arc(54, 50, 20, 90, 270, 6) + line(54, 70, 54, 77, 6) + line(45, 77, 63, 77, 6), (31, 47, 77, 80), pale=0.2, joined=True),
    front(rrect(43, 28, 22, 35, 11), (43, 28, 65, 63), tone="slate"), white(line(51, 38.5, 57, 38.5, 3) + line(51, 46, 57, 46, 3))])
device("input-gaming", [
    front(_pad, (28, 37, 80, 73)), white(line(37.5, 50.5, 47.5, 50.5, 4.4) + line(42.5, 45.5, 42.5, 55.5, 4.4)
                                         + circle(64, 54, 3.2) + circle(70, 47, 3.2))])
_pen = rotp([(-3.6, -20), (3.6, -20), (3.6, 13), (0, 20), (-3.6, 13)], 40, (0, 0))
_pen = rpoly([(x + 66, y + 49) for x, y in _pen], [3, 3, 1.2, 1.2, 1.2])
device("input-tablet", [
    front(rrect(28, 34, 52, 42, 8), (28, 34, 80, 76), tone="slate"), white(rrect(34, 40, 40, 30, 4), 0.22),
    front(_pen, (52, 30, 80, 66), tone="orange")])
device("media-floppy", [
    front("M37 29H67Q70 29 72 31L77 36Q79 38 79 41V71A8 8 0 0 1 71 79H37A8 8 0 0 1 29 71V37A8 8 0 0 1 37 29Z", (29, 29, 79, 79),
          tone="slate"),
    white("M41 29H64V41A3.5 3.5 0 0 1 60.5 44.5H44.5A3.5 3.5 0 0 1 41 41Z", 0.95), front(rrect(55, 32.5, 4.6, 8, 1.6), tone="slate", cast=False),
    white("M37 79V60A4 4 0 0 1 41 56H67A4 4 0 0 1 71 60V79Z", 0.95)])
device("media-tape", [
    front(rrect(28, 35, 52, 39, 8), (28, 35, 80, 74), tone="slate"), white(rrect(35, 42, 38, 17, 5)),
    front(circle(44, 50.5, 4.6) + circle(64, 50.5, 4.6), tone="slate", cast=False), white(line(45, 67.5, 63, 67.5, 4), 0.7)])
device("modem", [
    behind(line(70, 59, 70, 33, 5.5), (67, 30, 73, 60), tone="slate", pale=0.1), gap(rrect(28, 53, 52, 24, 8), line(70, 59, 70, 33, 5.5)),
    front(rrect(28, 53, 52, 24, 8), (28, 53, 80, 77)), light((39, 65), (48, 65), (57, 65))])
_lid = rpoly([(30, 47), (73, 30), (77, 37.5), (36, 55)], 3)
device("scanner", [
    behind(_lid, (30, 30, 77, 55), tone="slate", pale=0.1), gap(rrect(28, 51, 52, 25, 8), _lid),
    front(rrect(28, 51, 52, 25, 8), (28, 51, 80, 76)), lit(line(37.5, 63.5, 61, 63.5, 4.4), (35, 61, 64, 66)), light((70.5, 63.5))])
alias("scalable/devices/computer", "computer-laptop", "laptop")
alias("scalable/devices/drive-harddisk", "drive-harddisk-system", "drive-multidisk", "drive-harddisk-ieee1394")
alias("scalable/devices/drive-harddisk-solidstate", "drive-harddisk-nvme")
alias("scalable/devices/drive-removable-media", "drive-removable-media-usb", "media-removable", "drive-harddisk-usb")
alias("scalable/devices/media-optical", "drive-optical", "media-optical-cd-audio", "media-optical-dvd")
alias("scalable/devices/media-flash", "media-flash-sd-mmc", "media-memory-sd")
alias("scalable/devices/phone", "smartphone", "multimedia-player")
alias("scalable/devices/camera-photo", "camera", "camera-web", "camera-video")
alias("scalable/devices/audio-headphones", "audio-headset")
alias("scalable/devices/video-display", "display", "monitor")
alias("scalable/devices/network-wireless", "network-wireless-router")
alias("scalable/devices/printer", "printer-network")


# file types: a white page with a thin outline and a folded corner; the type
# is ONE coloured sign in the middle ----------------------------------------
MIME_PAGE = rpoly([(12, 4), (39, 4), (52, 17), (52, 60), (12, 60)], [7, 2.5, 2.5, 7, 7])
MIME_FOLD = rpoly([(39, 4), (52, 17), (44, 17), (39, 12)], [0.6, 0.6, 4.5, 4.5])


def mime(name, colour, sign):
    coloured("scalable/mimetypes", name, [
        shp(MIME_PAGE, lg(0, 4, 0, 60, PAPER, PAPER2), stroke=LINE, sw=1, cast=True),
        shp(MIME_FOLD, mix(colour, "#FFFFFF", 0.78 - 0.12 * VIVIDNESS) if VIVIDNESS else LIGHT, stroke=LINE, sw=1),
        shp(sign, colour)], frame="", dy=1)


MW = 2.6                          # weight of the signs on a page
mime("text-x-generic", "#8A93A6",
     line(20, 28, 44, 28, MW) + line(20, 35, 44, 35, MW) + line(20, 42, 44, 42, MW) + line(20, 49, 35, 49, MW))
mime("x-office-document", BLUE,
     line(20, 27, 35, 27, 3.4) + line(20, 35, 44, 35, MW) + line(20, 42, 44, 42, MW) + line(20, 49, 38, 49, MW))
mime("x-office-spreadsheet", GREEN,
     box(18.5, 25, 27, 26, 2.5, 2.2) + line(19, 33.6, 45, 33.6, 2) + line(19, 42.3, 45, 42.3, 2)
     + line(27.5, 25.5, 27.5, 50.5, 2))
mime("x-office-presentation", ORANGE,
     box(17.5, 25, 29, 21, 2.5, 2.2) + line(32, 46, 32, 52, 2.2) + line(26, 52.5, 38, 52.5, 2.2)
     + rrect(23, 36, 3.6, 6, 0.8) + rrect(29.8, 32, 3.6, 10, 0.8) + rrect(36.6, 34, 3.6, 8, 0.8))
mime("application-pdf", RED,
     line(19.5, 32.5, 19.5, 44, 2.4) + line(19.5, 32.5, 22.2, 32.5, 2.4) + line(19.5, 38.6, 22.2, 38.6, 2.4)
     + arc(22.2, 35.55, 3.05, 0, 180, 2.4)
     + line(28.5, 32.5, 28.5, 44, 2.4) + line(28.5, 32.5, 30.2, 32.5, 2.4) + line(28.5, 44, 30.2, 44, 2.4)
     + arc(30.2, 38.25, 5.75, 0, 180, 2.4)
     + line(39.5, 32.5, 39.5, 44, 2.4) + line(39.5, 32.5, 45, 32.5, 2.4) + line(39.5, 38.3, 43.8, 38.3, 2.4))
mime("text-html", ORANGE,
     pline([(23, 31), (17.5, 38), (23, 45)], MW) + pline([(41, 31), (46.5, 38), (41, 45)], MW)
     + line(35, 29.5, 29, 46.5, MW))
mime("text-x-script", SLATE, pline([(20, 30), (27, 37), (20, 44)], 3) + line(30.5, 44, 41.5, 44, 3))
mime("image-x-generic", CORAL,
     rpoly([(16.5, 50), (27, 32), (34, 43), (38.5, 37.5), (47.5, 50)], 1.4) + circle(39.5, 28, 3.4))
mime("audio-x-generic", VIOLET,
     ellipse(24.5, 46, 4.4, 3.4, -20) + ellipse(40, 43, 4.4, 3.4, -20)
     + rrect(26.3, 27.5, 2.6, 18, 0.6) + rrect(41.8, 24.5, 2.6, 18, 0.6)
     + rpoly([(26.3, 27.5), (44.4, 24), (44.4, 28.8), (26.3, 32.3)], 0.6))
mime("video-x-generic", TEAL, qpoly([(26, 27), (26, 49), (44, 38)], 2.2))
mime("application-x-archive", "#C98E2A",
     "".join(rrect(28 if i % 2 else 32, 6 + i * 4, 4, 3, 0.8) for i in range(6))
     + rrect(27, 31, 10, 16, 2.5) + rrect(29.8, 39, 4.4, 5, 1, hole=True))
_box = (rline([(32, 24), (44, 30), (44, 45), (32, 51), (20, 45), (20, 30)], 1, MW, closed=True)
        + pline([(20.8, 30.4), (32, 36), (43.2, 30.4)], MW) + line(32, 36, 32, 50.4, MW))
mime("package-x-generic", "#A8743E", _box)
mime("application-vnd.debian.binary-package", "#C2365F", _box)
mime("application-x-executable", GREY, gear(32, 38, 12, 9.2, 8, 3.8, top=0.32, root=0.6, r=0.7, turn=22.5))
mime("application-json", "#B8941F",
     rline([(27, 26), (24.5, 26), (24.5, 35.5), (21, 38), (24.5, 40.5), (24.5, 50), (27, 50)], 1.4, MW)
     + rline([(37, 26), (39.5, 26), (39.5, 35.5), (43, 38), (39.5, 40.5), (39.5, 50), (37, 50)], 1.4, MW)
     + circle(32, 44.5, 1.7))
mime("application-x-cd-image", "#5D7394", ring(32, 38, 11, MW) + ring(32, 38, 3.4, MW))
mime("font-x-generic", VIOLET, pline([(20.5, 50), (32, 25), (43.5, 50)], 3.2) + line(25.5, 41, 38.5, 41, 2.8))
mime("application-x-desktop", BLUE, "".join(rrect(x, y, 9.5, 9.5, 2) for x in (21.5, 33) for y in (27.5, 39)))
mime("unknown", "#8A93A6",
     arc(32, 33, 5.5, -80, 150, 3) + line(*polar(32, 33, 5.5, 150), 32, 42, 3) + circle(32, 48, 1.9))
alias("scalable/mimetypes/text-x-generic", "text-plain", "text-x-readme")
alias("scalable/mimetypes/text-x-script", "application-x-shellscript", "text-x-makefile", "application-x-perl")
alias("scalable/mimetypes/text-html", "application-xhtml+xml", "text-xml", "application-xml")
alias("scalable/mimetypes/x-office-document", "application-vnd.oasis.opendocument.text",
      "application-vnd.openxmlformats-officedocument.wordprocessingml.document", "application-msword",
      "application-rtf")
alias("scalable/mimetypes/x-office-spreadsheet", "application-vnd.oasis.opendocument.spreadsheet",
      "application-vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application-vnd.ms-excel")
alias("scalable/mimetypes/x-office-presentation", "application-vnd.oasis.opendocument.presentation",
      "application-vnd.openxmlformats-officedocument.presentationml.presentation", "application-vnd.ms-powerpoint")
alias("scalable/mimetypes/application-x-archive", "application-zip", "application-x-zip", "application-x-tar",
      "application-x-compressed-tar", "application-x-7z-compressed", "application-gzip", "application-x-bzip",
      "application-x-xz", "application-x-xz-compressed-tar", "application-x-rar", "application-zstd",
      "application-x-zstd-compressed-tar")
alias("scalable/mimetypes/application-vnd.debian.binary-package", "application-x-deb")
alias("scalable/mimetypes/application-x-executable", "application-x-object")
alias("scalable/mimetypes/application-x-cd-image", "application-x-iso9660-image", "application-x-raw-disk-image")
alias("scalable/mimetypes/font-x-generic", "font-ttf", "font-otf", "application-x-font-ttf")
alias("scalable/mimetypes/unknown", "application-octet-stream")




# ───────────────────────── coloured: the rest of the standard set ─────────────────────────
# Settings pages, categories, dialogs and emblems that KiteOS did not draw yet
# (see COVERAGE.md). Category and settings apps are tiles: a rounded square in one
# hue with the matching symbolic glyph in white; dialogs and emblems are round
# badges with a white mark.

def glyph(name, k=2.1, cx=54.0, cy=54.0, colour=W_):
    """A symbolic drawing reused in white (or `colour`), scaled about its middle."""
    if name in ("applications-system", "emblem-system"):     # the outline gear: a solid white gear with a hole here
        return shp(gear(cx, cy, 6.9 * k, 5.2 * k, 8, 2.3 * k, top=0.36, root=0.66, r=0.45 * k), colour, cast=False)
    return shp(sym_d(name), colour, transform=f"translate({f(cx - 8 * k)} {f(cy - 8 * k)}) scale({f(k)})", cast=False)


def tile(directory, name, tone, glyph_name, k=2.3):
    """A category: its sign, a little bolder, on a card in the apps' style."""
    sign = glyph(glyph_name, k)
    coloured("scalable/" + directory, name, toned([
        front(rrect(29, 29, 50, 50, 11), (29, 29, 79, 79)), dict(sign, stroke=W_, sw=0.5)], tone))


def badge(directory, name, tone, marks, r=25.5):
    """A round badge in the apps' style; marks are white shapes in the 108-unit frame."""
    coloured("scalable/" + directory, name, toned(
        [front(circle(54, 54, r), (54 - r, 54 - r, 54 + r, 54 + r))]
        + [m if isinstance(m, dict) else white(m) for m in marks], tone))


MK = 6.0                                   # weight of a mark on a badge

for _name, _tone, _glyph in (
        ("applications-accessories", "teal", "edit-cut"),
        ("applications-development", "slate", "utilities-terminal"),
        ("applications-engineering", "orange", "applications-engineering"),
        ("applications-games", "green", "input-gaming"),
        ("applications-graphics", "coral", "preferences-desktop-appearance"),
        ("applications-internet", "blue", "folder-remote"),
        ("applications-multimedia", "violet", "media-playback-start"),
        ("applications-office", "kite", "folder-documents"),
        ("applications-other", "grey", "view-grid"),
        ("applications-science", "teal", "applications-science"),
        ("applications-system", "grey", "applications-system"),
        ("applications-utilities", "green", "accessories-calculator"),
        ("preferences-desktop-peripherals", "slate", "input-mouse"),
        ("preferences-desktop-personal", "violet", "avatar-default"),
        ("preferences-other", "grey", "view-more-horizontal"),
        ("system-help", "blue", "dialog-question")):
    tile("categories", _name, _tone, _glyph)
alias("scalable/apps/blueman", "blueman-device", "preferences-system-bluetooth")
alias("scalable/apps/kiteos-install", "install-debian")
alias("scalable/apps/kite-terminal", "org.xfce.terminal-settings")

# dialogs and status
_q = polar(54, 45, 8.5, 150)
badge("status", "dialog-information", "blue", [circle(54, 40, 3.8) + line(54, 51, 54, 68, MK)])
badge("status", "dialog-question", "blue", [arc(54, 45, 8.5, -80, 150, MK) + line(*_q, 54, 59, MK) + circle(54, 68, 3.6)])
badge("status", "dialog-error", "red", [line(45, 45, 63, 63, MK) + line(63, 45, 45, 63, MK)])
coloured("scalable/status", "dialog-warning", toned([
    front(rpoly([(54, 28), (81, 78), (27, 78)], [8, 8, 8]), (28, 28, 80, 78)),
    shp(line(54, 46, 54, 59, MK) + circle(54, 68.5, 3.6), SLATE, cast=False)], "amber"))
badge("status", "dialog-password", "slate", [ring(45, 63, 7.5, 5) + line(50.5, 57.5, 67, 41, 5) + line(61.5, 46.5, 67, 52, 5)])
for _name, _tone, _mark in (("security-high", "green", TICK), ("security-medium", "amber", line(44, 54, 64, 54, MK)),
                            ("security-low", "red", line(54, 42, 54, 56, MK) + circle(54, 66, 3.6))):
    coloured("scalable/status", _name, toned(shield(white(_mark)), _tone))
_up = line(54, 67, 54, 42, MK) + pline([(44, 52), (54, 42), (64, 52)], MK)
badge("status", "software-update-available", "blue", [_up])
badge("status", "software-update-urgent", "red", [_up])
badge("status", "image-loading", "grey", ["".join(circle(x, 54, 3.8) for x in (42, 54, 66))])
_pic2 = rrect(28, 32, 52, 44, 8)
coloured("scalable/status", "image-missing", toned([
    front(_pic2, (28, 32, 80, 76)),
    white("M26,80 L26,70 L40,58 Q42,56.6 44,58.2 L54,67 L59,63 Q61,61.6 63,63 L82,76 L82,80 Z", 0.8, clip=_pic2),
    white(line(38, 68, 70, 40, 9), clip=_pic2), shp(line(38, 68, 70, 40, 5), "#D8434F", cast=False)], "grey"))
coloured("scalable/status", "avatar-default", toned(PERSON, "violet"))
alias("scalable/status/dialog-error", "printer-error")

# emblems: small round badges
for _name, _tone, _glyph in (("emblem-default", "green", "object-select"), ("emblem-documents", "blue", "folder-documents"),
                               ("emblem-downloads", "blue", "folder-download"), ("emblem-favorite", "red", "emblem-favorite"),
                               ("emblem-mail", "blue", "mail-message-new"), ("emblem-photos", "coral", "folder-pictures"),
                               ("emblem-readonly", "slate", "changes-prevent"), ("emblem-shared", "blue", "emblem-shared"),
                               ("emblem-synchronized", "green", "view-refresh"), ("emblem-system", "slate", "emblem-system")):
    badge("emblems", _name, _tone, [dict(glyph(_glyph, 2.0), stroke=W_, sw=0.5)], r=26)
badge("emblems", "emblem-important", "red", [line(54, 41, 54, 59, MK) + circle(54, 68, 3.6)], r=26)
badge("emblems", "emblem-unreadable", "red", [line(41, 54, 67, 54, 7)], r=26)
badge("emblems", "emblem-symbolic-link", "slate", [line(44, 64, 64, 44, MK) + pline([(49, 44), (64, 44), (64, 59)], MK)],
      r=26)
alias("scalable/emblems/emblem-default", "emblem-ok", "emblem-checked")

# devices
alias("scalable/devices/audio-speakers", "audio-card")
alias("scalable/devices/phone", "pda")

# places and file types
place("user-bookmarks", rpoly([polar(54, 62, r, a) for a, r in zip(range(0, 360, 36), [8.5, 3.6] * 5)], 0.8))
mime("text-x-generic-template", "#8A93A6",
     "".join(line(x, 25, x + 3, 25, MW) + line(x, 51, x + 3, 51, MW) for x in (20, 26.5, 33, 39.5))
     + "".join(line(19, y, 19, y + 3, MW) + line(45, y, 45, y + 3, MW) for y in (29, 36, 43)))
mime("x-office-address-book", VIOLET, circle(32, 31, 5.5)
     + "M20,50 C21,42 26,38.5 32,38.5 C38,38.5 43,42 44,50 Z")
mime("x-office-calendar", RED, box(19, 24, 26, 25, 3, 2.2) + line(19.5, 31.5, 44.5, 31.5, 2.2)
     + line(25, 21, 25, 26, 2.2) + line(39, 21, 39, 26, 2.2) + "".join(circle(x, y, 1.6) for x in (25, 32, 39)
                                                                          for y in (37.5, 43)))
alias("scalable/mimetypes/image-x-generic", "image-jpeg", "image-png", "image-gif", "image-webp", "image-heif", "image-bmp", "image-tiff")
alias("scalable/mimetypes/audio-x-generic", "audio-mpeg", "audio-flac", "audio-x-vorbis+ogg", "audio-ogg", "audio-x-wav",
      "audio-x-flac", "audio-aac", "audio-mp4")
alias("scalable/mimetypes/video-x-generic", "video-mp4", "video-x-matroska", "video-webm", "video-quicktime",
      "video-x-msvideo")
alias("scalable/mimetypes/application-x-archive", "application-vnd.rar")
alias("scalable/mimetypes/application-x-cd-image", "application-vnd.efi.iso")


# ── The wider set (owner, 2026-12-15: "also make the icon more complete") ────
# More kinds of app, pages of Settings, folders (also for "Change folder icon" in
# Files), devices and file types. Tones are given here, beside each drawing.
def app2(name, tone, shapes):
    TONE_OF[name] = tone
    app(name, shapes)


def signed(shape, sign, k=2.3, cy=54.0):
    """A main shape with a sign of the symbolic set in white, a little bolder."""
    return [shape, dict(glyph(sign, k, cy=cy), stroke=W_, sw=0.45)]


CARD, CARD_BOX = rrect(28, 31, 52, 46, 8), (28, 31, 80, 77)


def plane(k, cy=54.0, **kw):
    """The airplane-mode sign, which sym_d() cannot give (it is a turned drawing)."""
    return dict(white(rpoly(S_PLANE, 0.7)), transform=f"translate(54 {f(cy)}) rotate(45) scale({f(k)}) translate(-8 -8)", **kw)


# kinds of app
_t1, _t2 = bubble(28, 29, 34, 30, 8, 35), bubble(45, 43, 35, 29, 8, 73)
app2("kite-translate", "blue", [
    front(_t1, (28, 29, 62, 67), joined=True), white(pline([(34, 49), (39.7, 36), (45.4, 49)], 3.6) + line(36.5, 45, 43, 45, 3)),
    gap(_t2, _t1), behind(_t2, (45, 43, 80, 80), pale=0.25, joined=True),
    white(line(62.5, 48, 62.5, 51, 3.4) + line(53.5, 52.6, 71.5, 52.6, 3.4) + line(67.5, 53, 56, 66.5, 3.4) + line(57.5, 53, 69, 66.5, 3.4))])
_bl = "M54 37C48 31.5 39 30.5 31.5 31.5Q28 32 28 35.5V68.5Q28 72 31.5 71.7C39 71 48 72 54 77Z"
_br = "M54 37C60 31.5 69 30.5 76.5 31.5Q80 32 80 35.5V68.5Q80 72 76.5 71.7C69 71 60 72 54 77Z"
app2("kite-books", "orange", [
    front(_bl, (28, 31, 80, 77)), behind(_br, (28, 31, 80, 77), pale=0.3), white(line(54, 37, 54, 77, 3)),
    white(line(35, 43, 46, 44.5, 3.6) + line(35, 53, 46, 54.5, 3.6))])
_clap = rrect(28, 45, 52, 33, 7)
_arm = rpoly(rotp([(29, 34.5), (79, 34.5), (79, 43.5), (29, 43.5)], -7, (30, 43)), 3)
app2("kite-video-editor", "pink", [
    behind(_arm, (28, 26, 80, 44), tone="slate", pale=0.0),
    white("".join(poly(rotp([(x, 34), (x + 6, 34), (x + 1, 44), (x - 5, 44)], -7, (30, 43))) for x in (38, 52, 66)), clip=_arm),
    front(_clap, (28, 45, 80, 78)), white(rpoly([(48, 52.5), (48, 70.5), (63.5, 61.5)], 2.6))])
app2("kite-photo-editor", "teal", [
    front(rrect(28, 30, 46, 46, 8), (28, 30, 74, 76)), white(circle(41.5, 42.5, 4)),
    white("M26,80 L26,69 L38,59.5 Q40,58.2 42,59.5 L60,74 L62,80 Z", clip=rrect(28, 30, 46, 46, 8)),
    gap(_pencil, rrect(28, 30, 46, 46, 8)), front(_pencil, (50, 42, 79, 72), tone="amber")])
_drp = rpoly(rotp([(49.5, 46), (58.5, 46), (58.5, 70), (54, 78), (49.5, 70)], 45, (54, 54)), [1.5, 1.5, 4, 3, 4])
_BIGGER = "translate(53.5 54.5) scale(1.22) translate(-55.5 -53)"
app2("kite-colour-picker", "teal", [
    behind(_drp, (34, 48, 62, 76), pale=0.2, transform=_BIGGER),
    front(line(51, 41, 67, 57, 7) + line(58, 50, 69, 39, 13), (46, 30, 78, 62), tone="slate", joined=True, transform=_BIGGER)])
app2("kite-whiteboard", "sky", [
    behind(line(43, 68, 38, 78, 5) + line(65, 68, 70, 78, 5), (35, 66, 73, 80), tone="grey", pale=0.2),
    front(rrect(28, 30, 52, 40, 8), (28, 30, 80, 70)),
    white(pline(bezier((36, 56), (42, 36), (50, 66), (56, 48)), 4.2) + ring(66, 49, 5.5, 3.6))])
app2("kite-timer", "coral", [
    front(line(54, 33, 54, 40, 6) + line(48, 31, 60, 31, 5.5) + line(71, 40, 74, 37, 5.5), tone="slate", joined=True),
    gap(circle(54, 57, 22.5), rrect(44, 28, 34, 16, 0), 1.6), front(circle(54, 57, 22.5), (31, 34, 77, 80)),
    white(line(54, 46, 54, 57.5, 5.2) + circle(54, 57.5, 3.8))])
_heart = "M54 78C40 68.5 28.5 59 28.5 45.5C28.5 36.5 35 31 42 31C47 31 51.5 33.8 54 38C56.5 33.8 61 31 66 31C73 31 79.5 36.5 79.5 45.5C79.5 59 68 68.5 54 78Z"
app2("kite-health", "red", [front(_heart, (28, 31, 80, 78)), white(pline([(28, 53), (43, 53), (49, 43), (57, 62), (62, 53), (80, 53)], 4.2), clip=_heart)])
app2("kite-food", "orange", [
    front(circle(54, 54, 26)), white(line(44, 39, 44, 69, 4.2) + line(39, 39, 39, 46, 3.4) + line(49, 39, 49, 46, 3.4)
                                     + arc(44, 46, 5, 90, 270, 3.6) + line(64, 54, 64, 69, 4.2)
                                     + "M66 37C60 38 58 45 58.5 55H66.2Z")])
app2("kite-travel", "sky", [front(circle(54, 54, 26)), plane(2.7)])
_bsk = rpoly([(38, 42), (79, 42), (73.5, 64), (43, 64)], [2, 4, 6, 6])
app2("kite-shopping", "green", [
    behind(pline([(29, 32), (35.5, 32), (43, 64)], 5.4), (28, 29, 46, 67), tone="slate", pale=0.0, joined=True),
    front(_bsk, (36, 42, 79, 64)), front(circle(47.5, 74, 5) + circle(69, 74, 5), tone="slate"),
    white(line(51, 49, 52.5, 57, 3.6) + line(59, 49, 59, 57, 3.6) + line(67, 49, 65.5, 57, 3.6))])
_mort = rpoly([(54, 34), (82, 47), (54, 60), (26, 47)], [4, 3, 4, 3])
_mb = "M39 52V67C42.5 71.5 48 73.5 54 73.5S65.5 71.5 69 67V52Z"
app2("kite-education", "kite", [
    behind(_mb, (39, 50, 69, 74)), gap(_mort, _mb), front(_mort, (28, 34, 80, 60)),
    front(line(76.5, 49, 76.5, 67, 3.8) + circle(76.5, 69, 4), (72, 48, 81, 73), tone="amber", joined=True)])
_ky = ring(44, 45, 11.5, 8) + line(53.5, 54.5, 73, 74, 7.5) + line(64.5, 65.5, 70.5, 59.5, 6.5) + line(72.5, 73.5, 77, 69, 6.5)
app2("kite-passwords", "amber", [front(_ky, (28, 30, 80, 78), joined=True)])
app2("kite-virtual-machines", "violet", [
    behind(rrect(40, 28, 40, 34, 8), (40, 28, 80, 62)), gap(rrect(28, 40, 44, 37, 8), rrect(40, 28, 40, 34, 8)),
    front(rrect(28, 40, 44, 37, 8), (28, 40, 72, 77)), white(rpoly([(44.5, 49.5), (44.5, 67.5), (59.5, 58.5)], 2.6))])
app2("kite-downloads", "green", [
    front(line(54, 33, 54, 58, 7.5) + pline([(43, 48.5), (54, 59.5), (65, 48.5)], 7.5), (39, 29, 69, 64), joined=True),
    behind(rline([(32, 62), (32, 75.5), (76, 75.5), (76, 62)], 5, 7), (28, 58, 80, 79), tone="slate", pale=0.0, joined=True)])
app2("kite-equaliser", "pink", [
    front("".join(line(x, a, x, b, 6.4) for x, a, b in ((33, 46, 62), (43.5, 36, 72), (54, 31.5, 76.5), (64.5, 41, 67), (75, 48, 60))))])
app2("kite-tv", "slate", [
    behind(line(44, 78, 64, 78, 5) + rrect(51, 70, 6, 8, 0), tone="grey", pale=0.2, joined=True),
    front(rrect(27, 31, 54, 40, 8), (27, 31, 81, 71)), front(rrect(32, 36, 44, 30, 4), (32, 36, 76, 66), tone="coral", cast=False),
    white(rpoly([(49, 44), (49, 58), (61, 51)], 2))])
_vb, _vl = rrect(28, 36, 37, 36, 8), rpoly([(64, 50), (80, 40), (80, 68), (64, 58)], [2, 4, 4, 2])
app2("kite-meeting", "blue", [behind(_vl, (62, 38, 80, 70), pale=0.3), gap(_vb, _vl), front(_vb, (28, 36, 65, 72)),
                              white(circle(46.5, 49, 5) + "M37 64C37.5 58.5 41 56 46.5 56S55.5 58.5 56 64Z")])
app2("kite-calls", "green", signed(front(circle(54, 54, 26)), "call-start", 2.4))
app2("kite-find-device", "teal", [
    behind(circle(54, 54, 26), pale=0.6), white(circle(54, 54, 18.5), 0.6), behind(circle(54, 54, 18.5), (35, 35, 73, 73), pale=0.35, cast=False),
    front(circle(54, 54, 10.5), (43, 43, 65, 65), cast=False), white(circle(54, 54, 4))])
app2("kite-family", "coral", [
    behind(circle(38, 42, 8.5) + "M28 73V66C28 58.5 32 55 38 55S48 58.5 48 66V73Z", (28, 33, 48, 74), pale=0.3),
    behind(circle(70, 42, 8.5) + "M60 73V66C60 58.5 64 55 70 55S80 58.5 80 66V73Z", (60, 33, 80, 74), pale=0.3),
    white(circle(54, 56, 9) + "M41 82V75C41 68 46 64 54 64S67 68 67 75V82Z"),
    front(circle(54, 56, 6.6) + "M43.5 79V75.5C43.5 69.5 47.5 66.5 54 66.5S64.5 69.5 64.5 75.5V79Z", (43, 49, 65, 80), tone="amber")])
app2("kite-diagram", "orange", [
    behind(line(54, 45, 54, 57, 5) + rline([(38, 66), (38, 57), (70, 57), (70, 66)], 3, 5), joined=True, tone="grey"),
    front(rrect(41, 29, 26, 18, 5.5), (41, 29, 67, 47)), front(rrect(28, 62, 21, 17, 5.5) + rrect(59, 62, 21, 17, 5.5), (28, 62, 80, 79))])
app2("kite-measure", "amber", [
    front(rpoly(rotp([(25, 43), (83, 43), (83, 65), (25, 65)], -45, (54, 54)), 5), (30, 30, 78, 78)),
    white("".join(line(*rotp([(x, 43)], -45, (54, 54))[0], *rotp([(x, 43 + (9 if i % 2 else 6))], -45, (54, 54))[0], 3.4)
                  for i, x in enumerate((34, 42, 50, 58, 66, 74))))])
app2("kite-music-maker", "violet", [
    front(CARD, CARD_BOX), white("".join(rrect(x, 38, 9.6, 33, 2.4) for x in (35, 46.5, 58, 69.5 - 1.2))),
    front("".join(rrect(x, 38, 6.4, 18, 1.8) for x in (42.6, 54.1, 65.2)), tone="slate", cast=False)])
app2("kite-pdf", "red", [
    front("M39 28H60L77 45V72A8 8 0 0 1 69 80H39A8 8 0 0 1 31 72V36A8 8 0 0 1 39 28Z", (31, 28, 77, 80)),
    behind("M60 28L77 45H66A6 6 0 0 1 60 39Z", (60, 28, 77, 45), pale=0.6, cast=False),
    white(line(41, 54.5, 66, 54.5, 4.2) + line(41, 65, 58, 65, 4.2))])
app2("kite-journal", "coral", [
    front(rrect(32, 28, 44, 52, 8), (32, 28, 76, 80)), white(line(41, 28, 41, 80, 3)),
    front("M58 28H68V47L63 42.5L58 47Z", (58, 28, 68, 47), tone="amber", cast=False), white(line(49, 58, 67, 58, 4) + line(49, 67.5, 60, 67.5, 4))])
app2("kite-emoji", "amber", [front(circle(54, 54, 26)), shp(circle(45, 47.5, 3.8) + circle(63, 47.5, 3.8) + arc(54, 54, 13, 105, 255, 4.6), "#7A3B0C", cast=False)])
app2("kite-vault", "slate", [
    front(rrect(28, 29, 52, 47, 8), (28, 29, 80, 76)), behind(rrect(34, 75, 9, 5, 2) + rrect(65, 75, 9, 5, 2), pale=0.0),
    white(ring(54, 52.5, 12, 4.4) + "".join(line(*polar(54, 52.5, 4, a), *polar(54, 52.5, 11, a), 3.6) for a in (0, 120, 240)))])

# pages of Settings
app2("preferences-desktop-night-light", "orange", [front(_MOON, (31, 29, 78, 80)), front(circle(66, 43, 8.5), (57, 34, 75, 52), tone="amber")])
app2("preferences-system-hotspot", "sky", [
    behind(arc(54, 58, 23, -130, 130, 6), (30, 34, 78, 76), joined=True), front(arc(54, 58, 12, -130, 130, 6), (40, 44, 68, 70), joined=True),
    front(circle(54, 58, 5))])
app2("preferences-system-airplane-mode", "orange", [front(rrect(29, 29, 50, 50, 11)), plane(2.7)])
app2("preferences-system-storage", "grey", [
    front(circle(54, 54, 26), tone="grey"), front("M54 54V28A26 26 0 0 1 77 66.5Z", (54, 28, 80, 67), tone="blue", cast=False),
    front("M54 54L77 66.5A26 26 0 0 1 46 78.8Z", (46, 54, 77, 80), tone="amber", cast=False),
    white(line(54, 54, 54, 28, 3) + line(54, 54, 77, 66.5, 3) + line(54, 54, 46, 78.8, 3), clip=circle(54, 54, 26)), white(circle(54, 54, 9))])
app2("preferences-desktop-startup", "violet", [
    front("M54 27C64 33 68.5 43.5 68 55L63 66H45L40 55C39.5 43.5 44 33 54 27Z", (39, 27, 69, 66)), white(circle(54, 46.5, 5.4)),
    behind("M39.5 52L31 60.5V73L43.5 66.5Z M68.5 52L77 60.5V73L64.5 66.5Z", (31, 52, 77, 73)),
    front("M48 69H60L54 81Z", (48, 69, 60, 81), tone="amber")])
app2("preferences-desktop-default-applications", "kite", [
    front(rrect(29, 29, 22.5, 22.5, R_APP), (29, 29, 51, 51)), behind(rrect(56.5, 29, 22.5, 22.5, R_APP) + rrect(29, 56.5, 22.5, 22.5, R_APP)),
    front(circle(67.7, 67.7, 12.3), (55, 55, 80, 80), tone="green"), white(pline([(62, 68), (66.2, 72.2), (73.6, 64)], 3.8))])
app2("preferences-desktop-taskbar", "blue", [
    front(rrect(28, 31, 52, 46, 8), CARD_BOX), white(rrect(35, 61.5, 38, 9.5, 4)),
    front("".join(rrect(x, 63.7, 5, 5, 1.6) for x in (43, 51.5, 60)), cast=False)])
_clb, _clt = rrect(32, 32, 44, 48, 8), rrect(43, 27.5, 22, 11, 4.5)
app2("preferences-desktop-clipboard", "orange", [
    front(_clb, (32, 32, 76, 80)), white(line(41, 51, 67, 51, 4.2) + line(41, 61, 67, 61, 4.2) + line(41, 71, 56, 71, 4.2)),
    gap(_clt, _clb, 2), front(_clt, (43, 27, 65, 39), tone="slate")])
app2("preferences-desktop-fingerprint", "teal", signed(front(rrect(29, 29, 50, 50, 11)), "fingerprint", 2.5))
app2("preferences-desktop-face-sign-in", "violet", signed(front(rrect(29, 29, 50, 50, 11)), "auth-face", 2.4))
app2("preferences-desktop-developer", "slate", [
    front(CARD, CARD_BOX), shp(pline([(43, 45), (34.5, 54), (43, 63)], 4.8) + pline([(65, 45), (73.5, 54), (65, 63)], 4.8), "#8FD0F5", cast=False),
    contacts(line(57, 42, 51, 66, 4.4))])
app2("preferences-system-recovery", "coral", [
    front(_turning(40, 342, r=19.5, w=7.5), joined=True), front(gear(54, 54, 10.5, 7.6, 7, 3.4, top=0.42, root=0.68, r=1.2), (43, 43, 65, 65), tone="slate")])
app2("preferences-system-about", "blue", [front(rrect(29, 29, 50, 50, 11)), white(circle(54, 41.5, 3.8) + line(54, 52, 54, 66, 6))])
app2("preferences-desktop-text-to-speech", "green", [
    front(bubble(28, 31, 52, 38, 9, 41), (28, 31, 80, 77), joined=True),
    white("".join(line(x, 50 - h, x, 50 + h, 4.4) for x, h in ((39, 3), (46.5, 8), (54, 11.5), (61.5, 6), (69, 3))))])
app2("preferences-desktop-captions", "slate", [
    front(CARD, CARD_BOX), white(line(37, 58, 52, 58, 4.4) + line(61, 58, 71, 58, 4.4) + line(37, 67, 45, 67, 4.4) + line(54, 67, 71, 67, 4.4))])
app2("preferences-desktop-contrast", "slate", [front(circle(54, 54, 26)), white("M54 35A19 19 0 0 1 54 73Z"), white(ring(54, 54, 17.7, 2.8))])
app2("preferences-desktop-gaming", "green", signed(front(rrect(29, 29, 50, 50, 11)), "input-gaming", 2.5))
app2("preferences-desktop-touchscreen", "sky", [
    front(rrect(28, 31, 52, 38, 8), (28, 31, 80, 69)), white(ring(54, 48, 9, 3.4)),
    gap("M50.5 49.5A3.8 3.8 0 0 1 58.1 49.5V58L68 60.5Q72 61.6 71.4 65.6L69.6 75Q68.6 80 64 80H55.5Q52 80 50 77L42.5 66Q41.5 63 44.5 62T50.5 64Z", CARD, 2),
    front("M50.5 49.5A3.8 3.8 0 0 1 58.1 49.5V58L68 60.5Q72 61.6 71.4 65.6L69.6 75Q68.6 80 64 80H55.5Q52 80 50 77L42.5 66Q41.5 63 44.5 62T50.5 64Z",
          (42, 45, 72, 80), tone="amber")])
app2("preferences-desktop-pen", "orange", [
    front(_pencil, (50, 42, 79, 72), transform="translate(-9 -3) translate(54 54) scale(1.18) translate(-54 -54)"),
    behind(pline(bezier((30, 70), (38, 60), (44, 84), (54, 76)), 5), (28, 62, 58, 82), tone="slate", pale=0.0, joined=True)])
app2("preferences-desktop-multitasking", "kite", [
    front(rrect(28, 31, 24, 46, 6.5), (28, 31, 52, 77)), behind(rrect(56, 31, 24, 21, 6.5) + rrect(56, 56, 24, 21, 6.5), (56, 31, 80, 77))])
app2("preferences-system-date-time", "blue", [
    front(_cal, (28, 33, 80, 79)), behind("M28 46V41A8 8 0 0 1 36 33H72A8 8 0 0 1 80 41V46Z", (28, 33, 80, 46), cast=False),
    gap(circle(65, 66, 13), _cal), front(circle(65, 66, 13), (52, 53, 78, 79), tone="orange"),
    white(pline([(65, 59.5), (65, 66.5), (70, 69)], 3.6) + circle(39, 57, 3.2) + circle(39, 68, 3.2))])

# folders: more signs, and plain ones in colour
for _name, _sign in (
        ("folder-projects", "applications-engineering"), ("folder-code", "text-x-script"), ("folder-games", "input-gaming"),
        ("folder-camera", "camera-photo"), ("folder-screenshots", "applets-screenshooter"), ("folder-recent", "document-open-recent"),
        ("folder-favourites", "emblem-favorite"), ("folder-locked", "changes-prevent"), ("folder-mail", "mail-message-new"),
        ("folder-books", "accessories-dictionary"), ("folder-fonts", "format-text-bold"), ("folder-system", "applications-system"),
        ("folder-user", "avatar-default"), ("folder-phone", "phone"), ("folder-cloud", "weather-overcast"),
        ("folder-backup", "view-refresh"), ("folder-apps", "view-grid"), ("folder-printer", "printer"),
        ("folder-recordings", "microphone-sensitivity-high"), ("folder-calendar", "office-calendar"), ("folder-drive", "drive-harddisk"),
        ("folder-archive", "package-x-generic")):
    place(_name, shapes=FOLDER + [dict(glyph(_sign, 1.18, cy=SY, colour="#A8550F"), opacity=0.9, stroke="#A8550F", sw=0.35)])
place("folder-important", line(54, SY - 7, 54, SY + 1.5, 3.6) + circle(54, SY + 7, 2.3))
place("folder-travel", shapes=FOLDER + [plane(1.25, SY, fill="#A8550F", opacity=0.9)])
for _tone in ("blue", "sky", "teal", "green", "orange", "coral", "red", "pink", "violet", "slate", "grey"):
    place("folder-" + _tone, shapes=FOLDER, tone=_tone)
alias("scalable/places/folder-favourites", "folder-favorites")
alias("scalable/places/folder-phone", "folder-android")
alias("scalable/places/folder-grey", "folder-gray")
alias("scalable/places/folder-apps", "folder-applications")
alias("scalable/places/folder-locked", "folder-private")

# devices
device("computer-desktop", [
    behind(rrect(62, 29, 18, 49, 6), (62, 29, 80, 78), pale=0.15), light((71, 70)), white(line(67.5, 37.5, 74.5, 37.5, 3)),
    front(rrect(39, 64, 7, 10, 0) + line(34, 76, 51, 76, 5), (30, 64, 55, 79), joined=True),
    white(rrect(25.5, 32.5, 34.5, 35, 8)),
    front(rrect(27.5, 35, 30, 30, 6.5), (27, 35, 58, 65), tone="slate"), lit(rrect(31.5, 39, 22, 22, 3), (31, 39, 54, 61))])
device("tv", [
    behind(line(38, 77, 43, 69, 5) + line(70, 77, 65, 69, 5), (36, 67, 72, 80), pale=0.1),
    front(rrect(26.5, 31, 55, 39, 7), (26, 31, 82, 70), tone="slate"), lit(rrect(31, 35.5, 46, 30, 3.4), (31, 35, 77, 66))])
device("watch", [
    behind("M44 40L46 28H62L64 40V68L62 80H46L44 68Z", (44, 28, 64, 80), pale=0.1), gap(rrect(37, 37, 34, 34, 10), rrect(44, 28, 20, 52, 0)),
    front(rrect(37, 37, 34, 34, 10), (37, 37, 71, 71), tone="slate"), lit(rrect(41, 41, 26, 26, 6.5), (41, 41, 67, 67)),
    white(pline([(54, 47), (54, 54.5), (59.5, 57.5)], 3.4))])
device("audio-earbuds", [
    front(circle(41, 44, 11) + line(43.5, 48, 43.5, 70, 8) + circle(67, 44, 11) + line(64.5, 48, 64.5, 70, 8), (30, 33, 78, 75), joined=True),
    lit(circle(38.5, 44, 4) + circle(69.5, 44, 4), (34, 40, 74, 48)), light((43.5, 69.5), (64.5, 69.5), r=2)])
device("audio-speaker-bluetooth", [
    front(rrect(28, 38, 52, 32, 14), (28, 38, 80, 70), tone="slate"), white("".join(circle(x, y, 1.9) for x in (40, 47, 54, 61, 68) for y in (48, 54, 60)), 0.85),
    behind(line(38, 76, 70, 76, 4), pale=0.2)])
device("video-webcam", [
    behind(rrect(50.5, 64, 7, 9, 0) + line(40, 76, 68, 76, 6), (37, 62, 71, 79), pale=0.15, joined=True),
    front(circle(54, 48, 20), (34, 28, 74, 68), tone="slate"), white(circle(54, 48, 12)), lit(circle(54, 48, 8.4), (45, 39, 63, 57)),
    white(circle(51, 45, 2.4)), light((54, 32.2), r=2)])
device("usb-hub", [
    front(rrect(28, 42, 52, 26, 8), (28, 42, 80, 68), tone="slate"), white("".join(rrect(x, 51, 10, 6, 2) for x in (34.5, 48, 61.5)), 0.95),
    light((72.8 + 2, 63), r=1.8), behind(line(54, 29, 54, 38, 6), (51, 27, 57, 42), pale=0.1)])
_pins = "".join(line(*a, *b, 5) for v in (44, 54, 64) for a, b in (((v, 30.5), (v, 77.5)), ((30.5, v), (77.5, v))))
device("cpu", [behind(_pins, joined=True, pale=0.15), front(rrect(35.5, 35.5, 37, 37, 7), (35, 35, 73, 73), tone="slate"),
               contacts(rrect(45.5, 45.5, 17, 17, 4))])
device("video-card", [
    behind(rrect(26.5, 33, 6, 45, 2.5), (26, 33, 33, 78), pale=0.1), contacts(rrect(42, 68, 24, 7, 1.5)),
    front(rrect(30.5, 37, 49.5, 31.5, 7), (30, 37, 80, 69), tone="slate"), white(ring(44, 52.7, 7.8, 3.6) + ring(65, 52.7, 7.8, 3.6)),
    lit(circle(44, 52.7, 3) + circle(65, 52.7, 3), (41, 49, 68, 56))])
device("memory", [
    front(rrect(27, 38, 54, 28, 5.5), (27, 38, 81, 66), tone="green"), contacts("".join(rrect(x, 59.5, 5, 6.5, 0) for x in (33, 42, 61, 70))),
    front("".join(rrect(x, 43.5, 10, 11, 2) for x in (33.5, 49, 64.5)), tone="slate", cast=False)])
device("projector", [
    behind(rpoly([(54, 52), (30, 28), (78, 28)], [2, 4, 4]), (30, 28, 78, 52), tone="sky", pale=0.5), gap(rrect(28, 47, 52, 25, 8), rrect(28, 28, 52, 26, 0)),
    front(rrect(28, 47, 52, 25, 8), (28, 47, 80, 72), tone="slate"), white(circle(54, 59.5, 8.6)), lit(circle(54, 59.5, 5.4), (48, 54, 60, 65)),
    light((71, 59.5), r=2.4), front(rrect(35, 72, 8, 5, 2) + rrect(65, 72, 8, 5, 2), tone="slate")])
device("drive-network", [
    behind(line(54, 62, 54, 76, 5) + line(32, 76, 76, 76, 5), (28, 60, 80, 80), tone="sky", pale=0.1, joined=True), front(circle(54, 76, 5), tone="sky"),
    front(rrect(28, 35, 52, 27, 8), (28, 35, 80, 62)), white(line(37.5, 48.5, 55, 48.5, 4)), light((70, 48.5), r=3.2)])
device("drive-harddisk-external", [
    front(rrect(33, 28, 34, 44, 8), (33, 28, 67, 72), tone="slate"), white(line(42, 38, 58, 38, 3.6), 0.9), light((50, 62), r=3),
    behind(rline([(60, 72), (60, 78), (76, 78), (76, 56)], 5, 4.6), (58, 54, 79, 80), pale=0.1, joined=True)])
device("network-nas", [
    front(rrect(31, 28, 46, 52, 8), (31, 28, 77, 80), tone="slate"), white(rrect(38, 36, 14, 29, 3) + rrect(56, 36, 14, 29, 3), 0.95),
    lit(line(45, 57.5, 45, 59.5, 4) + line(63, 57.5, 63, 59.5, 4), (43, 55, 65, 62)), light((45, 72.5), (54, 72.5), (63, 72.5), r=2.2)])
device("sim-card", [
    front("M42 28H58L72 42V72A8 8 0 0 1 64 80H42A8 8 0 0 1 34 72V36A8 8 0 0 1 42 28Z", (34, 28, 72, 80), tone="slate"),
    contacts(rrect(42, 50, 22, 20, 4)), front(line(53, 50, 53, 70, 2.6) + line(42, 60, 64, 60, 2.6), tone="slate", cast=False)])
device("security-key", [
    behind(rrect(45, 28, 18, 16, 3), (45, 28, 63, 44)), contacts(rrect(49, 32, 3.4, 8, 1) + rrect(55.6, 32, 3.4, 8, 1)),
    gap(rrect(39, 40, 30, 40, 9), rrect(45, 28, 18, 16, 3)), front(rrect(39, 40, 30, 40, 9), (39, 40, 69, 80), tone="slate"),
    white(ring(54, 55, 6.4, 3.2)), white(ring(54, 71.5, 2.8, 2))])
device("ac-adapter", [
    behind(line(46, 30, 46, 42, 5) + line(62, 30, 62, 42, 5), (43, 28, 65, 44), pale=0.1),
    front("M36 41H72V52C72 61 65 67 57.5 67.8V76A3.5 3.5 0 0 1 50.5 76V67.8C43 67 36 61 36 52Z", (36, 41, 72, 80), tone="slate"),
    contacts(rpoly([(56.5, 44), (48, 54.5), (53.5, 54.5), (51.5, 63), (60.5, 52), (55, 52)], 1))])
device("input-pen", [front(_pencil, (50, 42, 79, 72), tone="slate", transform="translate(-11 -3) translate(54 54) scale(1.25) translate(-54 -54)")])
device("input-remote", [
    front(rrect(41, 27, 26, 54, 9), (41, 27, 67, 81), tone="slate"), white(ring(54, 43.5, 6.8, 3.4)),
    white("".join(circle(x, y, 2.4) for x in (49, 59) for y in (58, 66))), shp(circle(54, 74, 2.4), "#F0655A", cast=False)])
device("ebook-reader", [
    front(rrect(35, 27, 38, 54, 7.5), (35, 27, 73, 81), tone="slate"), white(rrect(39.5, 32, 29, 39, 3), 0.95),
    front(line(44.5, 40, 63.5, 40, 3) + line(44.5, 48, 63.5, 48, 3) + line(44.5, 56, 63.5, 56, 3) + line(44.5, 64, 56, 64, 3), cast=False),
    white(line(51, 76, 57, 76, 2.6))])
device("uninterruptible-power-supply", [
    front(rrect(36, 27, 36, 53, 8), (36, 27, 72, 80), tone="slate"), white(rrect(42.5, 34, 23, 12, 3), 0.95), light((48, 40), (54, 40), r=2),
    contacts(rpoly([(57, 50), (46.5, 63), (53, 63), (51, 74), (61.5, 60), (55, 60)], 1.2))])
alias("scalable/devices/tv", "video-television")
alias("scalable/devices/cpu", "processor")
alias("scalable/devices/ac-adapter", "power-adapter")
alias("scalable/devices/uninterruptible-power-supply", "ups")
alias("scalable/devices/drive-harddisk-external", "drive-external")

# the battery, by its charge
for _name, _tone, _w in (("battery-full", "green", 37), ("battery-good", "green", 26), ("battery-low", "amber", 14),
                         ("battery-caution", "red", 8), ("battery-empty", "red", 0)):
    _lvl = [front(rrect(33, 42.5, _w, 23, min(4.5, _w / 2)), (33, 42, 70, 66), tone=_tone, cast=False)] if _w else []
    _case = [behind(rrect(70, 46.5, 10.5, 15, 4), (70, 46, 81, 62)), gap(rrect(27.5, 37, 48, 34, 9), rrect(70, 46.5, 10.5, 15, 4), 1.4),
             front(rrect(27.5, 37, 48, 34, 9), (27, 37, 76, 71), tone="slate"), white(rrect(33, 42.5, 37, 23, 4.5), 0.16)]
    coloured("scalable/status", _name, toned(_case + _lvl, "grey"))
    coloured("scalable/status", _name + "-charging", toned(_case + _lvl + [
        white(rpoly([(54, 41), (43, 56), (50, 56), (48.5, 67), (60, 52), (52.5, 52)], 1.4))], "grey"))
weather("windy", front(rline([(30, 46), (60, 46)], 1, 6) + arc(60, 38.5, 7.5, -90, 180, 6), (28, 28, 72, 50), joined=True),
        behind(line(34, 58, 70, 58, 6) + arc(70, 65, 7, 0, 250, 6), (32, 54, 80, 76), pale=0.3, joined=True),
        behind(line(40, 70, 54, 70, 6), (37, 66, 58, 74)))
weather("tornado", front(line(33, 33, 75, 33, 6.4) + line(39, 44, 71, 44, 6.4), (30, 29, 78, 48), tone="slate"),
        front(line(46, 55, 69, 55, 6.4) + line(51, 66, 63, 66, 6.4) + line(54, 76.5, 56, 76.5, 6), (43, 51, 72, 80), tone="grey"))
weather("hail", front(_lo, (32, 29, 80, 61), tone="slate", joined=True),
        behind("".join(circle(x, y, 4.2) for x, y in ((42, 68), (55, 75), (68, 68))), (38, 64, 72, 80), tone="sky", pale=0.3))

# file types: what Windows and today's apps tell apart
mime("text-markdown", "#3C5FA8", pline([(17.5, 45), (17.5, 31), (24, 39), (30.5, 31), (30.5, 45)], 3) + line(40.5, 31, 40.5, 44, 3)
     + pline([(35.8, 39.8), (40.5, 44.6), (45.2, 39.8)], 3))
mime("text-csv", GREEN, "".join(line(x, y, x + 6.4, y, MW) for y in (29, 37.5, 46) for x in (19.5, 29, 38.5)))
mime("text-css", "#2F7FD6", line(26.5, 27, 23.5, 49, MW) + line(39, 27, 36, 49, MW) + line(20, 34, 43.5, 34, MW) + line(19, 42, 42.5, 42, MW))
_code = pline([(26, 30), (19, 38), (26, 46)], 3) + pline([(38, 30), (45, 38), (38, 46)], 3)
for _name, _c in (("text-x-python", "#3670A8"), ("text-x-csrc", "#4F5BD5"), ("text-x-java", "#D9762E"), ("text-x-rust", "#A8582F"),
                  ("text-x-go", "#1C9CC4"), ("text-javascript", "#C79A12"), ("application-x-php", "#6B5BD6"), ("text-x-sql", "#1E9C8B")):
    mime(_name, _c, _code)
mime("text-x-log", "#5D7394", line(19, 27, 38, 27, MW) + line(19, 34, 31, 34, MW) + line(19, 41, 26, 41, MW) + ring(37.5, 44, 8, MW)
     + pline([(37.5, 40), (37.5, 44.3), (40.5, 46)], 2.2))
mime("text-x-config", TEAL, "".join(line(20, y, 44, y, MW) for y in (29.5, 38, 46.5)) + circle(37.5, 29.5, 3.6) + circle(26.5, 38, 3.6)
     + circle(35, 46.5, 3.6))
mime("application-vnd.sqlite3", TEAL, ellipse(32, 29.5, 11, 4.2) + "M21 33.5C23 36.4 27 37.5 32 37.5S41 36.4 43 33.5V39C43 41.3 38 43 32 43S21 41.3 21 39Z"
     + "M21 43.2C23 46 27 47 32 47S41 46 43 43.2V48C43 50.4 38 52 32 52S21 50.4 21 48Z")
mime("application-epub+zip", ORANGE, "M30.7 31C27 28.2 23 27.6 18.5 28V47C23 46.6 27 47.2 30.7 50Z" + "M33.3 31C37 28.2 41 27.6 45.5 28V47C41 46.6 37 47.2 33.3 50Z")
mime("application-x-x509-ca-cert", "#B8811F", ring(32, 34, 8, 3) + circle(32, 34, 2.8)
     + rpoly([(26.5, 42.5), (32, 44.5), (37.5, 42.5), (38.5, 54), (32, 50), (25.5, 54)], 0.8))
mime("application-pgp-keys", "#B8811F", ring(25.5, 38, 5.6, 3.2) + line(31, 38, 45, 38, 3.2) + line(44, 38, 44, 43.5, 3.2) + line(37.5, 38, 37.5, 42.5, 3.2))
mime("application-pgp-encrypted", "#5B6478", rrect(21, 36, 22, 16, 3.2) + arc(32, 34, 6.6, -90, 90, 3) + line(25.4, 34, 25.4, 37, 3) + line(38.6, 34, 38.6, 37, 3))
mime("application-x-bittorrent", GREEN, line(32, 25, 32, 41, 3.4) + pline([(24.5, 34.5), (32, 42), (39.5, 34.5)], 3.4) + line(21.5, 50, 42.5, 50, 3.4))
mime("application-x-subrip", SLATE, box(17.5, 27.5, 29, 21.5, 4, MW) + line(23, 37.5, 31, 37.5, MW) + line(36, 37.5, 41, 37.5, MW)
     + line(23, 43, 27, 43, MW) + line(32, 43, 41, 43, MW))
mime("image-svg+xml", "#D9762E", rrect(17.5, 43, 6.5, 6.5, 1.4) + rrect(40, 43, 6.5, 6.5, 1.4) + rrect(28.7, 24.5, 6.5, 6.5, 1.4)
     + arc(32, 46, 17.5 - 5.5, -90, -22, MW) + arc(32, 46, 12, 22, 90, MW))
mime("image-x-raw", "#3B4252", "M24.5 31.5L27 28H37L39.5 31.5H43A3.5 3.5 0 0 1 46.5 35V46A3.5 3.5 0 0 1 43 49.5H21A3.5 3.5 0 0 1 17.5 46V35A3.5 3.5 0 0 1 21 31.5Z"
     + circle(32, 40, 5.8, hole=True) + circle(32, 40, 3))
mime("image-x-psd", "#2F6FD6", rpoly([(32, 25), (46, 32), (32, 39), (18, 32)], 1.4) + pline([(19, 38.5), (32, 45), (45, 38.5)], 3) + pline([(19, 45), (32, 51.5), (45, 45)], 3))
mime("model-x-generic", TEAL, _box)
mime("audio-x-mpegurl", VIOLET, line(19, 28, 38, 28, MW) + line(19, 35.5, 33, 35.5, MW) + line(19, 43, 28, 43, MW) + ellipse(35.5, 47.5, 4.2, 3.4, -18)
     + line(38.6, 47, 38.6, 35.5, 2.4) + line(38.6, 35.5, 44.5, 38, 2.8))
mime("audio-midi", VIOLET, rrect(18, 29, 28, 19, 2.6) + "".join(rrect(x, 29, 3.2, 11, 0.6, hole=True) for x in (23.2, 30.4, 37.6)))
mime("application-vnd.android.package-archive", "#2E9E63", "M20 46A12 12 0 0 1 44 46Z" + circle(27, 41, 1.6, hole=True) + circle(37, 41, 1.6, hole=True)
     + line(25.2, 36, 22.2, 31, 2.2) + line(38.8, 36, 41.8, 31, 2.2))
mime("application-x-ms-dos-executable", BLUE, box(17.5, 27, 29, 22, 3.5, MW) + rrect(17.5, 27, 29, 6.5, 2.4)
     + rpoly([(28.8, 36), (28.8, 46), (37, 41)], 0.8))
mime("application-x-appimage", "#4F5BD5", line(32, 24.5, 32, 38, 3.4) + pline([(25.5, 32.5), (32, 39), (38.5, 32.5)], 3.4)
     + rline([(19.5, 38), (19.5, 49.5), (44.5, 49.5), (44.5, 38)], 2, 3.2))
mime("application-x-sharedlib", GREY, gear(27, 33.5, 8.6, 6.4, 7, 2.6, top=0.36, root=0.64, r=0.6) + gear(38.5, 44, 7, 5, 7, 2.2, top=0.36, root=0.64, r=0.6))
mime("message-rfc822", BLUE, box(17.5, 28.5, 29, 20.5, 3.4, MW) + pline([(19.5, 31), (32, 40.5), (44.5, 31)], MW))
mime("text-calendar", RED, box(19, 24, 26, 25, 3, 2.2) + line(19.5, 31.5, 44.5, 31.5, 2.2) + line(25, 21, 25, 26, 2.2) + line(39, 21, 39, 26, 2.2)
     + pline([(26.5, 40), (30.5, 44), (38, 36.5)], 2.8))
mime("application-x-mswinurl", BLUE, ring(32, 38, 12, MW) + line(20, 38, 44, 38, 2.2) + arc(23.5, 38, 14.6, 35, 145, 2.2) + arc(40.5, 38, 14.6, 215, 325, 2.2))
mime("application-x-virtual-disk", "#5D7394", rrect(18, 32, 28, 14, 3.2) + circle(40.5, 39, 2, hole=True) + line(22.5, 50.5, 41.5, 50.5, MW))
mime("x-office-drawing", "#D9A02E", ring(26, 33, 6.2, 3) + box(30, 37, 14, 12, 2.4, 3))
mime("x-office-diagram", ORANGE, rrect(26, 24.5, 12, 8, 2) + rrect(18, 43, 11, 8, 2) + rrect(35, 43, 11, 8, 2) + line(32, 32, 32, 38, 2.2)
     + rline([(23.5, 43.5), (23.5, 38), (40.5, 38), (40.5, 43.5)], 1.4, 2.2))
mime("x-office-formula", "#1E9C8B", pline([(42, 28.5), (42, 26), (22.5, 26), (33, 38), (22.5, 50), (42, 50), (42, 47.5)], 3))
mime("x-office-notebook", VIOLET, box(21, 25, 23, 26, 3.4, MW) + "".join(line(18.5, y, 23.5, y, 2.2) for y in (31, 38, 45)) + line(29, 33, 38, 33, MW) + line(29, 40, 35, 40, MW))
alias("scalable/mimetypes/text-x-python", "text-x-python3", "application-x-python-code")
alias("scalable/mimetypes/text-x-csrc", "text-x-c++src", "text-x-chdr", "text-x-c++hdr", "text-x-csharp")
alias("scalable/mimetypes/text-x-java", "text-x-kotlin")
alias("scalable/mimetypes/text-javascript", "application-javascript", "text-x-typescript", "application-typescript")
alias("scalable/mimetypes/application-x-php", "application-x-ruby", "text-x-lua")
alias("scalable/mimetypes/text-x-sql", "application-sql")
alias("scalable/mimetypes/text-x-config", "application-yaml", "application-x-yaml", "application-toml", "text-x-ini")
alias("scalable/mimetypes/application-vnd.sqlite3", "application-x-sqlite3", "application-vnd.oasis.opendocument.database",
      "application-vnd.ms-access")
alias("scalable/mimetypes/application-epub+zip", "application-x-mobipocket-ebook", "application-x-fictionbook+xml")
alias("scalable/mimetypes/application-x-x509-ca-cert", "application-pkix-cert", "application-x-pkcs12")
alias("scalable/mimetypes/application-pgp-keys", "application-x-pem-key")
alias("scalable/mimetypes/application-pgp-encrypted", "application-x-kdbx")
alias("scalable/mimetypes/application-x-subrip", "text-vtt", "text-x-ssa")
alias("scalable/mimetypes/image-x-raw", "image-x-adobe-dng", "image-x-dcraw")
alias("scalable/mimetypes/image-x-psd", "image-vnd.adobe.photoshop", "image-x-xcf")
alias("scalable/mimetypes/image-svg+xml", "application-postscript", "application-illustrator")
alias("scalable/mimetypes/model-x-generic", "model-stl", "model-obj", "model-gltf+json", "model-gltf-binary", "model-3mf")
alias("scalable/mimetypes/audio-x-mpegurl", "audio-x-scpls", "application-vnd.apple.mpegurl")
alias("scalable/mimetypes/application-x-ms-dos-executable", "application-vnd.microsoft.portable-executable", "application-x-msi",
      "application-x-msdownload")
alias("scalable/mimetypes/application-x-appimage", "application-vnd.appimage", "application-vnd.flatpak", "application-x-rpm")
alias("scalable/mimetypes/application-x-virtual-disk", "application-x-qemu-disk", "application-x-virtualbox-vdi")
alias("scalable/mimetypes/x-office-address-book", "text-vcard", "text-x-vcard")
alias("scalable/mimetypes/x-office-drawing", "application-vnd.oasis.opendocument.graphics", "application-vnd.ms-visio.drawing.main+xml")
alias("scalable/mimetypes/x-office-formula", "application-vnd.oasis.opendocument.formula")
alias("scalable/mimetypes/image-x-generic", "image-avif", "image-jxl", "image-x-icon", "image-vnd.microsoft.icon")
alias("scalable/mimetypes/audio-x-generic", "audio-x-opus+ogg", "audio-webm", "audio-x-ms-wma", "audio-x-m4b")
alias("scalable/mimetypes/video-x-generic", "video-mpeg", "video-x-ms-wmv", "video-x-flv", "video-ogg", "video-3gpp")

# the common names other apps and desktops use for the same things
alias("scalable/apps/kite-passwords", "password-manager")
alias("scalable/apps/kite-calls", "internet-telephony")
alias("scalable/apps/kite-meeting", "video-conference")
alias("scalable/apps/kite-books", "ebook-viewer")
alias("scalable/apps/kite-colour-picker", "color-picker")
alias("scalable/apps/kite-pdf", "pdf-viewer", "document-viewer")
alias("scalable/apps/kite-virtual-machines", "virtual-machine-manager")
alias("scalable/apps/preferences-system-about", "system-info")


# ── Other makers' apps (owner, 2026-12-15: "also generate the icon for 3rd party
# apps") ─────────────────────────────────────────────────────────────────────
# The apps people install most (Flathub's popular list, the Stack Overflow survey,
# App Centre's own picks), so that the taskbar and Start look like one set. Each is
# KiteOS's own drawing: the thing the app is known by, in its usual colours, with
# the recipe above; never a copy of the maker's logo file. The names are the ones
# their .deb, Flathub and vendor packages ask for. An app not listed here keeps its
# own icon. Web apps installed from Brave or Chrome are at the end.
BRANDS = set()


def brand(names_, tone, shapes):
    """One app: names_ is "name other-name ...", tone its two colours."""
    first, *others = names_.split()
    BRANDS.add(first)
    coloured("scalable/apps", first, toned(shapes, tone))
    if others:
        alias("scalable/apps/" + first, *others)


def also(target, names_):
    """Names of other makers' apps that get one of KiteOS's own drawings."""
    alias("scalable/apps/" + target, *names_.split())


DISC, SQUARE = circle(54, 54, 26), rrect(29, 29, 50, 50, 11)


def on_disc(*details):
    return [front(DISC), *details]


def on_square(*details):
    return [front(SQUARE, (29, 29, 79, 79)), *details]


STROKES = {                                # letters as strokes in a box 1 wide, 1 high
    "A": [[(0, 1), (.5, 0), (1, 1)], [(.2, .66), (.8, .66)]], "C": [[(1, .12), (.7, 0), (.3, 0), (0, .3), (0, .7), (.3, 1), (.7, 1), (1, .88)]],
    "D": [[(0, 0), (.55, 0), (1, .35), (1, .65), (.55, 1), (0, 1), (0, 0)]], "E": [[(1, 0), (0, 0), (0, 1), (1, 1)], [(0, .5), (.8, .5)]],
    "F": [[(1, 0), (0, 0), (0, 1)], [(0, .5), (.8, .5)]], "G": [[(1, .12), (.7, 0), (.3, 0), (0, .3), (0, .7), (.3, 1), (1, 1), (1, .55), (.6, .55)]],
    "H": [[(0, 0), (0, 1)], [(1, 0), (1, 1)], [(0, .5), (1, .5)]], "I": [[(.5, 0), (.5, 1)]], "J": [[(1, 0), (1, .75), (.7, 1), (.3, 1), (0, .75)]],
    "K": [[(0, 0), (0, 1)], [(1, 0), (0, .55)], [(.3, .4), (1, 1)]], "M": [[(0, 1), (0, 0), (.5, .6), (1, 0), (1, 1)]], "N": [[(0, 1), (0, 0), (1, 1), (1, 0)]],
    "P": [[(0, 1), (0, 0), (.7, 0), (1, .25), (.7, .52), (0, .52)]], "R": [[(0, 1), (0, 0), (.7, 0), (1, .25), (.7, .52), (0, .52)], [(.45, .52), (1, 1)]],
    "S": [[(1, .1), (.7, 0), (.25, 0), (0, .25), (.2, .46), (.8, .54), (1, .75), (.75, 1), (.3, 1), (0, .9)]], "T": [[(0, 0), (1, 0)], [(.5, 0), (.5, 1)]],
    "V": [[(0, 0), (.5, 1), (1, 0)]], "W": [[(0, 0), (.25, 1), (.5, .3), (.75, 1), (1, 0)]], "X": [[(0, 0), (1, 1)], [(1, 0), (0, 1)]],
    "Y": [[(0, 0), (.5, .5), (1, 0)], [(.5, .5), (.5, 1)]], "Z": [[(0, 0), (1, 0), (0, 1), (1, 1)]]}


def letters(text, cx=54.0, cy=54.0, w=20.0, h=24.0, sw=5.4, space=6.0):
    """Letters as round strokes, the middle of the word on (cx, cy)."""
    x0 = cx - (len(text) * w + (len(text) - 1) * space) / 2
    return "".join(pline([(x0 + i * (w + space) + px * w, cy - h / 2 + py * h) for px, py in s], sw)
                   for i, c in enumerate(text) for s in STROKES[c])


def sector(cx, cy, r, a0, a1):
    p, q = polar(cx, cy, r, a0), polar(cx, cy, r, a1)
    return f"M{pt(cx, cy)}L{pt(*p)}A{f(r)} {f(r)} 0 {1 if a1 - a0 > 180 else 0} 1 {pt(*q)}Z"


def rhomb(cx, cy, w, h, r=2.0):
    return rpoly([(cx, cy - h / 2), (cx + w / 2, cy), (cx, cy + h / 2), (cx - w / 2, cy)], r)


def plain(d, colour, opacity=1.0, **kw):
    """A detail in a brand's own flat colour."""
    return shp(d, ("final", 0, 0, 1, 0, colour, colour), opacity, cast=False, **kw)


HANDSET = arc(64, 44, 19, 190, 260, 7) + line(58.5, 61.5, 64.5, 63.5, 8.6) + line(44.5, 43.5, 46, 50, 8.6)
_round_bubble = circle(54.5, 53, 25.5) + rpoly([(29.5, 79.5), (33, 62), (46, 75)], [2, 2, 2])
_paper_plane = rpoly([(37.5, 53.5), (70, 40), (64.5, 69), (54.5, 61.5), (49.5, 66.5), (48, 57.5)], [2, 2, 2, 1, 1.5, 1])

# browsers
brand("brave-browser brave com.brave.Browser brave-browser-beta brave-browser-nightly brave-origin", ("#FF7A3D", "#E0341F"), [
    front(rpoly([(43, 28), (65, 28), (70, 34), (76, 33.5), (79, 42), (74, 62), (54, 80.5), (34, 62), (29, 42), (32, 33.5), (38, 34)],
                [2, 2, 2, 2, 3, 6, 5, 6, 3, 2, 2]), (29, 28, 79, 80)),
    white(rpoly([(41, 40), (54, 43), (67, 40), (70, 46), (63, 56), (64, 61), (54, 69), (44, 61), (45, 56), (38, 46)], [2, 1, 2, 2, 2, 2, 3, 2, 2, 2])),
    front(rpoly([(45, 49), (51, 50.5), (50, 53.5)], 0.8) + rpoly([(63, 49), (57, 50.5), (58, 53.5)], 0.8) + rpoly([(51, 59.5), (57, 59.5), (54, 63)], 1), cast=False)])
brand("firefox firefox-esr org.mozilla.firefox firefox-developer-edition firefox-nightly", ("#FFC53D", "#E4306E"), [
    front(circle(55, 55, 18), (37, 37, 73, 73), tone=("#8A63F0", "#3C2FB0")),
    front(arc(54, 55, 19.5, 28, 318, 12, cap=False) + rpoly([(34, 29), (47.5, 38.5), (31, 50)], [3, 2, 2])
          + "M60 33C68 34 76.5 41 78.5 50L69 49C67.5 44 64 41.5 60 41Z", (28, 28, 80, 80), joined=True)])
for _names, _r, _y, _g, _b in (
        ("google-chrome com.google.Chrome google-chrome-beta google-chrome-unstable", ("#F0655A", "#D23B35"), ("#FFD34D", "#F5B31E"), ("#3FB869", "#1E8E4A"), "blue"),
        ("chromium chromium-browser org.chromium.Chromium io.github.ungoogled_software.ungoogled_chromium",
         ("#5FA0EC", "#3F7FDC"), ("#9CC6F7", "#78ABEF"), ("#3F7FDC", "#2557B8"), "kite")):
    brand(_names, _b, [
        front(sector(54, 54, 26, 300, 420), (30, 28, 78, 54), tone=_r), front(sector(54, 54, 26, 60, 180), (54, 40, 80, 80), tone=_y),
        front(sector(54, 54, 26, 180, 300), (28, 40, 54, 80), tone=_g), white(circle(54, 54, 13.6)), front(circle(54, 54, 10.2), (44, 44, 64, 64), cast=False)])
brand("microsoft-edge com.microsoft.Edge microsoft-edge-beta microsoft-edge-dev", ("#43D9A0", "#1561C9"), on_disc(
    white("M36 65C33 50 42 41 54 41C64 41 71 47 71 54C71 59 67 62 62 62C58 62 56.5 60 57.5 57.5C58.5 55 57 51.5 52.5 51.5C46 51.5 43.5 58 46 65C48 70.5 53 74.5 60 75C48 78.5 38.5 74 36 65Z")))
brand("opera com.opera.Opera opera-stable", ("#FA5560", "#C4122F"), [front(ellipse(54, 54, 25, 26) + "M54 37C48 37 44.5 44 44.5 54S48 71 54 71S63.5 64 63.5 54S60 37 54 37Z", (29, 28, 79, 80))])
brand("opera-gx com.opera.opera-gx", ("#FF4D7D", "#8E1452"), [front(ellipse(54, 54, 25, 26) + "M54 37C48 37 44.5 44 44.5 54S48 71 54 71S63.5 64 63.5 54S60 37 54 37Z", (29, 28, 79, 80))])
brand("vivaldi com.vivaldi.Vivaldi vivaldi-stable", ("#F8615D", "#CE2A36"), on_square(white(pline([(42, 45), (53, 66), (62, 48.5)], 6.4) + circle(64.5, 42.5, 5.2))))
brand("torbrowser org.torproject.torbrowser-launcher torbrowser-launcher tor-browser", ("#A35BE6", "#5A2FA6"), on_disc(
    white(ring(54, 54, 19.5, 3.6) + ring(54, 54, 12, 3.6) + circle(54, 54, 5.2), clip=rrect(54, 20, 40, 70))))
brand("zen-browser app.zen_browser.zen", ("#F58A5B", "#CF4A3C"), on_disc(white(ring(54, 54, 17.5, 4) + ring(54, 54, 8.6, 4))))
brand("librewolf io.gitlab.librewolf-community", ("#45B4F2", "#1B62C4"), on_disc(
    white(rpoly([(38, 66), (41, 42), (48, 48), (60, 48), (67, 42), (70, 66), (54, 73)], [2, 2, 1, 1, 2, 3, 3])),
    front(circle(47.5, 56, 2.6) + circle(60.5, 56, 2.6) + rpoly([(51, 63.5), (57, 63.5), (54, 67)], 1), cast=False)))
brand("yandex-browser ru.yandex.Browser", ("#FF6A4D", "#D9251D"), on_disc(white(letters("Y", w=19, h=26, sw=6))))
brand("mullvad-browser net.mullvad.MullvadBrowser", ("#5A78C9", "#24386F"), on_disc(white(circle(54, 54, 11)), contacts(circle(54, 54, 6))))

# chat and meetings
brand("discord com.discordapp.Discord discord-canary dev.vencord.Vesktop vesktop", ("#7B8AF8", "#4450D6"), [
    front("M41 34C45 32.6 49 32 54 32S63 32.6 67 34C74 42 79 54 80 68C75 72.5 70 75 65 76L62 70.5C57 71.6 51 71.6 46 70.5L43 76C38 75 33 72.5 28 68C29 54 34 42 41 34Z",
          (28, 32, 80, 76)), white(ellipse(45, 56, 4.8, 5.8) + ellipse(63, 56, 4.8, 5.8))])
brand("telegram org.telegram.desktop telegram-desktop", ("#4CC3F5", "#1E86D4"), on_disc(white(_paper_plane), front(
    line(48.5, 57.5, 62, 47.5, 1.8), cast=False)))
brand("whatsapp com.ktechpit.whatsie com.rtosta.zapzap whatsapp-desktop com.github.eneshecan.WhatsAppForLinux io.github.tobagin.karere", ("#5BDB7B", "#17A05A"), [
    front(_round_bubble, (29, 28, 80, 80), joined=True), white(HANDSET)])
_wab_b = (line(48, 41.5, 48, 64.5, 5.4) + line(48, 41.5, 56.5, 41.5, 5.4) + arc(56.5, 47, 5.5, 0, 180, 5.4)   # the B: a stem and two round bowls
          + line(48, 52.5, 57, 52.5, 5.4) + arc(57, 58.5, 6, 0, 180, 5.4) + line(48, 64.5, 57, 64.5, 5.4))
brand("whatsapp-business", ("#5BDB7B", "#17A05A"), [front(_round_bubble, (29, 28, 80, 80), joined=True), white(_wab_b)])
brand("viber com.viber.Viber", ("#9C83F2", "#5F44C4"), [front(_round_bubble, (29, 28, 80, 80), joined=True), white(HANDSET), white(arc(54.5, 50, 12, 10, 80, 3.6))])
brand("signal-desktop org.signal.Signal signal", ("#6C9CFF", "#2C52D6"), [
    behind("".join(arc(54, 53.5, 24, a, a + 24, 3.8) for a in range(0, 360, 40)), (28, 28, 80, 80), pale=0.1),
    front(circle(54, 53.5, 18.5) + rpoly([(36, 73), (38, 59), (49, 69)], 2), (35, 35, 73, 73), joined=True)])
_pill = [(rrect(44, 28, 9, 24, 4.5), ("#4CC9F2", "#2A9FD8")), (rrect(56, 44, 24, 9, 4.5), ("#4CC98A", "#2A9E68")),
         (rrect(55, 56, 9, 24, 4.5), ("#F7C64A", "#E5A21F")), (rrect(28, 55, 24, 9, 4.5), ("#F0577F", "#CC2254")),
         (circle(35, 46, 4.5) + rrect(35, 46, 4.5, 4.5), ("#4CC9F2", "#2A9FD8")), (circle(62, 35, 4.5) + rrect(57.5, 35, 4.5, 4.5), ("#4CC98A", "#2A9E68")),
         (circle(73, 62, 4.5) + rrect(68.5, 57.5, 4.5, 4.5), ("#F7C64A", "#E5A21F")), (circle(46, 73, 4.5) + rrect(46, 68.5, 4.5, 4.5), ("#F0577F", "#CC2254"))]
brand("slack com.slack.Slack slack-desktop", "pink", [front(d, tone=t, joined=True) for d, t in _pill])
_tm_a, _tm_b = circle(70, 42, 7) + rrect(58, 51, 22, 21, 7), circle(52, 37, 9) + rrect(39, 48, 26, 28, 8)
brand("teams com.microsoft.Teams teams-for-linux com.github.IsmaelMartinez.teams_for_linux", ("#8D8BEE", "#4A49B8"), [
    behind(_tm_a, (58, 35, 80, 72), pale=0.3), gap(_tm_b, _tm_a), front(_tm_b, (39, 28, 65, 76)),
    white(rrect(25.5, 44, 29, 29, 7)), front(rrect(28, 46.5, 24, 24, 5), (28, 46, 52, 70), tone=("#6765DC", "#37369C")), white(letters("T", 40, 58.5, 11, 12.5, 3.8))])
brand("zoom Zoom us.zoom.Zoom", ("#5A9CFF", "#1F5BE0"), on_square(white(rrect(36, 45, 23, 18.5, 5) + rpoly([(61.5, 51.5), (71.5, 45), (71.5, 63.5), (61.5, 57)], 1.6))))
brand("element im.riot.Riot element-desktop", ("#35D0A0", "#0E8F6E"), on_disc(white("".join(arc(*polar(54, 54, 8.5, a), 8.5, a - 95, a + 40, 4.6) for a in (0, 90, 180, 270)))))
brand("skype skypeforlinux com.skype.Client", ("#4FC8F5", "#1583D0"), [front(circle(54, 54, 22) + circle(41, 41, 12.5) + circle(67, 67, 12.5), (28, 28, 80, 80), joined=True), white(letters("S", w=17, h=25, sw=5.6))])

# media
brand("vlc org.videolan.VLC org.videolan.vlc", ("#FFA23A", "#E5641A"), [
    front(rpoly([(33, 67), (75, 67), (80, 80), (28, 80)], [4, 4, 4, 4]), (28, 66, 80, 80)), front(rpoly([(50, 28), (58, 28), (69, 72), (39, 72)], [3, 3, 4, 4]), (38, 28, 70, 72)),
    white(rpoly([(48.3, 40), (59.7, 40), (62, 49), (46, 49)], 0.4) + rpoly([(43.5, 58), (64.5, 58), (66.8, 67), (41.2, 67)], 0.4))])
brand("spotify com.spotify.Client spotify-client", ("#4AE083", "#149A4B"), on_disc(
    white(arc(54, 87, 43, -24.5, 26, 5.6) + arc(54, 87, 33, -24, 25, 4.8) + arc(54, 87, 24, -23, 23, 4))))
brand("com.obsproject.Studio obs obs-studio", ("#5F6577", "#23262F"), on_disc(
    white(ring(54, 54, 20, 2.8) + "".join(arc(*polar(54, 54, 8.5, a), 8.8, a - 60, a + 100, 5.4) for a in (0, 120, 240)))))
_wil = "M30 45C33 50 38 49 42 45C48 39 60 38 68 44L78 35C80 41 79.5 48 76 53C77 64 69 74 57 74C44 74 33 66 30 45Z"
brand("gimp org.gimp.GIMP org.gimp.gimp", ("#8E8478", "#4A4239"), [
    front(_wil, (29, 34, 80, 74)), white(circle(50, 52, 6) + circle(63.5, 51, 6)), plain(circle(51, 52.5, 2.6) + circle(62.5, 51.5, 2.6), "#2B2622"),
    front(line(46, 69, 33, 76, 5.5), (30, 66, 49, 79), tone="orange"), plain(ellipse(57.5, 62.5, 5, 3.4), "#2B2622")])
brand("org.inkscape.Inkscape inkscape", ("#5E6577", "#1F232D"), [
    front(rpoly([(54, 27.5), (80, 54), (66, 62), (72, 68), (54, 80), (39, 70), (44, 63), (28, 54)], [6, 5, 3, 3, 4, 4, 3, 5]), (28, 28, 80, 80)),
    white(rpoly([(54, 33.5), (65, 45), (60, 50), (55.5, 46), (51, 51.5), (44.5, 43.5)], [4, 2, 2, 2, 2, 2]))])
brand("krita org.kde.krita calligrakrita", ("#F06CC0", "#3D7BE0"), on_square(
    white(line(67.5, 39, 52.5, 57, 6.4) + "M55 55C49 52.5 43 56.5 43 62.5C43 66.5 41 69 38.5 70C48.5 73.5 60 69.5 59.5 58.5Z")))
brand("blender org.blender.Blender", ("#FFAB4A", "#E2681D"), [
    front(circle(58, 58, 20) + line(33, 60, 56, 44, 7) + line(37, 42.5, 60, 42.5, 7) + line(50, 32, 66, 45, 7), (30, 30, 78, 78), joined=True), white(circle(58, 58, 12)),
    front(circle(58, 58, 7), (51, 51, 65, 65), tone="blue", cast=False)])
brand("kdenlive org.kde.kdenlive", ("#4FA8F0", "#2358B8"), [
    front(_reel, (28, 31, 80, 77)), white("".join(rrect(x, y, 5.5, 5.5, 1.7) for x in (33, 42.4, 51.8, 61.2, 70) for y in (35.5, 67)), 0.85), white(letters("K", 54, 54, 12, 16, 4.6))])
brand("audacity org.audacityteam.Audacity", ("#4C6FE0", "#22358F"), [
    front(arc(54, 55, 22, -95, 95, 6.5), (30, 30, 78, 60), joined=True), front(rrect(28, 52, 13, 26, 6) + rrect(67, 52, 13, 26, 6), (28, 52, 80, 78)),
    front("".join(line(x, 60 - h, x, 60 + h, 3.8) for x, h in ((46, 6), (51.4, 12), (56.8, 9), (62, 5))), (44, 46, 64, 74), tone="amber")])
brand("org.gnome.Shotwell shotwell", ("#F2A04A", "#C9452F"), on_disc(*[white(sector(54, 54, 18, a, a + 44), 0.95 if i % 2 else 0.6) for i, a in enumerate(range(0, 360, 60))]))
brand("fr.handbrake.ghb handbrake hb-icon", ("#FFC24A", "#E5762A"), [
    front(rpoly([(54, 47), (45, 29), (53, 34), (57, 27), (59, 35), (67, 31)], [2, 2, 1, 2, 1, 2]), (44, 27, 68, 48), tone="green"), front(ellipse(54, 61, 16.5, 19), (37, 42, 71, 80)),
    white(line(44, 51, 63, 73, 2.6) + line(51, 44.5, 69, 65, 2.6) + line(64, 51, 45, 73, 2.6) + line(57, 44.5, 39, 65, 2.6), 0.75, clip=ellipse(54, 61, 16.5, 19))])
brand("darktable org.darktable.Darktable", "slate", on_disc(*[front(sector(54, 54, 19, a, a + 56), tone=t, cast=False) for a, t in zip(range(0, 360, 60), ("red", "orange", "amber", "green", "blue", "violet"))], white(circle(54, 54, 6))))
brand("digikam org.kde.digikam", "blue", [front(DISC, tone="slate"), white(ring(54, 54, 17.5, 4)), front(circle(54, 54, 13), (41, 41, 67, 67), cast=False), white(circle(49.5, 49.5, 3.4))])
brand("freetube io.freetubeapp.FreeTube", ("#5A6072", "#2A2D38"), [front(rrect(27.5, 35, 53, 38, 11), (28, 35, 80, 73)), front(rpoly([(47, 43.5), (47, 64.5), (66, 54)], 3), (47, 43, 66, 65), tone="red", cast=False)])
brand("stremio com.stremio.Stremio", ("#9B7BF5", "#5230C0"), [front(rhomb(54, 54, 56, 56, 8), (30, 30, 78, 78)), white(rpoly([(47.5, 43), (47.5, 65), (66, 54)], 3))])
brand("plex tv.plex.PlexDesktop plexmediaplayer plex-desktop", ("#5C6172", "#23262F"), on_square(contacts(rpoly([(43, 37), (53, 37), (66, 54), (53, 71), (43, 71), (55.5, 54)], 1.8))))
brand("kodi tv.kodi.Kodi", ("#4FC4F0", "#1E7FB8"), [front(rhomb(54, 38.5, 21, 21) + rhomb(69.5, 54, 21, 21) + rhomb(54, 69.5, 21, 21) + rhomb(38.5, 54, 21, 21))])
brand("jellyfin org.jellyfin.JellyfinDesktop org.jellyfin.JellyfinServer com.github.iwalton3.jellyfin-media-player", ("#A96BE0", "#2F9BE0"), [
    front(rpoly([(54, 26), (82, 79), (26, 79)], [8, 9, 9]), (34, 28, 80, 79)), white(rpoly([(54, 44), (68, 71), (40, 71)], [5, 5, 5])), front(rpoly([(54, 54.5), (61.5, 67), (46.5, 67)], 3), (46, 54, 62, 67), cast=False)])
brand("mpv io.mpv.Mpv io.github.celluloid_player.Celluloid", ("#9A5BB8", "#4E2468"), on_disc(white(circle(56, 52, 15)), front(rpoly([(51.5, 43.5), (51.5, 60.5), (66, 52)], 2), cast=False)))
brand("org.openshot.OpenShot openshot-qt openshot", ("#5CB4F2", "#1F66C2"), on_disc(white(ring(54, 54, 18, 3.6)), white(rpoly([(48.5, 44), (48.5, 64), (65, 54)], 2.6))))
brand("org.shotcut.Shotcut shotcut", ("#3FC4D6", "#14708F"), on_square(white(pline([(42, 42), (50, 54), (42, 66)], 5.4) + rpoly([(54, 44), (54, 64), (69, 54)], 2.4))))
brand("no.mifi.losslesscut losslesscut", "kite", on_disc(white(ring(44, 64, 5, 3.8) + ring(64, 64, 5, 3.8) + line(47, 60, 63, 38, 4.4) + line(61, 60, 45, 38, 4.4))))
brand("org.strawberrymusicplayer.strawberry strawberry", "red", [
    front("M54 41C66 35 79 42 77 55C75 68 63 80 54 80S33 68 31 55C29 42 42 35 54 41Z", (30, 38, 78, 80)), front(rpoly([(54, 44), (40, 33), (51, 34), (54, 27), (57, 34), (68, 33)], [3, 2, 1, 2, 1, 2]), (40, 27, 68, 45), tone="green"),
    white("".join(ellipse(x, y, 1.7, 2.5) for x, y in ((44, 53), (54, 56), (64, 53), (48, 65), (60, 65), (54, 73))))])
brand("org.ardour.Ardour ardour", ("#E8504F", "#8E1B2C"), on_square(white(pline([(34, 57), (43, 57), (49, 39), (56, 69), (62, 50), (66, 57), (74, 57)], 4.6))))
brand("org.musescore.MuseScore musescore mscore", ("#5A8BFF", "#1F47C8"), on_disc(white(pline(bezier((37, 64), (43, 30), (50, 40), (52, 64)), 5.2) + pline(bezier((52, 64), (57, 30), (64, 40), (68, 66)), 5.2))))
brand("lmms io.lmms.LMMS", ("#49C96A", "#146B3A"), on_square(white(rrect(37, 38, 34, 32, 4), 0.25), white(rrect(40, 42, 13, 6, 2) + rrect(49, 51, 11, 6, 2) + rrect(58, 60, 10, 6, 2))))
brand("de.haeckerfelix.Shortwave shortwave", "blue", on_square(white(circle(43, 65, 4) + arc(42, 66, 12.5, 0, 90, 4.8) + arc(42, 66, 22, 0, 90, 4.8))))
brand("net.pcsx2.PCSX2 org.ppsspp.PPSSPP ppsspp", "blue", on_square(
    white(rpoly([(54, 35.5), (60, 45.5), (48, 45.5)], 1.6) + ring(66, 54, 4.6, 3.4) + line(50.5, 63, 57.5, 70, 3.4) + line(57.5, 63, 50.5, 70, 3.4) + box(37.5, 49.5, 9, 9, 1.6, 3.2))))

# work
_lo_page = "M39 28H60L77 45V72A8 8 0 0 1 69 80H39A8 8 0 0 1 31 72V36A8 8 0 0 1 39 28Z"
for _names, _tone, _sign in (
        ("libreoffice-startcenter libreoffice libreoffice-main org.libreoffice.LibreOffice", ("#5A6072", "#2A2D38"), rrect(40, 52, 28, 5, 2) + rrect(40, 62, 18, 5, 2)),
        ("libreoffice-writer org.libreoffice.LibreOffice.writer", "blue", line(41, 52, 67, 52, 4) + line(41, 60.5, 67, 60.5, 4) + line(41, 69, 57, 69, 4)),
        ("libreoffice-calc org.libreoffice.LibreOffice.calc", "green", "".join(rrect(x, y, 8, 6, 1.4) for x in (39.5, 50, 60.5) for y in (50, 58.5, 67))),
        ("libreoffice-impress org.libreoffice.LibreOffice.impress", "orange", line(43.5, 70, 43.5, 61, 5.4) + line(54, 70, 54, 52, 5.4) + line(64.5, 70, 64.5, 57, 5.4)),
        ("libreoffice-draw org.libreoffice.LibreOffice.draw", "amber", ring(48, 56, 7, 3.8) + box(52, 58, 15, 14, 2.6, 3.8)),
        ("libreoffice-math org.libreoffice.LibreOffice.math", "slate", pline([(64, 52.5), (64, 50), (44, 50), (54, 61), (44, 72), (64, 72), (64, 69.5)], 4)),
        ("libreoffice-base org.libreoffice.LibreOffice.base", "violet", ellipse(54, 52.5, 12.5, 4.4) + "M41.5 57C44 60 48.5 61 54 61S64 60 66.5 57V62.5C66.5 65 61 67 54 67S41.5 65 41.5 62.5Z"
         + "M41.5 67C44 70 48.5 71 54 71S64 70 66.5 67V70C66.5 72.6 61 75 54 75S41.5 72.6 41.5 70Z")):
    brand(_names, _tone, [front(_lo_page, (31, 28, 77, 80)), behind("M60 28L77 45H66A6 6 0 0 1 60 39Z", (60, 28, 77, 45), pale=0.6, cast=False), white(_sign)])
_l1, _l2, _l3 = rhomb(54, 42.5, 54, 27, 4), rhomb(54, 54, 54, 27, 4), rhomb(54, 65.5, 54, 27, 4)
brand("onlyoffice-desktopeditors org.onlyoffice.desktopeditors", "orange", [
    front(_l3, (28, 52, 80, 79), tone="green"), gap(_l2, _l3, 2), front(_l2, (28, 40, 80, 68), tone="blue"), gap(_l1, _l2, 2), front(_l1, (28, 29, 80, 56))])
brand("wps-office2019-kprometheus com.wps.Office wps-office wps-office-prometheus", ("#FA5C5C", "#C01E2E"), on_square(white(letters("W", w=32, h=21, sw=5.6))))
brand("thunderbird net.thunderbird.Thunderbird org.mozilla.Thunderbird org.mozilla.thunderbird org.mozilla.thunderbird_esr thunderbird-esr", ("#4FB3F7", "#1B4FC4"), [
    front(DISC), white(rrect(37, 43.5, 34, 24, 5)), front(pline([(39.5, 47), (54, 58), (68.5, 47)], 3.4), tone=("#2F74D6", "#1B4FC4"), cast=False),
    behind("M30 43C33 34 43 28 54 28C65 28 74 34 78 43C70 36 62 34.5 54 34.5S38 36 30 43Z", (30, 28, 78, 43), pale=0.35, cast=False)])
brand("obsidian md.obsidian.Obsidian", ("#A78BFA", "#5B32C4"), [
    front(rpoly([(51, 27.5), (71, 38), (77, 60), (62, 80.5), (41, 76), (31, 55), (38, 36)], [4, 4, 5, 4, 5, 4, 4]), (31, 28, 77, 80)),
    white(rpoly([(51, 28), (58, 49), (44, 57), (38, 37)], 1), 0.35), white(rpoly([(58, 50), (76.5, 60), (62, 80), (55, 64)], 1), 0.2)])
brand("notion notion-app notion-desktop io.github.brunofin.Notion", ("#5A5F6B", "#24262C"), on_square(white(rrect(35.5, 35.5, 37, 37, 6)), front(letters("N", w=15.5, h=19, sw=5), tone=("#4A4E59", "#24262C"), cast=False)))
brand("joplin net.cozic.joplin_desktop", ("#4A8BF0", "#1846A8"), on_square(white(letters("J", w=18, h=27, sw=6.6) + line(57, 40.5, 70, 40.5, 6.6))))
brand("zotero org.zotero.Zotero", ("#F0625A", "#B81F35"), on_square(white(letters("Z", w=22, h=24, sw=6))))
brand("drawio com.jgraph.drawio.desktop", ("#FAA23C", "#DE6A14"), on_square(
    white(line(54, 45, 44, 63, 4) + line(54, 45, 64, 63, 4) + rrect(47, 37, 14, 11, 3) + rrect(37, 60, 14, 11, 3) + rrect(57, 60, 14, 11, 3))))
brand("calibre-gui calibre com.calibre_ebook.calibre", "orange", [
    front(rrect(30, 62, 48, 14, 4), (30, 62, 78, 76), tone="red"), front(rrect(34, 46, 44, 14, 4), (34, 46, 78, 60), tone="amber"), front(rrect(30, 30, 44, 14, 4), (30, 30, 74, 44), tone="blue"),
    white(line(38, 33.5, 38, 40.5, 3) + line(42, 49.5, 42, 56.5, 3) + line(38, 65.5, 38, 72.5, 3))])
brand("com.adobe.Reader acroread adobe-reader AdobeReader", ("#F2544C", "#A81220"), on_square(
    white(pline(bezier((39, 69), (48, 63), (56, 48), (54, 40)), 4.4) + pline(bezier((54, 40), (51, 34), (48, 62), (70, 63)), 4.4) + pline(bezier((39, 69), (44, 58), (60, 57), (70, 63)), 4.4))))
brand("anki net.ankiweb.Anki", ("#58B7F5", "#1E5FB8"), [behind(rrect(40, 28, 38, 46, 7), (40, 28, 78, 74)), gap(rrect(30, 34, 38, 46, 7), rrect(40, 28, 38, 46, 7)),
      front(rrect(30, 34, 38, 46, 7), (30, 34, 68, 80)), white(rpoly([polar(49, 57, r, a) for a, r in zip(range(0, 360, 36), [12.5, 5.6] * 5)], 1.4))])
brand("com.github.xournalpp.xournalpp xournalpp", "kite", [front(_sheet, (31, 28, 77, 80)), white(line(40, 41, 62, 41, 3.8) + line(40, 50, 54, 50, 3.8)), gap(_pencil, _sheet), front(_pencil, (50, 42, 79, 72), tone="amber")])
brand("figma figma-linux io.github.Figma_Linux.figma_linux", "violet", [
    front("M54 28H47A8.6 8.6 0 0 0 47 45.3H54Z", (38, 28, 54, 45), tone="red"), front("M54 28H61A8.6 8.6 0 0 1 61 45.3H54Z", (54, 28, 70, 45), tone="coral"),
    front("M54 45.3H47A8.6 8.6 0 0 0 47 62.6H54Z", (38, 45, 54, 63)), front(circle(62.6, 54, 8.6), (54, 45, 71, 63), tone="sky"), front("M54 62.6H47A8.6 8.6 0 1 0 54 71.2Z", (38, 62, 54, 80), tone="green")])

# developers
_ribbon = rpoly([(66, 27.5), (80, 34), (80, 74), (66, 80.5), (43, 59), (34, 66), (28, 63), (28, 45), (34, 42), (43, 49)], [3, 4, 4, 3, 1, 2, 2, 2, 2, 1])
for _names, _tone in (("vscode com.visualstudio.code com.visualstudio.code-oss code code-oss visual-studio-code vscode-insiders", ("#45B0F5", "#1466BE")),
                      ("vscodium com.vscodium.codium codium", ("#3FCFC0", "#1B6F9E"))):
    brand(_names, _tone, [front(_ribbon, (28, 28, 80, 80)), white(rpoly([(65, 44), (65, 64), (52, 54)], 2)), white("M66 27.5L80 34V74L66 80.5Z", 0.16, clip=_ribbon)])
brand("cursor co.anysphere.cursor cursor-desktop", ("#5C6170", "#1E2027"), [
    front(rpoly(_cube, 4), (31, 28, 77, 80)), white(rpoly([(34, 43), (74, 43), (54, 76)], 1.6)), front(rpoly([(54, 54), (74, 43), (54, 76)], 0.6), tone=("#A9AEBB", "#7D8392"), cast=False)])
brand("windsurf com.codeium.windsurf", ("#3FD0B0", "#0F7C74"), on_square(white(pline(bezier((37, 46), (46, 32), (52, 64), (70, 44)), 5.2) + pline(bezier((37, 64), (46, 50), (52, 78), (70, 60)), 5.2))))
for _names, _tone, _ab in (("intellij-idea idea com.jetbrains.IntelliJ-IDEA-Community com.jetbrains.IntelliJ-IDEA-Ultimate intellij-idea-ultimate jetbrains-idea", ("#FF5C7A", "#3B6CF0"), "IJ"),
                           ("pycharm com.jetbrains.PyCharm-Community com.jetbrains.PyCharm-Professional jetbrains-pycharm", ("#4FE08A", "#E5C32A"), "PC"),
                           ("webstorm com.jetbrains.WebStorm jetbrains-webstorm", ("#35C8F0", "#1F6FE0"), "WS"), ("rider com.jetbrains.Rider jetbrains-rider", ("#E0527F", "#7A3BE0"), "RD"),
                           ("datagrip com.jetbrains.DataGrip jetbrains-datagrip", ("#35D0A0", "#8A4BE8"), "DG"), ("phpstorm com.jetbrains.PhpStorm jetbrains-phpstorm", ("#B86BF0", "#E0409A"), "PS"),
                           ("clion com.jetbrains.CLion jetbrains-clion", ("#35D0B0", "#2F7BE8"), "CL"), ("goland com.jetbrains.GoLand jetbrains-goland", ("#3FC0F0", "#7A5BE8"), "GO")):
    if not all(c in STROKES for c in _ab):
        STROKES.update(L=[[(0, 0), (0, 1), (1, 1)]], O=[[(.3, 0), (.7, 0), (1, .3), (1, .7), (.7, 1), (.3, 1), (0, .7), (0, .3), (.3, 0)]])
    brand(_names, _tone, on_square(plain(rrect(36, 36, 36, 36, 4), "#1B1D24"), white(letters(_ab, 52.5, 49, 8.6, 12, 3, 5) + line(43, 65, 54, 65, 3))))
brand("android-studio com.google.AndroidStudio", ("#5FD38A", "#1E8E5A"), [
    front("M30 64A24 24 0 0 1 78 64Q78 67 75 67H33Q30 67 30 64Z" + line(40, 43, 35, 34.5, 4.4) + line(68, 43, 73, 34.5, 4.4), (30, 32, 78, 67), joined=True), white(circle(44, 56, 3) + circle(64, 56, 3)),
    behind(line(34, 75, 74, 75, 5), (30, 72, 78, 78), tone="blue", pale=0.1)])
brand("docker-desktop docker com.docker.desktop", ("#4AA8F5", "#1A5FCB"), [
    front("M27.5 56H71C73 52 76 50.5 80.5 51.5C80 56 77 58.5 73.5 59C70 71 60 77 48 77C36 77 28.5 69 27.5 56Z", (28, 50, 80, 77)),
    front("".join(rrect(x, y, 7.4, 7.4, 1.6) for x, y in ((34, 46.2), (43, 46.2), (52, 46.2), (61, 46.2), (43, 37.4), (52, 37.4), (52, 28.6))), (34, 28, 70, 54)), white(circle(42, 65, 2.4))])
brand("postman com.getpostman.Postman", ("#FF9158", "#E2502A"), on_disc(
    white(circle(66, 42, 5.6) + rpoly([(59, 46), (63.5, 50.5), (48, 64), (39, 69), (44, 60)], 1.6))))
brand("dbeaver-ce dbeaver io.dbeaver.DBeaverCommunity dbeaver-ee io.dbeaver.DBeaver", ("#A9795A", "#593829"), [
    front(circle(38, 36, 7.5) + circle(70, 36, 7.5) + circle(54, 54, 25), (29, 28, 79, 79), joined=True), white(circle(45, 49, 5) + circle(63, 49, 5)), plain(circle(45.6, 49.6, 2.4) + circle(62.4, 49.6, 2.4), "#2E1C14"),
    plain(ellipse(54, 57.5, 5.2, 3.6), "#2E1C14"), white(rrect(48.6, 63, 4.8, 9, 1.4) + rrect(54.6, 63, 4.8, 9, 1.4))])
brand("github-desktop io.github.shiftey.Desktop github", ("#8F6BF0", "#4A2FA8"), on_disc(
    white("M54 72C42 72 36.5 65.5 36.5 56.5C36.5 52.5 37.8 49.5 40 47C39.4 44 39.8 41 41 38.5C44.5 39 47 40.3 49.5 42.2C52.5 41.5 55.5 41.5 58.5 42.2C61 40.3 63.5 39 67 38.5C68.2 41 68.6 44 68 47C70.2 49.5 71.5 52.5 71.5 56.5C71.5 65.5 66 72 54 72Z"),
    front(ellipse(47, 58.5, 2.8, 3.8) + ellipse(61, 58.5, 2.8, 3.8), cast=False)))
brand("sublime-text sublime_text com.sublimetext.three com.sublimetext.Sublime-Text", ("#62666F", "#2B2D33"), on_square(
    front(rpoly([(41, 45), (67, 36.5), (67, 45.5), (41, 54)], 1.4) + rpoly([(41, 48), (67, 56.5), (67, 63), (41, 54.5)], 1.4) + rpoly([(41, 64), (67, 55.5), (67, 64), (41, 72.5)], 1.4), (41, 36, 67, 72), tone="amber", cast=False)))
brand("com.github.dail8859.NotepadNext notepad-next notepadqq com.notepadqq.Notepadqq notepad-plus-plus", "green", [
    front(rrect(32, 31, 44, 49, 7), (32, 31, 76, 80)), white(line(41, 46, 60, 46, 3.8) + line(41, 55, 55, 55, 3.8)), front("".join(line(x, 28.5, x, 36, 4) for x in (41, 49.6, 58.3, 67)), tone="slate"),
    gap(_pencil, rrect(32, 31, 44, 49, 7)), front(_pencil, (50, 42, 79, 72), tone="amber")])
brand("geany org.geany.Geany", ("#F5C04A", "#C77A1C"), [
    front("M30 56C38 56 42 50 54 50H66C70 50 72 46 78 44C78 54 72 60 68 63C64 69 58 71 50 71C40 71 36 62 30 60Q28 58 30 56Z" + rrect(44, 72, 20, 6, 3), (28, 44, 78, 78), joined=True),
    front(circle(56, 45, 5) + line(56, 40, 56, 36, 4), (50, 33, 62, 50)), behind(arc(36, 38, 6, 180, 420, 4), (28, 30, 44, 46), tone="sky", pale=0.2)])
brand("gvim vim org.vim.Vim nvim io.neovim.nvim neovim", ("#4FC46A", "#14763A"), [front(rhomb(54, 54, 58, 58, 5), (30, 30, 78, 78)), white(letters("V", w=24, h=22, sw=6.6))])
brand("emacs org.gnu.emacs emacs-desktop", ("#A77BE8", "#4E2F9E"), on_disc(white(pline(bezier((66, 38), (30, 40), (40, 54), (58, 51)), 4.6) + pline(bezier((58, 51), (34, 54), (34, 72), (68, 67)), 4.6))))
brand("org.wireshark.Wireshark wireshark", ("#4C9BF0", "#1A4C9E"), on_disc(white("M34 63C42 62 44 46 64 37C58 48 62 58 74 63Z"), white(line(36, 69, 72, 69, 3.6), 0.6)))
brand("filezilla org.filezillaproject.Filezilla", ("#E8554C", "#99151F"), on_square(white(letters("F", 48, 54, 15, 24, 5.6) + line(66, 41, 66, 64, 4.4) + pline([(60.5, 59), (66, 65), (71.5, 59)], 4.4))))
brand("virtualbox org.virtualbox.VirtualBox", ("#4F8FE8", "#1B3F8F"), [
    front(rpoly(_cube, 5), (31, 28, 77, 80)), behind(rpoly([(54, 28), (77, 40.5), (54, 53.5), (31, 40.5)], [5, 5, 1, 5]), (31, 28, 77, 54), cast=False), white(letters("V", 43.5, 59.5, 10, 12, 4))])
brand("wine org.winehq.Wine winecfg", "red", [
    front("M40 29H68C71 45 66 56 57 57.5V74H51V57.5C42 56 37 45 40 29Z" + line(43, 77, 65, 77, 5.4), (38, 29, 70, 80), tone="grey", joined=True),
    front("M41.3 41H66.7C66 48.5 61 54 54 54S42 48.5 41.3 41Z", (41, 41, 67, 54), cast=False)])
brand("com.usebottles.bottles bottles", ("#4FB0F0", "#2358B8"), [
    front(rrect(47, 27, 14, 10, 3.5), (47, 27, 61, 37), tone="orange"), front("M47.5 35H60.5V43C60.5 47 69 49 69 58V72A8 8 0 0 1 61 80H47A8 8 0 0 1 39 72V58C39 49 47.5 47 47.5 43Z", (39, 35, 69, 80)), white(rrect(45, 59, 18, 12, 3))])
brand("godot org.godotengine.Godot", ("#5FA8E0", "#2C5F9E"), [
    front(rrect(29, 38, 50, 39, 13) + rrect(36, 30, 9, 14, 3) + rrect(63, 30, 9, 14, 3), (29, 30, 79, 77), joined=True), white(circle(43, 55, 6.4) + circle(65, 55, 6.4) + rrect(51.8, 53, 4.4, 10, 2.2)), plain(circle(43.5, 55.5, 3) + circle(64.5, 55.5, 3), "#243448")])
brand("arduino-ide cc.arduino.IDE2 cc.arduino.arduinoide arduino", ("#2FC0BE", "#0D7377"), on_disc(white(ring(44.5, 54, 8, 4.4) + ring(63.5, 54, 8, 4.4)), front(line(42, 54, 47, 54, 2.4) + line(61, 54, 66, 54, 2.4) + line(63.5, 51.5, 63.5, 56.5, 2.4), tone="slate", cast=False)))
brand("org.raspberrypi.rpi-imager rpi-imager", "pink", [
    front(circle(54, 61, 9.5) + circle(42, 56, 9) + circle(66, 56, 9) + circle(46, 69, 8.5) + circle(62, 69, 8.5) + circle(54, 50, 8.5), (33, 42, 75, 78), joined=True), front(rpoly([(54, 43), (36, 40), (38, 30), (49, 32)], [3, 4, 4, 3]) + rpoly([(54, 43), (72, 40), (70, 30), (59, 32)], [3, 4, 4, 3]), (36, 30, 72, 44), tone="green")])
_fc = rpoly([(29, 28), (56, 28), (56, 37), (38.5, 37), (38.5, 43.5), (51, 43.5), (51, 52), (38.5, 52), (38.5, 66), (29, 66)],
            [3, 3, 3, 1, 1, 3, 3, 1, 3, 3])
brand("org.freecad.FreeCAD org.freecadweb.FreeCAD freecad", ("#EE5A4F", "#A81C2C"), [front(gear(62, 62, 18, 13.6, 8, 6, top=0.42, root=0.68, r=1.6), (44, 44, 80, 80), tone="blue"), gap(_fc, gear(62, 62, 18, 13.6, 8, 6, top=0.42, root=0.68, r=1.6)), front(_fc, (29, 28, 56, 66))])
brand("org.kicad.KiCad kicad icon-kicad", ("#4C7BE0", "#1B2F8F"), on_square(white(letters("K", 47, 54, 15, 24, 5.6) + ring(67, 63, 3.8, 3.2) + line(67, 42, 67, 57, 3.2))))
brand("org.geogebra.GeoGebra geogebra", ("#A9A4F0", "#5F58C8"), [front(ring(54, 54, 20, 5), (30, 30, 78, 78), tone="slate"), front("".join(circle(*polar(54, 54, 20, a), 6.4) for a in (20, 92, 164, 236, 308)))])
brand("com.unity.UnityHub unityhub", ("#62666F", "#23252B"), [front(rpoly(_cube, 4), (31, 28, 77, 80)), white(line(54, 54, 54, 72, 4.4) + line(54, 54, 38.5, 45, 4.4) + line(54, 54, 69.5, 45, 4.4))])
brand("insomnia rest.insomnia.Insomnia", ("#8F6BF5", "#4B22C0"), on_disc(white(circle(54, 54, 15.5)), front(circle(57, 51, 9.5), (47, 41, 67, 61), cast=False)))
brand("org.virt_manager.virt-manager virt-manager", "slate", monitor(white(pline([(43, 48.5), (49, 48.5), (54, 39.5), (59, 57.5), (64, 48.5), (66, 48.5)], 4)), contacts(circle(70, 37, 2.6))))

# tools
brand("keepassxc org.keepassxc.KeePassXC keepass2 keepassx", ("#6FCB5A", "#23803A"), on_disc(white(circle(54, 46, 9.5) + rpoly([(50, 50), (58, 50), (58, 71), (50, 71)], 2) + rrect(56, 62, 8, 4.6, 1.6)), front(circle(54, 44.5, 3.4), cast=False)))
brand("bitwarden com.bitwarden.desktop", ("#4B93F5", "#1746B0"), on_square(white(rpoly([(54, 36), (69, 40.5), (69, 55), (54, 72.5), (39, 55), (39, 40.5)], [2, 4, 8, 4, 8, 4])), front("M54 41.5L64 44.5V55C62.5 60 59 63.5 54 67Z", cast=False)))
brand("1password com.onepassword.OnePassword", ("#4FA0F7", "#1746C4"), on_disc(white(circle(54, 54, 18.5)), front(rrect(50, 43, 8, 22, 3), (50, 43, 58, 65), cast=False)))
brand("proton-pass me.proton.Pass", ("#B58BFA", "#6A35D8"), [behind(rhomb(54, 54, 56, 56, 8)), front(rpoly([(54, 26), (68, 40), (54, 54), (68, 68), (54, 82), (26, 54)], [6, 4, 4, 4, 6, 6]), (28, 28, 70, 80))])
brand("proton-vpn com.protonvpn.www protonvpn-logo protonvpn proton-vpn-logo", ("#8A5BFA", "#2FC0A8"), [front(rpoly([(27, 34), (81, 38), (52, 81)], [7, 8, 6]), (28, 34, 80, 80)), white(rpoly([(41, 45), (64, 46.5), (51.5, 65)], 3))])
brand("transmission com.transmissionbt.Transmission transmission-gtk transmission-qt", ("#F0655A", "#B2201F"), [
    front(rrect(31, 62, 46, 17, 6), (31, 62, 77, 79), tone="grey"), front(line(54, 36, 54, 66, 8), (48, 36, 60, 70), tone="slate"), front(rrect(38, 28, 32, 14, 7), (38, 28, 70, 42)), white(line(40, 71, 68, 71, 3.4))])
brand("qbittorrent org.qbittorrent.qBittorrent", ("#5AA6F5", "#2350B8"), on_disc(white(ring(46.5, 55, 7.2, 4) + line(53.7, 47, 53.7, 69, 4) + line(57.5, 39, 57.5, 61, 4) + ring(64.6, 55, 7, 4))))
brand("anydesk com.anydesk.Anydesk", ("#F5605A", "#C71F2D"), [behind(rhomb(64, 54, 34, 34, 3), (47, 37, 81, 71)), gap(rhomb(46, 54, 38, 38, 3), rhomb(64, 54, 34, 34, 3)), front(rhomb(46, 54, 38, 38, 3), (27, 35, 65, 73))])
brand("teamviewer com.teamviewer.TeamViewer", ("#4F9BF5", "#134CC0"), on_square(white(circle(54, 54, 18.5)), front(line(43, 54, 65, 54, 4.6) + pline([(48, 48), (42, 54), (48, 60)], 4.6) + pline([(60, 48), (66, 54), (60, 60)], 4.6), cast=False)))
brand("rustdesk com.rustdesk.RustDesk", ("#4FA8F5", "#1559D0"), on_square(white(arc(54, 54, 16, 60, 210, 6.4) + arc(54, 54, 16, 240, 390, 6.4))))
brand("dropbox com.dropbox.Client", ("#5AA0FF", "#1453E0"), [front(rhomb(41, 39.5, 26, 17, 1.4) + rhomb(67, 39.5, 26, 17, 1.4) + rhomb(41, 56.5, 26, 17, 1.4) + rhomb(67, 56.5, 26, 17, 1.4) + rhomb(54, 71.5, 25, 16, 1.4))])
brand("Nextcloud nextcloud com.nextcloud.desktopclient.nextcloud", ("#3FA9F0", "#0F62B0"), [front(ring(54, 54, 11.5, 6.4), (39, 39, 69, 69)), front(ring(34.5, 54, 6, 5) + ring(73.5, 54, 6, 5), (26, 45, 82, 63))])
brand("onedrive onedrivegui OneDriveGUI", ("#4FB6F5", "#1553B8"), [behind(circle(48, 48, 14), (34, 34, 62, 62), pale=0.25), gap(circle(43, 63, 11) + circle(58, 56, 13) + circle(70, 64, 10) + rrect(43, 60, 27, 14, 0), circle(48, 48, 14)),
                                                         front(circle(43, 63, 11) + circle(58, 56, 13) + circle(70, 64, 10) + rrect(43, 60, 27, 14, 0), (32, 43, 80, 74), joined=True)])
brand("mega nz.mega.MEGAsync megasync", ("#F5655F", "#C41C2C"), on_disc(white(letters("M", w=25, h=19, sw=5.6))))
brand("syncthing com.github.zocker_160.SyncThingy me.kozec.syncthingtk syncthing-gtk", ("#3FC0E8", "#1272A8"), on_disc(
    white(ring(54, 54, 17, 3.4) + line(58, 57, 54, 37, 3.4) + line(58, 57, 70, 62, 3.4) + line(58, 57, 41.5, 65, 3.4) + circle(58, 57, 5) + circle(54, 37, 4.4) + circle(70.5, 60, 4.4) + circle(41, 65, 4.4))))
brand("org.localsend.localsend_app localsend", ("#35C2A8", "#0E7C70"), on_disc(white(circle(54, 54, 7.5) + "".join(arc(54, 54, 17, a, a + 34, 5) for a in range(0, 360, 60)))))
brand("balena-etcher io.balena.etcher etcher", ("#6FD08A", "#1F8F60"), [front(rpoly(_cube, 5), (31, 28, 77, 80)), white(rpoly([(57, 37), (43, 56.5), (53, 56.5), (50.5, 71), (65, 51), (55, 51)], 1.4))])
brand("com.github.tchx84.Flatseal flatseal", "teal", shield(white(line(42, 47, 66, 47, 4) + line(42, 60, 66, 60, 4) + circle(59, 47, 5) + circle(48, 60, 5))))
brand("com.mattjakeman.ExtensionManager org.gnome.Extensions org.gnome.Shell.Extensions", "blue", [
    front("M33 41H45.5C43 34 47 29 53 29S63 34 60.5 41H73V53C80 50.5 80 66 73 63.5V79H33V63.5C40 66 40 50.5 33 53Z", (33, 29, 79, 79))])
brand("nordvpn com.nordvpn.NordVPN nordvpn-gui", ("#5A8BFF", "#2444D0"), [front("M32 74A26 26 0 1 1 76 74L63 52L57 61L59 64.5L53 55L41 74Z", (28, 28, 80, 76))])
brand("surfshark com.surfshark.Surfshark", ("#3FC8C0", "#0F7A80"), on_square(white("M41 66V50C41 43 45 39 52 39H68V46C64 46 62 49 62 53V58C62 65 58 69 51 69H41Z")))
brand("mullvad-vpn net.mullvad.MullvadVPN", ("#F5C94A", "#D9901C"), on_disc(plain(circle(54, 54, 14), "#24386F"), contacts(circle(58, 50, 4))))
brand("wireguard com.wireguard.WireGuard", ("#C8434F", "#6E1322"), on_disc(white(pline(bezier((66, 42), (36, 34), (36, 56), (56, 55)), 5) + pline(bezier((56, 55), (74, 54), (68, 76), (43, 67)), 5))))
brand("tailscale dev.deedles.Trayscale org.fkoehler.KTailctl", "slate", on_square(*[white(circle(x, y, 4.4), 1 if (y == 54 or (x, y) == (54, 67)) else 0.4) for x in (41, 54, 67) for y in (41, 54, 67)]))
brand("io.github.linx_systems.ClamUI clamtk com.gitlab.davem.ClamTk clamav", "red", shield(white(circle(54, 54, 7) + "".join(line(*polar(54, 54, 8, a), *polar(54, 54, 14.5, a), 3.8) for a in range(0, 360, 60)))))

# games
brand("steam com.valvesoftware.Steam com.valvesoftware.SteamLink steam-launcher", ("#3F78B0", "#142540"), on_disc(
    white(ring(63, 46, 8, 3.8) + line(29, 59, 47, 66, 9) + circle(47.5, 65.5, 7) + pline([(50, 62), (58, 54)], 6), clip=DISC), front(ring(47.5, 65.5, 3, 2.6), tone=("#23466E", "#1B3350"), cast=False), white(circle(63, 46, 3.6))))
brand("lutris net.lutris.Lutris", ("#FFB54A", "#DE6A1C"), on_disc(dict(glyph("input-gaming", 2.6), stroke=W_, sw=0.5)))
brand("heroic com.heroicgameslauncher.hgl heroic-games-launcher", ("#6F8BF0", "#3A2F9E"), shield(white(letters("H", w=19, h=23, sw=6.4))))
brand("minecraft-launcher com.mojang.Minecraft io.mrarm.mcpelauncher minecraft", ("#A9764F", "#5E3A26"), [
    front(rpoly(_cube, 3), (31, 28, 77, 80)), front(rpoly([(54, 28), (77, 40.5), (77, 47), (71, 50), (71, 45), (63, 54), (63, 49), (54, 60), (54, 53), (45, 56), (45, 49), (37, 50), (31, 47), (31, 40.5)], [3, 2] + [0.6] * 10 + [0.6, 2]), (31, 28, 77, 58), tone="green", cast=False),
    white(rpoly([(54, 28), (77, 40.5), (54, 53), (31, 40.5)], [3, 2, 0.5, 2]), 0.22)])
brand("org.prismlauncher.PrismLauncher prismlauncher", "violet", [
    front(rpoly([(54, 28), (77, 40.5), (54, 53.5), (31, 40.5)], [4, 3, 1, 3]), (31, 28, 77, 54), tone="green"), front(rpoly([(31, 43), (52.6, 55.5), (52.6, 80), (31, 67.5)], [2, 1, 3, 3]), (31, 43, 53, 80), tone="blue"),
    front(rpoly([(77, 43), (55.4, 55.5), (55.4, 80), (77, 67.5)], [2, 1, 3, 3]), (55, 43, 77, 80), tone="pink")])
brand("retroarch org.libretro.RetroArch com.libretro.RetroArch", "slate", [
    front(rrect(36, 37, 36, 28, 4) + line(41, 39, 37, 31, 4.6) + line(67, 39, 71, 31, 4.6) + rrect(28, 47, 12, 12, 3) + rrect(68, 47, 12, 12, 3) + rrect(38, 62, 9, 12, 3) + rrect(61, 62, 9, 12, 3), (28, 30, 80, 74), joined=True), white(rrect(43, 45, 7, 8, 2) + rrect(58, 45, 7, 8, 2))])
brand("com.epicgames.launcher epic-games epicgameslauncher", ("#5C6170", "#1B1D23"), [front(rpoly([(33, 28), (75, 28), (75, 68), (54, 80), (33, 68)], [5, 5, 3, 3, 3]), (33, 28, 75, 80)), white(letters("E", 54, 51, 16, 23, 5.6))])
brand("org.vinegarhq.Sober org.vinegarhq.Vinegar roblox", ("#5F83F5", "#2A3FC0"), [front(rpoly(rotp([(33, 33), (75, 33), (75, 75), (33, 75)], 14, (54, 54)), 5), (28, 28, 80, 80)), white(rpoly(rotp([(48, 48), (60, 48), (60, 60), (48, 60)], 14, (54, 54)), 1.5))])
brand("osu sh.ppy.osu", ("#FF8AC0", "#D6317F"), on_disc(white(ring(54, 54, 20.5, 3.4)), white(circle(54, 54, 9))))
brand("itch io.itch.itch", ("#FA6A6A", "#CC2A44"), [front("M33 31H75L80 43C80 48.5 72 49 71 44.5C70 49.5 63 49.5 62.5 44.5C62 49.5 46 49.5 45.5 44.5C45 49.5 38 49.5 37 44.5C36 49 28 48.5 28 43Z", (28, 31, 80, 49)),
      front("M33 52H75V72A6 6 0 0 1 69 78H39A6 6 0 0 1 33 72Z", (33, 51, 75, 78)), white(rpoly([(54, 54.5), (63, 64), (57, 64), (57, 71), (51, 71), (51, 64), (45, 64)], 1.4))])
brand("org.DolphinEmu.dolphin-emu dolphin-emu", "sky", [front("M28 62C33 45 48 37 62 40C64 36 69 34 73 34.5C71 37.5 70.5 40.5 71.5 43.5C77 47 80 52 80 57C72 53.5 64 54 58 58C60 63 59 69 55 73C53 68 49 64.5 44 63.5C38 64.5 33 64.5 28 62Z", (28, 34, 80, 73)), white(circle(68, 47.5, 2))])
brand("com.moonlight_stream.Moonlight moonlight moonlight-qt", "slate", on_disc(white("M58 38C48 38 40 45 40 54.5S48 71 57.5 71C63.5 71 68 68 70.5 63.5C61 65 54 58 54 49.5C54 45 55.5 41 58 38Z")))
brand("dev.lizardbyte.app.Sunshine sunshine", "amber", [front(circle(54, 54, 14), (40, 40, 68, 68)), front(_RAYS)])

# the desktops' own apps, and others that are a kind of thing KiteOS has drawn
for _t, _n in (
        ("kite-files", "org.gnome.Nautilus org.kde.dolphin nemo pcmanfm caja"), ("kite-terminal", "org.gnome.Terminal org.gnome.Console org.gnome.Ptyxis org.kde.konsole com.raggesilver.BlackBox kitty Alacritty org.wezfurlong.wezterm com.mitchellh.ghostty tilix com.gexperts.Tilix terminator"),
        ("kite-text", "org.gnome.TextEditor org.gnome.gedit org.kde.kate org.kde.kwrite kate kwrite gedit xed"), ("kite-calc", "org.gnome.Calculator org.kde.kcalc kcalc io.github.Qalculate qalculate gnome-calculator"),
        ("kite-preview", "org.gnome.Loupe org.gnome.eog org.kde.gwenview gwenview eog org.nomacs.ImageLounge nomacs com.xnview.XnViewMP"), ("kite-pdf", "org.gnome.Papers org.gnome.Evince org.kde.okular okular evince com.github.jeromerobert.pdfarranger"),
        ("kite-camera", "org.gnome.Snapshot org.gnome.Cheese cheese org.kde.kamoso hu.irl.cameractrls"), ("kite-video", "org.gnome.Showtime org.gnome.Totem totem org.kde.haruna io.github.diegopvlk.Cine smplayer"),
        ("kite-music", "org.gnome.Music org.gnome.Rhythmbox3 rhythmbox org.kde.elisa org.gnome.Decibels io.bassi.Amberol com.github.taiko2k.tauonmb"),
        ("kite-screenshot", "org.flameshot.Flameshot flameshot org.kde.spectacle spectacle"), ("kite-tasks", "org.gnome.SystemMonitor org.kde.plasma-systemmonitor htop btop"),
        ("kite-resources", "io.missioncenter.MissionCenter net.nokyan.Resources com.leinardi.gwe"), ("kite-calendar", "org.gnome.Calendar org.kde.korganizer"), ("kite-clock", "org.gnome.clocks org.kde.kclock"),
        ("kite-maps", "org.gnome.Maps org.kde.marble marble"), ("kite-weather", "org.gnome.Weather org.kde.kweather io.github.amit9838.mousam"), ("kite-contacts", "org.gnome.Contacts"),
        ("accessories-character-map", "org.gnome.Characters org.kde.kcharselect gucharmap"), ("preferences-desktop-font", "org.gnome.font-viewer org.gnome.FontManager font-manager"),
        ("utilities-log-viewer", "org.gnome.Logs org.kde.ksystemlog"), ("kite-recorder", "org.gnome.SoundRecorder org.kde.krecorder"), ("internet-mail", "org.gnome.Geary geary org.gnome.Evolution evolution org.kde.kmail2 me.proton.Mail proton-mail"),
        ("web-browser", "org.gnome.Epiphany org.kde.falkon epiphany falkon one.ablaze.floorp floorp"), ("kite-virtual-machines", "org.gnome.Boxes gnome-boxes org.quickemu_project.quickemu"), ("preferences-desktop-remote-desktop", "org.remmina.Remmina remmina org.gnome.Connections org.kde.krdc com.parsecgaming.parsec"),
        ("kite-disks", "org.gnome.DiskUtility gnome-disks gparted org.kde.partitionmanager"), ("preferences-system-storage", "org.gnome.baobab baobab org.kde.filelight filelight qdirstat"), ("kite-cleanup", "org.bleachbit.BleachBit bleachbit com.github.qarmin.czkawka stacer"),
        ("kite-backup", "timeshift org.gnome.DejaDup deja-dup org.gnome.World.PikaBackup"), ("utilities-file-archiver", "org.gnome.FileRoller file-roller org.kde.ark ark io.github.peazip.PeaZip peazip engrampa 7zip"),
        ("kite-apps", "org.gnome.Software org.kde.discover plasmadiscover io.github.kolunmi.Bazaar io.github.flattool.Warehouse synaptic"), ("kite-settings", "org.gnome.Settings org.kde.systemsettings systemsettings org.gnome.tweaks org.gnome.Tweaks"),
        ("kite-recovery", "org.fedoraproject.MediaWriter com.system76.Popsicle io.gitlab.adhami3310.Impression usb-creator-gtk"), ("kite-notes", "com.vixalien.sticky org.kde.knotes org.gnome.Notes"), ("kite-todo", "org.gnome.Todo io.github.alainm23.planify com.todoist.Todoist"),
        ("kite-translate", "app.drey.Dialect org.kde.ktranslate"), ("kite-equaliser", "com.github.wwmm.easyeffects easyeffects me.timschneeberger.jdsp4linux"), ("kite-photo-editor", "com.github.PintaProject.Pinta pinta com.rawtherapee.RawTherapee rawtherapee"),
        ("kite-paint", "org.kde.kolourpaint com.github.maoschanz.drawing tuxpaint"), ("kite-3d-viewer", "com.bambulab.BambuStudio com.orcaslicer.OrcaSlicer com.prusa3d.PrusaSlicer com.ultimaker.cura"), ("kite-screen-recorder", "io.github.seadve.Kooha com.dec05eba.gpu_screen_recorder simplescreenrecorder"),
        ("kite-downloads", "org.jdownloader.JDownloader jdownloader org.nickvision.tubeconverter com.github.unrud.VideoDownloader"), ("internet-news-reader", "io.gitlab.news_flash.NewsFlash org.kde.akregator"), ("kite-finance", "org.gnucash.GnuCash gnucash-icon gnucash fr.free.Homebank homebank"),
        ("kite-books", "com.bilingify.readest com.github.johnfactotum.Foliate"), ("kite-colour-picker", "nl.hjdskes.gcolor3 org.kde.kcolorchooser"), ("kite-vault", "org.cryptomator.Cryptomator cryptomator org.kde.kwalletmanager org.gnome.seahorse.Application seahorse"),
        ("preferences-system-network-vpn", "org.mozilla.vpn com.expressvpn.ExpressVPN com.keepsolid.VpnUnlimited"), ("fwupd", "org.gnome.Firmware org.gnome.Firmware.Updater"), ("preferences-desktop-keyboard", "org.fcitx.Fcitx5 fcitx"),
        ("kite-diagram", "io.github.phase1geo.minder org.kde.umbrello dia"), ("kite-assistant", "ai.lmstudio.lm-studio com.jeffser.Alpaca"), ("kite-database", "com.mysql.Workbench mysql-workbench org.sqlitebrowser.sqlitebrowser sqlitebrowser pgadmin4")):
    also(_t, _n)
brand("org.gnome.SimpleScan simple-scan", "grey", [
    behind(_lid, (30, 30, 77, 55), tone="slate", pale=0.1), gap(rrect(28, 51, 52, 25, 8), _lid), front(rrect(28, 51, 52, 25, 8), (28, 51, 80, 76)), lit(line(37.5, 63.5, 61, 63.5, 4.4), (35, 61, 64, 66)), light((70.5, 63.5))])
brand("yad", "blue", [front(rrect(28, 31, 52, 46, 8), CARD_BOX), white(line(37, 44, 71, 44, 4.2) + line(37, 54, 58, 54, 4.2) + rrect(56, 61.5, 16, 8.5, 4))])

# web apps: brands that are mostly used in the browser
brand("youtube", ("#FF5A50", "#D01525"), [front(rrect(27, 34.5, 54, 39, 11), (27, 34, 81, 74)), white(rpoly([(47.5, 44), (47.5, 64), (65.5, 54)], 2.6))])
brand("youtube-music", ("#FF5A50", "#D01525"), on_disc(white(ring(54, 54, 17.5, 3.4)), white(rpoly([(48.5, 44.5), (48.5, 63.5), (65, 54)], 2.4))))
brand("gmail", "red", [white(rrect(28, 34, 52, 41, 6)), front(rrect(28, 38, 9.5, 37, 4), (28, 38, 38, 75), tone="blue"), front(rrect(70.5, 38, 9.5, 37, 4), (70, 38, 80, 75), tone="green"),
      front(rpoly([(28, 37), (34, 33), (54, 49), (74, 33), (80, 37), (80, 45), (54, 65), (28, 45)], [3, 3, 1, 3, 3, 2, 2, 2]), (28, 33, 80, 65))])
brand("google-calendar", "blue", [front(rrect(28, 28, 52, 52, 8)), white(rrect(37, 37, 34, 34, 3)), front(line(48, 47, 48, 62, 4.2) + line(44.5, 49, 48, 47, 4.2) + line(60, 47, 60, 62, 4.2) + line(56.5, 49, 60, 47, 4.2), cast=False), front(rrect(71, 37, 9, 34, 0), tone="amber", cast=False), front("M37 71H71V80H36A8 8 0 0 1 28 72V71Z", tone="green", cast=False)])
brand("google-drive", "green", [front(rpoly([(46, 30), (62, 30), (38, 72), (30, 58)], [3, 3, 3, 4]), (30, 30, 62, 72)), front(rpoly([(47, 30), (62, 30), (80, 60), (64.5, 60)], [1, 4, 3, 1]), (47, 30, 80, 60), tone="amber"), front(rpoly([(46.5, 62), (80, 62), (71.5, 76), (38, 76)], [1, 3, 4, 3]), (38, 62, 80, 76), tone="blue")])
for _name, _like in (("google-docs", "blue"), ("google-sheets", "green"), ("google-slides", "amber")):
    brand(_name, _like, [front(_lo_page, (31, 28, 77, 80)), behind("M60 28L77 45H66A6 6 0 0 1 60 39Z", (60, 28, 77, 45), pale=0.6, cast=False),
          white({"google-docs": line(41, 52, 67, 52, 4) + line(41, 60.5, 67, 60.5, 4) + line(41, 69, 57, 69, 4), "google-sheets": box(40, 50, 28, 22, 3, 3.6) + line(40, 61, 68, 61, 3.4) + line(54, 50, 54, 72, 3.4),
                 "google-slides": box(40, 52, 28, 18, 3, 4)}[_name])])
brand("google-keep", "amber", [front(SQUARE, (29, 29, 79, 79)), white("M54 36.5A12.5 12.5 0 0 0 47 59.4V63H61V59.4A12.5 12.5 0 0 0 54 36.5Z" + rrect(47.5, 66, 13, 5, 2.4))])
brand("google-photos", "blue", [front(f"M{pt(54, 54)}V28A13 13 0 0 1 54 54Z", (54, 28, 67, 54), tone="red"), front("M54 54H80A13 13 0 0 1 54 54Z", (54, 54, 80, 67)), front("M54 54V80A13 13 0 0 1 54 54Z", (41, 54, 54, 80), tone="green"), front("M54 54H28A13 13 0 0 1 54 54Z", (28, 41, 54, 54), tone="amber")])
brand("google-maps", "green", [front(_pin.replace("54 70", "54 80"), (39, 28, 69, 80)), white(circle(54, 43.5, 5.8)), front("M54 43.5L65 33A15 15 0 0 0 42 34.5Z", (42, 28, 66, 44), tone="blue", cast=False, opacity=0.9), white(circle(54, 43.5, 5.8))])
brand("outlook ms-outlook", ("#4FA8F5", "#1450B0"), [behind(rrect(42, 32, 38, 42, 7), (42, 32, 80, 74), pale=0.35), white(pline([(42, 49), (61, 61), (80, 49)], 3.4), clip=rrect(42, 32, 38, 42, 7)), white(rrect(25.5, 40.5, 33, 33, 8)), front(rrect(28, 43, 28, 28, 6), (28, 43, 56, 71)), white(ring(42, 57, 6.4, 4))])
brand("chatgpt com.openai.ChatGPT", ("#5C6170", "#1E2027"), on_disc(white("".join(arc(*polar(54, 54, 7.6, a), 8.6, a - 100, a + 60, 3.4) for a in range(0, 360, 60)))))
brand("claude com.anthropic.Claude claude-desktop", ("#E89A78", "#C2573A"), on_square(white("".join(line(*polar(54, 54, 3, a), *polar(54, 54, 17 - (i % 2) * 2.4, a), 4) for i, a in enumerate(range(0, 360, 30))))))
brand("gemini", ("#5AA0F7", "#8A5BE0"), [front(spark(54, 54, 28, 0.26))])
brand("instagram", ("#FBA944", "#A531B8"), [front(SQUARE, (79, 79, 29, 29)), white(box(38.5, 38.5, 31, 31, 9, 4) + ring(54, 54, 7, 4) + circle(62.7, 45.3, 2.2))])
brand("facebook", ("#5A95F7", "#1F55D0"), on_disc(white("M58.5 80V60H65.5L67 52H58.5V47.5C58.5 44.5 60 43 63 43H67.5V36C66 35.6 63.5 35.3 61 35.3C54.5 35.3 50.5 39.3 50.5 46.5V52H43V60H50.5V80Z", clip=DISC)))
brand("messenger", ("#4FA5FF", "#A044E8"), [front(ellipse(54, 52, 26, 24) + rpoly([(38, 80.5), (37, 64), (52, 74)], 2), joined=True), white(pline([(40, 58.5), (49.5, 47.5), (57, 54.5), (68, 45)], 5.6))])
brand("x-twitter twitter", ("#5C6170", "#1B1D23"), on_square(white(letters("X", w=21, h=23, sw=6))))
brand("linkedin", ("#4F9AE5", "#1450A0"), on_square(white(circle(42.5, 42.5, 3.8) + line(42.5, 51, 42.5, 66, 6) + line(53, 51, 53, 66, 6) + arc(60.5, 57, 6, -60, 90, 6) + line(66.5, 57, 66.5, 66, 6))))
brand("netflix", ("#3A3D47", "#14151A"), on_square(front(letters("N", w=17, h=30, sw=7), (45, 38, 63, 70), tone="red", cast=False)))
brand("reddit", ("#FF8A50", "#E0401C"), on_disc(white(ellipse(54, 58, 17, 12) + circle(38, 51, 4.4) + circle(70, 51, 4.4) + line(54, 46, 57, 37, 2.8) + circle(64.5, 38, 3.6) + line(57, 37, 64, 38, 2.6)), front(circle(47.5, 56, 3) + circle(60.5, 56, 3) + arc(54, 57, 8, 135, 225, 2.6), cast=False)))
brand("jira", ("#5A9BFF", "#1746C0"), [front(rhomb(54, 54, 56, 56, 5)), white(rhomb(54, 54, 18, 18, 1.5)), white(pline([(54, 30), (67, 43), (54, 54)], 2.6) + pline([(54, 78), (41, 65), (54, 54)], 2.6), 0.6)])
brand("trello", ("#5AA3F7", "#1A58C0"), on_square(white(rrect(37, 37, 14.5, 33, 3.4) + rrect(56.5, 37, 14.5, 21, 3.4))))
brand("bitbucket", ("#5A9BFF", "#1746C0"), [front(rpoly([(28, 32), (80, 32), (73, 77), (35, 77)], [4, 4, 5, 5]), (28, 32, 80, 77)), white(rpoly([(44, 45), (64, 45), (61, 64), (47, 64)], 2))])

# installed web apps: Chromium names the icon after the app's ID, a hash of its address
for _id, _app in (
        ("cinhimbnkkaeohfgghhklpknlkffjgod", "youtube-music"), ("agimnkijcaahngcdmfeangaknmldooml", "youtube"), ("hnpfjngllnobngcgfapefoaidbinmjnm", "whatsapp"),
        ("fmgjjmmmlfnkbppncabfkddbjimcfncm", "gmail"), ("kjbdgfilnfhdoflbpgamdcdgpehopbep", "google-calendar"), ("aghbiahbpaijignceidepookljebhfak", "google-drive"),
        ("mpnpojknpmmopombnjdcgaaiekajbnjb", "google-docs"), ("fhihpiojkbmbpdjeoajapmgkhlnakfjf", "google-sheets"), ("kefjledonklijopmnomlcbpllchaibag", "google-slides"),
        ("eilembjdkfgodjkcjnpgpaenohkicgjd", "google-keep"), ("ncmjhecbjeaamljdfahankockkkdmedg", "google-photos"), ("mnhkaebcjjhencmpkapnbdaogjamfbcj", "google-maps"),
        ("faolnafnngnfdaknnbpnkhgohbobgegn", "outlook"), ("pkooggnaalmfkidjmlhoelhdllpphaga", "outlook"), ("pjibgclleladliembfgfagdaldikeohf", "spotify"),
        ("cadlkienfkclaiaibeoongdcgmdikeeg", "chatgpt"), ("fmpnliohjhemenmnlpbfagaolkdacoja", "claude"), ("akpamiohjfcnimfljfndmaldlcfphjmp", "instagram")):
    also(_app, f"brave-{_id}-Default chrome-{_id}-Default")


# ───────────────────────────── writing the theme ─────────────────────────────

def index_theme():
    used = sorted({d for d, _ in FILES} | {d for d, _ in ALIASES})
    out = ["[Icon Theme]", f"Name={THEME}", "Comment=The KiteOS icon theme: the family look of the KiteOS apps",
           f"Inherits={INHERITS}", "Example=folder", "Directories=" + ",".join(used), ""]
    for d in used:
        ctx, size, smallest = DIRS[d]
        out += [f"[{d}]", f"Context={ctx}", f"Size={size}", f"MinSize={smallest}", f"MaxSize={MAX_SIZE}",
                "Type=Scalable", ""]
    return "\n".join(out)


def resolve(key):
    seen = set()
    while key in ALIASES:
        assert key not in seen, key
        seen.add(key)
        key = ALIASES[key]
    assert key in FILES, f"alias to a missing icon: {key}"
    return key


def names():
    """Every "directory/name" the theme provides (pictures and aliases)."""
    return sorted(f"{d}/{n}" for d, n in list(FILES) + list(ALIASES))


def write_theme(target, copies=False):
    wanted = {"index.theme"}
    os.makedirs(target, exist_ok=True)

    def put(rel, text):
        path = os.path.join(target, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.islink(path):
            os.unlink(path)
        if os.path.isfile(path):
            with open(path, encoding="utf-8", newline="") as fh:
                if fh.read() == text:
                    return
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)

    put("index.theme", index_theme())
    for (d, n), svg in sorted(FILES.items()):
        rel = f"{d}/{n}.svg"
        wanted.add(rel)
        put(rel, svg)
    fell_back = 0
    for (d, n) in sorted(ALIASES):
        td, tn = resolve((d, n))
        rel = f"{d}/{n}.svg"
        wanted.add(rel)
        if not copies:
            path = os.path.join(target, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            link = f"{tn}.svg" if td == d else os.path.relpath(f"{td}/{tn}.svg", d).replace(os.sep, "/")
            try:
                if os.path.lexists(path):
                    os.unlink(path)
                os.symlink(link, path)
                continue
            except OSError:
                fell_back += 1
        put(rel, FILES[(td, tn)])
    if fell_back:
        print(f"note: {fell_back} aliases written as copies (no symlinks here)", file=sys.stderr)
    # Take away pictures an earlier run drew and this one does not.
    for root, _dirs, files in os.walk(target, topdown=False):
        for name in files:
            rel = os.path.relpath(os.path.join(root, name), target).replace(os.sep, "/")
            if rel not in wanted and (name.endswith(".svg") or name == "index.theme"):
                os.unlink(os.path.join(root, name))
        if root != target and not os.listdir(root):
            os.rmdir(root)
    return len(FILES), len(ALIASES)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Write the KiteOS icon theme into a directory.")
    ap.add_argument("target", nargs="?", help="the theme directory, for example .../usr/share/icons/KiteOS")
    ap.add_argument("--copies", action="store_true", help="write aliases as copies, not symlinks")
    ap.add_argument("--list", action="store_true", help="print every icon name and write nothing")
    args = ap.parse_args(argv)
    if args.list:
        print("\n".join(names()))
        return 0
    if not args.target:
        ap.error("the target directory is missing")
    drawn, aliased = write_theme(args.target, args.copies)
    print(f"{THEME}: {drawn} icons and {aliased} aliases in {args.target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
