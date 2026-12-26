"""Text Editor's unsaved text, kept beside the settings while it is typed, so
that a crash, a power cut or a sign-out does not take it, and closing the last
window asks nothing: the next start of Text Editor has it again. No GTK.

One JSON file for each changed document in ~/.local/state/kite/text-drafts,
readable by its owner only: path (None: never saved), text, encoding, newline,
and disk, what the file was when it was read or saved last (state()).
It goes when the text is saved or its tab is closed ("Don't save" means it)."""
import os
import uuid

from . import common

FEW_S, MANY_S = 3, 20           # after a change: soon, or less often for a long text
LONG = 500000                   # characters


def folder():
    base = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
    return os.path.join(base, "kite", "text-drafts")


def delay(length):
    """Seconds from a change until it is kept."""
    return FEW_S if length < LONG else MANY_S


def state(path):
    """[when it was changed, its size] of the file PATH, or None: not there."""
    try:
        st = os.stat(path)
        return [st.st_mtime_ns, st.st_size]
    except (OSError, TypeError, ValueError):
        return None


class Draft:
    """One document's. keep() may run in another thread; what drop() has let
    go meanwhile does not come back."""

    def __init__(self, file=None):
        self.file = file or os.path.join(folder(), uuid.uuid4().hex + ".json")
        self.turn = 0

    def keep(self, turn, path, text, encoding, newline, disk=None):
        """True when it is on the disk."""
        if turn != self.turn:
            return False
        try:
            os.makedirs(os.path.dirname(self.file), mode=0o700, exist_ok=True)
            common.save_json(self.file, {"path": path, "text": text, "encoding": encoding, "newline": newline,
                                         "disk": disk},
                             sync=True)
        except OSError as e:
            print("kite-text: the draft is not kept: %s" % e)
            return False
        if turn != self.turn:
            self._remove()
            return False
        return True

    def drop(self):
        self.turn += 1
        self._remove()

    def _remove(self):
        try:
            os.unlink(self.file)
        except OSError:
            pass


def left():
    """[(Draft, dict)] of what was not saved when Text Editor ended, oldest first."""
    try:
        files = [os.path.join(folder(), n) for n in os.listdir(folder()) if n.endswith(".json") and n[0] != "."]
        files.sort(key=os.path.getmtime)
    except OSError:
        return []
    out = []
    for file in files:
        data = common.load_json(file, {})
        if isinstance(data, dict) and isinstance(data.get("text"), str):
            path = data.get("path")
            out.append((Draft(file), {"path": path if isinstance(path, str) else None, "text": data["text"],
                                      "encoding": str(data.get("encoding") or "utf-8"),
                                      "newline": data["newline"] if data.get("newline") in ("\n", "\r\n", "\r") else "\n",
                                      "changed": _changed(file, path, data)}))
        else:
            try:                    # it may be the only copy of somebody's words: out of the way, not gone
                os.replace(file, file + ".bad")
            except OSError:
                pass
    return out


def _changed(file, path, data):
    """Has another program changed PATH since the draft FILE (its DATA) was begun?"""
    now = state(path) if isinstance(path, str) else None
    if now is None:
        return False
    if "disk" in data:
        return data["disk"] != now
    try:                            # of a Text Editor that did not write that down
        return now[0] > os.stat(file).st_mtime_ns
    except OSError:
        return True
