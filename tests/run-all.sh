#!/bin/bash
# Lint + all tests that do not need network access. Run as root.
set -euo pipefail
REPO=$(cd "$(dirname "$0")/.." && pwd)
cd "$REPO"
echo "== shellcheck"
# Only the project's own scripts (not live-build's working tree, nor code kept
# exactly as its authors ship it: alsa-ucm-conf-cros, third_party/).
mapfile -t files < <(git ls-files -co --exclude-standard | grep -v -e alsa-ucm-conf-cros -e '^third_party/' |
                     while read -r f; do [ -f "$f" ] && head -c 20 "$f" | grep -qE '^#!/bin/(ba)?sh' && echo "$f"; done)
LC_ALL=C.UTF-8 shellcheck "${files[@]}"
echo "  ok   ${#files[@]} shell scripts"
echo "== XML / YAML / Python"
find packages -name '*.xml' -exec xmllint --noout {} +
python3 - <<'PY'
import glob, yaml
for f in glob.glob("live/config/includes.chroot/etc/calamares/**/*.conf", recursive=True) + \
         glob.glob("live/config/includes.chroot/etc/calamares/**/*.desc", recursive=True):
    yaml.safe_load(open(f))
PY
# Every Python program and module the packages ship (found by "#!...python"
# or ".py", so a moved or new one is never missed), and the howdy self-test.
mapfile -t py < <(find packages -type f ! -path '*/__pycache__/*' ! -path '*/DEBIAN/*' |
                  while read -r f; do case $f in *.py) echo "$f" ;; *) head -c 40 "$f" | grep -qE '^#!.*python' && echo "$f" ;; esac; done)
python3 -m py_compile "${py[@]}" scripts/kite-howdy/selftest.py
echo "  ok   ${#py[@]} Python files compile"
find packages -name __pycache__ -prune -exec rm -rf {} +
echo "  ok"
echo "== package build"
# (no download of the phone tools here: the tests run offline, without curl;
# the release's own package build fetches and checks them)
d=$(mktemp -d); KITE_NO_PHONE_TOOLS=1 scripts/build-packages.sh "$d"; rm -rf "$d"
tests/test-system.sh
tests/test-hardware.sh
tests/test-bios.sh
tests/test-graphics.sh
tests/test-howdy.sh
tests/test-storage.sh
tests/test-shell.sh
tests/test-flavour.sh
tests/test-firewall.sh
