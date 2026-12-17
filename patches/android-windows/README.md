# The Android app windows' patch

`kite-android` shows each Android app in its own KiteOS window through
[waydroid-app-displays](https://github.com/TechyAditya/waydroid-app-displays): one Android display and one
Wayland window per app, with Android's own pictures handed to Wayfire as they are (nothing is encoded).

**That project has no licence.** Its code is not in this repository and neither is anything built from it:
`scripts/build-android-windows.sh` fetches it at a pinned commit, adds `01-kiteos.patch` and builds it on the
computer that makes the package. A `kite-android` .deb built with it is for the owner's own computers; it must not
go on a public release until its author allows it (or KiteOS has a service of its own).

The patch:
- takes minigbm's graphics memory (Intel and AMD), which the project refuses;
- keeps its files in `/data/kite-android`;
- adds `action=` and `data=` to `launch`, so App info and store links open in a window too.
