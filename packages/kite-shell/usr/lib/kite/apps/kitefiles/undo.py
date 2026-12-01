"""Undo for Files (A4-8): the last Move to the Trash, rename, move or copy,
reversed with Ctrl+Z (or the Undo button on the notice), as Windows'
File Explorer does. No GTK here, so it is tested without a screen.

    record = undo.Record("rename", [(old, new)])
    record.label()                 # "Undo rename"
    record.reverse()               # -> (paths put back, [(path, message)] failed)

Kinds and their pairs:
    trash   [trash.Item]           restored to where they were (a free name if taken)
    rename  [(old, new)]           renamed back
    move    [(source, moved_to)]   moved back (rename on one drive, copy and remove across)
    copy    [(source, copy)]       the copies go to the Trash (nothing is deleted for good)
"""
import os

from . import engine, names, trash

KINDS = ("trash", "rename", "move", "copy")


class Record:
    def __init__(self, kind, pairs):
        if kind not in KINDS:
            raise ValueError("unknown kind %r" % kind)
        self.kind = kind
        self.pairs = list(pairs)

    def __bool__(self):
        return bool(self.pairs)

    def label(self):
        return {"trash": "Undo delete", "rename": "Undo rename", "move": "Undo move",
                "copy": "Undo copy"}[self.kind]

    def reverse(self, cancel=None):
        """Put things back. Returns (the paths things are at again, failures)."""
        back, failed = [], []
        for pair in self.pairs:
            if cancel is not None and cancel.is_set():
                break
            try:
                where = getattr(self, "_" + self.kind)(pair)
                if where:
                    back.append(where)
            except OSError as e:
                path = pair.original if self.kind == "trash" else pair[1]
                failed.append((path, engine._message(e)))
        return back, failed

    # ---- one item each ----
    @staticmethod
    def _trash(item):
        return trash.restore(item)

    @staticmethod
    def _rename(pair):
        old, new = pair
        engine.rename_noreplace(new, old)
        return old

    @staticmethod
    def _move(pair):
        source, moved = pair
        if not os.path.lexists(moved):
            raise FileNotFoundError(2, "It is no longer there", moved)
        folder = os.path.dirname(source)
        target = source
        if os.path.lexists(target):            # something took its name meanwhile: keep both
            target = os.path.join(folder, names.free_name(
                os.path.basename(source), lambda n: os.path.lexists(os.path.join(folder, n)),
                is_dir=os.path.isdir(moved) and not os.path.islink(moved)))
        try:
            engine.rename_noreplace(moved, target)
            return target
        except OSError as e:
            if getattr(e, "errno", None) != 18:  # EXDEV: across drives, copy then remove
                raise
        res = engine.Job("move", [moved], folder).run()
        if not res.ok or not res.created:
            raise OSError(5, "Could not move it back", moved)
        made = res.created[0]
        if made != target and not os.path.lexists(target):
            engine.rename_noreplace(made, target)
            made = target
        return made

    @staticmethod
    def _copy(pair):
        _source, copy = pair
        if os.path.lexists(copy):
            trash.trash(copy)
        return None
