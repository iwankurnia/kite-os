# KiteOS desktop 2: our own desktop on Wayland

Branch `desktop2-wayland` (owner's request, 2026-12-01: "build our own desktop
env so everything is more fluid ... our own window compositor, login and lock
screen ... our own settings app"). This file is the design, the contract
between the parts, and the hand-off. Read it with [HANDOFF.md](HANDOFF.md).

## What it is

A second session, **KiteOS (Wayland)**, in a new package **kite-shell**. The
XFCE/X11 session in kite-desktop is left exactly as it is, so an installed
computer loses nothing: the new session is chosen at the login screen (or with
`sudo kite-session-switch`), and the old one stays as the way back.

| Part | What | Where |
|---|---|---|
| Compositor | **Wayfire 0.9** (Debian's), configured and themed by KiteOS. Not written from scratch: it owns the hard parts (monitors, XWayland, GPUs, input). One process in place of Xorg + xfwm4 + picom | `/usr/share/kite/shell/wayfire.ini`, `kite-shell-config` |
| Session | Environment, per-user set-up, compositor start, autostart | `/usr/lib/kite/shell/kite-session`, `kite-autostart`, `/usr/share/wayland-sessions/kite.desktop` |
| Shell | **One process**: taskbar, tray, clock and calendar, quick settings, notifications, volume/brightness pop-up, wallpaper | `/usr/lib/kite/shell/kite-shell` + `kiteshell/*.py` |
| Start | KiteOS Start, moved to a layer-shell surface | `/usr/lib/kite/shell/kite-start` |
| Lock screen | Our own, on the `ext-session-lock-v1` protocol (the compositor keeps the screen covered if the locker dies) | `/usr/lib/kite/shell/kite-lock` |
| Login screen | Our own greeter for greetd, shown by `cage` | `/usr/lib/kite/shell/kite-greeter`, `/usr/share/kite/shell/greetd.toml` |
| Settings | Our own, one window, one page per subject | `/usr/lib/kite/shell/kite-settings` + `kitesettings/pages/*.py` |

kite-shell **depends on kite-desktop** for now and reuses its wallpapers,
avatars, icons, Task Manager, Brave wrapper and the accent colour code. When
the Wayland session is the default, the X11-only pieces can leave kite-desktop.

## Rules for every part

- **Python 3 + GTK 3**, like the rest of KiteOS (`python3-gi`), with
  `GtkLayerShell` (`gir1.2-gtklayershell-0.1`), `GtkSessionLock`
  (`gir1.2-gtksessionlock-0.1`) and `Libxfce4windowing`
  (`gir1.2-libxfce4windowing-0.0`, the window list). All are in Debian 13.
  No pip, no compiled code, no new daemon that Debian does not ship.
- **Never import GdkX11, Wnck, or call xprop/xrandr/xfconf-query/wmctrl** in
  kite-shell. Theme, icons and fonts are read from GSettings
  (`org.gnome.desktop.interface`) and `~/.config/gtk-3.0/settings.ini`.
- **Battery first** (CLAUDE.md): wait for events (D-Bus signals, Gio monitors,
  the compositor's protocols); no timer that fires while nothing is shown,
  except the clock, which wakes once a minute on the minute. A page or pop-up
  listens only while it is on screen. Say in your report what runs while idle.
- **Light**: the shell is one process. Do not add a process per feature.
- **Look**: Fluent-Light with the user's accent (`@theme_selected_bg_color`,
  `@theme_bg_color`, `@theme_fg_color`, `@borders`: never a fixed blue), Inter,
  Papirus-Light icons, symbolic icons in bars. Cards have an 8 px radius and a
  1 px `@borders` line. Animations are short (150 ms or less) and calm: fade,
  small slide or zoom; nothing bounces.
- **Many computers**: no monitor names, no fixed 1366 x 768, no assumption of a
  battery, Wi-Fi, Bluetooth or a touchpad. A part hides what the computer
  lacks. Everything must be usable at 1366 x 768 (the Chromebook) and scale 1.
- British English in UI text, comments and docs.
- Every program has `--help`, runs without the others, and exits cleanly on
  SIGTERM. Programs that stay in memory are single-instance through
  `Gtk.Application` ids (`org.kiteos.Shell`, `org.kiteos.Start`,
  `org.kiteos.Lock`, `org.kiteos.Settings`) and expose GActions other parts
  call with `gdbus call ... org.gtk.Actions.Activate`.
- Data code is separate from GTK code where it can be, so it is tested without
  a screen (`tests/test-shell.sh` runs `python3 -m pytest tests/shell`).

## Contracts between the parts

- **Layer-shell namespaces** (the compositor's rules match on them):
  `kite-wallpaper` (background), `kite-panel` (bottom, exclusive zone = its
  height, 40 px), `kite-popup` (calendar, quick settings, tray menus' cards),
  `kite-start`, `kite-notify`, `kite-osd`, `kite-greeter`.
- **Pop-ups close** on Escape, on a click outside and when another pop-up
  opens. The shell's are opened by the panel; from outside:
  `gdbus call --session --dest org.kiteos.Shell --object-path /org/kiteos/Shell --method org.gtk.Actions.Activate NAME [] {}`
  with NAME one of `quick-settings`, `calendar`, `close-popups`.
- **OSD**: `kite-shell` actions `volume-up`, `volume-down`, `volume-mute`,
  `mic-mute`, `brightness-up`, `brightness-down` change the value AND show the
  pop-up; the compositor's keys call them through `/usr/bin/kite-shell-action NAME`.
- **Lock**: `/usr/bin/kite-lock` locks now and returns once the screen is
  covered (so `swayidle before-sleep` can wait for it).
- **Settings**: `/usr/bin/kite-settings [PAGE]` opens the window on a page
  (`network`, `bluetooth`, `display`, `sound`, `appearance`, `battery`,
  `keyboard`, `touchpad`, `datetime`, `users`, `apps`, `drivers`, `about`).
- **Compositor settings** (keys, touchpad, displays, animations): never edit
  `wayfire.ini` by hand from a part. Call
  `kite-shell-config set SECTION KEY VALUE` / `get` / `unset`; it writes the
  user's choices to `~/.config/kite/shell.ini` and rebuilds
  `~/.config/kite/wayfire.ini` (base file + choices), which Wayfire reloads at
  once.
- **Compositor actions**: `kite-wf call METHOD [JSON]` talks to Wayfire's IPC
  socket (`scale/toggle`, `wm-actions/toggle_showdesktop`, `window-rules/list-views` ...).
- **Power state**: `/run/kite/power` (`saving`, `balanced`, `ac`, `full`) and
  `kite-power` (kite-system) are the only source; pkexec with the polkit
  actions that already exist.

## The test rig

`tests/rig/` is a Debian 13 container with a headless Wayfire, shown in a
browser: `tests/rig/rig.sh build`, `up NAME PORT`, then inside: `rig-sync`
(copy the package trees to /), `rig-session kite` (start the desktop),
`rig-env CMD` (run a command in the session), `rig-shot NAME` (screenshot to
`tests/rig/out/NAME.png`). Input: `rig-env wtype ...` (keys) and
`rig-env wlrctl pointer ...` (mouse). It draws with software OpenGL: it proves
behaviour and looks, never speed or battery use.

### Who owns which files (parallel work, 2026-12-01)

| Area | Files |
|---|---|
| Session and compositor (main session) | `kite-session`, `kite-autostart`, `kite-shell-init`, `kite-shell-config`, `kite-wf`, `wayfire*.ini`, `autostart-skip`, `DEBIAN/*`, `tests/rig/*`, this file |
| Shell A: panel | `kite-shell`, `kiteshell/{__init__,app,panel,taskbar,tray,clock,quick,wallpaper,popup}.py`, `shell.css`, `/usr/bin/kite-shell-action` |
| Shell B: notifications, OSD, Start | `kiteshell/{notify,osd,media}.py`, `notify.css`, `kite-start`, `kite-screenshot` |
| Lock and login | `kite-lock`, `/usr/bin/kite-lock`, `kite-greeter`, `kite-idle`, `/usr/sbin/kite-session-switch`, `greetd.toml`, `lock.css`, `/etc/pam.d/kite-lock` |
| Settings | `kite-settings`, `/usr/bin/kite-settings`, `kitesettings/**`, `settings.css`, `xdg/applications/kite-settings.desktop` |

Shell modules share one `Gtk.Application`: each has `start(app)` (called once
from `kite-shell` after the application has started; a missing or broken module
is logged and skipped, the rest of the shell still runs) and can be run alone
with `python3 -m kiteshell.NAME` from `/usr/lib/kite/shell`.

`kiteshell/media.py` is the one place that reads and sets volume and
brightness: `media.volume()` and `media.brightness()` return GObjects with the
properties `available`, `percent` (0-100), `muted` (volume; `mic_muted` too),
the methods `set_percent(n)`, `step(delta)`, `toggle_mute()`,
`toggle_mic_mute()`, and a `changed` signal. They listen for outside changes
by events (`pactl subscribe`, a Gio monitor on the backlight file), only
while something is connected to `changed`.

`~/.config/kite/desktop.json` holds what the shell draws: `{"wallpaper":
"/path.jpg"}` for now. Settings writes it (whole file, renamed into place);
the shell watches it with a Gio file monitor and runs
`/usr/lib/kite/desktop/kite-accent` after a wallpaper change.

## State and open points

**2026-12-01, first hours.** Checkpoint 1: the rig, the session and the
compositor's settings work. In the rig the KiteOS session starts Wayfire with
KiteOS's settings, apps come up in Fluent-Light with Papirus icons, the IPC
answers (`kite-wf views`). The shell, Start, lock screen, login screen and
Settings are being written in parallel (table above); none exists yet.

Found on the way:
- **Wayfire in Docker Desktop**: the WSL kernel's virtual GPU (vgem) is on the
  "faux" bus, which Debian 13's libdrm cannot identify, and dumb buffers are
  refused on render nodes. The rig points `renderD128` at the primary node
  (`tests/rig/in/entry`) and sets `WLR_RENDER_DRM_DEVICE=/dev/dri/card0`.
- Wayfire logs "The option command/..._binding_X is neither specified nor has
  a default value" for every command: harmless, stock configs do it too.
- **Open: title bars.** Wayfire 0.9's `decoration` draws white title text
  whatever the bar's colour, and no shadows. Light bars are unreadable. To
  decide: dark bars, client-side decorations (GTK draws Fluent's), or a
  decoration plug-in of our own.
- **Open: touchpad gestures** (three-finger swipe to Task view): port
  kite-gestures to call `kite-wf call scale/toggle`.
- **Open: accent colour** (kite-accent uses xfconf; needs a GSettings path),
  vivid colours (xrandr CTM has no Wayland equivalent in Wayfire 0.9),
  desktop-in-memory protection (kite-ui-protect names xfwm4 and picom).
- Nothing here has run on real hardware. Smoothness and battery use can only
  be judged on the Chromebook.
