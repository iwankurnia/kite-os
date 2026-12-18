#!/bin/bash
# Build the Debian packages KiteOS ships as its own, from Debian's source at a
# version KiteOS has tried: the patches in patches/<source package>/ (if any)
# are added to its debian/patches, the version gets +kite<N>, and each binary
# package KiteOS ships is renamed to a kite-* name that Provides, Conflicts
# with and Replaces Debian's. So an update to Debian's (or upstream's) package
# never installs over KiteOS's, and kite-update carries it like the other
# kite-* packages.
# The source comes from snapshot.debian.org, which keeps every version for
# good, by the SHA-1 of each file listed in patches/<source>/SOURCE: a new
# Debian upload (a backports update, a security fix) changes nothing here.
# To move to a newer version: list its files in SOURCE (snapshot.debian.org's
# /mr/package/<source>/<version>/srcfiles?fileinfo=1 gives them), check the
# patches still apply, change the version below, raise the KiteOS revision,
# and try it in the VMware test VM.
# Run as root on Debian 13 (build.sh and build-debs.sh run it in their
# container): it installs the build dependencies. Sources are built in the
# order below, and each one's -dev packages (and the libraries they need) are
# installed before the next, so a library KiteOS holds is built against KiteOS's.
#   scripts/build-patched.sh [OUT_DIR]
set -euo pipefail
REPO=$(cd "$(dirname "$0")/.." && pwd)
OUT=${1:-$REPO/out/debs}
mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)
SNAPSHOT=${KITE_SNAPSHOT:-https://snapshot.debian.org/file}

# Debian source | its version | KiteOS revision | KiteOS name=Debian name[,...] of the binary packages shipped
# The KiteOS Android Subsystem's own (owner, 2026-12-18: "include waydroid
# and other component that in kite-android to kite os repo, since we dont
# want new release will break the one that we've work on"): Waydroid and its
# binder libraries as tried from trixie-backports, lxc, and bindfs with its
# fuse 2 library. They go with kite-android only, never on the ISO
# (scripts/android-packages.list; build.sh leaves them out).
PATCHED=(
    "libglibutil|1.0.83-4~bpo13+1|1|kite-libglibutil1=libglibutil1"
    "libgbinder|1.1.54-3~bpo13+1|1|kite-libgbinder1=libgbinder1"
    "python-gbinder|1.3.1+ds-2~bpo13+1|1|kite-python3-gbinder=python3-gbinder"
    "waydroid|1.6.3+ds-3~bpo13+1|1|kite-waydroid=waydroid"
    "fuse|2.9.9-9|1|kite-libfuse2t64=libfuse2t64"
    "bindfs|1.14.7-1.1|1|kite-bindfs=bindfs"
    "lxc|1:6.0.4-4+deb13u4|1|kite-lxc=lxc,kite-liblxc1t64=liblxc1t64,kite-liblxc-common=liblxc-common"
)
if [ ${#PATCHED[@]} -eq 0 ]; then
    echo "no patched Debian packages to build"
    exit 0
fi

export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -y -q --no-install-recommends dpkg-dev build-essential devscripts equivs curl ca-certificates

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
chmod 755 "$WORK"

# fetch SOURCE_DIR DEST: Debian's source files listed in SOURCE_DIR/SOURCE.
fetch() {
    local list=$1/SOURCE dest=$2 sha name
    [ -f "$list" ] || { echo "build-patched: $list is missing" >&2; exit 1; }
    while read -r sha name; do
        case $sha in ''|'#'*) continue ;; esac
        curl -fsSL --retry 3 -o "$dest/$name" "$SNAPSHOT/$sha"
        echo "$sha  $dest/$name" | sha1sum -c --quiet - \
            || { echo "build-patched: $name is not the file KiteOS pinned" >&2; exit 1; }
    done < "$list"
}

# rename_stanza CONTROL DEB BIN VERSION: binary package DEB becomes BIN, which
# Provides DEB (= VERSION), Conflicts with and Replaces it; fields the stanza
# has already are added to, never written twice.
rename_stanza() {
    python3 - "$@" <<'PY'
import re, sys
path, deb, kite, version = sys.argv[1:]
text = open(path, encoding="utf-8").read()
stanzas = re.split(r"\n\s*\n", text.strip("\n"))
for i, s in enumerate(stanzas):
    lines = s.split("\n")
    if lines[0] != "Package: " + deb:
        continue
    lines[0] = "Package: " + kite
    add = {"Provides": "%s (= %s)" % (deb, version), "Conflicts": deb, "Replaces": deb}
    for field, value in add.items():
        for n, line in enumerate(lines):
            if line.startswith(field + ":"):
                j = n + 1
                while j < len(lines) and lines[j][:1] in (" ", "\t"):
                    j += 1
                lines[j - 1] = lines[j - 1].rstrip(",") + ","
                lines.insert(j, " " + value)
                break
        else:
            lines.insert(1, "%s: %s" % (field, value))
    for n, line in enumerate(lines):
        if line.startswith("Description:"):
            lines[n] = line + " (KiteOS build)"
            break
    stanzas[i] = "\n".join(lines)
open(path, "w", encoding="utf-8").write("\n\n".join(stanzas) + "\n")
PY
}

for p in "${PATCHED[@]}"; do
    IFS='|' read -r pkg ver rev pairs <<< "$p"
    new="$ver+kite$rev"
    filever=${new#*:}                         # file names leave the epoch out
    echo "==> $pkg $new (Debian's $ver${pairs:+, as $pairs})"
    src=$WORK/$pkg
    mkdir -p "$src"
    fetch "$REPO/patches/$pkg" "$src"
    dsc=$(find "$src" -maxdepth 1 -name '*.dsc' | head -n1)
    (cd "$src" && dpkg-source -q -x "$(basename "$dsc")" tree >/dev/null)
    dir=$src/tree
    shopt -s nullglob
    patches=("$REPO/patches/$pkg"/*.patch)
    shopt -u nullglob
    if [ ${#patches[@]} -gt 0 ]; then
        mkdir -p "$dir/debian/patches"
        for f in "${patches[@]}"; do
            cp "$f" "$dir/debian/patches/"
            basename "$f" >> "$dir/debian/patches/series"
        done
    fi
    {
        printf '%s (%s) trixie; urgency=medium\n\n' "$pkg" "$new"
        printf '  * KiteOS build of Debian %s %s, held at that version.\n' "$pkg" "$ver"
        for f in "${patches[@]}"; do
            printf '  * KiteOS: %s\n' "$(sed -n 's/^Description: //p' "$f")"
        done
        printf '\n -- KiteOS <6760806+iwankurnia@users.noreply.github.com>  %s\n\n' "$(date -R)"
        cat "$dir/debian/changelog"
    } > "$WORK/changelog" && mv "$WORK/changelog" "$dir/debian/changelog"
    # Each binary package KiteOS ships, under its KiteOS name, standing in for
    # Debian's (the source's other packages, such as -dev, stay Debian's names
    # and are only used to build the next source).
    IFS=',' read -r -a renames <<< "$pairs"
    bins=()
    for pair in "${renames[@]}"; do
        bin=${pair%%=*} deb=${pair#*=}
        bins+=("$bin")
        grep -qx "Package: $deb" "$dir/debian/control" \
            || { echo "build-patched: $pkg has no binary package $deb" >&2; exit 1; }
        rename_stanza "$dir/debian/control" "$deb" "$bin" "$new"
        sed -i "s#debian/$deb/#debian/$bin/#g; s#debian/$deb\\.#debian/$bin.#g; s#-p$deb\\b#-p$bin#g; s#-p $deb\\b#-p $bin#g; s#--package=$deb\\b#--package=$bin#g" \
            "$dir/debian/rules"
        for f in "$dir/debian/$deb".*; do
            suffix=${f##*/"$deb".}
            case $suffix in [0-9]*) continue ;; esac  # a manual page (waydroid.1), not debhelper's
            [ -e "$f" ] && mv "$f" "$dir/debian/$bin.$suffix"
        done
        if [ -f "$dir/debian/$bin.lintian-overrides" ]; then
            sed -i "s/^$deb:/$bin:/; s/^$deb /$bin /" "$dir/debian/$bin.lintian-overrides"
        fi
    done
    (cd "$dir" && mk-build-deps -i -r -t 'apt-get -y -q --no-install-recommends' debian/control \
        >"$WORK/$pkg-deps.log" 2>&1) || { tail -n 40 "$WORK/$pkg-deps.log" >&2; exit 1; }
    (cd "$dir" && dpkg-buildpackage -b -us -uc -j"$(nproc)" >"$WORK/$pkg.log" 2>&1) \
        || { tail -n 60 "$WORK/$pkg.log" >&2; exit 1; }
    for bin in "${bins[@]}"; do
        ls "$src/${bin}_${filever}_"*.deb >/dev/null 2>&1 \
            || { echo "build-patched: no $bin was built" >&2; exit 1; }
        cp "$src/${bin}_${filever}_"*.deb "$OUT/"
        echo "built $OUT/$(cd "$src" && ls "${bin}_${filever}_"*.deb)"
    done
    # what the next sources build against: this one's -dev packages and libraries
    [ "$p" = "${PATCHED[-1]}" ] && continue
    mapfile -t next < <(find "$src" -maxdepth 1 -name '*.deb' \( -name '*-dev_*' -o -name 'kite-lib*' \) | sort)
    if [ ${#next[@]} -gt 0 ]; then
        apt-get install -y -q --no-install-recommends "${next[@]}" >"$WORK/$pkg-inst.log" 2>&1 \
            || { tail -n 30 "$WORK/$pkg-inst.log" >&2; exit 1; }
    fi
done
