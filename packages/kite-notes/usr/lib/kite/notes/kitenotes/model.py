"""KiteOS Notes: notebooks on disk, and the three-way merge git uses.

The notes folder (chosen by the person, ~/Documents/Notes by default) holds
one folder per notebook, named by the notebook's id:

    <folder>/<notebook id>/notebook.json      title, paper, page order
    <folder>/<notebook id>/pages/<page id>.json one file per page
    <folder>/<notebook id>/assets/<sha256>.<ext> pictures and imported PDFs

Everything is plain UTF-8 JSON, written the same way every time (sorted
keys, one page item per line), so git shows a change as the lines of the
strokes that changed and merges pages edited on two computers item by item
(merge_page, merge_notebook; the git merge driver is kite-notes-merge).

Units on disk are whole numbers: lengths in hundredths of a millimetre
(UNIT), pressure 0 to 255. A page item is one of

    {"id", "type": "stroke", "tool": "pen" | "highlighter", "colour": "#rrggbb",
     "width": <unit>, "points": [x, y, p, x, y, p, ...], "t": <ms>}
    {"id", "type": "text", "x", "y", "w": <unit>, "text": str, "size": <pt x 10>,
     "bold": bool, "colour": "#rrggbb", "t": <ms>}
    {"id", "type": "image", "asset": "assets/<sha>.<ext>", "x", "y", "w", "h", "t": <ms>}

"t" is when the item last changed (milliseconds since 1970): when both
computers changed the same item, the newer change wins.
"""
import contextlib
import copy
import errno
import hashlib
import json
import os
import secrets
import tempfile
import time

FORMAT = 1
KIND = "kite-notes"
UNIT = 100                              # hundredths of a millimetre per millimetre
PRESSURE_MAX = 255

# Paper sizes (portrait, millimetres).
PAPER_SIZES = {
    "A4": (210, 297),
    "A5": (148, 210),
    "B5": (176, 250),
    "Letter": (215.9, 279.4),
    "Legal": (215.9, 355.6),
}
PAPER_NAMES = ("A4", "A5", "B5", "Letter", "Legal", "custom")
PATTERNS = ("blank", "lined", "grid", "dotted")
PAPER_COLOURS = {"white": "#ffffff", "cream": "#fbf6e9", "grey": "#eef0f2", "dark": "#202124"}
COVERS = ("#2f6fde", "#e8890c", "#2e9e5b", "#9b3fc4", "#d6336c", "#0f9aa8", "#6b7280")
CUSTOM_MIN_MM, CUSTOM_MAX_MM = 50, 1000


class DamagedPage(ValueError):
    """A page's file is there but cannot be read as a page. It is never
    written over (Notebook.damaged)."""


class Changed(OSError):
    """Somebody else (a pull) has written the file since it was read here: it
    is read again, and merged, before it is written."""

    def __init__(self, path):
        super().__init__(errno.EAGAIN, "It was changed by another program meanwhile", path)


class TwoPasswords(ValueError):
    """Both computers gave a notebook a password of their own, or one of them
    a new one that knows nothing of the one the other still writes with: each
    opens only what it wrote itself, so neither may be written over the other
    (Notebook.join puts it right). KEEP: whose password is the newer one."""

    def __init__(self, keep="theirs"):
        super().__init__("This notebook has two passwords")
        self.keep = keep


ANYTHING = object()                     # write_text(): whatever stands there now


def now_ms():
    return int(time.time() * 1000)


def new_id():
    return secrets.token_hex(6)


# ------------------------------------------------------------- writing --
def dumps_page(page):
    """A page as text: the page's own fields on the first lines, then one
    item per line, so a change in git is the lines of the items it touched."""
    head = {k: v for k, v in page.items() if k != "items"}
    lines = ["{"]
    for key in sorted(head):
        lines.append("  %s: %s," % (json.dumps(key), json.dumps(head[key], sort_keys=True, ensure_ascii=False)))
    items = page.get("items") or []
    if items:
        lines.append('  "items": [')
        for i, item in enumerate(items):
            text = json.dumps(item, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
            lines.append("    " + text + ("," if i < len(items) - 1 else ""))
        lines.append("  ]")
    else:
        lines.append('  "items": []')
    lines.append("}")
    return "\n".join(lines) + "\n"


def dumps_notebook(nb):
    return json.dumps(nb, sort_keys=True, indent=2, ensure_ascii=False) + "\n"


def mark(path):
    """Tells one state of a file from another without reading it (write_text()
    and git make a new file each time); None when there is none."""
    try:
        found = os.stat(path)
    except OSError:
        return None
    return found.st_ino, found.st_size, found.st_mtime_ns


def write_text(path, text, seen=ANYTHING):
    """Atomically: a reader (git, the other window) sees the old file or the
    new one, never half of it; nor does a power cut leave an empty one (the
    words are on the disk before the name is). SEEN is the mark() of what may
    be written over; anything else that stands there is Changed. (Waiting for
    the disk takes long enough for somebody's `git pull` to come in between;
    the merges of Notes itself wait their turn, see sync.Files.) Returns the
    new file's mark()."""
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".kite-notes-", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        if seen is not ANYTHING and mark(path) not in (seen, None):
            raise Changed(path)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return mark(path)


def write_bytes(path, data):
    """A picture or PDF, whole or not at all."""
    tmp = path + ".part"
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except OSError:                     # a full disk, which half a picture would keep full
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def on_the_disk(*paths):
    """Files, or the names in a folder, are on the disk itself before something
    follows that counts on them (a password's settings before what only they open)."""
    for path in paths:
        try:
            fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC)
        except OSError:
            continue
        try:
            os.fsync(fd)
        except OSError:
            pass                        # (a network folder that knows no such thing)
        finally:
            os.close(fd)


def set_aside(path):
    """Give a damaged file a name of its own beside it; returns that name."""
    stem = "%s.damaged-%s" % (path[:-len(".json")], time.strftime("%Y%m%d-%H%M%S"))
    aside, n = stem + ".json", 1
    while os.path.lexists(aside):
        n += 1
        aside = "%s-%d.json" % (stem, n)
    os.rename(path, aside)
    return os.path.basename(aside)


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ------------------------------------------------------------- paper --
def paper_size_mm(paper):
    """(width, height) in millimetres of a notebook's paper, turned for its
    orientation."""
    name = paper.get("size", "A4")
    if name == "custom":
        w, h = paper.get("w", 21000) / UNIT, paper.get("h", 29700) / UNIT
    else:
        w, h = PAPER_SIZES.get(name, PAPER_SIZES["A4"])
    if paper.get("orientation") == "landscape":
        return (max(w, h), min(w, h))
    return (min(w, h), max(w, h)) if name != "custom" else (w, h)


def page_size_mm(nb, page):
    """A page's size: an imported PDF page keeps its own; others follow the
    notebook's paper (the whole notebook has one size)."""
    bg = page.get("background") or {}
    if bg.get("w") and bg.get("h"):
        return (bg["w"] / UNIT, bg["h"] / UNIT)
    return paper_size_mm(nb.get("paper") or {})


def page_pattern(nb, page):
    """A page's pattern: its own when set, the notebook's otherwise."""
    return page.get("pattern") or (nb.get("paper") or {}).get("pattern", "lined")


def default_paper():
    return {"size": "A4", "orientation": "portrait", "pattern": "lined", "colour": PAPER_COLOURS["white"]}


def check_paper(paper):
    """A paper dict cleaned up: unknown values fall back, custom sizes are
    kept within CUSTOM_MIN_MM..CUSTOM_MAX_MM."""
    out = default_paper()
    if paper.get("size") in PAPER_NAMES:
        out["size"] = paper["size"]
    if paper.get("orientation") in ("portrait", "landscape"):
        out["orientation"] = paper["orientation"]
    if paper.get("pattern") in PATTERNS:
        out["pattern"] = paper["pattern"]
    colour = paper.get("colour")
    if isinstance(colour, str) and len(colour) == 7 and colour.startswith("#"):
        out["colour"] = colour
    if out["size"] == "custom":
        for key, default in (("w", 21000), ("h", 29700)):
            value = paper.get(key, default)
            try:
                value = int(value)
            except (TypeError, ValueError):
                value = default
            out[key] = min(max(value, CUSTOM_MIN_MM * UNIT), CUSTOM_MAX_MM * UNIT)
    return out


# ------------------------------------------------------------- notebooks --
class Notebook:
    """A notebook folder: its notebook.json (self.data) and its pages, read
    when first asked for (self.page). It remembers which state of each file
    it knows (own_mark, marks) and writes over no other (Changed)."""

    def __init__(self, path, data, seen=None):
        self.path = path
        self.data = data
        self.own_mark = seen        # mark() of notebook.json as it was read or written last
        self.forget_pages()
        self.codec = None           # crypt.ItemCodec while an encrypted notebook is unlocked
        self.moved = {}             # former name -> name of the files a password gave a new one

    def forget_pages(self):
        """Nothing is read yet, or not any more."""
        self.pages = {}             # id -> page dict (read ones)
        self.saved = {}             # id -> the page as it was read or written last: what a merge starts from
        self.marks = {}             # id -> mark() of its file at that moment
        self.damaged = {}           # id -> why its file cannot be read: shown empty, never written
        self.readable = set()       # ids of pages with something in clear, although there is a password (seal_rest)

    def know(self, page_id, seen):
        """The page in memory is the one in the file, whose mark() is SEEN."""
        page = self.pages[page_id]
        self.saved[page_id], self.marks[page_id] = dict(page, items=list(page["items"])), seen

    @property
    def own_path(self):
        return os.path.join(self.path, "notebook.json")

    # -- encryption (kitenotes.crypt) --
    @property
    def encrypted(self):
        return bool(self.data.get("encryption"))

    @property
    def locked(self):
        return self.encrypted and self.codec is None

    def unlock(self, password):
        """Open an encrypted notebook with its password (crypt.WrongPassword
        otherwise); returns the key, which the window keeps until Notes closes."""
        from . import crypt
        key = crypt.unlock(password, self.data["encryption"], self.id)
        self.use_key(key)
        return key

    def key_fits(self, key):
        from . import crypt
        return self.encrypted and crypt.fits(key, self.data["encryption"], self.id)

    def use_key(self, key, keep_pages=False):
        """Use KEY for this notebook (crypt.WrongPassword when it is not this
        notebook's key: a password changed on another computer). An old key
        sealed in "previous" (a password change not finished) opens what was
        not rewritten yet."""
        from . import crypt
        params = self.data.get("encryption") or {}
        if not crypt.fits(key, params, self.id):
            raise crypt.WrongPassword("That is not the key of this notebook")
        self.codec = crypt.ItemCodec(key, self.id, older=crypt.former_keys(key, self.id, params))
        self.moved = crypt.former_names(key, self.id, params, self._has)
        if not keep_pages:
            self.forget_pages()
        for page in list(self.pages.values()) + list(self.saved.values()):      # (read before the new key was known)
            if any("enc" in i for i in page["items"]):
                page["items"] = [self.codec.decrypt(i) or i for i in page["items"]]

    def lock(self):
        self.codec = None
        self.moved = {}
        self.forget_pages()

    def _sealed_text(self, text, extra):
        from . import crypt
        for key in [self.codec.key] + self.codec.older:
            try:
                return crypt.decrypt_bytes(key, self.id, text, extra)
            except ValueError:
                continue
        raise ValueError("cannot decrypt")

    def encrypt(self, password):
        """Put a password on this notebook. Crash-safe order: the pictures
        and PDFs (also those that no page shows any more) are sealed under new
        names first, then notebook.json gets the settings (from then on the
        password opens it, plain items included), then the pages, then what no
        list names (seal_rest), then the plain files go."""
        from . import crypt
        if self.encrypted:
            raise ValueError("already encrypted")
        pages = self._whole()
        title = self.title
        files = self._open_files()
        params, key = crypt.new_params(password, self.id)
        self.data["encryption"] = params
        self.use_key(key, keep_pages=True)
        renamed = self._store_files(files)
        self._rename_in(pages, renamed)
        self._keep_names({}, renamed)
        self.set_title(title)
        self._save_settings()
        self._write_pages(pages)
        self._seal_others()
        self._drop(renamed)
        self.readable = set()
        return key

    def _seal_others(self):
        """Files with something readable in them that are no page of the
        notebook: one whose adding was cut off, and damaged ones kept beside
        the whole ones (whole and sealed as X.json.enc; decrypt() opens them)."""
        from . import crypt
        for name in self._others():
            path = os.path.join(self.path, name)
            page = self._read_other(path)
            if page is None:            # no page: whole
                with contextlib.suppress(OSError):
                    with open(path, "rb") as f:
                        data = f.read()
                    write_bytes(path + ".enc", crypt.seal_file(self.codec.key, self.id, data)[0])
                    os.unlink(path)
            elif not all("enc" in i for i in page["items"]):
                page["items"] = [i if "enc" in i else self.codec.encrypt(i) for i in page["items"]]
                write_text(path, dumps_page(page))

    @staticmethod
    def _read_other(path):
        """One of _others() when it is a whole page, or None."""
        try:
            page = read_json(path)
            if ".damaged-" not in path and isinstance(page["items"], list):
                return clean_page(page, os.path.basename(path)[:-len(".json")])
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return None

    def _others(self):
        """The names of those files, sealed or not."""
        found = []
        for folder in ("", "pages"):
            try:
                names = os.listdir(os.path.join(self.path, folder))
            except OSError:
                continue
            for name in names:
                if ".damaged-" in name and name.endswith(".json") or \
                        folder and name.endswith(".json") and name[:-len(".json")] not in self.page_ids and not name.startswith("."):
                    found.append(os.path.join(folder, name))
        return found

    def look_for_readable(self):
        """Is anything readable in this notebook, which has a password? What
        another computer wrote before it had heard of the password comes in
        with a pull; Notes before 1.1.10 left more (seal_rest)."""
        if not self.encrypted or self.codec is None:
            return False
        return bool(self.readable or self._plain_files() or self._others_readable())

    def _others_readable(self):
        pages = [self._read_other(os.path.join(self.path, name)) for name in self._others()]
        return any(page is None or not all("enc" in i for i in page["items"]) for page in pages)

    def _plain_files(self):
        try:
            return [n for n in os.listdir(os.path.join(self.path, "assets")) if not n.endswith((".enc", ".part")) and n[0] != "."]
        except OSError:
            return []

    def seal_rest(self):
        """Seal what look_for_readable() finds: each page that has such items is
        written again, pictures and PDFs are sealed under new names."""
        renamed = self._store_files(self._open_files(plain_only=True))
        pages = {p: self.page(p) for p in self.page_ids if renamed or p in self.readable}
        pages = {p: page for p, page in pages.items() if p not in self.damaged}
        named = {p for p, page in pages.items() if self._names_one(page, renamed)}
        if renamed:
            self._rename_in(pages, renamed)
            self._keep_names(self.moved, renamed)
            self._save_settings()
        self._write_pages({p: page for p, page in pages.items() if p in self.readable or p in named})
        self._seal_others()
        self._drop(renamed)
        self.readable = {p for p in self.readable if p in self.damaged}

    def open_rest(self):
        """The password was taken off on another computer. A picture that was
        added here a moment before is sealed with it still, and nobody would
        have the key any more. The pages in memory that show one now have another name for it."""
        files = {name: data for name, data in self._open_files().items() if name.endswith(".enc")}
        self.codec, self.moved = None, {}
        renamed = self._store_files(files)
        pages = {p: page for p, page in self.pages.items() if self._names_one(page, renamed)}
        self._rename_in(pages, renamed)
        return set(pages)

    @staticmethod
    def _names_one(page, names):
        return (page.get("background") or {}).get("pdf") in names or any(i.get("asset") in names for i in page["items"])

    def join(self, theirs, key, keep="theirs"):
        """This notebook has two passwords: the one it is open with here, and
        the one of the settings THEIRS, whose KEY it is. From now on it opens
        with KEEP's, and that opens what was written with either."""
        from . import crypt
        if self.locked or not self.key_fits(self.codec.key):
            raise ValueError("This notebook is locked")
        ours, title, mine = self.data["encryption"], self.title, self.codec.key
        moved = crypt.former_names(key, self.id, theirs, self._has)
        moved.update({old: new for old, new in self.moved.items() if old not in moved or self._has(new)})
        both = [[(mine, ours.get("salt") or "")] + crypt.former_pairs(mine, self.id, ours),
                [(key, theirs.get("salt") or "")] + crypt.former_pairs(key, self.id, theirs)]
        first, second = both if keep == "ours" else both[::-1]
        former = first[1:] + [(k, salt) for k, salt in second if all(k != x for x, _s in first)]
        params = {k: v for k, v in (ours if keep == "ours" else theirs).items() if k not in crypt.FORMER + ("chains",)}
        params.update(crypt.seal_former(first[0][0], former, self.id))
        if moved:
            params["files"] = crypt.seal_names(first[0][0], self.id, moved)
        self.data["encryption"] = params
        self.use_key(first[0][0], keep_pages=True)
        self.set_title(title)
        self._save_settings()
        return first[0][0]

    def change_password(self, password):
        """A new password. notebook.json first gets the new settings and the
        old keys sealed under the new one, so a crash half-way leaves a
        notebook the new password opens completely. They stay there: another
        computer may have written pages with the old password meanwhile, which
        come in with a later pull and could never be opened without them."""
        from . import crypt
        if self.locked or not self.key_fits(self.codec.key):    # (its keys would not be among those kept)
            raise ValueError("This notebook is locked")
        pages = self._whole()
        title = self.title
        files = self._open_files()
        old, moved = self.data["encryption"], self.moved
        former = [(self.codec.key, old.get("salt") or "")] + crypt.former_pairs(self.codec.key, self.id, old)
        params, key = crypt.new_params(password, self.id)
        params.update(crypt.seal_former(key, former, self.id))
        self.data["encryption"] = params
        self.use_key(key, keep_pages=True)
        self.set_title(title)
        renamed = self._store_files(files)
        self._rename_in(pages, renamed)
        self._keep_names(moved, renamed)
        self._save_settings()
        self._write_pages(pages)
        self._seal_others()
        self._drop(renamed)
        self.readable = set()
        return key

    def decrypt(self):
        """Take the password off (the notebook must be unlocked). The pages
        are written plain first (an encrypted notebook opens plain items),
        then notebook.json loses the settings, then the sealed files go."""
        pages = self._whole()
        for page in pages.values():
            if any("enc" in i for i in page["items"]):
                raise ValueError("Something on page %d was written with a password that this notebook does not know "
                                 "any more. Without a password it could never be opened again."
                                 % (self.page_ids.index(page["id"]) + 1))
        title = self.title
        files = self._open_files()
        self._open_others()
        self.codec = None               # from here everything is written plain
        self._plain_on_purpose = True
        try:
            renamed = self._store_files(files)
            self._rename_in(pages, renamed)
            self._write_pages(pages)
            on_the_disk(os.path.join(self.path, "assets"), os.path.join(self.path, "pages"))
        finally:
            self._plain_on_purpose = False
        self.data.pop("encryption", None)
        self.data.pop("enc_title", None)
        self.set_title(title)
        self.save_notebook()
        self._drop(renamed)

    def _whole(self):
        """Every page, or DamagedPage: what rewrites the whole notebook must
        not leave one behind."""
        pages = {pid: self.page(pid) for pid in self.page_ids}
        for pid in self.page_ids:
            if pid in self.damaged:
                raise DamagedPage("Page %d of this notebook cannot be read, so it would be left out. Put its file "
                                  "back from a backup, or delete the page, and try again."
                                  % (self.page_ids.index(pid) + 1))
        return pages

    def _open_others(self):
        """What _seal_others() sealed."""
        for folder in ("", "pages"):
            try:
                names = os.listdir(os.path.join(self.path, folder))
            except OSError:
                continue
            for name in names:
                path = os.path.join(self.path, folder, name)
                try:
                    if name.endswith(".json.enc") and ".damaged-" in name:
                        with open(path, "rb") as f:
                            write_bytes(path[:-len(".enc")], self.codec.open_file(f.read()))
                        os.unlink(path)
                    elif folder and name.endswith(".json") and name[:-len(".json")] not in self.page_ids and ".damaged-" not in name:
                        page = clean_page(read_json(path), name[:-len(".json")])
                        page["items"] = [self.codec.decrypt(i) or i for i in page["items"]]
                        write_text(path, dumps_page(page))
                except (OSError, ValueError):
                    continue

    def _open_files(self, plain_only=False):
        """{name: bytes} of the pictures and PDFs, also of those that no page
        shows any more (their former names are kept, for a page of another
        computer may still show them)."""
        out, used = {}, set() if plain_only else self.used_assets()
        try:
            used |= {"assets/" + n for n in os.listdir(os.path.join(self.path, "assets")) if n[0] != "." and not n.endswith(".part")}
        except OSError:
            pass
        for name in used:
            if plain_only and name.endswith(".enc"):
                continue
            data = self.asset_bytes(name)
            if data is not None:
                out[name] = data
        return out

    def _store_files(self, files):
        """FILES stored the way the notebook stores them now; {old: new name}."""
        renamed = {}
        for name, data in files.items():
            ext = name.rsplit(".", 2)[-2] if name.endswith(".enc") else name.rsplit(".", 1)[-1]
            new = self.add_asset(data, ext)
            if new != name:
                renamed[name] = new
        return renamed

    def _keep_names(self, moved, renamed):
        """Remember, sealed, which file became which: a picture moved on a
        computer that did not know the new password yet still names the file
        by its former name (read_page puts it right)."""
        from . import crypt
        self.moved = {old: renamed.get(new, new) for old, new in moved.items()}
        self.moved.update(renamed)
        if self.moved:
            self.data["encryption"]["files"] = crypt.seal_names(self.codec.key, self.id, self.moved)
            self.data["encryption"].pop("more_files", None)
            for chain in (self.data["encryption"].get("chains") or {}).values():
                chain.pop("files", None)        # (they are all in this one now)
                chain.pop("more_files", None)

    def _rename_in(self, pages, renamed):
        for page in pages.values():
            bg = page.get("background") or {}
            if bg.get("pdf") in renamed:
                bg["pdf"] = renamed[bg["pdf"]]
            for item in page.get("items", []):
                if item.get("type") == "image" and item.get("asset") in renamed:
                    item["asset"] = renamed[item["asset"]]
        if self.data.get("pdf") in renamed:
            self.data["pdf"] = renamed[self.data["pdf"]]

    def _write_pages(self, pages):
        for pid, page in pages.items():
            self.pages[pid] = page
            if pid in self.page_ids:
                self.save_page(pid)

    def _save_settings(self):
        """notebook.json with a new password's settings: on the disk before any
        page that only they can open."""
        on_the_disk(os.path.join(self.path, "assets"))
        self.save_notebook()
        on_the_disk(self.path)

    def _drop(self, renamed):
        if renamed:
            on_the_disk(self.path, os.path.join(self.path, "pages"))
        for old in renamed:
            try:
                os.unlink(self.asset_path(old))
            except OSError:
                pass

    def _has(self, asset):
        return os.path.exists(self.asset_path(asset))

    def asset_bytes(self, asset):
        """A picture's or PDF's bytes (decrypted), or None."""
        try:
            with open(self.asset_path(asset), "rb") as f:
                data = f.read()
        except OSError:
            return None
        if asset.endswith(".enc"):
            if self.codec is None:
                return None
            try:
                return self.codec.open_file(data)
            except ValueError:
                return None
        return data

    # -- reading --
    @property
    def id(self):
        return self.data["id"]

    @property
    def title(self):
        if self.encrypted:
            if self.codec is None or not self.data.get("enc_title"):
                return "Locked notebook" if self.codec is None else "Untitled"
            try:
                return self._sealed_text(self.data["enc_title"], b"title").decode("utf-8")
            except (ValueError, UnicodeDecodeError):
                return "Untitled"
        return self.data.get("title") or "Untitled"

    def set_title(self, title):
        title = (title or "").strip() or "Untitled"
        if self.locked:                 # (it would stand there for everybody to read)
            raise ValueError("This notebook is locked")
        if self.encrypted:
            from . import crypt
            self.data["enc_title"] = crypt.encrypt_bytes(self.codec.key, self.id, title.encode("utf-8"), b"title")
            self.data["title"] = ""
        else:
            self.data["title"] = title

    @property
    def page_ids(self):
        return self.data.setdefault("pages", [])

    def page_path(self, page_id):
        return os.path.join(self.path, "pages", page_id + ".json")

    def page(self, page_id):
        """The page, read when first asked for. One whose file cannot be read
        is an empty page here and stands in self.damaged: save_page refuses it."""
        if page_id not in self.pages:
            seen = mark(self.page_path(page_id))
            try:
                self.pages[page_id] = self.read_page(page_id)
                self.damaged.pop(page_id, None)
            except (OSError, ValueError) as e:
                self.pages[page_id] = blank_page(page_id)
                self.damaged[page_id] = getattr(e, "strerror", None) or str(e)
            self.know(page_id, seen)
        return self.pages[page_id]

    def read_page(self, page_id):
        """A page as it is on disk now, decrypted when the notebook is
        unlocked; a blank one when it has no file. An item that does not open
        stays as it is stored, so writing the page back never loses it.
        DamagedPage when the file is no page (cut short, a merge's conflict
        marks), OSError when the disk does not give it."""
        try:
            page = read_json(self.page_path(page_id))
        except FileNotFoundError:
            return blank_page(page_id)
        except ValueError as e:
            raise DamagedPage("Its file is damaged") from e
        if not isinstance(page, dict) or not isinstance(page.get("items", []), list):
            raise DamagedPage("Its file is not a page")
        page = clean_page(page, page_id)
        if self.codec is not None:
            if self.encrypted and not all("enc" in i for i in page["items"]):
                self.readable.add(page_id)
            page["items"] = [self.codec.decrypt(i) or i for i in page["items"]]
            for item in page["items"]:
                self._name_now(item, "asset")
            if isinstance(page.get("background"), dict):
                self._name_now(page["background"], "pdf")
        return page

    def _name_now(self, where, key):
        """A file's name of before a password change, put right."""
        name = where.get(key)
        if isinstance(name, str) and name in self.moved and not os.path.exists(self.asset_path(name)):
            where[key] = self.moved[name]

    def set_aside(self, page_id):
        """Give the damaged file of a page that is whole in memory a name of
        its own beside it, so that the page can be written; returns that name."""
        aside = set_aside(self.page_path(page_id))
        self.damaged.pop(page_id, None)
        return aside

    def reload(self):
        """Read notebook.json again and forget the pages read so far (after a
        merge brought changes in). It is locked afterwards when its password
        was put on or changed on another computer meanwhile."""
        from . import crypt
        seen = mark(self.own_path)
        self.data = clean_notebook(read_json(self.own_path))
        self.own_mark = seen
        self.forget_pages()
        key, self.codec, self.moved = self.codec and self.codec.key, None, {}
        if self.encrypted and key:
            try:
                self.use_key(key)
            except crypt.WrongPassword:
                pass

    def asset_path(self, asset):
        """A notebook may come from anybody (git, a card): a name that leads out
        of its own folder is no file of it."""
        folder, _slash, name = str(asset).partition("/")
        if folder != "assets" or not name or "/" in name or name.startswith("."):
            return os.path.join(self.path, "assets", ".no-such-file")
        return os.path.join(self.path, asset)

    def size_mm(self, page_id):
        return page_size_mm(self.data, self.page(page_id))

    def pattern(self, page_id):
        return page_pattern(self.data, self.page(page_id))

    # -- writing --
    def save_notebook(self):
        """Changed when another program has written it since it was read here:
        what that says (new pages, a password) would be gone."""
        self.data["modified"] = now_ms()
        self.own_mark = write_text(self.own_path, dumps_notebook(self.data), self.own_mark)

    def save_page(self, page_id):
        if self.locked and not getattr(self, "_plain_on_purpose", False):   # never plain items into an encrypted one
            raise ValueError("This notebook is locked")
        page = self.page(page_id)
        if page_id in self.damaged:
            raise DamagedPage("This page cannot be read (%s), so nothing is written over it." % self.damaged[page_id])
        if self.codec is not None and self.encrypted:
            page = dict(page, items=[i if "enc" in i else self.codec.encrypt(i) for i in page.get("items", [])])
        self.know(page_id, write_text(self.page_path(page_id), dumps_page(page), self.marks.get(page_id)))
        self.readable.discard(page_id)

    def add_page(self, after=None, pattern=None, background=None, items=()):
        page_id = new_id()
        page = blank_page(page_id)
        if pattern:
            page["pattern"] = pattern
        if background:
            page["background"] = background
        page["items"] = list(items)
        self.pages[page_id] = page
        ids = self.page_ids
        ids.insert(ids.index(after) + 1 if after in ids else len(ids), page_id)
        try:
            self.save_page(page_id)
            self.save_notebook()
        except (OSError, ValueError):   # a full disk: as if it had not been asked for
            ids.remove(page_id)
            self._forget(page_id)
            raise
        return page_id

    def _forget(self, page_id):
        for known in (self.pages, self.saved, self.marks, self.damaged):
            known.pop(page_id, None)
        self.readable.discard(page_id)
        try:
            os.unlink(self.page_path(page_id))
        except OSError:
            pass

    def duplicate_page(self, page_id):
        src = self.page(page_id)
        if page_id in self.damaged:
            raise DamagedPage("This page cannot be read, so it cannot be copied.")
        stamp = now_ms()
        return self.add_page(after=page_id, pattern=src.get("pattern"), background=copy.deepcopy(src.get("background")),
                             items=[dict(copy.deepcopy(item), id=new_id(), t=item.get("t") if "enc" in item else stamp)
                                    for item in src.get("items", [])])      # (its time is part of what is sealed)

    def delete_page(self, page_id):
        self._with_pages([p for p in self.page_ids if p != page_id])
        self._forget(page_id)

    def move_page(self, page_id, index):
        if page_id not in self.page_ids:
            return
        ids = [p for p in self.page_ids if p != page_id]
        ids.insert(max(0, min(index, len(ids))), page_id)
        self._with_pages(ids)

    def _with_pages(self, ids):
        """The list of pages is IDS; as it was when that cannot be written."""
        was, self.data["pages"] = self.page_ids, ids
        try:
            self.save_notebook()
        except OSError:
            self.data["pages"] = was
            raise

    def add_asset(self, data, ext):
        """Store a picture or PDF once, named by its contents (the same file
        added twice, or on two computers, is one file)."""
        ext = ext.lower().lstrip(".")
        if self.codec is not None and self.encrypted:   # encrypted: keyed name, sealed contents
            from . import crypt
            data, stem = crypt.seal_file(self.codec.key, self.id, data)
            name = "assets/%s.%s.enc" % (stem, ext)
        else:
            name = "assets/%s.%s" % (hashlib.sha256(data).hexdigest()[:32], ext)
        path = self.asset_path(name)
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            write_bytes(path, data)
        return name

    def sweep(self, older=86400):
        """Files that a save cut off by the battery left behind go (write_text,
        add_asset): nobody sees them, and what is in them may be readable in a
        notebook that has a password by now."""
        for folder in (self.path, os.path.join(self.path, "pages"), os.path.join(self.path, "assets")):
            try:
                names = os.listdir(folder)
            except OSError:
                continue
            for name in names:
                path = os.path.join(folder, name)
                if name.startswith(".kite-notes-") or folder.endswith("assets") and name.endswith(".part"):
                    try:
                        if time.time() - os.lstat(path).st_mtime > older:
                            os.unlink(path)
                    except OSError:
                        pass

    def used_assets(self):
        used = set()
        if self.data.get("pdf"):
            used.add(self.data["pdf"])
        for page_id in self.page_ids:
            page = self.page(page_id)
            bg = page.get("background") or {}
            if bg.get("pdf"):
                used.add(bg["pdf"])
            for item in page.get("items", []):
                if item.get("type") == "image" and item.get("asset"):
                    used.add(item["asset"])
        return used

    def text_of(self, page_id):
        return "\n".join(item.get("text", "") for item in self.page(page_id).get("items", [])
                         if item.get("type") == "text")


def blank_page(page_id):
    return {"format": FORMAT, "id": page_id, "items": []}


def clean_page(page, page_id=None):
    if not isinstance(page, dict):
        page = {}
    page.setdefault("format", FORMAT)
    if page_id:
        page["id"] = page_id
    items = page.get("items")
    page["items"] = [i for i in items if isinstance(i, dict) and i.get("id")] if isinstance(items, list) else []
    return page


def clean_notebook(nb):
    if not isinstance(nb, dict):
        raise ValueError("not a notebook")
    nb.setdefault("kind", KIND)
    nb.setdefault("format", FORMAT)
    nb["paper"] = check_paper(nb.get("paper") or {})
    pages = nb.get("pages")
    # (a page's name is a file's: nothing that leads out of the notebook's folder)
    nb["pages"] = [p for p in pages if isinstance(p, str) and p and "/" not in p and not p.startswith(".")] \
        if isinstance(pages, list) else []
    return nb


def create(folder, title, paper=None, cover=None, password=None):
    """A new notebook folder with one blank page (encrypted with PASSWORD
    when one is given)."""
    nb_id = new_id()
    path = os.path.join(folder, nb_id)
    stamp = now_ms()
    data = {"kind": KIND, "format": FORMAT, "id": nb_id, "title": title.strip() or "Untitled",
            "created": stamp, "modified": stamp, "paper": check_paper(paper or {}),
            "cover": cover or COVERS[int(nb_id, 16) % len(COVERS)], "pages": []}
    os.makedirs(os.path.join(path, "pages"), exist_ok=True)
    nb = Notebook(path, data)
    if password:
        from . import crypt
        params, key = crypt.new_params(password, nb_id)
        nb.data["encryption"] = params
        nb.use_key(key)
        nb.set_title(title)
    nb.add_page()
    return nb


def open_notebook(path):
    seen = mark(os.path.join(path, "notebook.json"))
    return Notebook(path, clean_notebook(read_json(os.path.join(path, "notebook.json"))), seen)


def list_notebooks(folder):
    """Every notebook in the notes folder (a folder holding a notebook.json
    of ours); anything else in the folder is left alone."""
    found = []
    try:
        names = os.listdir(folder)
    except OSError:
        return found
    for name in names:
        path = os.path.join(folder, name)
        meta = os.path.join(path, "notebook.json")
        if name.startswith(".") or not os.path.isfile(meta):
            continue
        try:
            seen = mark(meta)
            data = read_json(meta)
            if data.get("kind") != KIND:
                continue
            found.append(Notebook(path, clean_notebook(data), seen))
        except (OSError, ValueError, AttributeError):
            continue
    found.sort(key=lambda nb: -(nb.data.get("modified") or 0))
    return found


# ------------------------------------------------------------- merging --
def _key(item):
    return json.dumps(item, sort_keys=True)


def _resealed(a, b):
    """The same version of an item under another password, or with one and
    without: every change gives an item a new "t"."""
    return ("enc" in a or "enc" in b) and a.get("t") is not None and a.get("t") == b.get("t") and \
        a.get("type") == b.get("type")


def _after(order, prev, ours_new):
    """Where something new from the other computer goes: after the entry it
    follows there, and after anything new on this computer that follows that
    entry here (two people adding at the same place: ours first, then
    theirs, never interleaved)."""
    pos = order.index(prev) + 1 if prev in order else 0 if prev is None else len(order)
    if prev is None:
        pos = 0
    while pos < len(order) and order[pos] in ours_new:
        pos += 1
    return pos


def _another(item):
    """The name of the copy of a text that lost: the same on every computer that merges the same two."""
    return hashlib.sha256(_key(item).encode("utf-8")).hexdigest()[:12]


def _merge_items(base, ours, theirs, sealed="ours"):
    """Three-way merge of page items by id. An item changed on one side only
    takes that change; changed on both, the newer ("t") wins, and for text
    the older text is kept beside it as a copy (nothing typed is lost). An
    item deleted on one side is deleted unless the other side changed it.
    SEALED: whose password the notebook has ("ours", "theirs" or None), for an
    item that is the same but for that.
    Order: ours, with items new in theirs after the item they follow there."""
    b = {i["id"]: i for i in base}
    o = {i["id"]: i for i in ours}
    t = {i["id"]: i for i in theirs}
    result = {}
    extra = []                                  # copies of text both sides changed
    for item_id in set(o) | set(t):
        bi, oi, ti = b.get(item_id), o.get(item_id), t.get(item_id)
        if oi is not None and ti is not None:
            if _key(oi) == _key(ti) or bi is not None and _key(ti) == _key(bi):
                result[item_id] = oi
            elif bi is not None and _key(oi) == _key(bi):
                result[item_id] = ti
            elif _resealed(oi, ti):             # the same, sealed by both or by one of them
                if "enc" in oi and "enc" in ti:
                    result[item_id] = ti if sealed == "theirs" else oi
                else:
                    result[item_id] = oi if ("enc" in oi) == (sealed is not None) else ti
            elif bi is not None and _resealed(ti, bi) and not _resealed(oi, bi) and ("enc" not in oi or "enc" in ti):
                result[item_id] = oi            # theirs only has another password
            elif bi is not None and _resealed(oi, bi) and not _resealed(ti, bi) and ("enc" not in ti or "enc" in oi):
                result[item_id] = ti
            else:                               # both changed (or both added the same id)
                newer, older = (oi, ti) if oi.get("t", 0) >= ti.get("t", 0) else (ti, oi)
                result[item_id] = newer
                if newer.get("type") == "text" and (older.get("text") != newer.get("text") or
                                                    older.get("enc") != newer.get("enc")):
                    copy_item = dict(older, id=_another(older))
                    if "enc" not in older:      # an encrypted one cannot be moved without its password
                        copy_item["y"] = older.get("y", 0) + max(600, older.get("size", 120) * 6)
                    extra.append((item_id, copy_item))
        elif oi is not None:                     # not in theirs
            if bi is None or _key(oi) != _key(bi) and not _resealed(oi, bi):
                result[item_id] = oi             # new in ours, or deleted there but changed here
        elif ti is not None:                     # not in ours
            if bi is None or _key(ti) != _key(bi) and not _resealed(ti, bi):
                result[item_id] = ti
    order = [i["id"] for i in ours if i["id"] in result]
    ours_new = set(o) - set(b)
    placed = set(order)
    prev = None
    for item in theirs:
        item_id = item["id"]
        if item_id in result and item_id not in placed:
            order.insert(_after(order, prev, ours_new), item_id)
            placed.add(item_id)
        if item_id in placed:
            prev = item_id
    merged = [result[i] for i in order]
    for after, copy_item in extra:
        if copy_item["id"] in result:
            continue
        merged.insert(order.index(after) + 1 if after in order else len(merged), copy_item)
        order.insert(order.index(after) + 1 if after in order else len(order), copy_item["id"])
    return merged


def _merge_value(base, ours, theirs, newer_is_ours=True):
    if ours == theirs or theirs == base:
        return ours
    if ours == base:
        return theirs
    return ours if newer_is_ours else theirs


def _merge_list(base, ours, theirs):
    """Page order: removals on either side are kept, additions from theirs go
    after the page they follow there; ours' order wins otherwise."""
    base, ours, theirs = list(base or []), list(ours or []), list(theirs or [])
    removed = (set(base) - set(ours)) | (set(base) - set(theirs))
    order = [p for p in ours if p not in removed]
    ours_new = set(ours) - set(base)
    prev = None
    for p in theirs:
        if p in removed:
            continue
        if p not in order:
            order.insert(_after(order, prev, ours_new), p)
        prev = p
    seen = set()
    return [p for p in order if not (p in seen or seen.add(p))]


def merge_pages(pages, order, kept):
    """PAGES with KEPT put back where they are in ORDER."""
    pages = list(pages)
    for page in kept:
        before = [p for p in order[:order.index(page)] if p in pages]
        pages.insert(pages.index(before[-1]) + 1 if before else 0, page)
    return pages


def merge_page(base, ours, theirs, sealed="ours"):
    base, ours, theirs = (clean_page(copy.deepcopy(x)) for x in (base or {}, ours, theirs))
    out = {}
    for key in set(ours) | set(theirs):
        if key == "items":
            continue
        value = _merge_value(base.get(key), ours.get(key), theirs.get(key))
        if value is not None:
            out[key] = value
    out["items"] = _merge_items(base.get("items", []), ours.get("items", []), theirs.get("items", []), sealed)
    return out


def whose_password(base, ours, theirs, wrote=(True, True)):
    """("ours" or "theirs", the settings "encryption"): what the merged
    notebook opens with. Everything written on either side must open with it:
    without a password only what is plain does, with one that and what it (or
    a former one it knows) sealed. So a password taken off here stays on when
    the other computer wrote something meanwhile, which it sealed. WROTE: did
    this computer, and the other one, write anything in the notebook since
    BASE? TwoPasswords when neither opens all of it."""
    from . import crypt
    b, o, t = (x.get("encryption") if isinstance(x.get("encryption"), dict) else None for x in (base, ours, theirs))
    if o == t:
        return "ours", o
    if o is None or t is None:
        having, same, busy = ("theirs", t == b, wrote[1]) if o is None else ("ours", o == b, wrote[0])
        if same and not busy:
            return "ours" if o is None else "theirs", None
        return having, t if o is None else o
    if o.get("salt") == t.get("salt"):
        return "ours", crypt.united(o, t)
    if crypt.covers(o, t, b) or t == b and not wrote[1]:
        return "ours", crypt.united(o, t) if crypt.covers(o, t, b) else o
    if crypt.covers(t, o, b) or o == b and not wrote[0]:
        return "theirs", crypt.united(t, o) if crypt.covers(t, o, b) else t
    raise TwoPasswords("ours" if t == b else "theirs")


def merge_notebook(base, ours, theirs, wrote=(True, True)):
    base = base or {}
    newer_is_ours = (ours.get("modified") or 0) >= (theirs.get("modified") or 0)
    out = {}
    side, settings = whose_password(base, ours, theirs, wrote)
    keys = set(ours) | set(theirs)
    if ours.get("encryption") != theirs.get("encryption"):
        sealed = ours if side == "ours" else theirs
        out = {k: sealed[k] for k in ("enc_title", "title") if k in sealed}
        if settings:
            out["encryption"] = settings
            same = (ours.get("encryption") or {}).get("salt") == (theirs.get("encryption") or {}).get("salt")
            if same:                    # one password: a title changed on either side opens
                out["enc_title"] = _merge_value(base.get("enc_title"), ours.get("enc_title"), theirs.get("enc_title"), newer_is_ours)
        keys -= {"encryption", "enc_title", "title"}
    for key in keys:
        if key == "pages":
            continue
        if key == "paper":
            bp, op, tp = base.get("paper") or {}, ours.get("paper") or {}, theirs.get("paper") or {}
            out["paper"] = {k: _merge_value(bp.get(k), op.get(k), tp.get(k), newer_is_ours)
                            for k in set(op) | set(tp)}
            out["paper"] = {k: v for k, v in out["paper"].items() if v is not None}
            continue
        if key == "modified":
            out[key] = max(ours.get(key) or 0, theirs.get(key) or 0)
            continue
        value = _merge_value(base.get(key), ours.get(key), theirs.get(key), newer_is_ours)
        if value is not None:
            out[key] = value
    out["pages"] = _merge_list(base.get("pages"), ours.get("pages"), theirs.get("pages"))
    return out


def merge_texts(base_text, ours_text, theirs_text):
    """Merge three versions of one of our files (page or notebook.json); the
    result as text. Raises ValueError for a file that is not ours."""
    ours = json.loads(ours_text)
    theirs = json.loads(theirs_text)
    if not isinstance(ours, dict) or not isinstance(theirs, dict):
        raise ValueError("not a KiteOS Notes file")
    try:
        base = json.loads(base_text) if base_text and base_text.strip() else {}
    except ValueError:
        base = {}
    if ours.get("kind") == KIND or theirs.get("kind") == KIND:
        return dumps_notebook(merge_notebook(base, ours, theirs))
    if "items" in ours or "items" in theirs:
        return dumps_page(merge_page(base, ours, theirs))
    raise ValueError("not a KiteOS Notes file")
