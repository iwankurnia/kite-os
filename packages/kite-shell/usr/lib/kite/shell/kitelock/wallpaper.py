"""The picture behind the lock screen: the desktop's wallpaper, softened once.

"Softened" is the cheap kind: the picture is read small (the JPEG reader
scales while it decodes), then enlarged in two smooth steps. That is done
once per screen size; nothing is blurred while the screen is shown.
"""
import json
import os

DEFAULT = "/usr/share/backgrounds/kite/bloom.jpg"
SHRINK = 14          # how much smaller the small copy is than the screen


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


def soften(path, width, height):
    """A softened pixbuf of the picture, width x height, or None."""
    from gi.repository import GdkPixbuf
    try:
        _fmt, image_w, image_h = GdkPixbuf.Pixbuf.get_file_info(path)
        small_w, small_h = max(16, width // SHRINK), max(9, height // SHRINK)
        w, h, x, y = cover(image_w, image_h, small_w, small_h)
        small = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, w, h, False)
        small = small.new_subpixbuf(x, y, small_w, small_h)
        bilinear = GdkPixbuf.InterpType.BILINEAR
        middle = small.scale_simple(small_w * 3, small_h * 3, bilinear)
        return middle.scale_simple(width, height, bilinear)
    except Exception:           # GLib.Error, or a file that is no picture
        return None


def lightness(pixbuf):
    """How light a pixbuf is on the whole, 0 (black) to 1 (white)."""
    from gi.repository import GdkPixbuf
    tiny = pixbuf.scale_simple(8, 8, GdkPixbuf.InterpType.BILINEAR)
    data, stride, n = tiny.get_pixels(), tiny.get_rowstride(), tiny.get_n_channels()
    total = 0.0
    for row in range(8):
        for col in range(8):
            i = row * stride + col * n
            total += 0.2126 * data[i] + 0.7152 * data[i + 1] + 0.0722 * data[i + 2]
    return total / (64 * 255.0)
