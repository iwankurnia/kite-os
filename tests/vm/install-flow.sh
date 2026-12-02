#!/bin/bash
# Drive the KiteOS installer (Calamares) in a running live VM, the way a person
# would: click through Welcome, Location, Keyboard, Partitions (erase disk),
# fill in the user page, confirm, and wait until it has finished.
#   install-flow.sh VMNAME [FULLNAME LOGIN HOSTNAME PASSWORD]
# KITE_INSTALL_X/Y: where "Install KiteOS" is on the live taskbar.
set -euo pipefail
cd "$(dirname "$0")"
VM=$1
FULL=${2:-Kite Tester} LOGIN=${3:-tester} HOST=${4:-kiteos-test} PASS=${5:-kitepass1}
k() { ./kitevm.py "$@"; }
# The buttons are found by OCR (kitevm.py: the accent-filled "Next" and
# "Install" too), not by coordinates: the installer's size and layout follow
# its branding (2026-12-02: 1100 x 660, side bar in QML).
next() { k clicktext "$VM" 'Next' 60 --last >/dev/null; sleep "${1:-8}"; }

# The live session: a 40 px taskbar at the bottom with its buttons centred:
# Start, Task view, then the pinned apps, "Install KiteOS" first (the shell
# pins it whenever its launcher exists). With Brave, ONLYOFFICE, Files,
# Terminal, App Centre and Settings pinned too that is nine 46 px buttons
# round the middle of a 1360 px screen, so "Install KiteOS" is the third,
# at x = 596 in the CI run of 2026-12-02 (KITE_INSTALL_X/Y move it).
k click "$VM" "${KITE_INSTALL_X:-596}" "${KITE_INSTALL_Y:-748}"   # "Install KiteOS"
k wait "$VM" 'Welcome to the' 600 >/dev/null
sleep 5
next; next; next                                      # Welcome -> Location -> Keyboard -> Partitions
k clicktext "$VM" 'Erase disk' 60 >/dev/null; sleep 3
next                                                  # -> Users
k clicktext "$VM" 'What is your name' 60 --dy 26 >/dev/null
k type "$VM" "$FULL"
k keys "$VM" tab; k keys "$VM" ctrl-a; k type "$VM" "$LOGIN"
k keys "$VM" tab; k keys "$VM" ctrl-a; k type "$VM" "$HOST"
k keys "$VM" tab; k type "$VM" "$PASS"
k keys "$VM" tab; k type "$VM" "$PASS"
sleep 3
next 15                                               # -> Summary
k move "$VM" 4 4; sleep 1
k clicktext "$VM" '^[^a-z]*Install[^a-z]*$' 30 --filled >/dev/null || k keys "$VM" alt-i
sleep 6
k clicktext "$VM" 'Install Now' 30 >/dev/null || k keys "$VM" alt-i   # the question
echo "installing since $(date +%H:%M)"
k wait "$VM" 'All done|Installation Failed|has been installed' 7200 --nudge >/dev/null
k ocr "$VM" | grep -iE 'done|fail|error|installed' | head -5
