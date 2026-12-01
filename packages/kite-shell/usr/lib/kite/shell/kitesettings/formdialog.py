"""A dialog with a form: a label over each field, fields that come and go
with a choice, a line that says what is wrong, OK only when it is right.
Used for a hidden or work Wi-Fi network, a fixed address, a proxy and a
VPN, so every one of them looks and behaves the same (Windows 11's forms:
the title is the first line, labels above fields, buttons at the right).

    form = FormDialog(parent, "Join a hidden network", "Intro text.", ok="Join")
    form.entry("ssid", "Network name")
    form.drop("security", "Security", items, "wpa-psk")
    form.entry("password", "Password", password=True, show_when=("security", ("wpa-psk", "sae")))
    form.check = lambda values: "" if values["ssid"] else "Type the network's name."
    values = form.ask()          # a dict, or None when cancelled

The form scrolls when it would be taller than the screen allows (1366 x 768
at a text size of 1.25 included).
"""
import os

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

import kiteui  # noqa: E402

from . import widgets  # noqa: E402


class FormDialog(Gtk.Dialog):
    def __init__(self, parent, title, intro=None, ok="OK", width=440):
        super().__init__(title=title, transient_for=parent, modal=True)
        self.set_default_size(width, -1)
        self.set_resizable(False)
        self.fields = {}            # key -> (getter, setter, widgets to show or hide)
        self.rules = []             # (key, (field, values)) visibility rules
        self.check = None           # values -> "" or what is wrong
        self.add_button("Cancel", Gtk.ResponseType.CANCEL)
        self.ok = self.add_button(ok, Gtk.ResponseType.OK)
        kiteui.add_class(self.ok, "suggested-action")
        self.set_default_response(Gtk.ResponseType.OK)
        area = self.get_content_area()
        area.set_spacing(0)
        head = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        head.set_margin_top(20)
        head.set_margin_start(24)
        head.set_margin_end(24)
        head.pack_start(kiteui.label(title, "kite-dialog-title", wrap=True), False, False, 0)
        if intro:
            head.pack_start(kiteui.label(intro, "kite-muted", wrap=True), False, False, 0)
        area.pack_start(head, False, False, 0)
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        kiteui.add_class(self.box, "kite-form")
        self.box.set_margin_start(24)
        self.box.set_margin_end(24)
        self.box.set_margin_bottom(16)
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroller.set_propagate_natural_height(True)
        scroller.set_max_content_height(max(240, screen_height(parent) - 230))
        scroller.add(self.box)
        area.pack_start(scroller, True, True, 0)
        self.error = kiteui.label("", "kite-error-text", wrap=True)
        self.error.set_margin_start(24)
        self.error.set_margin_end(24)
        self.error.set_margin_bottom(12)
        self.error.set_no_show_all(True)
        area.pack_start(self.error, False, False, 0)
        kiteui.dialog_look(self)

    # ----------------------------------------------------------------- fields --
    def _label(self, text):
        label = kiteui.label(text, "kite-field-label")
        label.set_margin_top(10)
        self.box.pack_start(label, False, False, 0)
        return label

    def entry(self, key, title, value="", placeholder=None, password=False, show_when=None, hint=None):
        label = self._label(title)
        entry = Gtk.Entry(text=value or "", visibility=not password, activates_default=True)
        kiteui.add_class(entry, "kite-field")
        if placeholder:
            entry.set_placeholder_text(placeholder)
        if password:
            entry.set_input_purpose(Gtk.InputPurpose.PASSWORD)
            entry.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY, "view-reveal-symbolic")
            entry.set_icon_tooltip_text(Gtk.EntryIconPosition.SECONDARY, "Show the password")
            entry.connect("icon-press", _eye)
        entry.connect("changed", lambda *_: self.refresh())
        self.box.pack_start(entry, False, False, 0)
        parts = [label, entry]
        if hint:
            note = kiteui.label(hint, "kite-muted", "kite-small", wrap=True)
            self.box.pack_start(note, False, False, 0)
            parts.append(note)
        self.fields[key] = (entry.get_text, entry.set_text, parts)
        self.rules.append((key, show_when))
        return entry

    def drop(self, key, title, items, active=None, show_when=None):
        label = self._label(title)
        combo = widgets.dropdown(items, active if active is not None else items[0][0],
                                 lambda _v: self.refresh())
        combo.set_halign(Gtk.Align.START)
        self.box.pack_start(combo, False, False, 0)
        self.fields[key] = (combo.get_active_id, combo.set_quietly, [label, combo])
        self.rules.append((key, show_when))
        return combo

    def tick(self, key, title, active=False, show_when=None, hint=None):
        button = Gtk.CheckButton(label=title, active=active)
        button.set_margin_top(10)
        button.connect("toggled", lambda *_: self.refresh())
        self.box.pack_start(button, False, False, 0)
        parts = [button]
        if hint:
            note = kiteui.label(hint, "kite-muted", "kite-small", wrap=True)
            note.set_margin_start(28)
            self.box.pack_start(note, False, False, 0)
            parts.append(note)
        self.fields[key] = (button.get_active, button.set_active, parts)
        self.rules.append((key, show_when))
        return button

    def file(self, key, title, value="", patterns=None, show_when=None, filter_name="Certificates"):
        """A file chosen with a button; the button shows the file's name."""
        label = self._label(title)
        state = {"path": value or ""}
        button = kiteui.pill_button(os.path.basename(state["path"]) if state["path"] else "Choose a file…",
                                    icon="document-open-symbolic", compact=True)
        button.set_halign(Gtk.Align.START)

        def show_name():
            child = button.get_child()
            text = os.path.basename(state["path"]) if state["path"] else "Choose a file…"
            for widget in child.get_children() if isinstance(child, Gtk.Box) else []:
                if isinstance(widget, Gtk.Label):
                    widget.set_text(text)
            button.set_tooltip_text(state["path"] or None)

        def choose(_button):
            chooser = Gtk.FileChooserNative(title=title, transient_for=self, action=Gtk.FileChooserAction.OPEN,
                                            accept_label="Choose")
            if patterns:
                wanted = Gtk.FileFilter()
                wanted.set_name("%s (%s)" % (filter_name, ", ".join(patterns)))
                for pattern in patterns:
                    wanted.add_pattern(pattern)
                chooser.add_filter(wanted)
            anything = Gtk.FileFilter()
            anything.set_name("All files")
            anything.add_pattern("*")
            chooser.add_filter(anything)
            if chooser.run() == Gtk.ResponseType.ACCEPT:
                state["path"] = chooser.get_filename() or ""
                show_name()
                self.refresh()
            chooser.destroy()

        def set_path(path):
            state["path"] = path or ""
            show_name()

        button.connect("clicked", choose)
        self.box.pack_start(button, False, False, 0)
        self.fields[key] = (lambda: state["path"], set_path, [label, button])
        self.rules.append((key, show_when))
        return button

    def note(self, key, text, kind="kite-muted", show_when=None):
        label = kiteui.label(text, kind, "kite-small", wrap=True)
        label.set_margin_top(4)
        self.box.pack_start(label, False, False, 0)
        self.fields[key] = (lambda: None, lambda _v: None, [label])
        self.rules.append((key, show_when))
        return label

    # ------------------------------------------------------------- behaviour --
    def values(self):
        return {key: getter() for key, (getter, _setter, _parts) in self.fields.items()}

    def visible(self, key):
        for name, rule in self.rules:
            if name != key or rule is None:
                continue
            if callable(rule):
                return bool(rule(self.values()))
            field, wanted = rule
            if self.fields[field][0]() not in wanted:
                return False
        return True

    def refresh(self):
        for key, (_getter, _setter, parts) in self.fields.items():
            shown = self.visible(key)
            for part in parts:
                part.set_no_show_all(not shown)
                part.set_visible(shown)
        problem = self.check(self.shown_values()) if self.check else ""
        self.ok.set_sensitive(not problem)
        self.ok.set_tooltip_text(problem or None)

    def shown_values(self):
        """The values of the fields on show (a hidden field counts as empty)."""
        out = self.values()
        for key in list(out):
            if not self.visible(key):
                out[key] = "" if isinstance(out[key], str) else (False if isinstance(out[key], bool) else out[key])
        return out

    def say(self, text):
        self.error.set_text(text or "")
        self.error.set_visible(bool(text))

    def ask(self, keep_open=None):
        """Run the dialog; the values on OK, None when cancelled. KEEP_OPEN
        (values -> "" or a reason) may refuse OK and keep the dialog up."""
        self.show_all()
        self.refresh()
        first = next((parts[1] for key, (_g, _s, parts) in self.fields.items()
                      if len(parts) > 1 and isinstance(parts[1], Gtk.Entry) and self.visible(key)), None)
        if first is not None:
            first.grab_focus()
        while True:
            answer = self.run()
            if answer != Gtk.ResponseType.OK:
                self.destroy()
                return None
            values = self.shown_values()
            problem = (self.check(values) if self.check else "") or (keep_open(values) if keep_open else "")
            if not problem:
                self.destroy()
                return values
            self.say(problem)


def _eye(entry, _pos, _event):
    shown = not entry.get_visibility()
    entry.set_visibility(shown)
    entry.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY,
                                  "view-conceal-symbolic" if shown else "view-reveal-symbolic")
    entry.set_icon_tooltip_text(Gtk.EntryIconPosition.SECONDARY,
                                "Hide the password" if shown else "Show the password")


def screen_height(parent):
    """The height of the screen the parent window is on (768 when unknown)."""
    try:
        display = Gdk.Display.get_default()
        window = parent.get_window() if parent is not None else None
        monitor = display.get_monitor_at_window(window) if window is not None else display.get_monitor(0)
        return monitor.get_workarea().height
    except Exception:
        return 768

