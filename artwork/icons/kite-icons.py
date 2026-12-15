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

The look is a calm work-desktop set (owner, 2026-12-01: "more professional than
playful"), keeping the hues and objects of his Android app family (files-android,
docs/design/icon-2026-11/icons.py) but not its white-circle badges: every app
icon is the object itself (folder, terminal window, page, calculator, gear ...)
in two or three flat layers, each a gentle vertical gradient of one hue with the
Files folder's pop (pop(): lighter and warmer at the top, richer at the bottom,
never brown; a soft white band along the top of each main surface; owner,
2026-12-02), small corner radii and a faint contact shadow about 1 px deep. Places are the
Files folder with a sign in a darker amber; file types are a white page with a
thin outline, a folded corner and ONE coloured sign; devices are slate objects.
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
        band=None):
    """One shape. band: the soft white highlight along the top of a pop() surface;
    None leaves it to coloured_svg() (main layers get it), False keeps it off."""
    return {"d": d, "fill": fill, "opacity": opacity, "transform": transform, "clip": clip,
            "stroke": stroke, "sw": sw, "evenodd": evenodd, "cast": cast, "band": band}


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
    _, x1, y1, x2, y2, c1, c2 = fill
    c1, c2 = vivid(c1), vivid(c2)
    defs["out"].append(f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="{f(x1)}" y1="{f(y1)}" '
                       f'x2="{f(x2)}" y2="{f(y2)}"><stop offset="0" stop-color="{c1}"/>'
                       f'<stop offset="1" stop-color="{c2}"/></linearGradient>')
    return f"url(#{gid})"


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
        cid = f"c{defs['clips']}"
        defs["clips"] += 1
        defs["out"].append(f'<clipPath id="{cid}"><path d="{s["clip"]}"/></clipPath>')
        attrs += f' clip-path="url(#{cid})"'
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
    coloured("scalable/apps", name, shapes, offset=offset)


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

AMBER = "#E9A23B"
AMBER_FRONT = "#F2B54E"
AMBER_SIGN = "#B5700F"
SLATE = "#3B4252"
GREY = "#7C8799"
BLUE = "#3D7BD9"
GREEN = "#2E9E63"
RED = "#D64545"
VIOLET = "#6B5BD6"
TEAL = "#1E9C8B"
CORAL = "#D9644F"
ORANGE = "#D9762E"
INDIGO = "#4F5BD5"

# Apps -------------------------------------------------------------------
# The folder, drawn the Fluent way (owner, 2026-12-02: the flat box with a brown
# base read as weird): a back panel with a clear tab, a sheet of paper peeking out,
# and a lighter front panel over it with a soft highlight along its top edge. Its
# gradients are fixed and gentle (they do not follow VIVIDNESS), so the front never
# turns brown at the bottom.
FOLDER_BACK = rpoly([(29, 30), (47, 30), (52.5, 35.5), (79, 35.5), (79, 76), (29, 76)], [3, 2, 2, 3, 3.5, 3.5])
FOLDER_FRONT = rrect(29, 44, 50, 32, 3.5)
FOLDER_BACK_FILL = lg(0, 30, 0, 76, "#ECA83C", "#D98E22")
FOLDER_FRONT_FILL = lg(0, 44, 0, 76, "#FFCD57", "#F3AC2C")


def folder_shapes(front=FOLDER_FRONT, papers=True):
    out = [shp(FOLDER_BACK, FOLDER_BACK_FILL, cast=True)]
    if papers:
        out += [shp(rrect(34, 37.5, 40, 16, 1.5), "#E6ECF3", cast=False),
                shp(rrect(32.5, 40, 43, 14, 1.5), PAPER, cast=False)]
    out += [shp(front, FOLDER_FRONT_FILL, cast=True),
            shp(rrect(20, 40, 70, 6.2, 0), "#FFFFFF", 0.35, clip=front, cast=False)]
    return out


app("kite-files", folder_shapes())
_win = rrect(27, 31, 54, 46, 4)
app("kite-terminal", [
    shp(_win, hue(SLATE, 31, 77)),
    shp(rrect(27, 31, 54, 8, 0), mix("#4D5568", "#FFFFFF", 0.06 * VIVIDNESS), clip=_win, cast=False),
    shp(circle(32.5, 35, 1.4) + circle(37, 35, 1.4) + circle(41.5, 35, 1.4), "#8A93A6", cast=False),
    shp(pline([(36, 50), (42.5, 56.5), (36, 63)], 3.6) + line(47, 63, 60, 63, 3.6), "#E6EAF0", cast=False)])
_page = rpoly([(34, 27), (63, 27), (75, 39), (75, 81), (34, 81)], [3, 1, 1, 3, 3])
app("kite-text", [
    shp(_page, lg(0, 27, 0, 81, PAPER, PAPER2), stroke=LINE, sw=1.2, cast=True),
    shp(rpoly([(63, 27), (75, 39), (65, 39), (63, 37)], [0.5, 0.5, 2, 2]), LIGHT, stroke=LINE, sw=1.2),
    shp(line(41.5, 48, 67.5, 48, 3.2) + line(41.5, 56, 67.5, 56, 3.2) + line(41.5, 64, 67.5, 64, 3.2)
        + line(41.5, 72, 58, 72, 3.2), BLUE)])
app("kite-calc", [
    shp(rrect(33, 27, 42, 54, 4), hue(GREEN, 27, 81)),
    shp(rrect(38, 32, 32, 12, 2), "#E3F3EA", cast=False),
    shp(line(57, 38, 65, 38, 2.4), GREEN, cast=False),
    shp("".join(rrect(x, y, 8, 6.5, 1.5) for x in (38, 50, 62) for y in (50, 59.5, 69)), W_, 0.92, cast=False)])
app("kite-screenshot", [
    shp("".join(rline(rotp([(30, 40), (30, 30), (40, 30)], a, (54, 54)), 2.5, 4.4) for a in (0, 90, 180, 270)),
        hue(BLUE, 28, 80)),
    shp(rrect(38, 41, 32, 26, 3), hue(mix(BLUE, "#FFFFFF", 0.55), 41, 67), cast=True),
    shp(circle(54, 54, 7), W_, 0.9, cast=False),
    shp(circle(54, 54, 4.2), BLUE, cast=False)])
app("kite-settings", [
    shp(gear(54, 54, 25, 19.5, 8, 8, top=0.32, root=0.6, r=1.2, turn=22.5), hue(GREY, 29, 79))])
app("kite-tasks", [
    shp(rrect(49, 66, 10, 9, 0) + rrect(40, 74, 28, 4.5, 2), hue("#8A93A6", 66, 79)),
    shp(rrect(26, 28, 56, 40, 3.5), hue(SLATE, 28, 68)),
    shp(rrect(29.5, 31.5, 49, 33, 1.5), W_, cast=False),
    shp(pline([(34, 50), (42, 50), (46.5, 40.5), (54, 59.5), (58.5, 47), (64, 50), (74, 50)], 3), RED, cast=False)])
app("kite-apps", [
    shp(arc(54, 44.5, 9.5, -90, 90, 4), hue(INDIGO, 33, 46, back=True)),
    shp(rpoly([(31, 44), (77, 44), (74, 80), (34, 80)], [2.5, 2.5, 3.5, 3.5]), hue(INDIGO, 44, 80)),
    shp(line(54, 53, 54, 70, 4) + pline([(47.5, 63.5), (54, 70), (60.5, 63.5)], 4), W_, cast=False)])
app("kite-drivers", [
    shp("".join(line(*a, *b, 3.4) for v in (45, 54, 63)
                for a, b in (((v, 28.5), (v, 36)), ((v, 72), (v, 79.5)), ((28.5, v), (36, v)), ((72, v), (79.5, v)))),
        hue("#9AA3B2", 28, 80)),
    shp(rrect(34, 34, 40, 40, 4), hue(SLATE, 34, 74)),
    shp(rrect(44, 44, 20, 20, 2.5), hue(ORANGE, 44, 64), cast=False)])
app("kite-lock", [
    shp(arc(54, 43.5, 11, -90, 90, 5) + line(43, 43.5, 43, 51, 5) + line(65, 43.5, 65, 51, 5),
        hue("#9AA3B2", 30, 52)),
    shp(rrect(32, 49, 44, 32, 4), hue(VIOLET, 49, 81)),
    shp(circle(54, 62, 4) + rrect(52.2, 62.5, 3.6, 9, 1.8), W_, cast=False)], (0, -1.5))
app("kite-power", [
    shp(rrect(28, 28, 52, 52, 4), hue("#F4F5F7", 28, 80), stroke=LINE, sw=1.2, cast=True),
    shp(arc(54, 56, 14, 40, 320, 5) + line(54, 37, 54, 54, 5), RED, cast=False)])
app("kite-login-settings", [
    shp(rrect(28, 28, 52, 52, 4), hue("#F4F5F7", 28, 80), stroke=LINE, sw=1.2, cast=True),
    shp(circle(54, 46, 8.5), hue(VIOLET, 37, 55), cast=False),
    shp("M38.5,74.5 H69.5 C70.8,74.5 71.7,73.3 71.3,72 C69.3,64.6 62.4,59 54,59 C45.6,59 38.7,64.6 36.7,72 "
        "C36.3,73.3 37.2,74.5 38.5,74.5 Z", hue(VIOLET, 59, 75), cast=False)])
app("kite-generic", [
    shp(rrect(30, 30, 48, 48, 4), hue(GREY, 30, 78)),
    shp("".join(rrect(x, y, 13, 13, 2) for x in (38, 57) for y in (38, 57)), W_, 0.9, cast=False)])
# Preview (kite-preview, 2026-12-03: pictures and PDFs in one app): the Text
# Editor's white page, its corner folded, standing behind the old Images print
# in coral, so it reads as "a picture and a document" down to 16 px. The old
# name kite-images, and image-viewer, are now this picture.
_pv_page = rpoly([(44, 26), (69, 26), (80, 37), (80, 72), (44, 72)], [3, 1, 1, 3, 3])
_pv_photo = rrect(28, 46, 42, 34, 4)
app("kite-preview", [
    shp(_pv_page, lg(0, 26, 0, 72, PAPER, PAPER2), stroke=LINE, sw=1.2, cast=True),
    shp(rpoly([(69, 26), (80, 37), (71, 37), (69, 35)], [0.5, 0.5, 2, 2]), LIGHT, stroke=LINE, sw=1.2),
    shp(line(50, 34, 63, 34, 3) + line(50, 41, 74, 41, 3), BLUE, cast=False),
    shp(_pv_photo, hue(CORAL, 46, 80)),
    shp("M26,82 L26,74 L39,63 L49,71 L54,67 L72,80 L72,82 Z", W_, 0.85, clip=_pv_photo, cast=False),
    shp(circle(58, 55, 3.8), "#F6D9A8", cast=False)])
app("kite-weather", [
    shp(circle(44.5, 44, 11), hue("#E9A93B", 33, 55)),
    shp(circle(46, 63, 9.5) + circle(59.5, 56, 12.5) + circle(71, 63, 9.5) + rrect(46, 59, 25, 13.5, 0),
        hue("#6E9FE0", 43.5, 72.5))], (0, -1))
_mv = hue(VIOLET, 31, 75)
app("kite-music", [
    shp(ellipse(41, 67, 7.2, 5.6, -20) + ellipse(67, 62, 7.2, 5.6, -20)
        + rrect(43.4, 40, 4, 25, 1) + rrect(69.4, 35, 4, 25, 1)
        + rpoly([(43.4, 38.5), (73.4, 32.3), (73.4, 41), (43.4, 47.2)], 1.2), _mv)], (0, 0.5))
FRAME = rrect(27, 32, 54, 44, 4)
app("kite-video", [
    shp(FRAME, hue(TEAL, 32, 76)),
    shp("".join(rrect(x, y, 5, 4, 1) for x in (32.5, 42, 51.5, 61, 70.5) for y in (35.5, 68.5)), W_, 0.85,
        cast=False),
    shp(qpoly([(48.5, 46), (48.5, 62), (62, 54)], 2), W_, cast=False)])

# Camera (kite-camera, 2026-12-03): a slate camera body (the Terminal's calm
# slate, not the graphite of the device icon) with a light lens rim, blue
# glass and a small red light, so it reads as "a camera that records" down
# to 16 px. Its symbolic set: the shutter bar's timer and camera switch, and
# the no-camera page's crossed-out camera.
_cam_body = rpoly([(41, 38), (45, 31), (63, 31), (67, 38)], 1.6) + rrect(24, 37, 60, 41, 5)
app("kite-camera", [
    shp(_cam_body, hue(SLATE, 31, 78)),
    shp(circle(54, 58, 15.5), LIGHT, cast=False),
    shp(circle(54, 58, 11.5), lg(0, 46.5, 0, 69.5, "#7FB0EE", "#3F63CC"), cast=False),
    shp(circle(54, 58, 5), "#2A3A7A", 0.55, cast=False),
    shp(circle(49.5, 53.5, 2.6), W_, 0.75, cast=False),
    shp(circle(75, 44.5, 2.4), RED, cast=False)])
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
    + [shp(rline([(33, 62), (33, 76), (75, 76), (75, 62)], 3, 5), hue(SLATE, 60, 79))])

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
alias("scalable/apps/kite-screenshot", "applets-screenshooter", "org.xfce.screenshooter")
alias("scalable/apps/kite-preview", "kite-images", "image-viewer", "org.xfce.ristretto")
alias("scalable/apps/kite-video", "multimedia-video-player")
alias("scalable/apps/kite-music", "multimedia-audio-player")
alias("scalable/apps/kite-generic", "application-default-icon", "application-x-executable-app")
alias("scalable/apps/kite-lock", "system-lock-screen")
alias("scalable/apps/kite-power", "system-shutdown", "system-log-out")
alias("scalable/apps/kite-login-settings", "preferences-system-login")
alias("scalable/apps/kiteos-install", "calamares", "system-installer")


# places: the Files folder with a sign in a darker tone of the folder ---------
def place(name, sign=None, shapes=None):
    shapes = shapes or folder_shapes()
    if sign:
        shapes = shapes + [shp(sign, AMBER_SIGN, 0.78, cast=False)]
    coloured("scalable/places", name, shapes)


SW = 2.6                         # weight of the signs on a folder
SY = 60.5                        # middle of the folder's front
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
place("folder-open", shapes=folder_shapes(
    front=rpoly([(35, 47), (80.5, 47), (76, 76), (29, 76)], [3, 3, 3.5, 3.5])))

_bin = hue("#8A93A6", 30, 81)
_bin_body = rpoly([(35.5, 45), (72.5, 45), (69.5, 80.5), (38.5, 80.5)], [1.5, 1.5, 3, 3])
_ribs = shp(line(46.5, 53, 47.2, 72.5, 2.6) + line(54, 53, 54, 72.5, 2.6) + line(61.5, 53, 60.8, 72.5, 2.6),
            W_, 0.55, cast=False)
place("user-trash", shapes=[
    shp(_bin_body, _bin), _ribs,
    shp(rrect(31, 37.5, 46, 6.5, 2) + rline([(47, 38), (47, 32.5), (61, 32.5), (61, 38)], 1.5, 3), _bin)])
place("user-trash-full", shapes=[
    shp(rrect(39, 31, 17, 21, 1.5), LIGHT, transform="rotate(-10 47 42)", cast=True),
    shp(rrect(51, 28, 17, 23, 1.5), PAPER, stroke=LINE, sw=0.8, transform="rotate(8 60 40)", cast=True),
    shp(_bin_body, _bin), _ribs,
    shp(rrect(31, 40.5, 46, 6.5, 2), _bin)])
coloured("scalable/places", "start-here", kite_mark(54, 54, 76))
alias("scalable/places/folder", "folder-drag-accept", "mimetypes/inode-directory")
alias("scalable/places/folder-download", "folder-downloads")
alias("scalable/places/folder-publicshare", "folder-public")
alias("scalable/places/folder-remote", "folder-network")
alias("scalable/places/start-here", "distributor-logo", "debian-logo", "kiteos-logo")


# devices: plain slate objects ----------------------------------------------
SLATE_L = ("#9AA3B2", "#7C8799")
GRAPHITE = ("#4D5568", "#3B4252")
SCREEN = ("#6A9EE3", "#4A80D2")
METAL = ("#F3F5F8", "#CDD3DC")
GOLD = "#D3A445"
LED = GREEN


def g(cols, box_, back=False):
    """A device surface: the pair's middle tone as a pop() surface over the box's height."""
    _x1, y1, _x2, y2 = box_
    return pop(mix(cols[0], cols[1], 0.5), y1, y2, back)


def device(name, shapes, directory="scalable/devices"):
    coloured(directory, name, shapes)


device("computer", [
    shp(rrect(31, 30, 46, 33, 3), g(GRAPHITE, (31, 30, 77, 63))),
    shp(rrect(34, 33, 40, 27, 1.2), g(SCREEN, (34, 33, 74, 60)), cast=False),
    shp(rpoly([(26, 64.5), (82, 64.5), (80, 72), (28, 72)], [0.8, 0.8, 2.5, 2.5]), g(SLATE_L, (26, 64, 82, 72))),
    shp(rrect(48, 64.5, 12, 2, 1), "#1E2533", 0.3, cast=False)])
device("video-display", [
    shp(rrect(50, 66, 8, 9, 0) + rrect(40, 74, 28, 4.5, 2), g(SLATE_L, (40, 66, 68, 79))),
    shp(rrect(26, 29, 56, 38, 3), g(GRAPHITE, (26, 29, 82, 67))),
    shp(rrect(29, 32, 50, 32, 1.2), g(SCREEN, (29, 32, 79, 64)), cast=False)])
device("drive-harddisk", [
    shp(rrect(27, 40, 54, 28, 3.5), g(SLATE_L, (27, 40, 81, 68))),
    shp(rrect(27, 58, 54, 10, 0), "#1E2533", 0.16, clip=rrect(27, 40, 54, 28, 3.5), cast=False),
    shp(line(34, 49, 54, 49, 2.6), W_, 0.6, cast=False),
    shp(circle(72, 49.5, 2.4), LED, cast=False)])
device("drive-harddisk-solidstate", [
    shp(rrect(29, 36, 50, 36, 3), g(GRAPHITE, (29, 36, 79, 72))),
    shp(rrect(34, 41, 40, 15, 1.5), g(SCREEN, (34, 41, 74, 56)), cast=False),
    shp("".join(rrect(x, 62, 4, 5, 0.8) for x in (36, 42, 48, 54, 60, 66)), GOLD, cast=False)])
device("drive-removable-media", [
    shp(rrect(44.5, 25, 19, 15, 1.5), g(METAL, (44.5, 25, 63.5, 40))),
    shp(rrect(48.5, 29.5, 4, 4, 0.6) + rrect(55.5, 29.5, 4, 4, 0.6), "#5B6478", 0.7, cast=False),
    shp(rrect(40, 39, 28, 44, 4), g(GRAPHITE, (40, 39, 68, 83))),
    shp(rrect(46, 66, 16, 4, 2), g(SCREEN, (46, 66, 62, 70)), cast=False)])
device("media-flash", [
    shp(rpoly([(35, 27), (64, 27), (75, 38), (75, 81), (35, 81)], [3, 1.5, 1.5, 3, 3]), g(GRAPHITE, (35, 27, 75, 81))),
    shp("".join(rrect(x, 30.5, 4, 10, 1) for x in (41, 47, 53, 59)), GOLD, cast=False),
    shp(rrect(40, 56, 30, 19, 1.5), W_, 0.9, cast=False)])
device("media-optical", [
    shp(circle(54, 54, 26) + circle(54, 54, 4.2, hole=True), g(METAL, (28, 28, 80, 80)), stroke=LINE, sw=0.8),
    shp(f"M54 54L{pt(*polar(54, 54, 26, 20))}A26 26 0 0 1 {pt(*polar(54, 54, 26, 70))}Z", "#B9D3F2", 0.5, cast=False),
    shp(f"M54 54L{pt(*polar(54, 54, 26, 200))}A26 26 0 0 1 {pt(*polar(54, 54, 26, 250))}Z", "#D6CCF2", 0.5,
        cast=False),
    shp(ring(54, 54, 8, 4), "#AEB6C3", 0.8, cast=False)])
device("phone", [
    shp(rrect(38.5, 25, 31, 58, 4.5), g(GRAPHITE, (38.5, 25, 69.5, 83))),
    shp(rrect(41.5, 29, 25, 50, 2.5), g(SCREEN, (41.5, 29, 66.5, 79)), cast=False),
    shp(rrect(51, 30.5, 6, 2.2, 1.1), "#2A303D", cast=False)])
device("printer", [
    shp(rrect(37, 27, 34, 20, 1.2), lg(0, 27, 0, 47, PAPER, PAPER2), stroke=LINE, sw=0.8),
    shp(rrect(26, 43, 56, 26, 3.5), g(SLATE_L, (26, 43, 82, 69))),
    shp(rrect(34, 57, 40, 3, 1.5), "#1E2533", 0.35, cast=False),
    shp(rrect(37, 59, 34, 22, 1.2), lg(0, 59, 0, 81, PAPER, PAPER2), stroke=LINE, sw=0.8),
    shp(line(42, 66, 66, 66, 2) + line(42, 72, 58, 72, 2), "#9AA3B2", cast=False),
    shp(circle(74, 50, 1.8), LED, cast=False)])
device("camera-photo", [
    shp(rpoly([(42, 39), (46, 32), (62, 32), (66, 39)], 1.5) + rrect(25, 37, 58, 40, 4), g(GRAPHITE, (25, 32, 83, 77))),
    shp(circle(54, 57, 13), "#2A303D", cast=False),
    shp(circle(54, 57, 9.5), g(SCREEN, (44.5, 47.5, 63.5, 66.5)), cast=False),
    shp(circle(50.5, 53.5, 2.4), W_, 0.6, cast=False),
    shp(rrect(70, 42, 7, 4, 1.5), "#E8ECF1", cast=False)])
device("audio-headphones", [
    shp(arc(54, 57, 23, -90, 90, 5), g(SLATE_L, (31, 34, 77, 57))),
    shp(rrect(27, 52, 14, 27, 4) + rrect(67, 52, 14, 27, 4), g(GRAPHITE, (27, 52, 81, 79)))])
device("input-keyboard", [
    shp(rrect(22, 37, 64, 34, 3.5), g(SLATE_L, (22, 37, 86, 71))),
    shp("".join(rrect(28 + i * 8.5, 43 + j * 8, 6, 5.5, 1) for j in range(2) for i in range(6))
        + rrect(36.5, 59, 35, 5.5, 1), W_, 0.88, cast=False)])
device("input-mouse", [
    shp(rrect(38.5, 25, 31, 58, 15.5), g(SLATE_L, (38.5, 25, 69.5, 83))),
    shp(line(54, 27, 54, 46, 1.4), "#1E2533", 0.3, cast=False),
    shp(rrect(52, 33, 4, 10, 2), g(SCREEN, (52, 33, 56, 43)), cast=False)])
device("input-touchpad", [
    shp(rrect(25, 31, 58, 46, 3.5), g(SLATE_L, (25, 31, 83, 77))),
    shp(rrect(29.5, 35.5, 49, 37, 2), lg(0, 35.5, 0, 72.5, "#D5DBE3", "#BCC4D0"), cast=False),
    shp(line(29.5, 63, 78.5, 63, 1.4) + line(54, 63, 54, 72.5, 1.4), "#5B6478", 0.5, cast=False)])
device("network-wired", [
    shp(rrect(48, 66, 12, 18, 2.5), g(GRAPHITE, (48, 66, 60, 84))),
    shp(rrect(36, 32, 36, 36, 3.5), g(SLATE_L, (36, 32, 72, 68))),
    shp("".join(rrect(x, 37, 2.6, 9, 1) for x in (41.5, 46.5, 51.5, 56.5, 61.5, 66.5)), GOLD, cast=False),
    shp(rrect(46, 54, 16, 7, 1.5), "#1E2533", 0.25, cast=False)])
device("network-wireless", [
    shp(rrect(25, 59, 58, 20, 3.5), g(SLATE_L, (25, 59, 83, 79))),
    shp(circle(35, 69, 2) + circle(42, 69, 2), LED, cast=False),
    shp(line(70, 59, 74, 47, 3.2), g(SLATE_L, (70, 47, 74, 59))),
    shp(circle(54, 51, 3) + arc(54, 51.5, 10.5, -48, 48, 4) + arc(54, 51.5, 19, -46, 46, 4),
        g(SCREEN, (35, 32, 73, 55)))])
device("battery", [
    shp(rrect(22, 38, 59, 32, 4) + rrect(80, 47, 6.5, 14, 2), g(GRAPHITE, (22, 38, 86, 70))),
    shp(rrect(27, 43, 35, 22, 2), hue(GREEN, 43, 65), cast=False)])
device("network-server", [
    shp(rrect(29, 28, 50, 24, 3) + rrect(29, 56, 50, 24, 3), g(SLATE_L, (29, 28, 79, 80))),
    shp(circle(37, 40, 2.2) + circle(37, 68, 2.2), LED, cast=False),
    shp(line(55, 40, 70, 40, 2.6) + line(55, 68, 70, 68, 2.6), W_, 0.6, cast=False)], directory="scalable/places")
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
MIME_PAGE = rpoly([(12, 4), (39, 4), (52, 17), (52, 60), (12, 60)], [3, 1, 1, 3, 3])
MIME_FOLD = rpoly([(39, 4), (52, 17), (42, 17), (39, 14)], [0.4, 0.4, 2, 2])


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
alias("scalable/mimetypes/text-x-generic", "text-plain", "text-x-log", "text-markdown", "text-x-readme")
alias("scalable/mimetypes/text-x-script", "application-x-shellscript", "text-x-python", "text-x-python3",
      "text-x-csrc", "text-x-chdr", "text-x-c++src", "text-x-java", "text-x-makefile", "application-javascript",
      "text-css", "application-x-perl", "text-x-rust", "text-x-go")
alias("scalable/mimetypes/text-html", "application-xhtml+xml", "text-xml", "application-xml")
alias("scalable/mimetypes/x-office-document", "application-vnd.oasis.opendocument.text",
      "application-vnd.openxmlformats-officedocument.wordprocessingml.document", "application-msword",
      "application-rtf")
alias("scalable/mimetypes/x-office-spreadsheet", "application-vnd.oasis.opendocument.spreadsheet",
      "application-vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application-vnd.ms-excel", "text-csv")
alias("scalable/mimetypes/x-office-presentation", "application-vnd.oasis.opendocument.presentation",
      "application-vnd.openxmlformats-officedocument.presentationml.presentation", "application-vnd.ms-powerpoint")
alias("scalable/mimetypes/application-x-archive", "application-zip", "application-x-zip", "application-x-tar",
      "application-x-compressed-tar", "application-x-7z-compressed", "application-gzip", "application-x-bzip",
      "application-x-xz", "application-x-xz-compressed-tar", "application-x-rar", "application-zstd",
      "application-x-zstd-compressed-tar")
alias("scalable/mimetypes/application-vnd.debian.binary-package", "application-x-deb")
alias("scalable/mimetypes/application-x-executable", "application-x-sharedlib", "application-x-object")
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


def tile(directory, name, colour, glyph_name, k=2.1):
    coloured("scalable/" + directory, name, [shp(rrect(29, 29, 50, 50, 5), hue(colour, 29, 79)), glyph(glyph_name, k)])


def badge(directory, name, colour, marks, r=25, dark=False):
    """A round badge; marks are white (or dark slate) shapes in the 108-unit frame."""
    ink = SLATE if dark else W_
    coloured("scalable/" + directory, name, [shp(circle(54, 54, r), hue(colour, 54 - r, 54 + r))]
             + [m if isinstance(m, dict) else shp(m, ink, cast=False) for m in marks])


MK = 6.0                                   # weight of a mark on a badge
TILE_GREY = "#5B6478"

for _name, _colour, _glyph in (
        ("accessories-character-map", INDIGO, "insert-text"),
        ("accessories-dictionary", CORAL, "accessories-dictionary"),
        ("multimedia-volume-control", VIOLET, "audio-volume-high"),
        ("preferences-desktop-accessibility", BLUE, "preferences-desktop-accessibility"),
        ("preferences-desktop-font", INDIGO, "format-text-bold"),
        ("preferences-desktop-keyboard", TILE_GREY, "input-keyboard"),
        ("preferences-desktop-locale", TEAL, "folder-remote"),
        ("preferences-desktop-multimedia", VIOLET, "media-playback-start"),
        ("preferences-desktop-screensaver", INDIGO, "system-suspend"),
        ("preferences-desktop-theme", CORAL, "preferences-desktop-appearance"),
        ("preferences-desktop-wallpaper", TEAL, "folder-pictures"),
        ("system-software-update", GREEN, "software-update-available"),
        ("blueman", BLUE, "bluetooth-active"),
        ("fwupd", ORANGE, "preferences-system-drivers")):
    tile("apps", _name, _colour, _glyph)
for _name, _colour, _glyph in (
        ("applications-accessories", TEAL, "edit-cut"),
        ("applications-development", SLATE, "utilities-terminal"),
        ("applications-engineering", ORANGE, "applications-engineering"),
        ("applications-games", GREEN, "input-gaming"),
        ("applications-graphics", CORAL, "preferences-desktop-appearance"),
        ("applications-internet", BLUE, "folder-remote"),
        ("applications-multimedia", VIOLET, "media-playback-start"),
        ("applications-office", INDIGO, "folder-documents"),
        ("applications-other", GREY, "view-grid"),
        ("applications-science", TEAL, "applications-science"),
        ("applications-system", GREY, "applications-system"),
        ("applications-utilities", GREEN, "accessories-calculator"),
        ("preferences-desktop-peripherals", TILE_GREY, "input-mouse"),
        ("preferences-desktop-personal", VIOLET, "avatar-default"),
        ("preferences-other", GREY, "view-more-horizontal"),
        ("preferences-system-network", BLUE, "network-wireless-signal-excellent"),
        ("system-help", BLUE, "dialog-question")):
    tile("categories", _name, _colour, _glyph)
alias("scalable/apps/blueman", "blueman-device", "preferences-system-bluetooth")
alias("scalable/categories/system-help", "apps/help-browser")
alias("scalable/apps/kiteos-install", "install-debian")
alias("scalable/apps/kite-terminal", "org.xfce.terminal-settings")
alias("scalable/devices/network-wireless", "apps/nm-device-wireless")
alias("scalable/devices/printer", "apps/system-config-printer")

# dialogs and status
_q = polar(54, 45, 8.5, 150)
badge("status", "dialog-information", BLUE, [circle(54, 40, 3.8) + line(54, 51, 54, 68, MK)])
badge("status", "dialog-question", BLUE, [arc(54, 45, 8.5, -80, 150, MK) + line(*_q, 54, 59, MK) + circle(54, 68, 3.6)])
badge("status", "dialog-error", RED, [line(45, 45, 63, 63, MK) + line(63, 45, 45, 63, MK)])
coloured("scalable/status", "dialog-warning", [
    shp(rpoly([(54, 27), (81, 77), (27, 77)], [5, 4, 4]), hue("#E9A93B", 27, 77)),
    shp(line(54, 44, 54, 60, MK) + circle(54, 69, 3.6), SLATE, cast=False)])
badge("status", "dialog-password", TILE_GREY, [ring(45, 63, 7.5, 5) + line(50.5, 57.5, 67, 41, 5) + line(61.5, 46.5, 67, 52, 5)])
_shield = rpoly([(54, 27), (78, 35), (78, 55), (71, 68), (54, 81), (37, 68), (30, 55), (30, 35)], [3, 4, 4, 6, 4, 6, 4, 4])
for _name, _colour, _mark in (("security-high", GREEN, pline([(44, 54), (51.5, 61.5), (65, 47)], MK)),
                              ("security-medium", "#E0A030", line(44, 54, 64, 54, MK)),
                              ("security-low", RED, line(54, 42, 54, 58, MK) + circle(54, 67, 3.6))):
    coloured("scalable/status", _name, [shp(_shield, hue(_colour, 27, 81)), shp(_mark, W_, cast=False)])
# KiteOS Firewall (kite-firewall): the same shield, blue, with a brick wall
# (owner's pick of blue over orange, 2026-12-13). Here, not in kite-firewall,
# so App Centre shows it before the Firewall is installed.
_wall = "".join(rrect(x, y, w, 6, 1.3) for x, y, w in (
    (38.5, 40, 13.5), (54, 40, 15.5),
    (38.5, 48, 6.5), (47, 48, 14), (63, 48, 6.5),
    (41, 56, 11), (54, 56, 13)))
app("kite-firewall", [shp(_shield, hue(BLUE, 27, 81)), shp(_wall, W_, cast=False)])
_up = line(54, 67, 54, 42, MK) + pline([(44, 52), (54, 42), (64, 52)], MK)
badge("status", "software-update-available", BLUE, [_up])
badge("status", "software-update-urgent", RED, [_up])
badge("status", "image-loading", GREY, ["".join(circle(x, 54, 3.8) for x in (42, 54, 66))])
_pic2 = rrect(28, 32, 52, 44, 4)
coloured("scalable/status", "image-missing", [
    shp(_pic2, hue("#9AA3B2", 32, 76)),
    shp("M26,80 L26,70 L42,56 L54,67 L60,62 L82,78 L82,80 Z", W_, 0.7, clip=_pic2, cast=False),
    shp(line(36, 70, 72, 38, 5), RED, cast=False)])
_av = circle(54, 54, 26)
coloured("scalable/status", "avatar-default", [
    shp(_av, hue(mix(VIOLET, "#FFFFFF", 0.72), 28, 80)),
    shp(circle(54, 46, 9.5), hue(VIOLET, 36, 56), cast=False),
    shp("M32,84 C34,68 43,60 54,60 C65,60 74,68 76,84 Z", hue(VIOLET, 60, 84), clip=_av, cast=False)])
alias("scalable/status/dialog-error", "printer-error")

# emblems: small round badges
for _name, _colour, _glyph in (("emblem-default", GREEN, "object-select"), ("emblem-documents", BLUE, "folder-documents"),
                               ("emblem-downloads", BLUE, "folder-download"), ("emblem-favorite", RED, "emblem-favorite"),
                               ("emblem-mail", BLUE, "mail-message-new"), ("emblem-photos", CORAL, "folder-pictures"),
                               ("emblem-readonly", TILE_GREY, "changes-prevent"), ("emblem-shared", BLUE, "emblem-shared"),
                               ("emblem-synchronized", GREEN, "view-refresh"), ("emblem-system", TILE_GREY, "emblem-system")):
    badge("emblems", _name, _colour, [glyph(_glyph, 1.9)], r=26)
badge("emblems", "emblem-important", RED, [line(54, 41, 54, 59, MK) + circle(54, 68, 3.6)], r=26)
badge("emblems", "emblem-unreadable", RED, [line(41, 54, 67, 54, 7)], r=26)
badge("emblems", "emblem-symbolic-link", TILE_GREY, [line(44, 64, 64, 44, MK) + pline([(49, 44), (64, 44), (64, 59)], MK)],
      r=26)
alias("scalable/emblems/emblem-default", "emblem-ok", "emblem-checked")

# devices
device("audio-speakers", [
    shp(rrect(36, 25, 36, 58, 4), g(GRAPHITE, (36, 25, 72, 83))),
    shp(circle(54, 62, 11), "#2A303D", cast=False), shp(circle(54, 62, 6.5), g(SLATE_L, (47, 55, 61, 69)), cast=False),
    shp(circle(54, 38, 5), "#2A303D", cast=False)])
device("audio-input-microphone", [
    shp(arc(54, 47, 15, 90, 270, 4) + line(54, 62, 54, 75, 4) + rrect(42, 74, 24, 5, 2.5), g(GRAPHITE, (39, 47, 69, 79))),
    shp(rrect(44, 24, 20, 35, 10), g(SLATE_L, (44, 24, 64, 59))),
    shp(line(48, 34, 60, 34, 1.6) + line(48, 40, 60, 40, 1.6) + line(48, 46, 60, 46, 1.6), W_, 0.45, cast=False)])
device("input-gaming", [
    shp(rrect(24, 40, 60, 30, 15), g(SLATE_L, (24, 40, 84, 70))),
    shp(rrect(33, 53, 13, 4, 1) + rrect(37.5, 48.5, 4, 13, 1), W_, 0.9, cast=False),
    shp("".join(circle(x, y, 3) for x, y in ((69, 49), (75, 55), (63, 55), (69, 61))), W_, 0.9, cast=False)])
device("input-tablet", [
    shp(rrect(24, 32, 60, 44, 4), g(GRAPHITE, (24, 32, 84, 76))),
    shp(rrect(30, 38, 48, 32, 2), "#5B6478", cast=False),
    shp(line(60, 64, 80, 30, 4.5), g(SLATE_L, (60, 30, 80, 64)))])
device("media-floppy", [
    shp(rpoly([(28, 28), (74, 28), (80, 34), (80, 80), (28, 80)], [3, 2, 2, 3, 3]), g(GRAPHITE, (28, 28, 80, 80))),
    shp(rrect(40, 28, 28, 18, 1.5), g(METAL, (40, 28, 68, 46)), cast=False),
    shp(rrect(58, 31, 5, 12, 1), "#5B6478", cast=False),
    shp(rrect(36, 55, 36, 21, 2), W_, 0.92, cast=False)])
device("media-tape", [
    shp(rrect(24, 34, 60, 40, 4), g(GRAPHITE, (24, 34, 84, 74))),
    shp(rrect(30, 40, 48, 20, 2), W_, 0.9, cast=False),
    shp(circle(43, 50, 5.5) + circle(65, 50, 5.5), "#2A303D", cast=False),
    shp(rpoly([(36, 74), (40, 66), (68, 66), (72, 74)], 1.5), "#2A303D", cast=False)])
device("modem", [
    shp(line(72, 56, 72, 30, 3.4), g(GRAPHITE, (70, 30, 74, 56))),
    shp(rrect(26, 54, 56, 24, 4), g(SLATE_L, (26, 54, 82, 78))),
    shp("".join(circle(x, 66, 2.2) for x in (36, 44, 52)), LED, cast=False)])
device("scanner", [
    shp(rpoly([(24, 46), (84, 36), (84, 45), (24, 53)], 2), g(GRAPHITE, (24, 36, 84, 53))),
    shp(rrect(24, 52, 60, 26, 4), g(SLATE_L, (24, 52, 84, 78))),
    shp(rrect(32, 66, 44, 3, 1.5), g(SCREEN, (32, 66, 76, 69)), cast=False)])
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
alias("scalable/mimetypes/image-x-generic", "image-jpeg", "image-png", "image-gif", "image-webp", "image-heif",
      "image-svg+xml", "image-bmp", "image-tiff")
alias("scalable/mimetypes/audio-x-generic", "audio-mpeg", "audio-flac", "audio-x-vorbis+ogg", "audio-ogg", "audio-x-wav",
      "audio-x-flac", "audio-aac", "audio-mp4")
alias("scalable/mimetypes/video-x-generic", "video-mp4", "video-x-matroska", "video-webm", "video-quicktime",
      "video-x-msvideo")
alias("scalable/mimetypes/text-x-script", "text-javascript")
alias("scalable/mimetypes/application-x-archive", "application-vnd.rar")
alias("scalable/mimetypes/application-x-cd-image", "application-vnd.efi.iso")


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
