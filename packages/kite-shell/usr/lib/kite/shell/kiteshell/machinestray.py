"""The Machines sign in the tray (owner, 2026-12-29): there as long as the
KiteOS extra kite-machines is installed ("make it always visible when machine
installed"; in 2026.12.28 only while something ran). A click shows what Machines > Overview shows: how many run,
what they take, and which they are. While something runs the sign is red (owner, 2026-12-30: "make systray icon
become red when there is container/vm running"), as the signs of a microphone, a camera or a screen in use.

Whether something runs is read from what the engines keep for it in the
account's runtime folder, so nothing has to be asked or started for it:

    $XDG_RUNTIME_DIR/crun/<64 hex digits>/          one for each container that runs or is paused
    $XDG_RUNTIME_DIR/libvirt/qemu/run/<name>.xml    one for each machine that runs or is paused

What a build runs has other names there and does not count. A thing has to be
there for SETTLE_MS before the sign's words change, so a container that only
runs one command is passed over.

Costs: two inotify watches while kite-machines is installed, nothing without
it. The pop-up starts /usr/lib/kite/machines/kite-machines-status (a line of
JSON every 2 s) and ends it when it closes. The graphs behind the processor and
the memory (owner, 2026-12-29: "like in the machine overview") are of the time
it was open: nothing is measured for them while it is closed.

    python3 -m kiteshell.machinestray       what runs now (prints only)
"""
import collections
import json
import math
import os
import re
import time

STATUS = os.environ.get("KITE_MACHINES_STATUS", "/usr/lib/kite/machines/kite-machines-status")
ICON = "kite-machines-symbolic"
CONTAINER = re.compile(r"[0-9a-f]{64}")
ICONS = {"container": "kite-machines-symbolic", "vm": "kite-virtual-machine-symbolic"}
SETTLE_MS = 1200
EDGES = 24                              # px of the card around what is in it
SHOWN = 6                               # rows; the rest is a number
POINTS = 60                             # of a graph (two minutes)
REMOVED_MS = 5000                       # after a change of the apps: dpkg takes the files away a little later
FORGET_S = 60                           # closed for so long: the graphs begin anew
CPU_SCALE = 20                          # % of a processor: less than this is not drawn as a mountain
TITLE = "Machines"
OPEN = "Open Machines"


def log(text):
    print("kiteshell.machinestray: %s" % text, flush=True)


def installed():
    return os.access(STATUS, os.X_OK)


def folders():
    base = os.environ.get("XDG_RUNTIME_DIR") or "/run/user/%d" % os.getuid()
    return os.path.join(base, "crun"), os.path.join(base, "libvirt", "qemu", "run")


def names(folder):
    try:
        return os.listdir(folder)
    except OSError:
        return []


def running():
    """(containers, virtual machines) that run or are paused."""
    crun, qemu = folders()
    return (sum(1 for n in names(crun) if CONTAINER.fullmatch(n)), sum(1 for n in names(qemu) if n.endswith(".xml")))


# ----------------------------------------------------------------- its words --
def plural(n, word):
    return "%d %s%s" % (n, word, "" if n == 1 else "s")


def tip(count):
    """"2 containers and 1 virtual machine running". COUNT None: not installed."""
    if count is None:
        return None
    parts = [plural(n, w) for n, w in zip(count, ("container", "virtual machine")) if n]
    return " and ".join(parts) + " running" if parts else "Machines: nothing is running"


def memory(n):
    """As kitemachines.util.memory writes it."""
    n = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            break
        n, unit = n / 1024, {"B": "KB", "KB": "MB", "MB": "GB", "GB": "TB"}[unit]
    return "%.1f %s" % (n, unit) if n < 9.95 and n != int(n) else "%d %s" % (round(n), unit)


def percent(value):
    return "%.0f %%" % value if value >= 10 else "%.1f %%" % value


def parse(line):
    """A line of the program as a dict, or None for anything else."""
    try:
        data = json.loads(line)
    except (TypeError, ValueError):
        return None
    return data if isinstance(data, dict) and isinstance(data.get("rows"), list) else None


def tiles(data, count):
    """[(title, value, words below)] for the numbers at the top. DATA None: only COUNT, what running() says, is known."""
    if data is None:
        return [("Containers", "%d running" % count[0] if count[0] else "None running", ""),
                ("Virtual machines", "%d running" % count[1] if count[1] else "None running", "")]
    out = []
    boxes, vms, use = data.get("containers"), data.get("vms"), data.get("use")
    if boxes is None:
        out.append(("Containers", "–", "The engine does not answer"))
    else:
        rest = ", ".join("%d %s" % (boxes[k], k) for k in ("paused", "stopped") if boxes[k])
        out.append(("Containers", "%d running" % boxes["running"] if boxes["running"] else "None running",
                    rest or ("%d in all" % boxes["running"] if boxes["running"] else "None made yet")))
    if vms is None:
        out.append(("Virtual machines", "–", "The service does not answer"))
    else:
        out.append(("Virtual machines", "%d running" % vms["running"] if vms["running"] else "None running",
                    "%d in all" % vms["total"] if vms["total"] else "None made yet"))
    if boxes and boxes["running"]:              # (the engine measures containers only, as in Overview)
        out.append(("Processor", percent(use["cpu"]) if use else "–", "of %s" % plural(use["cpus"], "processor")
                    if use and use["cpus"] else "by containers"))
        out.append(("Memory", memory(use["mem"]) if use else "–", "of %s" % memory(use["mem_total"])
                    if use and use["mem_total"] else "by containers"))
    return out


def curve(values, width, height, least=0):
    """The points of a graph of VALUES, the newest at the right edge, up to 70 % of HEIGHT (kitemachines.live.Spark
    draws the same); [] for fewer than two."""
    if len(values) < 2:
        return []
    top = max([least] + list(values)) * 1.05 or 1.0
    step = width / float(POINTS - 1)
    left = width - step * (len(values) - 1)
    return [(left + i * step, height - 1 - v / top * height * 0.7) for i, v in enumerate(values)]


def row_use(row):
    """"0.3 % · 45 MB" at the end of a row; "" when it is not measured."""
    if row.get("cpu") is None or row.get("mem") is None:
        return ""
    return "%s · %s" % (percent(row["cpu"]), memory(row["mem"]))


def command(row):
    """What a click on ROW opens: a machine's screen, the containers' page."""
    return ["kite-machines", "--console", row["id"]] if row["kind"] == "vm" else ["kite-machines", "containers"]


# ------------------------------------------------------------- what runs now --
class Watch:
    """ON_CHANGE((containers, machines)) when that changes, SETTLE_MS after the last sign of it;
    ON_CHANGE(None) when kite-machines is taken away."""

    def __init__(self, on_change):
        from gi.repository import Gio
        self.on_change = on_change
        self.count = None                   # not installed
        self.monitors = {}                  # folder -> Gio.FileMonitor
        self.due = self.later = 0
        self.apps = Gio.AppInfoMonitor.get()        # kite-machines comes or goes: its .desktop file does
        self.apps.connect("changed", self.on_apps)
        self.look()

    def look(self):
        """Watch or do not, and say what runs now."""
        if installed():
            for folder in folders():
                if folder not in self.monitors or not os.path.isdir(folder):
                    self.watch(folder)
            count = running()
        else:
            for monitor in self.monitors.values():
                monitor.cancel()
            self.monitors, count = {}, None
        if count != self.count:
            self.count = count
            self.on_change(count)

    def watch(self, folder):
        """The folder is made first (the engines use one that is there): GLib looks for a missing one every 4 s."""
        from gi.repository import Gio, GLib
        old = self.monitors.pop(folder, None)
        if old is not None:
            old.cancel()
        try:
            os.makedirs(folder, mode=0o700, exist_ok=True)
            monitor = Gio.File.new_for_path(folder).monitor_directory(Gio.FileMonitorFlags.NONE, None)
        except (OSError, GLib.Error) as e:
            log(e)
            return
        monitor.connect("changed", self.on_event)
        self.monitors[folder] = monitor

    def on_apps(self, *_args):
        from gi.repository import GLib
        self.look()
        if not self.later:
            self.later = GLib.timeout_add(REMOVED_MS, self.settled_apps)

    def settled_apps(self):
        self.later = 0
        self.look()
        return False

    def on_event(self, *_args):
        from gi.repository import GLib
        if not self.due:
            self.due = GLib.timeout_add(SETTLE_MS, self.settled)

    def settled(self):
        self.due = 0
        self.look()
        return False


class Feed:
    """The status program while the pop-up is open; ON_DATA(dict) for each of its lines."""

    def __init__(self, on_data):
        self.on_data = on_data
        self.process = self.cancel = None

    def start(self):
        from gi.repository import Gio, GLib
        self.stop()
        try:
            self.process = Gio.Subprocess.new([STATUS], Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error as e:
            log(e.message)
            return
        self.cancel = Gio.Cancellable()
        self.read(Gio.DataInputStream.new(self.process.get_stdout_pipe()), self.cancel)

    def read(self, stream, cancel):
        from gi.repository import GLib

        def done(source, result):
            try:
                line, _length = source.read_line_finish_utf8(result)
            except GLib.Error:
                line = None
            if cancel.is_cancelled() or line is None:
                return
            data = parse(line)
            if data is not None:
                self.on_data(data)
            if not cancel.is_cancelled():
                self.read(source, cancel)
        stream.read_line_async(GLib.PRIORITY_DEFAULT, cancel, done)

    def stop(self):
        if self.cancel is not None:
            self.cancel.cancel()
        if self.process is not None:
            self.process.force_exit()
        self.process = self.cancel = None


# --------------------------------------------------------------- the sign --
class Sign:
    """TRAY: kiteshell.tray.Tray."""

    def __init__(self, tray):
        from gi.repository import Gtk
        self.tray = tray
        self.count = None                   # Watch: what runs, None without kite-machines
        self.card = None
        self.widget = Gtk.Button()
        self.widget.set_valign(Gtk.Align.CENTER)
        self.widget.set_no_show_all(True)
        for cls in ("tray-item", "machines-sign"):
            self.widget.get_style_context().add_class(cls)
        self.image = Gtk.Image.new_from_icon_name(ICON, Gtk.IconSize.MENU)
        self.image.set_pixel_size(tray.icon_size)
        self.widget.add(self.image)
        self.image.show()
        self.widget.connect("clicked", lambda b: card(self).toggle(b))
        self.watch = Watch(self.set_count)

    @property
    def on(self):
        return self.count is not None

    def set_icon_size(self, px):
        self.image.set_pixel_size(px)

    def set_count(self, count):
        from . import popup
        self.count = count
        popup.set_tip(self.widget, tip(count))
        style = self.widget.get_style_context()
        (style.add_class if count and sum(count) else style.remove_class)("machines-running")
        self.widget.set_visible(self.on)
        self.tray.relayout()
        if self.card is not None and not self.on and self.card.is_open:
            self.card.close()


def card(sign):
    if sign.card is None:
        sign.card = _make_card(sign)
    return sign.card


def _make_card(sign):
    from gi.repository import Gtk, Pango
    from . import popup, tips

    def label(text, cls, **more):
        made = Gtk.Label(label=text, xalign=0, ellipsize=Pango.EllipsizeMode.END, **more)
        made.get_style_context().add_class(cls)
        return made

    class Tile(Gtk.Grid):
        """A number, its name, what it is of; behind them, quietly, how it went (KEY of the program's "use")."""

        def __init__(self, key=None, least=0):
            super().__init__()
            self.get_style_context().add_class("machines-tile")
            self.key, self.least = key, least
            self.values = collections.deque(maxlen=POINTS)
            self.graph = Gtk.DrawingArea(hexpand=True, vexpand=True)
            self.graph.connect("draw", self.on_draw)
            words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
            words.get_style_context().add_class("machines-words")
            self.parts = [label("", c) for c in ("machines-small", "machines-number", "machines-small")]
            for part in self.parts:
                words.pack_start(part, False, False, 0)
            for layer in (self.graph, words):
                self.attach(layer, 0, 0, 1, 1)
                layer.show_all()
            self.set_vexpand(False)

        def add(self, use):
            if self.key and use:
                self.values.append(use[self.key])
                self.graph.queue_draw()

        def forget(self):
            self.values.clear()
            self.graph.queue_draw()

        def on_draw(self, widget, cr):
            width, height = widget.get_allocated_width(), widget.get_allocated_height()
            points = curve(self.values, width, height, self.least)
            style = widget.get_style_context()
            found, colour = style.lookup_color("shell_accent")
            if not found:
                found, colour = style.lookup_color("theme_selected_bg_color")
            if not points or not found:
                return False
            cr.new_sub_path()                   # the tile's round corners (shell.css: 6 px)
            for x, y, turn in ((width - 6, 6, -1), (width - 6, height - 6, 0), (6, height - 6, 1), (6, 6, 2)):
                cr.arc(x, y, 6, turn * math.pi / 2, (turn + 1) * math.pi / 2)
            cr.close_path()
            cr.clip()
            cr.move_to(points[0][0], height)
            for x, y in points:
                cr.line_to(x, y)
            cr.line_to(points[-1][0], height)
            cr.close_path()
            cr.set_source_rgba(colour.red, colour.green, colour.blue, 0.10)
            cr.fill()
            cr.move_to(*points[0])
            for x, y in points[1:]:
                cr.line_to(x, y)
            cr.set_line_width(1.5)
            cr.set_source_rgba(colour.red, colour.green, colour.blue, 0.45)
            cr.stroke()
            return False

        def set(self, words):
            for part, text in zip(self.parts, words):
                if part.get_text() != text:
                    part.set_text(text)

    class Row(Gtk.Button):
        def __init__(self):
            super().__init__()
            self.get_style_context().add_class("machines-row")
            self.row = None
            box = Gtk.Box(spacing=12)
            self.image = Gtk.Image()
            self.image.set_pixel_size(16)
            words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
            self.name, self.words = label("", "machines-name"), label("", "machines-small")
            tips.when_cut(self.name, self.name)
            self.use = Gtk.Label(xalign=1)
            self.use.get_style_context().add_class("machines-small")
            for part in (self.name, self.words):
                words.pack_start(part, False, False, 0)
            box.pack_start(self.image, False, False, 0)
            box.pack_start(words, True, True, 0)
            box.pack_end(self.use, False, False, 0)
            self.add(box)
            self.connect("clicked", lambda _b: opened.go(command(self.row)))

        def set(self, row):
            self.row = row
            self.image.set_from_icon_name(ICONS[row["kind"]], Gtk.IconSize.MENU)
            for part, text in ((self.name, row["name"]), (self.words, row["words"]), (self.use, row_use(row))):
                if part.get_text() != text:
                    part.set_text(text)

    class Card(popup.Popup):
        name = "machines"
        never_shade = True          # (owner, 2026-12-29: "on the tablet layout ... popup only like in desktop mode")

        def __init__(self, app):
            super().__init__(app)
            self.data = None
            self.closed = 0                     # when, on the monotonic clock
            self.feed = Feed(self.take)

        def build(self):
            self.box = box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            box.pack_start(label(TITLE, "machines-title"), False, False, 0)
            self.grid = Gtk.Grid(column_homogeneous=True, column_spacing=8, row_spacing=8)
            self.tiles = [Tile(), Tile(), Tile("cpu", CPU_SCALE), Tile("mem")]        # (in tiles()' order)
            for i, tile in enumerate(self.tiles):
                tile.set_no_show_all(True)
                self.grid.attach(tile, i % 2, i // 2, 1, 1)
            box.pack_start(self.grid, False, False, 0)
            self.heading = label("Running now", "machines-heading")
            box.pack_start(self.heading, False, False, 0)
            self.rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            box.pack_start(self.rows, False, False, 0)
            self.more = label("", "machines-more")
            self.more.set_no_show_all(True)
            box.pack_start(self.more, False, False, 0)
            link = Gtk.Button()
            link.get_style_context().add_class("link-row")
            link.add(Gtk.Label(label=OPEN, xalign=0))
            link.connect("clicked", lambda _b: self.go(["kite-machines", "overview"]))
            box.pack_start(link, False, False, 0)
            box.show_all()
            self.fill()
            return box

        def shown(self):
            if time.monotonic() - self.closed > FORGET_S:
                for tile in self.tiles:
                    tile.forget()
            self.data = None                    # (what was so when it was open last is not so now)
            self.fill()
            self.feed.start()

        def hidden(self):
            self.feed.stop()
            self.closed = time.monotonic()

        def take(self, data):
            from . import drives
            if drives.locked():                 # left open behind the lock screen: nobody looks
                self.close()
                return
            self.data = data
            for tile in self.tiles:
                tile.add(data.get("use"))
            self.fill()

        def fill(self):
            words = tiles(self.data, sign.count or (0, 0))
            for i, tile in enumerate(self.tiles):
                tile.set_visible(i < len(words))
                if i < len(words):
                    tile.set(words[i])
            rows = self.data["rows"] if self.data else []
            have = self.rows.get_children()
            for i, row in enumerate(rows[:SHOWN]):
                if i >= len(have):
                    have.append(Row())
                    self.rows.pack_start(have[i], False, False, 0)
                    have[i].show_all()
                have[i].set(row)
            for extra in have[min(len(rows), SHOWN):]:
                extra.destroy()
            self.heading.set_visible(bool(rows))
            for n in range(min(len(rows), SHOWN), -1, -1):      # as many as there is room for (a low screen, large text)
                for i, row in enumerate(have[:min(len(rows), SHOWN)]):
                    row.set_visible(i < n)
                self.more.set_text("and %d more" % (len(rows) - n))
                self.more.set_visible(len(rows) > n)
                if n <= 1 or self.box.get_preferred_height()[1] <= self.room - EDGES:
                    break

        def go(self, argv):
            from . import quick
            self.close()
            quick.run(argv)

    opened = Card(sign.tray.app)
    return opened


if __name__ == "__main__":
    print("%s; status program: %s" % (tip(running()), "yes" if installed() else "not installed"))
