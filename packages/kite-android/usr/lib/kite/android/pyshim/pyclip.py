"""The clipboard for Waydroid's session (it looks for the pyclip module,
which Debian does not have): wl-clipboard, on KiteOS's Wayland session.
Android calls copy() when an Android app copies and paste() when one pastes;
nothing here runs in between (no watching the clipboard)."""
import subprocess


def copy(text):
    if isinstance(text, bytes):
        text = text.decode("utf-8", "replace")
    subprocess.run(["wl-copy", "--", str(text)], timeout=5, check=False)


def paste():
    try:
        r = subprocess.run(["wl-paste", "--no-newline", "--type", "text"], capture_output=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    # Waydroid hands this to Android as a UTF-16 string (append_string16)
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""
