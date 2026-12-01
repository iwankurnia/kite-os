# KiteOS: notes for Claude Code

KiteOS is a lightweight Debian 13 ("trixie") distribution for laptops and
desktop computers with Intel or AMD processors, with good battery life as a
goal on all of them. It began on, and must keep working on, the owner's
**HP Chromebook 11 G8 EE** (board VORTICON, Gemini Lake N4020, 4 GB RAM,
32 GB eMMC, MrChromebox UEFI firmware); his **Lenovo Yoga Slim 7 14IMH9**
(83CV, Core Ultra 7 155H, Secure Boot on) is the second machine it is checked
on. It is built as a live/installer ISO with live-build and Calamares.

**Read [docs/HANDOFF.md](docs/HANDOFF.md) first.** It has the full history,
decisions, test results, known issues and the open to-do list from the session
that built this.

## Conventions
- Prose, UI text, comments and docs use **British English**. Code identifiers stay as they are.
- **Many computers, by detection** (owner, 2026-12-01): nothing may assume the Chromebook. Find out what
  the hardware is and has (`/sys`, DMI, the drivers loaded) and act on that; a setting for one model goes
  in a table that does nothing elsewhere (`/usr/share/kite/hardware/quirks`, `kite-chromebook`). Firmware
  for all hardware is on the ISO (`kite-firmware.list.chroot`); the installer keeps what a computer uses
  (`kite-drivers`). Every change still has to leave the Chromebook as it was.
- Keep the system light: no Recommends, no docs, nothing always-on that the owner didn't ask for.
- **Battery first** (owner, 2026-12-01): every new feature is built with the battery in mind. Wait for events
  (D-Bus signals, udev, inotify, `xfconf-query -m`) instead of polling on a timer; no new always-running
  process, timer or animation loop without saying what it costs; anything that does run while idle should
  slow down or stop in Battery saver (`/run/kite/power` says `saving`, `balanced`, `ac` or `full`); new
  hardware features go through `kite-power` so the three power modes cover them. Say in the hand-off what
  the feature costs on battery and how that was measured (or that only the device can tell).
- Never commit build output (`out/`, `live/chroot`, `live/binary`, `live/cache`, generated `live/config/*`; see `.gitignore`).
- Vendor signing keys are checked by key ID in `scripts/fetch-vendor-keys.sh`. If a vendor rotates a key, verify it against the vendor's website before updating the ID.

## Commands
```bash
sudo tests/run-all.sh                 # shellcheck + XML/YAML + unit/integration tests (must pass)
sudo ./build.sh                       # build the ISO in a debian:trixie container -> out/
sudo tests/test-packages-chroot.sh trixie https://deb.debian.org/debian   # install test of the .debs
tests/vm/kitevm.py --help             # drive a QEMU test VM (boot, click, type, OCR, serial shell)
```

## Layout
- `packages/kite-*`: the four KiteOS .deb packages (system, chromebook, desktop, storage), built by `scripts/build-packages.sh`
- `live/config/package-lists/`: what the ISO carries: base, firmware (also read by `scripts/fetch-firmware.sh`), peripherals, desktop, apps
- `patches/<package>/`: KiteOS patches to Debian packages, built by `scripts/build-patched.sh` under a kite-* name (kite-docklike = xfce4-docklike-plugin with fixed-height previews)
- `live/`: live-build config: package lists, hooks, Calamares config and branding, boot menu theme
- `artwork/`: SVG sources; `render.sh` renders PNGs
- `tests/`: unit tests, VM driver (`tests/vm`), measurement helpers (`tests/measure`)
- `docs/`: user docs, `TEST-REPORT.md`, `HANDOFF.md`
