"""The compositor's IPC (Wayfire), for the shell's modules.

    wf.call("scale/toggle")                 one request, one answer
    wf.views()                              the open app windows, newest focus first
    watch = wf.Watch(callback, ["plugin-activation-state-changed"])
    peek = wf.Watch(callback, method="kite-peek/watch")     # another plug-in's events
    wf.methods()                            # what the compositor offers
    watch = wf.Watch(callback, events, again=look)          # look() after a connection that was cut
    keys = wf.Watch(callback, method="command/register-binding", data={"binding": "KEY_ESC"})      # a key, until close()
    watch.close()

`Watch` keeps one connection open and calls `callback(event_dict)` from the
GLib main loop for each event: no thread, no timer. Everything here fails
soft: without a compositor socket `call` raises `wf.Error` and `Watch` simply
never calls back.

Wayfire waits for no reader: when a program stands still for seconds (swapping,
a sleep) its socket fills up and what follows is thrown away, now and then in
the middle of a message. `Watch` then opens a new connection and calls `again`,
so that its owner looks at the state anew instead of hearing nothing until the
next sign-in.
"""
import json
import os
import socket
import struct


MOST = 32 << 20                 # bytes of one message: more is text read as a length, after a cut
AGAIN_MS = (1000, 2000, 5000, 15000, 60000)      # tries for a new connection; then the compositor is gone


class Error(Exception):
    pass


def socket_path():
    path = os.environ.get("WAYFIRE_SOCKET")
    if path:
        return path
    # For programs D-Bus or systemd started: kite-session's place for it, then
    # Wayfire's own (a session from before 2026.12.16), never another account's.
    guesses = []
    if os.environ.get("XDG_RUNTIME_DIR"):
        guesses.append(os.path.join(os.environ["XDG_RUNTIME_DIR"], "kite-wayfire.socket"))
    if os.environ.get("WAYLAND_DISPLAY"):
        guesses.append("/tmp/wayfire-%s.socket" % os.environ["WAYLAND_DISPLAY"])
    for guess in guesses:
        try:
            if os.lstat(guess).st_uid == os.getuid():
                return guess
        except OSError:
            continue
    return None


def _send(sock, method, data):
    payload = json.dumps({"method": method, "data": data or {}}).encode()
    sock.sendall(struct.pack("<I", len(payload)) + payload)


def _read(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise OSError("connection closed")
        buf += chunk
    return buf


def _receive(sock):
    (size,) = struct.unpack("<I", _read(sock, 4))
    if size > MOST:
        raise OSError("a message was cut")
    return json.loads(_read(sock, size).decode())


def call(method, data=None, timeout=2.0):
    path = socket_path()
    if not path:
        raise Error("no compositor socket")
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(path)
            _send(s, method, data)
            answer = _receive(s)
    except (OSError, ValueError) as e:
        raise Error("compositor did not answer: %s" % e)
    if isinstance(answer, dict) and "error" in answer:
        raise Error("%s: %s" % (method, answer["error"]))
    return answer


def order_views(views):
    """App windows only, the most recently focused first."""
    apps = [v for v in views if v.get("role") == "toplevel" and v.get("mapped", True)]
    return sorted(apps, key=lambda v: v.get("last-focus-timestamp", 0), reverse=True)


def views():
    return order_views(call("window-rules/list-views"))


def methods():
    """The IPC methods this compositor offers (a set; empty when it cannot
    tell), to see whether an optional plug-in such as kite-peek is there."""
    try:
        answer = call("list-methods")
    except Error:
        return set()
    return set(answer.get("methods", [])) if isinstance(answer, dict) else set()


class Watch:
    """Events from the compositor, delivered in the GLib main loop."""

    def __init__(self, callback, events=None, method="window-rules/events/watch", again=None, data=None):
        self.callback = callback
        self.method, self.again = method, again
        self.data = data or ({"events": events} if events else {})
        self.sock = None
        self.source = None
        self.tries = 0
        self.due = 0                                 # the timer of the next try
        self.open()

    def open(self):
        """True once connected."""
        path = socket_path()
        if not path:
            return False
        try:
            from gi.repository import GLib
            self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self.sock.settimeout(2.0)
            self.sock.connect(path)
            _send(self.sock, self.method, self.data)
            _receive(self.sock)                      # the "ok" answer
            self.source = GLib.io_add_watch(self.sock.fileno(), GLib.PRIORITY_DEFAULT,
                                            GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, self._ready)
            return True
        except (OSError, ValueError, ImportError):
            self.close()
            return False

    def _cut(self):
        """The connection ended, and not by close(): a new one soon."""
        from gi.repository import GLib
        self.source = None
        self.close()
        self.tries = 0
        self.due = GLib.timeout_add(AGAIN_MS[0], self._retry)

    def _retry(self):
        from gi.repository import GLib
        self.due = 0
        if self.open():
            if self.again is not None:
                try:
                    self.again()
                except Exception as e:
                    print("kiteshell.wf: %s" % e)
            return False
        self.tries += 1
        if self.tries < len(AGAIN_MS):
            self.due = GLib.timeout_add(AGAIN_MS[self.tries], self._retry)
        return False

    def _ready(self, _fd, condition):
        from gi.repository import GLib
        if condition & (GLib.IO_HUP | GLib.IO_ERR):
            self._cut()
            return False
        try:
            event = _receive(self.sock)
        except (OSError, ValueError):
            self._cut()
            return False
        try:
            self.callback(event)
        except Exception as e:                       # a listener must not end the watch
            print("kiteshell.wf: %s" % e)
        return True

    def close(self):
        if self.due:
            from gi.repository import GLib
            GLib.source_remove(self.due)
            self.due = 0
        if self.source is not None:
            from gi.repository import GLib
            GLib.source_remove(self.source)
            self.source = None
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None
