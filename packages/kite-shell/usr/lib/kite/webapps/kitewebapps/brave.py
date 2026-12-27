"""The browser behind the web apps: Brave, or another Chromium when that is
what is installed. Its command lines for each profile, which of its processes
run, and the first settings of a further profile.

The profile "Default" is the person's own Brave. It is started as they would
start it, nothing about it is changed, and of its files one thing is read:
which of its persons was used last. A further profile is a folder of its own,
a second Brave beside it.
"""
import json
import os
import re
import shutil
import signal
import time

from . import pipe, store

BROWSERS = ("brave-browser-stable", "brave-browser", "chromium", "google-chrome-stable", "google-chrome",
            "microsoft-edge-stable", "vivaldi-stable")
CACHE_SIZE = 100 << 20
COMMON = ("--no-first-run", "--no-default-browser-check")
# to ask it who it is, in an empty folder: no window, no sound, nothing it might like to do on the side
HIDDEN = ("--headless=new", "--remote-debugging-pipe", "--mute-audio", "--disable-extensions", "--disable-sync",
          "--disable-component-update", "--disable-background-networking", "--disable-gpu", "--no-pings")
PROC = os.environ.get("KITE_PROC", "/proc")
MAINS = ("brave", "chromium", "chrome", "msedge", "vivaldi-bin")
PLACES = {"brave": ("BraveSoftware", "Brave-Browser"), "chromium": ("chromium",), "google": ("google-chrome",),
          "microsoft": ("microsoft-edge",), "vivaldi": ("vivaldi",)}
HINTS = ("architecture", "bitness", "model", "platformVersion", "uaFullVersion", "fullVersionList", "wow64", "formFactors")


def find(which=shutil.which):
    """The browser's command, or None."""
    names = (os.environ["KITE_WEBAPPS_BROWSER"],) if os.environ.get("KITE_WEBAPPS_BROWSER") else BROWSERS
    return next((path for path in map(which, names) if path), None)


def home(browser=None):
    """Where the person's own Brave has its folder."""
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    kind = os.path.basename(browser or find() or "brave").split("-")[0]
    return os.path.join(base, *PLACES.get(kind, PLACES["brave"]))


def prefix(browser=None):
    """How the app ids of its windows begin."""
    kind = os.path.basename(browser or find() or "brave").split("-")[0]
    return {"google": "chrome", "microsoft": "msedge"}.get(kind, kind if kind in PLACES else "brave")


def elsewhere():
    """Is there a Brave that web apps cannot use, as it is shut into a sandbox of its own (Flatpak, Snap)?"""
    base = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return any(map(os.path.exists, ("/var/lib/flatpak/app/com.brave.Browser", os.path.join(base, "flatpak/app/com.brave.Browser"), "/snap/bin/brave")))


def is_in_use(app):
    """Is the app's person the one that the person's own Brave was used as last? A window of another one would make that one
    the one links open with from then on. (A further profile has one only.)"""
    return app["profile"] != store.DEFAULT or app["brave"] == person_in_use()


def several():
    """Has the person's own Brave more than one person? By the folders it has for them."""
    try:
        return sum(n == "Default" or n.startswith("Profile ") for n in os.listdir(home())) > 1
    except OSError:
        return False


def person_in_use():
    """The folder of the person that was used last in the person's own Brave ("Default", mostly; it has several for a
    family). The only thing that is read of Brave's."""
    try:
        with open(os.path.join(home(), "Local State"), encoding="utf-8") as f:
            name = json.load(f)["profile"]["last_used"]
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return "Default"
    return name if isinstance(name, str) and store.FOLDER.fullmatch(name) else "Default"


def command(browser, profile, person="Default", *more):
    """Brave in PROFILE (a store's id). PERSON: within the person's own Brave, always said, as somebody with two would
    be signed in now here, now there."""
    if profile == store.DEFAULT:
        return [browser, "--profile-directory=" + person, *more]
    return [browser, "--user-data-dir=" + store.profile_dir(profile), "--profile-directory=" + store.profile_folder(profile),
            "--disk-cache-dir=" + store.cache_dir(profile), "--disk-cache-size=%d" % CACHE_SIZE, *COMMON, *more]


def window_command(browser, app, url=None):
    return command(browser, app["profile"], app["brave"], "--app=" + (url or app["url"]))


# -------------------------------------------------------- its processes --
def main_of(folder):
    """The pid of the browser that has FOLDER, a further profile's, or 0: its own note of that."""
    try:
        pid = int(os.readlink(os.path.join(folder, "SingletonLock")).rsplit("-", 1)[1])
        with open(os.path.join(PROC, str(pid), "cmdline"), "rb") as f:
            return pid if os.fsencode("--user-data-dir=" + folder) in f.read() else 0
    except (OSError, ValueError, IndexError):
        return 0


def ended_in_order(profile, pid):
    """Did the browser PID of PROFILE, which has gone, put its things away? One that crashed, was killed or ran out of
    memory leaves its lock behind, a link that names it."""
    folder = home() if profile == store.DEFAULT else store.profile_dir(profile)
    try:
        return not os.readlink(os.path.join(folder, "SingletonLock")).endswith("-%d" % pid)
    except OSError:
        return True


def processes(profile):
    """{pid: is it the main one} of the Brave that has PROFILE; {} when it does not run. /proc is read once (some ms)."""
    found, mine = {}, os.getuid()
    folder = None if profile == store.DEFAULT else store.profile_dir(profile)
    try:
        names = os.listdir(PROC)
    except OSError:
        return {}
    for name in names:
        if not name.isdigit():
            continue
        try:
            if os.stat(os.path.join(PROC, name)).st_uid != mine:
                continue
            with open(os.path.join(PROC, name, "cmdline"), "rb") as f:
                words = f.read(65536).replace(b"\0", b" ").decode("utf-8", "replace")
        except OSError:
            continue
        if os.path.basename(words.split(" ", 1)[0]) not in MAINS:
            continue
        there = re.search(r" --user-data-dir=(.*?)(?= --|\s*$)", words)
        if (there.group(1).strip() if there else None) == folder:
            found[int(name)] = " --type=" not in words
    return found if any(found.values()) else {}


def renderers(profile):
    """{pid: seconds of processor} of the processes that hold the pages of the Brave of PROFILE."""
    found = {}
    for pid, main in processes(profile).items():
        try:
            with open(os.path.join(PROC, str(pid), "cmdline"), "rb") as f:
                if main or b"--type=renderer" not in f.read(65536):
                    continue
            with open(os.path.join(PROC, str(pid), "stat")) as f:
                found[pid] = sum(map(int, f.read().rsplit(")", 1)[1].split()[11:13])) / os.sysconf("SC_CLK_TCK")
        except (OSError, ValueError, IndexError):
            pass
    return found


WORKED = 0.05                   # s: more than an empty one does
YOUNG = 0.5                     # s of processor: a process that has used less until now has no page yet


def page_of(before, after):
    """Which process has the page of a window that opened between BEFORE and AFTER (renderers()): the one that has worked
    most since, of those that had no page then. Brave keeps an empty one ready, gives it to the next page and makes a new
    one, so the newest is not it. 0: not known."""
    worked = {p: used - before.get(p, 0) for p, used in after.items()}
    fresh = [p for p in worked if before.get(p, 0) < YOUNG]
    return max(fresh or worked, key=worked.get, default=0)


def page_after(before, first, second):
    """page_of() with two looks, FIRST some 3 s after the window came and SECOND some 8 s: (pid, has it ended). What had
    worked at the first is the page, whatever a tab does that somebody opens in between; the second is for a slow start."""
    # (a tab opened in the first seconds may work more: it has a process made since, the page mostly the one kept ready)
    kept = {p: used for p, used in first.items() if before.get(p, YOUNG) < YOUNG and used - before[p] >= WORKED}
    page = page_of(before, kept or first)
    if page and first[page] - before.get(page, 0) >= WORKED:
        return (page, False) if page in second else (0, True)
    return page_of(before, {p: used for p, used in second.items() if p in first} or second), False


# ------------------------------------------------------- a further one --
def _merge(into, what):
    for key, value in what.items():
        if isinstance(value, dict) and isinstance(into.get(key), dict):
            _merge(into[key], value)
        else:
            into[key] = value
    return into


def origin(url):
    """"https://chat.example.org:443,*": how Chromium writes down whom a permission is for."""
    from urllib.parse import urlsplit
    parts = urlsplit(url)
    host = parts.hostname or ""
    return "%s://%s:%d,*" % (parts.scheme, "[%s]" % host if ":" in host else host,
                             parts.port or (443 if parts.scheme == "https" else 80))


def prepare(profile):
    """A further profile's folder, before a start. What is set is set once, when it is new: from then on it is the
    person's, who has its settings in "Open in Brave"."""
    if profile == store.DEFAULT:
        return
    one, top = store.profile(profile), store.profile_dir(profile)
    os.makedirs(top, mode=0o700, exist_ok=True)
    os.chmod(top, 0o700)
    os.makedirs(store.cache_dir(profile), mode=0o700, exist_ok=True)
    if one and one["old"]:
        _end_old(profile)
    if not main_of(top):                        # a computer that was renamed meanwhile: Brave would ask instead of starting
        for name in ("SingletonLock", "SingletonCookie", "SingletonSocket"):
            try:
                os.unlink(os.path.join(top, name))
            except OSError:
                pass
    if os.path.exists(os.path.join(top, "Local State")):
        permit(profile)
        return
    # it ends with its last window, and one person with three profiles is not three people to Brave's counting
    _set(os.path.join(top, "Local State"), {
        "background_mode": {"enabled": False},
        "brave": {"p3a": {"enabled": False, "notice_acknowledged": True}, "stats": {"reporting_enabled": False}}})
    _set(os.path.join(top, store.profile_folder(profile), "Preferences"), {
        "profile": {"name": one["name"] if one else ""}, "browser": {"has_seen_welcome_page": True}})
    permit(profile)


def permit(profile):
    """The sites of the apps in a further profile may send messages: its folder is KiteOS's own, so nobody need be asked
    there, as in 2026.12.24. Written while its Brave does not run (it would write over it), and only for a site that has no
    entry yet: what a person has chosen in Brave stays. The app's record says that it is so (store.may_send()); one that
    said so before may have lost it since (the profile was cleared, a permission had an end)."""
    apps = store.in_profile(profile) if profile != store.DEFAULT else []
    if not apps or main_of(store.profile_dir(profile)):
        return
    path = os.path.join(store.profile_dir(profile), store.profile_folder(profile), "Preferences")
    have = store.read_json(path)
    for key in ("profile", "content_settings", "exceptions", "notifications"):
        have = have.get(key) if isinstance(have.get(key), dict) else {}
    new = {origin(a["url"]): {"setting": 1} for a in apps if origin(a["url"]) not in have}
    if new:
        _set(path, {"profile": {"content_settings": {"exceptions": {"notifications": new}}}})
    for app in apps:
        if not store.may_send(app):
            store.change(app["id"], allowed=store.where(app))


def _set(path, wanted):
    try:
        store.write(path, json.dumps(_merge(store.read_json(path), wanted), ensure_ascii=False, separators=(",", ":")))
    except (OSError, UnicodeEncodeError):
        pass                                    # it starts with what it has


def end(profile, patience=8.0):
    """The browser of a further profile ends, in order. False when it does not (a page asks whether to leave it). What was
    connected in it may be so again soon ("again": it was not that somebody wanted quiet)."""
    top = store.profile_dir(profile)
    end_by, asked = time.monotonic() + patience, 0
    while time.monotonic() < end_by:
        pid = main_of(top)
        if not pid:
            return True
        if pid != asked:
            asked = pid
            try:
                store.write(os.path.join(store.run_dir(), "%d.ended" % pid), "again")        # (no crash: kiteshell/webapps.py)
            except OSError:
                pass
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
        time.sleep(0.1)
    return False


def migrate():
    """What 2026.12.24 made, see store.migrate(). It forbade the site of an app without notifications to send any, in the
    profile; that is the app's switch alone now, so the site may again."""
    for app in filter(None, map(store.load, store.migrate())):
        top = store.profile_dir(app["profile"])
        path = os.path.join(top, store.profile_folder(app["profile"]), "Preferences")
        if not app["notifications"] and os.path.exists(path) and not main_of(top):
            _set(path, {"profile": {"content_settings": {"exceptions": {"notifications": {origin(app["url"]): {"setting": 1}}}}}})


def _end_old(ident, patience=6.0):
    """2026.12.24 looked into its apps without a window; one that still does, until the next sign-in, has the folder."""
    try:
        with open(os.path.join(store.run_dir(), ident + ".lock")) as f:
            who, pid = f.read(100).split()
        with open("/proc/%d/cmdline" % int(pid), "rb") as f:
            words = f.read().split(b"\0")
        if who not in ("check", "stay") or ident.encode() not in words or not any(w.endswith(b"kite-webapp") for w in words):
            return
        os.kill(int(pid), signal.SIGTERM)
    except (OSError, ValueError):
        return
    end = time.monotonic() + patience
    while main_of(store.profile_dir(ident)) and time.monotonic() < end:
        time.sleep(0.1)


# ------------------------------------------------- who it says it is --
def _stamp(browser):
    try:
        st = os.stat(os.path.realpath(browser))
        real = "/opt/brave.com/brave/brave"
        more = os.stat(real).st_mtime_ns if "brave" in os.path.basename(browser) and os.path.exists(real) else 0
        return "%s %d %d" % (browser, st.st_mtime_ns, more)
    except OSError:
        return browser


def learn(browser, start=pipe.Browser):
    """{"agent": the user agent of its windows, "hints": the client hints'}: asked of the browser itself, once for each
    version of it (half a second)."""
    path = os.path.join(store.cache_dir(), "browser.json")
    known = store.read_json(path)
    if known.get("stamp") == _stamp(browser) and isinstance(known.get("agent"), str):
        return known
    import tempfile
    with tempfile.TemporaryDirectory(prefix="kite-webapps-", ignore_cleanup_errors=True) as folder:
        b = start([browser, "--user-data-dir=" + folder, *COMMON, *HIDDEN, "--password-store=basic", "about:blank"])
        try:
            agent = str(b.ask("Browser.getVersion", timeout=30).get("userAgent") or "").replace("HeadlessChrome", "Chrome")
            target = b.ask("Target.createTarget", url="chrome://version").get("targetId")
            session = b.ask("Target.attachToTarget", targetId=target, flatten=True).get("sessionId")
            hints = {}
            for _again in range(80):            # (a busy computer: the page is not there yet)
                answer = b.ask("Runtime.evaluate", session=session, awaitPromise=True, returnByValue=True,
                               expression="navigator.userAgentData ? navigator.userAgentData.getHighEntropyValues(%s) : null"
                               % json.dumps(HINTS))
                hints = (answer.get("result") or {}).get("value") or {}
                if hints:
                    break
                b.step(0.1)
        finally:
            b.close()
    if hints:
        hints = {"brands": hints.get("brands") or [], "fullVersionList": hints.get("fullVersionList") or [],
                 "fullVersion": hints.get("uaFullVersion") or "", "platform": hints.get("platform") or "Linux",
                 "platformVersion": hints.get("platformVersion") or "", "architecture": hints.get("architecture") or "",
                 "model": hints.get("model") or "", "mobile": bool(hints.get("mobile")),
                 "bitness": hints.get("bitness") or "", "wow64": bool(hints.get("wow64")),
                 "formFactors": hints.get("formFactors") or []}
    known = {"stamp": _stamp(browser), "agent": agent, "hints": hints}
    if agent and hints:
        store.write(path, json.dumps(known) + "\n")
    return known
