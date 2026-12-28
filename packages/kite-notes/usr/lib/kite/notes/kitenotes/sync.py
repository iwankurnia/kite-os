"""KiteOS Notes: keeping the notes folder in git.

The person chooses a notes folder. When that folder is inside a git
repository, Notes commits every save (only the notebook folders it saved,
never anything else in the repository) and pushes in groups: the push waits
PUSH_DELAY seconds after the last save, and always happens when a notebook
or the app closes. Pages edited on two computers are merged item by item,
beside the work tree (kitenotes.aside): `git merge` is never run, and the
person's settings and files are left alone. Only these
are ever written into the repository's .git folder: the upstream branch,
when Notes pushes a branch that tracks nothing yet (`git push -u`), and
some files of its own: kite-notes.lock (one git at a time),
kite-notes-files.lock (class Files) and, while Notes changes something there,
kite-notes-work (class Cut: how work that was cut off is brought to its end),
kite-notes-new and kite-notes-index (a merge, before it is in its place).
Notes never pushes the person's own
commits outside the notes folder, never runs hooks or signs commits (they
would prompt or hang), and waits while a merge, rebase, cherry-pick, revert
or bisect of the person's own is in progress. Notes uses the git credentials the computer already has (SSH keys,
gh, a credential store) and never asks for a password: a sign-in that fails
is reported, not prompted for.

When the folder is not in a git repository nothing about git happens: the
notes are "Saved on this computer".

Battery: no polling and no timers, apart from the one push delay after a
save. Git runs only when something was saved, a notebook was opened or
closed, or the person asked to sync.

Two layers:
    Git      the synchronous core: every method runs git and returns a dict,
             never raises for a git failure (tests drive it directly).
    Syncer   the GLib wrapper for the app: one worker thread runs the core's
             operations strictly in order and reports on the main thread.

Command line (the app uses "push" when it closes, so the window can go at
once while the push finishes):
    python3 -m kitenotes.sync push|pull|status FOLDER [-m MESSAGE] [PATH...]
"""
import collections
import contextlib
import ctypes
import fcntl
import glob
import json
import os
import pwd
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time

from kitenotes import aside, model

PUSH_DELAY = 30                     # seconds after the last save
LOCAL_TIMEOUT = 20                  # seconds for a git command on this computer
NETWORK_TIMEOUT = 60                # seconds for one that talks to the server
MERGE_TIMEOUT = 300                 # seconds for a command that goes through many files
START_WAIT = 1                      # seconds the window waits for a git that outlived the last one (after a crash only)
MERGE_TURNS = 10                    # a merge is made again so often, when Notes has saved something meanwhile
LOCK_WAIT = 20                      # seconds the command line waits for another git command

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(HERE)         # /usr/lib/kite/notes (holds kitenotes/)

MESSAGES = {
    "local": "Saved on this computer",
    "idle": "Up to date",
    "committed": "Waiting to push",
    "pulling": "Getting changes\u2026",
    "pushing": "Pushing\u2026",
    "pushed": "Pushed",
    "no-remote": "Saved in git on this computer (no remote)",
}

# On every git command: hooks and commit signing would prompt or hang.
# And what git writes is on the disk before it has its name: without that a power cut leaves empty objects, and a repository that
# is of no use without a terminal. ("batch": one wait for all the objects of a command, 1,500 pages in 2 s and not in 18.)
SAFE_CONFIG = ("commit.gpgsign=false", "core.hooksPath=/dev/null", "core.fsync=all", "core.fsyncMethod=batch")
WORK = "kite-notes-work"            # in .git while Notes changes the repository: with the commit it merges, or empty
# Never committed: model.write_text's temporary files and add_asset's .part.
TEMP_EXCLUDES = (":(exclude,glob)**/.kite-notes-*", ":(exclude,glob)**/*.part")
# The person's own operations in progress (files in .git), and what to call them.
BUSY_MARKERS = (("MERGE_HEAD", "a git merge"), ("rebase-merge", "a rebase"), ("rebase-apply", "a rebase"),
                ("CHERRY_PICK_HEAD", "a cherry-pick"), ("REVERT_HEAD", "a revert"), ("BISECT_LOG", "a bisect"))

HOSTS = {"github.com": "GitHub", "gitlab.com": "GitLab", "bitbucket.org": "Bitbucket",
         "codeberg.org": "Codeberg"}


# ------------------------------------------------------------- helpers --
def _git_env():
    """git's environment: English messages (they are read below), and no
    prompt of any kind: no terminal, no askpass window, no SSH questions."""
    env = dict(os.environ)
    env["LC_ALL"] = "C"
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GCM_INTERACTIVE"] = "never"
    env["GIT_ASKPASS"] = ""             # empty: git skips core.askPass and SSH_ASKPASS too
    env.pop("GIT_DIR", None)
    env.pop("GIT_WORK_TREE", None)
    return env


def _run(args, cwd, env=None, timeout=LOCAL_TIMEOUT, config=(), raw=False, keep=(), data=None):
    """Run git; (returncode, stdout, stderr). returncode None: it took
    longer than timeout and was stopped (with anything it started, such as
    ssh); -1: git could not be run at all. RAW: stdout as bytes. KEEP: open
    files that it holds, too. DATA: bytes for its stdin."""
    cmd = ["git"]
    for item in config:
        cmd += ["-c", item]
    cmd += list(args)
    try:
        proc = subprocess.Popen(cmd, cwd=cwd, env=env or _git_env(),
                                stdin=subprocess.DEVNULL if data is None else subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True, pass_fds=keep)
    except OSError as exc:
        return -1, b"" if raw else "", "git could not be run: %s" % exc
    try:
        out, err = proc.communicate(data, timeout=timeout)
    except subprocess.TimeoutExpired:
        # politely first (git removes its own lock files on SIGTERM), then for good
        for sig, wait in ((signal.SIGTERM, 2), (signal.SIGKILL, 5)):
            try:
                os.killpg(proc.pid, sig)
            except OSError:
                pass
            try:
                proc.communicate(timeout=wait)
                break
            except subprocess.TimeoutExpired:
                continue
        return None, b"" if raw else "", "timed out"
    return proc.returncode, out if raw else _words(out), err.decode("utf-8", "replace")


def _words(out):
    """git's output: file names in it stay what they are in any encoding."""
    return os.fsdecode(out)


def repo_root(folder):
    """The top folder of the git repository holding folder, or None (not in a
    repository, the folder is missing, or git is not installed)."""
    if not folder or not os.path.isdir(folder):
        return None
    rc, out, _err = _run(["rev-parse", "--show-toplevel"], cwd=folder)
    if rc != 0 or not out.strip():
        return None
    return out.strip()


def display_remote(url):
    """A remote URL as people read it: "github.com/owner/repo", with any
    user name or token taken out."""
    url = (url or "").strip()
    if not url:
        return ""
    m = re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://(.*)$", url)
    if m and not url.startswith("file://"):
        rest = m.group(1)
        host, _, path = rest.partition("/")
        host = host.rpartition("@")[2]              # user:token@ goes
        host = re.sub(r":\d*$", "", host)            # so does a port
        out = host + ("/" + path if path else "")
    elif url.startswith("file://"):
        out = url[len("file://"):]
    else:
        m = re.match(r"^(?:[^@/]+@)?([^:/]+):(?!/)(.*)$", url)     # scp form: git@host:owner/repo
        out = "%s/%s" % (m.group(1), m.group(2)) if m else url
    out = out.rstrip("/")
    if out.endswith(".git"):
        out = out[:-4]
    return out


def _host_name(display):
    host = display.split("/", 1)[0].lower()
    return HOSTS.get(host, "The server")


def explain(action, stderr, remote=""):
    """git's error text as one short line for people. action: "push",
    "pull", "merge" or "commit"."""
    err = stderr or ""
    low = err.lower()
    who = _host_name(remote)
    verb = {"push": "Couldn't push", "pull": "Couldn't get changes", "merge": "Couldn't merge",
            "commit": "Couldn't save to git"}.get(action, "Couldn't sync")
    if err == "timed out":
        if action in ("commit", "merge"):
            return "%s: git took too long" % verb
        return "Couldn't reach the server in time, will try again later"
    if err.startswith("git could not be run"):
        return "%s: git is not installed" % verb
    if "host key verification failed" in low:
        return "%s: the server's SSH key is not known yet (connect once in a terminal)" % verb
    auth = ("permission denied (publickey", "authentication failed", "could not read username",
            "could not read password", "terminal prompts disabled", "invalid username or password",
            "http basic: access denied", "the requested url returned error: 403",
            "the requested url returned error: 401", "permission to ", "access denied",
            "invalid credentials", "bad credentials")
    if any(s in low for s in auth):
        return "%s: %s refused the sign-in (check your git credentials)" % (verb, who)
    if "repository not found" in low or ("not found" in low and "remote:" in low):
        return "%s: %s can't find the repository, or it needs a sign-in" % (verb, who)
    network = ("could not resolve host", "connection refused", "connection timed out", "network is unreachable",
               "failed to connect", "could not connect", "unable to access", "connection reset",
               "does not appear to be a git repository", "could not read from remote repository",
               "operation timed out", "no route to host", "temporary failure in name resolution",
               "early eof", "the remote end hung up")
    if any(s in low for s in network):
        return "Couldn't reach the server, will try again later"
    if any(w in low for w in ("no space left on device", "out of diskspace", "disk quota exceeded")):
        return "%s: the disk is full" % verb
    if re.search(r"\.lock'?: file exists|index\.lock", low):
        return "%s: another git program is busy in this folder" % verb
    first = next((ln.strip() for ln in err.splitlines()
                  if ln.strip() and not ln.lower().startswith(("hint:", "warning:"))), "")
    first = re.sub(r"^(fatal|error):\s*", "", first)
    return "%s: %s" % (verb, first[:160]) if first else verb


def _notes_kind(path):
    """"notebook" or "page" for a repository path shaped like one of ours
    (the merge attributes' patterns), None otherwise."""
    parts = path.split("/")
    if parts[-1] == "notebook.json":
        return "notebook"
    if len(parts) >= 2 and parts[-2] == "pages" and parts[-1].endswith(".json"):
        return "page"
    return None


def _identity():
    """(name, email) for commits when the repository has none: the account's
    real name (or login) and login@hostname. Given with -c, never saved."""
    try:
        entry = pwd.getpwuid(os.getuid())
        login = entry.pw_name
        name = (entry.pw_gecos or "").split(",")[0].strip() or login
    except KeyError:
        login = os.environ.get("USER") or "kite"
        name = login
    host = socket.gethostname() or "localhost"
    return name, "%s@%s" % (login, host)


def on_the_disk(paths):
    """Git writes files without waiting for the disk."""
    paths = [p for p in paths if os.path.isfile(p)]
    if len(paths) > 50:                 # all that waits, at once
        try:
            fd = os.open(os.path.dirname(paths[0]), os.O_RDONLY | os.O_CLOEXEC)
            try:
                if ctypes.CDLL(None, use_errno=True).syncfs(fd) == 0:
                    return
            finally:
                os.close(fd)
        except (OSError, AttributeError):
            pass
    model.on_the_disk(*paths, *sorted({os.path.dirname(p) for p in paths}))


class Files:
    """Whose turn it is with the files of the notes: git's while it merges, or
    the window's while it looks at them and writes. Git looks whether a file
    is as it was committed, runs the merge driver for a moment, and then puts
    the merge in its place, whatever was saved there meanwhile: a stroke
    saved in that moment was gone, and at the next save it counted as deleted
    by the other computer. An flock on .git/kite-notes-files.lock, as the push
    process that a closed window leaves behind merges, too; and for the
    threads of this one. `with files:` waits; it may be nested. A git that is
    run meanwhile holds it as well (held()), so it still has its turn when
    Notes ends before it."""

    def __init__(self, gitdir):
        self.path = os.path.join(gitdir, "kite-notes-files.lock") if gitdir else None
        self.turn, self.depth, self.fd, self.whose = threading.RLock(), 0, None, None

    def take(self, wait=True):
        if not self.turn.acquire(blocking=wait):
            return False
        if self.depth == 0 and self.path:
            try:
                self.fd = os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
                fcntl.flock(self.fd, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
            except BlockingIOError:
                self._let_go()
                self.turn.release()
                return False
            except OSError:
                pass                    # (a full disk, a folder without locks: at least among our own threads)
        self.depth += 1
        self.whose = threading.get_ident()
        return True

    def held(self):
        """The open lock file, as a tuple, while this thread has its turn."""
        return (self.fd,) if self.whose == threading.get_ident() and self.fd is not None else ()

    def _let_go(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def leave(self):
        self.depth -= 1
        if self.depth == 0:
            self.whose = None
            self._let_go()
        self.turn.release()

    def __enter__(self):
        self.take()
        return self

    def __exit__(self, *_why):
        self.leave()


# ------------------------------------------------------ cut off in the middle --
LOCAL_DISKS = ("ext2", "ext3", "ext4", "btrfs", "xfs", "f2fs", "bcachefs", "zfs", "vfat", "exfat", "ntfs3", "fuseblk", "overlay")


def _started():
    """When this computer was started (time.time()), or 0."""
    try:
        with open("/proc/stat", encoding="ascii") as f:
            return next(int(line.split()[1]) for line in f if line.startswith("btime "))
    except (OSError, ValueError, StopIteration):
        return 0


def _on_a_local_disk(path):
    """Only programs of this computer work on it."""
    best, kind = "", ""
    try:
        with open("/proc/self/mountinfo", encoding="utf-8", errors="surrogateescape") as f:
            for line in f:
                left, _dash, right = line.partition(" - ")
                top = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), left.split()[4])
                if len(top) >= len(best) and (path + "/").startswith(top.rstrip("/") + "/"):
                    best, kind = top, right.split()[0]
    except (OSError, IndexError, ValueError):
        return False
    return kind in LOCAL_DISKS


class Cut:
    """Notes was ended in the middle of its git work: by an empty battery, a
    crash, "Force quit". Git's locks then stay for good, or a merge whose files
    have not all got their names, and nothing was saved to git or sent any more
    until somebody deleted files in a terminal. What Notes itself had begun,
    which kite-notes-work says, and only that, is brought to its end; a lock of
    a git that lives is never touched, nor a merge of the person's own (Notes
    itself never leaves a MERGE_HEAD). The caller holds RepoLock."""

    def __init__(self, git):
        self.git = git
        self.path = os.path.join(git.gitdir, WORK)
        common = git._out(["rev-parse", "--path-format=absolute", "--git-common-dir"]) or git.gitdir
        self.dirs = list(dict.fromkeys((git.gitdir, common)))       # (two in a linked worktree)
        self.old_ones = True            # locks from before this start of the computer: looked for once

    def there(self):
        return os.path.exists(self.path)

    def note(self, words):
        """Says in .git that Notes changes something there; WORDS: a merge that
        gets its place now (aside.py), on the disk before the first file does."""
        if not words:
            with contextlib.suppress(OSError):      # (a full disk: git will say so)
                os.close(os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_CLOEXEC, 0o600))
            return
        model.write_text(self.path, words + "\n")
        model.on_the_disk(self.git.gitdir)

    def done(self):
        with contextlib.suppress(OSError):
            os.unlink(self.path)

    def _locks(self):
        """{lock file of git's: its mark()}. Without a word of Notes' own only
        those from before this computer was started: no program of then lives."""
        ours, found = self.there(), {}
        if not ours and not self.old_ones:
            return found
        self.old_ones = False
        start = 0 if ours else _started()
        for folder in self.dirs:
            if not ours and not _on_a_local_disk(os.path.realpath(folder)):
                continue
            top = glob.escape(folder)
            for lock in glob.glob(top + "/*.lock") + glob.glob(top + "/refs/**/*.lock", recursive=True):
                seen = model.mark(lock)
                if seen and not os.path.basename(lock).startswith("kite-notes") and (ours or seen[2] / 1e9 < start - 5):
                    found[lock] = seen
        return found

    def _somebody_works(self, locks):
        """Does any git work in this repository just now, or hold any program one of its locks?"""
        out = self.git._out(["worktree", "list", "--porcelain"])
        places = {os.path.realpath(p) for p in [self.git.root] + self.dirs +
                  [line[len("worktree "):] for line in out.splitlines() if line.startswith("worktree ")]}
        locks = {os.path.realpath(p) for p in locks}

        def inside(path):
            path = os.path.realpath(path)
            return any((path + "/").startswith(p.rstrip("/") + "/") for p in places)
        for pid in filter(str.isdigit, os.listdir("/proc")):
            proc = "/proc/" + pid
            try:
                with open(proc + "/comm", encoding="utf-8", errors="replace") as f:
                    is_git = re.match(r"git(-.*)?$", f.read().strip())
                try:
                    if is_git and inside(os.readlink(proc + "/cwd")):
                        return True
                    if is_git:
                        with open(proc + "/environ", "rb") as f:
                            if any(v.startswith(b"GIT_DIR=") and inside(os.fsdecode(v[8:])) for v in f.read().split(b"\0")):
                                return True
                    if locks and any(os.readlink("%s/fd/%s" % (proc, n)) in locks for n in os.listdir(proc + "/fd")):
                        return True
                except PermissionError:
                    if is_git and os.stat(proc).st_uid == 0:        # `sudo git ...`: where, it does not say
                        return True
            except OSError:
                continue                # it has ended
        return False

    def finish(self, wait=LOCK_WAIT):
        """-> why it has to wait (after WAIT seconds), or None. What is known of the cut stays until all is done: whoever went on
        would write over it."""
        locks, ours = self._locks(), self.there()       # before the look for a living git: a lock with none was left behind
        if not ours and not locks:
            return None
        end = time.monotonic() + (wait if ours else 0)
        while self._somebody_works(locks):              # one that outlived the window may still come to its end
            if time.monotonic() >= end:
                return "Waiting: another git program is busy in this folder" if ours else None
            time.sleep(0.2)
            locks = {p: seen for p, seen in self._locks().items() if p in locks} if ours else locks
        for lock, seen in locks.items():
            if model.mark(lock) == seen:
                with contextlib.suppress(OSError):
                    os.unlink(lock)
        if not ours:
            return None
        try:
            with open(self.path, encoding="ascii") as f:
                merge = re.fullmatch("put ([0-9a-f]{40,64}) ([0-9a-f]{40,64}|none)", f.read().strip())
        except (OSError, ValueError):
            merge = None
        if merge:
            before = self.git.head()
            with self.git.files:        # the window may be open and writing already
                whole = self.git.aside.finish(*merge.groups())
            self.git._tell(self.git._changed(before, self.git.head()))
            if not whole:
                return "Couldn't finish getting changes: is the disk full?"
        self.git.aside.clear()
        self.done()
        return None


# ------------------------------------------------------------- the core --
class Git:
    """Git for one notes folder, synchronous. Every method returns a dict
    with at least "ok" and "error"; the state for the side column is in
    status(). on_changed, when set, is called with the files a merge
    brought in as soon as the merge is done (before a push is tried again)."""

    def __init__(self, folder):
        self.folder = os.path.abspath(os.path.expanduser(folder))
        self.root = repo_root(self.folder)
        self.env = _git_env()
        self.when = None                # time.time() of the last good push or pull
        self.error = self.passwords = None      # PASSWORDS: a notebook that has two, see _merge
        self.on_changed = None
        self.state = "local" if self.root is None else "idle"
        self.gitdir, self.files = "", Files(None)
        if self.root:
            self.gitdir = self._out(["rev-parse", "--absolute-git-dir"])
            ssh = self._out(["config", "--get", "core.sshCommand"])
            if not ssh and "GIT_SSH_COMMAND" not in os.environ and "GIT_SSH" not in os.environ:
                self.env["GIT_SSH_COMMAND"] = "ssh -o BatchMode=yes -o ConnectTimeout=15"
        self.files = Files(self.gitdir)
        self.cut = Cut(self) if self.gitdir else None
        self.aside = aside.Aside(self) if self.gitdir else None
        self.left_out = 0               # files of notebooks that the repository's .gitignore leaves out
        self.working = self.unfinished = False

    # -- running git --
    def _git(self, args, timeout=LOCAL_TIMEOUT, config=(), raw=False, data=None, index=None):
        """Run git in the repository, hooks and signing off (they prompt or
        hang; Notes' commits are its own). After a command that had to be
        stopped, an index.lock it left behind is removed, never one that was
        there before it started. INDEX: with this file as its index."""
        lock = os.path.join(self.gitdir, "index.lock") if self.gitdir else None
        lock_before = bool(lock) and os.path.exists(lock)
        keep = self.files.held()        # (then no tidying up by git, which goes on alone for minutes)
        rc, out, err = _run(args, cwd=self.root, env=dict(self.env, GIT_INDEX_FILE=index) if index else self.env,
                            timeout=timeout, raw=raw, keep=keep, data=data,
                            config=list(SAFE_CONFIG) + (["gc.auto=0", "maintenance.auto=false"] if keep else []) + list(config))
        if rc is None:
            self.unfinished = True      # it may have left more behind: Cut looks, before anything else is done
        if rc is None and lock and not lock_before and os.path.exists(lock):
            try:
                os.unlink(lock)
            except OSError:
                pass
        return rc, out, err

    def _out(self, args):
        rc, out, _err = self._git(args)
        return out.strip() if rc == 0 else ""

    LONG = MERGE_TIMEOUT
    on_the_disk = staticmethod(on_the_disk)

    def explained(self, what, err):
        if "unable to write file" in err and shutil.disk_usage(self.root).free < 4 << 20:
            err = "no space left on device"
        return explain(what, err)

    def _identity_config(self):
        conf = []
        name, email = _identity()
        if not self._out(["config", "--get", "user.name"]):
            conf.append("user.name=" + name)
        if not self._out(["config", "--get", "user.email"]):
            conf.append("user.email=" + email)
        return conf

    # -- facts --
    @property
    def is_repo(self):
        return self.root is not None

    def branch(self):
        return self._out(["symbolic-ref", "--short", "-q", "HEAD"])

    def head(self):
        return self._out(["rev-parse", "-q", "--verify", "HEAD^{commit}"])

    def remotes(self):
        return self._out(["remote"]).split()

    def upstream(self):
        """(remote, remote branch) the branch tracks, or (None, None)."""
        branch = self.branch()
        if not branch:
            return None, None
        remote = self._out(["config", "--get", "branch.%s.remote" % branch])
        merge = self._out(["config", "--get", "branch.%s.merge" % branch])
        if not remote or remote == "." or not merge.startswith("refs/heads/"):
            return None, None
        return remote, merge[len("refs/heads/"):]

    def _target(self):
        """(remote, remote branch, has upstream) this folder syncs with."""
        remote, rbranch = self.upstream()
        if remote:
            return remote, rbranch, True
        remotes = self.remotes()
        if not remotes:
            return None, None, False
        remote = "origin" if "origin" in remotes else remotes[0] if len(remotes) == 1 else None
        return remote, self.branch() or None, False

    def remote_url(self):
        remote, _b, _u = self._target() if self.root else (None, None, False)
        return self._out(["remote", "get-url", remote]) if remote else ""

    def _tracking_ref(self, remote, rbranch):
        ref = "refs/remotes/%s/%s" % (remote, rbranch)
        return ref if self._out(["rev-parse", "-q", "--verify", ref + "^{commit}"]) else None

    def _unsent(self):
        """Revision arguments for the commits here the server does not have
        yet (as last seen), or None when there is nothing at all."""
        if not self.head():
            return None
        remote, rbranch, _u = self._target()
        ref = self._tracking_ref(remote, rbranch) if remote and rbranch else None
        if ref:
            return ["HEAD", "^" + ref]
        if remote:
            return ["HEAD", "--not", "--remotes=" + remote]
        return ["HEAD"]

    def ahead(self):
        """How many commits here the server does not have yet."""
        revs = self._unsent()
        if revs is None:
            return 0
        out = self._out(["rev-list", "--count"] + revs)
        return int(out) if out.isdigit() else 0

    # -- cut off in the middle --
    def _first(self):
        """Before anything is changed: why Notes has to wait, or None."""
        if self.working:                # (a push that pulls)
            return self.busy()
        return self.cut.finish(LOCK_WAIT) or self.busy()

    @contextlib.contextmanager
    def _at_work(self):
        """Said in .git until it is done."""
        outer = self.working
        if not outer:
            self.cut.note("")
        self.working = True
        if not outer:
            self.unfinished = False
        try:
            yield
        finally:
            self.working = outer
            if not outer and not self.unfinished:
                self.cut.done()

    def _our_notebook(self, folder):
        """Is FOLDER (in the repository) a KiteOS Notes notebook, or was it one until it was deleted?"""
        name = os.path.join(folder, "notebook.json")
        path = os.path.join(self.root, name)
        try:
            data = model.read_json(path)
        except FileNotFoundError:
            data = self._blob_json("HEAD:" + name) or self._blob_json(":" + name)
        except (OSError, ValueError):
            return False
        return isinstance(data, dict) and data.get("kind") == model.KIND

    def _commit_rest(self):
        """What Notes has saved and not committed is: only over that a merge may
        be written (while somebody writes there is always something), and when
        Notes was ended before the commit, nobody else thinks of it."""
        rc, out, _err = self._git(["status", "--porcelain", "-z", "--no-renames", "--untracked-files=all", "--"] +
                                  (self._relpaths([self.folder]) or ["."]))
        folders = set()
        for entry in out.split("\0") if rc == 0 else ():
            folders.add(aside.place_of(entry[3:])[0])
        folders.discard(None)
        self._look_left_out()
        ours = [os.path.join(self.root, f) for f in sorted(folders) if self._our_notebook(f)]
        return self._commit(ours, "Notes") if ours else None

    def _add(self, rel):
        """(git 2.47 leaves out a file in a folder it does not know, without a word, when it is named beside what is to be excluded.)"""
        folders = [p for p in rel if os.path.isdir(os.path.join(self.root, p))]
        files, rc, err = [p for p in rel if p not in folders], 0, ""
        if folders:
            rc, _out, err = self._git(["add", "-A", "--"] + folders + list(TEMP_EXCLUDES), timeout=MERGE_TIMEOUT)
        if files and rc == 0:
            rc, _out, err = self._git(["add", "-A", "--"] + files, timeout=MERGE_TIMEOUT)
        return rc, err

    def _torn(self, rel):
        """Does a list of pages in git's index name one that is not there?"""
        out = self._git(["ls-files", "-s", "-z", "--"] + rel)[1]
        files = {e.split("\t", 1)[1]: ("", e.split()[1]) for e in out.split("\0") if e}
        lists = [p for p in files if os.path.basename(p) == "notebook.json"]
        try:
            data = self.aside.blobs([files[p] for p in lists])
            return any("%s/pages/%s.json" % (os.path.dirname(p), page) not in files for p in lists
                       for page in model.clean_notebook(json.loads(data[files[p][1]]))["pages"])
        except (aside.CannotMerge, ValueError, AttributeError):
            return False

    def bring_back(self, path, there):
        """The notebook PATH was deleted on another computer, and somebody goes
        on in it here, where it is open: its files out of git into the folder THERE."""
        rel = (self._relpaths([path]) or [None])[0]
        if not self.root or not rel:
            return
        name = os.path.join(rel, "notebook.json")
        out = self._out(["log", "-1", "--full-history", "-m", "--diff-filter=D", "--format=%H", "HEAD", "--", name]).split()
        for parent in self._out(["rev-parse", out[0] + "^@"]).split() if out else ():
            try:
                files = {p: e for p, e in self.aside.tree(parent).items() if aside.place_of(p)[0] == rel}
                if name not in files:
                    continue
                data = self.aside.blobs(files.values())
            except aside.CannotMerge:
                continue
            for p, entry in files.items():
                full = os.path.join(there, os.path.relpath(p, rel))
                os.makedirs(os.path.dirname(full), exist_ok=True)
                model.write_bytes(full, data[entry[1]])
            return

    def _look_left_out(self):
        """The repository's own .gitignore may name what Notes writes: such pictures never reach the other computers."""
        rc, out, _err = self._git(["ls-files", "-o", "-i", "--exclude-standard", "-z", "--"] + (self._relpaths([self.folder]) or ["."]))
        names = [n for n in out.split("\0") if aside.place_of(n)[0] is not None and "/.kite-notes-" not in n and not n.endswith(".part")]
        books = {f: self._our_notebook(f) for f in {aside.place_of(n)[0] for n in names}} if rc == 0 else {}
        self.left_out = sum(books.get(aside.place_of(n)[0], False) for n in names)

    def _tell(self, changed):
        if changed and self.on_changed:
            self.on_changed(changed)

    def busy(self):
        """The person's own git operation in progress here, as a short line,
        or None. Notes waits for it and never touches it."""
        if not self.gitdir:
            return None
        for name, what in BUSY_MARKERS:
            if os.path.exists(os.path.join(self.gitdir, name)):
                return "Waiting: %s is in progress in this repository" % what
        return None

    def status(self):
        remote = display_remote(self.remote_url()) if self.root else ""
        state = self.state
        message = self.error if state == "error" else MESSAGES.get(state, "")
        return {"state": state, "message": message, "when": self.when, "remote": remote,
                "error": self.error if state == "error" else None, "left_out": self.left_out,
                "passwords": self.passwords if state == "error" else None}

    def _fail(self, message, **extra):
        self.state = "error"
        self.error, self.passwords = message, extra.get("passwords")
        out = {"ok": False, "error": message}
        out.update(extra)
        return out

    def _settle(self):
        """The state after a good commit or pull."""
        waiting = self.busy()
        if waiting:
            self.state, self.error = "error", waiting
            return
        self.error = None
        if not self.remotes():
            self.state = "no-remote"
        else:
            self.state = "committed" if self.ahead() else ("pushed" if self.state == "pushed" else "idle")

    # -- commit --
    def _relpaths(self, paths):
        rel = []
        for path in paths or ():
            path = os.path.realpath(os.path.join(self.folder, path))
            r = os.path.relpath(path, os.path.realpath(self.root))
            if r == ".." or r.startswith(".." + os.sep) or os.path.isabs(r):
                continue                                # not in this repository
            if r not in rel:
                rel.append(r)
        return rel

    def commit(self, paths, message):
        """Commit the given notebook folders (or files), and nothing else:
        the person's own changes elsewhere in the repository, staged or not,
        stay as they were, and Notes' temporary files are never committed.
        Nothing changed is not an error."""
        if not self.root:
            return {"ok": True, "committed": False, "error": None}
        waiting = self._first()
        if waiting:
            return self._fail(waiting, committed=False)
        with self._at_work():
            return self._commit(paths, message)

    def _commit(self, paths, message):
        rel = self._relpaths(paths)
        if not rel:
            return {"ok": True, "committed": False, "error": None}
        rc, tracked, _err = self._git(["ls-files", "-z", "--"] + rel)
        known = set(tracked.split("\0")) if rc == 0 else set()
        there = [p for p in rel if os.path.lexists(os.path.join(self.root, p))
                 or any(k == p or k.startswith(p.rstrip("/") + "/") for k in known)]
        if there:
            for _again in range(3):     # (a page can be deleted just as git looks at it)
                rc, err = self._add(there)
                if rc == 0 or "No such file" not in err and "did not match" not in err:
                    break
                there = [p for p in there if os.path.lexists(os.path.join(self.root, p)) or p in known or
                         any(k.startswith(p.rstrip("/") + "/") for k in known)]
            if rc != 0:
                return self._fail(explain("commit", err), committed=False)
            if self._torn(there):       # a page was added just then: its file was looked for before it was there, the list after
                with self.files:
                    self._add(there)
        # (all of REL again: what was deleted may be in git's index as that already, when Notes was ended before the commit)
        spec = ["--"] + rel + list(TEMP_EXCLUDES)
        rc, out, err = self._git(["diff", "--cached", "--name-only", "--no-renames", "-z"] + spec)
        names = [n for n in out.split("\0") if n]
        # (one that was never committed and has been deleted since matches nothing any more: an error for `git commit`)
        rel = [p for p in rel if p == "." or any(n == p or n.startswith(p.rstrip("/") + "/") for n in names)]
        if rc == 0 and not (rel and names):
            return {"ok": True, "committed": False, "error": None}
        spec = ["--"] + rel + list(TEMP_EXCLUDES)
        rc, _out, err = self._git(["commit", "-q", "--no-verify", "--no-edit", "-m", message or "Notes"] + spec,
                                  timeout=MERGE_TIMEOUT, config=self._identity_config())
        if rc != 0:
            return self._fail(explain("commit", err), committed=False)
        self._look_left_out()
        self.state = "committed" if self.remotes() else "no-remote"
        self.error = None
        return {"ok": True, "committed": True, "error": None}

    # -- pull --
    def _changed(self, old, new):
        if not new or old == new:
            return []
        if old:
            rc, out, _err = self._git(["diff", "--name-only", "-z", old, new])
        else:
            rc, out, _err = self._git(["ls-tree", "-r", "--name-only", "-z", new])
        if rc != 0:
            return []
        return [os.path.join(self.root, p) for p in out.split("\0") if p]

    def _blob_json(self, blob):
        rc, out, _err = self._git(["cat-file", "blob", blob])
        try:
            data = json.loads(out) if rc == 0 else None
        except ValueError:
            return None
        return data if isinstance(data, dict) else None

    def pull(self):
        """Fetch and merge the server's changes (pages merged item by item);
        "changed" lists the files that changed here (absolute paths), so the
        app can read those notebooks again."""
        if not self.root:
            return {"ok": True, "changed": [], "error": None}
        waiting = self._first()
        if waiting:
            return self._fail(waiting, changed=[])
        with self._at_work():
            return self._pull()

    def _pull(self):
        self._commit_rest()             # also without a server, or when it cannot be reached
        remote, rbranch, _has_up = self._target()
        if not remote:
            self._settle()
            return {"ok": True, "changed": [], "error": None}
        url = display_remote(self._out(["remote", "get-url", remote]))
        rc, _out, err = self._git(["fetch", "-q", "--no-write-fetch-head", remote], timeout=NETWORK_TIMEOUT)
        if rc != 0:
            return self._fail(explain("pull", err, url), changed=[])
        ref = self._tracking_ref(remote, rbranch) if rbranch else None
        try:
            changed = self._merge(self._out(["rev-parse", ref + "^{commit}"])) if ref else []
        except aside.CannotMerge as e:
            self.aside.clear()
            return self._fail(str(e), changed=[], passwords=e.passwords)
        except OSError as e:
            self.aside.clear()
            return self._fail("Couldn't merge: %s" % (e.strerror or e), changed=[])
        self.when = time.time()
        self._settle()
        self._tell(changed)
        return {"ok": True, "changed": changed, "error": None}

    def _merge(self, theirs):
        """The commit THEIRS comes in. The files it brought or changed. The
        window goes on writing meanwhile, so what it has saved may have to be
        merged again; after some turns it waits."""
        mine = []
        for turn in range(MERGE_TURNS):
            with self.files if turn >= MERGE_TURNS // 2 else contextlib.nullcontext():
                self._commit_rest()
                if mine:                # (files of a notebook that has no list of pages: no more of them were known)
                    self._commit([os.path.join(self.root, p) for p in mine], "Notes")
                onto = self.head()
                if onto and self._git(["merge-base", "--is-ancestor", theirs, "HEAD"])[0] == 0:
                    return []
                plan = self.aside.prepare(onto, theirs)
                mine = self.aside.place(plan)
                if mine is None:
                    return [os.path.join(self.root, p) for p in sorted(plan.files)]
        raise aside.CannotMerge("Couldn't merge: something else writes in the notes, too")

    # -- push --
    def _others_unsent(self):
        """Paths outside the notes folder touched by commits not sent yet
        (the person's own work, which Notes must not publish)."""
        revs = self._unsent()
        if revs is None:
            return []
        rc, out, _err = self._git(["log", "--no-merges", "--format=", "--name-only", "-z"] + revs + ["--"])
        if rc != 0:
            return []
        inside = os.path.relpath(os.path.realpath(self.folder), os.path.realpath(self.root))
        prefix = "" if inside == "." else inside.rstrip("/") + "/"
        return sorted({p.strip("\n") for p in out.split("\0")
                       if p.strip("\n") and not p.strip("\n").startswith(prefix)})

    def push(self):
        """Send the commits to the server: first the upstream branch, or
        `push -u origin HEAD` when the branch tracks nothing yet (git then
        records the upstream in the repository's settings). A push the
        server turns down because it has newer commits is pulled (merged)
        and tried once more. Commits touching anything outside the notes
        folder are never pushed."""
        if not self.root:
            return {"ok": True, "pushed": False, "changed": [], "error": None}
        waiting = self._first()
        if waiting:
            return self._fail(waiting, pushed=False, changed=[])
        with self._at_work():
            return self._push()

    def _push(self):
        remote, rbranch, has_up = self._target()
        if not remote:
            if self.remotes():
                return self._fail("Couldn't push: the branch tracks no remote and there is no origin",
                                  pushed=False, changed=[])
            self.state, self.error = "no-remote", None
            return {"ok": True, "pushed": False, "changed": [], "error": None}
        if not self.branch():
            return self._fail("Couldn't push: the notes folder is not on a branch", pushed=False, changed=[])
        if not self.head() or (has_up and not self.ahead()):
            self.state, self.error = ("pushed" if self.state == "pushed" else "idle"), None
            return {"ok": True, "pushed": False, "changed": [], "error": None}
        if self._others_unsent():
            return self._fail("Not pushed: this branch has other commits not sent yet", pushed=False, changed=[])
        url = display_remote(self._out(["remote", "get-url", remote]))
        changed = []
        for attempt in (1, 2):
            if has_up:
                args = ["push", "--porcelain", remote, "HEAD:refs/heads/" + rbranch]
            else:
                args = ["push", "--porcelain", "-u", remote, "HEAD"]
            rc, out, err = self._git(args, timeout=NETWORK_TIMEOUT)
            if rc == 0:
                if not has_up:
                    self._out(["fetch", "-q", "--no-write-fetch-head", remote])  # tracking ref, cheap
                self.state, self.error, self.when = "pushed", None, time.time()
                return {"ok": True, "pushed": True, "changed": changed, "error": None}
            text = (out + "\n" + err).lower()
            rejected = ("[rejected]" in text or "cannot lock ref" in text or "non-fast-forward" in text or "fetch first" in text
                        or "! " in out and "rejected" in text)
            if attempt == 2 or not rejected:
                return self._fail(explain("push", err or out, url), pushed=False, changed=changed)
            pulled = self.pull()
            if not pulled["ok"]:
                return dict(pulled, pushed=False, changed=changed)
            changed = pulled["changed"]
        return self._fail("Couldn't push", pushed=False, changed=changed)


# ------------------------------------------------------------- the app's side --
class Syncer:
    """Git for the app: one worker thread runs the operations in order (never
    two git commands at once) and notify(status) is called on the GTK main
    thread with the status dict (Git.status() plus "changed": the files a
    merge just brought in, absolute paths, sent in a status of their own as
    soon as the merge is done; empty otherwise).

        saved(paths, message)   after a save: commit, push PUSH_DELAY s later
        push_now()              a notebook closed: push now
        pull()                  a notebook opened (or the app started)
        sync_now()              the Sync button: pull, then push
        close()                 the app is closing: returns at once
    """

    def __init__(self, folder, notify):
        from gi.repository import GLib
        self._glib = GLib
        self.folder = os.path.abspath(os.path.expanduser(folder))
        self.notify = notify
        self.git = Git(self.folder)
        self.status = {"state": "local", "message": MESSAGES["local"], "when": None, "remote": "",
                       "error": None, "changed": []}
        self.detached = None            # the push process close() started (for tests)
        self._timer = None
        self._ops = collections.deque()
        self._cond = threading.Condition()
        self._closing = False
        self._closed = False
        self._current = None
        self._thread = None
        if not self.git.is_repo:
            GLib.idle_add(self._deliver, dict(self.status))
            return
        self._before_anybody_writes()
        self._op_state = None
        self.git.on_changed = lambda changed: self._report(changed, state=self._op_state)
        self._thread = threading.Thread(target=self._work, name="kite-notes-git", daemon=True)
        self._thread.start()
        self._queue(("status",))

    @property
    def is_repo(self):
        return self.git.is_repo

    def _before_anybody_writes(self):
        """Notes was ended while git worked (and only then this takes a moment):
        a page can be missing just now, and would be begun anew, as if all on
        it had been rubbed out."""
        if self.git.cut.there():
            lock = RepoLock(self.git)
            try:
                if lock.acquire(timeout=0):
                    self.git.cut.finish(START_WAIT)
            except Exception as exc:    # noqa: BLE001  (the worker tries again, and says so)
                print("kite-notes: %s" % exc)
            finally:
                lock.close()

    # -- the worker --
    def _queue(self, op):
        with self._cond:
            if self._closing:
                return
            self._ops.append(op)
            self._cond.notify()

    def _work(self):
        lock = RepoLock(self.git)
        while True:
            with self._cond:
                self._current = None
                while not self._ops and not self._closing:
                    self._cond.wait()
                if self._closing:
                    lock.close()
                    return
                op = self._current = self._ops.popleft()
            lock.acquire()                  # one git user at a time, this app or the push it left behind
            try:
                self._do(op)
            except Exception as exc:         # noqa: BLE001 (a bug must not stop the worker)
                self.git.state, self.git.error = "error", "Couldn't sync: %s" % exc
                self._report()
            finally:
                lock.release()

    def _report(self, changed=(), state=None):
        status = self.git.status()
        if state:
            status["state"], status["message"] = state, MESSAGES[state]
        status["changed"] = list(changed)
        self._glib.idle_add(self._deliver, status)

    def _do(self, op):
        kind = op[0]
        if kind == "commit":
            self.git.commit(op[1], op[2])
            self._report()
        elif kind in ("pull", "push"):
            # files a merge brought in reach the window through on_changed,
            # at once, before a push is tried again
            self._op_state = "pulling" if kind == "pull" else "pushing"
            self._report(state=self._op_state)
            try:
                self.git.pull() if kind == "pull" else self.git.push()
            finally:
                self._op_state = None
            self._report()
        elif kind == "status":
            self.git.cut.finish()
            for left in glob.glob(glob.escape(self.folder) + "/.kite-notes-back-*"):    # (NotesWindow._whole_again, cut off)
                if time.time() - os.lstat(left).st_mtime > 86400:
                    shutil.rmtree(left, ignore_errors=True)
            self.git._settle()
            self._report()

    def _deliver(self, status):
        if self._closed:
            return False
        self.status = status
        self.notify(status)
        return False

    # -- the timer --
    def _cancel_timer(self):
        if self._timer is not None:
            self._glib.source_remove(self._timer)
            self._timer = None

    def _timer_fired(self):
        self._timer = None
        self._queue(("push",))
        return False

    def _start_timer(self):
        self._cancel_timer()
        delay = PUSH_DELAY
        if delay >= 1:
            self._timer = self._glib.timeout_add_seconds(int(delay), self._timer_fired)
        else:
            self._timer = self._glib.timeout_add(max(1, int(delay * 1000)), self._timer_fired)

    # -- what the app calls (main thread) --
    def saved(self, paths, message):
        if not self.git.is_repo or self._closing:
            return
        self._queue(("commit", list(paths), message))
        self._start_timer()

    def push_now(self):
        if not self.git.is_repo or self._closing:
            return
        self._cancel_timer()
        self._queue(("push",))

    def pull(self):
        if self.git.is_repo:
            self._queue(("pull",))

    def sync_now(self):
        if not self.git.is_repo or self._closing:
            return
        self._cancel_timer()
        self._queue(("pull",))
        self._queue(("push",))

    def close(self):
        """Stop at once: the worker ends after the git command it is running,
        and saves not committed yet are committed and pushed by a detached
        process (python3 -m kitenotes.sync push), so the window can close
        while that finishes."""
        if self._closing:
            return
        self._cancel_timer()
        with self._cond:
            self._closing = True
            pending = list(self._ops)
            if self._current is not None:
                # the worker may be about to start it: the push process
                # commits those paths too (a second commit finds nothing)
                pending.insert(0, self._current)
            self._ops.clear()
            self._cond.notify_all()
        self._closed = True
        if not self.git.is_repo:
            return
        paths, message = [], None
        for op in pending:
            if op[0] == "commit":
                paths += [p for p in op[1] if p not in paths]
                message = op[2]
        self.detached = spawn_push(self.folder, paths, message)


def spawn_push(folder, paths=(), message=None):
    """Start `python3 -m kitenotes.sync push FOLDER` in its own session, not
    waited for; it outlives the app."""
    args = [sys.executable or "python3", "-m", "kitenotes.sync", "push", folder]
    if paths:
        args += ["-m", message or "Notes", "--"] + list(paths)
    env = dict(os.environ)
    env["PYTHONPATH"] = LIB + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    try:
        return subprocess.Popen(args, env=env, cwd="/", stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, start_new_session=True, close_fds=True)
    except OSError:
        return None


# ------------------------------------------------------------- command line --
class RepoLock:
    """Notes' own lock on a repository (an flock on .git/kite-notes.lock), so
    the app's worker and a push process it left behind never run git at the
    same time. The lock goes with the process: a crash cannot leave it held."""

    def __init__(self, git):
        self.fd = None
        gitdir = git._out(["rev-parse", "--absolute-git-dir"]) if git.root else ""
        if gitdir:
            try:
                self.fd = os.open(os.path.join(gitdir, "kite-notes.lock"), os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
            except OSError:
                self.fd = None

    def acquire(self, timeout=None):
        """Wait for the lock (for ever, or timeout seconds); True when held."""
        if self.fd is None:
            return True
        if timeout is None:
            fcntl.flock(self.fd, fcntl.LOCK_EX)
            return True
        end = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return True
            except OSError:
                if time.monotonic() >= end:
                    return False
                time.sleep(0.2)

    def release(self):
        if self.fd is not None:
            fcntl.flock(self.fd, fcntl.LOCK_UN)

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None


def _wait_for_lock(git):
    """The app's worker may still be finishing: wait for Notes' own lock,
    then for any git command still holding the index (one the app started
    just before it quit: Cut waits for that). None: it works on and on."""
    lock = RepoLock(git)
    if not lock.acquire(timeout=LOCK_WAIT + 2 * NETWORK_TIMEOUT):
        return None                     # (what is not committed, the next pull commits)
    if git.cut and git.cut.there():
        return lock
    gitdir = git._out(["rev-parse", "--absolute-git-dir"])
    index = os.path.join(gitdir, "index.lock") if gitdir else None
    end = time.monotonic() + LOCK_WAIT
    while index and os.path.exists(index) and time.monotonic() < end:
        time.sleep(0.2)
    return lock


def main(argv):
    usage = "usage: python3 -m kitenotes.sync push|pull|status FOLDER [-m MESSAGE] [-- PATH...]\n"
    if len(argv) < 3 or argv[1] not in ("push", "pull", "status"):
        sys.stderr.write(usage)
        return 2
    action, folder, rest = argv[1], argv[2], argv[3:]
    message, paths = None, []
    while rest:
        if rest[0] == "-m" and len(rest) > 1:
            message, rest = rest[1], rest[2:]
        elif rest[0] == "--":
            paths += rest[1:]
            rest = []
        else:
            paths.append(rest[0])
            rest = rest[1:]
    git = Git(folder)
    if not git.is_repo:
        print(MESSAGES["local"])
        return 0
    if action == "status":
        git._settle()
        st = git.status()
        print("%s%s" % (st["message"], " (%s)" % st["remote"] if st["remote"] else ""))
        return 0
    lock = _wait_for_lock(git)          # held until this process ends
    if lock is None:
        print("Waiting: Notes is still busy with git in this folder")
        return 1
    if paths:
        res = git.commit(paths, message or "Notes")
        if not res["ok"]:
            print(res["error"])
            return 1
    res = git.pull() if action == "pull" else git.push()
    st = git.status()
    print(res["error"] if not res["ok"] else st["message"])
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
