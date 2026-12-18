"""kite-androidd: the KiteOS Android Subsystem's agent (org.kiteos.Android1
on the session bus).

D-Bus starts it when something asks (an Android app's launcher through
androidctl, the Android Subsystem app); it ends itself IDLE_EXIT seconds
after Android has stopped and nobody asks. It:

- starts Android on demand: the shared folders are mounted (kite-android-run
  prepare), then Waydroid's session is started with KiteOS's XDG_DATA_HOME
  (paths.py), the clipboard shim (pyshim/pyclip.py) and the screen's density;
- opens apps, each in a KiteOS window of its own (windows.py), the full
  Android screen, .apk files, App info;
- watches the compositor's windows (Wayfire IPC events, no timer) and
  freezes, then stops Android when none of its windows is open
  (lifecycle.py);
- turns Waydroid's launchers into KiteOS ones (launchers.py), when Waydroid
  writes them (a file monitor while Android runs);
- runs setup, Update Android, Erase and ARM translation on/off through
  pkexec (helper.py, arm.py) and passes their progress on.
"""
import json
import os
import signal
import sys
import threading
import time

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

from . import arm, launchers, lifecycle, paths, pins, shares, windows  # noqa: E402

BUS_NAME = "org.kiteos.Android1"
PATH = "/org/kiteos/Android1"
SHELL_LIB = "/usr/lib/kite/shell"
WAYDROID = os.environ.get("KITE_WAYDROID", "waydroid")
PKEXEC = os.environ.get("KITE_PKEXEC", "pkexec")
APP_NAME = "Android Subsystem"
ICON = "kite-android"
SETTINGS_PKG = "com.android.settings"
REGISTER_URL = "https://www.google.com/android/uncertified"
# The Android Subsystem's window (kite-android, a Gtk.Application, owns this
# name on the session bus while it is open): a set-up's download pauses when
# it closes and carries on when it opens again (owner, 2026-12-18).
MANAGER_ID = "org.kiteos.AndroidSubsystem"
PAUSED = 75                      # kite-android-setup's exit status when it paused (helper.PAUSED)

XML = """
<node>
  <interface name="org.kiteos.Android1">
    <method name="Status"><arg type="s" name="json" direction="out"/></method>
    <method name="Open"><arg type="s" name="package" direction="in"/></method>
    <method name="OpenFull"/>
    <method name="Info"><arg type="s" name="package" direction="in"/></method>
    <method name="Install"><arg type="s" name="apk" direction="in"/></method>
    <method name="Uninstall"><arg type="s" name="package" direction="in"/></method>
    <method name="OpenLink"><arg type="s" name="uri" direction="in"/></method>
    <method name="Stop"/>
    <method name="Restart"/>
    <method name="Setup"><arg type="s" name="variant" direction="in"/></method>
    <method name="Update"/>
    <method name="Erase"/>
    <method name="SetShare">
      <arg type="s" name="key" direction="in"/><arg type="b" name="on" direction="in"/>
    </method>
    <method name="ReadAndroidId"/>
    <method name="SetArm">
      <arg type="b" name="on" direction="in"/><arg type="s" name="translator" direction="in"/>
    </method>
    <method name="ArmFromFile"><arg type="s" name="path" direction="in"/></method>
    <signal name="Changed"/>
    <signal name="Message"><arg type="s" name="kind"/><arg type="s" name="text"/></signal>
  </interface>
</node>
"""


class Failure(Exception):
    pass


def set_pause(on, path=None):
    """Ask kite-android-setup to pause its download (ON), or let it go on."""
    path = path or paths.pause_file()
    try:
        if on:
            os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
            open(path, "a").close()
        elif os.path.lexists(path):
            os.unlink(path)
    except OSError as e:
        print("kite-androidd: %s: %s" % (path, e), file=sys.stderr)


def load_paused():
    p = shares.load_settings().get("paused_setup")
    if (isinstance(p, dict) and isinstance(p.get("args"), list) and p["args"]
            and all(isinstance(a, str) for a in p["args"])):
        return {"args": p["args"], "erase": bool(p.get("erase")), "start_after": bool(p.get("start_after")),
                "progress": p.get("progress") if isinstance(p.get("progress"), dict) else {}}
    return None


def save_paused(paused):
    data = shares.load_settings()
    if paused:
        data["paused_setup"] = paused
    elif data.pop("paused_setup", None) is None:
        return
    try:
        shares.save_settings(data)
    except OSError as e:
        print("kite-androidd: %s" % e, file=sys.stderr)


def notify(text, title=APP_NAME):
    try:
        Gio.Subprocess.new(["notify-send", "-a", APP_NAME, "-i", ICON, title, text],
                           Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE)
    except GLib.Error:
        pass


class LineReader:
    """Calls ON_LINE for each line a subprocess writes, ON_END with its exit
    status: all in the GLib main loop."""

    def __init__(self, proc, on_line, on_end):
        self.proc, self.on_line, self.on_end = proc, on_line, on_end
        self.stream = Gio.DataInputStream.new(proc.get_stdout_pipe())
        self.stream.read_line_async(GLib.PRIORITY_DEFAULT, None, self.got)

    def got(self, stream, result):
        try:
            line, _len = stream.read_line_finish_utf8(result)
        except GLib.Error:
            line = None
        if line is None:
            self.proc.wait_async(None, lambda p, r: (p.wait_finish(r), self.on_end(p.get_exit_status()
                                                                                     if p.get_if_exited()
                                                                                     else -1)))
            return
        try:
            self.on_line(line)
        except Exception as e:                       # a bad line must not end the reader
            print("kite-androidd: %s" % e, file=sys.stderr)
        stream.read_line_async(GLib.PRIORITY_DEFAULT, None, self.got)


class Agent:
    def __init__(self, loop):
        self.loop = loop
        self.bus = None
        self.private_home = paths.private_home()      # before XDG_DATA_HOME is changed for Waydroid
        self.state = "stopped" if pins.installed() else "unset"
        self.error = ""
        self.progress = None
        self.session = None              # Gio.Subprocess of `waydroid session start` we started
        self.pending = []                # [(kind, arg)] to do once Android is ready
        self.launching_until = 0.0
        self.ops = 0                     # waydroid app ... commands still running
        self.splashes = {}               # package -> Gio.Subprocess
        self.opened = {}                 # package -> when it was last opened (Restart brings back
                                         # one still on its way to a window)
        self.freeze_id = self.stop_id = self.ready_id = self.exit_id = 0
        self.watch = None                # kiteshell.wf.Watch while Android runs
        self.monitor = None              # Gio.FileMonitor on Waydroid's launchers
        self.helper = None               # pkexec'd helper running
        self.android_id = ""
        self.arm_failed = False          # the last ARM download failed: offer "Use an archive file"
        self.first_start = False
        self.after_stop = []             # callables to run when Android has stopped
        self.last_call = time.monotonic()
        self.progress_said, self.progress_step = 0.0, None
        self.manager_open = False        # the Android Subsystem's window is open
        self.setup = None                # (args, erase, start_after) of the set-up running
        # a set-up paused when the window closed: {"args", "erase", "start_after", "progress"}
        self.paused = load_paused()

    # ---------------------------------------------------------------- D-Bus
    def export(self, bus):
        self.bus = bus
        info = Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0]
        bus.register_object(PATH, info, self.on_call, None, None)
        Gio.bus_watch_name_on_connection(bus, MANAGER_ID, Gio.BusNameWatcherFlags.NONE,
                                         lambda *_a: self.manager_appeared(), lambda *_a: self.manager_vanished())
        GLib.idle_add(self.migrate_old)

    # ------------------------------------------- pause with the window
    def manager_appeared(self):
        self.manager_open = True
        set_pause(False)
        if self.paused and self.helper is None and self.state in ("stopped", "unset"):
            self.resume_setup()

    def manager_vanished(self):
        """Only a window that was open closes: the agent may start before it
        (App Centre, androidctl) and then hears "vanished" at once."""
        was_open, self.manager_open = self.manager_open, False
        if was_open and self.setup is not None and self.helper is not None:
            set_pause(True)              # kite-android-setup stops at its next downloaded block

    def resume_setup(self):
        p, self.paused = self.paused, None
        save_paused(None)
        self.with_android_stopped(lambda: self.run_setup(p["args"], erase=p["erase"],
                                                         start_after=p["start_after"]))

    def migrate_old(self):
        """A computer set up with a variant KiteOS no longer offers (Android
        only, With Google Play) moves to With microG (owner, 2026-12-18:
        "Move them on update"): Android only keeps its apps and data, Google
        Play's are erased (another image). Asks for the password once; if
        that is refused, the next start of this agent asks again."""
        have = pins.installed()
        if not have or have["variant"] in pins.OFFERED or self.state != "stopped":
            return False
        erase = pins.erases(have, "MICROG")
        self.message("info", "KiteOS now offers Android with microG only, so %s moves to it now. %s"
                     % (pins.VARIANT_NAMES[have["variant"]],
                        "Android's apps and their data are erased." if erase else "Your apps and their data are kept."),
                     True)
        self.run_setup(["install", "MICROG"], erase=erase)
        return False

    def emit(self, name, params=None):
        if self.bus:
            try:
                self.bus.emit_signal(None, PATH, BUS_NAME, name, params)
            except GLib.Error:
                pass

    def changed(self):
        self.emit("Changed")

    def message(self, kind, text, notify_too=False):
        self.emit("Message", GLib.Variant("(ss)", (kind, text)))
        if notify_too:
            notify(text)

    def on_call(self, _conn, _sender, _path, _iface, method, params, invocation):
        self.last_call = time.monotonic()
        self.cancel_exit()
        try:
            result = getattr(self, "m_" + method)(*params.unpack())
        except Failure as e:
            invocation.return_dbus_error("org.kiteos.Android1.Error", str(e))
            return
        except Exception as e:                       # never leave a caller hanging
            invocation.return_dbus_error("org.kiteos.Android1.Error", "Internal error: %s" % e)
            return
        invocation.return_value(GLib.Variant("(s)", (result,)) if method == "Status" else None)
        self.arm_exit()

    # --------------------------------------------------------------- status
    def m_Status(self):
        pinned = pins.load()
        have = pins.installed()
        return json.dumps({
            "state": self.state,
            "error": self.error,
            "progress": self.progress,
            "variant": have["variant"] if have else None,
            "description": pins.describe(pinned, have),
            "update": pins.update_available(pinned, have),
            "download": {v: pins.download_size(pinned, v) for v in pins.OFFERED},
            "erases": [v for v in pins.OFFERED if pins.erases(have, v)],
            "offered": list(pins.OFFERED),
            "windows": self.windows_state(),
            "free": free_bytes(paths.SYSTEM_DIR),
            "apps": launchers.list_apps(self.private_apps(), self.icons()),
            "shares": [{"key": k, "label": label, "folder": folder, "android": android, "on": on}
                       for k, label, folder, android, on in shares.rows()],
            "android_id": self.android_id,
            "paused": self.paused["progress"] if self.paused else None,
            "arm": self.arm_status(),
            "register_url": REGISTER_URL,
            "freeze_after": lifecycle.FREEZE_AFTER,
            "stop_after": lifecycle.STOP_AFTER,
            "stop_after_saving": lifecycle.STOP_AFTER_SAVING,
        })

    def arm_status(self):
        """What the Android Subsystem shows about ARM translation."""
        pinned = pins.load(arm.PINS)
        have = arm.installed()
        name = have["name"] if have else arm.choose()
        tr = arm.translator(pinned, name) if name else None
        return {"on": bool(have), "name": name, "label": tr["label"] if tr else "",
                "for": tr["for"] if tr else "", "size": tr["size"] if tr else 0,
                "source": tr["source"] if tr else "", "available": bool(tr), "failed": self.arm_failed}

    def set_state(self, state, error=None):
        self.state = state
        if error is not None:
            self.error = error
        self.changed()
        self.arm_exit()

    def private_apps(self):
        return os.path.join(self.private_home, "applications")

    def icons(self):
        return os.path.join(self.private_home, "waydroid", "data", "icons")

    # -------------------------------------------------------------- opening
    def need_setup(self):
        if self.state == "unset":
            self.open_manager()
            raise Failure("Android is not set up yet. Set it up in the Android Subsystem app.")
        if self.state == "setting-up":
            raise Failure("Android is being set up.")

    def m_Open(self, pkg):
        if not launchers.valid_package(pkg):
            raise Failure("Not an Android app: %r" % pkg)
        self.need_setup()
        self.request("launch", pkg)

    def m_OpenFull(self):
        self.need_setup()
        self.request("full", None)

    def m_Info(self, pkg):
        if not launchers.valid_package(pkg):
            raise Failure("Not an Android app: %r" % pkg)
        self.need_setup()
        self.request("info", pkg)

    def m_Install(self, apk):
        apk = os.path.abspath(apk)
        if not apk.lower().endswith(".apk") or not os.path.isfile(apk):
            raise Failure("Not an Android app file (.apk): %s" % apk)
        self.need_setup()
        self.request("install", apk)

    def m_Uninstall(self, pkg):
        if not launchers.valid_package(pkg):
            raise Failure("Not an Android app: %r" % pkg)
        self.need_setup()
        self.request("remove", pkg)

    def m_OpenLink(self, uri):
        """A market: link (an app's page in the store), opened in Android."""
        if not uri.startswith("market://") or len(uri) > 2000 or any(c in uri for c in "\n\r\0"):
            raise Failure("Not an app store link: %s" % uri[:80])
        self.need_setup()
        self.request("link", uri)

    def request(self, kind, arg):
        """Do KIND now if Android is up, else once it is."""
        if kind == "launch":
            self.launching_until = time.monotonic() + lifecycle.LAUNCH_GRACE
        self.cancel_timers()
        if self.state == "running":
            self.do(kind, arg)
            return
        self.pending.append((kind, arg))
        if self.state == "frozen":
            self.thaw()
            return
        if kind == "launch" and self.state in ("stopped", "starting", "stopping"):
            self.show_splash(arg)
        if self.state == "stopped":
            self.start()
        elif self.state == "stopping":
            self.after_stop.append(self.start)

    def focus_window(self, app_id):
        """Raise and focus APP_ID's window (un-minimised), if it has one."""
        try:
            if SHELL_LIB not in sys.path:
                sys.path.insert(0, SHELL_LIB)
            from kiteshell import wf
            for view in wf.order_views(wf.views()):
                if view.get("app-id") == app_id and view.get("role", "toplevel") == "toplevel" \
                        and str(view.get("pid")) not in {str(p) for p in self.splash_pids()}:
                    if view.get("minimized"):
                        wf.call("wm-actions/set-minimized", {"view_id": view["id"], "state": False})
                    wf.call("window-rules/focus-view", {"id": view["id"]})
                    return True
        except Exception:                    # no compositor IPC: Android's own raise only
            pass
        return False

    def do(self, kind, arg):
        if kind == "android-id":
            self.ops += 1                   # Android is not frozen under it

            def got(ok, _out):
                self.ops -= 1
                if not ok or not self.android_id:
                    self.message("error", "The number Google asks for could not be read from Android. "
                                 "Try Register again in a minute.", False)
                self.changed()
                self.check_windows()        # pauses again when no window is open
            self.run_helper(paths.RUN, ["android-id"], got)
            return
        if kind in ("launch", "info", "link") and self.own_windows():
            self.open_window(kind, arg)
            return
        self.do_waydroid(kind, arg)

    def own_windows(self):
        """Apps get KiteOS windows: the package has the service, and this is
        the person it listens to (windows.py)."""
        return self.windows_state() == "kiteos"

    def windows_state(self):
        """"kiteos": KiteOS windows; "missing": this kite-android was built
        without the window service (every public release); "account": it is
        there, but only for the first account (Android's system user)."""
        if not windows.packaged():
            return "missing"
        return "kiteos" if os.getuid() == 1000 else "account"

    def open_window(self, kind, arg):
        """Open an app, its App info or a store link in an app window; with
        no service to do it, in Waydroid's own."""
        apps = {a["pkg"]: a["name"] for a in launchers.list_apps(self.private_apps(), self.icons())}
        pkg, action, data = arg, "", ""
        if kind == "info":
            pkg, action, data = SETTINGS_PKG, "android.settings.APPLICATION_DETAILS_SETTINGS", "package:" + arg
        elif kind == "link":
            pkg = pins.store_of((pins.installed() or {}).get("variant"), apps)
            if not pkg:
                self.message("error", "There is no app store in Android to open this link.", True)
                return
            action, data = "android.intent.action.VIEW", arg
        try:
            line = windows.launch_line(pkg, apps.get(pkg, ""), action, data)
        except ValueError as e:
            self.message("error", "Could not open it: %s" % e, True)
            return
        self.launching_until = time.monotonic() + lifecycle.LAUNCH_GRACE
        if kind == "launch":
            self.opened[pkg] = time.monotonic()
        # a Wayland window cannot raise itself: one already open is focused here
        self.focus_window(lifecycle.APP_PREFIX + pkg)
        self.ops += 1                       # Android is not frozen under it

        def finished(ok, why):
            self.ops -= 1
            if ok is None and self.state == "running":
                print("kite-androidd: no window service (%s): Waydroid's own window" % why, file=sys.stderr)
                self.do_waydroid(kind, arg)
                return False
            if not ok:
                self.close_splash(arg)
                self.message("error", "Could not open %s: %s" % (apps.get(pkg, pkg), why or "Android said no"), True)
            self.changed()
            self.check_windows()
            return False

        threading.Thread(target=lambda: GLib.idle_add(finished, *windows.open_app(line)), daemon=True).start()

    def do_waydroid(self, kind, arg):
        argv = {
            "launch": [WAYDROID, "app", "launch", arg or ""],
            "full": [WAYDROID, "show-full-ui"],
            "info": [WAYDROID, "app", "intent", "android.settings.APPLICATION_DETAILS_SETTINGS",
                     "package:%s" % arg],
            "install": [WAYDROID, "app", "install", arg or ""],
            "remove": [WAYDROID, "app", "remove", arg or ""],
            "link": [WAYDROID, "app", "intent", "android.intent.action.VIEW", arg or ""],
        }[kind]
        if kind in ("launch", "full", "info", "link"):
            self.launching_until = time.monotonic() + lifecycle.LAUNCH_GRACE
        if kind == "launch" and arg:
            self.opened[arg] = time.monotonic()
        if kind in ("launch", "full"):
            # Android brings an open app's task forward, but a Wayland window
            # cannot raise itself: an app already on screen is focused here.
            self.focus_window(lifecycle.FULL_UI_APP_ID if kind == "full" else lifecycle.APP_PREFIX + (arg or ""))
        name = os.path.basename(arg) if kind == "install" else arg
        self.ops += 1                       # Android is not frozen under it

        def done(status, out):
            self.ops -= 1
            if kind == "install":
                if status == 0:
                    self.message("info", "Installed %s." % name)
                    GLib.timeout_add_seconds(3, lambda: (self.sync_launchers(), False)[1])
                else:
                    self.message("error", "Could not install %s: %s" % (name, out or "Android said no"), True)
            elif kind == "remove":
                if status == 0:
                    self.message("info", "Uninstalled.")
                else:
                    self.message("error", "Could not uninstall %s." % name, True)
            elif status != 0:
                self.close_splash(arg)
                self.message("error", "Could not open it: %s" % (out or "Android said no"), True)
            self.changed()
            self.check_windows()

        self.spawn(argv, done)

    def run_pending(self):
        todo, self.pending = self.pending, []
        for kind, arg in todo:
            self.do(kind, arg)

    # ------------------------------------------------------- starting Android
    def waydroid_env(self, launcher):
        launcher.setenv("XDG_DATA_HOME", self.private_home, True)
        shim = paths.SHIM
        old = os.environ.get("PYTHONPATH")
        launcher.setenv("PYTHONPATH", shim + (":" + old if old else ""), True)
        launcher.setenv("GRID_UNIT_PX", str(lifecycle.grid_unit(lifecycle.screen_scale())), True)

    def spawn(self, argv, done, lines=None):
        """Run ARGV (Waydroid's environment); DONE(status, last output)."""
        launcher = Gio.SubprocessLauncher.new(Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_MERGE)
        self.waydroid_env(launcher)
        try:
            proc = launcher.spawnv(argv)
        except GLib.Error as e:
            done(127, str(e))
            return None
        tail = []

        def line(text):
            tail.append(text)
            del tail[:-3]
            if lines:
                lines(text)

        LineReader(proc, line, lambda status: done(status, clean_tail(tail)))
        return proc

    def start(self):
        os.makedirs(self.private_home, exist_ok=True)
        self.error = ""
        self.set_state("starting")
        self.watch_windows()
        self.ready_id = GLib.timeout_add_seconds(lifecycle.READY_TIMEOUT, self.not_ready)
        # no shared folder may be mounted while the container starts (see
        # helper.prepare): they are mounted once Android is ready
        self.run_helper(paths.RUN, ["prepare"], lambda ok, _out: self.start_session())

    def start_session(self):
        if self.state != "starting":
            return
        if self.session_running():
            self.on_ready()                  # someone else's session (a terminal): use it
            return

        def line(text):
            if "is ready" not in text:
                return
            if self.state == "starting":
                self.on_ready()
            elif self.state in ("running", "frozen"):
                self.restarted_itself()

        self.session = self.spawn([WAYDROID, "session", "start"], self.on_session_end, lines=line)
        if self.session is None:
            self.fail("Could not start Android (waydroid is missing).")

    def session_running(self):
        try:
            conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            r = conn.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                               "NameHasOwner", GLib.Variant("(s)", ("id.waydro.Session",)),
                               GLib.VariantType("(b)"), Gio.DBusCallFlags.NONE, 2000, None)
            return r.unpack()[0]
        except GLib.Error:
            return False

    def on_ready(self):
        if self.ready_id:
            GLib.source_remove(self.ready_id)
            self.ready_id = 0
        self.set_state("running")
        self.share_folders()
        self.watch_launchers()
        self.sync_launchers()
        first, self.first_start = self.first_start, False
        self.sync_apps(first)
        if first:
            self.after_first_start()
        self.run_pending()
        self.check_windows()

    def restarted_itself(self):
        """Android says it is ready a second time: it crashed and came back
        by itself (closing Android's own screen does that, seen in the VM
        and on the Fujitsu, 2026-12-18), and then it has no network. It is
        stopped, so that the next app starts it properly."""
        self.message("error", "Android restarted by itself. It is stopped now; open the app again.", True)
        self.drop_pending()
        self.stop()

    def not_ready(self):
        self.ready_id = 0
        self.fail("Android did not start in time.")
        return False

    def fail(self, text):
        for pkg in list(self.splashes):
            self.close_splash(pkg)
        self.pending = []
        self.message("error", text, True)
        self.error = text
        self.stop()

    def on_session_end(self, status, out):
        self.session = None
        if self.ready_id:                    # else it stops a later Android READY_TIMEOUT after this one began
            GLib.source_remove(self.ready_id)
            self.ready_id = 0
        if self.state in ("starting", "running", "frozen"):
            # Android ended by itself (or Waydroid's session failed to start)
            if self.state == "starting":
                self.error = out or "Android stopped while starting."
                self.message("error", "Android could not start: %s" % self.error, True)
            for pkg in list(self.splashes):
                self.close_splash(pkg)
        self.release()

    def after_first_start(self):
        if (pins.installed() or {}).get("variant") == "GAPPS":
            self.m_ReadAndroidId()

    def sync_apps(self, first):
        """The set-up's own apps this person's Android should have (pins.due_apps):
        all at the first start, later the ones it has no record of and the ones
        a newer KiteOS pinned. Only updates of recorded apps fail quietly."""
        have = pins.installed() or {}
        settings = shares.load_settings()
        record = settings.get("apps") if isinstance(settings.get("apps"), dict) else {}
        due = [(n, s) for n, s in pins.due_apps(have, record, first) if os.path.isfile(paths.app_file(n))]
        self.install_apps(due, microg=any(n in ("MICROG_GMS", "MICROG_RE") for n, _s in due),
                          quiet=not first and all(n in record for n, _s in due))

    def install_apps(self, due, microg=False, quiet=False):
        """The set-up's own apps, one after the other, each recorded for this
        person, then what microG needs. QUIET: an update, which Android may
        refuse when the app updated itself further (said in the log only)."""
        if not due:
            if microg:
                self.ops += 1

                def granted(_ok, _out):
                    # microG's wiki: restart once after installing it (owner,
                    # 2026-12-18), with what is open brought back
                    self.ops -= 1
                    self.message("info", "microG is set up, with device registration and push messages on. "
                                 "Android restarts once to finish.", True)
                    if self.state in ("running", "frozen"):
                        self.restart()
                    else:
                        self.check_windows()
                self.run_helper(paths.RUN, ["microg"], granted)
            return
        self.ops += 1
        name, sha = due[0]
        path = paths.app_file(name)

        def done(status, out):
            self.ops -= 1
            if status != 0 and not quiet:
                self.message("error", "Could not install %s: %s" % (os.path.basename(path),
                                                                   out or "Android said no"), True)
            elif status != 0:
                print("kite-androidd: %s not updated: %s" % (name, out), file=sys.stderr)
            settings = shares.load_settings()
            record = settings.get("apps") if isinstance(settings.get("apps"), dict) else {}
            record[name] = sha                # never asked for again, even when Android said no
            settings["apps"] = record
            shares.save_settings(settings)
            GLib.timeout_add_seconds(3, lambda: (self.sync_launchers(), False)[1])
            self.install_apps(due[1:], microg, quiet)
            self.check_windows()
        self.spawn([WAYDROID, "app", "install", path], done)

    # ---------------------------------------------------------- the windows
    def watch_windows(self):
        if self.watch is not None:
            return
        try:
            if SHELL_LIB not in sys.path:
                sys.path.insert(0, SHELL_LIB)
            from kiteshell import wf
            self.watch = wf.Watch(self.on_compositor, ["view-mapped", "view-unmapped", "view-app-id-changed"])
        except Exception:
            self.watch = None

    def on_compositor(self, event):
        view = event.get("view") if isinstance(event, dict) else None
        app_id = (view or {}).get("app-id")
        if app_id and not lifecycle.is_android(app_id):
            return
        if event.get("event") == "view-mapped" and view and str(view.get("pid")) not in self.splash_pids():
            pkg = lifecycle.package_of(app_id)
            if pkg in self.splashes:
                GLib.timeout_add(300, lambda: (self.close_splash(pkg), False)[1])
        self.check_windows()

    def splash_pids(self):
        return {s.get_identifier() for s in self.splashes.values() if s.get_identifier()}

    def android_window_count(self):
        try:
            from kiteshell import wf
            return len(lifecycle.android_windows(wf.views(), self.splash_pids()))
        except Exception:
            return 0

    def check_windows(self):
        if self.state not in ("running", "frozen"):
            return
        launching = time.monotonic() < self.launching_until or bool(self.pending) or self.ops > 0
        step = lifecycle.next_step(self.state, self.android_window_count(), launching)
        if step == "thaw":
            self.cancel_timers()
            self.thaw()
        elif step == "cancel":
            self.cancel_timers()
            if launching:
                # look again when the grace is over: the app may never show
                left = max(1, int(self.launching_until - time.monotonic()) + 1)
                self.freeze_id = GLib.timeout_add_seconds(left, self.recheck)
        elif step == "arm-freeze" and not self.freeze_id:
            self.freeze_id = GLib.timeout_add_seconds(lifecycle.FREEZE_AFTER, self.freeze)

    def recheck(self):
        self.freeze_id = 0
        self.check_windows()
        return False

    def cancel_timers(self):
        for name in ("freeze_id", "stop_id"):
            source = getattr(self, name)
            if source:
                GLib.source_remove(source)
                setattr(self, name, 0)

    def container_call(self, method):
        try:
            conn = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
            conn.call_sync("id.waydro.Container", "/ContainerManager", "id.waydro.ContainerManager",
                           method, None, None, Gio.DBusCallFlags.NONE, 20000, None)
            return True
        except GLib.Error as e:
            print("kite-androidd: %s: %s" % (method, e.message), file=sys.stderr)
            return False

    def freeze(self):
        self.freeze_id = 0
        if self.state != "running" or self.android_window_count():
            return False
        if self.container_call("Freeze"):
            self.set_state("frozen")
            self.stop_id = GLib.timeout_add_seconds(lifecycle.stop_after(), self.idle_stop)
        return False

    def thaw(self):
        if self.state != "frozen":
            return
        if self.container_call("Unfreeze"):
            self.set_state("running")
            self.run_pending()
        else:
            # the container went away under us: start again
            self.state = "stopping"
            self.after_stop.append(self.start)
            self.release()

    def idle_stop(self):
        self.stop_id = 0
        if self.state == "frozen":
            self.stop()
        return False

    # ------------------------------------------------------------- stopping
    def m_Stop(self):
        if self.state in ("running", "frozen", "starting"):
            self.drop_pending()
            self.stop()

    def m_Restart(self):
        """Stop Android and start it again with what is open now: the apps
        whose windows are open, the ones still being opened, and Android's
        own screen. With nothing open it only stops: the next app starts it
        (nothing of Android runs without a window, for the battery)."""
        if self.state not in ("running", "frozen", "starting"):
            raise Failure("Android is not running. It starts when you open an Android app.")
        self.restart()

    def restart(self):
        reopen = self.open_now()
        self.drop_pending()
        self.after_stop.append(lambda: [self.request(kind, arg) for kind, arg in reopen])
        self.stop()

    def open_now(self):
        """[(kind, arg)] that brings back what is open: a "launch" for every
        app window or app being opened, "full" for Android's own screen."""
        found = []
        try:
            from kiteshell import wf
            views = lifecycle.android_windows(wf.views(), self.splash_pids())
        except Exception:
            views = []
        for view in views:
            pkg = lifecycle.package_of(view.get("app-id"))
            found.append(("launch", pkg) if pkg else ("full", None))
        found += [(kind, arg) for kind, arg in self.pending if kind in ("launch", "full")]
        found += [("launch", pkg) for pkg in self.splashes]
        now = time.monotonic()
        found += [("launch", pkg) for pkg, when in self.opened.items() if now - when < lifecycle.LAUNCH_GRACE]
        return list(dict.fromkeys(found))

    def drop_pending(self):
        """Forget what was waiting for Android, and take its splash windows
        away with it (they would stay up until READY_TIMEOUT)."""
        self.pending = []
        for pkg in list(self.splashes):
            self.close_splash(pkg)

    def stop(self):
        if self.state in ("stopped", "unset", "stopping", "setting-up"):
            return
        self.cancel_timers()
        if self.ready_id:
            GLib.source_remove(self.ready_id)
            self.ready_id = 0
        was = self.state
        self.set_state("stopping")
        if was == "frozen":
            self.container_call("Unfreeze")     # lxc-stop waits for a frozen container
        stopped = False
        try:
            conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            conn.call_sync("id.waydro.Session", "/SessionManager", "id.waydro.SessionManager", "Stop",
                           None, None, Gio.DBusCallFlags.NONE, 30000, None)
            stopped = True
        except GLib.Error:
            pass
        if self.session is not None:
            if not stopped:
                self.session.send_signal(signal.SIGTERM)
            # on_session_end releases when it has gone; the timer is for this
            # session only (a Restart starts the next one within 30 s)
            GLib.timeout_add_seconds(30, self.kill_session, self.session)
        else:
            self.release()

    def kill_session(self, session=None):
        if self.session is not None and (session is None or self.session is session):
            self.session.force_exit()
        return False

    def release(self):
        """Android has stopped: unmount the folders, stop Waydroid's service."""
        self.cancel_timers()
        self.unwatch()

        def released(_ok, _out):
            self.state = "stopped" if pins.installed() else "unset"
            self.changed()
            todo, self.after_stop = self.after_stop, []
            for f in todo:
                f()
            self.arm_exit()

        if self.state != "setting-up":
            self.state = "stopping"
        self.run_helper(paths.RUN, ["release"], released)

    def unwatch(self):
        if self.watch is not None:
            try:
                self.watch.close()
            except Exception:
                pass
            self.watch = None
        if self.monitor is not None:
            self.monitor.cancel()
            self.monitor = None

    # -------------------------------------------------------------- launchers
    def watch_launchers(self):
        if self.monitor is not None:
            return
        os.makedirs(self.private_apps(), exist_ok=True)
        self.monitor = Gio.File.new_for_path(self.private_apps()).monitor_directory(Gio.FileMonitorFlags.NONE, None)
        self.monitor.set_rate_limit(1000)
        self.monitor.connect("changed", lambda *_a: self.sync_launchers())

    def sync_launchers(self):
        try:
            written, removed = launchers.sync(self.private_apps(), paths.apps_dir(), self.icons())
        except OSError as e:
            print("kite-androidd: launchers: %s" % e, file=sys.stderr)
            return
        if written or removed:
            self.changed()

    # ----------------------------------------------------------------- splash
    def show_splash(self, pkg):
        if not pkg or pkg in self.splashes:
            return
        app = next((a for a in launchers.list_apps(self.private_apps(), self.icons()) if a["pkg"] == pkg), None)
        name = app["name"] if app else pkg
        icon = app["icon"] if app else ICON
        try:
            self.splashes[pkg] = Gio.Subprocess.new([paths.SPLASH, pkg, name, icon], Gio.SubprocessFlags.NONE)
        except GLib.Error:
            return
        GLib.timeout_add_seconds(lifecycle.READY_TIMEOUT, lambda: (self.close_splash(pkg), False)[1])

    def close_splash(self, pkg):
        proc = self.splashes.pop(pkg, None)
        if proc is not None:
            proc.send_signal(signal.SIGTERM)

    def open_manager(self):
        try:
            Gio.Subprocess.new(["/usr/lib/kite/android/kite-android"], Gio.SubprocessFlags.NONE)
        except GLib.Error:
            pass

    # ----------------------------------------------------- setup and settings
    def m_Setup(self, variant):
        if variant not in pins.OFFERED:
            raise Failure("KiteOS offers Android with microG only (MICROG), not %s." % variant)
        if self.state == "setting-up":
            raise Failure("Android is being set up already.")
        erase = pins.erases(pins.installed(), variant)
        self.with_android_stopped(lambda: self.run_setup(["install", variant], erase=erase))

    def m_Update(self):
        if not pins.installed():
            raise Failure("Android is not set up yet.")
        self.with_android_stopped(lambda: self.run_setup(["update"]))

    def m_Erase(self):
        if not pins.installed():
            raise Failure("Android is not set up yet.")
        self.with_android_stopped(lambda: self.run_setup(["erase"]))

    def with_android_stopped(self, then):
        if self.state in ("stopped", "unset"):
            then()
        else:
            self.drop_pending()
            self.after_stop.append(then)
            self.stop()

    def run_setup(self, args, erase=False, start_after=False, stdin_path=None):
        """ARGS for kite-android-setup. ERASE: the user's Android data goes
        afterwards (pins.erases: another Android image, or microG to be
        taken out). START_AFTER: Android's first start follows
        (F-Droid goes in, or the Google ID is read)."""
        self.set_state("setting-up", error="")
        self.progress = {"step": "start", "what": args[0], "done": 0, "total": 1}
        if self.paused:                  # another set-up replaces a paused one
            self.paused = None
            save_paused(None)
        set_pause(False)
        self.setup = (list(args), erase, start_after)
        self.changed()

        def paused():
            self.setup = None
            set_pause(False)
            self.paused = {"args": list(args), "erase": erase, "start_after": start_after,
                           "progress": dict(self.progress or {}, step="paused")}
            save_paused(self.paused)
            self.progress = None
            self.state = "stopped" if pins.installed() else "unset"
            self.message("info", "Setting up Android is paused. Open the Android Subsystem to carry on.", True)
            self.changed()
            self.arm_exit()

        def finished(ok, out):
            self.setup = None
            set_pause(False)
            self.progress = None
            if ok and args[0] == "erase":
                launchers.remove_all()
                remove_tree(self.private_apps())
                self.android_id = ""
                settings = shares.load_settings()
                if settings.pop("apps", None) is not None:      # Android starts as new: all of them again
                    shares.save_settings(settings)
            if ok and erase:
                self.run_setup(["erase"], start_after=True)
                return
            self.state = "stopped" if pins.installed() else "unset"
            if args[0] in ("arm-on", "arm-file"):
                self.arm_failed = not ok
            if not ok:
                self.error = out or "Setting up Android did not work."
                self.message("error", self.error, True)
            elif args[0] in ("arm-on", "arm-file"):
                self.message("info", "ARM translation is on. Apps made only for phones can be installed now; "
                             "Android starts with it the next time you open an app. If the app store still says "
                             "an app is not supported, sign out of the store and in again: it tells Google what "
                             "this Android can run only when you sign in.")
            elif args[0] == "arm-off":
                self.message("info", "ARM translation is off.")
            elif args[0] == "update":
                self.message("info", "Android is updated. Apps that came with it are brought up to date the "
                             "next time Android starts.")
            elif args[0] == "install" or start_after:
                self.message("info", "Android is set up. Its first start takes a few minutes.")
                self.first_start = True
                self.start()
            self.changed()
            self.arm_exit()

        self.run_helper(paths.SETUP, args, finished, progress=True, stdin_path=stdin_path, paused=paused)

    def m_SetArm(self, on, name):
        """ARM translation on (the translator for this processor, or NAME:
        LIBNDK or LIBHOUDINI) or off. Android stops for it."""
        if not pins.installed():
            raise Failure("Set Android up first.")
        if self.state == "setting-up":
            raise Failure("Android is being set up already.")
        if name and name not in arm.NAMES:
            raise Failure("Unknown translator: %s" % name)
        if on:
            if not name and not arm.choose():
                raise Failure("ARM translation works on Intel and AMD processors only.")
            args = ["arm-on"] + ([name] if name else [])
        else:
            args = ["arm-off"]
        self.with_android_stopped(lambda: self.run_setup(args))

    def m_ArmFromFile(self, path):
        """ARM translation on from the person's own copy of the translator's
        archive. The agent opens it as that person and passes it to the
        helper on stdin: the helper never takes a path."""
        if not pins.installed():
            raise Failure("Set Android up first.")
        if self.state == "setting-up":
            raise Failure("Android is being set up already.")
        if not os.path.isfile(path) or not os.access(path, os.R_OK):
            raise Failure("%s cannot be read." % path)
        self.with_android_stopped(lambda: self.run_setup(["arm-file"], stdin_path=path))

    def m_SetShare(self, key, on):
        if key not in [row[0] for row in shares.rows()]:
            raise Failure("No such folder to share: %s" % key)
        data = shares.load_settings()
        chosen = data.get("shares") if isinstance(data.get("shares"), dict) else {}
        chosen[key] = bool(on)
        data["shares"] = chosen
        shares.save_settings(data)
        if self.state in ("running", "frozen"):
            self.share_folders()             # applies at once
        self.changed()

    def share_folders(self):
        """Mount the switched-on folders into Android's storage (only while
        Android runs: see helper.share)."""
        def done(ok, _out):
            if not ok:
                self.message("error", "The shared folders could not be shown in Android.", False)

        self.run_helper(paths.RUN, ["share"], done)

    def m_ReadAndroidId(self):
        """Read the number Google's registration asks for. Android is woken
        (or started) for it, and pauses again afterwards like after an app."""
        self.need_setup()
        self.request("android-id", None)

    # -------------------------------------------------------------- helpers
    def run_helper(self, program, args, done, progress=False, stdin_path=None, paused=None):
        """pkexec PROGRAM ARGS; its JSON lines update progress, the Android
        ID and the error; DONE(ok, error text). STDIN_PATH: a file of the
        person's, opened here (as them) and given to PROGRAM as stdin.
        PAUSED(): called instead of DONE when PROGRAM paused (exit PAUSED)."""
        launcher = Gio.SubprocessLauncher.new(Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_MERGE)
        if stdin_path:
            launcher.set_stdin_file_path(stdin_path)
        try:
            proc = launcher.spawnv([PKEXEC, program] + list(args))
        except GLib.Error as e:
            done(False, str(e))
            return
        self.helper = proc
        errors = []

        def line(text):
            try:
                data = json.loads(text)
            except ValueError:
                return
            if not isinstance(data, dict):
                return
            if "error" in data:
                errors.append(str(data["error"]))
            elif data.get("step") == "android-id":
                self.android_id = str(data.get("value") or "")
            elif progress and "step" in data:
                self.progress = data
                # at most twice a second: the download says every megabyte
                now = time.monotonic()
                if now - self.progress_said >= 0.5 or data.get("step") != (self.progress_step or ""):
                    self.progress_said, self.progress_step = now, data.get("step")
                    self.changed()

        def end(status):
            self.helper = None
            if status == PAUSED and paused is not None and not errors:
                paused()
                return
            if status in (126, 127) and not errors:
                errors.append("Permission was not given." if status == 126 else "The helper is missing.")
            done(status == 0, "; ".join(errors))

        LineReader(proc, line, end)

    # ------------------------------------------------------------ lifetime
    def busy(self):
        return self.state not in ("stopped", "unset") or self.helper is not None or bool(self.splashes)

    def arm_exit(self):
        if self.busy():
            self.cancel_exit()
        elif not self.exit_id:
            self.exit_id = GLib.timeout_add_seconds(lifecycle.IDLE_EXIT, self.exit_if_idle)

    def cancel_exit(self):
        if self.exit_id:
            GLib.source_remove(self.exit_id)
            self.exit_id = 0

    def exit_if_idle(self):
        self.exit_id = 0
        if not self.busy() and time.monotonic() - self.last_call >= lifecycle.IDLE_EXIT - 1:
            self.loop.quit()
        else:
            self.arm_exit()
        return False

    def shutdown(self):
        """Sign-out or kite-android removed: Android stops with the agent."""
        if self.state in ("running", "frozen", "starting"):
            self.after_stop.append(self.loop.quit)
            self.stop()
            GLib.timeout_add_seconds(40, lambda: (self.loop.quit(), False)[1])
        else:
            self.loop.quit()
        return False


def clean_tail(lines):
    """The last useful line Waydroid printed, without its "[time] " prefix."""
    for text in reversed(lines):
        text = text.strip()
        if text.startswith("[") and "]" in text:
            text = text.split("]", 1)[1].strip()
        if text:
            return text[:300]
    return ""


def free_bytes(folder):
    while folder and not os.path.exists(folder):
        folder = os.path.dirname(folder)
    try:
        st = os.statvfs(folder or "/")
    except OSError:
        return 0
    return st.f_bavail * st.f_frsize


def remove_tree(folder):
    if not os.path.isdir(folder) or os.path.islink(folder):
        return
    for name in os.listdir(folder):
        path = os.path.join(folder, name)
        try:
            if os.path.isdir(path) and not os.path.islink(path):
                remove_tree(path)
            else:
                os.unlink(path)
        except OSError:
            pass
    try:
        os.rmdir(folder)
    except OSError:
        pass


def main(argv=None):
    loop = GLib.MainLoop()
    agent = Agent(loop)

    def lost(_conn, _name):
        loop.quit()

    owner = Gio.bus_own_name(Gio.BusType.SESSION, BUS_NAME, Gio.BusNameOwnerFlags.DO_NOT_QUEUE,
                             lambda conn, _n: agent.export(conn), None, lost)
    # Launchers left from the last time Android ran (or changed while the
    # agent was away) are brought up to date; Android itself is not started.
    GLib.idle_add(lambda: (agent.sync_launchers(), False)[1])
    if agent.session_running():
        agent.state = "starting"
        GLib.idle_add(lambda: (agent.watch_windows(), agent.on_ready(), False)[2])
    agent.arm_exit()
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, agent.shutdown)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, agent.shutdown)
    loop.run()
    Gio.bus_unown_name(owner)
    return 0
