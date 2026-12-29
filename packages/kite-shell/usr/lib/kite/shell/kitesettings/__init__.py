"""KiteOS Settings: one window, one page per subject.

    kite-settings [PAGE]

A page is kitesettings/pages/NAME.py with a class `Page` (see page.py). The
pages are listed here in the order the side bar shows them; the ids are the
contract other parts of the desktop use (`kite-settings network`).

Code that needs no screen (parsing wlr-randr and pactl, the keyboard layout
list, start-up entries, the search index, desktop.json) is kept apart from
the GTK code and tested in tests/shell/test_settings_*.py.
"""

PAGES = ("network", "vpn", "bluetooth", "printers", "display", "graphics", "sound", "notifications",
         "appearance", "accessibility", "battery", "storage", "keyboard", "touchpad", "datetime", "region", "users", "signin", "apps", "search", "backup", "drivers", "firmware", "troubleshoot", "about")
# each page's coloured icon in the side bar (owner, 2026-12-30); its one-colour `icon` is for everywhere else
PICTURES = {"network": "kite-side-wifi", "vpn": "kite-side-vpn", "bluetooth": "kite-side-bluetooth", "printers": "printer",
            "display": "video-display", "graphics": "kite-side-graphics", "sound": "kite-side-sound",
            "notifications": "kite-bell", "appearance": "preferences-desktop-theme",
            "accessibility": "preferences-desktop-accessibility", "battery": "battery-full", "storage": "drive-harddisk",
            "keyboard": "input-keyboard", "touchpad": "input-touchpad", "datetime": "preferences-system-time",
            "region": "kite-globe", "users": "avatar-default", "signin": "system-lock-screen", "apps": "kite-side-apps",
            "search": "kite-magnifier", "backup": "kite-backup", "drivers": "kite-drivers", "firmware": "fwupd",
            "troubleshoot": "kite-tools", "about": "dialog-information"}
