"""Asking for the weather, for kite-weather. Without GTK.

As the owner's Weather app for Android does it (weather-android:
OpenMeteoParser, ModelBlend, MetarParser, SnapshotMerger):

    Open-Meteo (api.open-meteo.com, free, without an account) gives the forecast of five models. For each hour the
    middle one of their numbers counts, and the weather most of them expect.
    The Aviation Weather Center (aviationweather.gov, NOAA) gives the airports' reports. The newest of the nearest
    airport within 25 km, not older than 90 minutes, says what it is like now; how far the models were off is taken
    along into the next three hours, fading.
    Open-Meteo's list of places finds a city by its name (geocoding-api.open-meteo.com).

What is sent: the place's latitude and longitude to two decimals (about a
kilometre), or the letters typed in the search. Not where the computer is, no
name, no number of it, no cookies kept. The proxy of Settings > Network is used.
"""
import json
import math
import os
import sys
import time
from urllib.parse import quote

SHELL = os.environ.get("KITE_SHELL_LIB", "/usr/lib/kite/shell")
LIB = os.path.dirname(SHELL)
for _folder in (SHELL, os.path.join(LIB, "ui"), os.path.join(LIB, "webapps")):
    if _folder not in sys.path:
        sys.path.append(_folder)

from kiteshell import weatherstate as state  # noqa: E402
from kitewebapps import fetch  # noqa: E402

AGENT = "KiteOS weather"
FORECAST = "https://api.open-meteo.com/v1/forecast"
REPORTS = "https://aviationweather.gov/api/data/metar"
PLACES = "https://geocoding-api.open-meteo.com/v1/search"
MODELS = ("best_match", "ecmwf_ifs025", "gfs_seamless", "icon_seamless", "jma_seamless")
HOURLY = ("temperature_2m", "apparent_temperature", "relative_humidity_2m", "weather_code", "precipitation_probability",
          "precipitation", "visibility", "wind_speed_10m")
DAILY = ("temperature_2m_min", "temperature_2m_max", "weather_code", "precipitation_probability_max", "sunrise", "sunset")
MOST = 2 << 20
SECONDS = 40
FAR = 25.0                              # km: the airport may be so far away
FADE = 3 * 3600
FOGGY = 5000.0                          # m of sight, below which a dry hour is haze
KNOT, MILE = 1.852, 1.609344
SHORTEST = 2                            # letters of a search


# ---------------------------------------------------------------- conditions --
def from_code(code, sight=None, raining=False):
    """A WMO weather code (Open-Meteo's) as a condition. SIGHT in metres."""
    if 95 <= code <= 99:
        return state.STORM
    if 71 <= code <= 77 or code in (85, 86):
        return state.SNOW
    if 51 <= code <= 67 or 80 <= code <= 82:
        return state.RAIN
    if code in (45, 48):
        return state.FOG
    if not raining and sight is not None and sight < FOGGY:
        return state.HAZE
    return state.CLEAR if code == 0 else state.PARTLY if code in (1, 2) else state.CLOUDY


def from_report(words, cover, sight=None):
    """An airport's: WORDS "-RA BR", COVER "SCT", SIGHT in metres. None: it says neither."""
    groups = [g for g in (words or "").split() if not g.startswith("VC")]          # (VC: near the airport, not at it)

    def any_of(signs):
        return any(s in g for g in groups for s in signs)
    if any_of(["TS"]):
        return state.STORM
    if any_of(["SN", "SG", "PL", "IC"]):
        return state.SNOW
    if any_of(["RA", "DZ", "SH", "GR", "GS", "UP"]):
        return state.RAIN
    if any_of(["FG"]):
        return state.FOG
    if any_of(["BR", "HZ", "FU", "DU", "SA", "VA"]) or (sight is not None and sight < FOGGY):
        return state.HAZE
    return {"SKC": state.CLEAR, "CLR": state.CLEAR, "NSC": state.CLEAR, "NCD": state.CLEAR, "CAVOK": state.CLEAR,
            "FEW": state.CLEAR, "SCT": state.PARTLY, "BKN": state.CLOUDY, "OVC": state.CLOUDY,
            "OVX": state.CLOUDY}.get((cover or "").strip().upper())


def middle(values):
    there = sorted(v for v in values if v is not None)
    if not there:
        return None
    half = len(there) // 2
    return there[half] if len(there) % 2 else (there[half - 1] + there[half]) / 2


def most_common(found):
    """The condition most models say. Of equals: what the first model says (best_match), else the worst. Fog and haze
    are counted together."""
    found = [c for c in found if c]
    if not found:
        return None
    votes = [state.HAZE if c == state.FOG else c for c in found]
    top = max(votes.count(c) for c in votes)
    equal = [c for c in votes if votes.count(c) == top]
    chosen = votes[0] if votes[0] in equal else max(equal, key=state.CONDITIONS.index)
    return state.FOG if chosen == state.HAZE and state.FOG in found else chosen


# -------------------------------------------------------------- the forecast --
class Block:
    """"hourly" or another part of the answer: a value for each model under its own name (a model that has none is
    left out), under the plain name when there is one model."""

    def __init__(self, data, name):
        self.data = data.get(name) if isinstance(data.get(name), dict) else {}
        times = self.data.get("time")
        self.times = [state.number(t) for t in times] if isinstance(times, list) else []

    def values(self, name, i):
        out = []
        for key in [name] + ["%s_%s" % (name, m) for m in MODELS]:
            row = self.data.get(key)
            out.append(state.number(row[i]) if isinstance(row, list) and i < len(row) else None)
        return out

    def middle(self, name, i):
        return middle(self.values(name, i))

    def condition(self, i, sight=False):
        found = []
        for code, far, rain in zip(self.values("weather_code", i), self.values("visibility", i), self.values("precipitation", i)):
            found.append(None if code is None else from_code(int(code), far if sight else None, (rain or 0) > 0))
        return most_common(found)


def parse(text):
    """Open-Meteo's answer as the file's "zone", "hours", "days" and "quarters". ValueError: it is no forecast."""
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("no forecast")
    hourly, daily, quarter = Block(data, "hourly"), Block(data, "daily"), Block(data, "minutely_15")
    offset = int(state.number(data.get("utc_offset_seconds")) or 0)
    hours, days = [], []
    for i, t in enumerate(hourly.times):
        row = {"t": t, "c": hourly.middle("temperature_2m", i), "f": hourly.middle("apparent_temperature", i),
               "h": hourly.middle("relative_humidity_2m", i), "w": hourly.middle("wind_speed_10m", i),
               "k": hourly.condition(i, sight=True)}
        if None not in row.values():
            hours.append(dict(row, p=hourly.middle("precipitation_probability", i)))
    for i, t in enumerate(daily.times):
        row = {"t": t, "lo": daily.middle("temperature_2m_min", i), "hi": daily.middle("temperature_2m_max", i),
               "rise": next((v for v in daily.values("sunrise", i) if v is not None), None),
               "set": next((v for v in daily.values("sunset", i) if v is not None), None), "k": daily.condition(i)}
        if None not in row.values():
            days.append(dict(row, p=daily.middle("precipitation_probability_max", i)))
    if not hours or not days:
        raise ValueError("no hours in it")
    # a day's time is its midnight there: said so by some versions of the service, as UTC's by others
    for day in days:
        day["t"] = (day["t"] + offset + 43200) // 86400 * 86400 - offset
    rain = [[t, r] for t, r in ((t, quarter.middle("precipitation", i)) for i, t in enumerate(quarter.times))
            if t is not None and r is not None]
    zone = data.get("timezone")
    return {"zone": zone if isinstance(zone, str) else "UTC", "hours": hours, "days": days, "quarters": rain}


# --------------------------------------------------------------- the airport --
def distance(lat, lon, other_lat, other_lon):
    """km, along the great circle."""
    a, b = math.radians(lat), math.radians(other_lat)
    h = math.sin((b - a) / 2) ** 2 + math.cos(a) * math.cos(b) * math.sin(math.radians(other_lon - lon) / 2) ** 2
    return 2 * 6371.0 * math.asin(min(1.0, math.sqrt(h)))


def sight(value):
    """Their "6+" or 4.97 (miles) in metres."""
    try:
        return float(str(value).strip().rstrip("+")) * MILE * 1000
    except ValueError:
        return None


def nearest(text, lat, lon, now):
    """The newest fresh report of the nearest airport, or None."""
    data = json.loads(text) if text.strip() else []             # (no airport there: an empty answer)
    found = []
    for one in data if isinstance(data, list) else []:
        if not isinstance(one, dict):
            continue
        where = state.number(one.get("lat")), state.number(one.get("lon"))
        t, c = state.number(one.get("obsTime")), state.number(one.get("temp"))
        if None in where or t is None or c is None or not isinstance(one.get("icaoId"), str):
            continue
        far = distance(lat, lon, *where)
        if far <= FAR and -600 <= now - t <= state.SEEN_FOR:
            wind = state.number(one.get("wspd"))
            words, cover = one.get("wxString"), one.get("cover")
            found.append((far, -t, {
                "t": t, "c": c, "w": None if wind is None else wind * KNOT, "station": state.one_line(one["icaoId"], 8),
                "k": from_report(words if isinstance(words, str) else "", cover if isinstance(cover, str) else "",
                                 sight(one.get("visib")))}))
    return min(found, key=lambda f: f[:2])[2] if found else None


def bend(data, report, now):
    """How far the forecast was off at the airport's report, taken along into the hours after it."""
    data["seen"] = report
    if report is None:
        return data
    hours = {h["t"]: h for h in data["hours"]}
    a = hours.get(report["t"] // 3600 * 3600)
    if a is None:
        return data
    b = hours.get(a["t"] + 3600, a)
    off = report["c"] - (a["c"] + (b["c"] - a["c"]) * (report["t"] - a["t"]) / 3600)
    this = now // 3600 * 3600
    for h in data["hours"]:
        if h["t"] >= this:
            part = max(0.0, 1.0 - max(0.0, h["t"] - now) / FADE)
            h["c"], h["f"] = h["c"] + off * part, h["f"] + off * part
    return data


def rounded(data):
    for row in data["hours"] + data["days"]:
        for key in ("c", "f", "h", "w", "lo", "hi", "p"):
            if row.get(key) is not None:
                row[key] = round(row[key], 1)
    return data


# -------------------------------------------------------------------- asking --
def fetcher(seconds=SECONDS):
    proxies, bypass = {}, ()
    try:
        import kiteproxy
        env = kiteproxy.env()
        proxies = {scheme: env[scheme + "_proxy"] for scheme in ("http", "https") if env.get(scheme + "_proxy")}
        bypass = tuple(h for h in env.get("no_proxy", "").split(",") if h)
    except Exception as e:                  # noqa: BLE001 - without its settings: no proxy
        print("kite-weather: proxy: %s" % e, file=sys.stderr)
    getter = fetch.Fetcher(proxies, bypass, seconds=seconds, each=20)
    getter.agent = AGENT
    getter.public_only = True
    return getter


def get(getter, address):
    answer = getter.get(address, MOST, fetch.MANIFEST)
    if answer.status == 204:
        return ""
    if answer.status != 200:
        raise fetch.Failed(fetch.REFUSED, answer.status)
    return answer.body.decode("utf-8-sig")


def forecast_address(lat, lon):
    return ("%s?latitude=%.2f&longitude=%.2f&timezone=auto&timeformat=unixtime&hourly=%s&daily=%s&minutely_15=precipitation"
            "&past_days=1&forecast_days=7&past_minutely_15=1&forecast_minutely_15=12&models=%s"
            % (FORECAST, lat, lon, ",".join(HOURLY), ",".join(DAILY), ",".join(MODELS)))


def report_address(lat, lon):
    up = FAR / 111.0 * 1.2
    side = up / max(math.cos(math.radians(lat)), 0.2)
    return "%s?bbox=%.2f,%.2f,%.2f,%.2f&format=json&hours=2" % (REPORTS, lat - up, lon - side, lat + up, lon + side)


def look(lat, lon, getter=None, now=None):
    """Ask, and write the file."""
    now = time.time() if now is None else now
    getter = getter or fetcher()
    try:
        data = parse(get(getter, forecast_address(lat, lon)))
    except ValueError as e:                 # (a page of the network's own, an answer that has changed)
        raise fetch.Failed(fetch.NOT_A_PAGE, e)
    try:
        report = nearest(get(getter, report_address(lat, lon)), lat, lon, now)
    except (fetch.Failed, ValueError) as e:     # the forecast alone is weather too
        print("kite-weather: no airport's report: %s" % e, file=sys.stderr)
        report = None
    data = rounded(bend(data, report, now))
    # what is behind us is not shown again
    data["hours"] = [h for h in data["hours"] if h["t"] >= now - 2 * 3600]
    data["days"] = [d for d in data["days"] if d["t"] + 86400 > now]
    state.write(dict(data, place=[lat, lon], fetched=int(now)))


def places(text):
    """[{"lat", "lon", "name", "region"}] of the search's answer; two of the same name and region also get their
    district."""
    data = json.loads(text)
    found = data.get("results") if isinstance(data, dict) else None
    if not isinstance(data, dict) or data.get("error"):
        raise ValueError("no list of places")
    out, known = [], set()
    for one in found if isinstance(found, list) else []:
        lat, lon = (state.number(one.get(k)) for k in ("latitude", "longitude")) if isinstance(one, dict) else (None, None)
        name = state.one_line(one.get("name")) if lat is not None and lon is not None else ""
        if not name or abs(lat) > 90 or abs(lon) > 180:
            continue
        region = ", ".join(w for w in (state.one_line(one.get("admin1")), state.one_line(one.get("country"))) if w)
        if (name, region) in known:
            region = ", ".join(w for w in (state.one_line(one.get("admin2")), region) if w)
        known.add((name, region))
        out.append({"lat": lat, "lon": lon, "name": name, "region": region})
    return out


def find(words, getter=None):
    words = " ".join(words.split())
    if len(words) < SHORTEST:
        return []
    language = (os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or "en")[:2].lower()
    address = "%s?name=%s&count=10&format=json&language=%s" % (
        PLACES, quote(words, safe=""), language if language.isalpha() and language.isascii() else "en")
    try:
        return places(get(getter or fetcher(20), address))
    except ValueError as e:
        raise fetch.Failed(fetch.NOT_A_PAGE, e)
