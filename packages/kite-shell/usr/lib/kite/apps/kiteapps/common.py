"""Small things every app needs: the JSON settings file (written whole, then
renamed into place) and the import path of the shared toolkit."""
import json
import os
import sys
import tempfile

UI_DIR = os.environ.get("KITE_UI_DIR", "/usr/lib/kite/ui")
SHELL_DIR = os.environ.get("KITE_SHELL_DIR", "/usr/lib/kite/shell")
APPS_CSS = os.environ.get("KITE_APPS_CSS", "/usr/share/kite/apps/apps.css")


def config_dir():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "kite")


def use_toolkit():
    """Put the shared toolkit on the import path (call before `import kiteui`)."""
    if UI_DIR not in sys.path:
        sys.path.insert(0, UI_DIR)


def _appscope():
    if SHELL_DIR not in sys.path:
        sys.path.append(SHELL_DIR)
    try:
        from kiteshell import appscope
    except Exception:                           # noqa: BLE001 - not installed: apps start all the same
        return None
    return appscope


def launch_context(widget):
    """For Gio's app.launch(): each app started gets a scope of its own, as
    from Start. Else it counts as a part of the app it was opened from (its
    memory, and what ends when that one is ended)."""
    context = widget.get_display().get_app_launch_context()
    scope = _appscope()
    return scope.hook(context) if scope is not None else context


def own_scope(pid, app):
    """The same for process PID, started without Gio; APP names it."""
    scope = _appscope()
    return scope.move(pid, app) if scope is not None else False


def write_new(choose, write):
    """A new file that is whole and on the disk before it has its name: a full
    disk leaves no half photo, and a battery that dies a second later still
    leaves this one. CHOOSE() gives a free path (asked again when somebody
    took that name meanwhile: nothing is written over); WRITE(tmp) writes it.
    Returns the path."""
    from kitefiles import engine
    path = choose()
    folder = os.path.dirname(path)
    tmp = engine.temp_name(folder, os.path.basename(path))
    try:
        write(tmp)
        with open(tmp, "rb") as f:
            os.fsync(f.fileno())
        while True:
            try:
                engine.place_noreplace(tmp, path)
                break
            except FileExistsError:
                path = choose()
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    except OSError:
        pass                        # a drive that cannot do this for a folder
    finally:
        os.close(fd)
    return path


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data
    except (OSError, ValueError):
        return {} if default is None else default


def save_json(path, data, sync=False):
    """Write DATA to PATH by writing a temporary file next to it and renaming.
    SYNC: on the disk before the old one goes (a power cut leaves one of them)."""
    folder = os.path.dirname(path) or "."
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".kite-", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, sort_keys=True)
            f.write("\n")
            if sync:
                f.flush()
                os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
