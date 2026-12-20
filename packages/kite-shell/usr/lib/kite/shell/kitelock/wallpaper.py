"""The pictures behind the lock and login screens.

Two pictures per screen size:

  sharp     the wallpaper scaled to cover the screen; the lock screen's large
            clock is shown over it, as on Windows 11
  acrylic   the same picture frosted, as Windows 11's acrylic: a real
            Gaussian blur, a luminosity layer that darkens a light picture
            just enough for white text (and lifts a black one a little), a
            touch more colour, and a very light monochrome noise so that the
            smooth gradients do not band. The sign-in sits on it.

The acrylic picture is made once per picture and screen size and kept in
~/.cache/kite/lock-bg-<hash>-<W>x<H>.png; a lock screen only reads it. The
shell makes it in the background after the wallpaper changes (kite-lock
--prepare, at the lowest priority); when it is not there yet, the screen
shows the sharp picture under a dark tint and makes it in a thread, once.

How the blur is made without numpy or Pillow (neither is on the ISO): the
picture is decoded small (the JPEG reader scales while it decodes, with a box
filter, so nothing aliases) to WORK_HEIGHT rows, blurred there with three box
blurs (a Gaussian to within a few per cent) done on running sums
(itertools.accumulate, so the loops run in C), then enlarged to the screen
with bilinear filtering (cairo's GOOD; its BEST, a windowed sinc, makes
steps when it enlarges). A picture blurred this much has no detail finer
than the blur (sigma is 5 small pixels), so straight lines between its
pixels are smooth: no steps or blocks, unlike enlarging an unblurred small
copy (the old way, which showed diamonds and bands).
"""
import hashlib
import itertools
import json
import operator
import os
import threading

DEFAULT = "/usr/share/backgrounds/kite/bloom.jpg"
VERSION = 2                 # part of the cache key: a new recipe makes new files
WORK_HEIGHT = 180           # rows the blur is worked out at
SIGMA = 0.028               # the blur's sigma, of the screen height (30 px at 1080, 22 px at 768)
TINT_TARGET = 0.46          # the lightness the luminosity layer aims for, on average
TINT_DARK = 0.12            # how light the tint colour is
TINT_MIN, TINT_MAX = 0.12, 0.55
SATURATION = 1.3            # a touch more colour, as acrylic has (the tint greys it)
NOISE = 5                   # the noise's strongest alpha, of 255 (2 %)
NOISE_MIN_HEIGHT = 200      # no noise on thumbnails
PREFIX = "lock-bg-"
SCRIM = (0.05, 0.07, 0.10, 0.45)    # the tint over the sharp picture until the acrylic one is there


def desktop_json():
    config = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(config, "kite", "desktop.json")


def desktop_wallpaper(path=None, default=DEFAULT):
    """The wallpaper the desktop shows (key "wallpaper" of desktop.json),
    else KiteOS's default. A file that is gone falls back to the default."""
    try:
        with open(path or desktop_json(), encoding="utf-8") as f:
            value = json.load(f).get("wallpaper")
    except (OSError, ValueError, AttributeError):
        value = None
    if isinstance(value, str) and os.path.isfile(value):
        return value
    return default


def cover(image_w, image_h, width, height):
    """How to fill width x height with a picture, cutting what sticks out:
    (scaled width, scaled height, x offset, y offset)."""
    if image_w <= 0 or image_h <= 0:
        return width, height, 0, 0
    scale = max(width / image_w, height / image_h)
    w, h = max(width, round(image_w * scale)), max(height, round(image_h * scale))
    return w, h, (w - width) // 2, (h - height) // 2


# ------------------------------------------------------------- the blur --
def box_sizes(sigma, passes=3):
    """The widths (odd) of PASSES box blurs that together make a Gaussian
    of SIGMA (W. Wells; P. Kovesi's way of picking them)."""
    if sigma <= 0.5:
        return [1] * passes
    ideal = (12 * sigma * sigma / passes + 1) ** 0.5
    lower = int(ideal)
    if lower % 2 == 0:
        lower -= 1
    upper = lower + 2
    m = round((12 * sigma * sigma - passes * lower * lower - 4 * passes * lower - 3 * passes)
              / (-4 * lower - 4))
    return [lower if i < m else upper for i in range(passes)]


def _box(line, radius):
    """One box blur of a list of numbers, NOT divided by its width (the
    caller divides once at the end); the ends are repeated outwards."""
    if radius <= 0:
        return line
    n = len(line)
    padded = [line[0]] * radius + line + [line[-1]] * radius
    sums = list(itertools.accumulate(padded, initial=0))
    return list(map(operator.sub, sums[2 * radius + 1:], sums[:n]))


def blur(channels, width, height, sigma):
    """Gaussian blur of a few channels (lists of width x height numbers, row
    by row). Returns the blurred channels, still to be divided by the
    second value returned."""
    sizes = box_sizes(sigma)
    divisor = 1
    for size in sizes:
        divisor *= size * size
    radii = [(s - 1) // 2 for s in sizes]
    out = []
    for channel in channels:
        rows = []
        for y in range(height):
            line = channel[y * width:(y + 1) * width]
            for r in radii:
                line = _box(line, r)
            rows.extend(line)
        for x in range(width):
            column = rows[x::width]
            for r in radii:
                column = _box(column, r)
            rows[x::width] = column
        out.append(rows)
    return out, divisor


def finish(red, green, blue, divisor):
    """The luminosity layer and the extra colour, on the blurred channels:
    BGRX bytes for cairo, and how light the result is (0 to 1)."""
    n = len(red)
    inv = 1.0 / (divisor * 255.0)
    mean = [sum(c) * inv / n for c in (red, green, blue)]
    light = 0.2126 * mean[0] + 0.7152 * mean[1] + 0.0722 * mean[2]
    # how much of the tint: enough to bring a light picture down to TINT_TARGET
    if light > TINT_TARGET:
        amount = (light - TINT_TARGET) / max(0.01, light - TINT_DARK)
    else:
        amount = TINT_MIN
    amount = max(TINT_MIN, min(TINT_MAX, amount))
    # the tint: the picture's own colour, made dark
    k = TINT_DARK / light if light > 0.01 else 0.0
    tint = [min(1.0, c * k) if k else TINT_DARK for c in mean]
    keep = (1.0 - amount) * inv * 255.0                 # sums -> 0..255, times what stays
    add = [t * amount * 255.0 + 0.5 for t in tint]
    s = SATURATION
    luma = [0.2126 * r + 0.7152 * g + 0.0722 * b for r, g, b in zip(red, green, blue)]

    def channel(values, extra):
        return bytes(255 if v > 255 else 0 if v < 0 else int(v)
                     for v in ((y + (c - y) * s) * keep + extra for c, y in zip(values, luma)))
    r, g, b = channel(red, add[0]), channel(green, add[1]), channel(blue, add[2])
    data = bytearray(4 * n)
    data[0::4], data[1::4], data[2::4], data[3::4] = b, g, r, b"\xff" * n
    result = light * (1.0 - amount) + TINT_DARK * amount
    return data, result


def _channels(pixbuf):
    """The red, green and blue of a pixbuf, as lists."""
    w, h, n = pixbuf.get_width(), pixbuf.get_height(), pixbuf.get_n_channels()
    stride = pixbuf.get_rowstride()
    data = pixbuf.read_pixel_bytes().get_data()
    if stride != w * n:
        data = b"".join(data[y * stride:y * stride + w * n] for y in range(h))
    return [list(data[c::n]) for c in range(3)]


_noise = None


def noise_pattern():
    """A 128 px tile of monochrome noise (white or black dots, alpha 1 to
    NOISE of 255), repeated: drawn over a picture it dithers its gradients."""
    global _noise
    if _noise is None:
        import cairo
        side = 128
        raw = os.urandom(side * side)
        alpha = bytes(1 + (v >> 1) % NOISE for v in raw)
        white = bytes(a if v & 1 else 0 for v, a in zip(raw, alpha))
        data = bytearray(4 * side * side)
        data[0::4], data[1::4], data[2::4], data[3::4] = white, white, white, alpha
        surface = cairo.ImageSurface.create_for_data(data, cairo.FORMAT_ARGB32, side, side, side * 4)
        pattern = cairo.SurfacePattern(surface)
        pattern.set_extend(cairo.EXTEND_REPEAT)
        _noise = (pattern, data)
    return _noise[0]


def acrylic(path, width, height):
    """The frosted picture, width x height device pixels, as a cairo
    ImageSurface (RGB24), or None when the file is no picture."""
    import cairo
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    try:
        info = GdkPixbuf.Pixbuf.get_file_info(path)
        if info is None or info[0] is None:
            return None
        _fmt, image_w, image_h = info
        w, h, x, y = cover(image_w, image_h, width, height)
        factor = max(1.0, height / WORK_HEIGHT)
        small_w, small_h = max(2, round(w / factor)), max(2, round(h / factor))
        small = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, small_w, small_h, False)
    except Exception:           # GLib.Error, or a file that is no picture
        return None
    small_w, small_h = small.get_width(), small.get_height()
    channels, divisor = blur(_channels(small), small_w, small_h, SIGMA * height / factor)
    data, _light = finish(*channels, divisor)
    source = cairo.ImageSurface.create_for_data(data, cairo.FORMAT_RGB24, small_w, small_h, small_w * 4)
    out = cairo.ImageSurface(cairo.FORMAT_RGB24, width, height)
    cr = cairo.Context(out)
    pattern = cairo.SurfacePattern(source)
    pattern.set_filter(cairo.FILTER_GOOD)
    pattern.set_extend(cairo.EXTEND_PAD)
    sx, sy = w / small_w, h / small_h
    pattern.set_matrix(cairo.Matrix(xx=1 / sx, yy=1 / sy, x0=x / sx, y0=y / sy))
    cr.set_source(pattern)
    cr.paint()
    if height >= NOISE_MIN_HEIGHT:
        cr.set_source(noise_pattern())
        cr.paint()
    out.flush()
    return out


# ------------------------------------------------------------ the cache --
def cache_dir():
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, "kite")


def picture_key(path):
    """Something that changes when the picture, or the recipe, does."""
    try:
        info = os.stat(path)
        stamp = "%s|%d|%d" % (path, info.st_mtime_ns, info.st_size)
    except OSError:
        stamp = path
    return hashlib.sha1(("%d|%s" % (VERSION, stamp)).encode("utf-8", "replace")).hexdigest()[:16]


def cache_path(path, width, height):
    return os.path.join(cache_dir(), "%s%s-%dx%d.png" % (PREFIX, picture_key(path), width, height))


def is_cached(path, width, height):
    return os.path.isfile(cache_path(path, width, height))


def load_cached(path, width, height):
    """The acrylic picture from the cache (a cairo ImageSurface), or None."""
    import cairo
    try:
        surface = cairo.ImageSurface.create_from_png(cache_path(path, width, height))
    except Exception:           # missing, half written, not a PNG
        return None
    if surface.get_width() != width or surface.get_height() != height:
        return None
    return surface


def save(surface, path, width, height):
    """Keep the acrylic picture; forget the ones of other pictures. False
    when the cache cannot be written (the login screen's user may have no
    home): then it is made again next time."""
    target = cache_path(path, width, height)
    key = picture_key(path)
    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        surface.write_to_png(target + ".new")
        os.replace(target + ".new", target)
    except Exception:
        return False
    try:
        for name in os.listdir(os.path.dirname(target)):
            if name.startswith(PREFIX) and not name.startswith(PREFIX + key):
                os.unlink(os.path.join(os.path.dirname(target), name))
    except OSError:
        pass
    return True


def prepare(path, sizes):
    """Make and keep the acrylic picture for each (width, height) not in
    the cache yet. Returns {(width, height): seconds taken}."""
    import time
    taken = {}
    for width, height in sizes:
        if width < 2 or height < 2 or is_cached(path, width, height):
            continue
        start = time.monotonic()
        surface = acrylic(path, width, height)
        if surface is not None:
            save(surface, path, width, height)
        taken[(width, height)] = time.monotonic() - start
    return taken


_jobs = {}
_jobs_lock = threading.Lock()


def make_async(path, width, height, done):
    """Make (and keep) the acrylic picture in a thread; done(surface or
    None) is called from the main loop. Several screens of one size share
    one job."""
    from gi.repository import GLib
    key = (path, width, height)
    with _jobs_lock:
        if key in _jobs:
            _jobs[key].append(done)
            return
        _jobs[key] = [done]

    def work():
        surface = acrylic(path, width, height)
        if surface is not None:
            save(surface, path, width, height)

        def tell():
            with _jobs_lock:
                callbacks = _jobs.pop(key, [])
            for callback in callbacks:
                callback(surface)
            return False
        GLib.idle_add(tell)
    threading.Thread(target=work, daemon=True).start()


# ------------------------------------------------------- the sharp one --
def sharp(path, width, height):
    """The picture covering width x height, as a pixbuf, or None."""
    from gi.repository import GdkPixbuf
    try:
        _fmt, image_w, image_h = GdkPixbuf.Pixbuf.get_file_info(path)
        w, h, x, y = cover(image_w, image_h, width, height)
        image = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, w, h, False)
        return image.new_subpixbuf(min(x, image.get_width() - width), min(y, image.get_height() - height),
                                   width, height)
    except Exception:           # GLib.Error, or a file that is no picture
        return None


def lightness(pixbuf, region=None):
    """How light a pixbuf is on the whole (or in REGION, (x, y, w, h) as
    parts of 1), 0 (black) to 1 (white)."""
    from gi.repository import GdkPixbuf
    if region:
        pw, ph = pixbuf.get_width(), pixbuf.get_height()
        x, y = int(region[0] * pw), int(region[1] * ph)
        pixbuf = pixbuf.new_subpixbuf(x, y, max(1, min(pw - x, int(region[2] * pw))),
                                      max(1, min(ph - y, int(region[3] * ph))))
    tiny = pixbuf.scale_simple(8, 8, GdkPixbuf.InterpType.BILINEAR)
    data, stride, n = tiny.get_pixels(), tiny.get_rowstride(), tiny.get_n_channels()
    total = 0.0
    for row in range(8):
        for col in range(8):
            i = row * stride + col * n
            total += 0.2126 * data[i] + 0.7152 * data[i + 1] + 0.0722 * data[i + 2]
    return total / (64 * 255.0)
