"""The login page's Accessibility menu (kite-greeter): what it keeps, and that the pictures between the login page
and the desktop are made again for it. Reads the source: the page itself needs greetd and a screen."""
import importlib.machinery
import importlib.util
import os

SHELL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "packages", "kite-shell", "usr", "lib",
                     "kite", "shell")


def greeter():
    loader = importlib.machinery.SourceFileLoader("kite_greeter", os.path.join(SHELL, "kite-greeter"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("kite_greeter", loader))
    loader.exec_module(module)
    return module


def test_signing_in_keeps_the_switches(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    g = greeter()
    g.save_state(dict(g.load_state(), larger_text=True))
    g.save_state(dict(g.load_state(), person="sam", session="kite"))
    assert g.load_state() == {"larger_text": True, "person": "sam", "session": "kite"}
    source = open(os.path.join(SHELL, "kite-greeter"), encoding="utf-8").read()
    assert source.count("save_state(") == source.count("save_state(dict(load_state(),") + 1        # and its definition


def test_the_welcome_picture_knows_them():
    source = open(os.path.join(SHELL, "kite-greeter"), encoding="utf-8").read()
    stamp = source[source.index("mark = cover.stamp("):source.index("names = [os.path.basename(cover.path(kind")]
    assert "gtk-xft-dpi" in stamp and "kl-contrast" in stamp and "wallpaper.picture_key(background)" in stamp
