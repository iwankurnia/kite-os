"""What KiteOS Start shows while there are words in its search box (owner's
picture, 2026-12-25; docs/audit/start.md): the best match with its actions,
more apps, commands and actions, pages of Settings, files, the web. With ">"
in front: a command, the programs that begin so and the last commands.

Drawn again at each change of the words. What takes longer comes later, each
from a thread, and fills a place of its own: the files (kiteshell/filesearch.py)
and whether the app found is running (kiteshell/startcommands.py).
"""
import os
import threading

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

from . import filesearch, startcommands, startdata, tips  # noqa: E402
from .startkit import Item, chip, clear, kiteui, label, mark, style, symbol  # noqa: E402

BEST_ICON = 38
LINE_ICON = 22
SIGN = 20               # px of a one-colour sign in that room: a size they are drawn for
MOST_APPS = 4           # under the best match, until "more" is asked for
MOST_SETTINGS = 3
RECENT_FILES = 2        # "Open Recent" chips
MOST_ACTIONS = 4
ASLEEP = 0.45           # the last search's files, until this one's come


class Results(Gtk.Box):
    def __init__(self, start):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.start = start
        self.programs = startcommands.Programs()
        self.table = None               # known safe ways to start an app
        self.pages = None               # Settings' pages (startpages.Index)
        self.text = None                # what is drawn
        self.best = None                # what Enter opens
        self.more = False               # all the apps that match, not only the first
        self.keys = {}                  # a letter -> its item, for Alt+letter
        self.app = None                 # the app of the best match, for what runs
        self.asked = 0                  # the number of the last question about it
        self.found = None               # (pids, their processes) of that app
        self.files_found, self.files_text = None, ""
        self.files = None

    # -------------------------------------------------------------- the drawing --
    def warm(self):
        """Read once, on a thread, as Start opens: the programs on PATH and
        the pages of Settings."""
        def work():
            from . import startpages
            self.programs.read()
            pages = self.pages or startpages.Index()
            pages.load()
            self.pages = pages
            self.table = self.table or startcommands.load_table()
        threading.Thread(target=work, daemon=True, name="kite-start-warm").start()

    def forget(self):
        """Start is closed: nothing of the last search stays."""
        self.asked += 1
        clear(self)
        self.files = self.best = self.app = self.found = self.text = None
        self.files_found, self.files_text, self.keys, self.more = None, "", {}, False

    def show(self, text):
        if text != self.text:
            self.more = False
        self.text, self.best, self.app, self.files = text, None, None, None
        self.keys = {}
        clear(self)
        command = startcommands.command_of(text)
        if command is not None:
            self.show_command(command)
        else:
            self.show_search(text)
        self.show_all()
        self.mark_best()

    def headings(self):
        return [w for w in self.walk() if isinstance(w, Gtk.Label) and w.get_style_context().has_class("heading")]

    def walk(self):
        for child in self.get_children():
            yield child
            if isinstance(child, Gtk.Box):
                yield from child.get_children()

    def section(self, box, title):
        lab = self.start.heading(title, any(isinstance(w, Item) or isinstance(w, Gtk.Box) for w in self.get_children()
                                            if w is not box) or bool(box.get_children()))
        box.pack_start(lab, False, False, 0)
        return lab

    def mark_best(self):
        for item in self.items():
            mark(item, "best", item is self.best)

    def items(self):
        out = []

        def look(widget):
            if isinstance(widget, Item):
                out.append(widget)
            elif isinstance(widget, Gtk.Container):
                widget.foreach(look)
        look(self)
        return out

    def give_letters(self, items):
        """Alt+letter for each of ITEMS that shows its key."""
        items = [i for i in items if i.letter_words]
        for item, letter in zip(items, startdata.alt_letters([i.letter_words for i in items], "".join(self.keys))):
            item.letter.set_text("Alt+%s" % letter if letter else "")
            item.letter.set_visible(bool(letter))
            if letter:
                self.keys[letter.lower()] = item

    def line(self, image, title, under, what, words=None, end=Pango.EllipsizeMode.END, right=None):
        """A row: a picture, a title, a quiet line under it, a key at the right.
        WORDS: what its Alt+letter is taken from (None: it has none)."""
        s = self.start
        item = Item(s, what, "result", title if not under else "%s, %s" % (title, under), "result")
        box = Gtk.Box(spacing=9)
        image.set_valign(Gtk.Align.CENTER)
        box.pack_start(image, False, False, 0)
        both = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, valign=Gtk.Align.CENTER)
        item.title = label(title, "result-title", end=end)
        both.pack_start(item.title, False, False, 0)
        item.under = label(under or "", "result-where", end=Pango.EllipsizeMode.START if what[0] == "file" else end)
        if under:
            both.pack_start(item.under, False, False, 0)
        box.pack_start(both, True, True, 0)
        if right:
            box.pack_end(style(Gtk.Label(label=right), "result-facts"), False, False, 0)
        item.letter = chip("")
        item.letter.set_no_show_all(True)
        item.letter_words = words
        box.pack_end(item.letter, False, False, 0)
        item.add(box)
        tips.when_cut(item, item.title)
        return item

    # --------------------------------------------------------------- a search --
    def show_search(self, text):
        s = self.start
        best, settings = startdata.search(s.shown, text, s.settings_ids)
        first = (best + settings)[:1]
        if first:
            app = s.by_id[first[0]]
            best = [i for i in best if i != app["id"]]
            settings = [i for i in settings if i != app["id"]]
            self.section(self, "Best Match")
            self.pack_start(self.best_card(app), False, False, 0)
        if best:
            self.section(self, "Apps")
            for i in best if self.more else best[:MOST_APPS]:
                self.pack_start(self.app_line(i), False, False, 0)
            if len(best) > MOST_APPS and not self.more:
                self.pack_start(self.line(self.sign("view-more-horizontal-symbolic"), "Show %d more" % (len(best) - MOST_APPS),
                                          None, ("more-apps",), "show"), False, False, 0)
        self.actions = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.pack_start(self.actions, False, False, 0)
        self.fill_actions()
        rows = [self.app_line(i) for i in settings[:MOST_SETTINGS]]
        rows += [self.line(self.sign(p["icon"]), p["title"], "Settings › %s" % p["under"] if p["under"] else "Settings",
                           ("page", p["page"], p["row"]), p["title"])
                 for p in (self.pages.search(text, MOST_SETTINGS) if self.pages is not None and len(text.strip()) > 1 else [])]
        if rows:
            self.section(self, "Settings")
            for row in rows[:MOST_SETTINGS + 1]:
                self.pack_start(row, False, False, 0)
        self.files = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.pack_start(self.files, False, False, 0)
        self.fill_files()
        if first:
            self.ask_running(app)

    def sign(self, name):
        image = symbol(name, SIGN)
        image.set_size_request(LINE_ICON, LINE_ICON)
        return image

    def app_line(self, aid):
        s = self.start
        app = s.by_id[aid]
        return self.line(s.icon(aid, LINE_ICON), app["name"], self.kind(app), ("app", aid), app["name"])

    @staticmethod
    def kind(app):
        if app.get("phone"):
            return "App on %s" % (app.get("phone_name") or "your phone")
        return app["generic"] if app["generic"] and app["generic"] != app["name"] else "Application"

    def best_card(self, app):
        """The app Enter opens, and under a line what else it can do."""
        s = self.start
        card = style(Gtk.Box(orientation=Gtk.Orientation.VERTICAL), "best-card")
        path = GLib.find_program_in_path(app["exec"]) if app["exec"] else None
        what = "App on %s" % (app["phone_name"] or "your phone") if app.get("phone") else "Application"
        top = Item(s, ("app", app["id"]), "result", "%s, %s, best match" % (app["name"], what), "best-top")
        line = Gtk.Box(spacing=12)
        line.pack_start(s.badged(s.icon(app["id"], BEST_ICON), [app["id"]]), False, False, 0)
        both = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
        both.pack_start(label(app["name"], "best-title"), False, False, 0)
        both.pack_start(label(what + ("  •  " + path if path and not app.get("phone") else ""), "result-where",
                              end=Pango.EllipsizeMode.MIDDLE), False, False, 0)
        line.pack_start(both, True, True, 0)
        line.pack_end(chip("Enter ↵"), False, False, 0)
        top.add(line)
        card.pack_start(top, False, False, 0)
        chips = [(("recent", app["id"], uri), "Open Recent: %s" % name) for uri, name in self.recent_files(app)]
        info = app["info"]
        chips += [(("action", app["id"], a), info.get_action_name(a)) for a in info.list_actions() or []]
        if chips:
            card.pack_start(style(Gtk.Separator(), "best-line"), False, False, 0)
            wrap = self.under_line(kiteui().Wrap(spacing=8, line_spacing=6))
            for what_, words in chips[:RECENT_FILES + MOST_ACTIONS]:
                item = Item(s, what_, "chip", words, "action-chip")
                line = Gtk.Box(spacing=7)
                line.pack_start(Gtk.Label(label="↳"), False, False, 0)
                cut = Gtk.Label(label=words, ellipsize=Pango.EllipsizeMode.MIDDLE, max_width_chars=34)
                line.pack_start(cut, False, False, 0)
                item.add(line)
                tips.when_cut(item, cut)
                wrap.add(item)
            card.pack_start(wrap, False, False, 0)
        self.best = top
        return card

    @staticmethod
    def under_line(box):
        """The place under the best match's line."""
        box.set_margin_start(14)
        box.set_margin_end(12)
        box.set_margin_top(8)
        box.set_margin_bottom(9)
        return box

    def recent_files(self, app):
        """[(uri, name)] of the files opened last with APP, from the list every
        GTK app writes (~/.local/share/recently-used.xbel)."""
        program = os.path.basename(app["exec"] or "")
        out = []
        for item in sorted(Gtk.RecentManager.get_default().get_items(), key=lambda i: -i.get_modified()):
            if item.get_private_hint() or not item.is_local():
                continue
            for name in item.get_applications():
                command = item.get_application_info(name)[-3]           # (command, times, when)
                words = (command or "").strip("'\"").split()
                if name.casefold() == app["name"].casefold() or (program and words and os.path.basename(words[0]) == program):
                    if item.exists():
                        out.append((item.get_uri(), item.get_display_name()))
                    break
            if len(out) >= RECENT_FILES:
                break
        return out

    # ------------------------------------------------------ commands and actions --
    def fill_actions(self):
        """Run it in Terminal, end it, start it another way."""
        s, text = self.start, self.text.strip()
        for letter in [k for k, i in self.keys.items() if i.get_ancestor(Gtk.Box) is self.actions]:
            del self.keys[letter]
        clear(self.actions)
        rows = []
        best = self.best.what[1] if self.best is not None else None
        app = s.by_id[best] if best else None
        pids = self.found[0] if self.found is not None and self.app is app else []
        if len(text) > 1 and not any(c.isspace() for c in text):
            found = self.programs.beginning(text, 1)
            if found and (found[0] == text or len(text) > 2):
                rows.append(self.line(s.named_icon("kite-terminal", LINE_ICON), ">" + found[0], "Run it in Terminal",
                                      ("run", found[0]), found[0]))
        if pids:
            rows.append(self.kill_line(app, "kill"))
        if app is not None and self.table:
            for command, words, argv, alone in startcommands.actions(self.table, app["exec"], GLib.find_program_in_path):
                if not (alone and pids):
                    rows.append(self.line(self.sign("media-playback-start-symbolic"), ">" + command, words,
                                          ("start", argv, app["id"]), words.replace("Start", "")))
        if rows:
            self.section(self.actions, "Commands & Actions")
            for row in rows:
                self.actions.pack_start(row, False, False, 0)
        self.actions.show_all()
        self.give_letters(self.fresh())

    def fresh(self):
        """The rows that show a letter and have none yet."""
        return [i for i in self.items() if getattr(i, "letter_words", None) and i not in self.keys.values()]

    def kill_line(self, app, letter):
        n = self.found[1]
        name = startcommands.short_name(app)
        return self.line(self.start.named_icon("kite-terminal", LINE_ICON), ">kill " + name,
                         "End the running instance of %s" % app["name"] if n == 1
                         else "End %d running instances of %s" % (n, app["name"]), ("kill", app["id"]), letter)

    def ask_running(self, app):
        """Is APP running? Answered from a thread; fill_actions then."""
        self.app, self.found = app, None
        self.asked += 1
        if not startcommands.can_end(app):
            return
        number = self.asked

        def work():
            from . import wf
            try:
                windows = [(v.get("pid"), v.get("app-id")) for v in wf.views()]
            except wf.Error:
                windows = []
            procs = startcommands.processes()
            GLib.idle_add(answer, startcommands.running(app, procs, windows), procs)

        def answer(running, procs):
            if number == self.asked and self.start.is_open:
                pids, instances = running
                if pids:
                    self.found = (pids, instances, procs)
                    if startcommands.command_of(self.text) is None:
                        self.fill_actions()
                    else:
                        self.fill_command_end()
            return False
        threading.Thread(target=work, daemon=True, name="kite-start-running").start()

    def kill(self, item):
        """Asked once more in the row; then ended, as Task Manager does it."""
        if not getattr(item, "sure", False):
            item.sure = True
            mark(item, "sure", True)
            item.title.set_text("End %s now?" % self.app["name"])
            item.under.set_text("Press again to end it. What is not saved is lost")
            item.get_accessible().set_name("End %s now? Press again to end it. What is not saved is lost" % self.app["name"])
            return
        pids, _n, procs = self.found
        ended = startcommands.end(pids, procs, GLib.timeout_add)
        item.sure = False
        mark(item, "sure", False)
        item.set_sensitive(False)
        item.title.set_text("%s was asked to end" % self.app["name"] if ended else "%s could not be ended" % self.app["name"])
        item.under.set_text("What does not end by itself is ended in 3 seconds" if ended else "It has ended already, or is not yours")
        self.found = None

    # ------------------------------------------------------------------ the files --
    def on_files(self, text, found):
        """The indexer's answer for TEXT (None: no indexer, or no text)."""
        self.files_found, self.files_text = found, text
        if self.files is not None and text == self.text:
            self.fill_files()
            self.files.show_all()
            self.mark_best()

    def fill_files(self):
        box = self.files
        for letter in [k for k, i in self.keys.items() if i.what[0] in ("more", "web")]:
            del self.keys[letter]
        clear(box)
        q = self.text
        state = filesearch.files_state(self.files_found, self.files_text, q)
        found = self.files_found or []
        if self.best is not None and self.best.what[0] in ("file", "web"):
            self.best = None
        if found:
            self.section(box, "Matching Files")
            rows = [self.file_line(f) for f in found]
            if state == "stale":
                # the last search's files until this one's come: greyed, no
                # click, no Enter, no arrow key (they are not an answer)
                for row in rows:
                    row.set_sensitive(False)
                    row.set_opacity(ASLEEP)
            elif self.best is None:
                self.best = rows[0]
            for row in rows:
                box.pack_start(row, False, False, 0)
            if GLib.find_program_in_path("kite-files"):
                box.pack_start(self.line(self.sign("system-search-symbolic"), "Show more in Files", None, ("more", q), "more"),
                               False, False, 0)
        if self.best is None and not found and state != "stale" and not self.keys:
            what = "No apps, settings or files match" if self.files_found is not None else "No apps or settings match"
            box.pack_start(style(Gtk.Label(label=what), "empty"), False, False, 0)
        self.section(box, "Web")
        web = self.line(self.sign("globe-symbolic"), "Search the web for ‘%s’" % q.strip(), "Brave Search", ("web", q), "web")
        box.pack_start(web, False, False, 0)
        if self.best is None and not self.keys:
            self.best = web
        box.show_all()
        self.give_letters(self.fresh())

    def file_line(self, f):
        # the indexer's type; without one (contents not read), from the name
        folder = f["type"] == "inode/directory" or not f["type"] and os.path.isdir(f["path"])
        ctype = "inode/directory" if folder else f["type"] or Gio.content_type_guess(f["name"], None)[0]
        facts = [w for w in ("Folder" if folder else filesearch.size_text(f.get("size")), startdata.ago(f["mtime"])) if w]
        row = self.line(self.file_sign(ctype), f["name"], filesearch.folder_label(f["folder"]), ("file", f["path"]),
                        end=Pango.EllipsizeMode.MIDDLE, right="  •  ".join(facts))
        return row

    @staticmethod
    def file_sign(ctype):
        gicon = Gio.content_type_get_symbolic_icon(ctype) if ctype else None
        theme = Gtk.IconTheme.get_default()
        if gicon is None or theme.lookup_by_gicon(gicon, SIGN, Gtk.IconLookupFlags.FORCE_SIZE) is None:
            gicon = Gio.ThemedIcon.new("text-x-generic-symbolic")
        image = Gtk.Image.new_from_gicon(gicon, Gtk.IconSize.DND)
        image.set_pixel_size(SIGN)
        image.set_size_request(LINE_ICON, LINE_ICON)
        return image

    # ------------------------------------------------------------------ a command --
    def show_command(self, command):
        """">": what Enter runs, the programs that begin so, the last commands."""
        s = self.start
        kept = startcommands.history(s.cfg)
        typed = command.strip()
        first, past = startcommands.suggestions(command, self.programs, kept)
        self.found = None
        self.ending = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.pack_start(self.ending, False, False, 0)
        if typed:
            self.section(self, "Command")
            card = style(Gtk.Box(orientation=Gtk.Orientation.VERTICAL), "best-card")
            top = Item(s, ("run", command), "result", "Run %s in Terminal" % typed, "best-top")
            line = Gtk.Box(spacing=12)
            line.pack_start(s.named_icon("kite-terminal", BEST_ICON), False, False, 0)
            both = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
            both.pack_start(label(typed, "best-title", end=Pango.EllipsizeMode.MIDDLE), False, False, 0)
            both.pack_start(label("Run it in Terminal, as it is typed", "result-where"), False, False, 0)
            line.pack_start(both, True, True, 0)
            line.pack_end(chip("Enter ↵"), False, False, 0)
            top.add(line)
            card.pack_start(top, False, False, 0)
            card.pack_start(style(Gtk.Separator(), "best-line"), False, False, 0)
            quiet = Item(s, ("quiet", command), "chip", "Run without a window", "action-chip")
            words = Gtk.Box(spacing=7)
            for part in (Gtk.Label(label="↳"), Gtk.Label(label="Run without a window"), chip("Ctrl+Enter")):
                words.pack_start(part, False, False, 0)
            quiet.add(words)
            row = self.under_line(Gtk.Box())
            row.pack_start(quiet, False, False, 0)
            card.pack_start(row, False, False, 0)
            self.pack_start(card, False, False, 0)
            self.best = top
        first = [n for n in first if n != typed]
        rows = []
        if first:
            self.section(self, "Programs")
            for n, name in enumerate(first):
                row = self.line(s.named_icon("kite-terminal", LINE_ICON), ">" + name,
                                "Run it in Terminal" + ("  •  Tab writes it out" if n == 0 else ""), ("run", name), name)
                rows.append(row)
        for row in rows:
            self.pack_start(row, False, False, 0)
        if past:
            lab = self.section(self, "Last commands")
            lab.set_tooltip_text("Kept on this computer only")
            for c in past:
                self.pack_start(self.line(self.sign("document-open-recent-symbolic"), ">" + c, None, ("run", c), c), False, False, 0)
            self.pack_start(self.line(self.sign("user-trash-symbolic"), "Clear the last commands", None, ("forget",), "clear"),
                            False, False, 0)
        if not typed and not past:
            self.pack_start(style(Gtk.Label(label="Type a command. Enter runs it in Terminal", wrap=True), "empty"), False, False, 0)
        self.completion = first[0] if first else None
        self.give_letters(self.fresh())
        app = startcommands.named_app(command, s.shown)
        if app is not None:
            self.ask_running(app)

    def fill_command_end(self):
        """">kill NAME" with the name of an app that runs: ending it stands
        first, as `kill` itself takes only numbers."""
        clear(self.ending)
        self.section(self.ending, "Best Match")
        row = self.kill_line(self.app, "kill")
        self.ending.pack_start(row, False, False, 0)
        self.ending.show_all()
        self.best = row
        self.give_letters(self.fresh())
        self.mark_best()
