# KiteOS

A lightweight Linux distribution based on **Debian 13 "trixie"** for laptops
and desktop computers with Intel or AMD processors. It began on the **HP
Chromebook 11 G8 EE** (board `VORTICON`, Intel Celeron N4020 "Gemini Lake",
4 GB RAM, 32 GB eMMC), which it still fits, and is also set up for the Lenovo
Yoga Slim 7 14IMH9. The USB stick starts with Secure Boot on or off and
carries firmware for the common Wi-Fi, Bluetooth, graphics and sound chips;
installing keeps what the computer uses, and **Drivers** adds more from the
stick later.

This is the **1.x line** (XFCE, branch `main`); its newest release is
**[KiteOS 1.6.1](https://github.com/iwankurnia/kite-os/releases/tag/v1.6.1)**.
KiteOS 2 has a desktop of its own and lives on branch
[`v2.x`](https://github.com/iwankurnia/kite-os/tree/v2.x); it is a new
installation from its own ISO, and `kite-update` keeps a 1.x computer on 1.x.

| | |
|---|---|
| **Desktop** | XFCE in a Windows-style layout: Fluent theme, Papirus-Light icons, a taskbar with KiteOS Start, search and the apps, hover previews of open windows, a window switcher, Task view and three-finger swipes, and the accent colour taken from the wallpaper. The **Search** key opens Start; `kite-layout desktop` puts the desktop back to the KiteOS defaults. Inter font, twelve KiteOS wallpapers (1920 × 1200, sharp on 16:10 and 16:9 screens), and one look for the login and lock screens (Settings → Login Screen: your picture, the login background). |
| **Boot and login** | Hidden GRUB menu, KiteOS splash screen (Plymouth, early Intel KMS), LightDM (GTK greeter) on a matching background. Finger and face sign-in (Howdy, like Windows Hello) for the lock screen, the login screen and administrator tasks, on computers with a reader or an infrared camera. |
| **Battery and power** | Battery saver, Balanced and Best performance on one slider, a charge limit at about 80 % where the laptop allows it, what each sleep cost, fast screens at 60 Hz in Battery saver, and a second graphics chip that sleeps unless an app asks for it. |
| **Many computers** | Firmware for Intel, AMD and NVIDIA graphics and the common Wi-Fi chips on the stick, Secure Boot and legacy BIOS, NVIDIA's own driver on request, the right screen scale from the first login, printers, scanners, Thunderbolt and USB4 docks, and firmware updates from the maker (**Settings → Firmware Updates**). |
| **Hibernation** | A swap file of RAM (kept free for hibernating) + max(10 GB − RAM, 2 GB) for apps is created at install time, and `resume=` / `resume_offset=` are set up automatically. Closing the lid suspends; after 60 min the machine hibernates. It also hibernates on critical battery and after 30 min idle on battery. Hibernate is also in the power menu. |
| **Low memory** | zswap (zstd-compressed RAM cache in front of the swap file; unlike zram, it works with hibernation), earlyoom to end the biggest browser tab rather than freeze, a small journal, no Recommends and no docs. |
| **Apps** | **Brave**, **ONLYOFFICE Desktop Editors** and **Visual Studio Code** from their vendors' official APT repositories, and **VLC** (the default player for audio and video) and **git** from Debian. Brave's Rewards, Wallet, VPN and Tor are turned off by policy to keep it light. |
| **External storage** | **App Centre** (`kite-app-centre`) finds, installs and removes apps and installs updates. It installs an app to the internal disk, then can copy its program files and/or its settings and data to a USB or SD disk and symlink them back. APT refuses to touch those apps while the disk is unplugged, and their launchers say "connect your disk" instead of failing silently. |
| **Chromebook hardware** | Keyboard via `keyd`: tap Search for the menu, the top row works as printed, Search + top row = F1–F10, Search + Backspace = Delete, Search + arrows = Home/End/PgUp/PgDn. Audio through SOF with the Chromebook UCM profiles (`alsa-ucm-conf-cros`), and the touchpad ignores input while you type. |
| **Installer and updates** | A live USB with a graphical installer (Calamares). Installed computers update KiteOS's own packages with `kite-update` (also **Update KiteOS** in App Centre), from the newest 1.x release; Debian's packages update through APT as usual. |

## Quick start

1. **Chromebooks only: replace the firmware (one-time).** Flash
   MrChromebox's UEFI firmware. The HP Chromebook 11 G8 EE needs its battery
   disconnected while you do it. Follow **[docs/FIRMWARE.md](docs/FIRMWARE.md)**
   carefully. Other computers skip this step.
2. **Get the ISO** from the
   [1.6.1 release](https://github.com/iwankurnia/kite-os/releases/tag/v1.6.1).
   It is about 2.4 GB, so it comes in parts; join them and check the result:
   ```bash
   cat kiteos-1.6.1-amd64.iso.part* > kiteos-1.6.1-amd64.iso
   sha256sum -c kiteos-1.6.1-amd64.iso.sha256
   ```
   On Windows: `copy /b kiteos-1.6.1-amd64.iso.part00 + kiteos-1.6.1-amd64.iso.part01 kiteos-1.6.1-amd64.iso`.
   To build it yourself, run `sudo ./build.sh` (see [docs/BUILD.md](docs/BUILD.md)).
3. **Write the ISO to a USB stick**, plug it in, power on and choose the USB
   drive from the boot menu (**Esc** on the Chromebook). The live desktop
   starts. Click **Install KiteOS** (the first pinned app). See
   [docs/INSTALL.md](docs/INSTALL.md).
4. After the first reboot, check hibernation:
   ```bash
   sudo kite-hibernate-setup --check
   ```
5. Later, update KiteOS's own packages with `sudo kite-update` (or from App
   Centre).

## Using it

- [docs/USING.md](docs/USING.md) covers the layouts, the keyboard, hibernation, and installing apps on an external disk.
- [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) covers audio, keyboard, hibernation, the splash screen, login, and recovery.
- [docs/release-notes/](docs/release-notes/) and the [GitHub releases](https://github.com/iwankurnia/kite-os/releases) say what changed in each release.

## Why these choices

| Constraint | Decision |
|---|---|
| 4 GB RAM, of which Brave needs most | XFCE (X11) instead of GNOME or Plasma. Short window animations come from picom, with XFCE's own compositor taking over if picom cannot run (or with `ANIMATIONS=0` in `/etc/kite/display.conf`). Session saving is off. |
| Hibernation must work | ext4 root and a swap file (not zram), resume configured by `kite-hibernate-setup`. zswap supplies the compression that zram would have. Suspend-then-hibernate only switches on once resume is verified, so a broken setup can't leave the lid doing nothing. |
| 32 GB eMMC | `--no-install-recommends` throughout, no package docs, firmware the computer does not use removed after installing, weekly `fstrim` instead of continuous discard, journal capped at 64 MB, and the installer removes itself after installing. |
| Slow eMMC | `noatime`, earlier dirty-page writeback, and `vm.swappiness=100` (swapping into zswap is cheaper than re-reading files from eMMC). |
| Chromebook keyboard and audio | The top-row layout is read from firmware (`function_row_physmap`) at every boot. Audio UCM files are applied only on Google hardware and re-applied after `alsa-ucm-conf` upgrades. |

## Repository layout

```
build.sh                    ISO build entry point (runs live-build in a Debian 13 container)
packages/
  kite-system/              hibernation, zswap, memory/OOM tuning, power modes, drivers, boot splash, GRUB, kite-update
  kite-chromebook/          keyd keyboard map generator, Chromebook audio UCM, libinput quirk
  kite-desktop/             XFCE desktop layout, Start, Task view, switcher, Settings pages, login screens, artwork
  kite-storage/             kite-storage CLI + App Centre (GTK 3), APT safety hooks
live/                       live-build config, Calamares installer config and branding
patches/                    KiteOS patches to Debian packages (docklike taskbar, power manager, screensaver)
scripts/                    package build, patched Debian packages, Howdy, firmware list, vendor repository keys
artwork/                    SVG sources for the logo, wallpaper, splash (render.sh → PNGs)
tests/                      unit/integration tests and a UI preview renderer
.github/workflows/          build the ISO and packages, VM test
```

## Status

**Releases:** pushing a `v1.*` tag runs the tests and builds the packages and
the ISO on GitHub; a virtual machine then boots, installs and checks it. 1.x
releases are created with `--latest=false`: GitHub's Latest is the newest 2.x
release.

**Tested:** 1.x runs on the HP Chromebook 11 G8 EE. The first full test in a
UEFI virtual machine (4 GB RAM, 2 CPUs, 1360×768) covered the boot menu,
splash, live desktop, every app, the installer, the installed system's boot
and login, hibernate and resume, and apps on a USB stick; its results and the
problems found and fixed are in **[docs/TEST-REPORT.md](docs/TEST-REPORT.md)**.
The 1.6.0 drivers, Secure Boot, legacy BIOS and sign-in work has been tried in
virtual machines only.

At a glance (measured for that first test, before 1.6.0 added firmware and
sign-in): the whole system uses **640 MiB of RAM at idle** (3.3 GB free),
about **950 MiB with Brave and 5 tabs**, and about **1.4 GB with Brave and
ONLYOFFICE** both open. Installed size is **3.75 GB** plus a 5 GB hibernation
swap file, leaving **21 GB free** on the 32 GB eMMC.

## Continuing development

See [docs/HANDOFF.md](docs/HANDOFF.md) for the full project state, decisions,
gotchas and to-do list. `CLAUDE.md` gives Claude Code the same pointers.

## Credits

- [MrChromebox](https://mrchromebox.tech) UEFI firmware.
- Audio UCM profiles from [WeirdTreeThing/alsa-ucm-conf-cros](https://github.com/WeirdTreeThing/alsa-ucm-conf-cros) (BSD-3-Clause, vendored at a pinned commit).
- Keyboard mapping logic adapted from [WeirdTreeThing/cros-keyboard-map](https://github.com/WeirdTreeThing/cros-keyboard-map) (BSD-3-Clause).
- Debian, XFCE, picom, LightDM, keyd, Calamares and Plymouth; face sign-in uses [Howdy](https://github.com/boltgolt/howdy).
- Desktop layouts from [docker-crd-vstunnel](https://github.com/iwankurnia/docker-crd-vstunnel); Fluent theme by [vinceliuice](https://github.com/vinceliuice) (GPL-3.0) and Papirus icons.

KiteOS is an unofficial personal build. It is not affiliated with Google, HP, Lenovo, Debian, Brave, ONLYOFFICE or Microsoft.
