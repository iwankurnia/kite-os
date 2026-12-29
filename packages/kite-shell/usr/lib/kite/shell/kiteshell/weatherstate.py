"""The weather (the KiteOS extra kite-weather): where its file is, what it
says, and which picture and words go with it. No GTK, no network. The shell,
Settings and the extra's own program read them here.

    shell.ini [kite-shell]
        weather             "false": not on the taskbar (it is there once the extra is)
        weather_place       "-6.9147,107.6098 Bandung|West Java, Indonesia"; none: the time zone's main city
        weather_units       "c", "f", or none: Fahrenheit only where the account's measures are the United States'
    ~/.cache/kite/weather/forecast.json
                            written by kite-weather: "place" [latitude, longitude], "zone", "fetched", "hours",
                            "days", "quarters" (rain in each 15 minutes), "seen" (the airport's report, or null).
                            Times are unix times, temperatures °C, wind km/h.

What the weather is now, and its picture, follow the owner's own Weather app
for Android (weather-android: ConditionCodes, SnapshotMerger, SummaryLine):
the report of an airport near by says it when there is a fresh one, else the
forecast for this hour does; the moon stands for the sun at night. It is
worked out for the moment it is shown, so a forecast of an hour ago is right
too.
"""
import datetime
import json
import math
import os
import re
import tempfile
import time

KEY, PLACE_KEY, UNITS_KEY = "weather", "weather_place", "weather_units"
PROGRAM = os.environ.get("KITE_WEATHER", "/usr/lib/kite/weather/kite-weather")

CLEAR, PARTLY, CLOUDY, FOG, HAZE, RAIN, SNOW, STORM = (
    "clear", "partly", "cloudy", "fog", "haze", "rain", "snow", "storm")
CONDITIONS = (CLEAR, PARTLY, CLOUDY, FOG, HAZE, RAIN, SNOW, STORM)          # the mildest first
WET = (RAIN, SNOW, STORM)

SEEN_FOR = 90 * 60                      # an airport's report says what it is like now for so long
LIKELY = 50                             # % from which rain is "likely"
SHOWERS = 70                            # % below which rain is drawn as showers, with the sun or the moon
VERY_HOT = 38.0                         # °C, as it feels
AHEAD = 12 * 3600                       # how far the line of words looks
SOON = 2 * 3600                         # and how far "starting in about 20 minutes" does
WET_QUARTER = 0.1                       # mm in 15 minutes
TOO_OLD = 24 * 3600                     # a forecast from before is not shown any more


# ------------------------------------------------------- pictures and words --
def icon(condition, day=True, showers=False):
    """The theme's name for CONDITION."""
    night = "" if day else "-night"
    return {CLEAR: "weather-clear" + night, PARTLY: "weather-few-clouds" + night, CLOUDY: "weather-overcast",
            FOG: "weather-fog", HAZE: "weather-haze" + night, SNOW: "weather-snow", STORM: "weather-storm",
            RAIN: "weather-showers-scattered" + night if showers else "weather-showers"}[condition]


def forecast_icon(condition, day, chance):
    """For an hour or a day to come: a dry one with rain likely shows rain, so that pictures and words agree."""
    if condition not in WET and chance is not None and chance >= LIKELY:
        condition = RAIN
    return icon(condition, day, chance is not None and chance < SHOWERS)


def word(condition, day=True):
    return {CLEAR: "Sunny" if day else "Clear", PARTLY: "Partly cloudy", CLOUDY: "Cloudy", FOG: "Fog", HAZE: "Haze",
            RAIN: "Rain", SNOW: "Snow", STORM: "Thunderstorm"}[condition]


def fahrenheit(choice=None, environ=None):
    """The chosen units; without a choice °F only where the measures (LC_MEASUREMENT, Settings > Region) are the United
    States'. The language alone does not say: many computers elsewhere speak American English."""
    if choice in ("c", "f"):
        return choice == "f"
    environ = os.environ if environ is None else environ
    return "_US" in (environ.get("LC_ALL") or environ.get("LC_MEASUREMENT") or "")


def whole(value):
    return int(math.floor(value + 0.5))


def degrees(celsius, f=False):
    return "%d°" % whole(celsius * 9 / 5 + 32 if f else celsius)


def wind(kmh, f=False):
    return "%d mph" % whole(kmh / 1.609344) if f else "%d km/h" % whole(kmh)


# ----------------------------------------------------------------- the place --
PLACE = re.compile(r"(-?\d{1,2}(?:\.\d+)?),(-?\d{1,3}(?:\.\d+)?) ([^|]+)(?:\|(.*))?")


class Place:
    __slots__ = ("lat", "lon", "name", "region", "chosen")

    def __init__(self, lat, lon, name, region="", chosen=True):
        self.lat, self.lon, self.name, self.region, self.chosen = round(lat, 2), round(lon, 2), name, region, chosen

    @property
    def where(self):
        return [self.lat, self.lon]


def one_line(text, most=80):
    text = "".join(c if c.isprintable() else " " for c in text) if isinstance(text, str) else ""
    return " ".join(text.replace("|", " ").split())[:most]


def write_place(lat, lon, name, region=""):
    """What weather_place says for it."""
    return "%.4f,%.4f %s|%s" % (lat, lon, one_line(name), one_line(region))


def read_place(text):
    found = PLACE.fullmatch((text or "").strip())
    if found is None:
        return None
    lat, lon = float(found.group(1)), float(found.group(2))
    if abs(lat) > 90 or abs(lon) > 180:
        return None
    return Place(lat, lon, found.group(3).strip(), (found.group(4) or "").strip())


def zone_place():
    """The time zone's main city, or None (UTC)."""
    from kitesettings import nightlight
    zone = nightlight.time_zone()
    where = nightlight.coordinates(zone)
    return Place(where[0], where[1], zone.split("/")[-1].replace("_", " "), "", chosen=False) if where else None


def place(values):
    """VALUES: shellconf.values()."""
    return read_place(values.get(PLACE_KEY)) or zone_place()


# ------------------------------------------------------------------ the file --
def installed():
    return os.access(PROGRAM, os.X_OK)


def path():
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, "kite", "weather", "forecast.json")


def write(data):
    folder = os.path.dirname(path())
    os.makedirs(folder, mode=0o700, exist_ok=True)
    fd, new = tempfile.mkstemp(prefix=".forecast", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, separators=(",", ":"))
        os.replace(new, path())
    except BaseException:
        os.unlink(new)
        raise


def number(value):
    return value if type(value) in (int, float) and math.isfinite(value) else None


def _rows(data, name, numbers):
    """The rows of a list that have what is needed (a file written by an older kite-weather, or damaged)."""
    rows = data.get(name)
    return [r for r in rows if isinstance(r, dict) and r.get("k") in CONDITIONS and
            all(number(r.get(n)) is not None for n in numbers)] if isinstance(rows, list) else []


def read(where=None):
    """The forecast, or None: there is none, or it is for another place than WHERE."""
    try:
        with open(path(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(data, dict) or number(data.get("fetched")) is None or (where and data.get("place") != where):
        return None
    data["hours"] = _rows(data, "hours", ("t", "c", "f", "h", "w"))
    data["days"] = _rows(data, "days", ("t", "lo", "hi", "rise", "set"))
    seen = data.get("seen")
    data["seen"] = seen if isinstance(seen, dict) and number(seen.get("t")) is not None else None
    quarters = data.get("quarters")
    data["quarters"] = [q for q in quarters if isinstance(q, list) and len(q) == 2 and None not in map(number, q)] \
        if isinstance(quarters, list) else []
    return data if data["hours"] else None


# ------------------------------------------------------------ what it is like --
def is_day(data, at):
    for day in data["days"]:
        if day["t"] <= at < day["t"] + 86400:
            return day["rise"] <= at < day["set"]
    return 6 <= local(data, at).hour < 18


def local(data, at):
    """AT as the clocks of the place show it."""
    try:
        import zoneinfo
        return datetime.datetime.fromtimestamp(at, zoneinfo.ZoneInfo(data["zone"]))
    except Exception:                   # noqa: BLE001 - a zone this computer does not know: its own
        return datetime.datetime.fromtimestamp(at)


def seen(data, at):
    """The airport's report, while it says what it is like at AT."""
    report = data["seen"]
    return report if report and -600 <= at - report["t"] <= SEEN_FOR else None


def now(data, at=None):
    """{"c", "f" (as it feels), "h", "w", "k", "day", "p", "lo", "hi", "icon", "word", "station"} at AT (now), or None:
    the forecast does not reach there."""
    at = time.time() if at is None else at
    hours = data["hours"]
    here = next((i for i, h in enumerate(hours) if h["t"] <= at < h["t"] + 3600), None)
    if here is None or at - data["fetched"] > TOO_OLD:
        return None
    a = hours[here]
    b = hours[here + 1] if here + 1 < len(hours) and hours[here + 1]["t"] == a["t"] + 3600 else a
    part = (at - a["t"]) / 3600
    out = {k: a[k] + (b[k] - a[k]) * part for k in ("c", "f", "h", "w")}
    report = seen(data, at)
    out["k"], out["p"], out["day"], out["station"] = a["k"], number(a.get("p")), is_day(data, at), None
    if report:
        out["station"] = report.get("station")
        if report.get("k") in CONDITIONS:
            out["k"] = report["k"]
        if number(report.get("w")) is not None:
            out["w"] = report["w"]
    today = next((d for d in data["days"] if d["t"] <= at < d["t"] + 86400), None)
    out["lo"], out["hi"] = (min(today["lo"], out["c"]), max(today["hi"], out["c"])) if today else (None, None)
    showers = out["k"] == a["k"] and out["p"] is not None and out["p"] < SHOWERS
    out["icon"], out["word"] = icon(out["k"], out["day"], showers), word(out["k"], out["day"])
    return out


def coming(data, count, at=None):
    """The COUNT hours after this one: [{"t", "c", "p", "icon", "word"}]."""
    at = time.time() if at is None else at
    out = []
    for h in data["hours"]:
        if h["t"] > at:
            p = number(h.get("p"))
            out.append({"t": h["t"], "c": h["c"], "p": p, "icon": forecast_icon(h["k"], is_day(data, h["t"]), p),
                        "word": word(h["k"], is_day(data, h["t"]))})
    return out[:count]


def days(data, count, at=None):
    """Today and the days after it: [{"t", "lo", "hi", "p", "icon", "word"}]."""
    at = time.time() if at is None else at
    return [{"t": d["t"], "lo": d["lo"], "hi": d["hi"], "p": number(d.get("p")),
             "icon": forecast_icon(d["k"], True, number(d.get("p"))), "word": word(d["k"])}
            for d in data["days"] if d["t"] + 86400 > at][:count]


def line(data, clock, at=None):
    """One line about the hours to come. CLOCK(a datetime) writes a time of day."""
    at = time.time() if at is None else at
    current = now(data, at)
    if current is None:
        return ""
    wet = current["k"] in WET
    soon = _change(data["quarters"], at, wet if seen(data, at) else None)
    if soon and current["k"] != SNOW:
        verb, minutes = soon
        if minutes > 60:                # "in about 120 minutes" is no way to say it
            return "Rain %s around %s" % (verb, clock(local(data, at + minutes * 60)))
        return "Rain %s in about %d minutes" % soon
    window = [h for h in data["hours"] if h["t"] > at and h["t"] < at + AHEAD]
    if wet:
        return "%s likely now" % ("Snow" if current["k"] == SNOW else "Rain")
    rain = next((h for h in window if h["k"] in WET or (number(h.get("p")) or 0) >= LIKELY), None)
    cool = None if current["f"] < VERY_HOT else next((h for h in window if h["f"] < VERY_HOT), window[-1] if window else None)
    if rain:
        words = "%s likely from around %s" % ("Snow" if rain["k"] == SNOW else "Rain", clock(local(data, rain["t"])))
        return words + ". Very hot until then" if cool and cool["t"] >= rain["t"] else words
    if cool:
        return "Very hot until %s" % clock(local(data, cool["t"]))
    return "Dry for the next few hours"


def _change(quarters, at, wet):
    """("starting" or "stopping", minutes) from the rain of each 15 minutes, or None. WET: what the airport says, which
    has to agree."""
    here = next((q for q in quarters if q[0] <= at < q[0] + 900), None)
    if here is None:
        return None
    raining = here[1] >= WET_QUARTER
    if wet is not None and wet != raining:
        return None
    other = next((q for q in quarters if here[0] < q[0] <= at + SOON and (q[1] >= WET_QUARTER) != raining), None)
    if other is None:
        return None
    return "stopping" if raining else "starting", max(5, -(-int(other[0] - at) // 300) * 5)
