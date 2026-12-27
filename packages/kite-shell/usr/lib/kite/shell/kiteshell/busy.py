"""The busy pointer: an arrow with a turning ring from the moment an app is
opened until its window is there, as on Windows (owner, 2026-12-28).

The compositor's plug-in kite-busy does it; here it is told what is opened:

    token = busy.begin(info, "kite-files")      a Gio.AppInfo, or its name, or both
    busy.process(token, pid)                    whose window it may be as well
    busy.end(token)                             it did not start
    busy.tray(pid)                              it has an icon in the tray, which may be all there is of it
    busy.program("/usr/bin/kite-settings", pid) a program of our own: only when it is an app

Nobody calls these but kiteshell.appscope, through which everything that is
opened goes (Start, the taskbar, the desktop, notifications, and every app that
opens something with kiteui.launch_context), and the few that start a program
by its command. A check of a web app, the lock screen and what has no window
are not opened: they do not come here.

Orders only (wf.order): nothing waits, nothing is read but whether it was done.
A compositor without the plug-in (after an update, until the next sign-in) is
asked once what it can do, and then left alone.
"""
import os

SECONDS = 10                    # as long as the ring turns at the most; Windows' own is 5 to 10
BEGIN, PROCESS, END, TRAY = ("kite-busy/" + m for m in ("begin", "process", "end", "tray"))

_able = None                    # None: not asked yet
_waiting = []                   # orders until that is known
_number = 0


def _order(method, data):
    global _able
    if _able is False:
        return
    from . import wf
    if _able:
        wf.order(method, data)
        return
    _waiting.append((method, data))
    if len(_waiting) > 1:
        return                  # asked already

    def answer(found):
        global _able
        _able = BEGIN in ((found or {}).get("methods") or [])
        waiting, _waiting[:] = list(_waiting), []
        for order in waiting:
            _order(*order)
    if not wf.order("list-methods", None, answer):
        _waiting.clear()        # no compositor at all: the next one is asked again


def names(info, app=None):
    """The app ids a window of INFO (a Gio.AppInfo) or of the app named APP may have."""
    found = [app if isinstance(app, str) else None]
    for getter in ("get_id", "get_startup_wm_class", "get_executable"):
        try:
            found.append(getattr(info, getter)())
        except (AttributeError, TypeError):
            pass
    try:
        if info.get_boolean("Terminal"):
            found.append("kite-terminal")
    except (AttributeError, TypeError):
        pass
    out = []
    for name in found:
        name = os.path.basename(name or "")
        name = name[:-len(".desktop")] if name.endswith(".desktop") else name
        if name and name not in out:
            out.append(name)
    return out


def begin(info, app=None):
    """INFO, or the app named APP, is being opened. A word for the calls after it (None: nothing to wait for)."""
    global _number
    ids = names(info, app if app is not None else None)
    if not ids:
        return None
    _number += 1
    token = "%d-%d" % (os.getpid(), _number)
    _order(BEGIN, {"token": token, "app": ids[0], "ids": ids[1:], "seconds": SECONDS})
    return token


def process(token, pid):
    if token and pid:
        _order(PROCESS, {"token": token, "pid": int(pid)})


def end(token):
    if token:
        _order(END, {"token": token})


def tray(pid):
    if pid:
        _order(TRAY, {"pid": int(pid)})


def app_of(command):
    """The Gio.DesktopAppInfo of the program COMMAND, None when it is no app: nobody waits for a window then."""
    name = os.path.basename(command or "")
    if not name:
        return None
    try:
        from gi.repository import Gio
        return Gio.DesktopAppInfo.new(name if name.endswith(".desktop") else name + ".desktop")
    except (ImportError, TypeError):            # (TypeError: there is none)
        return None


def program(command, pid):
    """The program COMMAND has been started as PID."""
    info = app_of(command)
    if info is not None:
        process(begin(info, os.path.basename(command)), pid)


def follow(context, app=None):
    """What CONTEXT (a Gio.AppLaunchContext) starts is being opened. -> a function for the pid, once it is known."""
    now = {"token": None}

    def started(_context, info, _data):
        from gi.repository import GLib
        token = now["token"] = begin(info, app)
        now["open"] = True
        try:
            over_the_bus = info.get_boolean("DBusActivatable")
        except (AttributeError, TypeError):
            over_the_bus = False
        if not over_the_bus:
            # GLib starts it before it returns, and does not say of everything that it could not.
            GLib.idle_add(lambda: (now["open"] and now["token"] == token and end(token)) and False, priority=GLib.PRIORITY_HIGH)

    def failed(_context, _word):
        end(now["token"])
        now["open"] = False

    def known(pid):
        now["open"] = False
        process(now["token"], pid)
    context.connect("launch-started", started)
    context.connect("launch-failed", failed)
    return known
