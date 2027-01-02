"""The shell may have as many files open as the system allows, its apps as many as always.

Linux counts, for all programs of a person together, the files that were sent over a socket and not taken out
yet, and refuses to send another one when there are more than the sender's own limit on open files: ETOOMANYREFS,
"Too many references: cannot splice". Every picture a window draws is sent that way. So one program that fills its
sockets ended the taskbar, at the usual limit of 1024 (2027-01-02, three times in five minutes). With the
system's own limit (524288) the shell goes on. The compositor does the same (patches/wayfire, 46).

The apps it starts get the usual limit back (appscope, started): a program that uses select() cannot handle a file
with a higher number than 1023, and some close every file they could have, one by one. The shell's own small
helpers (pactl, kite-shell-config ...) keep the high one; they have a handful of files open.

    openfiles.allow_many()      once, as the shell starts
    openfiles.as_before()       this process again, before it becomes another program
    openfiles.as_before(pid)    an app that was just started
    openfiles.started(process)  the same for a Gio.Subprocess; returns it

Costs: one system call at the start and two for each app.
"""
import resource

usual = None                            # the limit the shell was started with, once it has a higher one


def allow_many():
    global usual
    try:
        soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        if soft != hard:
            resource.setrlimit(resource.RLIMIT_NOFILE, (hard, hard))
            usual = soft
    except (OSError, ValueError):
        pass                            # it stays as it is


def as_before(pid=0):
    """Process PID (0: this one) has the usual limit again, unless it has chosen one of its own."""
    global usual
    if usual is None:
        return
    try:
        pid = int(pid)
        soft, hard = resource.prlimit(pid, resource.RLIMIT_NOFILE)
        if soft == hard and soft > usual:
            resource.prlimit(pid, resource.RLIMIT_NOFILE, (usual, hard))
        if pid == 0:
            usual = None
    except (OSError, TypeError, ValueError):
        pass                            # it has ended already


def started(process):
    if usual is not None:
        as_before(process.get_identifier())         # None once it has ended
    return process
