#!/bin/bash
# Build the service that shows Android apps in their own KiteOS windows, for
# kite-android: packages/kite-android/usr/lib/kite/android/windows/
# (git-ignored; scripts/build-packages.sh packs it when it is there).
#   scripts/build-android-windows.sh
# Fetches waydroid-app-displays at a pinned commit, adds
# patches/android-windows/*.patch and runs its own build.sh, which downloads
# Google's NDK and the rest of its tools (about 450 MB, each checked).
# Needs: git, java (17 or later), wayland-scanner, wayland-protocols, unzip,
# make, a C compiler. TOOLS=DIR reuses tools downloaded before;
# WAYLAND_SCANNER and WAYLAND_PROTOCOLS name copies outside the usual places.
#
# The project has NO LICENCE (patches/android-windows/README.md): what this
# builds is for the owner's own computers, never for a public release.
set -euo pipefail
REPO=$(cd "$(dirname "$0")/.." && pwd)
URL=https://github.com/TechyAditya/waydroid-app-displays.git
COMMIT=45fa4ffe825d2fd0cd7b48101a7d8159d8af93ab
WORK=$REPO/out/android-windows
DEST=$REPO/packages/kite-android/usr/lib/kite/android/windows

VENDOR=$REPO/third_party/waydroid-app-displays
if [ "${1:-}" = "--vendor" ]; then
    rm -rf "$VENDOR"
    git init -q "$VENDOR"
    git -C "$VENDOR" fetch -q --depth 1 "$URL" "$COMMIT"
    git -C "$VENDOR" checkout -q FETCH_HEAD
    [ "$(git -C "$VENDOR" rev-parse HEAD)" = "$COMMIT" ]
    rm -rf "$VENDOR/.git"
    echo "$COMMIT" > "$VENDOR/KITEOS-PINNED-COMMIT"
    echo "copied $URL at $COMMIT to $VENDOR: commit it only while the repository is private"
    exit 0
fi

for tool in git java unzip make cc "${WAYLAND_SCANNER:-wayland-scanner}"; do
    command -v "$tool" >/dev/null || { echo "build-android-windows: $tool is missing" >&2; exit 1; }
done

mkdir -p "$WORK"
TOOLS=${TOOLS:-$WORK/tools}
export TOOLS
rm -rf "$WORK/src"
# The repository's own copy when it has one (third_party/, only while the
# repository is private: see patches/android-windows/README.md), so the build
# never depends on the author's repository still being there; else the pinned
# commit from GitHub. `scripts/build-android-windows.sh --vendor` makes the copy.
if [ -f "$VENDOR/KITEOS-PINNED-COMMIT" ]; then
    [ "$(cat "$VENDOR/KITEOS-PINNED-COMMIT")" = "$COMMIT" ] \
        || { echo "build-android-windows: $VENDOR is not commit $COMMIT" >&2; exit 1; }
    mkdir -p "$WORK/src"
    cp -a "$VENDOR/." "$WORK/src/"
    git init -q "$WORK/src"                  # git apply below wants a work tree
else
    git init -q "$WORK/src"
    git -C "$WORK/src" fetch -q --depth 1 "$URL" "$COMMIT"
    git -C "$WORK/src" checkout -q FETCH_HEAD
    [ "$(git -C "$WORK/src" rev-parse HEAD)" = "$COMMIT" ]
fi
for patch in "$REPO"/patches/android-windows/*.patch; do
    git -C "$WORK/src" apply --whitespace=nowarn "$patch"
done
"$WORK/src/build.sh"
mkdir -p "$DEST"
install -m 644 "$WORK/src/build/out/appdisplay.jar" "$WORK/src/build/out/libappdisplay.so" "$DEST/"
rm -rf "$WORK/src"
echo "built $DEST (for your own computers only: see patches/android-windows/README.md)"
