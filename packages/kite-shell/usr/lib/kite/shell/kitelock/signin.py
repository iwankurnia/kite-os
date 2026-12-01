"""Signing in with a finger or a face on the lock and login screens. No GTK.

Which methods are on is what /usr/lib/kite/kite-signin wrote into the PAM
files (Settings > Sign-in options); this module only reads them. The words
come from the PAM modules themselves (pam_fprintd: "Place your right index
finger on the fingerprint reader"; Howdy: "Attempting facial
authentication"): `kind_of()` tells which method a message is about, so the
screen can show the right picture and plain words, and the password box is
always there beside it.

  lock_methods()          {"fingerprint", "face"}: on for the lock screen
  kind_of(text)           "fingerprint", "face" or None
  waiting_words(kind)     what the card says while a method is tried
  failed_words(kind)      what it says when the method did not let you in
"""
import os
import re

LOCK_SERVICE = "kite-lock-signin"       # see /etc/pam.d/kite-lock-signin
BEGIN = "# KiteOS sign-in (kite-signin): begin."
END = "# KiteOS sign-in (kite-signin): end"
ICONS = {"fingerprint": "auth-fingerprint-symbolic", "face": "auth-face-symbolic"}
_FINGER = re.compile(r"\b(finger\w*|swipe\w*|fingerprint|reader|fprint\w*)\b", re.I)
_FACE = re.compile(r"\b(face|facial|camera|howdy|infrared)\b", re.I)


def pam_dir():
    return os.environ.get("KITE_PAM_DIR", "/etc/pam.d")


def methods_in(text):
    """The methods kite-signin switched on in a PAM file's text."""
    start = (text or "").find(BEGIN)
    stop = (text or "").find(END)
    if start < 0 or stop < start:
        return set()
    found = set()
    for line in text[start:stop].splitlines():
        if line.lstrip().startswith("#") or "pam_exec.so" in line:
            continue
        if "pam_fprintd.so" in line:
            found.add("fingerprint")
        elif "pam_howdy.so" in line:
            found.add("face")
    return found


def lock_methods(folder=None):
    """What may unlock the lock screen besides the password. Empty when
    nothing is switched on or the file cannot be read: then the lock screen
    asks only for the password, as always."""
    try:
        with open(os.path.join(folder or pam_dir(), LOCK_SERVICE), encoding="utf-8") as f:
            return methods_in(f.read())
    except OSError:
        return set()


def kind_of(text, methods=()):
    """Which method a PAM message is about; with one method on, a message
    that names neither is taken to be about that one."""
    text = text or ""
    if _FINGER.search(text):
        return "fingerprint"
    if _FACE.search(text):
        return "face"
    if len(methods) == 1:
        return next(iter(methods))
    return None


def waiting_words(kind):
    return {"fingerprint": "Touch the fingerprint reader, or type your password",
            "face": "Look at the camera, or type your password"}.get(kind, "Checking it is you…")


def prompt_words(kind):
    """The login screen's words while the method is tried: there the
    password box follows only after it (greetd asks PAM in turn)."""
    return {"fingerprint": "Touch the fingerprint reader",
            "face": "Look at the camera"}.get(kind, "Checking it is you…")


def failed_words(kind):
    return {"fingerprint": "Fingerprint not recognised. Type your password.",
            "face": "Face not recognised. Type your password."}.get(kind, "Not recognised. Type your password.")


def retry_words(kind):
    return {"fingerprint": "Try your fingerprint again", "face": "Try your face again"}.get(kind, "Try again")


def is_failure(text):
    """A PAM note that says a method gave up (shown as the failed state, not
    as an error in red: the password still works)."""
    return bool(re.search(r"\b(fail\w*|no match|not match\w*|timeout|timed out|unknown|not recogni[sz]ed)\b",
                          text or "", re.I))
