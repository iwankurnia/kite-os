#!/bin/bash
# shellcheck disable=SC2016  # commands in single quotes run inside the VM
# Automated VM test of a KiteOS ISO, for GitHub Actions (KVM) or any Linux
# host with QEMU, OVMF, ImageMagick, tesseract and xorriso:
#
#   tests/vm/ci-vm-test.sh kiteos-X.Y.Z-amd64.iso OUTDIR
#
# Boots the live ISO, runs live-session checks over a serial console, installs
# by clicking through the installer (OCR), boots the installed system, logs in
# and checks it.
# Screenshots, logs and report.md (a pass/fail table) go to OUTDIR. Exit
# status: the number of failed checks (0 = all passed), or 100 when the run
# itself broke.
#
# The serial console is test plumbing: the live system is started with its
# own kernel and console=ttyS0 (so no boot menu there; the boot menu gets its
# own screenshot first), and the installed system gets a serial console added
# from the live session before its first boot. Nothing else is changed.
set -uo pipefail
ISO=$(realpath "$1")
OUT=$(mkdir -p "$2" && realpath "$2")
HERE=$(cd "$(dirname "$0")" && pwd)
export KITEVM_DIR=${KITEVM_DIR:-$OUT/run} KITEVM_RES=1360x768 KITEVM_CPU=${KITEVM_CPU:-host}
mkdir -p "$KITEVM_DIR"
VM=kite
FULL="Kite Tester" LOGIN=tester HOST=kiteos-test PASS=kitepass1
REPORT=$OUT/report.md
FAILS=0
T0=$(date +%s)

k() { "$HERE/kitevm.py" "$@"; }
now() { echo "$(( $(date +%s) - T0 ))s"; }
log() { echo "[$(now)] $*"; }
row() {  # row PASS|FAIL|INFO "check" "detail"
    local mark=ℹ️
    [ "$1" = PASS ] && mark=✅
    [ "$1" = FAIL ] && { mark=❌; FAILS=$((FAILS + 1)); }
    printf '| %s | %s | %s |\n' "$2" "$mark" "${3//|/\\|}" >> "$REPORT"
    log "$1: $2${3:+ — $3}"
}
shot() { k shot "$VM" "$OUT/$1.png" >/dev/null 2>&1 || true; }
# Run a command inside the VM (serial console); prints its output. The command
# is sent as base64, so nothing in it is expanded or unquoted on this side.
vm() {
    local b64
    b64=$(printf '%s' "$1" | base64 -w0)
    k sh "$VM" "echo $b64 | base64 -d | bash" "${2:-120}" 2>&1 | tr -d '\r'
}
# GUI environment for commands run from the serial console.
GUI='export DISPLAY=:0 XAUTHORITY=$HOME/.Xauthority DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus;'
short() { tr '\n' ' ' <<< "$1" | sed 's/  */ /g' | cut -c1-200; }
has() {    # has "check" "command in the VM" "regex"   PASS when the output matches
    local out
    out=$(vm "$2" "${4:-120}")
    if grep -qE -- "$3" <<< "$out"; then row PASS "$1" "$(short "$(grep -E -- "$3" <<< "$out" | head -n1)")"
    else row FAIL "$1" "got: $(short "$out")"; fi
}
lacks() {  # lacks "check" "command in the VM" "regex"  PASS when it does not match
    local out
    out=$(vm "$2; echo __RAN__" "${4:-120}")
    if ! grep -q __RAN__ <<< "$out"; then row FAIL "$1" "command did not finish: $(short "$out")"
    elif grep -qE -- "$3" <<< "$out"; then row FAIL "$1" "found: $(short "$(grep -E -- "$3" <<< "$out" | head -n2)")"
    else row PASS "$1" ""; fi
}
ocr_has() {  # ocr_has "check" "regex"
    if k ocr "$VM" | grep -qiE -- "$2"; then row PASS "$1" ""; else row FAIL "$1" "not on screen"; fi
}
die() { row FAIL "run aborted" "$1"; shot "aborted"; k stop "$VM" >/dev/null 2>&1; finish 100; }
finish() {
    { echo; echo "Failed checks: $FAILS. Run time: $(now)."; } >> "$REPORT"
    cp -f "$KITEVM_DIR"/*.serial.log "$OUT"/ 2>/dev/null || true
    exit "${1:-$FAILS}"
}
wait_desktop() {  # until the window manager and the panel run
    local i
    for i in $(seq 90); do
        vm 'pgrep -x xfwm4 >/dev/null && pgrep -x xfce4-panel >/dev/null && echo UP' 15 | grep -q UP && return 0
        sleep 2
    done
    return 1
}

{
    echo "# KiteOS VM test: $(basename "$ISO")"
    echo
    echo "SHA-256 \`$(sha256sum "$ISO" | cut -d' ' -f1)\`,"
    echo "QEMU $(qemu-system-x86_64 --version | head -n1 | awk '{print $4}'), KVM: $([ -w /dev/kvm ] && echo yes || echo no)."
    echo
    echo "| Check | Result | Detail |"
    echo "|---|---|---|"
} > "$REPORT"

# ------------------------------------------------------------ boot menu --
qemu-img create -q -f qcow2 "$KITEVM_DIR/emmc.qcow2" 32G
k start "$VM" --iso "$ISO" --disk "$KITEVM_DIR/emmc.qcow2" || die "QEMU did not start"
# GRUB boots after 5 s, so a fresh screenshot after the OCR match is often
# already black: keep the frame the OCR read instead.
if k wait "$VM" 'Try or install KiteOS|install KiteOS' 120 >/dev/null; then
    cp "$KITEVM_DIR/$VM.ocr.png" "$OUT/01-boot-menu.png" 2>/dev/null || shot 01-boot-menu
    row PASS "boot menu" "KiteOS entries shown (01-boot-menu.png)"
else shot 01-boot-menu; row FAIL "boot menu" "no 'Try or install KiteOS' entry (01-boot-menu.png)"; fi
k keys "$VM" ret; sleep 2; shot 02-boot-loading
row INFO "boot: screen while Linux loads" "02-boot-loading.png (a black rectangle in 1.3.0)"
sleep 25; shot 03-splash
k stop "$VM"; sleep 2

# -------------------------------------------- boot menu, Secure Boot on --
# The same stick on a firmware that enforces Secure Boot with Microsoft's
# keys, as a new laptop does: it only runs the signed shim, which only runs
# Debian's signed GRUB, which only starts a signed kernel.
SB=0
if [ -f /usr/share/OVMF/OVMF_CODE_4M.secboot.fd ] && [ -f /usr/share/OVMF/OVMF_VARS_4M.ms.fd ]; then
    SB=1; VM=kitesb
    if k start "$VM" --secure-boot --iso "$ISO"; then
        if k wait "$VM" 'Try or install KiteOS|install KiteOS' 120 >/dev/null; then
            cp "$KITEVM_DIR/$VM.ocr.png" "$OUT/04-secure-boot-menu.png" 2>/dev/null || shot 04-secure-boot-menu
            row PASS "Secure Boot on: the stick's boot menu" "the firmware ran the shim and GRUB (04-secure-boot-menu.png)"
        else shot 04-secure-boot-menu; row FAIL "Secure Boot on: the stick's boot menu" "no KiteOS entry (04-secure-boot-menu.png)"; fi
        k keys "$VM" ret; sleep 45; shot 05-secure-boot-live
        row INFO "Secure Boot on: the live system starting" "05-secure-boot-live.png (a kernel GRUB refused would show an error here)"
        k stop "$VM"; sleep 2
    else row FAIL "Secure Boot on: the stick's boot menu" "QEMU did not start with the Secure Boot firmware"; fi
    VM=kite
else row INFO "Secure Boot on" "not tested: this runner's ovmf has no Secure Boot firmware"; fi

# ---------------------------------------------------------- live session --
# live-build may name them with the kernel version (vmlinuz-6.12…).
isofind() { xorriso -indev "$ISO" -find /live -name "$1" 2>/dev/null | tr -d "'" | grep '^/live/' | sort | tail -n1; }
KERN=$(isofind 'vmlinuz*') INITRD=$(isofind 'initrd.img*')
log "live kernel: ${KERN:-?}, initrd: ${INITRD:-?}"
[ -n "$KERN" ] && [ -n "$INITRD" ] || die "no kernel/initrd under /live in the ISO"
xorriso -osirrox on -indev "$ISO" -extract "$KERN" "$KITEVM_DIR/vmlinuz" \
        -extract "$INITRD" "$KITEVM_DIR/initrd.img" > "$OUT/xorriso.log" 2>&1 ||
    die "could not extract the live kernel: $(tail -n2 "$OUT/xorriso.log" | tr '\n' ' ')"
APPEND="boot=live components quiet splash username=kite user-fullname=KiteOS hostname=kiteos locales=en_GB.UTF-8 keyboard-layouts=us console=tty0 console=ttyS0,115200"
k start "$VM" --iso "$ISO" --disk "$KITEVM_DIR/emmc.qcow2" --kernel "$KITEVM_DIR/vmlinuz" \
        --initrd "$KITEVM_DIR/initrd.img" --append "$APPEND" || die "live VM did not start"
k login "$VM" kite live >/dev/null || die "no serial login in the live session"
wait_desktop || die "live desktop did not come up"
log "live desktop up"
sleep 8; shot 10-live-desktop
has   "live: desktop layout" 'cat ~/.config/kite/layout' '^desktop$'
has   "live: picom animations running" 'pgrep -a picom' 'picom --config /etc/kite/picom.conf'
has   "live: xfwm4 compositor off while picom runs" "$GUI"' xfconf-query -c xfwm4 -p /general/use_compositing' '^false'
has   "live: VLC plays audio and video by default" "$GUI"' echo "$(xdg-mime query default video/mp4) $(xdg-mime query default audio/mpeg) $(command -v vlc)"' '^vlc.desktop vlc.desktop /usr/bin/vlc$'
lacks "live: no add-calamares-desktop-icon error" 'cat ~/.xsession-errors 2>/dev/null' 'add-calamares'
has   "live: panel plugins in their own processes (wrappers)" 'echo wrappers=$(pgrep -c -f "xfce4/panel/wrapper")' 'wrappers=[1-9]'
lacks "live: ONLYOFFICE finds all its libraries" 'cd /opt/onlyoffice/desktopeditors && LD_LIBRARY_PATH=$PWD:$PWD/converter ldd DesktopEditors' 'not found'
has   "live: window keys = standard (not a Chromebook)" 'kite-layout keys' 'standard'
has   "live: one key per window action" 'python3 - <<"PY"
import collections, os, xml.etree.ElementTree as E
r = E.parse(os.path.expanduser("~/.config/xfce4/xfconf/xfce-perchannel-xml/xfce4-keyboard-shortcuts.xml")).getroot()
v = [p.get("value") for p in r.findall("./property[@name=\"xfwm4\"]/property[@name=\"custom\"]/property") if p.get("type") == "string"]
d = [a for a, n in collections.Counter(v).items() if n > 1]
print("duplicates:", ", ".join(d) if d else "none")
PY' 'duplicates: none'
has   "live: Start button opens kite-start" 'grep -h ^Exec= ~/.config/xfce4/panel/launcher-*/start.desktop' '^Exec=kite-start$'

# Putting the desktop back (kite-layout desktop) in a running session: each
# time there must still be a window manager, one panel process and the theme.
for i in 1 2; do
    t=$(date +%s)
    vm "$GUI kite-layout desktop" 120 >/dev/null
    took=$(( $(date +%s) - t ))
    sleep 6
    st=$(vm "$GUI"' echo "wm=$(pgrep -cx xfwm4) panels=$(pgrep -cx xfce4-panel) theme=$(xfconf-query -c xfwm4 -p /general/theme) buttons=$(xfconf-query -c xfwm4 -p /general/button_layout)"' 30)
    shot "1$((i + 1))-reapply-$i"
    if grep -q 'wm=1 panels=1' <<< "$st" && grep -qE "theme=(Fluent|KiteOS-Accent-[AB])" <<< "$st"; then
        row PASS "live: kite-layout desktop, run $i" "${took}s, $(short "$st")"
    else
        row FAIL "live: kite-layout desktop, run $i" "${took}s, $(short "$st") (1$((i + 1))-reapply-$i.png)"
    fi
done
vm 'tail -n 30 ~/.cache/kite-layout.log' 30 > "$OUT/kite-layout-log.txt"

# Your own settings stay when the desktop is put back.
vm "$GUI"' xfconf-query -c xfce4-terminal -p /font-name -n -t string -s "DejaVu Sans Mono 13"; xfconf-query -c xsettings -p /Gtk/FontName -s "DejaVu Sans 11"' 30 >/dev/null
vm "$GUI kite-layout desktop" 200 >/dev/null; sleep 6
has "live: Terminal font kept by kite-layout desktop" "$GUI"' xfconf-query -c xfce4-terminal -p /font-name' 'DejaVu Sans Mono 13'
has "live: desktop font kept by kite-layout desktop" "$GUI"' xfconf-query -c xsettings -p /Gtk/FontName' 'DejaVu Sans 11'

# Command-line safety (kite-storage) with a throw-away USB disk.
qemu-img create -q -f raw "$KITEVM_DIR/usb.img" 2G
k usb "$VM" add "$KITEVM_DIR/usb.img"; sleep 5
USBDEV=$(vm 'lsblk -dpno NAME,TRAN | awk '"'"'$2 == "usb" { print $1 }'"'"' | head -n1' 30 | grep '^/dev/' | head -n1)
if [ -n "$USBDEV" ]; then
    has "storage: a blank USB stick can be set up ($USBDEV)" "sudo kite-storage setup $USBDEV --format 2>&1" 'external disk ready' 180
else
    row FAIL "storage: USB disk visible" "no USB disk in lsblk"
fi
has "storage: setup refuses the internal disk" 'sudo kite-storage setup /dev/nvme0n1 --format 2>&1; echo rc=$?' 'built-in|internal disk'
has "storage: move-dir /boot refused" 'sudo kite-storage move-dir /boot 2>&1; test -d /boot -a ! -L /boot && echo STILL-THERE' 'STILL-THERE'
has "storage: move-dir /etc/ssh refused" 'sudo kite-storage move-dir /etc/ssh 2>&1' 'system folder'
has "resource report: --seconds 0 is a usage error" 'kite-resource-report --seconds 0 >/dev/null 2>&1; echo rc=$?' 'rc=2'
vm 'sudo umount /mnt/kite-external 2>/dev/null; true' 30 >/dev/null
k usb "$VM" del >/dev/null 2>&1 || true

# ------------------------------------------------------------- installer --
vm "$GUI"' (setsid kite-install >/tmp/kite-install.log 2>&1 &)' 30 >/dev/null
if ! k wait "$VM" 'Welcome to the' 180 >/dev/null; then
    shot 30-inst-welcome
    vm 'cat /tmp/kite-install.log' 30 > "$OUT/kite-install.log"
    die "installer did not open (kite-install.log)"
fi
sleep 4; shot 30-inst-welcome
ocr_has "installer: welcome wording" 'Welcome to the KiteOS'
VER=$(basename "$ISO" | sed -nE 's/kiteos-([0-9.]+)-amd64\.iso/\1/p')
# A test build (no tag) is named after the day and its installer still shows
# the last release's number: nothing to compare.
if [[ "$VER" =~ ^[0-9]{8}$ ]]; then row INFO "installer: version" "a test build ($VER): not compared"
elif [ -n "$VER" ]; then ocr_has "installer: shows version $VER" "${VER//./\\.}"; fi
next() { k clicktext "$VM" 'Next' 60 --last >/dev/null || die "no Next button ($1)"; sleep "${2:-6}"; }
CLOCK1=$(vm 'date +%H:%M' 20 | grep -E '^[0-9]{2}:[0-9]{2}$' | tail -n1)
next welcome; shot 31-inst-location
ocr_has "installer: Location defaults to Jakarta" 'Jakarta'
CLOCK2=$(vm 'date +%H:%M' 20 | grep -E '^[0-9]{2}:[0-9]{2}$' | tail -n1)
if [ -n "$CLOCK1" ] && [ -n "$CLOCK2" ]; then
    h1=${CLOCK1%%:*} h2=${CLOCK2%%:*}
    if [ $(( (10#$h2 - 10#$h1 + 24) % 24 )) -le 1 ]; then row PASS "installer: live clock unchanged" "$CLOCK1 → $CLOCK2"
    else row FAIL "installer: live clock unchanged" "$CLOCK1 → $CLOCK2"; fi
fi
next location; shot 32-inst-keyboard
next keyboard 8
k clicktext "$VM" 'Erase disk' 60 >/dev/null || row FAIL "installer: Erase disk option" "not found by OCR"
sleep 3; shot 33-inst-partitions
next partitions 8; shot 34-inst-users-empty
# The fields' placeholder text is too pale for OCR: click under the question
# (the first field also has the focus already).
k clicktext "$VM" 'What is your name' 60 --dy 26 >/dev/null || die "users page not found"
k type "$VM" "$FULL"
k keys "$VM" tab; k keys "$VM" ctrl-a; k type "$VM" "$LOGIN"
k keys "$VM" tab; k keys "$VM" ctrl-a; k type "$VM" "$HOST"
k keys "$VM" tab; k type "$VM" "$PASS"
k keys "$VM" tab; k type "$VM" "$PASS"
sleep 3; shot 35-inst-users-filled
next users 8; shot 38-inst-summary
SUMMARY=$(k ocr "$VM")
if grep -q 'English (UK)' <<< "$SUMMARY"; then row FAIL "installer: keyboard stays English (US)" "Summary says English (UK)"
elif grep -q 'English (US)' <<< "$SUMMARY"; then row PASS "installer: keyboard stays English (US)" "on the Summary page"
else row FAIL "installer: keyboard stays English (US)" "keyboard layout not read on the Summary page"; fi
# The sidebar also says "Install": take the button right of "Back".
k clicktext "$VM" '^Back$' 60 --last --dx 86 >/dev/null || die "no Back/Install buttons on the Summary page"
sleep 4; shot 39-inst-confirm
k clicktext "$VM" 'Install Now' 60 >/dev/null || die "no Install Now in the confirm dialog"
TI=$(date +%s)
log "installing"
if k wait "$VM" 'All done|has been installed|Installation Failed' 3600 >/dev/null; then
    shot 40-inst-finished
    k ocr "$VM" | grep -qi 'Installation Failed' && die "installation failed (40-inst-finished.png)"
    row PASS "installer: install finished" "$(( $(date +%s) - TI ))s"
else shot 40-inst-finished; die "install did not finish within an hour"; fi
vm 'sudo cat "$(sudo ls -t /root/.cache/Calamares/session.log /root/.cache/calamares/session.log 2>/dev/null | head -n1)"' 120 > "$OUT/calamares-session.log"
if grep -qiE 'hwclock failed|failed to run command .hwclock' "$OUT/calamares-session.log"; then row FAIL "installer: hwclock" "$(grep -m1 -iE 'hwclock' "$OUT/calamares-session.log" | cut -c1-200)"
else row PASS "installer: hwclock" "no hwclock error"; fi

# Give the installed system a serial console (test plumbing), check its files.
ROOTP=$(vm 'lsblk -pnlo NAME,FSTYPE /dev/nvme0n1 | awk '"'"'$2 == "ext4" { print $1 }'"'"' | head -n1' 30 | grep '^/dev/' | head -n1)
vm "sudo mkdir -p /mnt/t && sudo mount $ROOTP /mnt/t && echo MOUNTED" 60 | grep -q MOUNTED || die "could not mount the installed system ($ROOTP)"
has "installed: hwclock present" 'test -x /mnt/t/usr/sbin/hwclock && echo yes' '^yes$'
vm 'sudo ln -sf /lib/systemd/system/serial-getty@.service /mnt/t/etc/systemd/system/getty.target.wants/serial-getty@ttyS0.service
sudo sed -i "s/^GRUB_CMDLINE_LINUX=\"/GRUB_CMDLINE_LINUX=\"console=tty0 console=ttyS0,115200 /" /mnt/t/etc/default/grub
for d in dev proc sys; do sudo mount --bind /$d /mnt/t/$d; done
sudo chroot /mnt/t update-grub >/dev/null 2>&1; echo grub=$?
for d in dev proc sys; do sudo umount /mnt/t/$d; done
sudo umount /mnt/t' 300 > "$OUT/serial-setup.txt"
k stop "$VM"; sleep 3

# ------------------------------------------------------- installed system --
k start "$VM" --disk "$KITEVM_DIR/emmc.qcow2" || die "installed system did not start"
if k wait "$VM" "$FULL|Password" 600 >/dev/null; then
    sleep 5; shot 50-login; row PASS "installed: login screen" "50-login.png"
else shot 50-login; row FAIL "installed: login screen" "user not shown (50-login.png)"; fi
k type "$VM" "$PASS"; k keys "$VM" ret
k login "$VM" "$LOGIN" "$PASS" >/dev/null || die "no serial login on the installed system"
wait_desktop || row FAIL "installed: desktop came up" "no window manager / panel"
sleep 8; shot 51-desktop
has   "installed: account layout = desktop" 'cat ~/.config/kite/layout' '^desktop$'
has   "installed: window manager running" 'pgrep -x xfwm4 && echo WM' '^WM$'
has   "installed: no failed services" 'n=$(systemctl --failed --no-legend --plain | grep -vc serial-getty); echo failed=$n; systemctl --failed --no-legend --plain' 'failed=0'
has   "installed: picom animations running" 'pgrep -a picom' 'picom --config /etc/kite/picom.conf'
# kite-power must start at boot (v1.5.0 lost it to an ordering cycle): it writes the mode.
has   "installed: kite-power ran at boot (power mode written)" 'cat /run/kite/power' '^(ac|saving)$'
# Balanced is a TLP drop-in: only a real TLP can show it reads it, and that it goes again.
has   "installed: Balanced chosen: TLP's battery profile gets the full-speed processor settings" "echo '$PASS' | sudo -S sh -c 'kite-power balanced >/dev/null 2>&1; cat /run/kite/power; tlp-stat -c | grep CPU_ENERGY_PERF_POLICY_ON_BAT' 2>&1" '62-kite-balanced.conf.*balance_performance'
lacks "installed: following the charger again: Balanced's drop-in is gone" "echo '$PASS' | sudo -S sh -c 'kite-power auto >/dev/null 2>&1; ls /etc/tlp.d; cat /run/kite/power' 2>&1" '62-kite-balanced|balanced'
has   "installed: X server kept in memory (lightdm, no swap)" 'systemctl show lightdm.service -p MemorySwapMax' '^MemorySwapMax=0$'
has   "installed: window manager + picom kept in memory (kite-ui scope)" 'sleep 20; systemctl show "kite-ui-$(id -u).scope" -p ActiveState -p MemorySwapMax | sort | tr "\n" " "' 'ActiveState=active MemorySwapMax=0'
has   "installed: MGLRU working-set guard 1 s" 'cat /sys/kernel/mm/lru_gen/min_ttl_ms' '^1000$'
has   "installed: xfwm4 compositor off while picom runs" "$GUI"' xfconf-query -c xfwm4 -p /general/use_compositing' '^false'
has   "installed: hibernation ready" 'grep -o "resume=[^ ]*" /proc/cmdline' 'resume='
# Calamares 3.3 reads mount options from mount.conf; up to v1.5.1 they sat in fstab.conf and were ignored.
has   "installed: / mounted noatime (eMMC)" 'findmnt -no OPTIONS /' '(^|,)noatime(,|$)'
# A VM has no Wi-Fi or graphics chip that loads firmware: the big sets must be gone, the small ones kept.
lacks "installed: unused big firmware sets removed by the installer" 'dpkg-query -W -f "\${Package} \${db:Status-Abbrev}\n" firmware-atheros firmware-amd-graphics firmware-nvidia-graphics firmware-mediatek 2>/dev/null' ' ii'
has   "installed: the small firmware sets stay, and kite-drivers finds nothing missing" 'dpkg-query -W -f "\${db:Status-Abbrev}" firmware-realtek; /usr/sbin/kite-drivers | tail -n 3' 'Nothing is missing'
has   "installed: started through Debian's signed boot loader, with GRUB's pointer where it looks" "echo '$PASS' | sudo -S sh -c 'ls /boot/efi/EFI/*/ | tr \"\\n\" \" \"; test -f /boot/efi/EFI/debian/grub.cfg && echo POINTER' 2>&1" 'shimx64.efi.*POINTER'
has   "installed: ESP mounted umask=0077" 'findmnt -no OPTIONS /boot/efi' 'fmask=0077,dmask=0077'
has   "installed: login screen = lightdm-gtk-greeter, KiteOS-Login theme" 'grep -h "^theme-name" /usr/share/lightdm/lightdm-gtk-greeter.conf.d/50-kite.conf' 'KiteOS-Login'
vm 'tail -n 80 ~/.xsession-errors 2>/dev/null' 30 > "$OUT/installed-xsession-errors.txt"
k stop "$VM"

# ---------------------------------- installed system, Secure Boot on --
# A firmware that has never seen this disk (fresh variables, no boot entry)
# and enforces Secure Boot: it starts the fallback path, where the installer
# put the shim. Then the kernel is locked down and refuses to hibernate, so
# kite-power must have set the lid to plain sleep and must say why.
if [ "$SB" = 1 ]; then
    sleep 3; VM=kitesb2
    if k start "$VM" --secure-boot --disk "$KITEVM_DIR/emmc.qcow2"; then
        if timeout 420 "$HERE/kitevm.py" login "$VM" "$LOGIN" "$PASS" >/dev/null; then
            has "Secure Boot on: the installed system starts (fallback path, through the shim)" 'mokutil --sb-state' 'SecureBoot enabled'
            has "Secure Boot on: the lid sleeps (the kernel is locked down and will not hibernate)" 'sleep 25; cat /run/systemd/logind.conf.d/90-kite-no-hibernate.conf' '^HandleLidSwitch=suspend$' 90
            has "Secure Boot on: KiteOS says why there is no hibernation" '/usr/sbin/kite-power sleep' 'Hibernation is off while Secure Boot is on'
            shot 60-secure-boot-installed
        else shot 60-secure-boot-installed; row FAIL "Secure Boot on: the installed system starts" "no login prompt in 7 minutes (60-secure-boot-installed.png)"; fi
        k stop "$VM"
    else row FAIL "Secure Boot on: the installed system starts" "QEMU did not start with the Secure Boot firmware"; fi
    VM=kite
fi
finish
