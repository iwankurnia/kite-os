"""A stand-in for the compositor's window list and its kite-away (as
docs/WEBAPPS-SHARED.md says they behave), and for a Brave with app windows, for
the tests of kitewebapps/away.py. The real two are tried by tests/webapps/run."""
import json
import os
import re
import signal
import socket
import struct
import subprocess
import sys
import threading
import time


def send(s, message):
    raw = json.dumps(message).encode()
    s.sendall(struct.pack("<I", len(raw)) + raw)


def receive(s):
    raw = b""
    while len(raw) < 4:
        part = s.recv(4 - len(raw))
        if not part:
            return None
        raw += part
    size, raw = struct.unpack("<I", raw)[0], b""
    while len(raw) < size:
        raw += s.recv(size - len(raw))
    return json.loads(raw)


class Compositor:
    def __init__(self, path):
        self.path, self.lock, self.number = path, threading.RLock(), 0
        self.views, self.away, self.expected, self.watchers, self.log = {}, set(), {}, {}, []
        self.stubborn = False           # windows ask whether to leave the page
        self.question = False
        self.able, self.hung = True, []
        self.signs = {}                 # view id -> {"asks": True} or {"popup": True}
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.bind(path)
        self.sock.listen(20)
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            try:
                s = self.sock.accept()[0]
            except OSError:
                return
            threading.Thread(target=self.one, args=(s,), daemon=True).start()

    def one(self, s):
        while True:
            try:
                m = receive(s)
            except (OSError, struct.error):
                m = None
            if m is None:
                self.watchers.pop(s, None)
                return
            if m["method"] == "test/open":
                send(s, {"id": self.open(**m["data"])})
                continue
            with self.lock:
                name = m["method"]
                if name not in ("window-rules/list-views", "kite-away/list"):
                    self.log.append((name, m["data"]))
                try:
                    send(s, self.answer(s, name, m["data"]))
                except OSError:
                    pass

    def answer(self, s, name, data):
        ok = {"result": "ok"}
        if name == "window-rules/list-views":
            return [dict(v, away=n in self.away) for n, v in self.views.items()]
        if name == "kite-away/list":
            return self.state()
        if name == "kite-hang/state":
            return {"hung": [], "views": self.hung}
        if name == "list-methods":
            return {"methods": ["window-rules/list-views"] + ["kite-away/" + m for m in ("list", "watch", "expect", "put", "bring", "keep", "close") if self.able]}
        if name in ("window-rules/events/watch", "kite-away/watch"):
            self.watchers[s] = name
        elif name == "kite-away/expect":
            self.expected[data["app_id"]] = time.monotonic() + data["seconds"]
        elif name == "kite-away/put":
            self.away.add(data["view_id"])
            self.changed()
        elif name == "kite-away/bring":
            self.away.discard(data["view_id"])
            self.changed()
        elif name in ("kite-away/close", "window-rules/close-view"):
            if not self.stubborn:
                self.close(data.get("view_id", data.get("id")))
        elif name != "window-rules/focus-view":
            return {"error": "no such method"}
        return ok

    def state(self):
        return {"away": [dict({"id": n, "app_id": v["app-id"], "title": v["title"], "pid": v["pid"]}, **self.signs.get(n, {})) for n, v in self.views.items() if n in self.away], "keep": []}

    def tell(self, kind, event):
        for s, method in list(self.watchers.items()):
            if method == kind:
                try:
                    send(s, event)
                except OSError:
                    pass

    def changed(self):
        self.tell("kite-away/watch", dict(self.state(), event="kite-away/changed"))

    # ---- what happens
    def open(self, app_id, title, pid, leave):
        """LEAVE: a file; the pretended browser ends when it is there (nobody here sends signals to a number)."""
        with self.lock:
            self.number += 1
            number = self.number
            self.views[number] = {"id": number, "app-id": app_id, "title": title, "pid": pid, "role": "toplevel", "geometry": {}, "leave": leave,
                                  "mapped": False}
            self.tell("window-rules/events/watch", {"event": "view-title-changed", "view": self.views[number]})
        time.sleep(0.15)                # its first picture takes a while: it is in the list, and not mapped
        with self.lock:
            self.views[number]["mapped"] = True
            if self.expected.pop(app_id, 0) > time.monotonic():
                self.away.add(number)
                if self.question:       # its page asks where to save something
                    self.views[900] = dict(self.views[number], id=900, parent=number, title="Save as", **{"app-id": "xdg-desktop-portal-gtk"})
                    self.away.add(900)
            self.tell("window-rules/events/watch", {"event": "view-mapped", "view": self.views[number]})
            self.changed()
            return number

    def sign(self, number, **what):
        with self.lock:
            self.signs[number] = what
            self.changed()

    def mapped(self):
        return [n for n, v in self.views.items() if v["mapped"]]

    def close(self, number):
        with self.lock:
            view = self.views.pop(number, None)
            if view is None:
                return
            self.away.discard(number)
            self.tell("window-rules/events/watch", {"event": "view-unmapped", "view": view})
            self.changed()
            if not any(v["pid"] == view["pid"] for v in self.views.values()):
                open(view["leave"], "w").close()

    def end(self):
        for number in list(self.views):
            self.close(number)
        self.sock.close()
        os.unlink(self.path)


def browser(folder):
    """The command of the pretended Brave."""
    path = os.path.join(str(folder), "brave-browser-stable")
    with open(path, "w") as f:
        f.write("#!/bin/bash\nexec -a /opt/brave.com/brave/brave %s %s \"$@\"\n" % (sys.executable, os.path.abspath(__file__)))
    os.chmod(path, 0o755)
    return path


def brave(argv):
    """One process for each folder; a second start hands its window over to the first and ends."""
    from urllib.parse import urlsplit
    options = {k: v for k, _, v in (a.partition("=") for a in argv)}
    top = options.get("--user-data-dir") or os.path.join(os.environ["HOME"], "brave")
    os.makedirs(top, exist_ok=True)
    lock, leave = os.path.join(top, "SingletonLock"), os.path.join(top, "leave")
    with open(os.path.join(os.environ["HOME"], "starts"), "a") as f:
        f.write(json.dumps(argv) + "\n")
    try:
        os.symlink("here-%d" % os.getpid(), lock)
        first = True
    except FileExistsError:
        first = False
    child = None
    if first:                                   # the page's process, busy for a second
        if os.path.exists(leave):
            os.unlink(leave)
        words = "/opt/brave.com/brave/brave --type=renderer" + (" --user-data-dir=" + top if "--user-data-dir" in options else "") + " --lang=en"
        work = "import time\nend = time.monotonic() + %s\nwhile time.monotonic() < end: pass\ntime.sleep(100)" % os.environ.get("BUSY", "1")
        child = subprocess.Popen(["bash", "-c", 'exec -a "$0" %s -c "$1"' % os.path.realpath("/proc/self/exe"), words, work])
    if "--app" in options and not os.environ.get("NO_WINDOW"):
        parts = urlsplit(options["--app"])
        app_id = "brave-%s_%s-%s" % (parts.hostname, re.sub(r'[/:*?"<>|\\]', "_", parts.path or "/"), options["--profile-directory"].replace(" ", "_"))
        s = socket.socket(socket.AF_UNIX)
        s.connect(os.environ["WAYFIRE_SOCKET"])
        send(s, {"method": "test/open", "data": {"app_id": app_id, "title": os.environ.get("TITLE", "Chat"), "leave": leave,
                                                 "pid": int(os.readlink(lock).rsplit("-", 1)[1])}})
        receive(s)
        s.close()
    if first:
        stop = []
        signal.signal(signal.SIGTERM, lambda *_: stop.append(1))
        end = time.monotonic() + 60
        while not stop and not os.path.exists(leave) and time.monotonic() < end:
            time.sleep(0.02)
        child.kill()
        child.wait()
        os.unlink(lock)


if __name__ == "__main__":
    brave(sys.argv[1:])
