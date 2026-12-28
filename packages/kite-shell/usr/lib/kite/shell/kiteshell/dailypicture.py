"""The picture of the day on the desktop: the shell's part of the KiteOS extra
kite-daily-picture (Settings > Appearance > Picture of the day).

The extra's program asks Bing and fetches (/usr/lib/kite/daily/kite-daily-picture,
a process of its own that ends when it is done). This module says when, and
puts the picture up: as desktop.json's wallpaper, so the accent colour, the
lock screen and the title bars follow it as they follow any other. dailystate.py
has the files.

When: as soon as it is switched on; then when the feed says that the next
picture is there, about once a day, at a check-in that the shell's other jobs
share (checkin.py). Not in Battery saver and not on a metered network: then it
is looked at again later. Without a network it waits until NetworkManager says
that there is one. A look that did not work is tried again after 15 minutes,
then half an hour, up to six hours.

    another wallpaper chosen anywhere (Settings, Files, the desktop's menu)
                    switches it off: the person's choice stays
    switched off, or the extra is removed
                    the wallpaper of before comes back, the pictures go
    a slideshow, a picture for one screen only
                    are seen over it, as over any wallpaper

Costs: nothing without the extra or while it is off (one more listener to the
shell's watch on shell.ini). On: one shared timer, one inotify watch on the
extra's program, one process for a second or two a day, a picture of about
half a megabyte to two; and what every change of wallpaper costs (the accent's theme, the
frosted pictures), once a day.
"""
import os
import sys
import time

from . import checkin, dailystate, shellconf

SIGNED_IN = 60                          # seconds after the shell's start: the session is busy before
WINDOW = 900
TRY_AGAIN, LONGEST = 900, 6 * 3600
LATER = {"saving": 3600, "metered": 3 * 3600}
ONLINE = 5                              # seconds after a network came: names are not found at once
CONFIG = os.environ.get("KITE_SHELL_CONFIG", "/usr/bin/kite-shell-config")


def log(text):
    print("kiteshell.dailypicture: %s" % text, flush=True)


def network():
    """"" when a picture may be fetched now, else "offline" or "metered", from what the panel knows already."""
    from . import quick
    client = getattr(quick.status(), "client", None)
    if client is None:                      # no NetworkManager (or not yet): the look itself will say
        return ""
    webapps = os.path.join(os.path.dirname(os.environ.get("KITE_SHELL_LIB", "/usr/lib/kite/shell")), "webapps")
    if webapps not in sys.path:
        sys.path.append(webapps)
    from kitewebapps import moment
    try:
        online, portal, metered = moment.from_properties(
            {"State": int(client.get_state()), "Connectivity": int(client.get_connectivity()),
             "Metered": int(client.get_metered())})
    except (AttributeError, TypeError, ValueError):
        return ""
    return "offline" if not online or portal else "metered" if metered else ""


class Daily:
    def __init__(self, app):
        self.app = app
        self.wallpaper = app.parts.get("wallpaper")
        self.config = self.wallpaper.config
        self.job = None                     # the next look, a checkin.Job
        self.process = None                 # the program that runs, and what is to be done when it ends
        self.failed = 0                     # looks in a row that did not work
        self.waiting = False                # for a network
        self.soon = 0
        self.monitor = None                 # on the extra's program
        self.on = False
        self.asked = False
        shellconf.watch(self.on_choices)
        self.wallpaper.listeners.append(self.on_desktop)
        self.settle(first=SIGNED_IN)

    # ---- on and off ----
    def settle(self, first=0):
        """As the switch says, and whether the extra is there. FIRST: seconds until a look that is due."""
        switched = shellconf.get_bool(dailystate.KEY)
        self.on = switched and dailystate.installed()
        if not self.on:
            self.stop()
            self.put_back()
            if switched:                    # the extra is gone: added again some day, it begins switched off
                self.switch_off()
            return
        self.watch_program()
        found, _next = dailystate.read_feed()
        state = dailystate.read()
        if not state["shown"] and (self.asked or state["before"] is None) and not dailystate.is_ours(self.current()):
            state["before"] = self.current()        # one chosen from now on is a choice, also before the first picture
            dailystate.write(state)
        if self.another(state):             # (chosen while the shell was not there)
            self.chosen_otherwise()
            return
        chosen = dailystate.choose(found, state)
        if chosen and os.path.isfile(dailystate.picture_path(chosen["id"])):
            self.show(chosen["id"])
            self.arm(first)
        else:
            self.arm(first, now=True)       # the first time, or its file is gone (a backup leaves them out)

    def stop(self):
        checkin.cancel(self.job)
        self.job = None
        self.wait_for_network(False)
        self.failed = 0
        if self.monitor is not None:
            self.monitor.cancel()
            self.monitor = None
        if self.process is not None:
            self.process[0].force_exit()
            self.process = None

    def on_choices(self, keys):
        if dailystate.KEY in keys:
            self.asked = True               # by hand, just now: the first picture comes on any network
            self.settle()

    def watch_program(self):
        """The extra can be removed while it is on: nobody tells the shell but the file."""
        if self.monitor is not None:
            return
        from gi.repository import Gio, GLib
        try:
            self.monitor = Gio.File.new_for_path(dailystate.PROGRAM).monitor_file(Gio.FileMonitorFlags.NONE, None)
            self.monitor.connect("changed", self.on_program)
        except GLib.Error as e:
            log(e.message)

    def on_program(self, _monitor, _file, _other, event):
        from gi.repository import Gio, GLib
        if event == Gio.FileMonitorEvent.DELETED:       # (an update puts another in its place: look a little later)
            GLib.timeout_add_seconds(3, lambda: (self.on and not dailystate.installed() and self.settle(), False)[1])

    # ---- the wallpaper ----
    def current(self):
        from .wallpaper import wallpaper_path
        return wallpaper_path(self.config)

    def another(self, state):
        """Another wallpaper was chosen since it was switched on."""
        current = self.current()
        return not dailystate.is_ours(current) and (state["shown"] is not None or state["before"] not in (None, current))

    def show(self, ident):
        """Picture IDENT, which is there, as the wallpaper."""
        from . import desktopdata
        path, state = dailystate.picture_path(ident), dailystate.read()
        if self.another(state):             # (a moment ago: on_desktop() has not heard of it yet)
            self.chosen_otherwise()
            return
        current = self.current()
        newest = dailystate.first(dailystate.read_feed()[0], state)
        changed = dict(state, shown=ident, newest=newest["id"] if newest else ident)
        if changed != dailystate.read():
            dailystate.write(changed)       # first: on_desktop() compares with it
        if current != path:
            desktopdata.write_config(self.config, wallpaper=path)
        self.tidy()

    def put_back(self):
        """Switched off: the wallpaper of before, unless another was chosen meanwhile."""
        from . import desktopdata
        from .wallpaper import DEFAULT
        state = dailystate.read()
        if not state["shown"] and not state["before"]:
            return
        if dailystate.is_ours(self.current()):
            before = state["before"]
            desktopdata.write_config(self.config, wallpaper=before if before and os.path.isfile(before) else DEFAULT)
        dailystate.write(dict(state, shown=None, newest=None, before=None))
        self.tidy()

    def tidy(self):
        """Away with the pictures that are neither in the feed nor in use."""
        folder = dailystate.folder()
        keep = {dailystate.ident_of(v) for v in shellconf.values().values()} | {dailystate.ident_of(self.current())}
        if self.on:
            keep |= {p["id"] for p in dailystate.wanted(dailystate.read_feed()[0], dailystate.read())}
        try:
            for name in os.listdir(folder):
                ident = dailystate.ident_of(os.path.join(folder, name))
                if (ident and ident not in keep) or (name.endswith(".jpg.new") and self.process is None):
                    os.unlink(os.path.join(folder, name))
        except OSError as e:
            log(e)

    def on_desktop(self):
        """desktop.json has changed: was another wallpaper chosen?"""
        if self.on and self.another(dailystate.read()):
            self.chosen_otherwise()

    def chosen_otherwise(self):
        self.on = False
        self.stop()
        self.put_back()
        self.switch_off()

    @staticmethod
    def switch_off():
        from gi.repository import Gio, GLib
        try:
            Gio.Subprocess.new([CONFIG, "set", "kite-shell", dailystate.KEY, "false"], Gio.SubprocessFlags.STDOUT_SILENCE)
        except GLib.Error as e:
            log(e.message)

    # ---- when ----
    def arm(self, first=0, now=False):
        """The next look: when the feed says so (NOW: at once), FIRST seconds from now at the soonest."""
        checkin.cancel(self.job)
        self.job = None
        due = 0 if now else dailystate.read_feed()[1]
        due = min(due, time.time() + 86400)                 # (a feed from when the clock was wrong)
        if due <= time.time() + first:
            if first:
                self.job = checkin.after(first, WINDOW, self.on_due, name="picture of the day")
            else:
                self.on_due()
        else:
            self.job = checkin.at(due, WINDOW, self.on_due, name="picture of the day")

    def again(self, seconds):
        checkin.cancel(self.job)
        self.job = checkin.after(seconds, WINDOW, self.on_due, name="picture of the day")

    def on_due(self):
        self.job = None
        if not self.on or self.process is not None:
            return False
        why = "saving" if checkin.read_power_state() == "saving" else network()
        if why == "offline":
            self.wait_for_network(True)
        elif why and not self.asked:
            self.again(LATER[why])
        else:
            self.asked = False
            self.run(["look"], self.looked)
        return False

    def wait_for_network(self, on):
        from . import quick
        if on != self.waiting:
            self.waiting = on
            (quick.status().listen if on else quick.status().unlisten)(self.on_network)
        if not on and self.soon:
            from gi.repository import GLib
            GLib.source_remove(self.soon)
            self.soon = 0

    def on_network(self):
        from gi.repository import GLib
        if network() != "offline" and not self.soon:
            def go():
                self.soon = 0
                self.wait_for_network(False)
                self.on_due()
                return False
            self.soon = GLib.timeout_add_seconds(ONLINE, go)

    # ---- the program ----
    def run(self, words, done):
        """The extra's program with WORDS and the screens' sizes; DONE(whether it worked)."""
        from gi.repository import Gio, GLib
        sizes = ["%dx%d" % s for s in self.wallpaper.lock_sizes()]
        try:
            process = Gio.Subprocess.new(["nice", "-n", "10", dailystate.PROGRAM] + words + sizes,
                                         Gio.SubprocessFlags.STDOUT_SILENCE)
        except GLib.Error as e:
            log(e.message)
            done(False)
            return
        self.process = (process, done)
        process.wait_async(None, self.on_ended)

    def on_ended(self, process, result):
        try:
            process.wait_finish(result)
            worked = process.get_if_exited() and process.get_exit_status() == 0
        except Exception:                   # noqa: BLE001
            worked = False
        if self.process is None or self.process[0] is not process:
            return                          # switched off meanwhile
        done, self.process = self.process[1], None
        done(worked)

    def looked(self, worked):
        chosen = dailystate.choose(dailystate.read_feed()[0], dailystate.read())
        if chosen and os.path.isfile(dailystate.picture_path(chosen["id"])):
            self.show(chosen["id"])
        if not self.on:                     # another wallpaper was chosen
            return
        if worked:
            self.failed = 0
            self.arm(first=1)
        else:
            self.failed += 1
            self.again(min(LONGEST, TRY_AGAIN << min(self.failed - 1, 8)))

    # ---- the desktop's menu ----
    def about(self):
        """The feed's words about the picture that is up, or None (off, or none yet)."""
        return dailystate.about(self.current()) if self.on else None

    def others(self):
        return self.on and dailystate.after(dailystate.read_feed()[0], dailystate.read()) is not None

    def next(self):
        """The person asked for another one: at once, on any network."""
        chosen = dailystate.after(dailystate.read_feed()[0], dailystate.read()) if self.on else None
        if chosen is None or self.process is not None:
            return
        if os.path.isfile(dailystate.picture_path(chosen["id"])):
            self.show(chosen["id"])
            return

        def got(worked):
            if worked and self.on:
                self.show(chosen["id"])
            if self.job is None and self.on:                # a look came due meanwhile
                self.arm(first=1)
        self.run(["get", chosen["id"]], got)

    def hide(self):
        """Don't show this again; and the next one."""
        state = dailystate.read()
        if self.on and state["shown"] and self.others():
            dailystate.write(dict(state, hidden=[i for i in state["hidden"] if i != state["shown"]] + [state["shown"]]))
            self.next()


_daily = None


def start(app):
    global _daily
    _daily = Daily(app)
    return _daily


def stop(_app):
    if _daily is not None:
        _daily.stop()
