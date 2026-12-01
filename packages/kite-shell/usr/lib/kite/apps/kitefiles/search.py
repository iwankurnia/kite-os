"""Search by name below a folder. No GTK: tested by
tests/shell/test_files_search.py. Runs on a worker thread; the caller sets
CANCEL when the person leaves the folder or changes the words."""
import os
import stat
import unicodedata


def fold(text):
    """Lower case without accents: 'Résumé' matches 'resume'."""
    text = unicodedata.normalize("NFKD", text).casefold()
    return "".join(c for c in text if not unicodedata.combining(c))


def matcher(query):
    """A function name -> bool: every word of QUERY must be in the name."""
    words = [fold(w) for w in query.split() if w]
    if not words:
        return lambda name: True

    def match(name):
        n = fold(name)
        return all(w in n for w in words)
    return match


def walk(root, query, cancel=None, show_hidden=False, batch=200, limit=20000):
    """Yield lists of matching paths below ROOT (breadth first, so near
    things come first), BATCH at a time. Symbolic links are listed but never
    entered (no loops). Unreadable folders are passed over."""
    match = matcher(query)
    queue = [root]
    found = []
    count = 0
    while queue:
        folder = queue.pop(0)
        if cancel is not None and cancel.is_set():
            return
        try:
            it = os.scandir(folder)
        except OSError:
            continue
        with it:
            entries = sorted(it, key=lambda e: e.name)
        for entry in entries:
            if cancel is not None and cancel.is_set():
                return
            if not show_hidden and entry.name.startswith("."):
                continue
            try:
                is_dir = stat.S_ISDIR(entry.stat(follow_symlinks=False).st_mode)
            except OSError:
                is_dir = False
            if match(entry.name):
                found.append(entry.path)
                count += 1
                if len(found) >= batch:
                    yield found
                    found = []
                if count >= limit:
                    if found:
                        yield found
                    return
            if is_dir:
                queue.append(entry.path)
    if found:
        yield found
