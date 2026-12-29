"""What the weather looks like: the taskbar's button, the pop-up, the card over the notifications, its rows in Settings
and the search for a place. Needs a display."""
import os
import sys
import time
import types

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
gi = pytest.importorskip("gi")
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

if not Gtk.init_check([])[0]:
    pytest.skip("no display", allow_module_level=True)
import test_weather as T  # noqa: E402
from kiteshell import weather, weatherstate as W  # noqa: E402

home = T.home


def texts(widget):
    out = [widget.get_text()] if isinstance(widget, Gtk.Label) and widget.get_visible() else []
    if isinstance(widget, Gtk.Container) and widget.get_visible():
        for child in widget.get_children():
            out += texts(child)
    return [t for t in out if t]


def settle(ms=60):
    loop = GLib.MainLoop()
    GLib.timeout_add(ms, loop.quit)
    loop.run()


@pytest.fixture
def service(monkeypatch):
    now = time.time()
    monkeypatch.setattr(T, "DAY", int(now) // 86400 * 86400 - 25200)
    if now - T.DAY >= 86400:
        monkeypatch.setattr(T, "DAY", T.DAY + 86400)
    monkeypatch.setattr(T, "NOW", int(now))
    place = W.Place(-6.17, 106.8, "Jakarta", "Indonesia")
    return types.SimpleNamespace(on=True, there=True, place=place, data=T.look(reports=[T.report()]), fahrenheit=False,
                                 process=None, failed=0, listeners=[], asks=[],
                                 now=lambda: W.now(made.data) if made.data else None,
                                 nothing=lambda: "No forecast yet.", asked=lambda: made.asks.append(1), open=lambda: None)


@pytest.fixture(autouse=True)
def _made(request):
    global made
    made = request.getfixturevalue("service")


def test_the_button():
    button = weather._make_button(made)
    button.fill()
    assert texts(button.get_child()) == ["32°", "Partly cloudy"]
    assert button.image.get_icon_name()[0].startswith("weather-few-clouds")
    assert button.get_tooltip_text().startswith("Jakarta: 32°, partly cloudy")
    button.set_compact(True)
    assert texts(button.get_child()) == ["32°"]
    button.set_compact(False)
    made.fahrenheit = True
    button.fill()
    assert texts(button.get_child())[0] == "89°"          # 31.8 °C: the airport's 32, a little faded
    made.data = None
    button.fill()
    assert texts(button.get_child()) == ["Weather", "No forecast"]


def test_the_card_over_the_notifications():
    told = []
    strip = weather._make_strip(made, lambda: told.append(1))
    assert strip.begin() and made.asks == [1] and strip.fill in made.listeners
    folded = strip.height()
    assert folded > 0 and "Jakarta" in texts(strip) and "Today" not in texts(strip)
    strip.head.clicked()
    assert strip.height() > folded and told and "Today" in texts(strip)
    strip.begin()
    assert not strip.unfolded and len(made.listeners) == 1
    made.on = False
    strip.fill()
    assert not strip.get_visible() and strip.height() == 0
    strip.end()
    assert not made.listeners


def test_the_pop_up_has_as_many_days_as_there_is_room_for(monkeypatch):
    from kiteshell import popup
    monkeypatch.setattr(popup.Popup, "__init__", lambda self, app: setattr(self, "app", app))
    made.app = None
    made.data["days"] = [dict(made.data["days"][0], t=T.DAY + 86400 * i) for i in range(7)]
    card = weather._make_card(made)
    box = card.build()
    card.room = 2000
    card.fill()
    shown = texts(box)
    assert shown[:2] == ["Jakarta", "Indonesia"] and "Today" in shown and "airport WIHH" in " ".join(shown)
    days = [parts[0].get_visible() for parts in card.days.rows]
    assert days == [True] * 7
    card.room = 420
    card.fit()
    assert 2 <= sum(parts[0].get_visible() for parts in card.days.rows) < 7
    made.data = None
    card.fill()
    assert "No forecast yet." in texts(box) and "Today" not in texts(box)


def settings(monkeypatch, shell):
    from kitesettings import looks
    from kitesettings.pages import appearance
    saved = []
    monkeypatch.setattr(looks, "shell_choices", lambda: dict(shell))
    monkeypatch.setattr(appearance.util, "wf_set", lambda _s, k, v: saved.append((k, v)) or True)
    monkeypatch.setattr(appearance.util, "wf_unset", lambda _s, k: saved.append((k, None)) or True)
    page = appearance.Page(None)
    monkeypatch.setattr(page, "save", lambda work: work())
    page.build()
    page.weather_place.show_all()
    return page, saved


def test_its_rows_in_settings(monkeypatch):
    page, saved = settings(monkeypatch, {W.PLACE_KEY: "48.85,2.35 Paris|France"})
    page.show_weather({W.PLACE_KEY: "48.85,2.35 Paris|France"})
    assert {"weather", "weather-place", "weather-units"} <= {r[0] for r in page.rows} & set(page.anchors)
    assert "Paris" in texts(page.weather_place) and page.weather.get_active()
    from kitesettings import weatherplace
    answers = iter(["1,2 Rome|Italy", weatherplace.FROM_ZONE, None])
    monkeypatch.setattr(weatherplace, "choose", lambda _w, _c: next(answers))
    for _ in range(3):
        page.on_weather_place(None)
    page.on_weather_units("f")
    page.on_weather_units("")
    assert saved == [(W.PLACE_KEY, "1,2 Rome|Italy"), (W.PLACE_KEY, None), (W.UNITS_KEY, "f"), (W.UNITS_KEY, None)]


def test_no_rows_without_the_extra(monkeypatch):
    monkeypatch.setattr(W, "PROGRAM", "/nonexistent")
    page, _saved = settings(monkeypatch, {})
    assert not any(r[0].startswith("weather") for r in page.rows)
    assert not page.weather_section.get_visible()


def test_the_search_for_a_place(monkeypatch):
    from kitesettings import weatherplace
    monkeypatch.setattr(weatherplace, "PAUSE_MS", 10)
    asked = []

    def find(words):
        asked.append(words)
        return None if words == "off" else [] if words == "zz" else [("1.0000,2.0000 Rome|Italy", "Rome", "Italy")]
    monkeypatch.setattr(weatherplace, "find", find)
    dialog = weatherplace.Chooser(None, "48.85,2.35 Paris|France")
    rows = dialog.list.get_children()
    assert rows[0].value.startswith("48.85") and dialog.list.get_selected_row() is rows[0]
    dialog.entry.set_text("r")
    settle()
    assert not asked                    # one letter is not sent
    for text in ("ro", "rom", "rome"):
        dialog.entry.set_text(text)
    settle(150)
    assert asked == ["rome"] and dialog.list.get_selected_row().value == "1.0000,2.0000 Rome|Italy"
    dialog.entry.set_text("zz")
    settle(150)
    assert not dialog.list.get_children() and dialog.words.get_text() == "Nothing found" and not dialog.ok.get_sensitive()
    dialog.entry.set_text("off")
    settle(150)
    assert "cannot be reached" in dialog.words.get_text()
    dialog.on_enter(None)
    settle(100)
    assert asked == ["rome", "zz", "off", "off"]
    dialog.end()
