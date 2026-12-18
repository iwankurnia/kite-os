# The Android app windows' patch

`kite-android` shows each Android app in its own KiteOS window through
[waydroid-app-displays](https://github.com/TechyAditya/waydroid-app-displays): one Android display and one
Wayland window per app, with Android's own pictures handed to Wayfire as they are (nothing is encoded).

**That project has no licence.** Its code is not in this repository and neither is anything built from it:
`scripts/build-android-windows.sh` fetches it at a pinned commit, adds the patches here (`*.patch`, in order) and builds it on the
computer that makes the package. A `kite-android` .deb built with it is for the owner's own computers; it must not
go on a public release until its author allows it (or KiteOS has a service of its own).

The patches (`01-kiteos.patch` the first three):
- takes minigbm's graphics memory (Intel and AMD), which the project refuses;
- keeps its files in `/data/kite-android`;
- adds `action=` and `data=` to `launch`, so App info and store links open in a window too;
- `02-hidden-screen.patch`: moves what apps open by themselves on Android's own screen (display 0, which no window
  shows), such as microG's reCAPTCHA or a sign-in page, into the app's window, opening one if needed; it looks only
  after a change of Android's tasks, never on a timer, and `persist.waydroid.hidden_screen_windows=false` turns it off.

**Keeping a copy (owner, 2026-12-18):** so that the build never depends on the author's repository still being
there, `scripts/build-android-windows.sh --vendor` copies the pinned commit to `third_party/waydroid-app-displays/`,
and the build then uses that copy. Commit it **only while this repository is private**: the project has no licence,
so a public copy would publish someone else's code without permission.
