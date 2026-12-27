# Web Apps: how far it is (for whoever goes on)

Design, decisions and measurements: docs/WEBAPPS.md. For the phone: docs/lessons/web-apps-phone.md. Branch claude/web-apps.

- **Done:** everything in the design: adding (look-up, icons, letter, own picture), own Brave, launcher with actions, the three ways in the background, notifications, removing and clearing, without Brave, backup's excludes, Task Manager, Start (App settings, ending only this one), Settings > Notifications, the plug-ins' icon by app id.
- **Tests:** tests/shell/test_webapps_{lookup,store,rules,background,keeper,desktop,window}.py with a pretended Brave (webapps_brave.py) and a site of every bad kind (webapps_site.py); tests/webapps/run with the real Brave on a desk (two minutes, 30 checks; not in run-all, as no test container has Brave).
- **For the merger:** kite-shell needs a version bump (new: kite-webapps, kiteshell/webapps.py, usr/lib/kite/webapps, icon kite-webapps) and kite-wayfire-plugins one (kite-web-icon.hpp: the window switcher's and Task view's icon for a web app opened at another page; without it the first page's still works). No new dependency, polkit or systemd file. Conflicts to expect: kiteshell/app.py's MODULES, kite-icons.py, apphost.APPS.
- **Only real hardware and a real account show:** WhatsApp Web, Teams, Outlook ... in the background; the scope's memory limit under a heavy page; waking from a real sleep; a real metered connection.
