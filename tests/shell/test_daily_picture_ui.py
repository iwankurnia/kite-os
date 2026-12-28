"""Where the picture of the day is seen: its switch in Settings > Appearance, its words on the lock screen, its rows in
the desktop's menu. Needs a display."""
import json
import os
import sys
import types

import pytest

KITE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "packages", "kite-shell", "usr", "lib", "kite"))
sys.path[:0] = [os.path.join(KITE, "shell"), os.path.join(KITE, "ui")]
gi = pytest.importorskip("gi")
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

if not Gtk.init_check([])[0]:
    pytest.skip("no display", allow_module_level=True)
from kiteshell import dailystate as S  # noqa: E402

ONE = {"id": "Temple", "title": "Carved in sandstone", "place": "A temple", "credit": "© Someone/Agency",
       "link": "https://www.bing.com/search?q=x"}


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    for name in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_RUNTIME_DIR"):
        monkeypatch.setenv(name, str(tmp_path / name))
    os.makedirs(tmp_path / "XDG_CONFIG_HOME" / "kite")
    S.write_feed([ONE], 1)
    monkeypatch.setenv("KITE_SHELL_CONFIG", "/nonexistent/kite-shell-config")
    return tmp_path


def settle(ms=100):
    loop = GLib.MainLoop()
    GLib.timeout_add(ms, loop.quit)
    loop.run()


def words(widget):
    out = [widget.get_text()] if isinstance(widget, Gtk.Label) else []
    if isinstance(widget, Gtk.Container):
        widget.forall(lambda child: out.extend(words(child)))
    return out


# ---------------------------------------------------------------- Settings --
@pytest.fixture
def page(monkeypatch):
    from kitesettings.app import load_pages
    monkeypatch.setattr(S, "installed", lambda: True)
    page = next(p for p in load_pages(None) if p.id == "appearance")
    page.saved = []
    monkeypatch.setattr(page, "set_shell", lambda key, value: page.saved.append((key, str(value).lower())))
    page.kept = page.build()                # (without a hold on it GTK takes it apart)
    page.kept.show_all()
    return page


def test_the_switch_and_the_slideshow_end_each_other(page):
    page.slideshow.set_quietly(True)
    page.daily.set_active(True)
    settle()
    assert (S.KEY, "true") in page.saved and ("slideshow_minutes", "0") in page.saved and not page.slideshow.get_active()
    page.saved.clear()
    page.shell["slideshow_folder"] = "/pictures"
    page.slideshow.set_active(True)
    settle()
    assert (S.KEY, "false") in page.saved and not page.daily.get_active()


def test_another_wallpaper_ends_it(page):
    page.daily.set_quietly(True)
    page.set_wallpaper("/usr/share/backgrounds/kite/coast.jpg")
    assert page.saved == [(S.KEY, "false")] and not page.daily.get_active()


def test_todays_picture_chosen_in_the_list_is_no_other_wallpaper(page, home):
    page.daily.set_quietly(True)
    page.set_wallpaper(S.picture_path("Temple"))
    assert page.saved == [] and page.daily.get_active() and not (home / "XDG_CONFIG_HOME" / "kite" / "desktop.json").exists()


def test_the_row_says_what_the_picture_is(page, home):
    config = home / "XDG_CONFIG_HOME" / "kite"
    page.show_daily()
    assert not page.daily.get_active() and "Bing" in " ".join(words(page.daily_row))
    (config / "shell.ini").write_text("[kite-shell]\n%s = true\n" % S.KEY)
    page.show_daily()
    assert page.daily.get_active() and "on its way" in " ".join(words(page.daily_row)) and page.saved == []
    (config / "desktop.json").write_text(json.dumps({"wallpaper": S.picture_path("Temple")}))
    page.show_daily()
    said = " ".join(words(page.daily_row))
    assert "Carved in sandstone" in said and "© Someone/Agency" in said
    assert page.own_name(S.picture_path("Temple")) == "Carved in sandstone" and page.own_name("/a.jpg") == "Your picture"


def test_without_the_extra_there_is_no_row(monkeypatch):
    from kitesettings.app import load_pages
    monkeypatch.setattr(S, "installed", lambda: False)
    page = next(p for p in load_pages(None) if p.id == "appearance")
    kept = page.build()
    kept.show_all()
    assert not page.daily_row.get_visible() and "daily" not in [r[0] for r in page.rows]
    page.show_daily()
    page.end_daily()
    monkeypatch.setattr(S, "installed", lambda: True)          # App Centre installs it while Settings is open
    page.shown()
    assert page.daily_row.get_visible()
    assert next(p for p in load_pages(None) if p.id == "appearance").rows[-1][:2] == ("daily", "Picture of the day")
    assert "Picture of the day" in words(page.daily_row)
    page.hidden()


# --------------------------------------------------------- the lock screen --
def screen(width=1366, height=768):
    from kitelock import ui
    view = ui.Screen("/nonexistent.jpg", lambda _t: None)
    window = Gtk.OffscreenWindow()
    view.set_size_request(width, height)
    window.add(view)
    window.show_all()
    return window, view


def test_the_lock_screen_says_whose_picture_it_is():
    window, view = screen()
    view.set_caption(*S.lines(ONE))
    settle()
    assert words(view.caption) == ["Carved in sandstone", "A temple · © Someone/Agency"]
    assert view.caption.get_reveal_child() and view.caption.get_visible()
    view.show_stage("card", animate=False)
    assert not view.caption.get_reveal_child()
    view.show_stage("clock", animate=False)
    assert view.caption.get_reveal_child()
    window.destroy()


def test_any_other_picture_has_no_words():
    window, view = screen()
    view.set_caption("", "")
    assert view.caption is None
    view.show_stage("card", animate=False)
    window.destroy()


def test_not_under_what_is_playing():
    window, view = screen(700, 900)
    view.set_caption("A title that is quite long, for a picture", "Somewhere far away in a country · © Someone/Agency")
    settle()
    assert view.caption.get_visible()
    view.set_media({"name": "x", "title": "A song", "artist": "Somebody", "status": "Playing", "app": "Music"})
    settle()
    view.place_card()
    assert not view.caption.get_visible()
    view.set_media(None)
    view.place_card()
    assert view.caption.get_visible()
    window.destroy()


def test_a_fault_in_the_words_does_not_stop_the_lock(monkeypatch):
    import importlib.machinery
    import importlib.util
    loader = importlib.machinery.SourceFileLoader("kite_lock_daily", os.path.join(KITE, "shell", "kite-lock"))
    lock = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(lock)
    assert lock.about(S.picture_path("Temple")) == ("Carved in sandstone", "A temple\n© Someone/Agency")
    assert lock.about(None) == ("", "") and lock.about("/usr/share/backgrounds/kite/bloom.jpg") == ("", "")
    monkeypatch.setattr(S, "about", lambda _p: 1 / 0)
    assert lock.about(S.picture_path("Temple")) == ("", "")


# ------------------------------------------------------ the desktop's menu --
def menu(one, others=True):
    from kiteshell import desktop
    told = []
    daily = types.SimpleNamespace(on=True, about=lambda: one, others=lambda: others, next=lambda: told.append("next"),
                                  hide=lambda: told.append("hide"))
    me = types.SimpleNamespace(new_menu=Gtk.Menu, separator=lambda m: m.append(Gtk.SeparatorMenuItem()),
                               open_link=told.append)
    me.item = types.MethodType(desktop.Desktop.item, me)
    made = desktop.Desktop.daily_menu(me, daily)
    rows = {words(r)[0]: r for r in made.get_children() if words(r)}
    return rows, told, made                 # (without a hold on it GTK takes it apart)


def test_the_desktops_menu():
    rows, told, _made = menu(ONE)
    assert list(rows) == ["Carved in sandstone", "A temple · © Someone/Agency", "Learn more in the browser", "Next picture",
                          "Don’t show this again"]
    for name in list(rows)[2:]:
        assert rows[name].get_sensitive()
        rows[name].activate()
    settle()
    assert told == [ONE["link"], "next", "hide"]


def test_the_desktops_menu_before_the_first_picture_and_with_only_one():
    rows, _told, _made = menu(None, others=False)
    assert list(rows) == ["Next picture", "Don’t show this again"] and not any(r.get_sensitive() for r in rows.values())
    rows, _told, _made = menu(dict(ONE, link=""), others=False)
    assert "Learn more in the browser" not in rows and not rows["Don’t show this again"].get_sensitive()
