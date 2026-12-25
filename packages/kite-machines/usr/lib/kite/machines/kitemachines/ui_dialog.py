"""The dialogs' common parts.

    frame(ctx, title, text=None) -> (dialog, box)       title, words, and room for the rest
    field(box, caption, widget, hint=None)              a named control
    entry(text, placeholder, mono=False)
    ask(dialog, ok, destructive=False) -> bool          Cancel and OK, run, (destroy it yourself)
    save_as(ctx, title, name, pattern=None) -> path     where to save on this computer
    choose(ctx, title, folders=False, many=False, pattern=None) -> [paths]
    job(ctx, title, work, done)                         WORK(say, box) in a thread under a dialog with
                                                        a spinner, its words and Cancel
"""
import os

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

import kiteui  # noqa: E402


def frame(ctx, title, text=None):
    from .ui_containers import load_css
    load_css()
    dialog = Gtk.Dialog(transient_for=ctx.window, modal=True, destroy_with_parent=True)
    area = dialog.get_content_area()
    area.set_border_width(0)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    box.set_margin_top(18)
    box.set_margin_bottom(12)
    box.set_margin_start(22)
    box.set_margin_end(22)
    head = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    head.pack_start(kiteui.label(title, "kite-dialog-title", wrap=True), False, False, 0)
    if text:
        head.pack_start(kiteui.label(text, "kite-muted", wrap=True), False, False, 0)
    box.pack_start(head, False, False, 0)
    area.pack_start(box, True, True, 0)
    return dialog, box


def field(box, caption, widget, hint=None):
    holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    title = kiteui.label(caption, "kite-field-label")
    title.set_mnemonic_widget(widget if isinstance(widget, (Gtk.Entry, Gtk.ComboBox)) else None)
    holder.pack_start(title, False, False, 0)
    holder.pack_start(widget, False, False, 0)
    if hint:
        holder.pack_start(kiteui.label(hint, "kite-muted", "kite-small", wrap=True), False, False, 0)
    box.pack_start(holder, False, False, 0)
    return holder


def entry(text="", placeholder="", mono=False):
    widget = Gtk.Entry(text=text or "", placeholder_text=placeholder)
    kiteui.add_class(widget, "kite-field", "kite-mono" if mono else None)
    return widget


def ask(dialog, ok, destructive=False):
    dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
    button = dialog.add_button(ok, Gtk.ResponseType.OK)
    kiteui.add_class(button, "destructive-action" if destructive else "suggested-action")
    dialog.set_default_response(Gtk.ResponseType.CANCEL if destructive else Gtk.ResponseType.OK)
    kiteui.dialog_look(dialog)
    dialog.show_all()
    return dialog.run() == Gtk.ResponseType.OK


def _filter(dialog, pattern):
    if pattern:
        words, globs = pattern
        wanted = Gtk.FileFilter()
        wanted.set_name(words)
        for g in globs:
            wanted.add_pattern(g)
        dialog.add_filter(wanted)
        every = Gtk.FileFilter()
        every.set_name("Every file")
        every.add_pattern("*")
        dialog.add_filter(every)


def save_as(ctx, title, name):
    dialog = Gtk.FileChooserNative.new(title, ctx.window, Gtk.FileChooserAction.SAVE, "Save", "Cancel")
    dialog.set_do_overwrite_confirmation(True)
    folder = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD) or os.path.expanduser("~")
    dialog.set_current_folder(folder)
    dialog.set_current_name(name)
    answer = dialog.run()
    path = dialog.get_filename() if answer == Gtk.ResponseType.ACCEPT else None
    dialog.destroy()
    return path


def choose(ctx, title, folders=False, many=False, pattern=None, ok="Choose"):
    dialog = Gtk.FileChooserNative.new(title, ctx.window, Gtk.FileChooserAction.SELECT_FOLDER if folders
                                       else Gtk.FileChooserAction.OPEN, ok, "Cancel")
    dialog.set_select_multiple(many)
    _filter(dialog, pattern)
    dialog.set_current_folder(os.path.expanduser("~"))
    answer = dialog.run()
    paths = dialog.get_filenames() if answer == Gtk.ResponseType.ACCEPT else []
    dialog.destroy()
    return paths


def job(ctx, title, work, done=None, words="Working…"):
    """WORK(say, box): SAY(words) shows how far it is; a stream put in the list BOX is closed by Cancel.
    DONE(result) after it; what goes wrong is said in the dialog, which stays."""
    dialog, box = frame(ctx, title)
    line = Gtk.Box(spacing=10)
    spinner = Gtk.Spinner()
    spinner.start()
    status = kiteui.label(words, "kite-muted", wrap=True)
    line.pack_start(spinner, False, False, 0)
    line.pack_start(status, True, True, 0)
    box.pack_start(line, False, False, 0)
    button = dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
    kiteui.dialog_look(dialog)
    dialog.set_size_request(min(420, kiteui.fit_to_screen(420, 200, ctx.window)[0]), -1)
    streams, state = [], {"over": False}

    def say(text):
        GLib.idle_add(lambda: (not state["over"] and status.set_text(text), False)[1])

    def finished(result):
        if state["over"]:
            return
        state["over"] = True
        dialog.destroy()
        if done is not None:
            done(result)

    def failed(error):
        from .ui_containers import words as in_words
        if state["over"]:
            return
        state["over"] = True
        spinner.stop()
        spinner.hide()
        status.get_style_context().remove_class("kite-muted")
        kiteui.add_class(status, "kite-error-text")
        status.set_text(in_words(error))
        button.set_label("Close")

    def response(_d, _r):
        if not state["over"]:
            state["over"] = True
            for stream in streams:
                stream.close()
            ctx.toast("Stopped")
        dialog.destroy()
    dialog.connect("response", response)
    dialog.show_all()
    ctx.run(lambda: work(say, streams), finished, failed)
    return dialog
