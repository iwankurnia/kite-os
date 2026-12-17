# ARM translation: audit and design

Android apps are made for phones, and most phones have ARM processors. Many
apps are written only in Java or Kotlin and run on any processor, but an app
that carries native code (games, media, many messaging and banking apps) runs
only where there is a version of that code for the processor. Waydroid's
Android is built for Intel and AMD processors (x86-64), so an app whose native
code exists only for ARM does not install, or closes at once.

Android has a hook for this, the "native bridge": a translator library that
Android loads into an app that has only ARM libraries, and that translates
their ARM code as it runs. KiteOS 2.1.19 (kite-android 1.1.0) can add one,
switched on in the Android Subsystem.

## Decisions (owner, 2026-12-09)

| Question | Decision |
|---|---|
| Which translator | **By processor:** Google's libndk_translation on AMD, Intel's libhoudini on Intel; none elsewhere. |
| Ship it with KiteOS | **No.** Asked to pack them into kite-android to be safe from dead links, and taken back on the licence fact check below: the download is hardened instead (pinned commit, a SHA-256 for every file, mirrors, the person's own archive). |
| binfmt_misc | **Left out.** Only the translator and Android's ARM libraries go in. |
| Where it is switched on | A switch in the Android Subsystem window, **off by default**, and `androidctl arm on/off`. Set-up stays as it was. |

## The audit (2026-12-09)

### Where the translators come from

The community's Waydroid script (`casualsnek/waydroid_script`, `stuff/ndk.py`
and `stuff/houdini.py`) installs them from two GitHub repositories of the
"supremegamers" group, at fixed commits, checked with MD5:

| | libndk_translation | libhoudini |
|---|---|---|
| Repository | `supremegamers/vendor_google_proprietary_ndk_translation-prebuilt` | `supremegamers/vendor_intel_proprietary_houdini` |
| Commit | `68734c52556d…` (branch `chromeos_zork`) | `2f8f08867118…` (branch `hpe-14`) |
| Taken from | An AMD Chromebook's Android 13 (zork_cheets, ChromeOS R136-16238.47.0) | Google Play Games for PC's Android 14 image (kiwi_x86_64, UKW1.260829.001), houdini 14.0.0 |
| Archive | 17.8 MB zip, SHA-256 `a142d158…` | 75.2 MB zip, SHA-256 `2e82cdc8…` |
| Licence | `ARM_TO_AMD_DBT_LICENSE.txt`: redistribution only together with the sale of an AMD processor, use only on that processor | None at all: Intel keeps every right |

The archives KiteOS pins are byte for byte the ones the community script pins
(same MD5), and the same bytes come from the forks that keep the commit on a
branch (WayDroid-ATV and iphinis for libndk, SGNight for libhoudini).

### Can KiteOS ship them?

No. KiteOS is published as a public GitHub release. Putting either translator
in a KiteOS package would make KiteOS a redistributor: libndk_translation's
licence allows that only with the sale of an AMD processor, and libhoudini has
no licence that allows it at all. A takedown notice could remove the release
or the repository. So the Android Subsystem downloads the translator on the
person's own computer, when they switch it on, and says where it comes from.

### What is in them

Unpacked in a Debian container and checked with `file`, `readelf` and
`strings`:

- **libndk_translation:** 177 files, 43 MB. The translator (x86 and x86-64
  libraries), 22 proxy libraries, Android's own ARM libraries (59 each for
  32 and 64 bit), ARM `linker` and `app_process`, two binfmt runners, the
  binfmt entries and a start-up file.
- **libhoudini:** 650 files, 208 MB. The translator (x86 and x86-64), Android
  14's ARM libraries (318 and 323), the binfmt interpreters `houdini` and
  `houdini64`, the binfmt entries and a start-up file.
- The translators link only to Android's own libraries (`libc`, `libdl`,
  `libm`, `libc++`, `liblog`, `libandroid`, `libcutils`, `libnativehelper`,
  `libz`). No web address, IP address, shell or download command in any of
  them; the only path of note is libndk's `/data/local/tmp/perf-%u.map`, a
  profiler map it writes only when asked.
- The only text files are CPU descriptions, linker configurations, the
  binfmt entries and the start-up files.

This checks what the files are and do on the surface; it does not prove they
are Google's and Intel's unaltered builds. That would mean taking them out of
the original Android images (a ChromeOS recovery image for zork, the Google
Play Games for PC image) and comparing: not done.

### binfmt_misc: left out

Both start-up files (`ndk_translation.rc`, `houdini.rc`) mount
`binfmt_misc` and register ARM executables (`arm_exe`, `arm_dyn`,
`arm64_exe`, `arm64_dyn`) so that Android can start ARM programs directly.
Waydroid's container is not in a user namespace of its own, so it shares the
kernel's binfmt_misc table with KiteOS: the entries would land on KiteOS
itself, point at paths that exist only inside Android, clash with a
`qemu-user` registration, and stay after Android stops. Apps' ARM libraries,
the usual case, are loaded through the native bridge and need none of it, so
KiteOS leaves out the binfmt entries, the start-up files and the two programs
that only binfmt uses (`ndk_translation_program_runner_binfmt_misc*`,
`houdini`, `houdini64`), and the `ro.enable.native.bridge.exec` properties.
An app that starts an ARM program of its own does not work.

## How it works

- `/usr/share/kite/android/arm.conf`: each translator's name, processor,
  library, commit, archive size and SHA-256, and its URLs (the same commit in
  each copy of the repository, tried in order).
- `/usr/share/kite/android/arm/<name>.sha256`: every file KiteOS installs
  (170 for libndk, 643 for libhoudini), with its SHA-256.
- Switching on (`kite-android-setup arm-on`, root through pkexec):
  - picks the translator by `vendor_id` in `/proc/cpuinfo`;
  - downloads the archive from the first URL that works, resuming and
    checking it;
  - stops Android;
  - writes each listed file below `/var/lib/waydroid/overlay/system` while
    checking its SHA-256, and puts none in place unless every one is right
    (never through a link);
  - records `/var/lib/kite/android/arm.json`;
  - adds the native bridge properties to `waydroid.cfg` (`helper.configure`,
    so a change of Android keeps them) and runs `waydroid upgrade -o`.
- **Use an archive file…** appears after a download that did not work: the
  agent opens the person's file as that person and passes it to
  `kite-android-setup arm-file` on stdin, so the root helper never takes a
  path. The file's archive checksum is not required; every file in it is
  still checked against the list.
- Switching off removes exactly the listed files, the folders they leave
  empty, the state file and the properties. **Erase** keeps it (it lives in
  the system part); removing the Android Subsystem takes it with the rest of
  `/var/lib/waydroid`.

## Battery

Nothing runs for ARM translation on its own. While an app with ARM code is
open, its native code runs translated, which costs more processor time (and
so battery) than the same app made for the computer; how much depends on the
app. Android still pauses 10 seconds after its last window closes and stops 5
minutes later.
