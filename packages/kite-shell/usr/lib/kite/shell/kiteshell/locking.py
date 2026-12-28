"""Starting kite-lock from the programs that ask for the lock (kite-powerd, the shell).

    locking.start(done, at_once=False)      DONE(ok) once the screen is covered, or cannot be
    locking.say_open()                      a notification: the screen was to be locked and is not

kite-lock looks after its lock screen by itself and says when the screen stays open. Only when somebody ends kite-lock
itself (no memory, `killall`) nobody is left to do that: so it is started again here, and then said.
"""
import os
import sys

COMMAND = "kite-lock"
TIMES = 3


def say_open():
    try:
        from gi.repository import Gio, GLib
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        bus.call_sync("org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.freedesktop.Notifications", "Notify",
                      GLib.Variant("(susssasa{sv}i)", (
                          "KiteOS", 0, "system-lock-screen", "The screen is not locked",
                          "The lock screen could not be started. Do not leave the computer alone: save your work and restart it, or shut it down.",
                          [], {"urgency": GLib.Variant("y", 2)}, 0)), None, Gio.DBusCallFlags.NONE, 3000, None)
    except Exception as e:                      # noqa: BLE001 - it is in the log
        print("cannot say that the screen is open: %s" % e, file=sys.stderr)


def start(done=None, at_once=False, command=None, log=lambda _text: None, times=TIMES):
    """kite-lock's process (not the later ones'), None when it could not be started. AT_ONCE: without the fade."""
    from gi.repository import GLib
    env = ["%s=%s" % pair for pair in os.environ.items()] + (["KITE_LOCK_AT_ONCE=1"] if at_once else [])
    try:
        pid, *_ = GLib.spawn_async([command or COMMAND], envp=env, flags=GLib.SpawnFlags.DO_NOT_REAP_CHILD
                                   | GLib.SpawnFlags.SEARCH_PATH | GLib.SpawnFlags.STDOUT_TO_DEV_NULL
                                   | GLib.SpawnFlags.STDERR_TO_DEV_NULL)
    except GLib.Error as e:
        log("kite-lock: %s" % e.message)
        return None

    def reap(child, status):
        GLib.spawn_close_pid(child)
        if os.WIFSIGNALED(status):
            log("kite-lock was killed (signal %d)" % os.WTERMSIG(status))
            if times > 1 and start(done, at_once, command, log, times - 1) is not None:
                return
            from kitelock import covered
            if not covered.noted():
                say_open()
        if done is not None:
            done(os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0)

    GLib.child_watch_add(GLib.PRIORITY_DEFAULT, pid, reap)
    return pid
