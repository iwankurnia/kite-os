"""The picture of the day (the extra kite-daily-picture): Bing's list and what is taken from it, which picture is up,
when it is looked for, and that the person's own choice of a wallpaper always wins. No network: a getter of ours."""
import io
import json
import os
import subprocess
import sys
import time
import types

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
KITE = os.path.join(ROOT, "packages", "kite-shell", "usr", "lib", "kite")
EXTRA = os.path.join(ROOT, "packages", "kite-daily-picture", "usr", "lib", "kite", "daily")
os.environ["KITE_SHELL_LIB"] = os.path.join(KITE, "shell")
sys.path[:0] = [os.path.join(KITE, "shell"), os.path.join(KITE, "ui"), os.path.join(KITE, "webapps"), EXTRA]

PROGRAM = os.path.join(EXTRA, "kite-daily-picture")
pytest.importorskip("gi")
import kitedaily as K  # noqa: E402
from kiteshell import checkin, dailypicture, dailystate as S, shellconf  # noqa: E402
from kitewebapps import fetch  # noqa: E402

NOW = 1_800_000_000


def entry(name="Temple_EN-GB1", day="202612280000", **more):
    return dict({"fullstartdate": day, "urlbase": "/th?id=OHR." + name, "wp": True, "title": "Carved in sandstone",
                 "copyright": "A temple, Gwalior, India (© Images/Shutterstock)",
                 "copyrightlink": "https://www.bing.com/search?q=Gwalior"}, **more)


def listed(*entries):
    return json.dumps({"images": list(entries)})


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    for name in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_RUNTIME_DIR"):
        monkeypatch.setenv(name, str(tmp_path / name))
    program = tmp_path / "program"
    program.write_text("#!/bin/sh\n")
    program.chmod(0o755)
    monkeypatch.setattr(S, "PROGRAM", str(program))
    return tmp_path


# ------------------------------------------------------------- Bing's list --
def test_an_entry_in_words():
    one = K.picture(entry())
    assert one == {"id": "Temple_EN-GB1", "title": "Carved in sandstone", "place": "A temple, Gwalior, India",
                   "credit": "© Images/Shutterstock", "link": "https://www.bing.com/search?q=Gwalior",
                   "began": 1798416000}
    assert S.lines(one) == ("Carved in sandstone", "A temple, Gwalior, India · © Images/Shutterstock")


@pytest.mark.parametrize("wrong", [
    {"wp": False}, {"wp": None}, {"wp": "true"}, {"urlbase": None}, {"urlbase": 5}, {"urlbase": "/th?id=OHR.../../x"},
    {"urlbase": "https://elsewhere.example/th?id=OHR.a"}, {"urlbase": "/th?id=OHR.a&w=1"}, {"urlbase": "/th?id=OHR.a\n"}])
def test_what_is_no_wallpaper_or_no_address_of_bings_is_left_out(wrong):
    assert K.picture(entry(**wrong)) is None


def test_only_links_to_bing_are_kept_and_words_are_one_plain_line():
    for link in ("http://www.bing.com/a", "https://www.bing.com.evil.example/", "javascript:alert(1)", "file:///etc", 7, None):
        assert K.picture(entry(copyrightlink=link))["link"] == ""
    one = K.picture(entry(title="A\n\x1b[31mB\u202e  C", copyright="x" * 500))
    assert one["title"] == "A [31mB C" and len(one["place"]) == 160 and one["credit"] == ""


def test_countries_without_titles_and_with_wide_brackets():
    one = K.picture(entry(title="Info", copyright="桜, 京都（© 山田/Getty Images）"))
    assert (one["title"], one["place"], one["credit"]) == ("桜, 京都", "", "© 山田/Getty Images")


def test_the_list_newest_first_without_doubles():
    found = K.pictures(listed(entry("a", "202612260000"), entry("b", "202612280000"), entry("b"), entry("c", wp=False), None))
    assert [p["id"] for p in found] == ["b", "a"]


@pytest.mark.parametrize("text", ["", "<html>sign in</html>", "[]", "{}", '{"images": 5}', "null"])
def test_what_is_no_list(text):
    with pytest.raises(ValueError):
        K.pictures(text)


def test_when_the_next_one_comes():
    def after(began):
        return K.next_look([{"began": began}], NOW) - NOW
    assert after(NOW - 3600) == 23 * 3600
    assert after(NOW - 90000) == 3600 and after(0) == 3600         # late, or no time given: not at once again
    assert after(NOW + 10 ** 8) == 86400                           # the computer's clock is wrong


def test_the_market():
    assert K.market({"LANG": "en_GB.UTF-8"}) == "en-GB"
    assert K.market({"LANG": "en_GB.UTF-8", "LC_ALL": "id_ID"}) == "id-ID"
    for name in ("", "C.UTF-8", "POSIX", "eo", "en_GB&x=1"):
        assert K.market({"LANG": name}) == "en-WW"


def test_as_wide_as_the_screens_need():
    assert K.width_for([(1366, 768)]) == 1366
    assert K.width_for([(1920, 1200), (1366, 768)]) == 2134
    assert K.width_for([(1080, 1920)]) == 3414
    assert K.width_for([]) == 1920
    assert "&w=3840&" in K.address("a", 9000) and "&w=1280&" in K.address("a", 640)


# ------------------------------------------------------------- the fetching --
class Getter:
    def __init__(self, status=200, body=b""):
        self.status, self.body, self.asked = status, body, []

    def get(self, url, _most, _what):
        self.asked.append(url)
        return fetch.Answer(url, self.status, "", "", self.body)


def jpeg(width, height):
    from gi.repository import GdkPixbuf
    pixbuf = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, width, height)
    pixbuf.fill(0x336699FF)
    return bytes(pixbuf.save_to_bufferv("jpeg", [], [])[1])


def test_a_picture_is_put_in_place_whole():
    getter = Getter(body=jpeg(1920, 1080))
    path = K.fetch_picture("Temple_EN-GB1", 1920, getter)
    assert getter.asked == ["https://www.bing.com/th?id=OHR.Temple_EN-GB1_UHD.jpg&w=1920&rs=1&c=4"]
    assert path == S.picture_path("Temple_EN-GB1") and os.listdir(S.folder()) == ["Temple_EN-GB1.jpg"]


@pytest.mark.parametrize("status,body", [(404, None), (200, b"<html>"), (200, b"\xff\xd8\xff cut off"), (200, "small"), (200, "huge"),
                                         (200, "half")])
def test_what_is_no_picture_leaves_nothing(status, body):
    body = {"small": lambda: jpeg(80, 80), "huge": lambda: jpeg(9000, 600), None: lambda: jpeg(1920, 1080),
            "half": lambda: jpeg(1920, 1080)[:9000]}.get(body, lambda: body)()
    with pytest.raises(Exception):
        K.fetch_picture("a", 1920, Getter(status, body))
    assert not os.path.isdir(S.folder()) or os.listdir(S.folder()) == []


@pytest.mark.parametrize("packed", [False, True])
def test_an_answer_that_is_cut_off_is_no_answer(packed):
    import gzip
    sent = gzip.compress(os.urandom(5000)) if packed else b"x" * 5000

    def read(body, length, part=False):
        headers = {"Content-Length": length} if length else {}
        if packed:
            headers["Content-Encoding"] = "gzip"
        answer = types.SimpleNamespace(headers=headers, read1=io.BytesIO(body).read)
        return fetch.Fetcher()._read(answer, 9000, part, time.monotonic() + 60)
    assert len(read(sent, str(len(sent)))) == 5000 and len(read(sent, "")) == 5000
    with pytest.raises(fetch.Failed):
        read(sent[:3000], str(len(sent)))
    assert read(sent[:3000], str(len(sent)), part=True)             # (whoever wants the beginning only)


def test_an_older_picture_that_was_asked_for_is_fetched_again(monkeypatch):
    """A backup leaves the pictures out."""
    program = types.ModuleType("program")
    with open(PROGRAM, encoding="utf-8") as f:
        source = f.read()
    program.__file__ = PROGRAM
    exec(compile(source, PROGRAM, "exec"), program.__dict__)       # noqa: S102 - ours
    fetched = []
    monkeypatch.setattr(program.kitedaily, "fetch_list", lambda: feed("c", "b", "a"))
    monkeypatch.setattr(program.kitedaily, "next_look", lambda found, now: now + 9)
    monkeypatch.setattr(program.kitedaily, "fetch_picture", lambda ident, width: fetched.append(ident))
    S.write(state(shown="b", newest="c"))
    program.look(1920)
    S.write(state(shown="b", newest="b"))
    program.look(1920)
    assert fetched == ["b", "c"]


def test_a_page_of_the_networks_own_is_no_list():
    for getter in (Getter(200, b"<html>Welcome to the hotel"), Getter(503), Getter(200, b"\xff\xfe")):
        with pytest.raises(fetch.Failed):
            K.fetch_list(getter, {"LANG": "en_GB"})


def test_the_program_says_when_its_words_are_wrong():
    program = os.path.join(EXTRA, "kite-daily-picture")
    for words in ([], ["look", "1x"], ["get"], ["get", "../../x", "1920x1080"], ["look", "0x5"]):
        done = subprocess.run([sys.executable, "-I", program] + words, capture_output=True, text=True, env=dict(os.environ))
        assert done.returncode == 2, (words, done.stderr)


# ----------------------------------------------------------- which picture --
def feed(*names):
    return [{"id": n, "title": n, "place": "", "credit": "", "link": ""} for n in names]


def state(shown=None, newest=None, hidden=(), before=None):
    return {"shown": shown, "newest": newest, "hidden": list(hidden), "before": before}


def test_which_picture_is_up():
    three = feed("c", "b", "a")
    assert S.choose([], state()) is None
    assert S.choose(three, state())["id"] == "c"
    assert S.choose(three, state("a", "c"))["id"] == "a"                   # asked for with Next picture: stays
    assert S.choose(feed("d", "c", "b"), state("b", "c"))["id"] == "d"     # until there is a new one
    assert S.choose(three, state("c", "c", hidden="c"))["id"] == "b"
    assert S.choose(three, state(hidden="abc")) is None


def test_the_next_one_goes_round():
    three = feed("c", "b", "a")
    assert [S.after(three, state(i))["id"] for i in "cba"] == ["b", "a", "c"]
    assert S.after(three, state("c", hidden="b"))["id"] == "a"
    assert S.after(three, state("b", hidden="b"))["id"] == "a"             # just sent away: the one after its place
    assert S.after(three, state("a", hidden="a"))["id"] == "c"
    assert S.after(three, state("gone"))["id"] == "c"
    assert S.after(feed("c"), state("c")) is None and S.after([], state("c")) is None


def test_damaged_files_are_empty_ones():
    os.makedirs(S.folder())
    for text in ("", "junk", "[]", "5", '{"pictures": 5, "next": "x", "hidden": 3, "shown": "../x", "before": 1}',
                 '{"pictures": [5, {"id": "/etc/passwd"}], "next": NaN, "hidden": [1, "../"]}', "[" * 100000):
        for name in ("feed.json", "state.json"):
            with open(os.path.join(S.folder(), name), "w") as f:
                f.write(text)
        assert S.read_feed() == ([], 0) and S.read() == state()


def test_only_a_file_of_the_folder_is_a_picture_of_the_day():
    S.write_feed(feed("a"), 1)
    assert S.about(S.picture_path("a"))["title"] == "a"
    for path in (None, "", 5, "/usr/share/backgrounds/kite/bloom.jpg", S.folder() + "/../a.jpg", S.folder() + "/a.png",
                 S.picture_path("b")):
        assert S.about(path) is None
    assert S.lines(None) == ("", "")


# -------------------------------------------------------------- the desktop --
class Desk:
    """The shell around Daily: desktop.json, shell.ini, a clock of checkin's and a program that does as it is told."""

    def __init__(self, tmp, monkeypatch):
        self.tmp, self.jobs, self.runs, self.net, self.power, self.offs = tmp, [], [], "", "ac", 0
        self.values = {}
        self.wallpaper = types.SimpleNamespace(config=str(tmp / "XDG_CONFIG_HOME" / "kite" / "desktop.json"), listeners=[],
                                               lock_sizes=lambda: [(1920, 1080)])
        os.makedirs(os.path.dirname(self.wallpaper.config))
        self.app = types.SimpleNamespace(parts={"wallpaper": self.wallpaper})
        self.own = str(tmp / "own.jpg")
        open(self.own, "w").close()
        self.set(self.own)
        desk = self
        monkeypatch.setattr(shellconf, "values", lambda: dict(desk.values))
        monkeypatch.setattr(shellconf, "watch", lambda cb: None)
        monkeypatch.setattr(checkin, "after", lambda s, w, cb, name=None: desk.job(time.time() + s, cb))
        monkeypatch.setattr(checkin, "at", lambda t, w, cb, name=None: desk.job(t, cb))
        monkeypatch.setattr(checkin, "cancel", lambda job: job in desk.jobs and desk.jobs.remove(job))
        monkeypatch.setattr(checkin, "read_power_state", lambda: desk.power)
        monkeypatch.setattr(dailypicture, "network", lambda: desk.net)
        monkeypatch.setattr(dailypicture.Daily, "run", lambda me, words, done: desk.runs.append((words, done)))
        monkeypatch.setattr(dailypicture.Daily, "wait_for_network", lambda me, on: setattr(me, "waiting", on))
        monkeypatch.setattr(dailypicture.Daily, "watch_program", lambda me: None)
        monkeypatch.setattr(dailypicture.Daily, "switch_off", staticmethod(desk.switched_off))
        self.daily = dailypicture.Daily(self.app)

    def switched_off(self):
        self.offs += 1
        self.values[S.KEY] = "false"

    def job(self, when, callback):
        self.jobs.append((when, callback))
        return self.jobs[-1]

    def set(self, path):
        from kiteshell import desktopdata
        desktopdata.write_config(self.wallpaper.config, wallpaper=path)
        for listener in self.wallpaper.listeners:
            listener()

    def shown(self):
        with open(self.wallpaper.config) as f:
            return json.load(f)["wallpaper"]

    def switch(self, on):
        self.values[S.KEY] = "true" if on else "false"
        self.daily.on_choices({S.KEY})

    def arrives(self, *names, wait=20 * 3600, only=1):
        """The look that runs ends: these are listed, and the first ONLY of them are here."""
        words, done = self.runs.pop()
        assert words == ["look"]
        S.write_feed(feed(*names), time.time() + wait)
        for name in names[:only]:
            self.have(name)
        done(True)

    @staticmethod
    def have(name):
        os.makedirs(S.folder(), exist_ok=True)
        open(S.picture_path(name), "w").close()


@pytest.fixture
def desk(home, monkeypatch):
    return Desk(home, monkeypatch)


def test_nothing_happens_while_it_is_off(desk):
    assert not desk.jobs and not desk.runs and desk.shown() == desk.own and not os.path.exists(S.folder())
    assert desk.daily.about() is None and not desk.daily.others()


def test_on_then_a_day_then_off(desk):
    desk.switch(True)
    assert [w for w, _ in desk.runs] == [["look"]]                 # at once
    desk.arrives("b", "a")
    assert desk.shown() == S.picture_path("b") and len(desk.jobs) == 1
    assert 19 * 3600 < desk.jobs[0][0] - time.time() <= 20 * 3600
    desk.jobs.pop()[1]()                                           # tomorrow
    desk.arrives("c", "b")
    assert desk.shown() == S.picture_path("c") and S.read()["before"] == desk.own
    desk.switch(False)
    assert desk.shown() == desk.own and not desk.jobs
    assert not [n for n in os.listdir(S.folder()) if n.endswith(".jpg")]


def test_another_wallpaper_ends_it_and_stays(desk):
    desk.switch(True)
    desk.arrives("a")
    mine = str(desk.tmp / "mine.jpg")
    desk.set(mine)
    assert desk.shown() == mine and desk.offs == 1 and not desk.daily.on and not desk.jobs


def test_one_chosen_before_the_first_picture_came_stays(desk):
    desk.net = "offline"
    desk.switch(True)
    mine = str(desk.tmp / "mine.jpg")
    desk.set(mine)
    assert desk.shown() == mine and desk.offs == 1 and not desk.daily.on and S.read()["before"] is None
    desk.net = ""
    desk.switch(True)                                              # again: that one is the one of before now
    desk.arrives("a")
    assert desk.shown() == S.picture_path("a") and S.read()["before"] == mine and desk.offs == 1


@pytest.mark.parametrize("first", [True, False])
def test_one_chosen_at_the_moment_a_picture_comes_stays(desk, first):
    from kiteshell import desktopdata
    desk.switch(True)
    if not first:
        desk.arrives("a")
        desk.jobs.pop()[1]()
    mine = str(desk.tmp / "mine.jpg")
    desktopdata.write_config(desk.wallpaper.config, wallpaper=mine)        # and nobody has heard of it yet
    desk.arrives("b", "a")
    assert desk.shown() == mine and desk.offs == 1 and not desk.daily.on and not desk.jobs


def test_a_backup_put_back_under_another_home(desk):
    from kiteshell import desktopdata
    desk.switch(True)
    desk.arrives("a")
    desktopdata.write_config(desk.wallpaper.config, wallpaper="/home/old/.local/share/kite/daily/a.jpg")
    os.unlink(S.picture_path("a"))
    desk.runs.clear()
    again = dailypicture.Daily(desk.app)
    assert again.on and desk.offs == 0
    desk.switch(False)
    assert desk.shown() == desk.own


def test_the_other_keys_of_desktop_json_do_not_end_it(desk):
    from kiteshell import desktopdata
    desk.switch(True)
    desk.arrives("a")
    desktopdata.write_config(desk.wallpaper.config, taskbar_align="left")
    desk.daily.on_desktop()
    assert desk.daily.on and desk.offs == 0


def test_the_wallpaper_of_before_is_gone(desk):
    desk.switch(True)
    desk.arrives("a")
    os.unlink(desk.own)
    desk.switch(False)
    assert desk.shown() == "/usr/share/backgrounds/kite/bloom.jpg"


def test_the_extra_is_removed(desk, monkeypatch):
    desk.switch(True)
    desk.arrives("a")
    os.unlink(S.PROGRAM)
    desk.daily.settle()
    assert desk.shown() == desk.own and desk.offs == 1             # added again some day, it begins switched off


def test_a_new_session_goes_on_where_it_was(desk):
    desk.switch(True)
    desk.arrives("b", "a")
    desk.jobs.clear()
    again = dailypicture.Daily(desk.app)
    assert again.on and not desk.runs and len(desk.jobs) == 1 and desk.shown() == S.picture_path("b")
    # a backup was put back: the pictures are not in it
    os.unlink(S.picture_path("b"))
    desk.jobs.clear()
    dailypicture.Daily(desk.app)
    assert not desk.runs and desk.jobs[0][0] - time.time() <= dailypicture.SIGNED_IN


def test_battery_saver_and_a_metered_network_wait_but_not_for_a_person(desk):
    desk.net = "metered"
    desk.switch(True)
    assert len(desk.runs) == 1                                     # switched on by hand: now
    desk.arrives("a")
    for net, power, later in (("metered", "ac", 3 * 3600), ("", "saving", 3600)):
        desk.net, desk.power = net, power
        desk.jobs.pop()[1]()
        assert not desk.runs and abs(desk.jobs[0][0] - time.time() - later) < 5


def test_without_a_network_it_waits_for_one(desk):
    desk.net = "offline"
    desk.switch(True)
    assert desk.daily.waiting and not desk.runs and not desk.jobs


def test_a_look_that_fails_is_tried_again_ever_later(desk):
    desk.switch(True)
    waits = []
    for _ in range(8):
        desk.runs.pop()[1](False)
        when, callback = desk.jobs.pop()
        waits.append(round(when - time.time()))
        callback()
    assert waits == [900, 1800, 3600, 7200, 14400, 21600, 21600, 21600]
    assert desk.shown() == desk.own


def test_next_picture_and_never_again(desk):
    desk.switch(True)
    desk.arrives("c", "b", "a")
    desk.daily.next()
    words, done = desk.runs.pop()
    assert words == ["get", "b"] and desk.shown() == S.picture_path("c")
    desk.have("b")
    done(True)
    assert desk.shown() == S.picture_path("b")
    desk.daily.hide()
    words, done = desk.runs.pop()
    assert words == ["get", "a"] and S.read()["hidden"] == ["b"]
    desk.have("a")
    done(True)
    assert desk.shown() == S.picture_path("a") and not os.path.exists(S.picture_path("b"))
    desk.daily.next()
    assert desk.shown() == S.picture_path("c")                     # it is here already
    assert len(desk.jobs) == 1


def test_next_picture_without_a_network_leaves_the_old_one(desk):
    desk.switch(True)
    desk.arrives("b", "a")
    desk.daily.next()
    desk.runs.pop()[1](False)
    assert desk.shown() == S.picture_path("b") and desk.daily.on


def test_leftovers_of_a_fetch_that_was_cut_off_go(desk):
    desk.have("x")
    open(S.picture_path("y") + ".new", "w").close()
    desk.switch(True)
    desk.arrives("a")
    assert sorted(os.listdir(S.folder())) == ["a.jpg", "feed.json", "state.json"]


# ------------------------------------------------------------ the package --
def test_every_list_of_extras_has_it_and_the_iso_leaves_it_out():
    for path in ("packages/kite-storage/usr/bin/kite-app-centre", "packages/kite-system/usr/bin/kite-update",
                 "packages/kite-shell/usr/lib/kite/setup/kite-setup-apply",
                 "packages/kite-shell/usr/lib/kite/setup/kitesetup/pages.py"):
        with open(os.path.join(ROOT, path), encoding="utf-8") as f:
            assert '"kite-daily-picture"' in f.read(), path
    with open(os.path.join(ROOT, "build.sh"), encoding="utf-8") as f:
        assert "\nrm -f live/config/packages.chroot/kite-daily-picture_*.deb\n" in f.read()
