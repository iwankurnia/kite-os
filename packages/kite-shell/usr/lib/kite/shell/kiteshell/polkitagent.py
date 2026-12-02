"""The password prompt for system changes (a polkit authentication agent).
Part of kite-shell.

When an app asks for something only an administrator may do (Settings
changing the time zone, `pkexec`, Task Manager's "Run as administrator", a
network for every user of the computer), polkit asks the session's agent to
check that it is really an administrator at the keyboard. In KiteOS 1.x that
was MATE's agent (MATE's title, wording and icon, A1-20). This module is
KiteOS's own, in the shell process (no extra process in memory):

* it registers with polkitd for the session (`RegisterAuthenticationAgent`,
  object /org/kiteos/PolicyKit1/AuthenticationAgent), again whenever polkitd
  starts again (an upgrade restarts it);
* a request shows a card in the middle of the main screen over a dimmed
  desktop (sysdialog, layer-shell namespace `kite-dialog`, the keyboard is
  the card's while it is open): the asking app's icon and a plain heading
  ("Settings wants to change the time zone"), who may allow it (a list when
  several administrators can), the password with a show-password eye, and
  Allow / Cancel. Enter allows, Escape cancels; a click beside the card does
  nothing (a misplaced click must not answer a system question);
* a finger or a face (Settings > Sign-in options puts pam_fprintd or Howdy
  into /etc/pam.d/polkit-1) is offered in the same card while PAM waits for
  it, in the lock screen's words (kitelock.signin);
* a wrong password: "That password isn't right", the field turns red, the
  card shakes once, and a new try starts at once;
* the password goes to polkit's own helper (polkit-agent-helper-1, root,
  through PolkitAgent.Session); this process never checks it or keeps it.

Fails safe: if the shell crashes with a card open, its bus connection is
gone, polkitd drops the agent and the request is refused (nothing is allowed
without an answer); kite-shell-guard starts the shell again and the agent
registers anew. Calls on the agent's object from anyone but polkitd are
refused.

Costs nothing while idle: one object on the system bus and a watch on
polkitd's bus name; nothing runs until polkit asks.

    python3 -m kiteshell.polkitagent        this part alone (for tests)
"""
import grp
import os
import pwd
import re
import sys

from gi.repository import Gio, GLib

POLKIT = "org.freedesktop.PolicyKit1"
AGENT_PATH = "/org/kiteos/PolicyKit1/AuthenticationAgent"
AGENT_IFACE = "org.freedesktop.PolicyKit1.AuthenticationAgent"
ERR_CANCELLED = "org.freedesktop.PolicyKit1.Error.Cancelled"
ERR_FAILED = "org.freedesktop.PolicyKit1.Error.Failed"
STYLE = "polkitagent.css"

WRONG = "That password isn't right"
GENERIC = "make changes to this computer"

INTROSPECTION = """
<node>
  <interface name="org.freedesktop.PolicyKit1.AuthenticationAgent">
    <method name="BeginAuthentication">
      <arg type="s" name="action_id" direction="in"/>
      <arg type="s" name="message" direction="in"/>
      <arg type="s" name="icon_name" direction="in"/>
      <arg type="a{ss}" name="details" direction="in"/>
      <arg type="s" name="cookie" direction="in"/>
      <arg type="a(sa{sv})" name="identities" direction="in"/>
    </method>
    <method name="CancelAuthentication">
      <arg type="s" name="cookie" direction="in"/>
    </method>
  </interface>
</node>
"""


def log(text):
    print("kiteshell.polkitagent: %s" % text, flush=True)


# ---------------------------------------------------------------- logic (no GTK, no polkit)

# What an action does, in the words after "... wants to". Exact ids first;
# an entry ending in "." covers every action under it. Most apps' own
# messages are turned into words by phrase() when an id is not here.
ACTIONS = {
    "org.freedesktop.timedate1.set-time": "change the date and time",
    "org.freedesktop.timedate1.set-timezone": "change the time zone",
    "org.freedesktop.timedate1.set-ntp": "change how the time is set",
    "org.freedesktop.timedate1.set-local-rtc": "change how the computer's clock keeps time",
    "org.freedesktop.hostname1.": "change the computer's name",
    "org.freedesktop.locale1.set-locale": "change the language and region for everyone",
    "org.freedesktop.locale1.set-keyboard": "change the keyboard layout for everyone",
    "org.freedesktop.locale1.": "change the language and keyboard for everyone",
    "org.freedesktop.NetworkManager.settings.modify.system": "change a network for everyone on this computer",
    "org.freedesktop.NetworkManager.settings.modify.own": "change your network settings",
    "org.freedesktop.NetworkManager.settings.modify.hostname": "change the computer's name",
    "org.freedesktop.NetworkManager.settings.modify.global-dns": "change the DNS settings",
    "org.freedesktop.NetworkManager.network-control": "change the network connection",
    "org.freedesktop.NetworkManager.wifi.share.protected": "share a Wi-Fi network",
    "org.freedesktop.NetworkManager.wifi.share.open": "share a Wi-Fi network",
    "org.freedesktop.NetworkManager.enable-disable-": "turn networking on or off",
    "org.freedesktop.NetworkManager.": "change the network settings",
    "org.freedesktop.login1.reboot": "restart the computer",
    "org.freedesktop.login1.reboot-multiple-sessions": "restart the computer while others are signed in",
    "org.freedesktop.login1.reboot-ignore-inhibit": "restart the computer although an app asked to wait",
    "org.freedesktop.login1.power-off": "shut down the computer",
    "org.freedesktop.login1.power-off-multiple-sessions": "shut down the computer while others are signed in",
    "org.freedesktop.login1.power-off-ignore-inhibit": "shut down the computer although an app asked to wait",
    "org.freedesktop.login1.suspend": "put the computer to sleep",
    "org.freedesktop.login1.suspend-multiple-sessions": "put the computer to sleep while others are signed in",
    "org.freedesktop.login1.suspend-ignore-inhibit": "put the computer to sleep although an app asked to wait",
    "org.freedesktop.login1.hibernate": "hibernate the computer",
    "org.freedesktop.login1.hibernate-multiple-sessions": "hibernate the computer while others are signed in",
    "org.freedesktop.login1.hibernate-ignore-inhibit": "hibernate the computer although an app asked to wait",
    "org.freedesktop.login1.set-reboot-to-firmware-setup": "restart into the firmware settings",
    "org.freedesktop.udisks2.filesystem-mount": "open a drive",
    "org.freedesktop.udisks2.filesystem-mount-system": "open a drive of the system",
    "org.freedesktop.udisks2.filesystem-mount-other-seat": "open a drive",
    "org.freedesktop.udisks2.encrypted-unlock": "unlock an encrypted drive",
    "org.freedesktop.udisks2.encrypted-unlock-system": "unlock an encrypted drive of the system",
    "org.freedesktop.udisks2.eject-media": "eject a drive",
    "org.freedesktop.udisks2.power-off-drive": "switch off a drive",
    "org.freedesktop.udisks2.modify-device": "change a drive",
    "org.freedesktop.udisks2.modify-device-system": "change a drive of the system",
    "org.freedesktop.udisks2.": "change a drive",
    "org.freedesktop.accounts.user-administration": "change the accounts on this computer",
    "org.freedesktop.accounts.change-own-user-data": "change your account details",
    "org.freedesktop.accounts.change-own-password": "change your password",
    "org.freedesktop.accounts.set-login-option": "change the sign-in options",
    "org.freedesktop.accounts.": "change the accounts on this computer",
    "org.freedesktop.packagekit.": "install or remove software",
    "org.freedesktop.fwupd.": "update the firmware",
    "org.freedesktop.systemd1.manage-units": "start or stop a system service",
    "org.freedesktop.systemd1.manage-unit-files": "change the system services",
    "org.freedesktop.systemd1.reload-daemon": "reload the system services",
    "org.freedesktop.systemd1.": "change the system services",
    "org.freedesktop.ModemManager1.": "use the mobile broadband modem",
    "org.freedesktop.bolt.": "allow a Thunderbolt device",
    "org.opensuse.cupspkhelper.mechanism.": "change the printer settings",
    "org.bluez.": "change the Bluetooth settings",
    "org.kiteos.power": "change the power mode",
    "org.kiteos.drivers": "install drivers and firmware",
    "org.kiteos.graphics": "change the graphics driver",
    "org.kiteos.signin": "change how you sign in",
    "org.kiteos.face": "set up face sign-in",
    "org.kiteos.login-theme": "change the sign-in screen background",
    "org.kiteos.tasks": "run as an administrator",
}

# "Changing the graphics driver needs your password" -> "change the ..."
GERUNDS = {
    "adding": "add", "allowing": "allow", "changing": "change", "configuring": "configure",
    "connecting": "connect", "creating": "create", "deleting": "delete", "disabling": "turn off",
    "enabling": "turn on", "installing": "install", "managing": "manage", "modifying": "change",
    "mounting": "open", "removing": "remove", "resetting": "reset", "running": "run",
    "setting": "set", "starting": "start", "stopping": "stop", "unlocking": "unlock",
    "updating": "update", "upgrading": "upgrade", "using": "use", "writing": "write",
}

_LEADS = re.compile(
    r"^(?:authentication|an? (?:administrator'?s? )?password|privileges?|your password|authori[sz]ation)"
    r"\s+(?:(?:is|are)\s+)?(?:required|needed|necessary)\s+(?:in order\s+)?to\s+(.+)$", re.I)
_NEEDS = re.compile(r"^(\w+ing)\s+(.+?)\s+(?:needs|requires)\s+(?:your|an administrator'?s?|a)\s+password$", re.I)
_PROGRAM = re.compile(r"[`'\"]([^`'\"]+)['`\"]")
_SUPER = re.compile(r"\bas (?:the )?super ?user\b|\bas root\b", re.I)


def _action_phrase(action_id):
    if not action_id:
        return None
    if action_id in ACTIONS:
        return ACTIONS[action_id]
    best = None
    for key, words in ACTIONS.items():
        if key.endswith((".", "-")) and action_id.startswith(key) and (best is None or len(key) > len(best[0])):
            best = (key, words)
    return best[1] if best else None


def _lower_first(text):
    """Lower-case the first word unless it is a name or an abbreviation."""
    if not text:
        return text
    first = text.split(" ", 1)[0]
    if len(first) > 1 and (first.isupper() or any(c.isupper() for c in first[1:])):
        return text
    return text[0].lower() + text[1:]


def message_phrase(message):
    """The words after "wants to" from a policy's message, or None when the
    message is not one of the usual shapes."""
    text = " ".join((message or "").split()).rstrip(".!")
    if not text:
        return None
    m = _LEADS.match(text)
    if m:
        words = m.group(1)
    else:
        m = _NEEDS.match(text)
        if not m or m.group(1).lower() not in GERUNDS:
            return None
        words = GERUNDS[m.group(1).lower()] + " " + m.group(2)
    words = _SUPER.sub("as an administrator", words)
    return _lower_first(words.strip())


def program_of(message, details=None):
    """The program pkexec runs: its `program` detail, or the quoted path in
    polkit's message ("... to run `/usr/bin/foo' as the super user")."""
    details = details or {}
    prog = details.get("program") or ""
    if not prog:
        m = _PROGRAM.search(message or "")
        prog = m.group(1) if m else ""
    return prog


def phrase(action_id, message, details=None, name_of=None):
    """What the request is for, as words after "wants to". NAME_OF maps a
    program's path to an app's name (the .desktop files) for pkexec."""
    if action_id == "org.freedesktop.policykit.exec":
        prog = program_of(message, details)
        if prog:
            shown = (name_of(prog) if name_of else None) or os.path.basename(prog.split()[0])
            return "run %s as an administrator" % shown
        return "run a program as an administrator"
    return _action_phrase(action_id) or message_phrase(message) or GENERIC


def heading(app_name, words):
    """"Settings wants to change the time zone"."""
    who = app_name or "An app"
    return "%s wants to %s" % (who, words or GENERIC)


# ---- who is asking ----

# Programs that only pass a request on: the app is further up.
PASS_ON = {"sh", "bash", "dash", "zsh", "fish", "ksh", "sudo", "pkexec", "timeout", "env", "nohup",
           "setsid", "nice", "ionice", "flock", "xargs", "script", "stdbuf", "chrt", "taskset",
           "python3", "python", "perl", "kite-shell-action", "gdbus", "dbus-send", "xdg-open", "gio"}
# Where the climb stops: the session itself, nobody in particular.
SESSION = {"systemd", "init", "kite-session", "kite-autostart", "kite-shell-guard", "wayfire",
           "dbus-daemon", "dbus-run-session", "greetd", "cage", "login", "sshd", "docker-init"}
# Names for KiteOS's own programs (their .desktop files say the same).
KNOWN = {
    "kite-settings": ("Settings", "preferences-system"),
    "kite-shell": ("KiteOS", "kite-start"),
    "kite-start": ("Start", "kite-start"),
    "kite-tasks": ("Task Manager", "kite-tasks"),
    "kite-app-centre": ("App Centre", "kite-app-centre"),
    "kite-drivers": ("Drivers", "preferences-system"),
    "kite-files": ("Files", "system-file-manager"),
    "kite-terminal": ("Terminal", "utilities-terminal"),
    "kite-text": ("Text Editor", "accessories-text-editor"),
    "kite-update": ("KiteOS Update", "system-software-update"),
    "kite-apphost": ("KiteOS apps", "kite-start"),
}
# One process serving several apps (Files, Text Editor, Settings ...): the app
# that asks is the one of its windows that has the focus.
HOSTS = {"kite-apphost"}


def program_name(argv):
    """The program an argv runs: a script's name for an interpreter."""
    if not argv:
        return ""
    name = os.path.basename(argv[0])
    if re.match(r"^(python[0-9.]*|perl|sh|bash|dash)$", name):
        if "-c" in argv[1:] or "-e" in argv[1:]:
            return name                     # a command line, not a script: look further up
        for arg in argv[1:]:
            if arg.startswith("-"):
                continue
            return os.path.basename(arg)
    return name


def read_chain(pid, proc="/proc", depth=10):
    """[argv, ...] of PID and its parents, nearest first."""
    chain = []
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return chain
    while pid > 1 and len(chain) < depth:
        try:
            with open(os.path.join(proc, str(pid), "cmdline"), "rb") as f:
                argv = [a.decode("utf-8", "replace") for a in f.read().split(b"\0") if a]
            with open(os.path.join(proc, str(pid), "stat"), encoding="utf-8", errors="replace") as f:
                stat = f.read()
            ppid = int(stat[stat.rindex(")") + 2:].split()[1])
        except (OSError, ValueError, IndexError):
            break
        chain.append(argv)
        pid = ppid
    return chain


def desktop_index(dirs):
    """{program basename: (Name, Icon)} from the .desktop files in DIRS'
    applications folders; the first folder wins."""
    index = {}
    for d in dirs:
        folder = os.path.join(d, "applications")
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        for fname in names:
            if not fname.endswith(".desktop"):
                continue
            keys, inside = {}, False
            try:
                with open(os.path.join(folder, fname), encoding="utf-8", errors="replace") as f:
                    for line in f:
                        line = line.strip()
                        if line.startswith("["):
                            if inside:
                                break
                            inside = line == "[Desktop Entry]"
                        elif inside and "=" in line:
                            k, v = line.split("=", 1)
                            keys.setdefault(k.strip(), v.strip())
            except OSError:
                continue
            exec_ = keys.get("Exec", "").split()
            if not exec_ or not keys.get("Name"):
                continue
            argv = exec_[1:] if os.path.basename(exec_[0]) == "env" else exec_
            argv = [a for a in argv if "=" not in a or a.startswith("/")]
            prog = program_name(argv)
            if prog and prog not in index:
                index[prog] = (keys["Name"], keys.get("Icon", ""))
    return index


def data_dirs():
    home = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    system = (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
    return [home] + [d for d in system if d]


SHELLS = {"sh", "bash", "dash", "zsh", "fish", "ksh"}


def _shown(argv):
    if re.match(r"^(python[0-9.]*|perl|sh|bash|dash)$", os.path.basename(argv[0])):
        return [a for a in argv[1:] if not a.startswith("-")] or argv
    return argv


def app_from_chain(chain, index, host_app=None):
    """{"name", "icon", "program"} of the app behind a request: the first
    program in CHAIN (nearest first) that is not a shell or a helper. A
    command-line tool typed in a terminal (nmcli, pkexec's program) is put
    down to the terminal app it was typed in. Name None when only the
    session itself is found. HOST_APP() gives the app id of the focused
    window when the request comes from kite-apphost (None: not known)."""
    found = None
    shell_seen = False
    for argv in chain:
        prog = program_name(argv)
        if not prog:
            continue
        if prog in SESSION:
            break
        if prog in SHELLS:
            shell_seen = True
        if prog in PASS_ON:
            continue
        if prog in HOSTS and host_app is not None:
            hosted = host_app()
            if hosted and (hosted in KNOWN or hosted in index):
                prog, argv = hosted, [hosted]
        name, icon = KNOWN.get(prog) or index.get(prog) or (None, "")
        if found is None:
            found = dict(name=name, icon=icon, program=" ".join(_shown(argv)))
            if name is not None:
                return found
            shell_seen = False
            continue
        if name is not None and shell_seen:
            return dict(found, name=name, icon=icon)      # typed in this app's terminal
        break
    if found is None:
        return {"name": None, "icon": "", "program": ""}
    prog = program_name(found["program"].split()) or "app"
    name = prog.replace("-", " ").replace("_", " ")
    return dict(found, name=name[:1].upper() + name[1:])


def focused_app():
    """The app id of the window with the focus (the compositor's list), or
    None."""
    try:
        from . import wf
        views = wf.order_views(wf.views() or [])
    except Exception:            # noqa: BLE001 - no compositor: the host's own name is shown
        return None
    return (views[0].get("app-id") or None) if views else None


# ---- who may allow it ----

def people_from(identities, me_uid, getpwuid=pwd.getpwuid, getgrgid=grp.getgrgid, getpwnam=pwd.getpwnam):
    """[{"uid", "name", "full_name", "home", "me"}] for polkit's identities
    ((kind, {key: value}) pairs): the person at the keyboard first, then
    the others by name; root only when nobody else may allow it."""
    seen, out = set(), []

    def add(entry):
        if entry is None or entry.pw_uid in seen:
            return
        seen.add(entry.pw_uid)
        full = (entry.pw_gecos or "").split(",")[0].strip() or entry.pw_name
        out.append({"uid": entry.pw_uid, "name": entry.pw_name, "full_name": full,
                    "home": entry.pw_dir, "me": entry.pw_uid == me_uid})

    for kind, keys in identities or ():
        try:
            if kind == "unix-user":
                add(getpwuid(int(keys.get("uid"))))
            elif kind == "unix-group":
                for member in getgrgid(int(keys.get("gid"))).gr_mem:
                    try:
                        add(getpwnam(member))
                    except KeyError:
                        pass
        except (KeyError, TypeError, ValueError):
            continue
    if any(p["uid"] != 0 for p in out):
        out = [p for p in out if p["uid"] != 0]
    out.sort(key=lambda p: (not p["me"], p["full_name"].lower()))
    return out


def ask_line(person):
    """The line under the heading for the chosen person."""
    if person is None:
        return "An administrator's password is needed to allow this."
    if person["me"]:
        return "Enter your password to allow this."
    return "Enter %s's password to allow this." % person["full_name"]


def prompt_label(prompt):
    """A PAM prompt as a field's placeholder: "Password: " -> "Password"."""
    text = (prompt or "").strip().rstrip(":").strip()
    if not text or text.lower() in ("password", "passwd"):
        return "Password"
    return text[:1].upper() + text[1:]


# ---------------------------------------------------------------- the agent

class Request:
    def __init__(self, invocation, action_id, message, icon_name, details, cookie, identities):
        self.invocation = invocation
        self.action_id, self.message, self.icon_name = action_id, message, icon_name
        self.details, self.cookie, self.identities = details, cookie, identities
        self.done = False

    def reply(self, error=None):
        if self.done:
            return
        self.done = True
        try:
            if error:
                self.invocation.return_dbus_error(ERR_CANCELLED, error)
            else:
                self.invocation.return_value(None)
        except Exception as e:
            log("answer: %s: %s" % (type(e).__name__, e))


class Agent:
    def __init__(self, app):
        self.app = app
        self.bus = None
        self.object_id = 0
        self.watch = 0
        self.owner = None            # polkitd's unique bus name
        self.registered = False
        self.subject = None
        self.queue = []
        self.current = None
        self.prompt = None

    def start(self):
        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
            info = Gio.DBusNodeInfo.new_for_xml(INTROSPECTION).interfaces[0]
            self.object_id = self.bus.register_object(AGENT_PATH, info, self.on_call, None, None)
        except Exception as e:
            log("no system bus (%s: %s)" % (type(e).__name__, e))
            return self
        self.watch = Gio.bus_watch_name_on_connection(self.bus, POLKIT, Gio.BusNameWatcherFlags.NONE,
                                                      self.on_polkit, self.on_polkit_gone)
        # polkitd is started by the bus on demand: ask for it once now, so
        # the agent is there before the first request.
        GLib.idle_add(self.register)
        return self

    def stop(self):
        for req in [self.current] + self.queue:
            if req is not None:
                req.reply("The desktop is closing")
        self.queue, self.current = [], None
        if self.prompt is not None:
            self.prompt.close()
            self.prompt = None
        if self.registered:
            try:
                from gi.repository import Polkit
                Polkit.Authority.get_sync(None).unregister_authentication_agent_sync(
                    self.subject, AGENT_PATH, None)
            except Exception:
                pass
            self.registered = False
        if self.watch:
            Gio.bus_unwatch_name(self.watch)
            self.watch = 0
        if self.object_id and self.bus is not None:
            self.bus.unregister_object(self.object_id)
            self.object_id = 0

    # ---- registration ----
    def session_subject(self):
        import gi
        gi.require_version("Polkit", "1.0")
        from gi.repository import Polkit
        try:
            return Polkit.UnixSession.new_for_process_sync(os.getpid(), None)
        except GLib.Error as e:
            sid = os.environ.get("XDG_SESSION_ID")
            if sid:
                return Polkit.UnixSession.new(sid)
            raise e

    def register(self):
        if self.registered or self.bus is None:
            return False
        try:
            import gi
            gi.require_version("Polkit", "1.0")
            from gi.repository import Polkit
            self.subject = self.session_subject()
            locale = os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or "C"
            Polkit.Authority.get_sync(None).register_authentication_agent_sync(
                self.subject, locale, AGENT_PATH, None)
            self.registered = True
            log("registered for session %s" % self.subject.get_session_id())
        except Exception as e:
            log("cannot register (%s)" % getattr(e, "message", e))
        return False

    def on_polkit(self, _bus, _name, owner):
        before, self.owner = self.owner, owner
        if before is not None and before != owner:
            self.registered = False          # a new polkitd knows no agents
        GLib.idle_add(self.register)

    def polkit_owner(self):
        """polkitd's unique name (asked once when the watch has not said yet)."""
        if self.owner is None and self.bus is not None:
            try:
                self.owner = self.bus.call_sync(
                    "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "GetNameOwner",
                    GLib.Variant("(s)", (POLKIT,)), GLib.VariantType("(s)"), Gio.DBusCallFlags.NONE,
                    1000, None).unpack()[0]
            except GLib.Error:
                pass
        return self.owner

    def on_polkit_gone(self, _bus, _name):
        self.owner = None
        self.registered = False
        # polkitd went away with its requests: nobody waits for an answer.
        for req in [self.current] + self.queue:
            if req is not None:
                req.done = True
        self.queue = []
        if self.current is not None:
            self.finish()

    # ---- requests ----
    def on_call(self, _bus, sender, _path, _iface, method, params, invocation):
        if sender != self.polkit_owner():
            invocation.return_dbus_error(ERR_FAILED, "Only polkitd may call the authentication agent")
            return
        try:
            if method == "BeginAuthentication":
                action_id, message, icon_name, details, cookie, identities = params.unpack()
                req = Request(invocation, action_id, message, icon_name, dict(details), cookie,
                              [(kind, dict(keys)) for kind, keys in identities])
                log("%s asks for %s" % (details.get("polkit.subject-pid", "?"), action_id))
                self.queue.append(req)
                self.next()
            elif method == "CancelAuthentication":
                (cookie,) = params.unpack()
                self.cancel(cookie)
                invocation.return_value(None)
            else:
                invocation.return_dbus_error(ERR_FAILED, "No such method")
        except Exception as e:
            log("%s: %s: %s" % (method, type(e).__name__, e))
            try:
                invocation.return_dbus_error(ERR_FAILED, str(e))
            except Exception:
                pass

    def cancel(self, cookie):
        for req in list(self.queue):
            if req.cookie == cookie:
                self.queue.remove(req)
                req.reply("Cancelled by polkit")
        if self.current is not None and self.current.cookie == cookie:
            self.current.reply("Cancelled by polkit")
            self.finish()

    def next(self):
        if self.current is not None or not self.queue:
            return
        self.current = self.queue.pop(0)
        try:
            self.prompt = Prompt(self, self.current)
            self.prompt.show()
        except Exception as e:
            log("cannot ask (%s: %s)" % (type(e).__name__, e))
            self.current.reply("The prompt could not be shown")
            self.finish()

    def finish(self):
        if self.prompt is not None:
            self.prompt.close()
            self.prompt = None
        self.current = None
        GLib.idle_add(lambda: (self.next(), False)[1])


class Prompt:
    """The card for one request, and its PAM conversation."""
    SHAKE_MS = 260

    def __init__(self, agent, req):
        self.agent, self.req = agent, req
        self.dialog = None
        self.session = None
        self.waiting = False         # PAM has asked for the password
        self.queued = None           # typed and allowed before PAM asked
        self.checking = False
        self.closed = False
        uid = os.getuid()
        self.people = people_from(req.identities, uid)
        self.person = self.people[0] if self.people else None
        pid = req.details.get("polkit.subject-pid")
        self.index = desktop_index(data_dirs())
        self.app = app_from_chain(read_chain(pid), self.index, focused_app)

    # ---- the card ----
    def name_of(self, program):
        prog = program_name((program or "").split())
        hit = KNOWN.get(prog) or self.index.get(prog)
        return hit[0] if hit else None

    def show(self):
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk
        from . import app as shell_app
        from . import sysdialog
        req = self.req
        sysdialog.load_style()
        shell_app.load_styles((STYLE,), os.environ.get("KITE_SHELL_SHARE", "/usr/share/kite/shell"))
        self.dialog = _Dialog(self.agent.app, "kite-polkit-dialog")
        words = phrase(req.action_id, req.message, req.details, self.name_of)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)

        head = Gtk.Box(spacing=14)
        icon = Gtk.Image.new_from_icon_name(self.icon_name(), Gtk.IconSize.DIALOG)
        icon.set_pixel_size(40)
        icon.set_valign(Gtk.Align.START)
        icon.get_style_context().add_class("kite-polkit-app-icon")
        head.pack_start(icon, False, False, 0)
        texts = sysdialog.heading(heading(self.app["name"], words), ask_line(self.person))
        self.sub = texts.get_children()[-1]
        head.pack_start(texts, True, True, 0)
        box.pack_start(head, False, False, 0)

        if len(self.people) > 1:
            box.pack_start(self.picker(), False, False, 0)
        elif self.person is not None and not self.person["me"]:
            row = self.person_row(self.person)
            row.get_style_context().add_class("kite-polkit-person-single")
            box.pack_start(row, False, False, 0)

        form = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.entry = Gtk.Entry(visibility=False)
        self.entry.set_input_purpose(Gtk.InputPurpose.PASSWORD)
        self.entry.set_placeholder_text("Password")
        self.entry.get_style_context().add_class("kite-dialog-entry")
        self.entry.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY, "view-reveal-symbolic")
        self.entry.set_icon_tooltip_text(Gtk.EntryIconPosition.SECONDARY, "Show password")
        self.entry.connect("icon-press", self.on_peek)
        self.entry.connect("changed", self.on_changed)
        self.entry.connect("activate", lambda *_a: self.on_allow())          # Enter allows
        self.entry.connect("key-press-event", self.on_entry_key)
        form.pack_start(self.entry, False, False, 0)
        # The finger or face line, and the error line (hidden until needed).
        self.method = Gtk.Box(spacing=8, no_show_all=True)
        self.method_icon = Gtk.Image()
        self.method_icon.set_pixel_size(16)
        self.method_icon.show()
        self.method_text = Gtk.Label(xalign=0, wrap=True, max_width_chars=44)
        self.method_text.get_style_context().add_class("kite-polkit-method")
        self.method_text.show()
        self.method.pack_start(self.method_icon, False, False, 0)
        self.method.pack_start(self.method_text, True, True, 0)
        form.pack_start(self.method, False, False, 0)
        self.error = Gtk.Label(xalign=0, wrap=True, max_width_chars=44, no_show_all=True)
        self.error.get_style_context().add_class("kite-polkit-error")
        form.pack_start(self.error, False, False, 0)

        # Details: what exactly was asked (Windows' "Show more details").
        self.more = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.SLIDE_DOWN,
                                 transition_duration=120)
        more = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_top=4)
        lines = []
        if self.app["program"]:
            lines.append(("App", self.app["program"]))
        prog = program_of(req.message, req.details) if req.action_id == "org.freedesktop.policykit.exec" else ""
        if prog:
            lines.append(("Runs", prog))
        lines.append(("Action", req.action_id))
        if req.message:
            lines.append(("Message", req.message))
        for label, value in lines:
            line = Gtk.Label(xalign=0, wrap=True, max_width_chars=52, selectable=False)
            line.set_markup("<b>%s</b>  %s" % (GLib.markup_escape_text(label), GLib.markup_escape_text(value)))
            line.get_style_context().add_class("kite-polkit-detail")
            more.pack_start(line, False, False, 0)
        self.more.add(more)
        form.pack_start(self.more, False, False, 0)
        box.pack_start(form, False, False, 0)

        foot = Gtk.Box(spacing=8)
        details = sysdialog.button("Show details")
        details.get_style_context().add_class("kite-dialog-link")
        details.connect("clicked", self.on_details)
        foot.pack_start(details, False, False, 0)
        self.cancel_button = sysdialog.button("Cancel")
        self.cancel_button.connect("clicked", lambda *_a: self.on_cancel())
        self.allow = sysdialog.button("Allow", accent=True)
        self.allow.connect("clicked", lambda *_a: self.on_allow())
        # Two buttons of one width, as Windows' Yes / No; wide enough for
        # "Checking…", so nothing moves while the password is checked.
        pair = Gtk.Box(spacing=8, homogeneous=True)
        self.allow.set_size_request(108, -1)
        pair.pack_start(self.allow, True, True, 0)
        pair.pack_start(self.cancel_button, True, True, 0)
        foot.pack_end(pair, False, False, 0)
        box.pack_start(foot, False, False, 2)

        self.dialog.on_cancel = self.on_cancel
        self.dialog.set_content(box)
        self.dialog.present(focus=self.entry)
        self.on_changed()
        self.begin()

    def icon_name(self):
        from gi.repository import Gtk
        theme = Gtk.IconTheme.get_default()
        for name in (self.app.get("icon"), self.req.icon_name, "security-high"):
            if not name:
                continue
            if name.startswith("/") and os.path.isfile(name):
                return name
            if theme.has_icon(name) and name not in ("dialog-password", "dialog-authentication"):
                return name
        return "dialog-password"

    def picker(self):
        from gi.repository import Gtk
        frame = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE, activate_on_single_click=True)
        frame.get_style_context().add_class("kite-polkit-people")
        for person in self.people:
            row = Gtk.ListBoxRow()
            row.person = person
            row.add(self.person_row(person))
            frame.add(row)
            if person is self.person:
                frame.select_row(row)
        frame.connect("row-selected", self.on_person)
        if len(self.people) > 3:
            scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER,
                                          propagate_natural_height=True, max_content_height=3 * 44)
            scroller.add(frame)
            return scroller
        return frame

    def person_row(self, person):
        from gi.repository import Gtk, Pango
        from kitelock import people as kpeople
        row = Gtk.Box(spacing=10)
        row.get_style_context().add_class("kite-polkit-person")
        path = kpeople.picture(kpeople.Person(person["name"], person["full_name"], person["uid"],
                                              person["home"], None))
        row.pack_start(avatar(path, 28), False, False, 0)
        name = Gtk.Label(label=person["full_name"], xalign=0, ellipsize=Pango.EllipsizeMode.END)
        row.pack_start(name, True, True, 0)
        if person["me"]:
            you = Gtk.Label(label="You", xalign=1)
            you.get_style_context().add_class("kite-polkit-you")
            row.pack_end(you, False, False, 0)
        return row

    # ---- the PAM conversation (polkit's helper does the checking) ----
    def begin(self):
        import gi
        gi.require_version("Polkit", "1.0")
        gi.require_version("PolkitAgent", "1.0")
        from gi.repository import Polkit, PolkitAgent
        self.end_session()
        if self.person is None:
            self.say_error("Nobody on this computer can allow this.")
            self.entry.set_sensitive(False)
            self.allow.set_sensitive(False)
            return
        self.waiting = False
        self.method.hide()                    # PAM says again if a finger or face is tried
        self.session = PolkitAgent.Session.new(Polkit.UnixUser.new(self.person["uid"]), self.req.cookie)
        self.session.connect("request", self.on_request)
        self.session.connect("show-info", self.on_info)
        self.session.connect("show-error", self.on_pam_error)
        self.session.connect("completed", self.on_completed)
        self.session.initiate()

    def end_session(self):
        if self.session is not None:
            session, self.session = self.session, None
            try:
                session.cancel()
            except Exception:
                pass

    def on_request(self, session, prompt, echo_on):
        if session is not self.session:
            return
        self.waiting = True
        self.entry.set_visibility(bool(echo_on))
        self.entry.set_placeholder_text(prompt_label(prompt))
        if self.queued is not None:
            text, self.queued = self.queued, None
            self.answer(text)
            return
        self.set_checking(False)

    def on_info(self, session, text):
        if session is not self.session:
            return
        self.show_method(text)

    def on_pam_error(self, session, text):
        if session is not self.session:
            return
        from kitelock import signin
        if signin.kind_of(text) or signin.is_failure(text):
            self.show_method(text, failed=True)
        else:
            log("PAM: %s" % text)

    def on_completed(self, session, gained):
        if session is not self.session:
            return
        self.session = None
        if self.closed:
            return
        if gained:
            log("allowed %s" % self.req.action_id)
            self.req.reply()
            self.agent.finish()
            return
        # Wrong password (or a finger that did not match): say so, try again.
        self.set_checking(False)
        self.say_error(WRONG)
        self.entry.set_text("")
        self.entry.get_style_context().add_class("error")
        self.entry.grab_focus()
        self.shake()
        self.begin()

    def answer(self, text):
        self.waiting = False
        self.set_checking(True)
        try:
            self.session.response(text)
        except Exception as e:
            log("response: %s" % e)

    def show_method(self, text, failed=False):
        from kitelock import signin
        kind = signin.kind_of(text)
        if kind is None:
            self.method_icon.set_from_icon_name("dialog-information-symbolic", 1)
            self.method_text.set_text(text.strip())
        else:
            self.method_icon.set_from_icon_name(signin.ICONS.get(kind, "dialog-password-symbolic"), 1)
            if failed:
                self.method_text.set_text("%s. Type your password instead." % signin.failed_words(kind))
            else:
                self.method_text.set_text("%s, or type your password" % signin.prompt_words(kind))
        self.method.show()

    # ---- what the person does ----
    def on_changed(self, *_a):
        if self.checking:
            return
        self.allow.set_sensitive(bool(self.entry.get_text()))
        if self.entry.get_text():
            self.entry.get_style_context().remove_class("error")

    def on_entry_key(self, _entry, event):
        """Enter by its key name too: GTK's own binding goes by the key's
        code, which a virtual keyboard (wtype, an on-screen keyboard) can
        change under it."""
        from gi.repository import Gdk
        if event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_ISO_Enter):
            self.on_allow()
            return True
        return False

    def on_allow(self):
        text = self.entry.get_text()
        if not text or self.checking or self.session is None:
            return
        self.error.hide()
        if self.waiting:
            self.answer(text)
        else:
            # PAM is still waiting for a finger or a face: answer as soon as
            # it asks for the password.
            self.queued = text
            self.set_checking(True)

    def on_cancel(self):
        if self.closed:
            return
        log("cancelled %s" % self.req.action_id)
        self.req.reply("Cancelled by the user")
        self.agent.finish()

    def on_person(self, _box, row):
        if row is None or getattr(row, "person", None) is self.person:
            return
        self.person = row.person
        self.sub.set_text(ask_line(self.person))
        self.error.hide()
        self.method.hide()
        self.queued = None
        self.set_checking(False)
        self.entry.set_text("")
        self.begin()
        # after the click has finished focusing the row: typing goes to the field
        GLib.idle_add(lambda: (self.entry.grab_focus() if not self.closed else None, False)[1])

    def on_details(self, button):
        show = not self.more.get_reveal_child()
        self.more.set_reveal_child(show)
        button.set_label("Hide details" if show else "Show details")
        if self.entry.get_sensitive():
            self.entry.grab_focus()           # typing goes on into the password

    @staticmethod
    def on_peek(entry, _pos, _event):
        from gi.repository import Gtk
        show = not entry.get_visibility()
        entry.set_visibility(show)
        entry.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY,
                                      "view-conceal-symbolic" if show else "view-reveal-symbolic")
        entry.set_icon_tooltip_text(Gtk.EntryIconPosition.SECONDARY,
                                    "Hide password" if show else "Show password")

    def set_checking(self, on):
        self.checking = on
        self.entry.set_sensitive(not on)
        self.allow.set_label("Checking…" if on else "Allow")
        self.allow.set_sensitive(not on and bool(self.entry.get_text()))
        if not on:
            self.entry.grab_focus()

    def say_error(self, text):
        self.error.set_text(text)
        self.error.show()

    def shake(self):
        """Once to each side and back, 260 ms, a few pixels: "no"."""
        if self.dialog is None or self.dialog.card is None:
            return
        target = self.dialog.card.get_parent()
        start = [0]
        amplitude = 8

        def step(widget, clock):
            now = clock.get_frame_time()
            if not start[0]:
                start[0] = now
            t = (now - start[0]) / (self.SHAKE_MS * 1000.0)
            if t >= 1.0 or self.closed:
                widget.set_margin_start(amplitude)
                widget.set_margin_end(amplitude)
                return False
            import math
            dx = int(round(amplitude * math.sin(t * 3 * 2 * math.pi) * (1.0 - t)))
            widget.set_margin_start(amplitude + dx)
            widget.set_margin_end(amplitude - dx)
            return True

        target.set_margin_start(amplitude)
        target.set_margin_end(amplitude)
        target.add_tick_callback(step)

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.end_session()
        if self.dialog is not None:
            self.dialog.on_cancel = None
            self.dialog.close()
            self.dialog = None


def avatar(path, size):
    """A round picture of a person (the symbolic one when there is none)."""
    from gi.repository import Gdk, GdkPixbuf, Gtk
    pixbuf = None
    if path:
        try:
            pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, size, size, False)
        except GLib.Error:
            pixbuf = None
    if pixbuf is None:
        image = Gtk.Image.new_from_icon_name("avatar-default-symbolic", Gtk.IconSize.LARGE_TOOLBAR)
        image.set_pixel_size(size - 6)
        image.set_size_request(size, size)
        image.get_style_context().add_class("kite-polkit-avatar")
        return image
    area = Gtk.DrawingArea()
    area.set_size_request(size, size)

    def draw(_w, cr):
        import math
        cr.arc(size / 2.0, size / 2.0, size / 2.0, 0, 2 * math.pi)
        cr.clip()
        Gdk.cairo_set_source_pixbuf(cr, pixbuf, 0, 0)
        cr.paint()
        return False

    area.connect("draw", draw)
    return area


def _dialog_class():
    from . import screens, sysdialog
    from gi.repository import GtkLayerShell

    class PolkitDialog(sysdialog.Dialog):
        """sysdialog's card on the main screen; a click beside it does not
        answer (only Cancel, Escape or Allow do)."""

        def _build(self):
            super()._build()
            try:
                monitor = screens.main_monitor()
                if monitor is not None:
                    GtkLayerShell.set_monitor(self.window, monitor)
            except Exception as e:
                log("main screen: %s" % e)

        def _on_press(self, _win, _event):
            return True

    return PolkitDialog


def _Dialog(app, name):
    return _dialog_class()(app, name)


_part = None


def start(app):
    global _part
    _part = Agent(app).start()
    return _part


def stop(_app):
    if _part is not None:
        _part.stop()


if __name__ == "__main__":
    from . import app as shell_app
    sys.exit(shell_app.run_alone("polkitagent"))
