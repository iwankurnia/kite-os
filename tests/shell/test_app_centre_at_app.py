"""Start's "Uninstall in App Centre…" opens the app in App Centre, not only the page (--app LAUNCHER)."""
import os
import re

from test_app_centre_flathub import AC, ac

HERE = os.path.dirname(os.path.abspath(__file__))
SHELL = os.path.join(HERE, "..", "..", "packages", "kite-shell", "usr", "lib", "kite", "shell", "kiteshell")

APPS = [{"pkg": "gimp", "desktop": "/usr/share/applications/gimp.desktop"},
        {"pkg": "thunar", "desktop": "/usr/share/applications/thunar.desktop"},
        {"pkg": "com.spotify.Client", "source": "flathub",
         "desktop": "/var/lib/flatpak/exports/share/applications/com.spotify.Client.desktop"},
        {"pkg": "org.x.Office", "source": "flathub", "desktop": ""}]


def pkg_at(path, asked=None):
    owners = {"/usr/share/applications/thunar-bulk-rename.desktop": "thunar", "/usr/share/applications/gimp.desktop": "gimp",
              "/usr/share/applications/vim.desktop": "vim"}
    app = ac.app_of_launcher(path, APPS, owners.get)
    return app and app["pkg"]


def test_the_app_of_a_launcher():
    assert pkg_at("/usr/share/applications/gimp.desktop") == "gimp"
    assert pkg_at("/usr/share/applications/thunar-bulk-rename.desktop") == "thunar"       # a second one of a package
    assert pkg_at("/usr/local/share/applications/gimp.desktop") == "gimp"                 # moved to the external disk
    assert pkg_at("/var/lib/flatpak/exports/share/applications/com.spotify.Client.desktop") == "com.spotify.Client"
    assert pkg_at("/home/u/.local/share/flatpak/exports/share/applications/org.x.Office.desktop") == "org.x.Office"
    assert pkg_at("/var/lib/flatpak/exports/share/applications/org.x.Office.Writer.desktop") == "org.x.Office"
    assert pkg_at("/usr/share/applications/vim.desktop") is None                          # not one App Centre lists
    assert pkg_at("/opt/somewhere/else.desktop") is None


def test_start_hands_the_launcher_over():
    with open(os.path.join(SHELL, "start.py"), encoding="utf-8") as f:
        assert re.search(r'spawn\(\["kite-app-centre", "--app", path\]', f.read())
    with open(AC, encoding="utf-8") as f:
        assert '["--app"]' in f.read()


def test_a_folder_that_was_kept_twice_says_which_is_which(monkeypatch):
    monkeypatch.setenv("HOME", "/home/me")
    long = "/home/me/Films/A very long name of a folder with many words in it"
    title, line = ac.kept_words(long, long + ".kept-20261227031500")
    assert title == "“%s”, in “Films”" % os.path.basename(long) and line == "The other one is beside it, from 27 December 2026 at 03:15"
    assert ac.kept_words("/home/me/Videos", "/home/me/Videos.new-20261227031500")[0] == "“Videos”, in your home folder"
    assert ac.kept_words("/home/me/Videos", "/mnt/x/kite/home/me/Videos.stale-20260101000000")[1] == \
        "The older one is on the external disk, from 1 January 2026 at 00:00"
    assert ac.kept_words("/home/me/Videos", "/mnt/x/kite/home/me/Videos")[1] == "The other one is on the external disk"


def test_files_shows_several_items_selected(tmp_path):
    """kite-files --select: one window, a tab for each folder they are in; one that is not there: the folder above."""
    import sys
    import types

    import pytest
    lib = os.path.join(SHELL, "..", "..")
    sys.path[:0] = [os.path.join(lib, "ui"), os.path.join(lib, "apps"), os.path.join(lib, "shell")]
    try:
        from kitefiles.app import FilesApp
    except (ImportError, ValueError) as e:
        pytest.skip(str(e))
    for name in ("Videos", "Videos.kept", "disk/Videos"):
        (tmp_path / name).mkdir(parents=True)
    seen = []
    win = types.SimpleNamespace(new_tab=lambda folder, select=None, background=False: seen.append(("tab", folder, select, background)))
    app = types.SimpleNamespace(open_window=lambda folder, items: (seen.append(("window", folder, items)), win)[1])
    top = str(tmp_path)
    FilesApp.select(app, [top + "/Videos", top + "/Videos.kept", top + "/disk/Videos", top + "/away/kite/Videos"])
    assert seen == [("window", top, [top + "/Videos", top + "/Videos.kept"]), ("tab", top + "/disk", [top + "/disk/Videos"], True)]
