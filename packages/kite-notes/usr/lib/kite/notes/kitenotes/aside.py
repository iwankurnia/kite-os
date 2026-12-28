"""KiteOS Notes: merging beside the work tree.

`git merge` works in the person's files: it takes away and writes anew what it
merges, and puts what is not committed aside for a moment. Whoever is ended in
between leaves half of it there, and git also takes a deleted page and a new
one that look alike for one that was renamed. So Notes never runs it. A merge
is made from git's three trees (what both had, ours, theirs), file by file by
its name: pages and lists of pages by kitenotes.model, the person's own files
by `git merge-tree`, which touches none of them. Its commit is whole in git
before anything on the disk changes. Then its files are written beside
(.git/kite-notes-new), wait for the disk, and get their names one after the
other, as a save of Notes gives them (place()), under git's own lock and, for
those moments, sync.Files. Nothing is begun when a file has something that is
in no commit, or when a notebook has two passwords.

A note of it ("put COMMIT ONTO" in .git/kite-notes-work) lets the next start
go on where it was cut off (finish()): forwards when everything there is as
the merge left it, back when somebody has written in between. No file is ever
there in part, and MERGE_HEAD is always the person's own.
"""
import json
import os
import shutil
import stat
import time

from . import model

NOTEBOOK = "notebook.json"
SEAL = 28               # crypt.seal_file makes a file so much longer
KEPT = "refs/worktree/kite-notes/merge"         # the merge while its files get their names: `git gc` must not take it away


class CannotMerge(Exception):
    """In words for the person. PASSWORDS: a notebook has two of them, see Git._two_passwords."""

    def __init__(self, words, passwords=None):
        super().__init__(words)
        self.passwords = passwords


def place_of(path):
    """(the notebook's folder, the name in it) of a path shaped like one of ours, or (None, None)."""
    folder, name = os.path.split(path)
    if name == NOTEBOOK:
        return (None, None) if _not_yet(folder) else (folder, name)
    above, kind = os.path.split(folder)
    if _not_yet(above):
        return None, None
    if kind == "assets" or kind == "pages" and name.endswith((".json", ".json.enc")):
        return above, kind + "/" + name
    return None, None


def _not_yet(folder):
    """A notebook that is just put together, and has no name yet (NotesWindow._whole_again)?"""
    return os.path.basename(folder).startswith(".kite-notes-")


def _temporary(path):
    """What model.write_text and add_asset write before it has its name, and a notebook that has none yet."""
    return path.endswith(".part") or any(part.startswith(".kite-notes-") for part in path.split("/"))


def _page_id(name):
    """The page whose file NAME (in the notebook) is, or None: a picture, a damaged page kept aside."""
    return name[len("pages/"):-len(".json")] if name.startswith("pages/") and name.endswith(".json") and ".damaged-" not in name else None


def _mark(path):
    """As model.mark(), but of a link itself; None for a folder."""
    try:
        found = os.lstat(path)
    except OSError:
        return None
    return None if stat.S_ISDIR(found.st_mode) else (found.st_ino, found.st_size, found.st_mtime_ns)


def _inside(path, folder):
    return folder in (path, ".") or path.startswith(folder.rstrip("/") + "/")


def _names(files, most=3):
    files = sorted(files)
    return ", ".join(files[:most]) + (" and %d more" % (len(files) - most) if len(files) > most else "")


class Plan:
    """A merge that is whole in git: COMMIT is to stand where ONTO is ("" for a branch without a commit).
    FILES: {path: (what is there, what is to be)}, each (mode, blob) or None."""

    def __init__(self, commit, onto, files):
        self.commit, self.onto, self.files = commit, onto, files
        self.clean = {}                 # path -> mark() of the file when it was seen to be as ONTO has it
        self.notes = set()              # the paths that are files of notebooks
        self.absent = set()             # the person's, in no folder that he has checked out ("sparse checkout"): only in the index


class Aside:
    def __init__(self, git):
        self.git = git
        self.new = os.path.join(git.gitdir, "kite-notes-new")           # the files, before they get their names
        self.index = os.path.join(git.gitdir, "kite-notes-index")       # git's index of the merge, before it is git's
        self.kept = False                                               # is there a KEPT?
        self._nothing = None

    @property
    def nothing(self):
        """git's name for no object: 40 zeros, or 64 in a repository with SHA-256."""
        if self._nothing is None:
            self._nothing = "0" * (64 if self.git._out(["rev-parse", "--show-object-format"]) == "sha256" else 40)
        return self._nothing

    # -- git's objects --
    def _do(self, args, what="merge", **more):
        rc, out, err = self.git._git(args, **more)
        if rc != 0:
            raise CannotMerge(self.git.explained(what, err))
        return out

    def tree(self, rev):
        """{path: (mode, blob)} of a commit or tree ("" for none)."""
        out = {}
        for entry in self._do(["ls-tree", "-r", "-z", "--full-tree", rev]).split("\0") if rev else ():
            if entry:
                info, path = entry.split("\t", 1)
                mode, _type, blob = info.split()
                out[path] = (mode, blob)
        return out

    def blobs(self, entries):
        """{blob: its bytes}"""
        names = list(dict.fromkeys(e[1] for e in entries if e))
        if not names:
            return {}
        out, raw, at = {}, self._do(["cat-file", "--batch"], raw=True, data=("\n".join(names) + "\n").encode("ascii"),
                                    timeout=self.git.LONG), 0
        for name in names:
            end = raw.index(b"\n", at)
            size = int(raw[at:end].split()[2])
            out[name] = raw[end + 1:end + 1 + size]
            at = end + 1 + size + 1
        return out

    def _lengths(self, entries):
        """{blob: how long it is}, without reading it: a notebook can have hundreds of megabytes of pictures."""
        names = list(dict.fromkeys(e[1] for e in entries if e))
        said = self._do(["cat-file", "--batch-check=%(objectname) %(objectsize)"], data=("\n".join(names) + "\n").encode("ascii"),
                        timeout=self.git.LONG) if names else ""
        return {name: int(size) for name, size in (line.split() for line in said.splitlines())}

    def _store(self, texts):
        """{key: text} in git; {key: blob}"""
        if not texts:
            return {}
        self._clear()
        os.makedirs(self.new)
        paths = []
        for n, text in enumerate(texts.values()):
            paths.append(os.path.join(self.new, str(n)))
            with open(paths[-1], "w", encoding="utf-8") as f:
                f.write(text)
        out = self._do(["hash-object", "-w", "--no-filters", "--stdin-paths"], data=os.fsencode("\n".join(paths) + "\n"),
                       timeout=self.git.LONG).split()
        return dict(zip(texts, out))

    def _write_tree(self, files):
        """The tree of {path: (mode, blob)}."""
        self._drop_index()
        self._do(["read-tree", "--empty"], index=self.index)
        words = "".join("%s %s\t%s\0" % (mode, blob, path) for path, (mode, blob) in files.items())
        self._do(["update-index", "-z", "--index-info"], index=self.index, data=os.fsencode(words))
        return self._do(["write-tree"], index=self.index).strip()

    # -- a commit --
    def commit(self, rel, message):
        """The files and folders REL as they are now, in a commit of their own:
        True, or False when nothing of them is new. What the person has staged
        stays that and is not in it. (`git commit -- FILES` reads the files a
        second time: a page deleted in between was still in the list of pages.)
        None: the branch has moved meanwhile."""
        git, lock = self.git, self._lock("commit")
        try:
            head = git.head()
            self._copy_index()
            staged = self._staged(head)
            if staged:                              # the person's, or ours that nobody committed: not in this
                self._reset(head, staged)
            self._add(rel)
            if self._torn(rel):                     # a page was added or deleted just as git looked
                with git.files:
                    self._add(rel)
            names = self._staged(head)
            ours = [n for n in staged if place_of(n)[0] is not None and any(_inside(n, p) for p in rel)]
            if not names:
                if ours:                            # git's index alone was behind, or ahead
                    self._copy_index()
                    self._reset(head, ours)
                    self._index_in_place(lock)
                    lock = None
                return False
            tree = self._do(["write-tree"], "commit", index=self.index).strip()
            made = self._do(["commit-tree", tree] + (["-p", head] if head else []) + ["-m", message], "commit",
                            config=git._identity_config()).strip()
            rc, _out, err = git._git(["update-ref", "-m", "commit: " + message, "HEAD", made, head or self.nothing])
            if rc != 0:
                if git.head() != head:
                    return None
                raise CannotMerge(git.explained("commit", err))
            if staged:                              # git's index has those, and our files as they are committed
                entries = self.tree(made)
                self._copy_index()
                self._reset(made, ours)
                self._index_info({n: entries.get(n) for n in names})
            self._index_in_place(lock, refresh=False)
            lock = None
            return True
        finally:
            if lock:
                os.unlink(lock)
            self._drop_index()

    def _staged(self, rev):
        """The files that are otherwise in self.index than in the commit REV."""
        out = self._do(["diff-index", "--cached", "--name-only", "-z", "--no-renames", "--ignore-submodules", rev] if rev else
                       ["ls-files", "-z"], "commit", index=self.index)
        return [n for n in out.split("\0") if n]

    def _reset(self, rev, names):
        entries = self.tree(rev) if names else {}
        self._index_info({n: entries.get(n) for n in names})

    def _index_info(self, entries):
        words = "".join("%s %s\t%s\0" % ((e[0], e[1], n) if e else ("0", self.nothing, n)) for n, e in entries.items())
        if words:
            self._do(["update-index", "-z", "--index-info"], "commit", index=self.index, data=os.fsencode(words))

    def _add(self, rel):
        """What is new, changed or deleted in REL goes into self.index, but for
        temporary files. (Not by `git add -A -- REL ':(exclude)...'`: git 2.47
        leaves out files that it does not know yet, without a word, when a path is
        named beside one to be excluded and is some folders deep, or long. Notes
        in a folder of the repository said "Pushed", and were not.)"""
        self._add_listed(["-m", "-d", "-o"], rel)
        # A picture has its name before the page that shows it is written. One that was added after git had listed the files, and before
        # it read the page, is on that page: so those are looked for once more, after the pages.
        self._add_listed(["-o"], rel, lambda name: (place_of(name)[1] or "").startswith("assets/"))

    def _add_listed(self, which, rel, wanted=lambda _name: True):
        err = ""
        for _again in range(3):
            names = self._do(["--literal-pathspecs", "ls-files", "-z"] + which + ["--exclude-standard", "--"] + rel, "commit",
                             index=self.index, timeout=self.git.LONG).split("\0")
            names = [n for n in dict.fromkeys(names) if n and n[-1] != "/" and not _temporary(n) and wanted(n)]    # ("/": a repository in this one)
            if not names:
                return
            rc, _out, err = self.git._git(["update-index", "--add", "--remove", "--replace", "-z", "--stdin"], index=self.index,
                                          data=os.fsencode("\0".join(names) + "\0"), timeout=self.git.LONG)
            if rc == 0:
                return
            err = err or "failed"
            away = [n for n in names if self._no_file(n)]
            if away:                            # (git looks for the old one there, and gives up)
                self._do(["update-index", "--force-remove", "-z", "--stdin"], "commit", index=self.index,
                         data=os.fsencode("\0".join(away) + "\0"))
                continue
            if "No such file" not in err and "does not exist" not in err:
                break                               # (a page can be deleted just as git looks at it)
        raise CannotMerge(self.git.explained("commit", err))

    def _no_file(self, name):
        """A folder has its name now, or a link one of the folders it was in."""
        if os.path.isdir(self._path(name)) and not os.path.islink(self._path(name)):
            return not os.path.lexists(self._path(name + "/.git"))      # (a repository in this one: git knows what that is)
        parts = name.split("/")
        return any(os.path.islink(self._path("/".join(parts[:n]))) for n in range(1, len(parts)))

    def _torn(self, rel):
        """Does a list of pages in self.index name one that is not there, or are there files of a notebook without its list?
        (It was just being deleted: the rest of them stayed in git for good.)"""
        files = {}
        for entry in self._do(["ls-files", "-s", "-z", "--"] + rel, "commit", index=self.index).split("\0"):
            if entry:
                info, path = entry.split("\t", 1)
                files[path] = info.split()[:2]
        lists = {os.path.dirname(p): e for p, e in files.items() if os.path.basename(p) == NOTEBOOK}
        if {place_of(p)[0] for p in files} - {None} - lists.keys():
            return True
        data = self.blobs(lists.values())
        for folder, (_mode, blob) in lists.items():
            pages = (_json(data[blob]) or {}).get("pages")
            if isinstance(pages, list) and any(os.path.join(folder, "pages", "%s.json" % p) not in files for p in pages):
                return True
        return False

    # -- the merge --
    def prepare(self, onto, theirs):
        """The merge of the commit THEIRS into ONTO as a Plan. Nothing on the disk is touched."""
        git = self.git
        ours = self.tree(onto)
        if not onto or self.has(theirs, onto):
            commit, files = theirs, self.tree(theirs)
        else:
            files = self._merged(self._base(onto, theirs), ours, self.tree(theirs), revs=(onto, theirs))
            commit = self._do(["commit-tree", self._write_tree(files), "-p", onto, "-p", theirs, "-m", "Notes: from two computers"],
                              config=git._identity_config()).strip()
        plan = Plan(commit, onto, {p: (ours.get(p), files.get(p)) for p in ours.keys() | files.keys() if ours.get(p) != files.get(p)})
        books = self._books(plan.files, ours, files)
        plan.notes = {p for p in plan.files if place_of(p)[0] in books}
        self._write_beside(plan)
        return plan

    def has(self, rev, commit):
        """Is COMMIT in the history of REV?"""
        rc, _out, err = self.git._git(["merge-base", "--is-ancestor", commit, rev])
        if rc not in (0, 1):                    # (git could not say: that is no "no")
            raise CannotMerge(self.git.explained("merge", err))
        return rc == 0

    def _base(self, one, other, depth=0):
        """What both had. Two computers can each have merged the other's work: then there are several, which are merged first."""
        rc, out, err = self.git._git(["merge-base", "--all", one, other])
        if rc not in (0, 1):                    # (without what both had, everything deleted would come back)
            raise CannotMerge(self.git.explained("merge", err))
        commits = out.split() if rc == 0 else []
        if not commits:
            return {}
        base = self.tree(commits[0])
        for more in commits[1:] if depth < 3 else ():
            base = self._merged(self._base(commits[0], more, depth + 1), base, self.tree(more), lax=True)
        return base

    def _books(self, paths, *trees):
        """The folders of KiteOS Notes notebooks among those of PATHS."""
        folders = {place_of(p)[0] for p in paths} - {None}
        lists = {f: [t[os.path.join(f, NOTEBOOK)] for t in trees if os.path.join(f, NOTEBOOK) in t] for f in folders}
        data = self.blobs([e for entries in lists.values() for e in entries])
        return {f for f, entries in lists.items() if any((_json(data[e[1]]) or {}).get("kind") == model.KIND for e in entries)}

    def _merged(self, base, ours, theirs, lax=False, revs=None):
        """{path: (mode, blob)} of the merge. LAX: it is only a base for another one, so what is in conflict is left out.
        REVS: the commits OURS and THEIRS."""
        differ = [p for p in ours.keys() | theirs.keys() if ours.get(p) != theirs.get(p)]
        books = self._books(differ, ours, theirs, base)
        out = dict(ours)
        sides = {f: ({}, {}, {}) for f in books}
        for n, tree in enumerate((base, ours, theirs)):
            for path, entry in tree.items():
                folder, name = place_of(path)
                if folder in books:
                    sides[folder][n][name] = entry
        data = self.blobs([side.get(name) for three in sides.values() for name in set().union(*three)
                           if _page_id(name) or name == NOTEBOOK
                           if len({s.get(name) for s in three}) == 3 or name == NOTEBOOK for side in three])
        texts = {}
        for folder, three in sorted(sides.items()):
            for name, entry in self._book(folder, *three, data, lax, revs).items():
                path = os.path.join(folder, name)
                out.pop(path, None)
                if isinstance(entry, str):
                    texts[path] = entry
                elif entry:
                    out[path] = entry
        for path, blob in self._store(texts).items():
            out[path] = ((ours.get(path) or theirs.get(path) or ("100644",))[0], blob)
        self._persons([p for p in differ if place_of(p)[0] not in books], books, base, ours, theirs, out, lax)
        return out

    def _persons(self, differ, books, base, ours, theirs, out, lax):
        """The files that are not of Notes: git merges them, renames and all, among themselves."""
        both = [p for p in differ if base.get(p) not in (ours.get(p), theirs.get(p))]
        if not both:
            merged = {p: theirs.get(p) if ours.get(p) == base.get(p) else ours.get(p) for p in differ}
        else:
            trees = [self._write_tree({p: e for p, e in tree.items() if place_of(p)[0] not in books}) for tree in (base, ours, theirs)]
            rc, said, err = self.git._git(["merge-tree", "--write-tree", "-z", "--name-only", "--no-messages", "--merge-base=" + trees[0],
                                           trees[1], trees[2]], timeout=self.git.LONG)
            if rc not in (0, 1):
                raise CannotMerge(self.git.explained("merge", err))
            tree, *conflicts = said.split("\0")
            conflicts = [c for c in conflicts if c]
            if conflicts and not lax:
                raise CannotMerge("Couldn't merge: %s %s changed on both computers" % (_names(conflicts), "was" if len(conflicts) == 1 else "were"))
            there = self.tree(tree)
            merged = {p: there.get(p) for p in {q for q in ours if place_of(q)[0] not in books} | there.keys()}
            merged.update(dict.fromkeys(conflicts))
        for path, entry in merged.items():
            out.pop(path, None)
            if entry:
                out[path] = entry

    def _book(self, folder, base, ours, theirs, data, lax, revs):
        """One notebook, each side as {name in it: (mode, blob)}: {name: what becomes of it: an entry, a new text, None}."""
        def read(side, name):
            return _json(data[side[name][1]]) if name in side else None
        if NOTEBOOK in base and (NOTEBOOK not in ours or NOTEBOOK not in theirs):
            left = ours if NOTEBOOK in ours else theirs     # deleted on one computer: unless the other one has written in it meanwhile
            keep = {} if left == base else left
            return {name: keep.get(name) for name in ours.keys() | keep.keys()}
        lists = [read(side, NOTEBOOK) for side in (base, ours, theirs)]
        lists[1], lists[2] = lists[1] or lists[2], lists[2] or lists[1]
        if not lists[1]:
            return {}
        wrote = ours != base, theirs != base
        try:
            merged = model.merge_notebook(lists[0], lists[1], lists[2], wrote)
        except model.TwoPasswords as e:
            if lax:
                return dict.fromkeys(ours)
            raise CannotMerge("“%s” has two passwords" % (lists[1].get("title") or "A notebook"), {
                "folder": folder, "theirs": lists[2]["encryption"], "keep": e.keep}) from None
        side, settings = model.whose_password(lists[0] or {}, lists[1], lists[2], wrote)
        out, listed = {}, [set((x or {}).get("pages") or ()) for x in lists]
        for name in base.keys() | ours.keys() | theirs.keys():
            b, o, t = base.get(name), ours.get(name), theirs.get(name)
            page = _page_id(name)
            if page and page in set().union(*listed):       # a page that its own list does not name (any more) is deleted there
                b, o, t = (x if page in pages else None for x, pages in zip((b, o, t), listed))
            if name == NOTEBOOK:
                continue
            if o == t or t == b:
                entry = o
            elif o == b:
                entry = t
            elif o and t and page:
                entry = self._page(read(base, name), read(ours, name), read(theirs, name), o, t, settings and side)
            else:                               # deleted here and written on there; a picture is what its name says
                entry = o or t
            if not entry and name.endswith(".enc") and settings and all(wrote):
                # Taken away with a password, or for another one. What the other computer wrote meanwhile may show it, under this
                # name, and only who has the password can see that. (The next change of the password takes away what is there twice.)
                entry = o or t
            out[name] = entry
            if page and entry and page not in merged["pages"] and not (o and t):
                order = lists[1 if o else 2].get("pages") or []
                if page in order:
                    merged["pages"] = model.merge_pages(merged["pages"], order, [page])
        for page in merged["pages"]:            # (never a page without its file)
            name = "pages/%s.json" % page
            if not out.get(name):
                out[name] = ours.get(name) or theirs.get(name) or base.get(name)
        self._pictures(folder, out, merged, (ours, theirs, base), settings, revs)
        out[NOTEBOOK] = model.dumps_notebook(merged)
        return {name: entry for name, entry in out.items() if entry != ours.get(name)}

    def _pictures(self, folder, out, merged, sides, settings, revs):
        """Never a page without what it shows: one computer deleted the page, or the whole notebook, with its pictures, and
        the page stays because the other one wrote on it. SIDES: ours, theirs, base. A file that is away because a password
        sealed it under another name stays away, whichever page shows it now."""
        gone = {n for side in sides for n in side if n.startswith("assets/") and not n.endswith(".enc") and not out.get(n)}
        if not gone:
            return
        pages = [out.get("pages/%s.json" % page) for page in merged["pages"]]
        data = self.blobs([p for p in pages if p and not isinstance(p, str)])
        shown = {merged.get("pdf") if isinstance(merged.get("pdf"), str) else None}
        for page in [_json(p if isinstance(p, str) else data[p[1]]) for p in pages if p]:
            if _is_page(page):
                shown |= set(_shown(page))
        shown &= gone
        if shown and settings and revs:
            shown -= self._sealed(folder, shown, sides, revs, settings)
        for file in shown:
            out[file] = next(side[file] for side in sides if file in side)

    def _sealed(self, folder, files, sides, revs, settings):
        """Those of FILES that one of the two computers took away in a commit that has the notebook with a password which
        SETTINGS know: it had them, so they are there sealed, and it says under which name. git's history knows that, and
        nothing else does: a notebook that was deleted and put back older has the password, but never saw the picture."""
        from . import crypt
        found, names = set(), {os.path.join(folder, f): f for f in files}
        for side, rev in zip(sides, revs):
            away = [n for n, f in names.items() if f not in side]
            own = _password(self.blobs([side.get(NOTEBOOK)]).get(side.get(NOTEBOOK, ("", ""))[1])) if away else None
            if not own:
                continue
            salts = {x for x in crypt.former_salts(own) if x} & set(crypt.former_salts(settings))
            for commit in self._do(["--literal-pathspecs", "rev-list", "--full-history", "--no-merges", rev, "--"] + away,
                                   timeout=self.git.LONG).split():      # (a merge only takes over what somebody has sealed)
                before = self.git._out(["rev-parse", "-q", "--verify", commit + "^"])
                then, was = self.tree(commit), self.tree(before)
                gone = {names[n] for n in away if n in was and n not in then} - found
                if gone and _password(self.git._blob_json("%s:%s" % (commit, os.path.join(folder, NOTEBOOK)))).get("salt") in salts:
                    found |= self._became(folder, gone, was, then, side)
        return found

    def _became(self, folder, files, was, then, now):
        """Those of FILES that a commit has sealed, and that are there sealed NOW: it brought a sealed one of the same kind and
        length, and there is one. (An older copy of the notebook that is put back has none of a newer picture, whether it got
        its password in the same commit or the picture was sealed before; another password gives it another name only.)"""
        inside = os.path.join(folder, "")
        new = {p[len(inside):]: e for p, e in then.items() if p.startswith(inside) and p not in was}
        length = self._lengths([e for tree in (new, now) for p, e in tree.items() if p.endswith(".enc")] + [was[inside + f] for f in files])

        def sealed(tree):
            return {(p[:-len(".enc")].rsplit(".", 1)[-1], length[e[1]] - SEAL) for p, e in tree.items()
                    if p.startswith("assets/") and p.endswith(".enc")}
        there = sealed(new) & sealed(now)
        return {f for f in files if (f.rsplit(".", 1)[-1], length[was[inside + f][1]]) in there}

    @staticmethod
    def _page(base, ours, theirs, o, t, sealed):
        if not _is_page(ours) or not _is_page(theirs):      # (damaged on one of them)
            return t if _is_page(theirs) else o
        return model.dumps_page(model.merge_page(base if _is_page(base) else {}, ours, theirs, sealed or None))

    # -- the files, beside --
    def _write_beside(self, plan):
        """Every file of PLAN is written whole, and waits only for its name."""
        self._clear()
        os.makedirs(self.new)
        paths = [p for p, (_was, new) in plan.files.items() if new and new[0] != "160000"]
        self._check_out(plan.commit, paths)
        self.git.on_the_disk([os.path.join(self.new, p) for p in paths])
        for path, there in self._there(plan.files).items():
            if there[0] == plan.files[path][0]:
                plan.clean[path] = there[1]

    def _check_out(self, rev, paths):
        if paths:
            self._drop_index()
            self._do(["read-tree", rev], index=self.index)
            self._do(["checkout-index", "-f", "-z", "--stdin", "--prefix=" + self.new + "/"], index=self.index,
                     data=os.fsencode("\0".join(paths) + "\0"), timeout=self.git.LONG)

    def _path(self, name):
        return os.path.join(self.git.root, name)

    def _there(self, files):
        """{path: ((mode, blob) of what is on the disk now, its mark())}; the
        mode as git has it when only that is unknown (a disk without them)."""
        out, ask = {}, []
        for path, (was, new) in files.items():
            full, mark = self._path(path), _mark(self._path(path))
            if not os.path.lexists(full) or os.path.isdir(full) and not os.path.islink(full):
                gitlink = [e for e in (was, new) if e and e[0] == "160000"]
                out[path] = (gitlink[0] if gitlink and os.path.isdir(full) else None, mark)
            elif os.path.islink(full):
                blob = self._do(["hash-object", "--no-filters", "--stdin"], data=os.fsencode(os.readlink(full))).strip()
                out[path] = (("120000", blob), mark)
            else:
                ask.append((path, mark))
        for at in range(0, len(ask), 2000):
            some = ask[at:at + 2000]
            plain = [(p, m) for p, m in some if "\n" not in p and p[0] != '"']
            found = self._do(["hash-object", "--stdin-paths"], data=os.fsencode("\n".join(p for p, _m in plain) + "\n"),
                             timeout=self.git.LONG).split() if plain else []
            blobs = dict(zip((p for p, _m in plain), found))
            for path, mark in some:
                blob = blobs.get(path) or self._do(["hash-object", "--", path]).strip()
                known = [e for e in files[path] if e and e[1] == blob and e[0] != "120000"]
                mode = "100755" if os.access(self._path(path), os.X_OK) else "100644"
                right = [e for e in known if e[0] == mode]
                out[path] = ((right or known or [(mode, blob)])[0], mark)
        return out

    # -- in their places --
    def place(self, plan):
        """The files get their names, the branch moves on, git's index with it:
        None. A list: Notes itself has saved something meanwhile, in these
        files as far as they are known: merge again. CannotMerge: nothing was changed."""
        git, lock = self.git, self._lock()
        try:
            with git.files:                         # the window waits for this, and for nothing else
                if git.head() != plan.onto:
                    return []
                saved = self._may_be_written(plan)
                if saved:
                    return saved
                self.kept = True
                self._do(["update-ref", KEPT, plan.commit])
                git.cut.note("put %s %s" % (plan.commit, plan.onto or "none"))
                try:
                    self._put({p: e for p, e in plan.files.items() if p not in plan.absent}, plan.clean)
                    model.on_the_disk(*sorted({d for p in plan.files for d in [os.path.dirname(self._path(p))] if os.path.isdir(d)}))
                    self._do(["update-ref", "-m", "notes: from the server", "HEAD", plan.commit, plan.onto or self.nothing])
                except (OSError, CannotMerge) as e:
                    git.unfinished = not self._back(plan.files, plan.onto)
                    raise e if isinstance(e, CannotMerge) else CannotMerge("Couldn't merge: %s" % (e.strerror or e)) from None
            self._index_in_place(lock)
            lock = None
        finally:
            if lock:
                os.unlink(lock)
        self._clear()
        return None

    def _lock(self, what="merge", wait=5):
        """git's own lock on its index: no `git add` or `git commit` of the person's comes in between, nor do we in one of theirs."""
        lock, end = os.path.join(self.git.gitdir, "index.lock"), time.monotonic() + wait
        while True:
            try:
                os.close(os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o644))
                return lock
            except FileExistsError:
                if time.monotonic() > end:
                    raise CannotMerge(self.git.explained(what, "index.lock")) from None
                time.sleep(.05)
            except OSError as e:
                raise CannotMerge(self.git.explained(what, os.strerror(e.errno))) from None

    def _may_be_written(self, plan):
        """Is everything that will be written over in a commit? Then the new index is made. The files that Notes has saved meanwhile."""
        look = {p: e for p, e in plan.files.items() if p not in plan.clean or _mark(self._path(p)) != plan.clean[p]}
        there, mine, saved = self._there(look), [], []
        self._copy_index()
        staged = set(self._staged(plan.onto))
        self._reset(plan.onto, [n for n in staged if n in plan.notes])      # (of Notes' own files only what is on the disk counts)
        if self.git._out(["config", "--type=bool", "core.sparseCheckout"]) == "true":
            away = [p for p in plan.files if p not in plan.notes and not os.path.lexists(self._path(p))]
            wanted = self._do(["sparse-checkout", "check-rules", "-z"], data=os.fsencode("".join(p + "\0" for p in away))).split("\0")
            plan.absent = set(away) - set(wanted)
        for path, (was, new) in plan.files.items():
            now, mark = there.get(path, (was, plan.clean.get(path)))
            if path in plan.absent:
                continue
            if path in staged and path not in plan.notes and now != new or now not in (was, new) and self._changed(path):
                (saved if path in plan.notes else mine).append(path)
            elif new and not was and self._in_the_way(path, plan.files):
                mine.append(path)
            plan.clean[path] = mark
        if mine:
            raise CannotMerge("Not synced: %s %s changes that are not committed in git" % (_names(mine), "has" if len(mine) == 1 else "have"))
        if saved:
            return saved
        if self._git_index(plan)[0] != 0:           # (staged as the merge has it, too: git's own words)
            self._do(["read-tree", "-i", "-m", plan.onto or self._empty(), plan.commit], index=self.index)
        only = [p for p in plan.absent if plan.files[p][1]]
        if only:
            self._do(["update-index", "--skip-worktree", "-z", "--stdin"], index=self.index, data=os.fsencode("\0".join(only) + "\0"))
        return []

    def _git_index(self, plan):
        return self.git._git(["read-tree", "-i", "-m", plan.onto or self._empty(), plan.commit], index=self.index)

    def _empty(self):
        return self._do(["hash-object", "-t", "tree", "/dev/null"]).strip()

    def _changed(self, path):
        """git's own word for a file whose bytes are others: with line ends of another kind it may still be as committed."""
        self.git._git(["update-index", "-q", "--refresh"], index=self.index)
        flag = self.git._git(["--literal-pathspecs", "ls-files", "-v", "--", path], index=self.index)[1][:1]
        return flag != "H" or bool(self.git._git(["--literal-pathspecs", "diff-files", "--name-only", "--", path], index=self.index)[1])

    def _in_the_way(self, path, files):
        """A file of the person's where a folder has to be, or a folder where a file has to be."""
        if os.path.isdir(self._path(path)) and not os.path.islink(self._path(path)):
            inside = {os.path.relpath(os.path.join(top, n), self.git.root) for top, _d, names in os.walk(self._path(path)) for n in names}
            return any(not files.get(n) or files[n][1] for n in inside)
        above = os.path.dirname(path)
        while above:
            if os.path.lexists(self._path(above)) and not os.path.isdir(self._path(above)):
                return not files.get(above) or files[above][1] is not None
            above = os.path.dirname(above)
        return False

    def _put(self, files, clean=None):
        """What is to be deleted goes, then each file gets its name. CLEAN: the
        marks they had when they were looked at: a file that the person has
        saved in the moment since stops it."""
        order = sorted(files, key=lambda p: (files[p][1] is not None, place_of(p)[0] is not None, p))
        for path in order:
            new, full = files[path][1], self._path(path)
            if clean is not None and _mark(full) != clean.get(path):
                raise CannotMerge("Not synced: %s was changed just now" % path)
            if new and new[0] == "160000":
                os.makedirs(full, exist_ok=True)
            elif new:
                beside = os.path.join(self.new, path)
                if not os.path.lexists(beside):
                    continue                        # it has its name already
                os.makedirs(os.path.dirname(full), exist_ok=True)
                try:
                    os.replace(beside, full)
                except OSError as e:
                    if e.errno != model.errno.EXDEV:
                        raise
                    near = os.path.join(os.path.dirname(full), ".kite-notes-" + model.new_id()[:8])
                    try:
                        shutil.copy2(beside, near, follow_symlinks=False)
                        model.on_the_disk(near)
                        os.replace(near, full)
                    finally:
                        if os.path.lexists(near):
                            os.unlink(near)
            elif os.path.lexists(full) and (os.path.islink(full) or not os.path.isdir(full)):
                os.unlink(full)
                self._empty_folders(os.path.dirname(path))

    def _empty_folders(self, folder):
        while folder:
            try:
                os.rmdir(self._path(folder))
            except OSError:
                return
            folder = os.path.dirname(folder)

    def _back(self, files, onto):
        """What has the merge's version is as before again. False when there was no room for it."""
        try:
            there = self._there(files)
            back = {p: (new, was) for p, (was, new) in files.items() if there[p][0] == new}
            self._clear()
            os.makedirs(self.new)
            self._check_out(onto, [p for p, (_new, was) in back.items() if was and was[0] != "160000"])
            self.git.on_the_disk([os.path.join(self.new, p) for p, (_new, was) in back.items() if was])
            self._put(back)
        except (OSError, CannotMerge):
            return False
        self._clear()
        return True

    # -- git's index --
    def _drop_index(self):
        for path in (self.index, self.index + ".lock"):
            try:
                os.unlink(path)
            except FileNotFoundError:
                pass

    def _copy_index(self):
        self._drop_index()
        try:
            # With its time: git trusts the times in it only as far as they are older than the index itself (it compares seconds),
            # and would take a file that was written twice in one second for unchanged.
            shutil.copy2(os.path.join(self.git.gitdir, "index"), self.index)
        except FileNotFoundError:
            self._do(["read-tree", "--empty"], index=self.index)

    def _index_in_place(self, lock, refresh=True):
        if refresh:
            self.git._git(["update-index", "-q", "--refresh"], index=self.index, timeout=self.git.LONG)
        model.on_the_disk(self.index)
        os.replace(self.index, lock)
        os.replace(lock, os.path.join(self.git.gitdir, "index"))

    def _clear(self):
        shutil.rmtree(self.new, ignore_errors=True)

    def clear(self):
        """Nothing of a merge is left in .git."""
        self._clear()
        self._drop_index()

    def let_go(self):
        """The merge has its place, or was taken back: git may do with its commit what it does."""
        if self.kept:
            self.kept = self.git._git(["update-ref", "-d", KEPT])[0] != 0

    # -- cut off in the middle --
    def finish(self, commit, onto):
        """Notes was ended while the merge COMMIT got its place: on with it,
        unless somebody has written in one of its files or gone on in git
        since; then what the merge had written is taken back. False when that
        could not be done yet (no room). The caller has sync.Files."""
        git, onto = self.git, "" if onto == "none" else onto
        self.kept = True
        try:
            head = git.head()
            if not self._there_is(commit) and (not head or self._there_is(head)):
                self.clear()                # (somebody took KEPT away, and `git gc` the merge: it is made anew)
                return True
            if head not in (commit, onto) or git.busy():    # (a merge, rebase, ... of the person's own since)
                self.clear()
                return True
            was, new = self.tree(onto), self.tree(commit)
            files = {p: (was.get(p), new.get(p)) for p in was.keys() | new.keys() if was.get(p) != new.get(p)}
            if head == onto:
                there = self._there(files)
                left = {p: e for p, e in files.items() if there[p][0] != e[1]}
                if any(there[p][0] != e[0] or e[1] and not os.path.lexists(os.path.join(self.new, p)) and e[1][0] != "160000"
                       or not e[0] and self._in_the_way(p, files) for p, e in left.items()):
                    done = self._back(files, onto)
                    self._drop_index()
                    return done
            lock = self._lock()
            try:
                self._copy_index()
                plan = Plan(commit, onto, files)
                if self._git_index(plan)[0] != 0:       # the person has put one of the files in the index since
                    for path in files:
                        git._git(["--literal-pathspecs", "reset", "-q", commit, "--", path], index=self.index)
                if head == onto:
                    self._put(left)
                    model.on_the_disk(*sorted({d for p in files for d in [os.path.dirname(self._path(p))] if os.path.isdir(d)}))
                    self._do(["update-ref", "-m", "notes: from the server", "HEAD", commit, onto or self.nothing])
                self._index_in_place(lock)
                lock = None
            finally:
                if lock:
                    os.unlink(lock)
        except (OSError, CannotMerge) as e:
            print("kite-notes: %s" % e)
            return False
        self.clear()
        return True


    def _there_is(self, commit):
        return self.git._git(["cat-file", "-e", commit + "^{commit}"])[0] == 0


def _json(data):
    try:
        found = json.loads(data)
    except (ValueError, TypeError):
        return None
    return found if isinstance(found, dict) else None


def _is_page(data):
    return isinstance(data, dict) and isinstance(data.get("items"), list)


def _shown(page):
    """The files that PAGE names."""
    paper = page.get("background")
    names = [paper.get("pdf")] if isinstance(paper, dict) else []
    return [n for n in names + [i.get("asset") for i in page["items"] if isinstance(i, dict)] if isinstance(n, str)]


def _password(notebook):
    """The settings of the password of NOTEBOOK (its data, or bytes), {} when it has none."""
    found = (notebook if isinstance(notebook, dict) else _json(notebook) or {}).get("encryption")
    return found if isinstance(found, dict) else {}
