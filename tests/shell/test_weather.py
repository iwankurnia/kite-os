"""The weather (the extra kite-weather): what a forecast and an airport's report say, which picture goes with it, when it
is asked for, and what the taskbar and the notifications show. No network: answers of ours."""
import json
import os
import subprocess
import sys
import types

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
KITE = os.path.join(ROOT, "packages", "kite-shell", "usr", "lib", "kite")
EXTRA = os.path.join(ROOT, "packages", "kite-weather", "usr", "lib", "kite", "weather")
ICONS = os.path.join(ROOT, "packages", "kite-shell", "usr", "share", "icons", "KiteOS", "scalable", "status")
os.environ["KITE_SHELL_LIB"] = os.path.join(KITE, "shell")
sys.path[:0] = [os.path.join(KITE, "shell"), os.path.join(KITE, "ui"), os.path.join(KITE, "webapps"), EXTRA]

pytest.importorskip("gi")
import kiteweather as K  # noqa: E402
from kiteshell import checkin, shellconf, weather, weatherstate as W  # noqa: E402
from kitewebapps import fetch  # noqa: E402

DAY = 1_798_563_600                     # midnight in Jakarta, 30 December 2026
NOW = DAY + 14 * 3600 + 1200            # 14:20 there
PROGRAM = os.path.join(EXTRA, "kite-weather")


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    for name in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_RUNTIME_DIR"):
        monkeypatch.setenv(name, str(tmp_path / name))
    monkeypatch.setattr(W, "PROGRAM", PROGRAM)
    return tmp_path


def answer(models=K.MODELS, code=1, **more):
    """Open-Meteo's, for two days; MORE: a value, or a list for the models."""
    times = [DAY + 3600 * i for i in range(48)]
    values = dict(temperature_2m=30, apparent_temperature=34, relative_humidity_2m=70, weather_code=code,
                  precipitation_probability=20, precipitation=0, visibility=20000, wind_speed_10m=10)
    values.update(more)
    hourly = {"time": times}
    for name, value in values.items():
        for i, model in enumerate(models):
            hourly["%s_%s" % (name, model) if len(models) > 1 else name] = \
                [value[i] if isinstance(value, list) else value] * 48
    daily = {"time": [DAY, DAY + 86400]}
    for name, value in dict(temperature_2m_min=25, temperature_2m_max=33, weather_code=61, precipitation_probability_max=80,
                            sunrise=0, sunset=0).items():
        for model in models:
            row = [value, value]
            if name in ("sunrise", "sunset"):
                row = [DAY + d * 86400 + (6 if name == "sunrise" else 18) * 3600 for d in (0, 1)]
            daily["%s_%s" % (name, model) if len(models) > 1 else name] = row
    return json.dumps({"timezone": "Asia/Jakarta", "utc_offset_seconds": 25200, "hourly": hourly, "daily": daily,
                       "minutely_15": {"time": [NOW - 300 + 900 * i for i in range(12)], "precipitation": [0.0] * 12}})


def report(**more):
    return dict({"icaoId": "WIHH", "obsTime": NOW - 1200, "temp": 32, "dewp": 25, "wspd": 10, "visib": "6+", "wxString": None,
                 "cover": "SCT", "lat": -6.27, "lon": 106.89}, **more)


class Getter:
    def __init__(self, forecast=None, reports=(), status=200):
        self.forecast, self.reports, self.status, self.asked = forecast or answer(), reports, status, []

    def get(self, url, _most, _kind):
        self.asked.append(url)
        body = self.forecast if url.startswith(K.FORECAST) else json.dumps(self.reports)
        return types.SimpleNamespace(status=self.status, body=body.encode())


def look(**more):
    K.look(-6.17, 106.8, getter=Getter(**more), now=NOW)
    return W.read([-6.17, 106.8])


# ------------------------------------------------------- pictures and words --
@pytest.mark.parametrize("code,sight,raining,condition", [
    (0, None, False, "clear"), (1, None, False, "partly"), (2, 9000, False, "partly"), (3, None, False, "cloudy"),
    (45, None, False, "fog"), (48, 9000, False, "fog"), (0, 4000, False, "haze"), (3, 4000, True, "cloudy"),
    (51, 1000, True, "rain"), (65, None, True, "rain"), (80, None, True, "rain"), (71, None, False, "snow"),
    (86, None, False, "snow"), (95, 100, True, "storm"), (99, None, True, "storm")])
def test_a_code_is_a_condition(code, sight, raining, condition):
    assert K.from_code(code, sight, raining) == condition


@pytest.mark.parametrize("words,cover,sight,condition", [
    ("", "FEW", 9000, "clear"), ("", "CAVOK", None, "clear"), ("", "SCT", None, "partly"), ("", "OVC", None, "cloudy"),
    ("-RA BR", "BKN", 3000, "rain"), ("+TSRA", "BKN", 2000, "storm"), ("VCTS", "SCT", None, "partly"), ("HZ", "FEW", 4000, "haze"),
    ("", "FEW", 3000, "haze"), ("FG", "OVC", 200, "fog"), ("-SN", "OVC", None, "snow"), ("", "", None, None)])
def test_an_airports_words_are_a_condition(words, cover, sight, condition):
    assert K.from_report(words, cover, sight) == condition


def test_every_picture_is_there_by_day_and_by_night():
    names = {W.icon(c, day, showers) for c in W.CONDITIONS for day in (True, False) for showers in (True, False)}
    assert len(names) == 13
    for name in names:
        assert os.path.isfile(os.path.join(ICONS, name + ".svg")), name
    assert W.icon(W.CLEAR, True) != W.icon(W.CLEAR, False)
    assert W.word(W.CLEAR, True) == "Sunny" and W.word(W.CLEAR, False) == "Clear"
    assert all(W.word(c) for c in W.CONDITIONS)


def test_a_dry_hour_with_rain_likely_shows_rain():
    assert W.forecast_icon(W.PARTLY, True, 40) == "weather-few-clouds"
    assert W.forecast_icon(W.PARTLY, True, 55) == "weather-showers-scattered"
    assert W.forecast_icon(W.CLOUDY, False, 60) == "weather-showers-scattered-night"
    assert W.forecast_icon(W.HAZE, True, 80) == "weather-showers"
    assert W.forecast_icon(W.STORM, True, 80) == "weather-storm"
    assert W.forecast_icon(W.CLEAR, True, None) == "weather-clear"


def test_the_weather_most_models_expect():
    assert K.most_common(["clear", "rain", "rain"]) == "rain"
    assert K.most_common(["clear", "rain"]) == "clear"                  # best_match says between equals
    assert K.most_common([None, "rain", "clear", "clear", "rain"]) == "rain"
    assert K.most_common(["partly", "clear", "clear", "rain", "rain"]) == "rain"        # else the worse
    assert K.most_common(["fog", "haze", "cloudy"]) == "fog"
    assert K.most_common([None]) is None


def test_the_units_follow_the_region_and_never_the_language():
    assert not W.fahrenheit(environ={"LANG": "en_US.UTF-8"})
    assert W.fahrenheit(environ={"LANG": "en_GB.UTF-8", "LC_MEASUREMENT": "en_US.UTF-8"})
    assert not W.fahrenheit("c", {"LC_ALL": "en_US.UTF-8"}) and W.fahrenheit("f", {})
    assert (W.degrees(-0.4), W.degrees(26.5), W.degrees(0, True)) == ("0°", "27°", "32°")
    assert (W.wind(10), W.wind(16.1, True)) == ("10 km/h", "10 mph")


# ----------------------------------------------------------------- the place --
def test_a_place_goes_into_the_settings_and_comes_back():
    text = W.write_place(-6.9222, 107.60694, "Bandung", "West Java, Indonesia")
    place = W.read_place(text)
    assert (place.where, place.name, place.region, place.chosen) == ([-6.92, 107.61], "Bandung", "West Java, Indonesia", True)
    assert W.read_place(W.write_place(0, 0, "A|b\nc", "")).name == "A b c"
    for bad in ("", None, "Bandung", "91,0 X", "1,181 X", "1,2", "1,2 |x"):
        assert W.read_place(bad) is None, bad


def test_without_a_choice_it_is_the_time_zones_city(monkeypatch):
    from kitesettings import nightlight
    monkeypatch.setattr(nightlight, "time_zone", lambda: "America/New_York")
    monkeypatch.setattr(nightlight, "coordinates", lambda zone: (40.7142, -74.0064))
    place = W.place({})
    assert (place.name, place.where, place.chosen) == ("New York", [40.71, -74.01], False)
    assert W.place({W.PLACE_KEY: "1,2 Here|"}).name == "Here"
    monkeypatch.setattr(nightlight, "coordinates", lambda zone: None)       # UTC is nowhere
    assert W.place({}) is None


# --------------------------------------------------------------- the forecast --
def test_the_middle_of_the_models_and_missing_values():
    data = K.parse(answer(temperature_2m=[30, 31, None, 40, 32], weather_code=[1, 3, 3, None, 3]))
    hour = data["hours"][0]
    assert (hour["c"], hour["k"], len(data["hours"]), len(data["days"])) == (31.5, "cloudy", 48, 2)
    assert K.parse(answer(models=("best_match",)))["hours"][0]["c"] == 30
    gone = json.loads(answer(models=("best_match",)))
    gone["hourly"]["temperature_2m"][3] = None
    assert len(K.parse(json.dumps(gone))["hours"]) == 47


@pytest.mark.parametrize("text", ["", "<html>", "[]", "{}", '{"error": true, "reason": "x"}', '{"hourly": 3}',
                                  '{"hourly": {"time": ["a"]}, "daily": {}}'])
def test_what_is_no_forecast_is_an_error_and_leaves_the_last_one(text):
    look()
    with pytest.raises(fetch.Failed):
        look(forecast=text or " ")
    assert W.read([-6.17, 106.8])["fetched"] == NOW


def test_what_is_sent():
    getter = Getter()
    K.look(-6.17, 106.8, getter=getter, now=NOW)
    assert len(getter.asked) == 2
    assert "latitude=-6.17&longitude=106.80&" in getter.asked[0] and getter.asked[0].startswith("https://")
    assert "bbox=-6.44,106.53,-5.90,107.07&" in getter.asked[1]


def test_the_airports_report_says_what_it_is_like_now():
    data = look(reports=[report()])
    now = W.now(data, NOW)
    assert (now["k"], now["word"], now["station"], round(now["c"])) == ("partly", "Partly cloudy", "WIHH", 32)
    assert round(now["w"], 1) == 18.5
    # two degrees more than the models said: less in the next hours, nothing after three
    warm = [round(h["c"], 1) for h in data["hours"] if h["t"] > NOW][:4]
    assert warm == [31.6, 30.9, 30.2, 30]
    assert W.now(data, NOW + 90 * 60)["station"] is None                # (it was 20 minutes old then)


def test_another_airport_or_an_old_report_does_not_count():
    assert look(reports=[report(lat=-7.5)])["seen"] is None
    assert look(reports=[report(obsTime=NOW - 6000)])["seen"] is None
    near = report(icaoId="NEAR", lat=-6.18, lon=106.81, obsTime=NOW - 3000)
    assert look(reports=[report(), near, dict(near, obsTime=NOW - 1000, temp=20)])["seen"]["c"] == 20
    assert look(reports=[{"icaoId": 3}, None, report(temp=None)])["seen"] is None


def test_the_forecast_alone_is_weather_too():
    class Half(Getter):
        def get(self, url, most, kind):
            if url.startswith(K.REPORTS):
                raise fetch.Failed(fetch.UNREACHABLE)
            return super().get(url, most, kind)
    K.look(-6.17, 106.8, getter=Half(), now=NOW)
    now = W.now(W.read(), NOW)
    assert (now["k"], now["station"], now["c"], now["lo"], now["hi"]) == ("partly", None, 30, 25, 33)


def test_night_and_day_and_the_hours_to_come():
    data = look(forecast=answer(code=0))
    assert W.now(data, NOW)["icon"] == "weather-clear"
    assert W.now(data, DAY + 20 * 3600)["icon"] == "weather-clear-night"
    hours = W.coming(data, 8, NOW)
    assert [W.local(data, h["t"]).hour for h in hours] == [15, 16, 17, 18, 19, 20, 21, 22]
    assert hours[2]["icon"] == "weather-clear" and hours[3]["icon"] == "weather-clear-night"
    days = W.days(data, 7, NOW)
    assert [W.local(data, d["t"]).day for d in days] == [30, 31] and days[0]["icon"] == "weather-showers"
    assert len(W.days(data, 7, DAY + 90000)) == 1


def test_an_old_forecast_is_no_weather():
    data = look()
    assert W.now(data, NOW + 5 * 3600) is not None
    assert W.now(data, NOW + W.TOO_OLD + 60) is None
    assert W.now(data, DAY + 49 * 3600) is None


def test_a_forecast_of_another_place_or_a_damaged_file(home):
    assert W.read() is None
    look()
    assert W.read([1.0, 2.0]) is None
    for text in ("", "[]", "{}", '{"fetched": 1}', '{"fetched": 1, "hours": [1, {"t": 1}], "days": 3}', "[" * 100000):
        with open(W.path(), "w") as f:
            f.write(text)
        assert W.read() is None, text[:40]
    assert os.stat(os.path.dirname(W.path())).st_mode & 0o77 == 0


def hhmm(when):
    return when.strftime("%H:%M")


def test_the_line_of_words():
    assert W.line(look(), hhmm, NOW) == "Dry for the next few hours"
    data = look()
    for h in data["hours"]:
        if h["t"] == DAY + 18 * 3600:
            h["p"] = 60
    assert W.line(data, hhmm, NOW) == "Rain likely from around 18:00"
    for h in data["hours"]:
        h["f"] = 39 if h["t"] < DAY + 19 * 3600 else 30
    assert W.line(data, hhmm, NOW) == "Rain likely from around 18:00. Very hot until then"
    for h in data["hours"]:
        h["p"] = 0
    assert W.line(data, hhmm, NOW) == "Very hot until 19:00"
    assert W.line(look(forecast=answer(code=61)), hhmm, NOW) == "Rain likely now"
    assert W.line(look(forecast=answer(code=73)), hhmm, NOW) == "Snow likely now"


def test_rain_that_begins_or_ends_soon():
    data = look()
    data["quarters"] = [[NOW - 300, 0], [NOW + 600, 0], [NOW + 1500, 0.4]]
    assert W.line(data, hhmm, NOW) == "Rain starting in about 25 minutes"
    data["quarters"] = [[NOW - 300, 0], [NOW + 600, 0], [NOW + 6000, 0.4]]
    assert W.line(data, hhmm, NOW) == "Rain starting around 16:00"
    data["quarters"] = [[NOW - 300, 0], [NOW + 600, 0], [NOW + 1500, 0.4]]
    data["seen"] = {"t": NOW, "k": "rain", "station": "X", "w": None}        # it rains already, says the airport
    assert W.line(data, hhmm, NOW) == "Rain likely now"
    data["quarters"] = [[NOW - 300, 1], [NOW + 600, 0]]
    assert W.line(data, hhmm, NOW) == "Rain stopping in about 10 minutes"


# --------------------------------------------------------------- the program --
def test_places_are_told_apart():
    def one(**more):
        return dict({"name": "Bandung", "admin1": "West Java", "country": "Indonesia", "latitude": 1, "longitude": 2}, **more)
    found = K.places(json.dumps({"results": [one(), one(admin2="Kota X"), one(name=""), one(latitude=None), 3]}))
    assert [(p["name"], p["region"]) for p in found] == [("Bandung", "West Java, Indonesia"),
                                                         ("Bandung", "Kota X, West Java, Indonesia")]
    assert K.places('{"generationtime_ms": 1}') == []
    with pytest.raises(ValueError):
        K.places('{"error": true}')
    getter = Getter()
    assert K.find(" a ", getter) == [] and not getter.asked


def test_wrong_words():
    for words in ([], ["look"], ["look", "x", "1"], ["look", "91", "1"], ["look", "nan", "1"], ["find"], ["other", "1", "2"]):
        assert subprocess.run([sys.executable, PROGRAM] + words, stderr=subprocess.DEVNULL, check=False).returncode == 2, words


# --------------------------------------------------------------------- when --
class Fake:
    """A shell without GTK: what the module asks for and what it does."""

    def __init__(self, monkeypatch):
        self.jobs, self.looks, self.heard = [], [], []
        self.net, self.power, self.locked = "", "balanced", False
        self.values = {W.PLACE_KEY: "-6.17,106.80 Jakarta|Indonesia"}
        m = monkeypatch
        m.setattr(shellconf, "values", lambda: dict(self.values))
        m.setattr(shellconf, "watch", lambda _c: None)
        m.setattr(checkin, "after", lambda s, w, c, name=None: self.jobs.append(s) or c)
        m.setattr(checkin, "cancel", lambda _j: None)
        m.setattr(checkin, "read_power_state", lambda: self.power)
        from kiteshell import dailypicture, drives, quick
        m.setattr(dailypicture, "network", lambda: self.net)
        m.setattr(drives, "locked", lambda: self.locked)
        status = types.SimpleNamespace(listen=self.heard.append, unlisten=self.heard.remove)
        m.setattr(quick, "status", lambda: status)
        m.setattr(weather.Service, "look", lambda s: (self.looks.append(s.place.name), setattr(s, "process", object())))
        m.setattr(weather.Service, "wait_for_unlock", lambda s, on: setattr(s, "lock_watch", int(on)))
        m.setattr(weather.Service, "stop", lambda s: (setattr(s, "process", None), setattr(s, "job", None)))
        self.time = NOW + 60
        m.setattr(weather.time, "time", lambda: self.time)

    def service(self, first=0):
        app = types.SimpleNamespace(parts={}, add_action=lambda _a: None)
        made = weather.Service.__new__(weather.Service)
        signed_in, weather.SIGNED_IN = weather.SIGNED_IN, first
        try:
            made.__init__(app)
        finally:
            weather.SIGNED_IN = signed_in
        return made

    def ended(self, service, worked=True):
        service.process = None
        service.looked(worked)


@pytest.fixture
def fake(monkeypatch):
    return Fake(monkeypatch)


def test_it_looks_at_once_and_then_every_half_hour(fake):
    s = fake.service()
    assert fake.looks == ["Jakarta"] and s.now() is None
    look()
    fake.ended(s)
    assert fake.jobs == [weather.EVERY] and s.data["fetched"] == NOW and s.failed == 0


def test_a_new_forecast_waits_for_its_half_hour(fake):
    look()
    s = fake.service(first=45)
    assert not fake.looks and fake.jobs == [weather.EVERY - 60] and s.now()["word"] == "Partly cloudy"


def test_what_does_not_work_is_tried_again_later_and_later(fake):
    s = fake.service()
    for _ in range(6):
        fake.ended(s, worked=False)
    assert fake.jobs == [900, 1800, 3600, 7200, 10800, 10800]


@pytest.mark.parametrize("power,net", [("saving", ""), ("balanced", "metered"), ("balanced", "offline")])
def test_not_in_battery_saver_nor_on_a_metered_network_unless_it_is_opened(fake, power, net):
    fake.power, fake.net = power, net
    s = fake.service()
    assert not fake.looks and fake.jobs == [weather.EVERY] and s.waiting == (net == "offline")
    s.asked()
    assert fake.looks == ["Jakarta"]


def test_nothing_runs_behind_the_lock_screen(fake):
    fake.locked = True
    s = fake.service()
    assert not fake.looks and not fake.jobs and s.lock_watch and s.job is None
    fake.locked = False
    s.on_due()
    assert fake.looks == ["Jakarta"]


def test_opened_with_a_new_forecast_it_does_not_ask(fake):
    look()
    s = fake.service()
    s.asked()
    assert not fake.looks
    fake.time = NOW + weather.OLD + 1
    s.asked()
    s.asked()                           # one at a time
    assert fake.looks == ["Jakarta"]


def test_another_place_switched_off_and_removed(fake, monkeypatch):
    look()
    s = fake.service()
    fake.values[W.PLACE_KEY] = "48.85,2.35 Paris|France"
    s.on_choices({W.PLACE_KEY})
    assert fake.looks == ["Paris"] and s.data is None and "Fetching" in s.nothing()
    fake.values[W.KEY] = "false"
    s.on_choices({W.KEY})
    assert not s.on and s.process is None and s.there
    fake.values.pop(W.KEY)
    monkeypatch.setattr(W, "PROGRAM", "/nonexistent")
    s.settle()
    assert not s.on and not s.there and s.data is None
    s.asked()
    s.open()
    assert fake.looks == ["Paris"]


# ----------------------------------------------------------------- the package --
def test_every_list_of_extras_has_it_and_the_iso_leaves_it_out():
    for path in ("packages/kite-storage/usr/bin/kite-app-centre", "packages/kite-system/usr/bin/kite-update",
                 "packages/kite-shell/usr/lib/kite/setup/kite-setup-apply",
                 "packages/kite-shell/usr/lib/kite/setup/kitesetup/pages.py"):
        with open(os.path.join(ROOT, path), encoding="utf-8") as f:
            assert '"kite-weather"' in f.read(), path
    with open(os.path.join(ROOT, "build.sh"), encoding="utf-8") as f:
        assert "\nrm -f live/config/packages.chroot/kite-weather_*.deb\n" in f.read()
