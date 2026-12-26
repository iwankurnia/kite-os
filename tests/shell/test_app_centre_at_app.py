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
