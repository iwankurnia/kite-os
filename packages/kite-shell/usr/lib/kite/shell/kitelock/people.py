"""Who can log in, and their pictures.

The list comes from AccountsService when it answers (it also knows the
picture someone chose in Settings), else from /etc/passwd: accounts with a
uid from 1000 to 59999 and a shell one can log in with.

A picture is looked for in this order: ~/.face (only readable on the lock
screen: the login screen cannot look into a 700 home folder), the file
AccountsService names, /var/lib/AccountsService/icons/NAME. None means: draw
the symbolic avatar.
"""
import collections
import os
import pwd

MIN_UID, MAX_UID = 1000, 59999
NO_LOGIN = ("nologin", "false", "sync", "halt", "shutdown")
ICONS = "/var/lib/AccountsService/icons"

Person = collections.namedtuple("Person", "name full_name uid home icon")


def _full_name(gecos, name):
    first = (gecos or "").split(",")[0].strip()
    return first or name


def from_passwd(text):
    """The people in the text of a passwd file, in the file's order."""
    found = []
    for line in text.splitlines():
        parts = line.strip().split(":")
        if len(parts) < 7 or line.startswith("#"):
            continue
        name, _pw, uid, _gid, gecos, home, shell = parts[:7]
        try:
            uid = int(uid)
        except ValueError:
            continue
        if not name or not MIN_UID <= uid <= MAX_UID:
            continue
        if os.path.basename(shell.strip()) in NO_LOGIN:
            continue
        found.append(Person(name, _full_name(gecos, name), uid, home, None))
    return found


def from_accounts(rows):
    """The people in AccountsService's answer: a list of dicts with the
    properties of org.freedesktop.Accounts.User. Sorted by name."""
    found = []
    for row in rows:
        name = row.get("UserName") or ""
        uid = int(row.get("Uid", -1))
        if not name or row.get("SystemAccount") or row.get("Locked"):
            continue
        if not MIN_UID <= uid <= MAX_UID:
            continue
        if os.path.basename(str(row.get("Shell") or "sh")) in NO_LOGIN:
            continue
        found.append(Person(name, (row.get("RealName") or "").strip() or name, uid,
                            row.get("HomeDirectory") or "", row.get("IconFile") or None))
    return sorted(found, key=lambda p: p.full_name.lower())


def accounts_rows(timeout_ms=1500):
    """Ask AccountsService for its accounts. None when it does not answer."""
    try:
        from gi.repository import Gio, GLib
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        flags = Gio.DBusCallFlags.NONE
        paths = bus.call_sync("org.freedesktop.Accounts", "/org/freedesktop/Accounts",
                              "org.freedesktop.Accounts", "ListCachedUsers", None,
                              GLib.VariantType("(ao)"), flags, timeout_ms, None).unpack()[0]
        rows = []
        for path in paths:
            props = bus.call_sync("org.freedesktop.Accounts", path, "org.freedesktop.DBus.Properties",
                                  "GetAll", GLib.Variant("(s)", ("org.freedesktop.Accounts.User",)),
                                  GLib.VariantType("(a{sv})"), flags, timeout_ms, None).unpack()[0]
            rows.append(props)
        return rows
    except Exception:           # no bus, no service, no answer in time
        return None


def people(passwd="/etc/passwd"):
    """Everyone who can log in on this computer."""
    rows = accounts_rows()
    found = from_accounts(rows) if rows else []
    if not found:
        try:
            with open(passwd, encoding="utf-8", errors="replace") as f:
                found = from_passwd(f.read())
        except OSError:
            found = []
    return found


def me():
    """The person this program runs as (no D-Bus call: the lock screen must
    cover the screen at once; see accounts_icon)."""
    entry = pwd.getpwuid(os.getuid())
    return Person(entry.pw_name, _full_name(entry.pw_gecos, entry.pw_name), entry.pw_uid, entry.pw_dir, None)


def accounts_icon(name, timeout_ms=1500):
    """The picture AccountsService has for one account, or None. Only asked
    when the usual files (see picture) are missing."""
    try:
        from gi.repository import Gio, GLib
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        path = bus.call_sync("org.freedesktop.Accounts", "/org/freedesktop/Accounts",
                             "org.freedesktop.Accounts", "FindUserByName", GLib.Variant("(s)", (name,)),
                             GLib.VariantType("(o)"), Gio.DBusCallFlags.NONE, timeout_ms, None).unpack()[0]
        icon = bus.call_sync("org.freedesktop.Accounts", path, "org.freedesktop.DBus.Properties", "Get",
                             GLib.Variant("(ss)", ("org.freedesktop.Accounts.User", "IconFile")),
                             GLib.VariantType("(v)"), Gio.DBusCallFlags.NONE, timeout_ms, None).unpack()[0]
        return icon if icon and os.access(icon, os.R_OK) else None
    except Exception:
        return None


def picture(person, icons=ICONS):
    """The picture file to show for a person, or None."""
    candidates = []
    if person.home:
        candidates.append(os.path.join(person.home, ".face"))
    if person.icon:
        candidates.append(person.icon)
    candidates.append(os.path.join(icons, person.name))
    for path in candidates:
        try:
            if os.path.isfile(path) and os.access(path, os.R_OK) and os.path.getsize(path) > 0:
                return path
        except OSError:
            pass
    return None
