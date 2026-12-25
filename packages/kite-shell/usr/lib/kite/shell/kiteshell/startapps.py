"""KiteOS Start as it opens (owner's pictures, 2026-12-25; docs/audit/start.md):
the pinned apps as cards, a folder unfolded in place, the four apps used last,
and All Apps by the alphabet.

Everything here is built while Start is closed and kept. `Home.update` looks at
what the arrangement and the apps say now and makes only the part again that
says something else.
"""
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GLib, Gtk, Pango, PangoCairo  # noqa: E402

from . import motion, startdata, tips  # noqa: E402
from .startkit import Cells, Columns, Item, clear, label, mark, style, symbol, two_lines  # noqa: E402

APP_ICON = 42
ROW_ICON = 24           # Recent and All Apps, as Windows 11 (owner, 2026-12-26: "slightly bigger icon", "refer to windows"; it was 20)
HEAD_ICON = 20          # the folder beside an open folder's name
FOLDER_ICON = 36        # app icons in an open folder
FOLDER_PREVIEW = 4      # a folder's card always shows a 2x2 grid, empty cells included
MINI, MINI_GAP = 18, 8  # px of each icon in that grid, and between them (owner, 2026-12-26: "little bit more space")
GAP = 12                # px between the cards
CARD_WORDS = 94         # px a name has on a card, and in an open folder
CELL_WORDS = 116
SIDE = 6                # px at both sides of the cards and rows, from the list's own margin
UNDER = 6               # px under an open folder, inside its revealer: room for its shadow
NOTCH = (8, 7)          # the open folder's tip that points at its card or row: half its width, its height
RADIUS = 8              # the open folder's corners
UNFOLD_MS = 160
ASK_FROM = 9            # Launch All asks once more from this many apps
INDEX_STEP = 11.2       # px between the letters of the index, at 100 % text


class Home(Gtk.Box):
    def __init__(self, start):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.start = start
        self.drawn = {}                 # part -> what it was made for
        self.pane = None                # the open folder
        self.letters = {}               # letter -> its line in All Apps
        self.first_heading = self.add_heading("Pinned")
        self.cards = Cells(startdata.COLUMNS, GAP, GAP, CARD_WORDS)
        self.cards.set_margin_start(SIDE)
        self.cards.set_margin_end(SIDE)
        start.target(self.cards, "cards")       # between the cards, and the empty rest of a line
        self.pack_start(self.cards, False, False, 0)
        self.none = style(Gtk.Label(label="Drag an app here to pin it"), "nothing-pinned")
        self.none.set_margin_start(SIDE)
        self.none.set_margin_end(SIDE)
        self.none.set_no_show_all(True)
        start.target(self.none, "none")
        self.pack_start(self.none, False, False, 0)
        self.recent_heading = self.add_heading("Recent", True)
        self.recent = self.add_columns(self)
        self.all_heading = self.add_heading("All Apps", True)
        self.list = self.add_columns(self)
        self.phones = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.pack_start(self.phones, False, False, 0)
        self.index = Index(self)

    @staticmethod
    def add_columns(box):
        columns = Columns(44)
        columns.set_margin_start(SIDE)
        columns.set_margin_end(SIDE)
        box.pack_start(columns, False, False, 0)
        return columns

    def add_heading(self, text, after=False):
        lab = self.start.heading(text, after)
        self.pack_start(lab, False, False, 0)
        return lab

    # ------------------------------------------------------- what is shown --
    def update(self):
        s = self.start
        cfg, have = s.cfg, {a["id"] for a in s.shown}
        base = (s.generation, s.window.get_scale_factor() if s.window is not None else 1, s.text_scale())
        opened = self.pane.name if self.pane is not None else None
        cards = startdata.shown_pins(cfg, have)
        members = [cfg["folders"][k[7:]] for k in cards if k.startswith("folder:")]
        recent = startdata.recent(cfg, have)
        rows = startdata.alphabet(cfg, s.shown)
        phones = startdata.phone_sections(s.shown)
        wanted = {"cards": (base, cards, members), "recent": (base, recent), "rows": (base, rows), "phones": (base, phones)}
        if wanted == self.drawn and opened is None:
            return
        page, place = self.pane.page if self.pane is not None else 0, s.scroll.get_vadjustment().get_value()
        if self.pane is not None:
            self.drop_pane()
        if wanted["cards"] != self.drawn.get("cards"):
            self.cards.fill([self.card(key) for key in cards])
            self.cards.set_visible(bool(cards))
            self.none.set_visible(not cards)
        if wanted["recent"] != self.drawn.get("recent"):
            self.recent.fill(*[[self.row("app", i, s.by_id[i]["name"], "recent") for i in recent[side::2]] for side in (0, 1)])
            self.recent.set_visible(bool(recent))
            self.recent_heading.set_visible(bool(recent))
        if wanted["rows"] != self.drawn.get("rows"):
            self.fill_rows(rows)
        if wanted["phones"] != self.drawn.get("phones"):
            self.fill_phones(phones)
        self.drawn = wanted
        if opened is not None and opened in cfg["folders"]:
            self.open_folder(opened, animate=False)
            if self.pane is not None and page:
                self.pane.show_page(page)
            s.keep_place(place)

    def fill_rows(self, groups):
        self.letters = {}
        self.list.fill(*[[self.line(*what) for what in side] for side in startdata.columns(groups)])
        self.index.set_letters({g[0] for g in groups})

    def fill_phones(self, sections):
        clear(self.phones)
        for title, ids in sections:
            self.phones.pack_start(self.start.heading(title, True), False, False, 0)
            block = self.add_columns(self.phones)
            block.fill(*[[self.row("app", i, self.start.by_id[i]["name"], "phone") for i in half]
                         for half in startdata.halves(ids)])
        self.phones.show_all()

    def say(self, words="", recent=False):
        """While something is dragged over the lists: what letting go does, in
        the title of the one it is over."""
        self.recent_heading.set_text("Recent" + (words if recent else ""))
        self.all_heading.set_text("All Apps" + ("" if recent else words))

    def headings(self):
        """The titles that are pinned at the top while their rows scroll. Not
        that of the cards: it would cover one."""
        return [w for box in (self, self.phones) for w in box.get_children()
                if isinstance(w, Gtk.Label) and w is not self.first_heading and w.get_style_context().has_class("heading")]

    # ------------------------------------------------------------- the parts --
    def card(self, pin, ghost=False):
        s = self.start
        kind, key = ("folder", pin[7:]) if pin.startswith("folder:") else ("app", pin)
        name = key if kind == "folder" else s.by_id[key]["name"]
        members = s.cfg["folders"].get(key, []) if kind == "folder" else [key]
        item = Item(s, (kind, key), "card", name if kind == "app" else "%s, folder with %d apps" % (name, len(members)),
                    "card")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        if kind == "folder":
            face = Gtk.Grid(row_spacing=MINI_GAP, column_spacing=MINI_GAP, halign=Gtk.Align.CENTER)
            for i in range(FOLDER_PREVIEW):
                small = s.icon(members[i], MINI) if i < len(members) and members[i] in s.by_id else Gtk.Box()
                small.set_size_request(MINI, MINI)
                face.attach(small, i % 2, i // 2, 1, 1)
            style(item, "folder-card")
        else:
            face = s.icon(key, APP_ICON)
        box.pack_start(s.badged(face, members), False, False, 0)
        words = item.words = two_lines(name)
        box.pack_start(words, False, False, 0)
        if kind == "folder":
            words.set_lines(1)
            box.pack_start(style(symbol("pan-down-symbolic", 12), "chevron"), False, False, 0)
        item.add(box)
        tips.when_cut(item, words)
        if ghost:
            style(item, "ghost")
        else:
            s.draggable(item)
        s.target(item, "card")
        return item

    def line(self, kind, key, name=None):
        if kind == "letter":
            lab = style(Gtk.Label(label=key, xalign=0), "letter")
            self.letters.setdefault(key, lab)
            return lab
        return self.row(kind, key, name)

    def row(self, kind, key, name, where="row"):
        s = self.start
        item = Item(s, (kind, key), where, name if kind == "app" else "%s, folder" % name, "app-row")
        box = Gtk.Box(spacing=10)
        if kind == "folder":
            image = Gtk.Image.new_from_icon_name("folder", Gtk.IconSize.MENU)
            image.set_pixel_size(ROW_ICON)
        else:
            image = s.icon(key, ROW_ICON)
        box.pack_start(image, False, False, 0)
        words = label(name)
        box.pack_start(words, True, True, 0)
        tips.when_cut(item, words)
        members = s.cfg["folders"].get(key, []) if kind == "folder" else [key]
        badge = s.badge(members)
        badge.set_valign(Gtk.Align.CENTER)
        if kind == "folder":
            box.pack_end(style(symbol("pan-down-symbolic", 12), "chevron"), False, False, 0)
        box.pack_end(badge, False, False, 0)
        item.add(box)
        if where != "phone":
            s.draggable(item)
            s.target(item, "row")
        return item

    # ---------------------------------------------------------------- folders --
    def open_folder(self, name, animate=True):
        """Unfold the folder NAME right under the line of its card, or under its
        own row in All Apps; the same again folds it."""
        if self.pane is not None:
            same = self.pane.name == name and not self.pane.folding
            if same:
                self.close_folder()
                return
            self.drop_pane()
        key = startdata.fkey(name)
        holder = self.cards.items.get(key)
        row = None if holder is not None else next(
            (w for side in self.list.sides for w in side if isinstance(w, Item) and w.key == key), None)
        if holder is None and row is None:
            return
        self.pane = Pane(self, name, holder or row)
        self.pane.show_all()
        if holder is not None:
            self.cards.unfold(self.pane, holder)
        else:
            self.list.unfold(self.pane, row)
        self.pane.unfold(animate)

    def close_folder(self, animate=True):
        if self.pane is not None:
            self.pane.fold(animate)

    def drop_pane(self):
        """The pane goes at once (folded, or to be made again)."""
        pane, self.pane = self.pane, None
        if pane is None:
            return
        pane.leave()
        dragged = self.start.drag["item"] if self.start.drag is not None else None
        if dragged is not None and dragged.is_ancestor(pane):
            dragged.get_parent().remove(dragged)            # GTK tells the end of a drag only to a widget that lives
        (self.list if pane.get_parent() is self.list else self.cards).fold(pane)
        pane.destroy()

    # ------------------------------------------------------------------ index --
    def jump(self, letter):
        line = self.letters.get(letter)
        if line is not None:
            self.start.scroll_to(line)

    def first_of(self, letter):
        """The first app under LETTER."""
        line = self.letters.get(letter)
        for side in self.list.sides:
            if line in side:
                return side[side.index(line) + 1]
        return None


class Pane(Gtk.Revealer):
    """An open folder: its name, its apps by eights, Launch All."""

    def __init__(self, home, name, holder):
        super().__init__(transition_duration=UNFOLD_MS,
                         transition_type=motion.revealer(Gtk.RevealerTransitionType.SLIDE_DOWN))
        self.home, self.start, self.name, self.holder = home, home.start, name, holder
        self.folding = self.naming = False
        self.page, self.wheel = 0, {"total": 0.0, "locked": False, "time": 0}
        self.edge = [0, 0]              # the timer that turns the page under a held app, and the way
        s = self.start
        self.members = [i for i in s.cfg["folders"].get(name, []) if i in s.by_id]
        self.per = startdata.FOLDER_COLUMNS * startdata.FOLDER_ROWS
        card = style(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin_top=GAP, margin_bottom=UNDER), "folder")
        self.card = card
        ground = Gtk.EventBox(visible_window=False)      # drop on empty space: the folder's end
        ground.add_events(Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.SMOOTH_SCROLL_MASK | Gdk.EventMask.TOUCH_MASK)
        ground.connect("scroll-event", self.on_scroll)
        ground.connect("button-press-event", lambda _w, e: e.button == 3 and s.show_entries(s.folder_menu(self.name), ground, e))
        ground.add(card)
        ground.connect("draw", self.draw_card)
        s.target(ground, "pane")
        self.add(ground)
        card.pack_start(self.head(), False, False, 0)
        self.cells = Cells(startdata.FOLDER_COLUMNS, 8, 6, CELL_WORDS)
        self.cells.most = self.per
        self.cells.set_valign(Gtk.Align.START)
        self.high = None                # px of a page, once there are several
        self.cells.fill([self.cell(i) for i in self.members])
        card.pack_start(self.cells, False, False, 0)
        self.dots = style(Gtk.Box(halign=Gtk.Align.CENTER), "page-dots")
        self.dots.set_no_show_all(True)
        card.pack_start(self.dots, False, False, 0)
        self.note = style(Gtk.Label(), "folder-note")
        card.pack_start(self.note, False, False, 0)
        self.connect("notify::child-revealed", self.on_revealed)
        self.show_page(0)

    def head(self):
        head = style(Gtk.Box(spacing=8), "folder-head")
        image = Gtk.Image.new_from_icon_name("folder", Gtk.IconSize.MENU)
        image.set_pixel_size(HEAD_ICON)
        head.pack_start(image, False, False, 0)
        self.title = Gtk.Label(label=self.name, xalign=0, ellipsize=Pango.EllipsizeMode.END, max_width_chars=22)
        style(self.title, "folder-title")
        tips.when_cut(self.title, self.title)
        head.pack_start(self.title, False, False, 0)
        self.entry = Gtk.Entry(has_frame=False, text=self.name, width_chars=16, max_length=60)
        self.entry.get_accessible().set_name("Folder name")
        self.entry.set_no_show_all(True)
        style(self.entry, "folder-title")
        self.entry.connect("activate", lambda _e: self.rename(True))
        self.entry.connect("focus-out-event", lambda *_: self.rename(True) and False)
        head.pack_start(self.entry, False, False, 0)
        self.pencil = self.button("Rename the folder", lambda _b: self.edit(), symbol("document-edit-symbolic", 14))
        head.pack_start(self.pencil, False, False, 0)
        count = len(self.members)
        head.pack_start(style(Gtk.Label(label="(%d item%s)" % (count, "" if count == 1 else "s")), "folder-count"),
                        False, False, 0)
        close = self.button("Close the folder", lambda _b: self.home.close_folder(),
                            symbol("window-close-symbolic", 12), Gtk.Label(label="Esc"))
        head.pack_end(close, False, False, 0)
        self.launch_words = Gtk.Label(label="Launch All")
        self.launch = self.button("Launch all the apps in this folder", self.on_launch_all,
                                  symbol("media-playback-start-symbolic", 12), self.launch_words)
        self.launch.connect("focus-out-event", lambda *_: self.ask(False) and False)
        self.launch.connect("leave-notify-event", lambda *_: self.ask(False) and False)
        self.asked = None               # the question of on_launch_all while it stands there
        head.pack_end(self.launch, False, False, 0)
        return head

    def button(self, name, do, *parts):
        b = style(Gtk.Button(focus_on_click=False, valign=Gtk.Align.CENTER), "chip-button")
        box = Gtk.Box(spacing=6)
        for part in parts:
            box.pack_start(part, False, False, 0)
        b.add(box)
        b.get_accessible().set_name(name)
        if len(parts) == 1:
            style(b, "only")
            b.set_tooltip_text(name)
        b.connect("clicked", do)
        return b

    def cell(self, key, ghost=False):
        s = self.start
        name = s.by_id[key]["name"]
        item = Item(s, ("app", key), "cell", name, "cell")
        item.folder = self.name
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.pack_start(s.badged(s.icon(key, FOLDER_ICON), [key]), False, False, 0)
        words = item.words = two_lines(name)
        box.pack_start(words, False, False, 0)
        item.add(box)
        tips.when_cut(item, words)
        if ghost:
            style(item, "ghost")
        else:
            s.draggable(item)
        s.target(item, "cell")
        return item

    def draw_card(self, _ground, cr):
        """The folder's white card with a tip that points at the card or the
        row it belongs to: one outline, which CSS cannot draw."""
        card = self.card
        wide, high = card.get_allocated_width() - 1, card.get_allocated_height() - 1
        half, tip = NOTCH
        spot = self.holder.translate_coordinates(card, 0, 0) if self.holder.get_realized() else None
        middle = None
        if spot is not None:                    # a card's middle; a row's folder sign
            middle = spot[0] + (self.holder.get_allocated_width() // 2 if self.holder.where == "card" else 19)
            middle = max(RADIUS + half + 2, min(middle, wide - RADIUS - half - 2))
        ctx = card.get_style_context()
        cr.save()
        cr.translate(0.5, GAP + 0.5)
        cr.new_path()
        cr.arc(wide - RADIUS, RADIUS, RADIUS, -1.5708, 0)
        cr.arc(wide - RADIUS, high - RADIUS, RADIUS, 0, 1.5708)
        cr.arc(RADIUS, high - RADIUS, RADIUS, 1.5708, 3.14159)
        cr.arc(RADIUS, RADIUS, RADIUS, 3.14159, 4.71239)
        if middle is not None:
            cr.line_to(middle - half, 0)
            cr.line_to(middle, -tip)
            cr.line_to(middle + half, 0)
        cr.close_path()
        solid = self.start.card.get_style_context().has_class("solid")
        for width, name in ((5, "shell_shadow_near"), (3, "shell_shadow_near"), (0, "theme_base_color" if solid else "start_tile_strong"), (1, "theme_fg_color" if solid else "start_line_strong")):
            found, c = ctx.lookup_color(name)
            if not found:
                continue
            cr.set_source_rgba(c.red, c.green, c.blue, c.alpha * (0.35 if width > 1 else 1))
            if width:
                cr.set_line_width(width)
                cr.stroke_preserve()
            else:
                cr.fill_preserve()
        found, c = ctx.lookup_color("start_tile_shine")
        if found and not solid:                 # the lighter line along the top of the glass
            cr.new_path()
            cr.set_source_rgba(c.red, c.green, c.blue, c.alpha)
            for x1, x2 in ((RADIUS, wide - RADIUS),) if middle is None else ((RADIUS, middle - half), (middle + half, wide - RADIUS)):
                cr.move_to(x1, 1)
                cr.line_to(x2, 1)
            cr.stroke()
        cr.restore()
        return False

    # ---- opening and closing ----
    def unfold(self, animate):
        mark(self.holder, "open", True)
        self.cells.fit()
        if not animate:
            self.set_transition_duration(0)
        self.set_reveal_child(True)
        self.set_transition_duration(UNFOLD_MS)

    def fold(self, animate=True):
        if self.folding:
            return
        self.rename(True)
        self.folding = True
        mark(self.holder, "open", False)
        focus = self.start.window.get_focus()
        if focus is not None and focus.is_ancestor(self):
            self.start.window.set_focus(self.holder if self.start.keyed else None)
        if not animate or not self.get_child_revealed() or not self.get_mapped():
            self.home.drop_pane()
            return
        self.set_reveal_child(False)

    def on_revealed(self, *_):
        if self.folding and not self.get_child_revealed():
            self.home.drop_pane()
        elif self.get_child_revealed():
            self.start.show_whole(self)

    def leave(self):
        self.stop_edge()
        mark(self.holder, "open", False)

    # ---- its name ----
    def edit(self):
        self.title.hide()
        self.pencil.hide()
        self.naming = True
        self.entry.show()
        self.entry.set_text(self.name)
        self.entry.grab_focus()

    def rename(self, keep):
        """The name in the field is taken (KEEP) or left as it was."""
        if not self.naming:
            return False
        self.naming = False             # first: hiding the field takes its focus, which asks here again, to keep it
        self.entry.hide()
        self.title.show()
        self.pencil.show()
        s = self.start
        cfg = startdata.rename_folder(s.cfg, self.name, self.entry.get_text()) if keep else s.cfg
        if cfg is not s.cfg:
            self.name = self.entry.get_text().strip()
            s.cfg = cfg
            s.save()
            GLib.idle_add(lambda: s.is_open and s.home.update() and False)
        return True

    # ---- all of them at once ----
    def ask(self, on):
        if bool(self.asked) != on:
            self.asked = startdata.Ask() if on else None
            self.launch_words.set_text("Launch %d apps?" % len(self.members) if on else "Launch All")
        return False

    def on_launch_all(self, _button):
        if len(self.members) >= ASK_FROM:
            self.ask(True)
            if not self.asked.press():
                return
        self.start.launch_all(self.members)

    # ---- pages ----
    @property
    def pages(self):
        return startdata.folder_size(len(self.cells.keys))[0]

    def show_page(self, page):
        blank = self.pages > 1
        if blank and self.high is None:
            # the last page is as high as the first: nothing under the folder jumps
            self.cells.first = 0
            self.cells.arrange()
            width = max(200, self.home.cards.get_allocated_width() - 22)         # less the card's padding
            self.high = self.cells.get_preferred_height_for_width(width)[1]
        self.cells.set_size_request(-1, self.high if blank else -1)
        self.page = max(0, min(page, self.pages - 1))
        self.cells.first = self.page * self.per
        self.cells.arrange()
        self.note.set_text("Page %d of %d  •  Press Esc to close" % (self.page + 1, self.pages) if blank
                           else "Press Esc to close")
        clear(self.dots)
        self.dots.set_visible(blank)
        for p in range(self.pages if blank else 0):
            b = style(Gtk.Button(relief=Gtk.ReliefStyle.NONE, can_focus=False), "page-dot")
            b.add(style(Gtk.Box(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER), "dot"))
            b.set_tooltip_text("Page %d of %d" % (p + 1, self.pages))
            b.get_accessible().set_name("Page %d of %d" % (p + 1, self.pages))
            mark(b, "current", p == self.page)
            b.connect("clicked", lambda _b, p=p: GLib.idle_add(lambda: self.show_page(p) and False))
            self.dots.pack_start(b, False, False, 0)
            b.show_all()

    def turn(self, by):
        """The page after or before; the keyboard goes along. False at the end."""
        if not 0 <= self.page + by < self.pages:
            return False
        self.show_page(self.page + by)
        items = self.cells.shown_items()
        items[0 if by > 0 else -1].grab_focus()
        return True

    def on_scroll(self, _w, event):
        """Sideways, or with Shift, a page a gesture (up and down scroll Start)."""
        if self.pages < 2 or event.direction != Gdk.ScrollDirection.SMOOTH:
            return False
        w = self.wheel
        _ok, dx, dy = event.get_scroll_deltas()
        if event.state & Gdk.ModifierType.SHIFT_MASK and not dx:
            dx = dy
        if event.is_scroll_stop_event() or event.time - w["time"] > 250:
            w["total"], w["locked"] = 0.0, False
        if abs(dx) <= abs(dy) and not event.state & Gdk.ModifierType.SHIFT_MASK:
            return False
        w["time"] = event.time
        w["total"], flip, w["locked"] = startdata.wheel_flip(w["total"], dx, w["locked"], 1.0)
        if flip:
            self.show_page(self.page + flip)
        return True

    def drag_edge(self, x):
        """An app held at the folder's left or right edge turns the page there."""
        width = self.get_allocated_width()
        way = -1 if x < 28 else (1 if x > width - 28 else 0)
        if way != self.edge[1] or not 0 <= self.page + way < self.pages:
            self.stop_edge()
        if way and 0 <= self.page + way < self.pages and not self.edge[0]:
            self.edge = [GLib.timeout_add(500, self.edge_turn), way]

    def edge_turn(self):
        way, self.edge = self.edge[1], [0, 0]
        if self.start.drag is not None:
            self.show_page(self.page + way)
        return False

    def stop_edge(self):
        if self.edge[0]:
            GLib.source_remove(self.edge[0])
        self.edge = [0, 0]


class Index(Gtk.DrawingArea):
    """A to Z at Start's right edge: a click, a drag or the arrow keys go to a
    letter of All Apps. Letters without apps are pale."""

    def __init__(self, home):
        super().__init__(halign=Gtk.Align.END, valign=Gtk.Align.START, can_focus=True)
        self.home, self.have, self.at = home, set(), None
        self.set_size_request(16, -1)
        style(self, "index")
        self.get_accessible().set_name("Letters of All Apps")
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_MOTION_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                        | Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.SMOOTH_SCROLL_MASK)
        self.connect("draw", self.on_draw)
        self.connect("button-press-event", self.on_pointer)
        self.connect("motion-notify-event", self.on_pointer)
        self.connect("button-release-event", lambda *_: self.point(None))
        self.connect("focus-out-event", lambda *_: self.point(None))

    def set_letters(self, have):
        self.have = set(have)
        self.queue_draw()

    def point(self, letter):
        self.at = letter
        self.queue_draw()
        return False

    def nearest(self, y):
        """The letter with apps nearest to Y."""
        step = self.get_allocated_height() / float(len(startdata.INDEX))
        n = int(y / step)
        some = [i for i, c in enumerate(startdata.INDEX) if c in self.have]
        return startdata.INDEX[min(some, key=lambda i: (abs(i - n), i))] if some else None

    def on_pointer(self, _w, event):
        if event.type == Gdk.EventType.BUTTON_PRESS and event.button != 1:
            return False
        letter = self.nearest(event.y)
        if letter is not None and letter != self.at:
            self.point(letter)
            self.home.jump(letter)
        return True

    def step(self, by):
        """The next letter with apps, for the arrow keys."""
        some = [c for c in startdata.INDEX if c in self.have]
        if some:
            at = some.index(self.at) + by if self.at in some else 0
            self.point(some[max(0, min(at, len(some) - 1))])
            self.home.jump(self.at)

    def on_draw(self, _w, cr):
        width, height = self.get_allocated_width(), self.get_allocated_height()
        step = height / float(len(startdata.INDEX))
        ctx = self.get_style_context()
        ink = ctx.get_color(self.get_state_flags())
        found, accent = ctx.lookup_color("theme_selected_bg_color")
        layout = self.create_pango_layout("")
        font = self.get_pango_context().get_font_description().copy()
        size = min(font.get_size(), int(step * 0.80 * 0.75 * Pango.SCALE))     # px of a step -> pt
        font.set_size(size)
        layout.set_font_description(font)
        every = 1 if step >= 9 else (2 if step >= 5 else 3)     # too low a screen for all: every second letter
        for n, c in enumerate(startdata.INDEX):
            y = n * step + step / 2.0
            on = c == self.at
            if on and found:
                cr.set_source_rgba(accent.red, accent.green, accent.blue, 1)
                cr.arc(width / 2.0, y, 7.5, 0, 6.2832)
                cr.fill()
            if n % every and not on:
                continue
            layout.set_text(c, -1)
            w, h = layout.get_pixel_size()
            if on:
                cr.set_source_rgba(*_on(accent))
            else:
                cr.set_source_rgba(ink.red, ink.green, ink.blue, ink.alpha * (1.0 if c in self.have else 0.38))
            cr.move_to((width - w) / 2.0, y - h / 2.0)
            PangoCairo.show_layout(cr, layout)
        return False


def _on(colour):
    """Black or white, whichever reads better on COLOUR."""
    light = 0.299 * colour.red + 0.587 * colour.green + 0.114 * colour.blue
    return (0, 0, 0, 1) if light > 0.6 else (1, 1, 1, 1)
