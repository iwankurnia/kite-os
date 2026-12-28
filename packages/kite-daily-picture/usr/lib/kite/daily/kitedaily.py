"""Bing's photo of the day, for kite-daily-picture: what its list says, and
fetching a picture. Without GTK.

The list is https://www.bing.com/HPImageArchive.aspx?format=js&idx=0&n=8&mkt=xx-XX
(the last eight days; Bing's own page reads it, nobody has promised to keep
it as it is, so every field is looked at and one that is not as expected leaves
its picture out). What is used of each picture:

    urlbase         /th?id=OHR.<name>: with _UHD.jpg and a width behind it, the picture
    fullstartdate   when it became the picture of the day (UTC); the next one comes a day later
    wp              whether Bing offers it as a wallpaper; one that it does not is left out
    title, copyright, copyrightlink     "Carved in sandstone", "Place (© Photographer/Agency)", a search

What is sent: the language and country of the account (the market, which also
says in what language the words come) and the width of the screen. No name, no
number of this computer, no cookies kept. The proxy of Settings > Network is used.
"""
import calendar
import json
import os
import re
import sys
import time

SHELL = os.environ.get("KITE_SHELL_LIB", "/usr/lib/kite/shell")
LIB = os.path.dirname(SHELL)
for _folder in (SHELL, os.path.join(LIB, "ui"), os.path.join(LIB, "webapps")):
    if _folder not in sys.path:
        sys.path.append(_folder)

from kiteshell import dailystate as state  # noqa: E402
from kitewebapps import fetch  # noqa: E402

SITE = "https://www.bing.com"
LIST = SITE + "/HPImageArchive.aspx?format=js&idx=0&n=8&mkt=%s"
AGENT = "KiteOS picture of the day"
BASE = re.compile(r"/th\?id=OHR\.([A-Za-z0-9_-]{1,120})")
MARKET = re.compile(r"[a-z]{2,3}-[A-Z]{2}")
ANYWHERE = "en-WW"                      # Bing's own for countries without a page of their own
DAY = 86400
MOST_LIST, MOST_PICTURE = 1 << 20, 16 << 20
LIST_SECONDS, PICTURE_SECONDS = 40, 180
NARROWEST, WIDEST = 1280, 3840          # what Bing has
SMALLEST = (1024, 576)                  # less than this is no wallpaper (its "not found" is a picture of 80 x 80)
LARGEST = 8192                          # pixels either way: the desktop opens the whole of it
CREDIT = re.compile(r"\s*[(（]\s*(©.*?)\s*[)）]\s*$", re.S)


def market(environ=None):
    """The account's language and country as Bing writes them ("en-GB")."""
    environ = os.environ if environ is None else environ
    name = environ.get("LC_ALL") or environ.get("LC_MESSAGES") or environ.get("LANG") or ""
    name = name.split(".")[0].split("@")[0].replace("_", "-")
    return name if MARKET.fullmatch(name) else ANYWHERE


def clean(text, most):
    """One line of plain words, at most MOST characters."""
    text = "".join(c if c.isprintable() else " " for c in text) if isinstance(text, str) else ""
    text = " ".join(text.split())
    return text if len(text) <= most else text[:most - 1].rstrip() + "…"


def began(value):
    """"202612280000" (UTC) as a unix time, or 0."""
    try:
        return calendar.timegm(time.strptime(value, "%Y%m%d%H%M")) if len(value) == 12 else 0
    except (TypeError, ValueError, OverflowError):
        return 0


def picture(entry):
    """What is kept of one entry of the list, or None for one that is no wallpaper."""
    if not isinstance(entry, dict) or entry.get("wp") is not True:
        return None
    base = BASE.fullmatch(entry.get("urlbase") or "") if isinstance(entry.get("urlbase"), str) else None
    if base is None:
        return None
    words = entry.get("copyright") if isinstance(entry.get("copyright"), str) else ""
    credit = CREDIT.search(words)
    title, place = clean(entry.get("title"), 90), clean(CREDIT.sub("", words), 160)
    if title.lower() in ("", "info"):       # (some countries' lists have no titles)
        title, place = place, ""
    link = entry.get("copyrightlink")
    if not isinstance(link, str) or not link.startswith(SITE + "/") or len(link) > 1000 or not link.isprintable():
        link = ""
    return {"id": base.group(1), "title": title, "place": place, "credit": clean(credit.group(1), 120) if credit else "",
            "link": link, "began": began(entry.get("fullstartdate"))}


def pictures(text):
    """The wallpapers of the list TEXT, the newest first. ValueError: it is no such list."""
    data = json.loads(text)
    images = data.get("images") if isinstance(data, dict) else None
    if not isinstance(images, list):
        raise ValueError("no list of pictures")
    found, seen = [], set()
    for entry in images[:20]:
        one = picture(entry)
        if one and one["id"] not in seen:
            seen.add(one["id"])
            found.append(one)
    return sorted(found, key=lambda p: -p["began"])


def next_look(found, now):
    """When the next picture is there: a day after the newest came. Never sooner than in an hour (a list that is late),
    never later than in a day (a clock that is wrong)."""
    newest = max((p["began"] for p in found), default=0)
    return int(min(max(newest + DAY, now + 3600), now + DAY))


def address(ident, width):
    return "%s/th?id=OHR.%s_UHD.jpg&w=%d&rs=1&c=4" % (SITE, ident, min(WIDEST, max(NARROWEST, width)))


def width_for(sizes):
    """How wide a picture of 16 to 9 has to be to cover each of SIZES, (width, height) in the screens' own pixels."""
    return max((max(w, -(-h * 16 // 9)) for w, h in sizes), default=1920)


def fetcher(seconds):
    proxies, bypass = {}, ()
    try:
        import kiteproxy
        env = kiteproxy.env()
        proxies = {scheme: env[scheme + "_proxy"] for scheme in ("http", "https") if env.get(scheme + "_proxy")}
        bypass = tuple(h for h in env.get("no_proxy", "").split(",") if h)
    except Exception as e:                  # noqa: BLE001 - without its settings: no proxy
        print("kite-daily-picture: proxy: %s" % e, file=sys.stderr)
    getter = fetch.Fetcher(proxies, bypass, seconds=seconds, each=seconds)
    getter.agent = AGENT
    getter.public_only = True
    return getter


def fetch_list(getter=None, environ=None):
    answer = (getter or fetcher(LIST_SECONDS)).get(LIST % market(environ), MOST_LIST, fetch.MANIFEST)
    if answer.status != 200:
        raise fetch.Failed(fetch.REFUSED, "%d for the list" % answer.status)
    try:
        return pictures(answer.body.decode("utf-8-sig"))
    except ValueError as e:                 # (a page of the network's own, a list that has changed)
        raise fetch.Failed(fetch.NOT_A_PAGE, e)


def fetch_picture(ident, width, getter=None):
    """Picture IDENT into its place, whole or not at all; its path."""
    answer = (getter or fetcher(PICTURE_SECONDS)).get(address(ident, width), MOST_PICTURE, fetch.IMAGE)
    if answer.status != 200 or not answer.body.startswith(b"\xff\xd8\xff"):
        raise fetch.Failed(fetch.REFUSED, "%d, no picture" % answer.status)
    if b"\xff\xd9" not in answer.body[-64:]:                # (GdkPixbuf shows half a picture without a word)
        raise fetch.Failed(fetch.REFUSED, "a picture without its end")
    path = state.picture_path(ident)
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    new = path + ".new"
    try:
        with open(new, "wb") as f:
            f.write(answer.body)
            f.flush()
            os.fsync(f.fileno())
        import gi
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf
        _format, wide, high = GdkPixbuf.Pixbuf.get_file_info(new)
        if not (SMALLEST[0] <= wide <= LARGEST and SMALLEST[1] <= high <= LARGEST):
            raise fetch.Failed(fetch.REFUSED, "a picture of %d x %d" % (wide, high))
        os.replace(new, path)
    finally:
        try:
            os.unlink(new)
        except OSError:
            pass
    return path
