# KiteOS Android Subsystem: plan and decisions

**Back since 2026-12-18 (kite-android 1.2.0)** after it was dropped on 2026-12-10: the owner asked for it again once a
test on the Fujitsu showed apps with their tablet layout, video and KiteOS's title bar. What changed is under
[Decisions, 2026-12-18](#decisions-2026-12-18); where the two tables differ, that one holds.

Android apps as KiteOS windows through Waydroid, as an opt-in extra like KiteOS Phone. Planned with the owner on
2026-12-09 (grill); built and tried in the VMware test VM the same day. The user guide is [USING.md](USING.md);
the state and measurements are in [HANDOFF.md](../HANDOFF.md#kiteos-android-subsystem-2026-12-09-2x-opt-in-package-kite-android).

## Decisions (owner, 2026-12-09)

| Question | Decision |
|---|---|
| Google | Both, chosen at set-up: **Android only** (VANILLA, chosen at first) or **With Google Play** (GAPPS, with the Android ID register step). |
| Windows | Each app in its own window; a link or button that opens another app opens it in a new window; plus one window with Android's own screen (`androidctl full`). |
| Store | F-Droid installed at the first start of Android only, plus APK files (double-click in Files, or **Install app file…** in the manager). |
| Name | "KiteOS Android Subsystem": package `kite-android`, App Centre "KiteOS Android Subsystem", manager "Android Subsystem", CLI `androidctl`, agent `kite-androidd` on the session bus as `org.kiteos.Android1`. |
| Waydroid source | Debian trixie-backports, added by `kite-update --add kite-android` for Waydroid's packages only (APT pin), taken away by `--remove`. Not on the ISO. |
| Android image | Pinned per KiteOS release (`/usr/share/kite/android/images.conf`: URL, size, SHA-256); a newer pin offers "Update Android" and keeps apps and data. |
| Idle | Freeze (cgroup freezer) 10 s after the last Android window closes; stop 5 min later (1 min in Battery saver). |
| Shared folders | Every folder of the home folder is listed with a switch (2.1.19); Downloads, Pictures, Documents and Music are on by default, the rest (Videos included) off. Manager and `androidctl share`. |
| Remove | Takes everything: Android, its apps and their data, Waydroid and the backports source. |
| Testing | Local tests in Docker, plus Waydroid and both images downloaded inside the VMware test VM. |
| ARM translation (2.1.19) | Downloaded on switch-on, never shipped (licences); by processor: libndk_translation on AMD, libhoudini on Intel; binfmt_misc left out; a switch in the manager, off by default. Audit and design in [ARM.md](ARM.md). |

Assumptions not vetoed: a root helper behind pkexec (`kite-android-run`, `kite-android-setup`) with its own polkit
actions; Debian's `waydroid-container.service` disabled (the agent starts the container on demand); Waydroid's
own `Waydroid.desktop` diverted; Waydroid's app launchers rewritten to `androidctl open` with a splash; Android's
system apps hidden from Start but listed in the manager; GPU chosen by detection (software in VMs and on
unsupported chips); clipboard both ways; KiteOS Phone ignores Waydroid's adb device.

## Decisions, 2026-12-18

| Question | Decision |
|---|---|
| Windows | Each app has an Android display and a KiteOS window of its own (`windows.py`, waydroid-app-displays with KiteOS's patch). KiteOS's title bar; the window's size decides between the tablet and the phone layout; pictures are shared, not encoded (scrcpy was tried: the same windows, but 2 to 2.5 processor cores during a video against 0.8). |
| That service's licence | It has none. Not in the repository, nor anything built from it: `scripts/build-android-windows.sh` fetches and builds it. Such a package is for the owner's own computers (he makes the repository private); never on a public release before its author allows it. Without it, the package uses Waydroid's own windows. |
| Google | **With microG only** (owner, later the same day: "only offers micro g version only in kite-android, so we can focus on that"). Android only and With Google Play are no longer offered or pinned; a computer set up with one moves to With microG at the agent's next start, asking for the password once (Android only keeps its apps; Google Play's are erased: another image). |
| Apps with microG | microG (Services, Companion, GsfProxy), Aurora Store, **Morphe** 2.11.0 and Morphe's own microG (MicroG-RE 7.6.2, `app.revanced.android.gms`, which the apps Morphe patches need). Not F-Droid. Each person's Android gets every pinned app it has no record of. |
| microG's switches | Google device registration and Cloud Messaging **on** at set-up, on both microGs (through their settings providers), with no battery limit; then Android **restarts once** (microG's wiki). |
| Restart | **Restart** beside Stop in the Android Subsystem and `androidctl restart`: stops Android, starts it again with the apps (and Android's own screen) that were open; with none open it only stops. |
| Certified-device checks | Not worked around: no borrowed device identity, no keys. X refuses to sign in with microG ("Please use official X apps to proceed or try again later", 2026-12-18); for such apps there is the website or KiteOS Phone. |
| ARM translation | As before: libhoudini on Intel. Google's translator from the emulator's Android 12L image was tried on Intel: X hangs after two or three starts. |
| Android's own screen | Still there (**Open Android**), used for nothing else: closing it can restart Android without a network. The agent notices and stops Android, so that the next app starts it properly. |

## How it fits together

- **kite-androidd** (user service, D-Bus activated, ends after 2 idle minutes): starts and stops the Waydroid
  session, freezes and thaws it by the windows Wayfire reports, keeps Start's launchers in step with Android's
  apps, shows splash windows, mounts the shared folders through the helper once Android's storage is up, and
  serves the manager and `androidctl`.
- **kite-android-run** (root, pkexec): `prepare` (before a start), `share` (once Android runs: bindfs over
  `/data/media/0/<folder>`, which propagates into Android's mount namespace), `release`, `android-id`.
- **kite-android-setup** (root, pkexec): downloads (resumable, checked) and installs the pinned images, runs
  `waydroid init`, writes KiteOS's Waydroid properties (multi-window, GPU), erases and changes images.
- **kite-android** (the manager app), **kite-android-splash**, **androidctl**.

## Waydroid facts this rests on

- In multi-window mode Waydroid's hardware composer gives each Android task a window as big as Android's whole
  display, transparent outside the app, with the input region limited to the app (Android 13 and later). So a
  click beside the app reaches the window behind it, and the window is maximised by Waydroid itself.
- A Wayland window cannot raise itself, so `androidctl open` on an app that is already open focuses its window
  through Wayfire's IPC.
- Android 13's MediaProvider reads `/data/media` through vold's `/mnt/pass_through` bind, made at Android's
  start. Mounts made under the data directory before the container starts are invisible to apps; mounts made
  after Android has started propagate. Hence `share` after "ready", not `prepare`.
- Waydroid's user_manager marks Android's system apps `NoDisplay=true`; KiteOS keeps that.
