#!/bin/bash
# shellcheck disable=SC1090,SC2016,SC2034  # tests source scripts dynamically and match literal ${...}
# Tests for the hibernation helper, keyboard map generator, splash builder,
# the user-init script and App Centre's helpers. Safe: works only inside a temp directory.
set -euo pipefail

REPO=$(cd "$(dirname "$0")/.." && pwd)
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
pass=0; fail=0
ok()   { echo "  ok   $*"; pass=$((pass + 1)); }
bad()  { echo "  FAIL $*"; fail=$((fail + 1)); }
check() { local msg=$1; shift; if "$@"; then ok "$msg"; else bad "$msg"; fi; }

echo "== kite-hibernate-setup helpers"
# shellcheck source=/dev/null
. "$REPO/packages/kite-system/usr/sbin/kite-hibernate-setup"
set +e
# swap = RAM (room to hibernate) + max(10 GiB - RAM, 2 GiB) (room for apps)
check "4 GB machine (3800 MiB visible) -> 10 GiB swap (RAM + apps up to 10 GiB)" test "$(target_swap_mib 3800 28906)" = 10240
check "8 GB machine -> 10 GiB swap (apps keep at least 2 GiB)" test "$(target_swap_mib 8192 200000)" = 10240
check "16 GB machine -> 18 GiB swap (RAM + 2 GiB)" test "$(target_swap_mib 16384 400000)" = 18432
check "small machine -> 10 GiB swap" test "$(target_swap_mib 1024 28906)" = 10240
check "disk guard: at most 40 % of the root disk, app swap trimmed first" test "$(target_swap_mib 3800 16000)" = 6400
check "disk guard never cuts the hibernation room (RAM + 1 GiB at least)" test "$(target_swap_mib 3800 8000)" = 4864
check "no disk size given: no guard" test "$(target_swap_mib 3800)" = 10240
check "earlyoom keeps the hibernation room free: 3783 MiB of 10 GiB -> 37 %" test "$(earlyoom_swap_pct 3783 10240)" = 37
check "earlyoom share rounds up (never below the room needed)" test "$(earlyoom_swap_pct 3800 10240)" = 38
check "too-full swap is refused before swapoff: 2900 MiB in swap, 330 MiB RAM free" bash -c ". '$REPO/packages/kite-system/usr/sbin/kite-hibernate-setup'; ! swapoff_fits 2900 330"
check "new swap file built beside the old one when the disk has room (no apps to close)" can_build_beside 11464 10240
check "too little disk for both: replace in place (needs RAM for the old swap)" bash -c ". '$REPO/packages/kite-system/usr/sbin/kite-hibernate-setup'; ! can_build_beside 8000 10240"
check "swapoff allowed when RAM can take the swap back (with 256 MiB spare)" bash -c ". '$REPO/packages/kite-system/usr/sbin/kite-hibernate-setup'; swapoff_fits 200 600"
check "earlyoom reads the floor written by kite-hibernate-setup (10 % without it)" bash -c "f='$REPO/packages/kite-system/usr/lib/systemd/system/earlyoom.service.d/kite.conf'; grep -qx 'Environment=KITE_EARLYOOM_SWAP=10' \"\$f\" && grep -qx 'EnvironmentFile=-/etc/kite/earlyoom.env' \"\$f\" && grep -q -- '-s \${KITE_EARLYOOM_SWAP}' \"\$f\""

sample='Filesystem type is: ef53
File size of /swapfile is 5100273664 (1245184 blocks of 4096 bytes)
 ext:     logical_offset:        physical_offset: length:   expected: flags:
   0:        0..    6143:     528384..    534527:   6144:            unwritten
   1:     6144..   38911:     536576..    569343:  32768:     534528: unwritten'
check "filefrag parser reads the first physical block" test "$(parse_filefrag_offset <<< "$sample")" = 528384

FSTAB=$T/fstab
printf 'UUID=1111-root / ext4 defaults,noatime 0 1\nUUID=AAAA /boot/efi vfat umask=0077 0 1\n/swapfile none swap sw 0 0\n' > "$FSTAB"
check "root UUID from fstab" test "$(root_uuid)" = 1111-root
check "root fs type from fstab" test "$(root_fstype)" = ext4
SWAPFILE=/swapfile ensure_fstab_swapfile
check "exactly one swapfile line" test "$(grep -c '^/swapfile ' "$FSTAB")" = 1
check "other fstab lines untouched" grep -q '^UUID=AAAA /boot/efi' "$FSTAB"
printf 'UUID=CCCC none swap sw 0 0\n/swapfile.new none swap sw 0 0\n' >> "$FSTAB"
SWAPFILE=/swapfile2 ensure_fstab_swapfile
check "a resized swap file replaces every older swap-file line" bash -c "test \"\$(awk '\$3 == \"swap\" && \$1 ~ /^\\// { print \$1 }' '$FSTAB')\" = /swapfile2"
check "swap partitions in fstab are left alone" grep -q '^UUID=CCCC none swap' "$FSTAB"
check "the new file takes the other name: /swapfile -> /swapfile2" test "$(other_swapfile /swapfile)" = /swapfile2
check "and back: /swapfile2 -> /swapfile" test "$(other_swapfile /swapfile2)" = /swapfile
check "any other name -> /swapfile" test "$(other_swapfile /swapfile.new)" = /swapfile

RESUME_CONF=$T/initramfs/resume
GRUB_DROPIN=$T/grub.d/kite-resume.cfg
write_resume_config 1111-root 528384 >/dev/null
check "initramfs RESUME written" grep -qx 'RESUME=UUID=1111-root' "$RESUME_CONF"
check "GRUB drop-in appends resume params" grep -q 'GRUB_CMDLINE_LINUX_DEFAULT="${GRUB_CMDLINE_LINUX_DEFAULT} resume=UUID=1111-root resume_offset=528384"' "$GRUB_DROPIN"
check "GRUB drop-in is valid shell and expands" test "$(GRUB_CMDLINE_LINUX_DEFAULT='quiet splash'; . "$GRUB_DROPIN"; echo "$GRUB_CMDLINE_LINUX_DEFAULT")" = 'quiet splash resume=UUID=1111-root resume_offset=528384'

LOGIND_DROPIN=$T/logind/70.conf SLEEP_DROPIN=$T/sleep/70.conf UPOWER_CONF=$T/UPower.conf
printf '[UPower]\nCriticalPowerAction=HybridSleep\n' > "$UPOWER_CONF"
enable_hibernate_power_policy
check "lid -> suspend-then-hibernate" grep -qx 'HandleLidSwitch=suspend-then-hibernate' "$LOGIND_DROPIN"
check "UPower critical action -> Hibernate" grep -qx 'CriticalPowerAction=Hibernate' "$UPOWER_CONF"
check "logind drop-in sorts after the package default" test "$(printf '%s\n' 60-kite.conf 70-kite-hibernate.conf | sort | tail -n1)" = 70-kite-hibernate.conf

# Real swap file on this machine's file system (mkswap only, never swapon).
fs=$(stat -f -c %T "$T")
if [ "$fs" = "ext2/ext3" ] && command -v filefrag >/dev/null; then
    SWAPFILE=$T/swapfile
    create_swapfile 64 ext4 >/dev/null
    check "swap file created with swap signature" file_is_swap "$SWAPFILE"
    check "swap file is private (0600)" test "$(stat -c %a "$SWAPFILE")" = 600
    off=$(swapfile_offset "$SWAPFILE" ext4)
    check "resume offset is a positive number ($off)" test "$off" -gt 0
else
    echo "  skip swap file creation test (temp dir is on $fs, not ext4)"
fi
set -e

echo "== keyboard map generator"
GEN=$REPO/packages/kite-chromebook/usr/lib/kite/chromebook/kite-keyd-gen
echo "EA E7 91 92 94 95 A0 AE B0" > "$T/physmap"
python3 "$GEN" --physmap "$T/physmap" -o "$T/kite.conf"
check "Search tap opens launcher" grep -qx 'leftmeta = overload(meta, M-space)' "$T/kite.conf"
check "fullscreen key sends F11" grep -qx 'zoom = f11' "$T/kite.conf"
check "overview key sends Super+W" grep -qx 'scale = M-w' "$T/kite.conf"
check "Search + volume-up = F9 (9-key row)" bash -c "awk '/^\[meta\]/{m=1} m && /^volumeup = f9\$/{f=1} END{exit !f}' '$T/kite.conf'"
check "Search + Backspace = Delete" bash -c "awk '/^\[meta\]/{m=1} /^\[alt\]/{m=0} m && /^backspace = delete\$/{f=1} END{exit !f}' '$T/kite.conf'"
python3 "$GEN" --physmap /nonexistent -o "$T/default.conf"
check "falls back to the classic 10-key row" grep -q '^forward = forward' "$T/default.conf"
check "every section header is known to keyd" bash -c "! grep -E '^\[' '$T/kite.conf' | grep -vxE '\[(ids|main|meta|alt|control\+alt)\]'"

echo "== patches to Debian packages"
check "patches are numbered, so they apply in the order they were made" bash -c \
    "! ls '$REPO'/patches/*/*.patch | xargs -n1 basename | grep -vE '^[0-9]{2}-'"
check "every patch says what it does (Description, for the changelog)" bash -c \
    "for f in '$REPO'/patches/*/*.patch; do grep -q '^Description: ' \"\$f\" || exit 1; done"

echo "== EC event masks (lid after hibernate)"
EC=$REPO/packages/kite-chromebook/usr/lib/kite/chromebook/kite-ec-events
ecfake() { printf '{"SMI": %d, "SCI": %d, "WAKE": %d}\n' "$1" "$2" "$3" > "$T/ec.json"; }
ec() { KITE_EC_FAKE=$T/ec.json KITE_EC_STATE=$T/ec-masks python3 "$EC" "$@"; }
sci() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["SCI"])' "$T/ec.json"; }
ecfake 1 0x1ffbf 0x60000; ec save >/dev/null
check "save keeps the firmware's masks from a cold boot" grep -qx 'SMI=0x00000001 SCI=0x0001ffbf WAKE=0x00060000' "$T/ec-masks"
ecfake 0 0 0; ec save >/dev/null
check "save never overwrites good masks with the empty ones" grep -qx 'SMI=0x00000001 SCI=0x0001ffbf WAKE=0x00060000' "$T/ec-masks"
ec restore >/dev/null
check "restore after hibernate puts the saved masks back" test "$(sci)" = $((0x1ffbf))
check "restore brings back the wake and SMI masks too" grep -q '"WAKE": 393216' "$T/ec.json"
ecfake 0 3 0; ec restore >/dev/null
check "restore leaves a non-empty SCI mask alone (normal suspend)" test "$(sci)" = 3
rm "$T/ec-masks"; ecfake 0 0 0
check "restore without saved masks does nothing and does not fail" bash -c "KITE_EC_FAKE='$T/ec.json' KITE_EC_STATE='$T/ec-masks' python3 '$EC' restore && test \"\$(python3 -c 'import json; print(json.load(open(\"$T/ec.json\"))[\"SCI\"])')\" = 0"
ecfake 0 3 0
check "show names the lid events" bash -c "KITE_EC_FAKE='$T/ec.json' python3 '$EC' show | grep -q 'SCI .*LID_CLOSED, LID_OPEN'"
HOOK=$REPO/packages/kite-chromebook/usr/lib/systemd/system-sleep/kite-ec-events
check "sleep hook restores only after waking (post)" bash -c "grep -q '\"\$1\" = post' '$HOOK' && grep -q 'kite-ec-events restore' '$HOOK' && test -x '$HOOK'"
U=$REPO/packages/kite-chromebook/usr/lib/systemd/system/kite-ec-events.service
check "boot service saves the masks, only on a Chrome EC" bash -c "grep -qx 'ConditionPathExists=/dev/cros_ec' '$U' && grep -q 'kite-ec-events save' '$U'"
check "kite-chromebook enables the boot service" grep -q 'systemctl enable kite-ec-events.service' "$REPO/packages/kite-chromebook/DEBIAN/postinst"

echo "== boot splash builder"
if [ -f /usr/share/plymouth/themes/spinner/spinner.plymouth ]; then
    "$REPO/packages/kite-system/usr/lib/kite/kite-plymouth-theme" /usr/share/plymouth/themes/spinner "$T/kite" \
        "$REPO/packages/kite-system/usr/share/kite/plymouth/watermark.png"
    check "theme file written" test -f "$T/kite/kite.plymouth"
    check "uses the copied images" grep -qx "ImageDir=$T/kite" "$T/kite/kite.plymouth"
    check "KiteOS logo in place" cmp -s "$T/kite/watermark.png" "$REPO/packages/kite-system/usr/share/kite/plymouth/watermark.png"
    check "animation frames copied (not linked)" bash -c "[ -f '$T/kite/throbber-0001.png' ] && [ ! -L '$T/kite/throbber-0001.png' ]"
    check "no duplicate keys" test "$(grep -c '^WatermarkVerticalAlignment=' "$T/kite/kite.plymouth")" = 1
else
    echo "  skip (plymouth-themes not installed here)"
fi

echo "== kite-layout (the KiteOS desktop)"
KL=$REPO/packages/kite-desktop/usr/bin/kite-layout
LH=$T/layout; mkdir -p "$LH/themes/Fluent-Light/gtk-3.0" "$LH/themes/Fluent-Light/xfwm4" "$LH/apps"
for a in brave-browser thunar xfce4-terminal kite-apps; do touch "$LH/apps/$a.desktop"; done
# KITE_DMI_DIR: no DMI data, so not a Chromebook (Windows keys) on any test machine
kl() { env HOME="$LH/home" XDG_CONFIG_HOME="$LH/home/.config" DISPLAY= KITE_DMI_DIR="$LH/no-dmi" KITE_LAYOUT_DATA="$REPO/packages/kite-desktop/usr/share/kite/layouts" \
       KITE_THEMES_DIR="$LH/themes" KITE_APPS_DIR="$LH/apps" python3 "$KL" "$@"; }
X=$LH/home/.config/xfce4/xfconf/xfce-perchannel-xml
# An account left on the dropped mac layout (a menu bar = panel-2, a launcher-4)
mkdir -p "$LH/home/.config/kite" "$X" "$LH/home/.config/xfce4/panel/launcher-4"
echo mac > "$LH/home/.config/kite/layout"
echo '<channel name="xfce4-panel" version="1.0"><property name="panel-2" type="empty"/></channel>' > "$X/xfce4-panel.xml"
kl --first-login
check "first login: an account on the dropped mac layout gets the desktop" grep -qx desktop "$LH/home/.config/kite/layout"
check "nothing of the mac layout left (its launchers)" test ! -d "$LH/home/.config/xfce4/panel/launcher-4"
echo changed > "$LH/home/.config/gtk-3.0/gtk.css"; kl --first-login
check "first login runs only once" grep -qx changed "$LH/home/.config/gtk-3.0/gtk.css"
kl desktop >/dev/null
check "kite-layout desktop puts the desktop back" bash -c "! grep -qx changed '$LH/home/.config/gtk-3.0/gtk.css'"
check "desktop: one taskbar" bash -c "! grep -q '<property name=\"panel-2\"' '$X/xfce4-panel.xml'"
check "desktop: Fluent theme and Papirus-Light icons" bash -c "grep -q 'value=\"Fluent-Light\"' '$X/xsettings.xml' && grep -q 'value=\"Papirus-Light\"' '$X/xsettings.xml'"
check "desktop: buttons on the right" grep -q 'value="menu:minimize,maximize,close"' "$X/xsettings.xml"
check "no placeholders left" bash -c "! grep -rq '@[A-Z_]*@' '$LH/home/.config'"
check "panel plugins run in their own processes (battery + volume crash the panel together)" grep -q 'name="force-all-internal" type="bool" value="false"' "$X/xfce4-panel.xml"
check "battery on the taskbar" grep -q 'value="power-manager-plugin"' "$X/xfce4-panel.xml"
check "desktop: 36 px taskbar, tray in one row" bash -c "grep -q 'name=\"size\" type=\"uint\" value=\"36\"' '$X/xfce4-panel.xml' && grep -q 'name=\"single-row\" type=\"bool\" value=\"true\"' '$X/xfce4-panel.xml'"
check "desktop: no pop-up shadows (borders instead)" grep -q 'name="show_popup_shadow" type="bool" value="false"' "$X/xfwm4.xml"
check "desktop: Start and Search icons shipped in hicolor" bash -c "grep -qx 'Icon=kite-start-symbolic' '$LH/home/.config/xfce4/panel/launcher-1/start.desktop' && grep -qx 'Icon=kite-search-symbolic' '$LH/home/.config/xfce4/panel/launcher-2/search.desktop' && test -f '$REPO/packages/kite-desktop/usr/share/icons/hicolor/scalable/actions/kite-start-symbolic.svg' -a -f '$REPO/packages/kite-desktop/usr/share/icons/hicolor/scalable/actions/kite-search-symbolic.svg'"
check "Bluetooth tray applet not hidden for new accounts" test ! -e "$REPO/packages/kite-desktop/etc/skel/.config/autostart/blueman.desktop"
check "taskbar Start button opens kite-start (no Whisker menu)" bash -c "grep -qx 'Exec=kite-start' '$LH/home/.config/xfce4/panel/launcher-1/start.desktop' && xmllint --xpath \"//property[@name='plugin-1']/property[@name='items']/value/@value\" '$X/xfce4-panel.xml' | grep -q start.desktop && ! grep -rq whisker '$LH/home/.config/xfce4'"
check "pins only installed apps, Brave first" grep -qx "pinned=$LH/apps/brave-browser.desktop;$LH/apps/thunar.desktop;$LH/apps/xfce4-terminal.desktop;$LH/apps/kite-apps.desktop;" "$LH/home/.config/xfce4/panel/docklike-20.rc"
touch "$LH/apps/kite-install.desktop"; kl desktop >/dev/null
check "live session: Install KiteOS pinned first" grep -q "^pinned=$LH/apps/kite-install.desktop;" "$LH/home/.config/xfce4/panel/docklike-20.rc"
if [ -f /etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xfce4-keyboard-shortcuts.xml ]; then
    f=$X/xfce4-keyboard-shortcuts.xml
    check "shortcuts: Search key opens the Start menu" bash -c "xmllint --xpath \"//property[@name='commands']/property[@name='custom']/property[@name='<Super>space']/@value\" '$f' | grep -q 'value=\"kite-start\"'"
    check "shortcuts: tiling keys" bash -c "xmllint --xpath \"//property[@name='xfwm4']/property[@name='custom']/property[@name='<Super>Left']/@value\" '$f' | grep -q tile_left_key"
    n_def=$(xmllint --xpath "count(//property[@name='commands']/property[@name='default']/property)" "$f")
    n_cus=$(xmllint --xpath "count(//property[@name='commands']/property[@name='custom']/property)" "$f")
    check "shortcuts: XFCE defaults kept ($n_def defaults, $n_cus custom)" test "${n_cus%.*}" -gt "${n_def%.*}"
else
    echo "  skip shortcut merge (xfce4-settings not installed here)"
fi
# Live switch with stand-ins: the session owns xfwm4, so kite-layout must never
# start one (v1.3.0 left no window manager); its settings go through xfconf.
mkdir -p "$LH/fake"
for c in xfce4-panel pkill xfconf-query xfsettingsd xfdesktop xfwm4; do
    printf '#!/bin/sh\necho "%s $*" >> "%s/calls"\n' "$c" "$LH" > "$LH/fake/$c"; chmod 755 "$LH/fake/$c"
done
rm -f "$LH/calls"
rm -rf "$LH/themes/Fluent-Light/xfwm4"          # window theme falls back to Default
env HOME="$LH/home" XDG_CONFIG_HOME="$LH/home/.config" XDG_CACHE_HOME="$LH/cache" DISPLAY=:99 PATH="$LH/fake:$PATH" \
    KITE_LAYOUT_DATA="$REPO/packages/kite-desktop/usr/share/kite/layouts" \
    KITE_THEMES_DIR="$LH/themes" KITE_APPS_DIR="$LH/apps" python3 "$KL" desktop >/dev/null
check "live apply: never starts a window manager" bash -c "! grep -q '^xfwm4' '$LH/calls'"
check "live apply: window theme set through xfconf" grep -q '^xfconf-query -c xfwm4 -p /general/theme -n -t string -s Default' "$LH/calls"
check "live apply: window buttons on the right through xfconf" grep -q '^xfconf-query -c xfwm4 -p /general/button_layout -n -t string -s O|HMC' "$LH/calls"
check "live apply: window settings sent before xfconfd reloads (else xfwm4 is not told)" bash -c "a=\$(grep -n '^xfconf-query -c xfwm4' '$LH/calls' | head -n1 | cut -d: -f1); b=\$(grep -n '^xfce4-panel --quit' '$LH/calls' | head -n1 | cut -d: -f1); [ -n \"\$a\" ] && [ -n \"\$b\" ] && [ \"\$a\" -lt \"\$b\" ]"
check "live apply: panel quit, then started again" bash -c "grep -n '^xfce4-panel' '$LH/calls' | tr '\n' ' ' | grep -q 'xfce4-panel --quit.*xfce4-panel *\$\|xfce4-panel --quit .*:xfce4-panel '"
check "live apply: settings daemon reloads (shortcuts, theme)" grep -q '^xfsettingsd --replace' "$LH/calls"
check "live apply without picom: xfwm4's compositor on" grep -q '^xfconf-query -c xfwm4 -p /general/use_compositing -n -t bool -s true' "$LH/calls"
# With picom running (start-compositor), xfwm4's compositor must stay off.
printf '#!/bin/sh\ncase "$*" in *picom*) exit 0 ;; esac\nexit 1\n' > "$LH/fake/pgrep"; chmod 755 "$LH/fake/pgrep"
rm -f "$LH/calls"
env HOME="$LH/home" XDG_CONFIG_HOME="$LH/home/.config" XDG_CACHE_HOME="$LH/cache" DISPLAY=:99 PATH="$LH/fake:$PATH" \
    KITE_LAYOUT_DATA="$REPO/packages/kite-desktop/usr/share/kite/layouts" \
    KITE_THEMES_DIR="$LH/themes" KITE_APPS_DIR="$LH/apps" python3 "$KL" desktop >/dev/null
rm -f "$LH/fake/pgrep"
check "live apply with picom: xfwm4's compositor never switched on" bash -c "! grep -q 'use_compositing .* -s true' '$LH/calls'"
check "live apply with picom: xfwm4's compositor kept off after the reload" bash -c "a=\$(grep -n '^xfce4-panel --quit' '$LH/calls' | head -n1 | cut -d: -f1); b=\$(grep -n 'use_compositing -n -t bool -s false' '$LH/calls' | tail -n1 | cut -d: -f1); [ -n \"\$a\" ] && [ -n \"\$b\" ] && [ \"\$b\" -gt \"\$a\" ]"
# Applying the layout again keeps the user's own Files/Terminal settings and fonts.
echo '<channel name="thunar" version="1.0"><property name="mine" type="bool" value="true"/></channel>' > "$X/thunar.xml"
sed -i.bak 's/value="Inter 10"/value="Ubuntu 12"/' "$X/xsettings.xml" && rm -f "$X/xsettings.xml.bak"
kl desktop >/dev/null
check "re-apply keeps the user's Files settings" grep -q 'name="mine"' "$X/thunar.xml"
check "re-apply keeps the user's font" grep -q 'value="Ubuntu 12"' "$X/xsettings.xml"
check "cursor size is an XSETTINGS key (Gtk/CursorThemeSize)" bash -c "python3 -c 'import sys, xml.etree.ElementTree as E; r = E.parse(sys.argv[1]).getroot(); sys.exit(0 if r.find(\"./property[@name=\x27Gtk\x27]/property[@name=\x27CursorThemeSize\x27]\") is not None and r.find(\"./property[@name=\x27Net\x27]/property[@name=\x27CursorThemeSize\x27]\") is None else 1)' '$X/xsettings.xml'"
check "window theme follows the GTK theme (fallback: Default)" grep -q 'name="theme" type="string" value="Default"' "$X/xfwm4.xml"
mkdir -p "$LH/themes/Fluent-Light/xfwm4"
# Window keys: one key per action (xfwm4 ignores a second key for an action),
# ChromeOS keys on a Chromebook, Windows keys elsewhere.
SX=$LH/xdg/xfce4/xfconf/xfce-perchannel-xml; mkdir -p "$SX" "$LH/dmi"
cat > "$SX/xfce4-keyboard-shortcuts.xml" <<'XML'
<?xml version="1.0" encoding="UTF-8"?>
<channel name="xfce4-keyboard-shortcuts" version="1.0">
  <property name="commands" type="empty"><property name="default" type="empty">
    <property name="&lt;Alt&gt;F2" type="string" value="xfce4-appfinder --collapsed"/>
  </property></property>
  <property name="xfwm4" type="empty"><property name="default" type="empty">
    <property name="&lt;Alt&gt;F4" type="string" value="close_window_key"/>
    <property name="&lt;Alt&gt;Tab" type="string" value="cycle_windows_key"/>
    <property name="&lt;Alt&gt;F9" type="string" value="hide_window_key"/>
    <property name="&lt;Alt&gt;F10" type="string" value="maximize_window_key"/>
    <property name="&lt;Primary&gt;&lt;Alt&gt;d" type="string" value="show_desktop_key"/>
    <property name="&lt;Super&gt;KP_Left" type="string" value="tile_left_key"/>
  </property></property>
</channel>
XML
klk() { env XDG_CONFIG_DIRS="$LH/xdg" KITE_DMI_DIR="$LH/dmi" HOME="$LH/home" XDG_CONFIG_HOME="$LH/home/.config" DISPLAY= KITE_LAYOUT_DATA="$REPO/packages/kite-desktop/usr/share/kite/layouts" \
        KITE_THEMES_DIR="$LH/themes" KITE_APPS_DIR="$LH/apps" python3 "$KL" "$@"; }
wk() { python3 -c 'import sys, xml.etree.ElementTree as E; r = E.parse(sys.argv[1]).getroot(); print("\n".join(p.get("name") for p in r.findall("./property[@name=\x27xfwm4\x27]/property[@name=\x27custom\x27]/property") if p.get("value") == sys.argv[2]))' "$X/xfce4-keyboard-shortcuts.xml" "$1"; }
echo "Generic" > "$LH/dmi/sys_vendor"; rm -f "$LH/home/.config/kite/keys"
klk desktop >/dev/null
check "keys (standard): Super+Left tiles, the keypad key is gone" test "$(wk tile_left_key)" = "<Super>Left"
check "keys (standard): Alt+F4 still closes" test "$(wk close_window_key)" = "<Alt>F4"
echo "Google" > "$LH/dmi/sys_vendor"
klk desktop >/dev/null
check "keys (Chromebook detected): ChromeOS close key, one key only" test "$(wk close_window_key)" = "<Primary><Shift>w"
check "Alt+Tab is KiteOS's switcher: xfwm4's own has no key left" bash -c "[ -z \"\$(wk cycle_windows_key)\" ] && [ -z \"\$(wk cycle_reverse_windows_key)\" ]"
check "keys (Chromebook): Alt+[ docks left" test "$(wk tile_left_key)" = "<Alt>bracketleft"
klk keys standard >/dev/null
check "keys: choosing standard on a Chromebook is kept" bash -c "grep -qx standard '$LH/home/.config/kite/keys'"
check "keys: standard on a Chromebook gives the Windows keys" test "$(wk close_window_key)" = "<Alt>F4"
klk keys auto >/dev/null
check "keys: auto goes back to detection" bash -c "test ! -e '$LH/home/.config/kite/keys'"
check "keys: auto on a Chromebook gives the ChromeOS keys again" test "$(wk close_window_key)" = "<Primary><Shift>w"
check "keys: no action has two keys" bash -c "python3 -c 'import sys, xml.etree.ElementTree as E, collections; r = E.parse(sys.argv[1]).getroot(); v = [p.get(\"value\") for p in r.findall(\"./property[@name=\x27xfwm4\x27]/property[@name=\x27custom\x27]/property\") if p.get(\"type\") == \"string\"]; d = [k for k, n in collections.Counter(v).items() if n > 1]; sys.exit(1 if d else 0)' '$X/xfce4-keyboard-shortcuts.xml'"
check "keyring for apps (VS Code, Brave), unlocked by the login password" bash -c "sed -n '/^Depends:/,/^[A-Z]/p' '$REPO/packages/kite-desktop/DEBIAN/control' | grep -q 'gnome-keyring, libpam-gnome-keyring'"
echo windows > "$LH/home/.config/kite/layout"; touch "$LH/home/.config/xfce4/panel/kept-by-user"
KITE_LAYOUT_DATA="$REPO/packages/kite-desktop/usr/share/kite/layouts" XDG_CONFIG_HOME="$LH/home/.config" HOME="$LH/home" \
    KITE_THEMES_DIR="$LH/themes" KITE_APPS_DIR="$LH/apps" python3 "$KL" --first-login
check "an account on \"windows\" (the old name) keeps its desktop: nothing re-applied" test -e "$LH/home/.config/xfce4/panel/kept-by-user"
check "kite-layout reports it as the desktop layout" bash -c "XDG_CONFIG_HOME='$LH/home/.config' HOME='$LH/home' python3 '$KL' | grep -qx 'layout: desktop'"
rm -f "$LH/home/.config/xfce4/panel/kept-by-user"
check "rejects unknown layouts, mac and windows (old names) included" bash -c "! python3 '$KL' gnome 2>/dev/null && ! python3 '$KL' mac 2>/dev/null && ! python3 '$KL' windows 2>/dev/null && ! python3 '$KL' --system windows 2>/dev/null"
check "ISO apps: VS Code (Microsoft repo, pinned key) and git" bash -c "grep -qx code '$REPO/live/config/package-lists/kite-apps.list.chroot' && grep -qx git '$REPO/live/config/package-lists/kite-apps.list.chroot' && grep -q '^\"vscode|https://packages.microsoft.com/keys/microsoft.asc|EB3E94ADBE1229CF|deb \[arch=amd64\] https://packages.microsoft.com/repos/code stable main\"' '$REPO/scripts/fetch-vendor-keys.sh'"
check "installer has no Desktop page (one layout)" bash -c "! grep -q packagechooser '$REPO/live/config/includes.chroot/etc/calamares/settings.conf'"
GC=$REPO/packages/kite-desktop/usr/share/lightdm/lightdm-gtk-greeter.conf.d/50-kite.conf
check "login screen: lightdm-gtk-greeter with the KiteOS-Login theme" bash -c "grep -qx 'greeter-session=lightdm-gtk-greeter' '$REPO/packages/kite-desktop/etc/lightdm/lightdm.conf.d/50-kite.conf' && grep -qx 'theme-name=KiteOS-Login' '$GC'"
check "login theme = Fluent-Light + the shared KiteOS card" bash -c "grep -q 'Fluent-Light/gtk-3.0/gtk.css' '$REPO/packages/kite-desktop/usr/share/themes/KiteOS-Login/gtk-3.0/gtk.css' && grep -q 'kite/login/kite-login.css' '$REPO/packages/kite-desktop/usr/share/themes/KiteOS-Login/gtk-3.0/gtk.css'"
check "lock screen imports the same card (desktop gtk.css)" grep -q 'file:///usr/share/kite/login/kite-login.css' "$REPO/packages/kite-desktop/usr/share/kite/layouts/desktop/.config/gtk-3.0/gtk.css"
check "card rules are scoped to the greeter/lock widgets" bash -c "! grep -E '^[a-z*]' '$REPO/packages/kite-desktop/usr/share/kite/login/kite-login.css' | grep -v '^ ' >/dev/null"
check "installer picks lightdm-gtk-greeter (Calamares writes it into lightdm.conf)" grep -q 'preferred_greeters: \["lightdm-gtk-greeter.desktop"\]' "$REPO/live/config/includes.chroot/etc/calamares/modules/displaymanager.conf"
LC=$T/lightdm.conf; printf '[Seat:*]\n#greeter-session=example\ngreeter-session=slick-greeter\n' > "$LC"
sed "s#/etc/lightdm/lightdm.conf#$LC#g; s#systemctl#true#; s#update-alternatives#true#g; s#glib-compile-schemas#true#; s#gtk-update-icon-cache#true#; s#/usr/share/icons/#$T/no-icons/#g" "$REPO/packages/kite-desktop/DEBIAN/postinst" > "$T/kd-postinst"
sh "$T/kd-postinst" configure >/dev/null 2>&1
check "postinst moves an installed system's lightdm.conf off slick-greeter" bash -c "grep -qx 'greeter-session=lightdm-gtk-greeter' '$LC' && grep -qx '#greeter-session=example' '$LC'"
check "no slick-greeter left" bash -c "! grep -rq slick-greeter '$REPO/packages/kite-desktop/DEBIAN/control' '$REPO/live/config/package-lists' && [ ! -e '$REPO/packages/kite-desktop/usr/share/glib-2.0/schemas/90_kite-slick-greeter.gschema.override' ]"
check "locked screen shows the wallpaper (screensaver theme)" bash -c "grep -q 'screensavers-kite-wallpaper' '$REPO/packages/kite-desktop/etc/skel/.config/xfce4/xfconf/xfce-perchannel-xml/xfce4-screensaver.xml' && grep -qx 'Exec=/usr/lib/kite/desktop/kite-lock-picture' '$REPO/packages/kite-desktop/usr/share/applications/screensavers/kite-wallpaper.desktop'"
check "Settings > Login Screen entry" bash -c "grep -q 'X-XFCE-SettingsDialog' '$REPO/packages/kite-desktop/usr/share/applications/kite-login-settings.desktop' && python3 -m py_compile '$REPO/packages/kite-desktop/usr/bin/kite-login-settings'"
check "pkexec message for kite-login-theme" grep -q '/usr/bin/kite-login-theme' "$REPO/packages/kite-desktop/usr/share/polkit-1/actions/org.kiteos.login-theme.policy"

echo "== kite-login-theme (login screen background)"
LT=$REPO/packages/kite-desktop/usr/bin/kite-login-theme; G=$T/greeter/conf.d/90-kite-login-background.conf; GS=$T/greeter/store
lt() { KITE_GREETER_CONF=$G KITE_LOGIN_STORE=$GS KITE_ACCENT=$REPO/packages/kite-desktop/usr/lib/kite/desktop/kite-accent sh "$LT" "$@"; }
check "default is frosted" bash -c "KITE_GREETER_CONF='$G' sh '$LT' | grep -q 'frosted (default)'"
lt aurora >/dev/null
check "writes its own greeter file, marked as ours" test "$(cat "$G")" = "$(printf '# Written by kite-login-theme (removed when kite-desktop is purged)\n[greeter]\nbackground=/usr/share/backgrounds/kite/login-aurora.jpg')"
check "reports the current one" bash -c "KITE_GREETER_CONF='$G' sh '$LT' | grep -q 'login screen: aurora$'"
# (the exact colour depends on the picture decoder: compared with kite-accent's own answer)
check "login screen accent from its own background (aurora)" bash -c \
    "grep -qx \"\$('$REPO/packages/kite-desktop/usr/lib/kite/desktop/kite-accent' --css /usr/share/backgrounds/kite/login-aurora.jpg | tail -n1)\" '$GS/login-accent.css' && ! grep -q '1A73E8' '$GS/login-accent.css'"
lt "$REPO/packages/kite-desktop/usr/share/backgrounds/kite/waves.jpg" >/dev/null
check "own picture copied where the greeter can read it" bash -c "cmp -s '$GS/login-background.jpg' '$REPO/packages/kite-desktop/usr/share/backgrounds/kite/waves.jpg' && grep -qx 'background=$GS/login-background.jpg' '$G'"
check "reports an own picture" bash -c "KITE_GREETER_CONF='$G' sh '$LT' | grep -q 'own picture'"
echo 'not a picture' > "$T/greeter/fake.jpg"
check "refuses a file that is not a picture" bash -c "! KITE_GREETER_CONF='$G' KITE_LOGIN_STORE='$GS' sh '$LT' '$T/greeter/fake.jpg' 2>/dev/null"
check "an own picture gives its own accent" bash -c "grep -q '@define-color theme_selected_bg_color #' '$GS/login-accent.css' && ! grep -q '#233676' '$GS/login-accent.css'"
lt dusk >/dev/null
check "a KiteOS picture again removes the copy" bash -c "[ ! -e '$GS/login-background.jpg' ] && grep -q login-dusk.jpg '$G'"
check "rejects unknown names and options" bash -c "! KITE_GREETER_CONF='$G' sh '$LT' sunset 2>/dev/null && ! KITE_GREETER_CONF='$G' sh '$LT' --x 2>/dev/null"
rm -f "$GS/login-accent.css"; lt accent
check "accent again for the current background (postinst)" bash -c \
    "grep -qx \"\$('$REPO/packages/kite-desktop/usr/lib/kite/desktop/kite-accent' --css /usr/share/backgrounds/kite/login-dusk.jpg | tail -n1)\" '$GS/login-accent.css' && ! grep -q '1A73E8' '$GS/login-accent.css'"
KITE_GREETER_CONF=$G KITE_LOGIN_STORE=$GS KITE_ACCENT=/nonexistent sh "$LT" accent
check "no colour tool: Fluent's blue still written (the theme needs the file)" grep -q '#1A73E8' "$GS/login-accent.css"
check "login theme imports the accent; postinst makes sure the file exists" bash -c \
    "grep -q 'file:///var/lib/kite/login-accent.css' '$REPO/packages/kite-desktop/usr/share/themes/KiteOS-Login/gtk-3.0/gtk.css' && grep -q 'kite-login-theme accent' '$REPO/packages/kite-desktop/DEBIAN/postinst' && grep -q 'login-accent.css' '$REPO/packages/kite-desktop/DEBIAN/postinst'"
check "login and lock screen card and top bar: tinted, main button and password line in the accent, no fixed blue" bash -c \
    "! grep -qi '0067c0\|1975c5' '$REPO/packages/kite-desktop/usr/share/kite/login/kite-login.css' && grep -q 'background: @theme_selected_bg_color' '$REPO/packages/kite-desktop/usr/share/kite/login/kite-login.css' && grep -q 'alpha(mix(#ffffff, @theme_selected_bg_color, 0.05), 0.78)' '$REPO/packages/kite-desktop/usr/share/kite/login/kite-login.css' && grep -q 'alpha(mix(#ffffff, @theme_selected_bg_color, 0.05), 0.55)' '$REPO/packages/kite-desktop/usr/share/kite/login/kite-login.css'"
# kite-desktop's postrm, pointed at the test copies
DPR=$T/greeter/postrm
sed "s#/etc/lightdm/lightdm-gtk-greeter.conf.d/90-kite-login-background.conf#$G#; s#/etc/lightdm/slick-greeter.conf#$T/greeter/slick.conf#; s#/var/lib/kite#$GS#g" "$REPO/packages/kite-desktop/DEBIAN/postrm" > "$DPR"
printf '# Written by kite-login-theme (x)\n[Greeter]\n' > "$T/greeter/slick.conf"; lt "$REPO/packages/kite-desktop/usr/share/backgrounds/kite/waves.jpg" >/dev/null
sh "$DPR" purge
check "purge removes what kite-login-theme wrote (both greeters, own picture, accent)" bash -c "[ ! -e '$G' ] && [ ! -e '$T/greeter/slick.conf' ] && [ ! -e '$GS/login-background.jpg' ] && [ ! -e '$GS/login-accent.css' ]"
mkdir -p "$(dirname "$G")"; printf '[greeter]\nbackground=/x.png\n' > "$G"; sh "$DPR" purge
check "purge keeps a greeter file someone else wrote" test -s "$G"
check "all three login images ship" bash -c "for l in frosted aurora dusk; do [ -s '$REPO/packages/kite-desktop/usr/share/backgrounds/kite/login-'\$l.jpg ] || exit 1; done"
check "all twelve wallpapers ship (1920 x 1200), Bloom by default" bash -c "for w in bloom aurora waves dunes lagoon nightfall horizon mist mirror cabin meadow coast; do [ -s '$REPO/packages/kite-desktop/usr/share/backgrounds/kite/'\$w.jpg ] || exit 1; done; grep -q 'kite/bloom.jpg' '$REPO/packages/kite-desktop/usr/lib/kite/desktop/kite-user-init'"
check "greeter default is frosted" grep -qx "background=/usr/share/backgrounds/kite/login-frosted.jpg" "$GC"
check "postinst looks for Brave itself, not the KiteOS wrapper" bash -c "! grep -q '\[ -x /usr/bin/brave-browser-stable \]' '$REPO/packages/kite-desktop/DEBIAN/postinst' && grep -q '/usr/bin/brave-browser-stable.distrib' '$REPO/packages/kite-desktop/DEBIAN/postinst'"

echo "== Brave flags wrapper"
W=$REPO/packages/kite-desktop/usr/bin/brave-browser-stable
mkdir -p "$T/brave/cfg"
printf '#!/bin/sh\nfor a in "$@"; do echo "$a"; done\n' > "$T/brave/launcher"; chmod 755 "$T/brave/launcher"
brave() { env KITE_BRAVE_LAUNCHER="$T/brave/launcher" XDG_CONFIG_HOME="$T/brave/cfg" "$@"; }
out=$(brave KITE_BRAVE_FLAGS="$REPO/packages/kite-desktop/etc/kite/brave-flags.conf" sh "$W" 'https://example.org/?a=1&b=*')
check "KiteOS default enables hardware video decoding" grep -qx -- '--enable-features=AcceleratedVideoDecodeLinuxGL' <<< "$out"
check "commented-out flags are ignored" test -z "$(grep ZeroCopy <<< "$out")"
check "arguments passed on unchanged (no glob expansion)" test "$(tail -n1 <<< "$out")" = 'https://example.org/?a=1&b=*'
printf -- '--enable-features=A,B  # system\n--ozone-platform=x11\n' > "$T/brave/system.conf"
printf -- '# mine\n--enable-features=C --disable-features=D\n\n--disable-features=E\n' > "$T/brave/cfg/brave-flags.conf"
out=$(brave KITE_BRAVE_FLAGS="$T/brave/system.conf" sh "$W" --incognito)
check "feature lists merged into one switch" test "$(grep -c -- '^--enable-features=' <<< "$out")" = 1
check "system then user features kept" grep -qx -- '--enable-features=A,B,C' <<< "$out"
check "disable-features merged too" grep -qx -- '--disable-features=D,E' <<< "$out"
check "other flags kept" grep -qx -- '--ozone-platform=x11' <<< "$out"
check "own arguments come last" test "$(tail -n1 <<< "$out")" = --incognito
out=$(brave KITE_BRAVE_FLAGS=/nonexistent XDG_CONFIG_HOME=/nonexistent sh "$W" x)
check "no flag files: arguments only" test "$out" = x

echo "== kite-vivid (screen saturation)"
V=$REPO/packages/kite-desktop/usr/bin/kite-vivid
# xrandr (Debian 13) takes CTM as 9 decimal matrix values and encodes them itself;
# pre-encoded S31.32 integers were read as huge coefficients (white screen, v1.2).
check "level 1.0 is the identity matrix" test "$(python3 "$V" --print-ctm 1.0)" = \
    1.000000,0.000000,0.000000,0.000000,1.000000,0.000000,0.000000,0.000000,1.000000
check "level 1.2 matrix" test "$(python3 "$V" --print-ctm 1.2)" = \
    1.157480,-0.143040,-0.014440,-0.042520,1.056960,-0.014440,-0.042520,-0.143040,1.185560
check "CTM is 9 values, none above 2 (never pre-encoded integers)" python3 -c "
v=[float(x) for x in '$(python3 "$V" --print-ctm 2.0)'.split(',')]
assert len(v) == 9 and all(abs(x) <= 2 for x in v)"
check "greys stay grey (each row sums to 1)" python3 -c "
s=1.3; W=(0.2126,0.7152,0.0722)
assert all(abs(sum(s*(i==j)+(1-s)*W[j] for j in range(3))-1) < 1e-9 for i in range(3))"
check "system default is 1.2" grep -qx 'SATURATION=1.2' "$REPO/packages/kite-desktop/etc/kite/display.conf"
mkdir -p "$T/vivid"; PY=$(command -v python3)    # PATH below hides xrandr, so call python by path
env XDG_CONFIG_HOME="$T/vivid" PATH=/nonexistent "$PY" "$V" off >/dev/null 2>&1 || true
check "kite-vivid off saves 1.0 for the user" grep -qx 'SATURATION=1.0' "$T/vivid/kite/vivid.conf"
check "login run without xrandr exits quietly" env XDG_CONFIG_HOME="$T/vivid" PATH=/nonexistent "$PY" "$V"
check "rejects out-of-range levels" bash -c "! python3 '$V' 5 2>/dev/null"
# A fake xrandr: built-in screen with CTM, plus an external screen to leave alone.
mkdir -p "$T/vivid/bin"
cat > "$T/vivid/bin/xrandr" <<EOF
#!/bin/sh
if [ "\$1" = --prop ]; then
    printf 'Screen 0: minimum 320 x 200, current 1366 x 768\n'
    printf 'eDP-1 connected primary 1366x768+0+0 (normal left inverted right) 256mm x 144mm\n'
    printf '\tEDID: \n\t\t00ffffffffffff00\n\tCTM: 0 1 0 0 0 0 0 0 0 1 0 0 0 0 0 0 \n\t\t0 1 \n'
    printf '   1366x768      60.00*+\n'
    printf 'HDMI-1 connected 1920x1080+1366+0 (normal) 510mm x 290mm\n'
    printf '\tCTM: 0 1 0 0 0 0 0 0 0 1 0 0 0 0 0 0 \n\t\t0 1 \n'
else
    echo "\$*" >> "$T/vivid/calls"
fi
EOF
chmod 755 "$T/vivid/bin/xrandr"
env XDG_CONFIG_HOME="$T/vivid" PATH="$T/vivid/bin:$PATH" python3 "$V" 1.3 >/dev/null
check "sets CTM on the built-in screen" grep -q '^--output eDP-1 --set CTM 1.236220,-0.214560,' "$T/vivid/calls"
check "leaves external screens alone" bash -c "! grep -q HDMI '$T/vivid/calls'"
check "new level saved" grep -qx 'SATURATION=1.3' "$T/vivid/kite/vivid.conf"

echo "== compositor (picom animations, xfwm4's compositor as the fallback)"
SC=$REPO/packages/kite-desktop/usr/lib/kite/desktop/start-compositor
PC=$REPO/packages/kite-desktop/etc/kite/picom.conf
C=$T/comp; mkdir -p "$C/bin" "$C/cfg/kite"
printf '#!/bin/sh\necho "xfwm $6" >> "%s/log"\n' "$C" > "$C/bin/xfconf-query"
printf '#!/bin/sh\necho "picom $*" >> "%s/log"\nexit ${FAKE_PICOM_EXIT:-0}\n' "$C" > "$C/bin/picom"
chmod 755 "$C/bin/xfconf-query" "$C/bin/picom"
run_sc() { rm -f "$C/log"; env PATH="$C/bin:/usr/bin:/bin" XDG_CONFIG_HOME="$C/cfg" KITE_DISPLAY_CONF=/nonexistent "$@" sh "$SC" || true; }
run_sc FAKE_PICOM_EXIT=1
check "picom replaces xfwm4 compositing, then hands it back when picom exits" \
    test "$(tr '\n' '|' < "$C/log")" = "xfwm false|picom --config /etc/kite/picom.conf|xfwm true|"
echo ANIMATIONS=0 > "$C/cfg/kite/display.conf"; run_sc
check "ANIMATIONS=0: xfwm4 compositing only" test "$(tr '\n' '|' < "$C/log")" = "xfwm true|"
printf '#!/bin/sh\nexit 0\n' > "$C/bin/pgrep"; chmod 755 "$C/bin/pgrep"; rm "$C/cfg/kite/display.conf"; run_sc
check "second start while picom runs: touches nothing" test ! -e "$C/log"
# picom missing: a PATH with only what start-compositor needs besides picom
# (a real /usr/bin/picom on the test machine must not count).
rm "$C/bin/pgrep" "$C/bin/picom"; mkdir -p "$C/sys"
for t in sed tail id; do ln -sf "$(command -v "$t")" "$C/sys/$t"; done
rm -f "$C/log"; env PATH="$C/bin:$C/sys" XDG_CONFIG_HOME="$C/cfg" KITE_DISPLAY_CONF=/nonexistent "$(command -v sh)" "$SC" || true
check "picom missing: xfwm4 compositing only" test "$(tr '\n' '|' < "$C/log")" = "xfwm true|"
# On battery, animations stay by default (the owner's choice): picom while
# saving power too. With ANIMATIONS_ON_BATTERY=0: xfwm4's compositor while
# saving, picom again once the charger is plugged in.
printf '#!/bin/sh\necho "picom $*" >> "%s/log"\nexit ${FAKE_PICOM_EXIT:-0}\n' "$C" > "$C/bin/picom"; chmod 755 "$C/bin/picom"
echo saving > "$C/power"
rm -f "$C/log"; env PATH="$C/bin:/usr/bin:/bin" XDG_CONFIG_HOME="$C/cfg" XDG_RUNTIME_DIR="$C" KITE_DISPLAY_CONF=/nonexistent KITE_POWER_STATE="$C/power" FAKE_PICOM_EXIT=1 timeout 8 sh "$SC" || true
check "on battery by default: picom and its animations stay" test "$(tr '\n' '|' < "$C/log")" = "xfwm false|picom --config /etc/kite/picom.conf|xfwm true|"
check "animations on battery by default (display.conf)" grep -qx 'ANIMATIONS_ON_BATTERY=1' "$REPO/packages/kite-desktop/etc/kite/display.conf"
echo ANIMATIONS_ON_BATTERY=0 > "$C/cfg/kite/display.conf"
rm -f "$C/log"; env PATH="$C/bin:/usr/bin:/bin" XDG_CONFIG_HOME="$C/cfg" XDG_RUNTIME_DIR="$C" KITE_DISPLAY_CONF=/nonexistent KITE_POWER_STATE="$C/power" timeout 3 sh "$SC" || true
check "ANIMATIONS_ON_BATTERY=0, saving power: xfwm4's compositor, no picom" test "$(tr '\n' '|' < "$C/log")" = "xfwm true|"
rm -f "$C/log"
( sleep 2; echo ac > "$C/power" ) &
env PATH="$C/bin:/usr/bin:/bin" XDG_CONFIG_HOME="$C/cfg" XDG_RUNTIME_DIR="$C" KITE_DISPLAY_CONF=/nonexistent KITE_POWER_STATE="$C/power" FAKE_PICOM_EXIT=1 timeout 12 sh "$SC" || true
wait
check "ANIMATIONS_ON_BATTERY=0, charger plugged in: picom comes back" test "$(tr '\n' '|' < "$C/log")" = "xfwm true|xfwm false|picom --config /etc/kite/picom.conf|xfwm true|"
rm -f "$C/cfg/kite/display.conf" "$C/bin/picom"
check "animations on by default" grep -qx 'ANIMATIONS=1' "$REPO/packages/kite-desktop/etc/kite/display.conf"
# Calm animations: short, a small zoom at most, nothing on resize/maximise
# (picom stretches the old picture), the taskbar and desktop never move.
# KiteOS Start is the one exception, on purpose: it rises as it fades in
# and its folders zoom from 85 %, like a phone's.
PC_OTHERS=$(mktemp); grep -v -e "class_g = 'Kite-start'" -e "name = 'kite-start-folder'" "$PC" | awk '/^  # KiteOS Start [(]kite-start/ { skip = 1 } /# The taskbar and the desktop/ { skip = 0 } !skip' > "$PC_OTHERS"
check "every animation is shorter than 0.16 s (but KiteOS Start's)" bash -c \
    "! grep -o 'duration = [0-9.]*' '$PC_OTHERS' | awk '{ if (\$3 >= 0.16) bad = 1 } END { exit !bad }'"
check "windows grow from 96 % or more (no big zoom; but KiteOS Start's folders)" bash -c \
    "! grep -o 'scale = [0-9.]*' '$PC_OTHERS' | awk '{ if (\$3 < 0.96) bad = 1 } END { exit !bad }'"
check "KiteOS Start rises and fades in, fades out when it closes, its folders zoom" bash -c \
    "grep -A12 \"class_g = 'Kite-start'\" '$PC' | grep -q 'offset-y = { duration = 0.14; start = 48' && grep -A12 \"class_g = 'Kite-start'\" '$PC' | grep -q 'preset = \"disappear\"; duration = 0.10; scale = 1.0' && grep -A6 \"name = 'kite-start-folder'\" '$PC' | grep -q 'scale = 0.85'"
rm -f "$PC_OTHERS"
check "no animation on resize, maximise or tiling" bash -c "! grep -q '\"geometry\"' '$PC'"
check "xrender backend (glx left a restarted taskbar invisible)" grep -qx 'backend = "xrender";' "$PC"
check "no picom shadow on windows that draw their own (Brave's pale box)" grep -q 'match = "_GTK_FRAME_EXTENTS@"; shadow = false;' "$PC"
check "taskbar pop-up: rounded card with a shadow" bash -c "grep -A3 \"class_g = 'Wrapper-2.0' && window_type = 'normal'\" '$PC' | grep -q 'corner-radius = 8'"
check "taskbar and desktop: no animation, no shadow" grep -q "window_type = 'dock' || window_type = 'desktop'\"; shadow = false; animations = ();" "$PC"
check "menus and tooltips: no shadow (gtk.css border), fade only" bash -c \
    "grep -A3 'override_redirect ||' '$PC' | grep -q 'shadow = false' && grep -A3 'override_redirect ||' '$PC' | grep -q 'scale = 1.0'"
check "Start menu and calendar (panel pop-ups): fade only" bash -c "grep -A2 \"class_g = 'Wrapper-2.0'\" '$PC' | grep -q 'scale = 1.0'"

echo "== kite-power (saving power on battery) and TLP settings"
KP=$REPO/packages/kite-system/usr/sbin/kite-power
PW=$T/power; mkdir -p "$PW/run" "$PW/bin"
kp_py() { KITE_SYS="$PW/sys" KITE_RUN="$PW/run" KITE_ETC="$PW/etc" KITE_VAR="$PW/var" KITE_TLP_BOOST="$PW/61-kite-boost.conf" PATH="$PW/bin:$PATH" python3 - "$KP" <<KPEOF
import importlib.machinery, importlib.util, os, sys
loader = importlib.machinery.SourceFileLoader("kp", sys.argv[1])
spec = importlib.util.spec_from_loader("kp", loader); kp = importlib.util.module_from_spec(spec); loader.exec_module(kp)
def supply(name, **files):
    d = os.path.join(os.environ["KITE_SYS"], "class/power_supply", name); os.makedirs(d, exist_ok=True)
    for k, v in files.items(): open(os.path.join(d, k), "w").write(v + "\n")
def reset():
    import shutil; [shutil.rmtree(os.environ[d], ignore_errors=True) for d in ("KITE_SYS", "KITE_ETC", "KITE_VAR")]
    for p in [os.path.join(os.environ["KITE_RUN"], f) for f in ("power", "power-full", "power-balanced", "power-saver", "panel-psr", "power-devices", "../calls")] + [os.environ["KITE_TLP_BOOST"], kp.BALANCED_CONF]:
        if os.path.exists(p): os.remove(p)
def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True); open(path, "w").write(text)
def get(path):
    return open(path).read().strip()
def cpus(present, hybrid=False):
    d = os.environ["KITE_SYS"] + "/devices"; os.makedirs(d + "/system/cpu", exist_ok=True)
    open(d + "/system/cpu/present", "w").write(present + "\n")
    if hybrid:
        os.makedirs(d + "/cpu_atom"); os.makedirs(d + "/cpu_core"); open(d + "/cpu_atom/cpus", "w").write("2-3\n"); open(d + "/cpu_core/cpus", "w").write("0-1\n")
def calls():
    p = os.environ["KITE_RUN"] + "/../calls"
    return open(p).read().splitlines() if os.path.exists(p) else []
reset()
$1
KPEOF
}
check "on battery: a laptop battery and no charger online" kp_py \
    'supply("BAT0", type="Battery", present="1"); supply("AC", type="Mains", online="0"); assert kp.on_battery() and kp.mode() == "saving"'
check "plugged in: mains, or a USB-C charger" kp_py \
    'supply("BAT0", type="Battery"); supply("AC", type="Mains", online="1"); assert not kp.on_battery(); reset(); supply("BAT0", type="Battery"); supply("cros-usbpd-charger", type="USB", online="1"); assert not kp.on_battery()'
check "no battery (desktop, VM), or only a wireless mouse's: plugged-in mode" kp_py \
    'assert not kp.on_battery(); supply("hidpp_battery_0", type="Battery", scope="Device"); assert kp.mode() == "ac"'
check "full speed on battery: the flag wins" kp_py \
    'supply("BAT0", type="Battery"); open(kp.FULL, "w").write("1"); assert kp.mode() == "full"'
check "Battery saver chosen while plugged in: saving (default follows the charger)" kp_py \
    'supply("BAT0", type="Battery"); supply("AC", type="Mains", online="1"); assert kp.mode() == "ac"; open(kp.SAVER, "w").write("1"); assert kp.mode() == "saving" and kp.tlp_mode() == "bat"'
check "choosing one mode clears the other; auto follows the charger again (TLP: ac / bat / start)" kp_py \
    'open(kp.FULL, "w").write("1"); assert kp.tlp_mode() == "ac"; os.remove(kp.FULL); open(kp.SAVER, "w").write("1"); assert kp.tlp_mode() == "bat"; os.remove(kp.SAVER); assert kp.tlp_mode() == "start"'
check "apply with Battery saver chosen while plugged in: GPU capped like on battery" kp_py \
    'supply("BAT0", type="Battery"); supply("AC", type="Mains", online="1"); open(kp.SAVER, "w").write("plugged\n"); g = os.environ["KITE_SYS"] + "/class/drm/card0"; os.makedirs(g); [open(g + "/" + n, "w").write(v) for n, v in (("gt_RPn_freq_mhz", "200"), ("gt_RP0_freq_mhz", "650"), ("gt_max_freq_mhz", "650"), ("gt_boost_freq_mhz", "650"))]; kp.apply(); assert open(kp.STATE).read().strip() == "saving" and open(g + "/gt_max_freq_mhz").read() == "470"'
check "Settings > Battery: the three-stop Battery saver / Balanced / Best performance slider (kite-power saver / balanced / full)" bash -c \
    "grep -q 'Battery saver' '$REPO/packages/kite-desktop/usr/bin/kite-power-settings' && grep -q 'WANT = {SAVER: \"saver\", BALANCED: \"balanced\", PERFORMANCE: \"full\"}' '$REPO/packages/kite-desktop/usr/bin/kite-power-settings' && grep -q 'add_mark(BALANCED, Gtk.PositionType.BOTTOM, \"Bal\")' '$REPO/packages/kite-desktop/usr/bin/kite-power-settings' && ! grep -q 'Full speed on battery' '$REPO/packages/kite-desktop/usr/bin/kite-power-settings'"
check "Settings > Battery waits for a drag to end before switching (it passes the middle stop)" bash -c \
    "grep -q 'self.settle = GLib.timeout_add(SETTLE_MS, self.switch)' '$REPO/packages/kite-desktop/usr/bin/kite-power-settings'"
check "kite-desktop needs the kite-system that knows Balanced and the charge limit" grep -q 'kite-system (>= 1.3.2)' "$REPO/packages/kite-desktop/DEBIAN/control"
check "P/E cores found from the hybrid PMUs; none on the N4020" kp_py \
    'assert kp.e_cores() is None; d = os.environ["KITE_SYS"] + "/devices"; os.makedirs(d + "/cpu_atom"); os.makedirs(d + "/cpu_core"); open(d + "/cpu_atom/cpus", "w").write("12-19\n"); open(d + "/cpu_core/cpus", "w").write("0-11\n"); assert kp.e_cores() == "12-19" and kp.cpu_list("0-3,8") == [0, 1, 2, 3, 8]'
check "Intel GPU capped at 60 % of its range on battery (UHD 600: 200-650 MHz -> 470)" kp_py \
    'assert kp.gpu_cap(200, 650) == 470'
printf '#!/bin/sh\necho "$*" >> "%s/calls"\n' "$PW" > "$PW/bin/systemctl"; chmod 755 "$PW/bin/systemctl"
check "apply on battery: mode written, services on E-cores, GPU capped" kp_py \
    'supply("BAT0", type="Battery"); d = os.environ["KITE_SYS"]; os.makedirs(d + "/devices/cpu_atom"); os.makedirs(d + "/devices/cpu_core"); open(d + "/devices/cpu_atom/cpus", "w").write("12-19"); open(d + "/devices/cpu_core/cpus", "w").write("0-11"); g = d + "/class/drm/card0"; os.makedirs(g); [open(g + "/" + n, "w").write(v) for n, v in (("gt_RPn_freq_mhz", "200"), ("gt_RP0_freq_mhz", "650"), ("gt_max_freq_mhz", "650"), ("gt_boost_freq_mhz", "650"))]; kp.apply(); assert open(kp.STATE).read().strip() == "saving"; assert open(g + "/gt_max_freq_mhz").read() == "470" and open(g + "/gt_boost_freq_mhz").read() == "470"; assert "set-property --runtime system.slice AllowedCPUs=12-19" in open(os.environ["KITE_RUN"] + "/../calls").read()'
check "apply plugged in: every core, GPU full range" kp_py \
    'supply("BAT0", type="Battery"); supply("AC", type="Mains", online="1"); d = os.environ["KITE_SYS"]; os.makedirs(d + "/devices/cpu_atom"); os.makedirs(d + "/devices/cpu_core"); open(d + "/devices/cpu_atom/cpus", "w").write("12-19"); open(d + "/devices/cpu_core/cpus", "w").write("0-11"); g = d + "/class/drm/card0"; os.makedirs(g); [open(g + "/" + n, "w").write(v) for n, v in (("gt_RPn_freq_mhz", "200"), ("gt_RP0_freq_mhz", "650"), ("gt_max_freq_mhz", "470"), ("gt_boost_freq_mhz", "470"))]; kp.apply(); assert open(kp.STATE).read().strip() == "ac" and open(g + "/gt_max_freq_mhz").read() == "650"; assert open(os.environ["KITE_RUN"] + "/../calls").read().splitlines()[-1].endswith("AllowedCPUs=")'
printf '#!/bin/sh\necho "tlp $*" >> "%s/calls"\n' "$PW" > "$PW/bin/tlp"; chmod 755 "$PW/bin/tlp"
check "a chosen mode ends when the charger is plugged in (back to following it)" kp_py \
    'supply("BAT0", type="Battery"); supply("AC", type="Mains", online="0"); open(kp.FULL, "w").write("battery\n"); kp.apply(); assert os.path.exists(kp.FULL) and kp.mode() == "full"; supply("AC", type="Mains", online="1"); kp.apply(); assert not os.path.exists(kp.FULL) and kp.mode() == "ac" and "tlp start" in calls(), calls()'
check "and when it is unplugged: Battery saver chosen while plugged in ends" kp_py \
    'supply("BAT0", type="Battery"); supply("AC", type="Mains", online="1"); open(kp.SAVER, "w").write("plugged\n"); kp.apply(); assert kp.mode() == "saving"; supply("AC", type="Mains", online="0"); kp.apply(); assert not os.path.exists(kp.SAVER) and kp.mode() == "saving" and open(kp.STATE).read().strip() == "saving"'
check "battery level changes do not end a choice (same charger state)" kp_py \
    'supply("BAT0", type="Battery", capacity="80"); supply("AC", type="Mains", online="0"); open(kp.FULL, "w").write("battery\n"); kp.apply(); supply("BAT0", type="Battery", capacity="79"); kp.apply(); assert kp.mode() == "full"'
check "low-end CPU (N4020: 2 CPUs, no P/E cores): boost kept on battery, once" kp_py \
    'cpus("0-1"); supply("BAT0", type="Battery"); assert kp.low_end(); kp.apply(); t = open(kp.BOOST_CONF).read(); assert "CPU_BOOST_ON_BAT=1" in t and "CPU_HWP_DYN_BOOST_ON_BAT=1" in t and "CPU_ENERGY_PERF_POLICY_ON_BAT=balance_power" in t and "2 logical CPUs" in t; assert calls() == ["tlp start"], calls(); kp.apply(); assert calls() == ["tlp start"], calls()'
check "low-end CPU at full speed: TLP's plugged-in settings stay (tlp ac)" kp_py \
    'cpus("0-3"); supply("BAT0", type="Battery"); open(kp.FULL, "w").write("battery\n"); kp.apply(); assert os.path.exists(kp.BOOST_CONF) and calls() == ["tlp ac"], calls()'
check "other CPUs (8 CPUs, or P/E cores): no boost on battery, drop-in removed" kp_py \
    'cpus("0-7"); open(kp.BOOST_CONF, "w").write("x"); assert not kp.low_end(); kp.apply(); assert not os.path.exists(kp.BOOST_CONF) and calls() == ["tlp start"]; reset(); cpus("0-3", hybrid=True); assert not kp.low_end(); kp.apply(); assert not os.path.exists(kp.BOOST_CONF) and "tlp start" not in calls()'
check "unknown CPU count: left alone" kp_py \
    'assert kp.cpu_count() == 0 and not kp.low_end() and not kp.tune_boost()'
check "kite-system purge removes the boost drop-in" grep -q 'rm -f /etc/tlp.d/61-kite-boost.conf' "$REPO/packages/kite-system/DEBIAN/postrm"

# Balanced: chosen only, never by the charger
check "Balanced is a choice: mode balanced, TLP's battery settings (tlp bat)" kp_py \
    'supply("BAT0", type="Battery"); supply("AC", type="Mains", online="1"); assert kp.mode() == "ac" and not kp.chosen(); open(kp.BALANCED, "w").write("plugged\n"); assert kp.mode() == "balanced" and kp.tlp_mode() == "bat" and kp.chosen()'
check "the charger never selects Balanced: battery -> saving, plugged in -> ac" kp_py \
    'supply("BAT0", type="Battery"); supply("AC", type="Mains", online="0"); kp.apply(); assert get(kp.STATE) == "saving"; supply("AC", type="Mains", online="1"); kp.apply(); assert get(kp.STATE) == "ac" and not os.path.exists(kp.BALANCED_CONF)'
check "apply with Balanced: processor drop-in written, then TLP once; GPU full range, services on every core" kp_py \
    'supply("BAT0", type="Battery"); supply("AC", type="Mains", online="1"); cpus("0-3", hybrid=True); g = os.environ["KITE_SYS"] + "/class/drm/card0"; [put(g + "/" + n, v) for n, v in (("gt_RPn_freq_mhz", "200"), ("gt_RP0_freq_mhz", "650"), ("gt_max_freq_mhz", "470"), ("gt_boost_freq_mhz", "470"))]
open(kp.BALANCED, "w").write("plugged\n"); kp.apply(); t = open(kp.BALANCED_CONF).read()
assert "CPU_ENERGY_PERF_POLICY_ON_BAT=balance_performance" in t and "CPU_BOOST_ON_BAT=1" in t and "CPU_HWP_DYN_BOOST_ON_BAT=1" in t, t
assert get(kp.STATE) == "balanced" and get(g + "/gt_max_freq_mhz") == "650" and get(g + "/gt_boost_freq_mhz") == "650"
assert calls().count("tlp bat") == 1 and calls()[-1].endswith("AllowedCPUs="), calls()
kp.apply(); assert calls().count("tlp bat") == 1, calls()'
check "Balanced's drop-in sorts after the boost drop-in (its energy policy wins) and sits beside it" kp_py \
    'assert os.path.dirname(kp.BALANCED_CONF) == os.path.dirname(kp.BOOST_CONF) and os.path.basename(kp.BALANCED_CONF) == "62-kite-balanced.conf" > os.path.basename(kp.BOOST_CONF)'
check "Balanced ends when the charger is unplugged: drop-in gone, TLP follows the charger, Battery saver" kp_py \
    'supply("BAT0", type="Battery"); supply("AC", type="Mains", online="1"); open(kp.BALANCED, "w").write("plugged\n"); kp.apply(); assert os.path.exists(kp.BALANCED_CONF); supply("AC", type="Mains", online="0"); kp.apply(); assert not os.path.exists(kp.BALANCED) and not os.path.exists(kp.BALANCED_CONF) and get(kp.STATE) == "saving" and calls() == ["tlp bat", "tlp start"], calls()'
check "after a restart Balanced's drop-in is left behind: removed, TLP applied again" kp_py \
    'supply("BAT0", type="Battery"); open(kp.BALANCED_CONF, "w").write(kp.BALANCED_TEXT); kp.apply(); assert not os.path.exists(kp.BALANCED_CONF) and calls() == ["tlp start"] and get(kp.STATE) == "saving", calls()'
check "kite-power balanced / saver / full / auto: one choice at a time, TLP run once each, after the drop-in" kp_py \
    'supply("BAT0", type="Battery"); supply("AC", type="Mains", online="1")
if os.geteuid() == 0:
    assert kp.main(["balanced"]) == 0 and kp.mode() == "balanced" and get(kp.BALANCED) == "plugged" and calls() == ["tlp bat"], calls()
    assert kp.main(["saver"]) == 0 and kp.mode() == "saving" and not os.path.exists(kp.BALANCED) and not os.path.exists(kp.BALANCED_CONF) and calls() == ["tlp bat", "tlp bat"], calls()
    assert kp.main(["full"]) == 0 and kp.mode() == "full" and not os.path.exists(kp.SAVER) and calls()[-1] == "tlp ac"
    assert kp.main(["balanced"]) == 0 and not os.path.exists(kp.FULL) and os.path.exists(kp.BALANCED_CONF)
    assert kp.main(["auto"]) == 0 and kp.mode() == "ac" and not kp.chosen() and not os.path.exists(kp.BALANCED_CONF) and calls()[-1] == "tlp start"
assert kp.main(["turbo"]) == 2 and kp.main(["balanced", "x"]) == 2'
check "kite-system removal takes Balanced's drop-in and the sleep record with it" bash -c \
    "grep -q 'rm -f /etc/tlp.d/62-kite-balanced.conf' '$REPO/packages/kite-system/DEBIAN/postrm' && grep -q 'rm -f /var/lib/kite/sleep-log /var/lib/kite/sleep-pre' '$REPO/packages/kite-system/DEBIAN/postrm'"

# The screen: panel self refresh through i915's debug switch (fake debugfs;
# a write to the switch changes the status like the kernel does)
PSR_FAKE='d = os.environ["KITE_SYS"] + "/kernel/debug/dri/0"; kp.PSR_WAIT = 0
def panel(offers="yes", how="disabled", extra=""):
    put(d + "/i915_edp_psr_status", "Sink support: PSR = %s [0x01]\nPSR mode: %s\n%s" % (offers, how, extra)); put(d + "/i915_edp_psr_debug", "0\n")
real_write = kp.write
def kernel(path, value):
    if path.endswith("i915_edp_psr_debug") and works:
        put(d + "/i915_edp_psr_status", "Sink support: PSR = yes [0x01]\nPSR mode: %s\n" % ("PSR1 enabled" if str(value) == "3" else "disabled"))
    return real_write(path, value)
kp.write = kernel; works = True
'
check "Battery saver: self refresh switched on (PSR1) where the panel offers it and the firmware leaves it off; given back plugged in" kp_py \
    "$PSR_FAKE"'supply("BAT0", type="Battery"); supply("AC", type="Mains", online="0"); panel(); kp.apply()
assert get(d + "/i915_edp_psr_debug") == "3" and get(kp.PSR_MARK) == d + "/i915_edp_psr_debug", get(kp.PSR_MARK)
assert kp.panel_lines()[0] == "self refresh on (PSR1, switched on by KiteOS)", kp.panel_lines()
kp.apply(); assert get(d + "/i915_edp_psr_debug") == "3"
supply("AC", type="Mains", online="1"); kp.apply(); assert get(d + "/i915_edp_psr_debug") == "0" and not os.path.exists(kp.PSR_MARK)
assert kp.panel_lines()[0].startswith("self refresh off now"), kp.panel_lines()'
check "Balanced switches self refresh on too; Best performance on battery does not" kp_py \
    "$PSR_FAKE"'supply("BAT0", type="Battery"); supply("AC", type="Mains", online="1"); panel(); open(kp.BALANCED, "w").write("plugged\n"); kp.apply(); assert get(d + "/i915_edp_psr_debug") == "3"
reset(); supply("BAT0", type="Battery"); supply("AC", type="Mains", online="0"); panel(); open(kp.FULL, "w").write("battery\n"); kp.apply(); assert get(d + "/i915_edp_psr_debug") == "0"'
check "self refresh left alone: panel without it, already on by default, sink not reliable, someone else's switch" kp_py \
    "$PSR_FAKE"'supply("BAT0", type="Battery")
for kw in (dict(offers="no"), dict(how="PSR1 enabled"), dict(extra="PSR sink not reliable: yes\n")):
    panel(**kw); kp.apply(); assert get(d + "/i915_edp_psr_debug") == "0" and not os.path.exists(kp.PSR_MARK), kw
panel(); put(d + "/i915_edp_psr_debug", "1\n"); kp.apply(); assert get(d + "/i915_edp_psr_debug") == "1" and not os.path.exists(kp.PSR_MARK)
panel(offers="no"); assert kp.panel_lines()[0] == "self refresh off: the panel does not offer it"; panel(how="PSR1 enabled"); assert kp.panel_lines()[0] == "self refresh on (PSR1)"'
check "self refresh off switches: PANEL_SELF_REFRESH=0 in display.conf, enable_psr=0 on the kernel command line" kp_py \
    "$PSR_FAKE"'supply("BAT0", type="Battery"); panel(); put(os.environ["KITE_ETC"] + "/display.conf", "SATURATION=1.2\nPANEL_SELF_REFRESH=0\n"); kp.apply(); assert get(d + "/i915_edp_psr_debug") == "0" and "PANEL_SELF_REFRESH=0" in kp.panel_lines()[0]
os.remove(os.environ["KITE_ETC"] + "/display.conf"); put(os.environ["KITE_SYS"] + "/module/i915/parameters/enable_psr", "0\n"); kp.apply(); assert get(d + "/i915_edp_psr_debug") == "0"
put(os.environ["KITE_SYS"] + "/module/i915/parameters/enable_psr", "-1\n"); kp.apply(); assert get(d + "/i915_edp_psr_debug") == "3"'
check "a panel that will not switch on: switch given back, not tried again until a restart" kp_py \
    "$PSR_FAKE"'works = False; supply("BAT0", type="Battery"); panel(); kp.apply(); assert get(d + "/i915_edp_psr_debug") == "0" and get(kp.PSR_MARK) == "refused"
works = True; kp.apply(); assert get(d + "/i915_edp_psr_debug") == "0"; supply("AC", type="Mains", online="1"); kp.apply(); assert get(kp.PSR_MARK) == "refused"
assert "would not switch on" in kp.panel_lines()[0]'
check "the screen in words: frame-buffer compression, display idle states, DRRS" kp_py \
    'd = os.environ["KITE_SYS"] + "/kernel/debug/dri/0"; put(d + "/i915_fbc_status", "FBC disabled: plane not visible\n"); put(d + "/i915_dmc_info", "DMC initialized: yes\nfw loaded: yes\npath: i915/glk_dmc_ver1_04.bin\nDC3 -> DC5 count: 412\n"); put(d + "/crtc-0/i915_drrs_status", "DRRS capable: yes\nDRRS enabled: no\n")
assert kp.panel_lines() == ["frame-buffer compression off: plane not visible", "display idle states: firmware loaded, entered 412 times", "lower refresh rate while the picture is still (DRRS): off"], kp.panel_lines()
put(d + "/i915_fbc_status", "FBC enabled\nCompressing: yes\n"); put(d + "/i915_dmc_info", "DMC initialized: no\nfw loaded: no\n"); assert kp.panel_lines()[:2] == ["frame-buffer compression on", "display idle states: firmware NOT loaded (package firmware-intel-graphics)"]'
check "self refresh on by default in display.conf, with what it is and how to switch it off" bash -c \
    "grep -qx 'PANEL_SELF_REFRESH=1' '$REPO/packages/kite-desktop/etc/kite/display.conf' && grep -q '0 = never' '$REPO/packages/kite-desktop/etc/kite/display.conf'"

# Idle devices TLP does not reach: I2C and SPI, and non-PCI I2C controllers
IDLE_FAKE='b = os.environ["KITE_SYS"] + "/bus"
def dev(bus, name, control, parent=None):
    put("%s/%s/devices/%s/power/control" % (b, bus, name), control + "\n")
    if parent:
        os.makedirs(b + "/" + parent, exist_ok=True); put("%s/%s/devices/%s/device/power/control" % (b, bus, name), "on\n"); os.symlink(b + "/" + parent, "%s/%s/devices/%s/device/subsystem" % (b, bus, name))
def ctl(bus, name, sub=""):
    return get("%s/%s/devices/%s/%spower/control" % (b, bus, name, sub))
dev("i2c", "i2c-0", "on", parent="platform"); dev("i2c", "i2c-1", "auto", parent="pci"); dev("i2c", "0-0015", "on"); dev("spi", "spi0.0", "on"); dev("i2c", "0-002c", "auto"); dev("platform", "serial8250", "on"); dev("mmc", "mmc0:0001", "on")
'
check "Battery saver: I2C and SPI devices and non-PCI I2C controllers may sleep; PCI, platform and storage left alone" kp_py \
    "$IDLE_FAKE"'supply("BAT0", type="Battery"); supply("AC", type="Mains", online="0"); kp.apply()
assert [ctl("i2c", "i2c-0"), ctl("i2c", "0-0015"), ctl("spi", "spi0.0"), ctl("i2c", "i2c-0", "device/")] == ["auto"] * 4
assert [ctl("i2c", "i2c-1", "device/"), ctl("platform", "serial8250"), ctl("mmc", "mmc0:0001")] == ["on"] * 3
assert len(get(kp.DEV_MARK).splitlines()) == 4 and kp.awake_platform() == ["serial8250"], get(kp.DEV_MARK)
kp.apply(); assert len(get(kp.DEV_MARK).splitlines()) == 4'
check "plugged in: only the devices KiteOS changed are held awake again" kp_py \
    "$IDLE_FAKE"'supply("BAT0", type="Battery"); supply("AC", type="Mains", online="0"); kp.apply(); supply("AC", type="Mains", online="1"); kp.apply()
assert [ctl("i2c", "i2c-0"), ctl("i2c", "0-0015"), ctl("spi", "spi0.0"), ctl("i2c", "i2c-0", "device/")] == ["on"] * 4 and ctl("i2c", "0-002c") == "auto" and ctl("i2c", "i2c-1") == "auto" and not os.path.exists(kp.DEV_MARK)'
check "Balanced lets them sleep too; IDLE_DEVICES_SKIP and IDLE_DEVICES=0 in power.conf are kept" kp_py \
    "$IDLE_FAKE"'supply("BAT0", type="Battery"); supply("AC", type="Mains", online="1"); open(kp.BALANCED, "w").write("plugged\n"); put(os.environ["KITE_ETC"] + "/power.conf", "IDLE_DEVICES=1\nIDLE_DEVICES_SKIP=\"0-0015 spi0.0\"\n"); kp.apply()
assert ctl("i2c", "i2c-0") == "auto" and ctl("i2c", "0-0015") == "on" and ctl("spi", "spi0.0") == "on"
put(os.environ["KITE_ETC"] + "/power.conf", "IDLE_DEVICES=0\n"); kp.apply(); assert ctl("i2c", "i2c-0") == "on" and not os.path.exists(kp.DEV_MARK)'
check "power.conf ships with idle devices on and nothing skipped" bash -c \
    "grep -qx 'IDLE_DEVICES=1' '$REPO/packages/kite-system/etc/kite/power.conf' && grep -qx 'IDLE_DEVICES_SKIP=\"\"' '$REPO/packages/kite-system/etc/kite/power.conf'"

# Sleep: what a sleep with the lid closed costs
SLEEP_FAKE='import json
def battery(charge, online="0"):
    supply("BAT0", type="Battery", charge_now=str(charge), charge_full="4000000", voltage_min_design="11400000"); supply("AC", type="Mains", online=online)
def slept(secs, charge_after, verb="suspend", online="0", before=3000000):
    battery(before, online); kp.sleep_pre(verb); note = json.loads(get(kp.SLEEP_PRE)); note["t"] -= secs; put(kp.SLEEP_PRE, json.dumps(note)); battery(charge_after, online); kp.sleep_post(verb)
put(os.environ["KITE_SYS"] + "/power/mem_sleep", "[s2idle] deep\n")
'
check "an hour asleep on battery: 1 % of a 45.6 Wh battery, 0.46 W, sleep type noted" kp_py \
    "$SLEEP_FAKE"'slept(3600, 2960000); e = kp.sleeps()[-1]
assert e["kind"] == "suspend" and e["type"] == "s2idle" and e["battery"] and 3599 <= e["secs"] <= 3602 and abs(e["pct"] - 1.0) < 0.01 and abs(e["wh"] - 0.456) < 0.001, e
pct, watts, n = kp.sleep_drain(); assert abs(pct - 1.0) < 0.01 and abs(watts - 0.456) < 0.002 and n == 1, (pct, watts, n)
assert kp.mem_sleep() == ("s2idle", ["deep"]) and not os.path.exists(kp.SLEEP_PRE) and oct(os.stat(kp.SLEEP_LOG).st_mode)[-3:] == "644"
assert kp.sleep_report()[0].startswith("Asleep with the lid closed, the laptop uses about 1.0 % of the battery an hour (0.46 W, from the last 1 sleep on battery)"), kp.sleep_report()'
check "not counted: hibernation, sleeps while plugged in, sleeps under ten minutes; the average weighs by time" kp_py \
    "$SLEEP_FAKE"'os.environ["SYSTEMD_SLEEP_ACTION"] = "hibernate"; slept(7200, 2900000, verb="suspend-then-hibernate"); assert kp.sleeps()[-1]["kind"] == "hibernate"
os.environ["SYSTEMD_SLEEP_ACTION"] = "suspend"; slept(3600, 3000000, online="1"); slept(300, 2990000); assert kp.sleep_drain() is None and kp.sleep_report()[0].startswith("No sleep on battery"), kp.sleep_drain()
slept(3600, 2960000, verb="suspend-then-hibernate"); slept(7200, 2960000); pct, watts, n = kp.sleep_drain(); assert n == 2 and abs(pct - 2.0 / 3) < 0.01, (pct, n)'
check "time in the deepest idle state noted where the firmware counts it; the record keeps the newest 30" kp_py \
    "$SLEEP_FAKE"'r = os.environ["KITE_SYS"] + "/devices/system/cpu/cpuidle/low_power_idle_system_residency_us"; put(r, "1000000\n"); battery(3000000); kp.sleep_pre("suspend"); note = json.loads(get(kp.SLEEP_PRE)); note["t"] -= 1000; put(kp.SLEEP_PRE, json.dumps(note)); put(r, "901000000\n"); kp.sleep_post("suspend"); assert kp.sleeps()[-1]["deep_pct"] == 90, kp.sleeps()[-1]
[slept(900, 2990000) for _ in range(35)]; assert len(kp.sleeps()) == kp.SLEEP_KEEP == 30
kp.sleep_post("suspend"); assert len(kp.sleeps()) == 30'
check "systemd's sleep hook hands both ends of a sleep to kite-power, and never fails a sleep" bash -c \
    "h='$REPO/packages/kite-system/usr/lib/systemd/system-sleep/kite-sleep-record'; grep -q 'pre|post) /usr/sbin/kite-power sleep \"\$1\" \"\${2:-suspend}\" || true' \"\$h\" && [ \"\$(tail -n 1 \"\$h\")\" = 'exit 0' ]"
check "the sleep record is the hook's to write: not through the polkit action" kp_py \
    'os.environ["PKEXEC_UID"] = "1000"; assert kp.main(["sleep", "pre", "suspend"]) in (1, 2) and not os.path.exists(kp.SLEEP_PRE)'
check "kite-power sleep (no root): the cost in words, for Settings > Battery" bash -c \
    "KITE_VAR='$PW/none' python3 '$KP' sleep | grep -q '^No sleep on battery of ten minutes or more has been measured yet.$' && grep -q '\[KP, \"sleep\"\]' '$REPO/packages/kite-desktop/usr/bin/kite-power-settings'"
check "kite-power full/saver/auto need root" bash -c "! KITE_RUN='$PW/run' python3 '$KP' full 2>/dev/null || [ \"\$(id -u)\" = 0 ]"
TC=$REPO/packages/kite-system/etc/tlp.d/60-kite.conf
check "TLP on battery: energy policy power, no turbo, no dynamic boost" bash -c \
    "grep -qx 'CPU_ENERGY_PERF_POLICY_ON_BAT=power' '$TC' && grep -qx 'CPU_BOOST_ON_BAT=0' '$TC' && grep -qx 'CPU_HWP_DYN_BOOST_ON_BAT=0' '$TC'"
check "TLP on battery: PCIe powersupersave, runtime PM, Wi-Fi power saving" bash -c \
    "grep -qx 'PCIE_ASPM_ON_BAT=powersupersave' '$TC' && grep -qx 'RUNTIME_PM_ON_BAT=auto' '$TC' && grep -qx 'WIFI_PWR_ON_BAT=on' '$TC'"
check "TLP: Bluetooth adapter never autosuspended (headphones), off on battery only when unused" bash -c \
    "grep -qx 'USB_EXCLUDE_BTUSB=1' '$TC' && grep -qx 'DEVICES_TO_DISABLE_ON_BAT_NOT_IN_USE=\"bluetooth\"' '$TC'"
check "TLP is a kite-system dependency (kite-update brings it)" grep -q 'ca-certificates, tlp$' "$REPO/packages/kite-system/DEBIAN/control"
check "kite-power.service ordered after multi-user.target like tlp.service (no ordering cycle at boot)" \
    grep -qx 'After=multi-user.target tlp.service' "$REPO/packages/kite-system/usr/lib/systemd/system/kite-power.service"
check "plug/unplug runs kite-power through systemd" grep -q 'SUBSYSTEM=="power_supply".*systemctl --no-block start kite-power.service' "$REPO/packages/kite-system/usr/lib/udev/rules.d/90-kite-power.rules"
check "Settings > Battery switches without a password for the person at the laptop" bash -c \
    "grep -q '<allow_active>yes</allow_active>' '$REPO/packages/kite-system/usr/share/polkit-1/actions/org.kiteos.power.policy' && grep -q '/usr/sbin/kite-power' '$REPO/packages/kite-system/usr/share/polkit-1/actions/org.kiteos.power.policy'"
check "Brave's energy saver on battery (policy)" python3 -c "import json, sys; sys.exit(0 if json.load(open('$REPO/packages/kite-desktop/etc/brave/policies/managed/kite.json')).get('BatterySaverModeAvailability') == 2 else 1)"

echo "== desktop kept in memory (kite-ui-protect, Xorg, MGLRU)"
UP=$REPO/packages/kite-desktop/usr/lib/kite/kite-ui-protect
U=$T/uiprot; mkdir -p "$U/bin" "$U/proc"
me=$(id -u)
mkproc() {      # pid, program, cgroup
    mkdir -p "$U/proc/$1"; ln -sfn "$2" "$U/proc/$1/exe"; echo "0::$3" > "$U/proc/$1/cgroup"
}
mkproc 101 /usr/bin/xfwm4 "/user.slice/user-$me.slice/session-2.scope"
mkproc 102 /usr/bin/picom "/user.slice/user-$me.slice/session-2.scope"
mkproc 103 /opt/brave.com/brave/brave "/user.slice/user-$me.slice/session-2.scope"
mkproc 104 /usr/bin/picom "/user.slice/user-$me.slice/kite-ui-$me.scope"
mkproc 105 /tmp/xfwm4 "/user.slice/user-$me.slice/session-2.scope"
mkproc 106 /usr/bin/xfwm4 "/user.slice/user-4242.slice/session-3.scope"; chown 4242 "$U/proc/106"
printf '#!/bin/sh\n[ "$1" = is-active ] && exit ${FAKE_ACTIVE:-1}\nexit 0\n' > "$U/bin/systemctl"
printf '#!/bin/sh\necho "$*" >> "%s/calls"\n[ "$5" = StartTransientUnit ] && exit ${FAKE_START_EXIT:-0}\nexit 0\n' "$U" > "$U/bin/busctl"
chmod 755 "$U/bin/systemctl" "$U/bin/busctl"
up() { rm -f "$U/calls"; env PATH="$U/bin:/usr/bin:/bin" KITE_PROC="$U/proc" PKEXEC_UID="$me" "$@" sh "$UP"; }
up; check "the caller's xfwm4 and picom go into a protected scope (no swap); Brave, renamed programs, other users' and already moved ones do not" \
    test "$(cat "$U/calls")" = "call org.freedesktop.systemd1 /org/freedesktop/systemd1 org.freedesktop.systemd1.Manager StartTransientUnit ssa(sv)a(sa(sv)) kite-ui-$me.scope fail 5 PIDs au 2 101 102 Slice s user-$me.slice Description s KiteOS desktop kept in memory (window manager, compositor) MemoryLow t 134217728 MemorySwapMax t 0 0"
up FAKE_ACTIVE=0; check "scope already there (picom restarted): attached" \
    test "$(cat "$U/calls")" = "call org.freedesktop.systemd1 /org/freedesktop/systemd1 org.freedesktop.systemd1.Manager AttachProcessesToUnit ssau kite-ui-$me.scope  2 101 102"
up FAKE_START_EXIT=1; check "two calls at login race: the loser attaches" \
    test "$(tail -n1 "$U/calls" | cut -d' ' -f5-6)" = "AttachProcessesToUnit ssau"
rm -rf "$U/proc/101" "$U/proc/102"; up; check "nothing to move: no systemd call" test ! -e "$U/calls"
check "kite-ui-protect only through pkexec" bash -c "! env -u PKEXEC_UID sh '$UP' 2>/dev/null && ! PKEXEC_UID='0 1' sh '$UP' 2>/dev/null"
check "polkit: no password at the laptop, nobody else" bash -c \
    "p='$REPO/packages/kite-desktop/usr/share/polkit-1/actions/org.kiteos.ui-protect.policy'; grep -q '<allow_active>yes</allow_active>' \"\$p\" && grep -q '<allow_any>no</allow_any>' \"\$p\" && grep -q '<allow_inactive>no</allow_inactive>' \"\$p\" && grep -q '>/usr/lib/kite/kite-ui-protect<' \"\$p\""
D=$REPO/packages/kite-desktop/usr/lib/systemd/system
check "X server (pointer) kept in memory: lightdm.service protected, no swap, and its slice passes it on" bash -c \
    "grep -qx 'MemoryLow=256M' '$D/lightdm.service.d/kite-ui.conf' && grep -qx 'MemorySwapMax=0' '$D/lightdm.service.d/kite-ui.conf' && grep -qx 'MemoryLow=256M' '$D/system.slice.d/kite-ui.conf'"
check "user slices pass on the desktop scope's 128 MiB" bash -c \
    "grep -qx 'MemoryLow=128M' '$D/user.slice.d/kite-ui.conf' && grep -qx 'MemoryLow=128M' '$D/user-.slice.d/kite-ui.conf' && grep -q 'low=\$((128 \* 1024 \* 1024))' '$UP'"
printf '#!/bin/sh\necho protect >> "%s/protect"\n' "$U" > "$U/bin/protect-ui"; chmod 755 "$U/bin/protect-ui"
printf '#!/bin/sh\nexit 0\n' > "$U/bin/xfconf-query"; printf '#!/bin/sh\nexec sleep 30\n' > "$U/bin/picom"; chmod 755 "$U/bin/xfconf-query" "$U/bin/picom"
rm -f "$U/protect"; env PATH="$U/bin:/usr/bin:/bin" XDG_RUNTIME_DIR="$U" KITE_DISPLAY_CONF=/nonexistent KITE_POWER_STATE=/nonexistent KITE_PROTECT_UI="$U/bin/protect-ui" timeout 5 sh "$SC" || true
sleep 1; pkill -f "^sleep 30$" || true
check "start-compositor asks for the protection at login and after picom starts" test "$(wc -l < "$U/protect")" -eq 2
check "MGLRU on with a 1 s working-set guard (as on ChromeOS)" bash -c \
    "grep -qx 'w- /sys/kernel/mm/lru_gen/enabled - - - - y' '$REPO/packages/kite-system/usr/lib/tmpfiles.d/kite-memory.conf' && grep -qx 'w- /sys/kernel/mm/lru_gen/min_ttl_ms - - - - 1000' '$REPO/packages/kite-system/usr/lib/tmpfiles.d/kite-memory.conf'"
check "kite-desktop depends on pkexec" grep -q 'procps, pkexec,' "$REPO/packages/kite-desktop/DEBIAN/control"

echo "== kite-tasks (Task Manager)"
KT=$REPO/packages/kite-desktop/usr/bin/kite-tasks
FP=$T/tasks/proc; FA=$T/tasks/apps; FS=$T/tasks/autostart-sys; FU=$T/tasks/autostart-user
python3 - "$FP" "$FA" "$FS" <<'TASKS_FIXTURE'
import os, sys
proc, apps, sysauto = sys.argv[1:4]
def mk(pid, comm, ppid, uid, exe, argv, ticks=0, anon=1000):
    d = os.path.join(proc, str(pid)); os.makedirs(d)
    open(d + "/stat", "w").write("%d (%s) S %d 0 0 0 0 0 0 0 0 0 %d 0 0 0 20 0 1 0 %d 0 0" % (pid, comm, ppid, ticks, 100 + pid))
    open(d + "/status", "w").write("Name:\t%s\nUid:\t%d\t%d\t%d\t%d\nRssAnon:\t%d kB\n" % (comm, uid, uid, uid, uid, anon))
    open(d + "/cmdline", "w").write("\0".join(argv) + "\0")
    os.symlink(exe, d + "/exe")
mk(1, "systemd", 0, 0, "/usr/lib/systemd/systemd", ["/sbin/init"])
mk(50, "xfce4-session", 1, 1000, "/usr/bin/xfce4-session", ["xfce4-session"])
mk(100, "xfce4-panel", 50, 1000, "/usr/bin/xfce4-panel", ["xfce4-panel"])
mk(101, "wrapper-2.0", 100, 1000, "/usr/lib/x/wrapper-2.0", ["wrapper-2.0", "/x/libdocklike.so", "20", "1", "docklike", "Docklike Taskbar"])
mk(200, "code", 101, 1000, "/usr/share/code/code", ["/usr/share/code/code"], anon=200000)
mk(201, "code", 200, 1000, "/usr/share/code/code", ["/usr/share/code/code", "--type=renderer"], anon=300000)
mk(300, "brave-browser-s", 50, 1000, "/usr/bin/bash", ["/bin/bash", "/usr/bin/brave-browser-stable.distrib"])
mk(301, "brave", 300, 1000, "/opt/brave.com/brave/brave", ["/opt/brave.com/brave/brave"])
mk(400, "nm-applet", 50, 1000, "/usr/bin/nm-applet", ["nm-applet"])
mk(450, "Thunar", 50, 1000, "/usr/bin/thunar", ["thunar", "--daemon"])
mk(500, "NetworkManager", 1, 0, "/usr/sbin/NetworkManager", ["/usr/sbin/NetworkManager"])
open(proc + "/meminfo", "w").write("MemTotal: 4000 kB\nMemAvailable: 1000 kB\nZswap: 10 kB\nZswapped: 40 kB\n")
open(proc + "/200/io", "w").write("rchar: 9\nwchar: 9\nread_bytes: 4096\nwrite_bytes: 8192\n")
open(proc + "/stat", "w").write("cpu  100 0 100 700 100 0 0 0 0 0\n")
os.makedirs(apps); os.makedirs(sysauto)
for name, body in (("code", "Name=Visual Studio Code\nExec=/usr/share/code/code %F\nIcon=vscode"),
                   ("brave-browser", "Name=Brave Web Browser\nExec=/usr/bin/brave-browser-stable %U\nIcon=brave-browser"),
                   ("thunar-bulk-rename", "Name=Bulk Rename\nExec=thunar --bulk-rename %F"),
                   ("thunar", "Name=Thunar File Manager\nExec=thunar %F"),
                   ("nm-applet", "Name=Network\nExec=nm-applet\nNoDisplay=true")):
    open("%s/%s.desktop" % (apps, name), "w").write("[Desktop Entry]\nType=Application\n" + body + "\n")
for name, body in (("blueman", "Name=Blueman Applet\nExec=blueman-applet"),
                   ("xfsettingsd", "Name=Xfce Settings Daemon\nExec=xfsettingsd\nOnlyShowIn=XFCE;"),
                   ("gnome-only", "Name=GNOME thing\nExec=x\nOnlyShowIn=GNOME;")):
    open("%s/%s.desktop" % (sysauto, name), "w").write("[Desktop Entry]\nType=Application\n" + body + "\n")
TASKS_FIXTURE
# Drives for the Performance tab: the eMMC (system), a USB stick, an SD card,
# and devices that are not drives (loop, zram, an eMMC boot area, a CD
# drive, an empty card reader).
python3 - "$FP" "$T/tasks/sys" <<'DISKS_FIXTURE'
import os, sys
proc, sysd = sys.argv[1:3]
def drive(path, dev, size, files=None, parts=()):
    d = os.path.join(sysd, "devices", path, dev)
    os.makedirs(os.path.join(d, "device"), exist_ok=True)
    open(d + "/size", "w").write(str(size))
    for k, v in (files or {}).items():
        open(os.path.join(d, "device", k), "w").write(v + "\n")
    for p in parts:
        os.makedirs(os.path.join(d, p), exist_ok=True)
        open(os.path.join(d, p, "partition"), "w").write("1")
        os.makedirs(os.path.join(sysd, "class/block"), exist_ok=True)
        os.symlink(os.path.join(d, p), os.path.join(sysd, "class/block", p))
    os.makedirs(os.path.join(sysd, "block"), exist_ok=True)
    os.symlink(d, os.path.join(sysd, "block", dev))
drive("platform/mmc0", "mmcblk0", 61071360, {"type": "MMC", "name": "DA4032"}, ("mmcblk0p1", "mmcblk0p2"))
drive("pci0/usb1/1-1/host0/target0", "sda", 30310400, {"vendor": "Kingston", "model": "DataTraveler 3.0"}, ("sda1",))
drive("platform/mmc1", "mmcblk1", 3000000, {"type": "SD", "name": "SD32G"})
drive("platform/mmc2", "mmcblk2", 0, {"type": "SD"})                # empty reader
drive("virtual", "loop0", 1000)
drive("virtual", "zram0", 1000)
drive("platform/mmc0", "mmcblk0boot0", 8192)
drive("pci0/ata1", "sr0", 1000)
os.makedirs(os.path.join(proc, "self"), exist_ok=True)
open(os.path.join(proc, "self/mounts"), "w").write(
    "/dev/mmcblk0p2 / ext4 rw 0 0\n/dev/sda1 /media/kite/USB\\040STICK vfat rw 0 0\nproc /proc proc rw 0 0\n")
DISKS_FIXTURE
kt_py() { KITE_PROC=$FP KITE_SYS=$T/tasks/sys KITE_APP_DIRS=$FA KITE_AUTOSTART_SYSTEM=$FS KITE_AUTOSTART_USER=$FU python3 - "$KT" <<TASKS_PY
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("kt", sys.argv[1])
spec = importlib.util.spec_from_loader("kt", loader); kt = importlib.util.module_from_spec(spec); loader.exec_module(kt)
procs = kt.list_procs(); idx = kt.AppIndex()
def groups(windows=None, admin=False):
    return {g["name"]: g for g in kt.group_processes(procs, 1000, idx, windows, admin)}
$1
TASKS_PY
}
check "an app with everything it started is one row (VS Code, 2 processes)" kt_py \
    'g = groups({201})["Visual Studio Code"]; assert g["kind"] == "app" and g["pids"] == [200, 201], g'
check "app memory is the private memory of all its processes" kt_py \
    'assert sum(procs[p].mem for p in groups({201})["Visual Studio Code"]["pids"]) == 500000 * 1024'
check "Brave through its launcher script is still Brave" kt_py \
    'g = groups({301})["Brave Web Browser"]; assert g["kind"] == "app" and g["pids"] == [300, 301], g'
check "no window: a background process, even with a .desktop file" kt_py \
    'assert groups(set())["Visual Studio Code"]["kind"] == "background"'
check "Thunar is Thunar, not Bulk Rename (same program)" kt_py \
    'assert "Thunar File Manager" in groups({450}) and "Bulk Rename" not in groups({450})'
check "panel plugins by their own name, not ended from here" kt_py \
    'g = groups(set())["Panel: Docklike Taskbar"]; assert g["kind"] == "background" and not g["endable"]'
check "the desktop itself and system processes cannot be ended" kt_py \
    'gs = groups(set()); assert not gs["xfce4-session"]["endable"] and not gs["NetworkManager"]["endable"] and gs["NetworkManager"]["kind"] == "system"'
check "as administrator, system processes can be ended (never init)" kt_py \
    'gs = groups(set(), admin=True); assert gs["NetworkManager"]["endable"] and not gs["systemd"]["endable"]'
check "memory figures in bytes, zswap included" kt_py \
    'm = kt.meminfo(); assert m["MemTotal"] == 4096000 and m["Zswapped"] == 40960 and kt.cpu_ticks() == (200, 1000)'
check "disk counters: read + written, unknown when not readable" kt_py \
    'assert kt.io_bytes(200) == 12288 and kt.io_bytes(201) is None'
check "TCP traffic per process from ss (QUIC/UDP has no counters)" kt_py \
    's = "0  0  10.0.0.2:5000  1.2.3.4:443 users:((\"brave\",pid=301,fd=68))\n\t cubic bytes_sent:500 bytes_acked:400 bytes_received:7000 segs_out:9\n0  0  10.0.0.2:5001  5.6.7.8:443 users:((\"code\",pid=200,fd=3))\n\t cubic bytes_received:10\n"; assert kt.parse_ss(s) == {("10.0.0.2:5000", "1.2.3.4:443"): (301, 500, 7000), ("10.0.0.2:5001", "5.6.7.8:443"): (200, 0, 10)}, kt.parse_ss(s)'
check "connections inside the laptop (127.0.0.1, ::1) are not network traffic" kt_py \
    's = "0 0 127.0.0.1:5000 127.0.0.1:6000 users:((\"claude\",pid=9,fd=1))\n\t bytes_sent:500 bytes_received:70\n0 0 [::1]:80 [::1]:5555 users:((\"x\",pid=8,fd=1))\n\t bytes_sent:5\n"; assert kt.parse_ss(s) == {}, kt.parse_ss(s)'
check "network rates in readable units (small traffic no longer shows as 0)" kt_py \
    'assert [kt.fmt_net(v) for v in (0, 0.4, 93, 942, 1536, 2.5e6)] == ["0 KB/s", "0 KB/s", "93 B/s", "942 B/s", "1.5 KB/s", "2.4 MB/s"], [kt.fmt_net(v) for v in (0, 0.4, 93, 942, 1536, 2.5e6)]'
check "traffic not counted per app (QUIC/UDP) = card total minus the apps, never negative" kt_py \
    'assert kt.uncounted(5000.0, {1: 1200.0, 2: 800.0}) == 3000.0 and kt.uncounted(100.0, {1: 400.0}) == 0.0'
check "card total: every interface but loopback, received + sent" kt_py \
    'import os; os.makedirs(os.path.join(kt.PROC, "net"), exist_ok=True); open(os.path.join(kt.PROC, "net/dev"), "w").write("h1\nh2\n    lo: 900 0 0 0 0 0 0 0 900 0 0 0 0 0 0 0\n wlan0: 1000 0 0 0 0 0 0 0 300 0 0 0 0 0 0 0\n  eth0: 50 0 0 0 0 0 0 0 7 0 0 0 0 0 0 0\n"); assert kt.net_total() == 1357, kt.net_total()'
check "sizes read well" kt_py \
    'assert (kt.fmt_bytes(500), kt.fmt_bytes(1536 * 1024), kt.fmt_bytes(3 * 1024 ** 3)) == ("500 B", "1.5 MB", "3.0 GB")'
check "startup apps: XFCE ones only, essentials marked" kt_py \
    'e = {x["file"]: x for x in kt.startup_entries()}; assert set(e) == {"blueman.desktop", "xfsettingsd.desktop"} and e["xfsettingsd.desktop"]["essential"] and not e["blueman.desktop"]["essential"]'
kt_py 'kt.set_startup("blueman.desktop", False)' >/dev/null
check "switching one off writes Hidden=true to your own autostart" bash -c "grep -qx 'Hidden=true' '$FU/blueman.desktop' && grep -qx 'Name=Blueman Applet' '$FU/blueman.desktop'"
check "and the list shows it off" kt_py \
    'assert not {x["file"]: x for x in kt.startup_entries()}["blueman.desktop"]["enabled"]'
kt_py 'kt.set_startup("blueman.desktop", True)' >/dev/null
check "on again: Hidden=false, written once" bash -c "[ \"\$(grep -c '^Hidden=' '$FU/blueman.desktop')\" = 1 ] && grep -qx 'Hidden=false' '$FU/blueman.desktop'"
# Debian's plain picom autostart entry is switched off by KiteOS's copy
# (start-compositor runs picom): not a startup app, not started twice.
printf '[Desktop Entry]\nType=Application\nName=picom\nExec=picom\n' > "$FS/picom.desktop"
check "KiteOS's switched-off entries are not listed (Debian's plain picom)" bash -c \
    "KITE_AUTOSTART_KITE='$REPO/packages/kite-desktop/usr/share/kite/xdg-config/autostart' KITE_PROC=$FP KITE_SYS=$T/tasks/sys KITE_APP_DIRS=$FA KITE_AUTOSTART_SYSTEM=$FS KITE_AUTOSTART_USER=$FU python3 -c 'import importlib.machinery, importlib.util, sys; l = importlib.machinery.SourceFileLoader(\"kt\", \"$KT\"); s = importlib.util.spec_from_loader(\"kt\", l); kt = importlib.util.module_from_spec(s); l.exec_module(kt); sys.exit(0 if \"picom.desktop\" not in {x[\"file\"] for x in kt.startup_entries()} else 1)'"
rm -f "$FS/picom.desktop"
check "the session finds KiteOS's autostart copies first" bash -c \
    "grep -q '^XDG_CONFIG_DIRS=\"/usr/share/kite/xdg-config:' '$REPO/packages/kite-desktop/etc/X11/Xsession.d/45kite-user-init' && grep -qx 'Hidden=true' '$REPO/packages/kite-desktop/usr/share/kite/xdg-config/autostart/picom.desktop'"
check "Task Manager opens compact (720 x 500)" grep -q 'self.set_default_size(720, 500)' "$KT"
check "Performance: every drive, system disk first, USB stick and SD card named" kt_py \
    'd = kt.disks(); assert [(x["dev"], x["kind"], x["name"]) for x in d] == [("mmcblk0", "system", "Disk (system)"), ("mmcblk1", "sd", "SD card"), ("sda", "usb", "USB drive")], d'
check "Performance: a drive's mount points (spaces decoded) and model" kt_py \
    'd = {x["dev"]: x for x in kt.disks()}; assert d["mmcblk0"]["mounts"] == ["/"] and d["sda"]["mounts"] == ["/media/kite/USB STICK"] and d["sda"]["model"] == "Kingston DataTraveler 3.0" and d["mmcblk1"]["mounts"] == [], d'
check "processes: one list, no Apps / Background / System sections" bash -c "! grep -q 'SECTIONS\|section:' '$KT'"
check "Ctrl+Shift+Esc opens it" grep -q '"<Primary><Shift>Escape": "kite-tasks"' "$REPO/packages/kite-desktop/usr/bin/kite-layout"
check "administrator mode through pkexec, with a window" bash -c "grep -q 'exec.allow_gui\">true' '$REPO/packages/kite-desktop/usr/share/polkit-1/actions/org.kiteos.tasks.policy' && grep -q '/usr/bin/kite-tasks' '$REPO/packages/kite-desktop/usr/share/polkit-1/actions/org.kiteos.tasks.policy'"
check "xfce4-taskmanager replaced" bash -c "! grep -q xfce4-taskmanager '$REPO/packages/kite-desktop/DEBIAN/control' '$REPO/live/config/package-lists/kite-desktop.list.chroot'"

echo "== kite-update (KiteOS packages from GitHub releases)"
KU=$REPO/packages/kite-system/usr/bin/kite-update
ku_py() { python3 - "$KU" <<PYEOF
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("ku", sys.argv[1])
spec = importlib.util.spec_from_loader("ku", loader); ku = importlib.util.module_from_spec(spec); loader.exec_module(ku)
from itertools import zip_longest
def vkey(v): return [int(x) for x in v.split(".")]
newer = lambda a, b: vkey(a) > vkey(b)          # dpkg isn't available everywhere the tests run
ku.installed_version = {"kite-desktop": "1.4.13"}.get   # a 1.x computer unless a check says otherwise
installed = {"kite-system": "1.0.0", "kite-desktop": "1.1.5", "kite-storage": "1.0.0"}.get
release = {"tag_name": "v1.3", "assets": [
    {"name": "kiteos-1.3-amd64.iso"}, {"name": "kite-packages.sha256"},
    {"name": "kite-system_1.1.0_all.deb"}, {"name": "kite-desktop_1.1.5_all.deb"},
    {"name": "kite-storage_0.9.0_all.deb"}, {"name": "kite-chromebook_1.0.0_all.deb"}]}
$1
PYEOF
}
check "offers only installed packages with a newer version" ku_py \
    'assert [(p, h, v) for p, h, v, _ in ku.plan(release, installed, newer)] == [("kite-system", "1.0.0", "1.1.0")]'
check "nothing to do when up to date" ku_py \
    'assert ku.plan(release, {"kite-system": "1.1.0"}.get, newer) == []'
check "offers kite-docklike in place of Debian's plugin, nothing from Debian itself" ku_py \
    'release["assets"] += [{"name": "kite-docklike_0.4.3-1+kite1_amd64.deb"}, {"name": "xfwm4_4.20.0-1_amd64.deb"}]
p = ku.plan(release, {"xfce4-docklike-plugin": "0.4.3-1+b1", "xfwm4": "4.18.0-1"}.get, lambda a, b: a != b)
assert [(x[0], x[1]) for x in p] == [("kite-docklike", "xfce4-docklike-plugin 0.4.3-1+b1")], p'
check "kite-docklike not offered where neither docklike is installed" ku_py \
    'release["assets"] += [{"name": "kite-docklike_0.4.3-1+kite1_amd64.deb"}]
assert ku.plan(release, {}.get, newer) == []'
ku_lines='
import json, contextlib, io
rels = [{"tag_name": "v1.6.0", "draft": False, "prerelease": False},
        {"tag_name": "v2.0.0", "draft": False, "prerelease": False},
        {"tag_name": "v2.1.0", "draft": False, "prerelease": True},
        {"tag_name": "v2.2.0", "draft": True, "prerelease": False},
        {"tag_name": "v1.6.9", "draft": False, "prerelease": False},
        {"tag_name": "v1.6.10", "draft": False, "prerelease": False},
        {"tag_name": "v1.7.0", "draft": False, "prerelease": True},
        {"tag_name": "v2.0.10", "draft": False, "prerelease": False},
        {"tag_name": "v2.0.9", "draft": False, "prerelease": False},
        {"tag_name": "v3.0.0", "draft": False, "prerelease": False},
        {"tag_name": "v3.1.0", "draft": False, "prerelease": True},
        {"tag_name": "v4.0.0", "draft": True, "prerelease": False},
        {"tag_name": "v1.9.0", "draft": False, "prerelease": False},
        {"tag_name": "v2.0.0-rc1", "draft": False, "prerelease": False},
        {"tag_name": "nightly", "draft": False, "prerelease": False}]
urls = []
def get(url):
    urls.append(url)
    return json.dumps(rels)
def check_run(installed):
    ku.installed_version = installed.get
    ku.fetch = lambda url, binary=False: get(url)
    ku.plan.__defaults__ = (installed.get, newer)
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err): rc = ku.main(["--check"])
    return rc, out.getvalue().strip(), err.getvalue().strip()
v1_assets = [{"name": "kite-desktop_1.4.13_all.deb"}, {"name": "kite-system_1.3.4_all.deb"}]
v2_assets = [{"name": "kite-desktop_2.0.0_all.deb"}, {"name": "kite-shell_2.0.0_all.deb"}, {"name": "kite-system_1.5.0_all.deb"}]
rels[:] = [dict(r, assets=v1_assets if r["tag_name"].startswith("v1.") else v2_assets) for r in rels]
'
check "release choice: one release list, never GitHub latest" ku_py "$ku_lines"'
ku.find_release(1, get); ku.find_release(2, get)
assert urls == ["https://api.github.com/repos/" + ku.repo() + "/releases?per_page=100"] * 2, urls'
check "release choice: 1.x is pinned to v1.* (FOLLOW_MAJOR = 1) and stays there when v2 and v3 exist" ku_py "$ku_lines"'
assert ku.FOLLOW_MAJOR == 1 and ku.find_release(1, get)["tag_name"] == "v1.9.0"'
check "release choice: newest v1 by number (v1.6.10 > v1.6.9; pre-release v1.7.0 skipped)" ku_py "$ku_lines"'
rels[:] = [r for r in rels if r["tag_name"] != "v1.9.0"]; assert ku.find_release(1, get)["tag_name"] == "v1.6.10"'
check "release choice: no newer v1 is up to date, though v2 and v3 are newer" ku_py "$ku_lines"'
rels[:] = [r for r in rels if r["tag_name"] != "v1.9.0"]
rc, out, err = check_run({"kite-desktop": "1.4.13", "kite-system": "1.3.4"})
assert rc == 0 and out == "KiteOS is up to date (latest release v1.6.10).", (rc, out, err)
rc, out, err = check_run({"kite-desktop": "1.4.13", "kite-system": "1.3.3"})
assert rc == 0 and out.startswith("Updates in KiteOS v1.6.10:") and "kite-system      1.3.3 -> 1.3.4" in out, out'
check "release choice: no v1 release is reported, never an update to another line" ku_py "$ku_lines"'
rels[:] = [r for r in rels if not r["tag_name"].startswith("v1.")]
assert ku.find_release(1, get) is None
rc, out, err = check_run({"kite-desktop": "1.4.13"})
assert rc == 1 and err == "No KiteOS 1.x release on GitHub yet.", (rc, err)'
check "release choice: the line is read from kite-shell / kite-desktop (higher wins), not kite-system" ku_py '
assert ku.line({"kite-desktop": "1.4.13", "kite-system": "1.5.0"}.get) == 1
assert ku.line({"kite-shell": "2.0.0", "kite-desktop": "2.0.0", "kite-system": "1.5.0"}.get) == 2
assert ku.line({"kite-shell": "2.0~rc1"}.get) == 2           # kite-desktop (empty on 2.x) removed
assert ku.line({"kite-desktop": "1:3.1"}.get) == 3            # an epoch is skipped
assert ku.line({"kite-system": "1.5.0"}.get) is None'
check "release choice: no desktop package installed is an error, not a guess" ku_py "$ku_lines"'
rc, out, err = check_run({"kite-system": "1.5.0"})
assert rc == 1 and err.startswith("Cannot tell which KiteOS line") and urls == [], (rc, err, urls)'
check "release choice: tags compare as numbers, malformed tags ignored" ku_py \
    'assert ku.tag_key("v1.6.10") > ku.tag_key("v1.6.9") and ku.tag_key("v2.0.0-rc1") is None and ku.tag_key("2.0.0") is None and ku.tag_key(None) is None'
check "reads the release checksum list" ku_py \
    'assert ku.checksums("a" * 64 + "  kite-system_1.1.0_all.deb" + chr(10) + "junk line") == {"kite-system_1.1.0_all.deb": "a" * 64}'
check "update source is the KiteOS repository" grep -qx 'REPO=iwankurnia/kite-os' "$REPO/packages/kite-system/etc/kite/update.conf"
check "rejects unknown options" bash -c "! python3 '$KU' --bogus 2>/dev/null"
ku_drop='
import contextlib, io, urllib.error
release["assets"] = [dict(a, browser_download_url="https://x/" + a["name"]) for a in release["assets"]]
ku.plan = lambda r: [("kite-system", "1.0.0", "1.1.0", r["assets"][2])]
ku.os.geteuid = lambda: 0
def run(fail_on):
    def fetch(url, binary=False):
        if url.startswith("https://api."): return __import__("json").dumps([release])
        if url.endswith(fail_on): raise urllib.error.URLError(ConnectionResetError("connection reset"))
        return "a" * 64 + "  kite-system_1.1.0_all.deb"
    ku.fetch = fetch; err = io.StringIO()
    with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
        rc = ku.main([])
    last = err.getvalue().splitlines()[-1]
    assert rc == 1 and last.startswith("Could not reach the KiteOS releases on GitHub: "), (rc, last)
'
check "offers kite-power-manager-plugins in place of Debian's battery plugin" ku_py \
    'release["assets"] += [{"name": "kite-power-manager-plugins_4.20.0-1+kite2_amd64.deb"}]
p = ku.plan(release, {"xfce4-power-manager-plugins": "4.20.0-1"}.get, lambda a, b: a != b)
assert [(x[0], x[1]) for x in p] == [("kite-power-manager-plugins", "xfce4-power-manager-plugins 4.20.0-1")], p'
check "battery pop-up: three-stop power mode slider (Battery saver / Balanced / Best performance) through kite-power" bash -c \
    "grep -q 'kite_power_mode_add' '$REPO/patches/xfce4-power-manager/01-kite-power-mode.patch' && grep -q 'G_SPAWN_DO_NOT_REAP_CHILD' '$REPO/patches/xfce4-power-manager/01-kite-power-mode.patch' && grep -q '{ \"saver\", \"balanced\", \"full\" }' '$REPO/patches/xfce4-power-manager/01-kite-power-mode.patch' && grep -q 'kite_power_stop_at_pointer' '$REPO/patches/xfce4-power-manager/01-kite-power-mode.patch' && grep -q '_(\"Bal\")' '$REPO/patches/xfce4-power-manager/01-kite-power-mode.patch' && grep -q 'xfce4-power-manager|4.20.0-1|2|kite-power-manager-plugins|xfce4-power-manager-plugins' '$REPO/scripts/build-patched.sh' && grep -qx 'kite-power-manager-plugins' '$REPO/live/config/package-lists/kite-desktop.list.chroot'"
check "offers kite-screensaver in place of Debian's xfce4-screensaver" ku_py \
    'release["assets"] += [{"name": "kite-screensaver_4.18.4-1+kite1_amd64.deb"}]
p = ku.plan(release, {"xfce4-screensaver": "4.18.4-1"}.get, lambda a, b: a != b)
assert [(x[0], x[1]) for x in p] == [("kite-screensaver", "xfce4-screensaver 4.18.4-1")], p'
check "after updating kite-system, kite-update runs its new self once (never loops)" ku_py '
import contextlib, io
release["assets"] = [dict(a, browser_download_url="https://x/" + a["name"]) for a in release["assets"]]
ku.plan = lambda r: [("kite-system", "1.0.0", "1.1.0", r["assets"][2])]
ku.os.geteuid = lambda: 0
ku.fetch = lambda url, binary=False: __import__("json").dumps([release]) if url.startswith("https://api.") else ("a" * 64 + "  kite-system_1.1.0_all.deb" if url.endswith(".sha256") else b"deb")
ku.hashlib.sha256 = lambda d: type("H", (), {"hexdigest": lambda self: "a" * 64})()
ku.subprocess.run = lambda *a, **k: type("R", (), {"returncode": 0})()
calls = []
ku.os.execv = lambda prog, argv: calls.append(argv)
with contextlib.redirect_stdout(io.StringIO()):
    ku.main([]); ku.main(["--again"])
assert len(calls) == 1 and calls[0][-1] == "--again", calls'
check "kite-update accepts --again (its own re-run), still rejects other options" bash -c "! python3 '$KU' --bogus 2>/dev/null"
check "the ISO installs kite-screensaver (kite-desktop accepts either: it Provides xfce4-screensaver)" bash -c "grep -qx kite-screensaver '$REPO/live/config/package-lists/kite-desktop.list.chroot' && grep -q 'xfce4-screensaver|4.18.4-1|1|kite-screensaver' '$REPO/scripts/build-patched.sh'"
check "a release still building (no packages yet) says so, not up to date" ku_py '
import contextlib, io
release["assets"] = []
ku.fetch = lambda url, binary=False: __import__("json").dumps([release])
out = io.StringIO()
with contextlib.redirect_stdout(out):
    rc = ku.main(["--check"])
assert rc == 0 and "still being built" in out.getvalue() and "up to date" not in out.getvalue(), (rc, out.getvalue())'
check "dropped connection on the checksum list: one plain line, exit 1" ku_py "$ku_drop"'run(".sha256")'
check "dropped connection on a package: one plain line, exit 1" ku_py "$ku_drop"'run(".deb")'

echo "== kite-resource-report options"
RR=$REPO/packages/kite-system/usr/bin/kite-resource-report
for a in "--seconds 0" "--seconds abc" "--seconds=-3" "--seconds" "--bogus"; do
    check "rejects '$a' with usage and status 2" bash -c "bash '$RR' $a >/dev/null 2>'$T/rr.err'; [ \$? = 2 ] && grep -q 'kite-resource-report \\[--seconds N\\]' '$T/rr.err'"
done
check "--help prints only the comment block" bash -c "bash '$RR' --help | grep -q 'sudo kite-resource-report' && ! bash '$RR' --help | grep -q 'set -'"
check "no rofi or light-locker left (KiteOS 1.3 has neither)" bash -c "! grep -qE 'rofi|light-locker' '$RR'"

echo "== maintainer scripts (kite-system, kite-chromebook)"
mkdir -p "$T/mnt/bin" "$T/mnt/etc/default/grub.d" "$T/mnt/var/lib/kite/chromebook"
for c in systemctl update-grub update-alternatives; do
    printf '#!/bin/sh\necho "%s $*" >> "%s/mnt/calls"\n' "$c" "$T" > "$T/mnt/bin/$c"; chmod 755 "$T/mnt/bin/$c"
done
mnt() { env PATH="$T/mnt/bin:$PATH" sh "$@"; }
SP=$REPO/packages/kite-system/DEBIAN
mnt "$SP/prerm" upgrade
check "kite-system prerm: upgrade leaves the units enabled" test ! -e "$T/mnt/calls"
mnt "$SP/prerm" remove
check "kite-system prerm: remove disables zswap and first-boot hibernation" bash -c "grep -qx 'systemctl disable kite-zswap.service' '$T/mnt/calls' && grep -qx 'systemctl disable kite-hibernate-firstboot.service' '$T/mnt/calls'"
sed -e "s#/etc/#$T/mnt/etc/#g" -e "s#/usr/share/plymouth/#$T/mnt/plymouth/#g" "$SP/postrm" > "$T/mnt/system-postrm"
: > "$T/mnt/calls"; mnt "$T/mnt/system-postrm" purge
check "kite-system purge without a resume drop-in skips update-grub" bash -c "! grep -q update-grub '$T/mnt/calls'"
touch "$T/mnt/etc/default/grub.d/kite-resume.cfg"; mnt "$T/mnt/system-postrm" purge
check "kite-system purge drops the resume drop-in and runs update-grub" bash -c "[ ! -e '$T/mnt/etc/default/grub.d/kite-resume.cfg' ] && grep -qx 'update-grub ' '$T/mnt/calls'"
CP=$REPO/packages/kite-chromebook/DEBIAN
check "kite-chromebook prerm no longer waits for a purge dpkg never sends" bash -c "! grep -v '^#' '$CP/prerm' | grep -q purge"
sed -e "s#/etc/#$T/mnt/etc/#g" -e "s#/var/lib/kite/#$T/mnt/var/lib/kite/#g" "$CP/postrm" > "$T/mnt/cb-postrm"
touch "$T/mnt/var/lib/kite/chromebook/ucm-files.list"; mnt "$T/mnt/cb-postrm" purge
check "kite-chromebook purge keeps UCM backups still to restore" test -e "$T/mnt/var/lib/kite/chromebook/ucm-files.list"
rm "$T/mnt/var/lib/kite/chromebook/ucm-files.list"; mnt "$T/mnt/cb-postrm" purge
check "kite-chromebook purge removes its state folder" test ! -e "$T/mnt/var/lib/kite/chromebook"

echo "== kite-app-centre (App Centre helpers; no GTK or display needed)"
AC=$REPO/packages/kite-storage/usr/bin/kite-app-centre
ac_py() { KITE_NO_GTK=1 python3 - "$AC" <<PYEOF
import importlib.machinery, importlib.util, json, sys
loader = importlib.machinery.SourceFileLoader("ac", sys.argv[1])
spec = importlib.util.spec_from_loader("ac", loader); ac = importlib.util.module_from_spec(spec); loader.exec_module(ac)
G = 1024 ** 3
status = """External disk:
  UUID 1234-abcd  mount /mnt/kite-external  (connected)
   Size  Used Avail
    58G  3.4G   52G
Internal disk:
   Size  Used Avail
    29G   20G  7.8G
On the external disk:
  app   gimp                         -          /usr/lib/gimp  [ok]
  data  gimp                         iwan       /home/iwan/.config/GIMP  [ok]
  data  brave-browser                other      /home/other/.config/BraveSoftware  [ok]
  data  folder                       iwan       /home/iwan/My Videos  [disk missing]
  data  folder                       -          /srv/media  [ok]
"""
$1
PYEOF
}
check "loads without GTK" ac_py 'assert ac.Gtk is None and ac.WM_CLASS == "kite-apps"'
# A .deb file double-clicked in Files or a download
check ".deb: dpkg-deb fields read, long description left out" ac_py \
    'f = ac.parse_deb_fields("Package: foo\nVersion: 1.2-1\nArchitecture: amd64\nInstalled-Size: 2048\nDescription: Foo tool\n Long text.\n .\n More.\n"); assert f == {"Package": "foo", "Version": "1.2-1", "Architecture": "amd64", "Installed-Size": "2048", "Description": "Foo tool"}, f'
check ".deb: install / upgrade / reinstall / downgrade" ac_py \
    'n = lambda a, b: a > b; assert [ac.deb_action(i, "2", n) for i in (None, "1", "2", "3")] == ["install", "upgrade", "reinstall", "downgrade"]'
check ".deb: architecture must match (or all)" ac_py \
    'assert ac.deb_arch_ok("amd64", "amd64") and ac.deb_arch_ok("all", "amd64") and not ac.deb_arch_ok("arm64", "amd64")'
check ".deb: apt's simulation gives extra packages, removals and errors" ac_py \
    's = "Inst libbar (1.0 Debian:13 [amd64])\nInst foo (1.2-1 local-deb [amd64])\nRemv oldfoo [0.9]\nConf foo (1.2-1)\n"; assert ac.parse_simulated_install(s, "foo") == (["libbar"], ["oldfoo"], []); e = " foo : Depends: libqux (>= 3) but it is not installable\nE: Unable to correct problems, you have held broken packages.\n"; assert len(ac.parse_simulated_install(e, "foo")[2]) == 2'
check ".deb: the question names the change, the extras and the trust warning" ac_py \
    'q, v = ac.deb_question({"Package": "foo", "Version": "2", "Description": "Foo & co", "Installed-Size": "2048"}, "upgrade", "1", ["libbar"], []); assert v == "Upgrade" and "from 1 to 2" in q and "Foo &amp; co" in q and "2.0 MB" in q and "libbar" in q and "trust" in q, q'
check ".deb: reinstall and downgrade pass apt the right option" ac_py \
    'assert ac.install_steps("/home/u/foo.deb", "u", False, False, ["--reinstall"])[0][-4:] == ["--reinstall", "--user", "u", "/home/u/foo.deb"]'
check ".deb: double-click opens App Centre's installer, and it is the default" bash -c \
    "grep -qx 'Exec=kite-app-centre --install-file %f' '$REPO/packages/kite-storage/usr/share/applications/kite-install-package.desktop' && grep -q 'application/vnd.debian.binary-package' '$REPO/packages/kite-storage/usr/share/applications/kite-install-package.desktop' && grep -qx 'application/vnd.debian.binary-package=kite-install-package.desktop' '$REPO/packages/kite-desktop/etc/xdg/mimeapps.list'"
check ".deb handler claims no window class (the taskbar pin must find App Centre's launcher)" bash -c \
    "! grep -q '^StartupWMClass=' '$REPO/packages/kite-storage/usr/share/applications/kite-install-package.desktop'"
check "no two KiteOS launchers share a window class (docklike matches pins by it first)" bash -c \
    "! grep -h '^StartupWMClass=' '$REPO'/packages/*/usr/share/applications/*.desktop | sort | uniq -d | grep -q ."
check "status: external disk connected" ac_py \
    'e = ac.parse_status(status)["external"]; assert e == {"configured": True, "connected": True, "uuid": "1234-abcd", "mount": "/mnt/kite-external"}, e'
check "status: moved entries, path with a space and state kept" ac_py \
    'm = ac.parse_status(status)["moved"]; assert len(m) == 5; assert m[3] == {"kind": "data", "pkg": "folder", "user": "iwan", "path": "/home/iwan/My Videos", "state": "disk missing"}, m[3]; assert m[0]["user"] == ""'
check "status: not set up, nothing moved" ac_py \
    'r = ac.parse_status("External disk:\n  not set up (run: sudo kite-storage setup /dev/sdXN)\nInternal disk:\n   Size\nOn the external disk:\n  nothing yet\n"); assert r == {"external": {"configured": False, "connected": False, "uuid": "", "mount": ""}, "moved": []}, r'
check "badges: apps on the external disk (other people's data ignored)" ac_py \
    'm = ac.moved_apps(ac.parse_status(status)["moved"], "iwan"); assert m == {"gimp": {"app", "data"}}, m'
check "moved folders: own and system-wide ones" ac_py \
    'f = [e["path"] for e in ac.moved_folders(ac.parse_status(status)["moved"], "iwan")]; assert f == ["/home/iwan/My Videos", "/srv/media"], f'
check "storage.conf parsed like the shell does" ac_py \
    'c = ac.parse_shell_conf("# Written by kite-storage setup\nEXT_UUID=abc\nEXT_MOUNT=\"/mnt/x y\"\nexport EXT_FSTYPE=ext4\nbad line\n"); assert c == {"EXT_UUID": "abc", "EXT_MOUNT": "/mnt/x y", "EXT_FSTYPE": "ext4"}, c'
check "external disk state: none / missing / ready" ac_py \
    'assert ac.external_state({}) == "none"; assert ac.external_state({"EXT_UUID": "a"}, lambda p: False) == "missing"; assert ac.external_state({"EXT_UUID": "a"}, lambda p: p == "/mnt/kite-external/kite/.kite-storage") == "ready"'
check "df -B1 output parsed" ac_py \
    'd = ac.parse_df("1B-blocks Used Avail Mounted on\n31138512896 21582062387 8000000000 /\n62277025792 3650722201 55000000000 /mnt/kite-external\n"); assert d["/"] == (31138512896, 21582062387, 8000000000) and "/mnt/kite-external" in d, d'
check "sidebar: each disk's figure under its own bar" ac_py \
    'c = ac.sidebar_lines((29 * G, int(20.1 * G) + 1, 8 * G), "ready", (58 * G, int(3.4 * G) + 1, 52 * G)); assert c == ("20.1 of 29 GB", "3.4 of 58 GB"), c'
check "sidebar: external not set up / not connected (never the internal figure)" ac_py \
    'assert ac.sidebar_lines((29 * G, 20 * G, 9 * G), "none", None) == ("20.0 of 29 GB", "Not set up"); assert ac.sidebar_lines(None, "missing", None) == ("Unknown", "Not connected")'
check "usage bar uses used / (used + free), like df" ac_py \
    'assert ac.used_fraction((100, 30, 30)) == 0.5 and ac.used_fraction((0, 0, 0)) == 0.0'
check "apt-cache search: exact, then prefix, then the rest; installed marked" ac_py \
    'r = ac.parse_apt_search("libgimp2.0 - libraries for GIMP\ngimp-data - data files for GIMP\ngimp - GNU Image Manipulation Program\nbroken line\n", "GIMP", {"gimp-data"}); assert [(x["name"], x["installed"]) for x in r] == [("gimp", False), ("gimp-data", True), ("libgimp2.0", False)], r; assert r[0]["summary"] == "GNU Image Manipulation Program"'
check "apt-cache search: at most 300 results" ac_py \
    'assert len(ac.parse_apt_search("".join("p%d - x\n" % i for i in range(400)), "p")) == 300'
check "Discover: help, translations, data and libraries hidden, apps kept" ac_py \
    'rows = [{"name": n} for n in ("gimp", "gimp-data", "gimp-data-extras", "gimp-help-ca", "gimp-help-common", "libgimp2.0", "libreoffice-writer", "libreoffice-l10n-id", "python3-gimp", "gimp-plugin-registry")]; a, t = ac.split_results(rows, "gimp"); assert [r["name"] for r in a] == ["gimp", "libreoffice-writer", "gimp-plugin-registry"], a; assert len(t) == 7, t'
check "Discover: an exact or only-technical search still shows them" ac_py \
    'a, t = ac.split_results([{"name": "libgimp2.0"}], "libgimp2.0"); assert [r["name"] for r in a] == ["libgimp2.0"] and t == []; a, t = ac.split_results([{"name": "libfoo1"}, {"name": "libfoo-dev"}], "foo"); assert len(a) == 2 and t == []'
check "Updates: friendly error, not the raw SSL text" ac_py \
    'm = ac.friendly_update_error("Could not reach the KiteOS releases on GitHub: <urlopen error [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed>"); assert "secure connection" in m and "SSL" not in m, m; assert "online" in ac.friendly_update_error("Could not reach the KiteOS releases on GitHub: timed out"); assert ac.friendly_update_error("") == "Could not check for KiteOS updates."'
check "dpkg-query -W: installed packages (held too, removed ones not)" ac_py \
    'assert ac.parse_installed("ii \tgimp\nrc \told\nhi \theld\nun \tnever\n") == {"gimp", "held"}'
check "apt list --upgradable parsed" ac_py \
    'r = ac.parse_upgradable("Listing...\nfirefox-esr/stable-security 128.5.0esr-1~deb13u1 amd64 [upgradable from: 128.4.0esr-1~deb13u1]\nbrave-browser/stable 1.73.97 amd64 [upgradable from: 1.73.91]\n"); assert [(x["name"], x["version"], x["old"]) for x in r] == [("firefox-esr", "128.5.0esr-1~deb13u1", "128.4.0esr-1~deb13u1"), ("brave-browser", "1.73.97", "1.73.91")], r; assert r[0]["suite"] == "stable-security"'
check "kite-update --check: up to date" ac_py \
    'assert ac.parse_kite_update_check("KiteOS is up to date (latest release v1.2.4).\n", 0) == {"state": "current", "tag": "v1.2.4", "packages": [], "message": ""}'
check "kite-update --check: updates listed" ac_py \
    'r = ac.parse_kite_update_check("Updates in KiteOS v1.3:\n  kite-desktop     1.1.5 -> 1.2.0\n  kite-storage     1.0.0 -> 1.1.0\n", 0); assert r["state"] == "updates" and r["tag"] == "v1.3" and r["packages"] == [("kite-desktop", "1.1.5", "1.2.0"), ("kite-storage", "1.0.0", "1.1.0")], r'
check "kite-update --check: offline is an error with the reason" ac_py \
    'r = ac.parse_kite_update_check("Could not reach the KiteOS releases on GitHub: timed out\n", 1); assert r["state"] == "error" and "timed out" in r["message"], r'
check "launchers: hidden and settings dialogs are not apps" ac_py \
    'assert ac.launcher_visible("[Desktop Entry]\nName=GIMP\nCategories=Graphics;\n"); assert not ac.launcher_visible("[Desktop Entry]\nNoDisplay=true\n"); assert not ac.launcher_visible("[Desktop Entry]\nCategories=GTK;Settings;\n")'
check "desktop entry: main group only" ac_py \
    'e = ac.parse_desktop_entry("[Desktop Entry]\nName=Files\nComment=Browse\nIcon=org.xfce.thunar\n[Desktop Action New]\nName=New window\n"); assert e == {"Name": "Files", "Comment": "Browse", "Icon": "org.xfce.thunar"}, e'
check "dpkg-query -S: shared files, arch suffix, diversions" ac_py \
    'r = ac.parse_dpkg_search("gimp: /usr/share/applications/gimp.desktop\nlibreoffice-writer, libreoffice-core: /x.desktop\nthunar:amd64: /usr/share/applications/thunar.desktop\ndiversion by kite-desktop from: /y.desktop\n"); assert r == [("gimp", "/usr/share/applications/gimp.desktop"), ("libreoffice-writer", "/x.desktop"), ("thunar", "/usr/share/applications/thunar.desktop")], r'
check "installed apps: desktop parts hidden, launcher named after the package wins" ac_py '
A = "/usr/share/applications/"
owners = [("thunar", A + "thunar-bulk-rename.desktop"), ("thunar", A + "thunar.desktop"), ("kite-desktop", A + "kite-x.desktop"),
          ("xfce4-terminal", A + "xfce4-terminal.desktop"), ("vlc", A + "vlc.desktop"), ("ghost", A + "ghost.desktop")]
entries = {A + "thunar-bulk-rename.desktop": {"Name": "Bulk Rename"}, A + "thunar.desktop": {"Name": "Files", "Comment": "Browse"},
           A + "kite-x.desktop": {"Name": "X"}, A + "xfce4-terminal.desktop": {"Name": "Terminal"}, A + "vlc.desktop": {"Name": "VLC media player", "GenericName": "Media player", "Icon": "vlc"}}
r = ac.pick_installed_apps(owners, entries)
assert [(a["pkg"], a["name"], a["summary"]) for a in r] == [("thunar", "Files", "Browse"), ("vlc", "VLC media player", "Media player")], r'
check "apt-get -s remove: packages that would go" ac_py \
    'assert ac.parse_simulated_removal("NOTE: This is only a simulation!\nRemv gimp [2.10.38-1]\nRemv gimp-data [2.10.38-1]\n") == ["gimp", "gimp-data"]'
check "set-up partitions: unpluggable disks only, never the system disk or live stick" ac_py '
j = json.dumps({"blockdevices": [
    {"name": "/dev/mmcblk0", "size": "29G", "fstype": None, "label": None, "type": "disk", "pkname": None, "tran": None, "rm": False, "hotplug": False},
    {"name": "/dev/mmcblk0p2", "size": "28G", "fstype": "ext4", "label": None, "type": "part", "pkname": "/dev/mmcblk0"},
    {"name": "/dev/mmcblk1", "size": "64G", "fstype": None, "label": None, "type": "disk", "pkname": None, "tran": None, "rm": False, "hotplug": False},
    {"name": "/dev/mmcblk1p1", "size": "64G", "fstype": "ext4", "label": "SD", "type": "part", "pkname": "/dev/mmcblk1"},
    {"name": "/dev/nvme0n1", "size": "32G", "fstype": None, "label": None, "type": "disk", "pkname": None, "tran": "nvme", "rm": False, "hotplug": False},
    {"name": "/dev/nvme0n1p1", "size": "32G", "fstype": "ext4", "label": None, "type": "part", "pkname": "/dev/nvme0n1"},
    {"name": "/dev/sda", "size": "58G", "fstype": None, "label": None, "type": "disk", "pkname": None, "tran": "usb", "rm": "1", "hotplug": "1"},
    {"name": "/dev/sda1", "size": "58G", "fstype": None, "label": None, "type": "part", "pkname": "/dev/sda"},
    {"name": "/dev/sdb", "size": "16G", "fstype": None, "label": None, "type": "disk", "pkname": None, "tran": "usb", "rm": True, "hotplug": True},
    {"name": "/dev/sdb1", "size": "16G", "fstype": "vfat", "label": "STICK", "type": "part", "pkname": "/dev/sdb"},
    {"name": "/dev/sdc", "size": "31G", "fstype": None, "label": None, "type": "disk", "pkname": None, "tran": "usb", "rm": True, "hotplug": True},
    {"name": "/dev/sdc2", "size": "3M", "fstype": "vfat", "label": "KiteOS", "type": "part", "pkname": "/dev/sdc"},
    {"name": "/dev/sdd", "size": "4G", "fstype": None, "label": None, "type": "disk", "pkname": None, "tran": "usb", "rm": True, "hotplug": True},
    {"name": "/dev/loop0p1", "size": "1G", "fstype": "ext4", "label": None, "type": "part", "pkname": "/dev/loop0"}]})
r = ac.external_partitions(j, "mmcblk0", "/dev/sdc", {"mmcblk1"})
assert [x["name"] for x in r] == ["/dev/mmcblk1p1", "/dev/sda1", "/dev/sdb1", "/dev/sdd"], r
assert r[3] == {"name": "/dev/sdd", "size": "4G", "fstype": "none", "label": "blank disk"}, r
assert r[1] == {"name": "/dev/sda1", "size": "58G", "fstype": "none", "label": "-"}, r
assert [x["name"] for x in ac.external_partitions(j, "", "", ())] == ["/dev/sda1", "/dev/sdb1", "/dev/sdc2", "/dev/sdd"]
assert ac.external_partitions("not json", "") == []'
check "root steps match the kite-storage commands" ac_py '
KS = "/usr/sbin/kite-storage"
assert ac.install_steps("gimp", "iwan", True, False) == [[KS, "install", "--app-ext", "--user", "iwan", "gimp"]]
assert ac.install_steps("gimp", "iwan", False, False) == [[KS, "install", "--user", "iwan", "gimp"]]
assert ac.move_steps("gimp", "iwan", True, True) == [[KS, "move-app", "gimp"], [KS, "move-data", "gimp", "--user", "iwan"]]
assert ac.move_steps("gimp", "iwan", False, True) == [[KS, "move-data", "gimp", "--user", "iwan"]]
assert ac.restore_steps("gimp", "iwan") == [[KS, "restore-app", "gimp"], [KS, "restore-data", "gimp", "--user", "iwan"]]'
check "every root command App Centre uses exists in kite-storage" bash -c \
    "for c in ping install move-app move-data restore-app restore-data move-dir restore-dir setup update remove status; do grep -qE \"^        \$c\\) \" '$REPO/packages/kite-storage/usr/sbin/kite-storage' || { echo \"missing: \$c\"; exit 1; }; done"
check "rejects unknown options" bash -c "! KITE_NO_GTK=1 python3 '$AC' --bogus 2>/dev/null"
check "says what is missing without GTK" bash -c "KITE_NO_GTK=1 python3 '$AC' 2>&1 | grep -q 'needs GTK 3'"
check "kite-apps still opens App Centre" grep -qx 'exec /usr/bin/kite-app-centre "\$@"' "$REPO/packages/kite-storage/usr/bin/kite-apps"
D=$REPO/packages/kite-storage/usr/share/applications/kite-apps.desktop
check "launcher: App Centre, grouped as kite-apps" bash -c "grep -qx 'Name=App Centre' '$D' && grep -qx 'Exec=kite-app-centre' '$D' && grep -qx 'StartupWMClass=kite-apps' '$D'"
check "kite-storage depends on Python GTK 3" grep -qE '^Depends:.*python3-gi, gir1.2-gtk-3.0' "$REPO/packages/kite-storage/DEBIAN/control"

echo "== kite-start (Start menu with an app drawer)"
KS=$REPO/packages/kite-desktop/usr/lib/kite/desktop/kite-start
ks_py() { python3 - "$KS" "$T" <<PYEOF
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("ks", sys.argv[1])
spec = importlib.util.spec_from_loader("ks", loader); ks = importlib.util.module_from_spec(spec); loader.exec_module(ks)
def app(i, name, cats, exe=""):
    return {"id": i, "name": name, "categories": cats.split(";"), "exec": exe, "generic": "", "keywords": []}
apps = [app("brave.desktop", "Brave", "Network;WebBrowser"), app("code.desktop", "Visual Studio Code", "TextEditor;Development;IDE"),
        app("display.desktop", "Display", "XFCE;GTK;Settings"), app("battery.desktop", "Battery", "Settings;HardwareSettings"),
        app("thunar.desktop", "Files", "System;Core;GTK"), app("term.desktop", "Terminal", "GTK;System;TerminalEmulator"),
        app("mousepad.desktop", "Mousepad", "Utility;TextEditor;GTK"), app("pavu.desktop", "Volume Control", "AudioVideo;Audio;Mixer"),
        app("vlc.desktop", "VLC media player", "AudioVideo;Player"), app("ristretto.desktop", "Image Viewer", "GTK;Graphics;Viewer"),
        app("kite-apps.desktop", "App Centre", "System;Settings;PackageManager"), app("bt.desktop", "Bluetooth", "System", "kite-bluetooth"),
        app("picom.desktop", "picom", "Utility", "picom"), app("xfce4-session-logout.desktop", "Log Out", "System;X-XFCE", "xfce4-session-logout"),
        app("xfce4-run.desktop", "Run Program...", "Utility;X-XFCE", "xfce4-appfinder"), app("wa.desktop", "WhatsApp Web", "")]
$1
PYEOF
}
check "settings panels go in Settings, App Centre and Bluetooth placed right" ks_py \
    'c = {a["id"]: ks.classify(a) for a in apps}; assert (c["display.desktop"], c["battery.desktop"], c["bt.desktop"], c["kite-apps.desktop"]) == ("settings", "settings", "settings", "app"), c'
check "system tools go in System (Files, Terminal, Mousepad, Volume Control)" ks_py \
    'assert [ks.classify(a) for a in apps if a["id"] in ("thunar.desktop", "term.desktop", "mousepad.desktop", "pavu.desktop")] == ["system"] * 4'
check "your apps stay loose (Brave, VS Code, VLC, Image Viewer, web apps)" ks_py \
    'assert all(ks.classify(a) == "app" for a in apps if a["id"] in ("brave.desktop", "code.desktop", "vlc.desktop", "ristretto.desktop", "wa.desktop"))'
check "hidden: picom, Log Out (in the power menu), Run Program (search covers it)" ks_py \
    'assert [ks.classify(a) for a in apps if a["id"] in ("picom.desktop", "xfce4-session-logout.desktop", "xfce4-run.desktop")] == ["hidden"] * 3'
check "first run: Whisker favourites first in its order (only there, even system apps), your other apps, then the folders" ks_py \
    'cfg = ks.sync_config(None, apps, ["vlc.desktop", "thunar.desktop", "gone.desktop", "brave.desktop"]); assert cfg["order"] == ["vlc.desktop", "thunar.desktop", "brave.desktop", "kite-apps.desktop", "ristretto.desktop", "code.desktop", "wa.desktop", "folder:Settings", "folder:System"], cfg["order"]; assert "thunar.desktop" not in cfg["folders"]["System"], cfg["folders"]'
check "first run with no Whisker favourites: KiteOS's default favourites first" ks_py \
    'cfg = ks.sync_config(None, apps); assert cfg["order"][:3] == ["code.desktop", "thunar.desktop", "mousepad.desktop"], cfg["order"]'
check "Whisker favourites are read from the panel settings (xfconf array)" ks_py \
    'assert ks.parse_xfconf_array("Value is an array with 2 items:\n\nbrave-browser.desktop\nthunar.desktop\n") == ["brave-browser.desktop", "thunar.desktop"]'
check "an app installed later: a settings panel joins Settings, your app goes at the end" ks_py \
    'cfg = ks.sync_config(None, apps, []); cfg2 = ks.sync_config(cfg, apps + [app("kb.desktop", "Keyboard", "XFCE;Settings"), app("gimp.desktop", "GIMP", "Graphics")]); assert "kb.desktop" in cfg2["folders"]["Settings"] and cfg2["order"][-1] == "gimp.desktop", cfg2["order"]'
check "your order is never re-sorted" ks_py \
    'cfg = ks.sync_config(None, apps, []); cfg["order"] = ks.move_item(cfg["order"], "vlc.desktop", cfg["order"][0], False); assert ks.sync_config(cfg, apps)["order"][0] == "vlc.desktop"'
check "drag to the right edge of a tile: placed after it" ks_py \
    'assert ks.move_item(["a", "b", "c"], "a", "c", True) == ["b", "c", "a"] and ks.move_item(["a", "b", "c"], "c", "a", False) == ["c", "a", "b"]'
check "your own folder changes are kept (an app you took out is not put back)" ks_py \
    'cfg = ks.sync_config(None, apps, []); cfg = ks.remove_from_folder(cfg, "System", "term.desktop"); cfg2 = ks.sync_config(cfg, apps); assert "term.desktop" not in cfg2["folders"]["System"] and "term.desktop" in cfg2["order"]'
check "an app both loose and in a folder: taking it out of the folder adds no second copy" ks_py \
    'cfg = ks.sync_config(None, apps, ["thunar.desktop"]); cfg = ks.remove_from_folder(cfg, "System", "thunar.desktop"); assert cfg["order"].count("thunar.desktop") == 1, cfg["order"]'
check "drag out of a folder into All apps: placed where dropped, gone from the folder" ks_py \
    'cfg = ks.sync_config(None, apps, []); live = list(cfg["order"]); live.insert(1, "term.desktop"); cfg = ks.commit_drop(cfg, "term.desktop", "System", None, live); assert cfg["order"][1] == "term.desktop" and "term.desktop" not in cfg["folders"].get("System", []), cfg'
check "drag from All apps into an open folder: placed where dropped, gone from All apps" ks_py \
    'cfg = ks.sync_config(None, apps, []); live = list(cfg["folders"]["System"]); live.insert(0, "vlc.desktop"); cfg = ks.commit_drop(cfg, "vlc.desktop", None, "System", live); assert cfg["folders"]["System"][0] == "vlc.desktop" and "vlc.desktop" not in cfg["order"], cfg'
check "rearranging inside a folder or inside All apps keeps everything else" ks_py \
    'cfg = ks.sync_config(None, apps, []); live = ks.move_item(cfg["folders"]["System"], "term.desktop", cfg["folders"]["System"][0], False); c2 = ks.commit_drop(cfg, "term.desktop", "System", "System", live); assert c2["folders"]["System"][0] == "term.desktop" and c2["order"] == cfg["order"]'
check "folder icons are one size whatever the folder holds (2 or 25 apps)" bash -c "grep -q 'FOLDER_PREVIEW = 4' '$KS' && grep -q 'set_size_request(MINI, MINI)' '$KS'"
check "drag an app onto another: a folder with both, where the target was" ks_py \
    'cfg = ks.sync_config(None, apps, []); cfg = ks.make_folder(cfg, "vlc.desktop", "brave.desktop"); pos = ks.sync_config(None, apps, [])["order"].index("brave.desktop"); assert cfg["folders"]["Folder"] == ["brave.desktop", "vlc.desktop"] and cfg["order"][pos] == "folder:Folder" and "vlc.desktop" not in cfg["order"], cfg["order"]'
check "a folder left with one app dissolves; the app takes its place" ks_py \
    'cfg = ks.sync_config(None, apps, []); cfg = ks.make_folder(cfg, "vlc.desktop", "brave.desktop"); cfg = ks.remove_from_folder(cfg, "Folder", "vlc.desktop"); pos = ks.sync_config(None, apps, [])["order"].index("brave.desktop"); cfg = ks.sync_config(cfg, apps); assert "Folder" not in cfg["folders"] and cfg["order"][pos] == "brave.desktop", cfg["order"]'
check "search: name start, then word start, then anywhere; settings in their own section" ks_py \
    'best, sett = ks.search(ks.visible(apps), "vi", {"display.desktop", "battery.desktop", "bt.desktop"}); assert best == ["code.desktop", "ristretto.desktop"] and sett == [], (best, sett)
best, sett = ks.search(ks.visible(apps), "dis", {"display.desktop"}); assert best == [] and sett == ["display.desktop"], (best, sett)'
check "folders are saved and read back" ks_py \
    'import os; p = os.path.join(sys.argv[2], "kite-start.json"); ks.save_config({"order": ["folder:A"], "folders": {"A": ["x", "y"]}, "known": ["x", "y"]}, p); assert ks.load_config(p)["order"] == ["folder:A"]'
check "no method shadows Gtk.Application's own (run() did: it re-launched itself in a loop)" bash -c \
    "! grep -nE '^        def (run|quit|activate|hold|release|register|open)\(' '$KS'"
check "recently used: the app just opened goes first, no duplicates, at most 10 kept" ks_py \
    'cfg = {"recent": [str(i) for i in range(10)]}; cfg = ks.record_use(cfg, "5"); assert cfg["recent"][:3] == ["5", "0", "1"] and len(cfg["recent"]) == 10 and cfg["recent"].count("5") == 1'
check "recently used row: one row (5), only apps still installed, folder apps included" ks_py \
    'assert ks.recent_row({"recent": ["gone.desktop", "display.desktop", "vlc.desktop", "brave.desktop", "code.desktop", "wa.desktop", "thunar.desktop"]}, {a["id"] for a in apps}) == ["display.desktop", "vlc.desktop", "brave.desktop", "code.desktop", "wa.desktop"]'
check "no tooltips on the tiles (hover only lights them up)" bash -c "! grep -n tooltip_text=name '$KS'"
check "Whisker favourites saved at the switch are read on the first run" ks_py \
    'import os; p = os.path.join(sys.argv[2], "wf"); open(p, "w").write("b.desktop\na.desktop\n"); assert ks.saved_favourites(p) == ["b.desktop", "a.desktop"] and ks.saved_favourites(p + "x") is None'
check "kept in memory: started hidden at login, the command asks it over D-Bus (10 ms, not 0.5 s)" bash -c \
    "grep -qx 'Exec=kite-start --background' '$REPO/packages/kite-desktop/etc/xdg/autostart/kite-start.desktop' && grep -q 'org.gtk.Actions.Activate toggle' '$REPO/packages/kite-desktop/usr/bin/kite-start' && grep -q 'Gio.SimpleAction.new(\"toggle\"' '$KS' && sh -n '$REPO/packages/kite-desktop/usr/bin/kite-start'"
check "kite-start starts the menu when none is running" bash -c \
    "d=\$(mktemp -d); printf '#!/bin/sh\\nexit 1\\n' > \$d/gdbus; printf '#!/bin/sh\\necho started \"\$*\"\\n' > \$d/app; chmod +x \$d/gdbus \$d/app; out=\$(PATH=\$d:\$PATH KITE_START_APP=\$d/app sh '$REPO/packages/kite-desktop/usr/bin/kite-start'); rm -rf \$d; [ \"\$out\" = 'started ' ]"
check "a click on Start that took the focus away hides it, and does not show it straight back" grep -q 'time.monotonic() - self.hidden_by_focus >= REOPEN_S' "$KS"
check "new and removed apps show without a restart (Gio.AppInfoMonitor)" grep -q 'Gio.AppInfoMonitor.get()' "$KS"
check "no Whisker left: package, panel layout, Search key" bash -c "! grep -rq whisker '$REPO/packages/kite-desktop/usr/share/kite/layouts' '$REPO/packages/kite-desktop/usr/bin/kite-layout' '$REPO/live/config/package-lists' && ! grep -q whisker '$REPO/packages/kite-desktop/DEBIAN/control'"

check "every icon theme gets its cache (Papirus had none: GTK apps scanned 43,000 files)" bash -c \
    "grep -q 'for t in /usr/share/icons/\\*/' '$REPO/packages/kite-desktop/DEBIAN/postinst' && grep -q 'for t in /usr/share/icons/\\*/' '$REPO/live/config/hooks/normal/0500-kite-live-session.hook.chroot'"

echo "== kite-user-init: Whisker menu swapped for kite-start once"
UI=$REPO/packages/kite-desktop/usr/lib/kite/desktop/kite-user-init
UH=$(mktemp -d); mkdir -p "$UH/cfg/xfce4/xfconf/xfce-perchannel-xml" "$UH/cfg/xfce4/panel" "$UH/bin"
printf '#!/bin/sh\nexit 1\n' > "$UH/bin/pgrep"; chmod +x "$UH/bin/pgrep"
cat > "$UH/cfg/xfce4/xfconf/xfce-perchannel-xml/xfce4-panel.xml" <<'XML'
<?xml version="1.0" encoding="UTF-8"?>
<channel name="xfce4-panel" version="1.0">
  <property name="plugins" type="empty">
    <property name="plugin-5" type="string" value="whiskermenu">
      <property name="button-icon" type="string" value="kite-start-symbolic"/>
      <property name="favorites" type="array">
        <value type="string" value="thunar.desktop"/>
        <value type="string" value="brave-browser.desktop"/>
      </property>
    </property>
    <property name="plugin-2" type="string" value="launcher"/>
  </property>
</channel>
XML
printf '<channel name="xfce4-keyboard-shortcuts" version="1.0"><property name="commands" type="empty"><property name="custom" type="empty"><property name="&lt;Super&gt;space" type="string" value="xfce4-popup-whiskermenu"/></property></property></channel>\n' > "$UH/cfg/xfce4/xfconf/xfce-perchannel-xml/xfce4-keyboard-shortcuts.xml"
echo 'favorites=x.desktop' > "$UH/cfg/xfce4/panel/whiskermenu-5.rc"
ui_run() { PATH="$UH/bin:$PATH" XDG_CONFIG_HOME="$UH/cfg" KITE_LAYOUT_DATA="$REPO/packages/kite-desktop/usr/share/kite/layouts" python3 -I -c '
import importlib.machinery, importlib.util, sys
l = importlib.machinery.SourceFileLoader("kui", sys.argv[1]); sp = importlib.util.spec_from_loader("kui", l); m = importlib.util.module_from_spec(sp); l.exec_module(m)
m.setup_start_menu()' "$UI"; }
ui_run
UP=$UH/cfg/xfce4/xfconf/xfce-perchannel-xml
check "the Whisker plugin becomes a kite-start launcher, same plugin id" bash -c "xmllint --xpath \"//property[@name='plugin-5']/@value\" '$UP/xfce4-panel.xml' | grep -q launcher && grep -qx 'Exec=kite-start' '$UH/cfg/xfce4/panel/launcher-5/start.desktop' && test ! -e '$UH/cfg/xfce4/panel/whiskermenu-5.rc' && ! grep -q favorites '$UP/xfce4-panel.xml'"
check "Whisker favourites saved for kite-start, in Whisker's order" bash -c "test \"\$(cat '$UH/cfg/kite/whisker-favourites')\" = \"\$(printf 'thunar.desktop\nbrave-browser.desktop')\""
check "Search key opens kite-start" grep -q 'value="kite-start"' "$UP/xfce4-keyboard-shortcuts.xml"
check "other plugins untouched" bash -c "xmllint --xpath \"//property[@name='plugin-2']/@value\" '$UP/xfce4-panel.xml' | grep -q launcher"
sed -i 's/value="launcher"/value="whiskermenu"/' "$UP/xfce4-panel.xml"; ui_run
check "done once: a Whisker menu added back later stays" grep -q 'name="plugin-5" type="string" value="whiskermenu"' "$UP/xfce4-panel.xml"
printf 'indicatorColorFromTheme=false\n' > "$UH/cfg/xfce4/panel/docklike-20.rc"; mkdir -p "$UH/cfg/gtk-3.0"
printf '/* Clock calendar pop-up */ a { color: #0067c0; }\n.docklike-popup > box.menu {\n  background-color: #ececec;\n}\n' > "$UH/cfg/gtk-3.0/gtk.css"
PATH="$UH/bin:$PATH" XDG_CONFIG_HOME="$UH/cfg" python3 -I -c '
import importlib.machinery, importlib.util, sys
l = importlib.machinery.SourceFileLoader("kui", sys.argv[1]); sp = importlib.util.spec_from_loader("kui", l); m = importlib.util.module_from_spec(sp); l.exec_module(m)
m.setup_accent()' "$UI"
check "accent once at login: taskbar marks from the theme, calendar's blue = the accent, pop-up tinted" bash -c \
    "grep -qx 'indicatorColorFromTheme=true' '$UH/cfg/xfce4/panel/docklike-20.rc' && grep -q 'color: @theme_selected_bg_color' '$UH/cfg/gtk-3.0/gtk.css' && grep -q 'mix(#ececec, @theme_selected_bg_color, 0.05)' '$UH/cfg/gtk-3.0/gtk.css' && test -e '$UH/cfg/kite/accent-setup'"
rm -rf "$UH"

echo "== kite-accent (accent colour from the wallpaper)"
KA=$REPO/packages/kite-desktop/usr/lib/kite/desktop/kite-accent
AT=$(mktemp -d)
# A tiny Fluent-Light: CSS with every form of its blue, assets, xfwm4 images.
mkdir -p "$AT/base/gtk-3.0/assets" "$AT/base/gtk-4.0" "$AT/base/gtk-2.0" "$AT/base/xfwm4" "$AT/bin"
printf '[Desktop Entry]\nName=Fluent-Light\n[X-GNOME-Metatheme]\nGtkTheme=Fluent-Light\n' > "$AT/base/index.theme"
printf 'a { color: #1A73E8; } b { color: #3181ea; } c { color: #1567d3; } d { color: rgba(26, 115, 232, 0.3); }\n' > "$AT/base/gtk-3.0/gtk.css"
cp "$AT/base/gtk-3.0/gtk.css" "$AT/base/gtk-4.0/gtk.css"
printf 'active_text_color=#707070\n' > "$AT/base/xfwm4/themerc"
ka_py() { python3 -I -B - "$KA" "$AT" <<KAEOF
import importlib.machinery, importlib.util, os, sys
os.environ["KITE_ACCENT_BASE"] = sys.argv[2] + "/base"; os.environ["XDG_DATA_HOME"] = sys.argv[2] + "/data"
os.environ["XDG_CONFIG_HOME"] = sys.argv[2] + "/config"; os.environ["KITE_ACCENT_PRUNE_AFTER"] = "0"
loader = importlib.machinery.SourceFileLoader("ka", sys.argv[1])
spec = importlib.util.spec_from_loader("ka", loader); ka = importlib.util.module_from_spec(spec); loader.exec_module(ka)
import gi; gi.require_version("GdkPixbuf", "2.0"); from gi.repository import GdkPixbuf, GLib
def png(path, rgb, w=4, h=4):
    GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(bytes(rgb) * (w * h)), GdkPixbuf.Colorspace.RGB, False, 8, w, h, w * 3).savev(path, "png", [], [])
def pixel(path):
    pb = GdkPixbuf.Pixbuf.new_from_file(path); return tuple(pb.get_pixels()[:3])
$1
KAEOF
}
check "a vivid colour wins over a larger dull area" ka_py \
    'px = [(120, 120, 125)] * 900 + [(200, 60, 40)] * 100; r, g, b = ka.dominant(px); assert r > 150 and g < 100 and b < 80, (r, g, b)'
check "a grey picture has no accent (Fluent's blue then)" ka_py 'assert ka.dominant([(90, 90, 90)] * 500 + [(200, 200, 200)] * 500) is None'
check "the accent always carries white text (contrast 4.5:1 or more)" ka_py \
    'assert all(ka.contrast(ka.usable(c), ka.WHITE) >= 4.5 for c in [(255, 240, 120), (180, 255, 200), (40, 40, 120), (250, 120, 200), (130, 230, 250)])'
check "every form of Fluent's blue is replaced (hex, both shades, rgba)" ka_py \
    'css = ka.recolour_css(open(sys.argv[2] + "/base/gtk-3.0/gtk.css").read(), (186, 90, 49)); assert "1A73E8" not in css and "3181ea" not in css and "1567d3" not in css and "26, 115, 232" not in css and "#ba5a31" in css and "rgba(186, 90, 49, 0.3)" in css'
check "the theme copy: recoloured CSS, Fluent's own assets linked, GTK 2 linked" ka_py \
    'png(sys.argv[2] + "/base/xfwm4/title-1-active.png", (247, 247, 247)); png(sys.argv[2] + "/base/xfwm4/title-1-inactive.png", (242, 242, 242))
ka.write_theme("KiteOS-Accent-A", (186, 90, 49)); t = sys.argv[2] + "/data/themes/KiteOS-Accent-A"
assert "#ba5a31" in open(t + "/gtk-3.0/gtk.css").read() and os.path.islink(t + "/gtk-3.0/assets") and os.path.islink(t + "/gtk-2.0")
assert "Name=KiteOS-Accent-A" in open(t + "/index.theme").read()'
check "title bars: Fluent's greys with 5 % of the accent, the inactive one too; themerc is Fluent's" ka_py \
    'png(sys.argv[2] + "/base/xfwm4/title-1-active.png", (247, 247, 247)); png(sys.argv[2] + "/base/xfwm4/title-1-inactive.png", (242, 242, 242))
ka.write_theme("KiteOS-Accent-B", (186, 90, 49)); t = sys.argv[2] + "/data/themes/KiteOS-Accent-B/xfwm4"
want = tuple(round(c) for c in ka.mix((247, 247, 247), (186, 90, 49), ka.TINT)); assert ka.TINT == 0.05 and pixel(t + "/title-1-active.png") == want, (pixel(t + "/title-1-active.png"), want)
inact = tuple(round(c * 242 / 247) for c in ka.mix((247, 247, 247), (186, 90, 49), ka.TINT))
assert pixel(t + "/title-1-inactive.png") == inact, (pixel(t + "/title-1-inactive.png"), inact) and os.path.islink(t + "/themerc")'
check "inside apps: Fluent's light greys tinted, white and text greys kept" ka_py \
    'css = ka.recolour_css("a { background: #F2F2F2; border-color: #d9d9d9; color: #FFFFFF; } b { color: #363636; } c { background: #e0e0e0; }", (186, 90, 49)); g = ka.hexc(ka.mix((242, 242, 242), (186, 90, 49), ka.TINT)); assert g in css and "#F2F2F2" not in css and "#d9d9d9" not in css and "#FFFFFF" in css and "#363636" in css, css'
check "the close button's red hover is kept" ka_py \
    'png(sys.argv[2] + "/base/xfwm4/close-prelight.png", (229, 115, 115)); ka.write_theme("KiteOS-Accent-A", (186, 90, 49)); assert pixel(sys.argv[2] + "/data/themes/KiteOS-Accent-A/xfwm4/close-prelight.png") == (229, 115, 115)'
# xfconf-query stand-in: one file per property
cat > "$AT/bin/xfconf-query" <<'SH'
#!/bin/sh
d=$KA_XFCONF; c=; p=; v=; set_=
while [ $# -gt 0 ]; do case $1 in -c) c=$2; shift ;; -p) p=$2; shift ;; -s) v=$2; set_=1; shift ;; esac; shift; done
f="$d/$c$(echo "$p" | tr / _)"
if [ -n "$set_" ]; then printf '%s\n' "$v" > "$f"; else [ -f "$f" ] && cat "$f" || exit 1; fi
SH
chmod +x "$AT/bin/xfconf-query"; mkdir -p "$AT/xf"
ka_apply() { PATH="$AT/bin:$PATH" KA_XFCONF="$AT/xf" ka_py "$1"; }
echo Fluent-Light > "$AT/xf/xsettings_Net_ThemeName"; echo Fluent-Light > "$AT/xf/xfwm4_general_theme"
check "apply: GTK and the window borders switch to the copy" ka_apply \
    'ka.apply((186, 90, 49), "/w.jpg"); assert open(sys.argv[2] + "/xf/xsettings_Net_ThemeName").read().strip() == "KiteOS-Accent-A" and open(sys.argv[2] + "/xf/xfwm4_general_theme").read().strip() == "KiteOS-Accent-A"'
check "the same colour again: nothing reloads" ka_apply 'assert ka.apply((186, 90, 49), "/w.jpg").startswith("unchanged")'
check "a new colour goes to the other copy (GTK reloads only on a new theme name)" ka_apply \
    'ka.apply((60, 95, 222), "/x.jpg"); assert open(sys.argv[2] + "/xf/xsettings_Net_ThemeName").read().strip() == "KiteOS-Accent-B"'
echo Adwaita > "$AT/xf/xsettings_Net_ThemeName"
check "Appearance lists only the copy in use (the other keeps just its image links)" ka_py \
    't = sys.argv[2] + "/data/themes/"; assert os.path.isfile(t + "KiteOS-Accent-B/gtk-3.0/gtk.css") and not os.path.exists(t + "KiteOS-Accent-A/gtk-3.0/gtk.css") and not os.path.exists(t + "KiteOS-Accent-A/index.theme") and not os.path.exists(t + "KiteOS-Accent-A/xfwm4") and os.path.islink(t + "KiteOS-Accent-A/gtk-3.0/assets")'
check "a theme chosen in Settings is left alone" ka_apply \
    'assert "left alone" in ka.apply((60, 95, 222), "/y.jpg"); assert open(sys.argv[2] + "/xf/xsettings_Net_ThemeName").read().strip() == "Adwaita"'
rm -rf "$AT"
check "follows the wallpaper: started at login, runs again when a wallpaper changes" bash -c \
    "grep -qx 'Exec=/usr/lib/kite/desktop/kite-accent-watch' '$REPO/packages/kite-desktop/etc/xdg/autostart/kite-accent.desktop' && grep -q 'xfconf-query -c xfce4-desktop -m' '$REPO/packages/kite-desktop/usr/lib/kite/desktop/kite-accent-watch' && grep -q 'last-image' '$REPO/packages/kite-desktop/usr/lib/kite/desktop/kite-accent-watch'"
check "taskbar window pop-up tinted with the accent" grep -q 'mix(#ececec, @theme_selected_bg_color, 0.05)' "$REPO/packages/kite-desktop/usr/share/kite/layouts/desktop/.config/gtk-3.0/gtk.css"
check "KiteOS Start and the calendar use the theme's accent, not a fixed blue" bash -c \
    "! grep -qi '0067c0\|0, 103, 192' '$KS' '$REPO/packages/kite-desktop/usr/share/kite/layouts/desktop/.config/gtk-3.0/gtk.css' && grep -q 'theme_selected_bg_color' '$KS'"
check "taskbar: the active app's mark in the accent (docklike patch 05, colour from theme on)" bash -c \
    "grep -q 'theme_selected_bg_color' '$REPO/patches/xfce4-docklike-plugin/05-kite-accent-indicator.patch' && grep -qx 'indicatorColorFromTheme=true' '$REPO/packages/kite-desktop/usr/share/kite/layouts/desktop/.config/xfce4/panel/docklike-20.rc'"
check "kite-layout desktop puts the accent back after resetting the theme" grep -q 'kite-accent' "$REPO/packages/kite-desktop/usr/bin/kite-layout"

echo "== kite-switcher (Alt+Tab, overview) and kite-gestures (three-finger swipes)"
KW=$REPO/packages/kite-desktop/usr/lib/kite/desktop/kite-switcher
KGE=$REPO/packages/kite-desktop/usr/lib/kite/desktop/kite-gestures
mod_py() { python3 -I -B - "$1" <<MODEOF
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("m", sys.argv[1])
spec = importlib.util.spec_from_loader("m", loader); m = importlib.util.module_from_spec(spec); loader.exec_module(m)
def swipe(dx, dy, secs, n=10, fingers=3, end=""):
    return [" event11  GESTURE_SWIPE_BEGIN  +1.000s\t%d" % fingers] + [" event11  GESTURE_SWIPE_UPDATE  %d  +%.3fs\t%d  %.2f/%.2f ( 0/0 unaccelerated)" % (i, 1 + secs * i / n, fingers, dx / n, dy / n) for i in range(1, n + 1)] + [" event11  GESTURE_SWIPE_END  +%.3fs\t%d%s" % (1 + secs, fingers, end)]
$2
MODEOF
}
check "Alt+Tab: one row of full-size previews when they fit" mod_py "$KW" 'assert m.row_layout(4, 1366, 768) == (4, 236, 4)'
check "Alt+Tab: smaller previews, then more rows, never past the screen" mod_py "$KW" 'c, w, n = m.row_layout(12, 1366, 768); assert c == 6 and w == m.MIN_CARD_W and n == 12; assert m.row_layout(40, 1366, 768)[2] < 40'
check "Alt+Tab: most recently used first" mod_py "$KW" 'w = [{"xid": 1, "stack": 0}, {"xid": 2, "stack": 1}, {"xid": 3, "stack": 2}]; assert [x["xid"] for x in m.ordered(w, [3, 1])] == [1, 3, 2]'
check "overview: at most 4 x 2 at once (more scroll), bigger when few" mod_py "$KW" 'assert m.overview_layout(12, 1100, 520)[0] == 4 and m.overview_layout(2, 1100, 520)[1] > m.overview_layout(8, 1100, 520)[1]'
check "overview search: title or app name" mod_py "$KW" 'w = {"title": "notes.txt - Mousepad", "app": "Mousepad"}; assert m.matches(w, "mouse") and m.matches(w, "") and not m.matches(w, "brave")'
check "gestures: libinput lines with a repeat count are read (the device prints them)" mod_py "$KGE" 'assert list(m.parse(swipe(0, -300, 0.5))) == ["up"]'
check "gestures: up or down at once, a quick short flick too" mod_py "$KGE" 'assert list(m.parse(swipe(0, -40, 0.08))) == ["up"] and list(m.parse(swipe(0, 300, 0.6))) == ["down"]'
check "gestures: a quick sideways flick moves one window, a slow slide several" mod_py "$KGE" 'assert list(m.parse(swipe(450, 0, 0.15))) == ["h-begin", "h-next", "h-end"]; r = list(m.parse(swipe(300, 5, 0.8))); assert r[0] == "h-begin" and r.count("h-next") >= 3 and r[-1] == "h-end"'
check "gestures: other finger counts ignored, a cancelled sideways swipe cancels" mod_py "$KGE" 'assert list(m.parse(swipe(0, 300, 0.5, fingers=4))) == [] and list(m.parse(swipe(300, 0, 0.8, end=" cancelled")))[-1] == "h-cancel"'
check "gestures run as a system service (libinput needs root), enabled at install" bash -c \
    "grep -qx 'ExecStart=/usr/lib/kite/desktop/kite-gestures' '$REPO/packages/kite-desktop/usr/lib/systemd/system/kite-gestures.service' && grep -q 'systemctl enable kite-gestures.service' '$REPO/packages/kite-desktop/DEBIAN/postinst' && grep -q 'libinput-tools' '$REPO/packages/kite-desktop/DEBIAN/control'"
check "kite-switcher: started hidden at login, the command asks it over D-Bus" bash -c \
    "grep -qx 'Exec=kite-switcher --background' '$REPO/packages/kite-desktop/etc/xdg/autostart/kite-switcher.desktop' && grep -q 'org.gtk.Actions.Activate' '$REPO/packages/kite-desktop/usr/bin/kite-switcher' && sh -n '$REPO/packages/kite-desktop/usr/bin/kite-switcher'"
check "Task view button beside Start on the taskbar" bash -c \
    "xmllint --xpath \"//property[@name='plugin-ids']/value[2]/@value\" '$REPO/packages/kite-desktop/usr/share/kite/layouts/desktop/.config/xfce4/xfconf/xfce-perchannel-xml/xfce4-panel.xml' | grep -q '\"21\"' && grep -qx 'Exec=kite-switcher --overview' '$REPO/packages/kite-desktop/usr/share/kite/layouts/desktop/.config/xfce4/panel/launcher-21/taskview.desktop' && test -f '$REPO/packages/kite-desktop/usr/share/icons/hicolor/scalable/actions/kite-taskview-symbolic.svg'"
check "picom: the switcher and overview draw their own shadow; the overview stays composited" bash -c \
    "grep -A3 \"name = 'kite-overview'\" '$REPO/packages/kite-desktop/etc/kite/picom.conf' | grep -q 'unredir = false' && grep -A2 \"name = 'kite-switcher'\" '$REPO/packages/kite-desktop/etc/kite/picom.conf' | grep -q 'shadow = false'"
SW=$(mktemp -d); mkdir -p "$SW/cfg/xfce4/xfconf/xfce-perchannel-xml" "$SW/cfg/xfce4/panel"
cat > "$SW/cfg/xfce4/xfconf/xfce-perchannel-xml/xfce4-keyboard-shortcuts.xml" <<'XML'
<channel name="xfce4-keyboard-shortcuts" version="1.0"><property name="commands" type="empty"><property name="custom" type="empty"><property name="&lt;Super&gt;w" type="string" value="xfdesktop --windowlist"/></property></property><property name="xfwm4" type="empty"><property name="custom" type="empty"><property name="&lt;Alt&gt;Tab" type="string" value="cycle_windows_key"/><property name="&lt;Super&gt;Left" type="string" value="tile_left_key"/></property></property></channel>
XML
cat > "$SW/cfg/xfce4/xfconf/xfce-perchannel-xml/xfce4-panel.xml" <<'XML'
<channel name="xfce4-panel" version="1.0"><property name="panels" type="array"><value type="int" value="1"/><property name="panel-1" type="empty"><property name="plugin-ids" type="array"><value type="int" value="1"/><value type="int" value="2"/></property></property></property><property name="plugins" type="empty"><property name="plugin-1" type="string" value="launcher"/><property name="plugin-2" type="string" value="launcher"/></property></channel>
XML
XDG_CONFIG_HOME="$SW/cfg" KITE_LAYOUT_DATA="$REPO/packages/kite-desktop/usr/share/kite/layouts" python3 -I -c '
import importlib.machinery, importlib.util, sys
l = importlib.machinery.SourceFileLoader("kui", sys.argv[1]); sp = importlib.util.spec_from_loader("kui", l); m = importlib.util.module_from_spec(sp); l.exec_module(m)
m.setup_switcher(); m.setup_switcher()' "$REPO/packages/kite-desktop/usr/lib/kite/desktop/kite-user-init"
SK=$SW/cfg/xfce4/xfconf/xfce-perchannel-xml/xfce4-keyboard-shortcuts.xml; SP=$SW/cfg/xfce4/xfconf/xfce-perchannel-xml/xfce4-panel.xml
check "once at login: Alt+Tab and Search+W go to kite-switcher, xfwm4's switcher loses Alt+Tab" bash -c \
    "grep -q 'value=\"kite-switcher\"' '$SK' && grep -q 'kite-switcher --overview' '$SK' && ! grep -q cycle_windows_key '$SK' && grep -q tile_left_key '$SK'"
check "once at login: Task view goes beside Start, only once" bash -c \
    "[ \"\$(xmllint --xpath \"//property[@name='plugin-ids']/value[2]/@value\" '$SP')\" = ' value=\"21\"' ] && [ \"\$(grep -c taskview.desktop '$SP')\" = 1 ] && test -f '$SW/cfg/xfce4/panel/launcher-21/taskview.desktop'"
rm -rf "$SW"

echo "== window guard (title bars kept on screen)"
WG=$REPO/packages/kite-desktop/usr/lib/kite/desktop/kite-window-guard
wg_py() { python3 - "$WG" <<PYEOF
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("wg", sys.argv[1])
spec = importlib.util.spec_from_loader("wg", loader); wg = importlib.util.module_from_spec(spec); loader.exec_module(wg)
wa = [(0, 0, 1366, 700)]
$1
PYEOF
}
check "window fully on screen: left alone" wg_py 'assert wg.place((100, 100, 800, 600), wa) is None'
check "title bar above the screen: moved down to the top" wg_py 'assert wg.place((100, -40, 800, 600), wa) == (100, 0)'
check "title bar under the taskbar: moved up" wg_py 'assert wg.place((100, 690, 800, 600), wa) == (100, 668)'
check "partly off the left with 150 px of title bar showing: left alone" wg_py 'assert wg.place((-650, 100, 800, 600), wa) is None'
check "only 50 px of title bar showing: pulled in to 100 px" wg_py 'assert wg.place((-750, 100, 800, 600), wa) == (-700, 100)'
check "off the right edge: pulled in to 100 px" wg_py 'assert wg.place((1300, 100, 800, 600), wa) == (1266, 100)'
check "entirely off screen (monitor unplugged): centred" wg_py 'assert wg.place((2000, 300, 800, 600), wa) == (283, 50)'
check "bigger than the screen and off it: top-left corner" wg_py 'assert wg.place((3000, 50, 1600, 900), wa) == (0, 0)'
check "on the second monitor: left alone" wg_py 'assert wg.place((1500, 100, 800, 600), wa + [(1366, 0, 1920, 1050)]) is None'
check "window that thinks it is bigger than it is (Brave restore bug)" wg_py 'assert wg.size_mismatch((1366, 732), (1398, 774)) and not wg.size_mismatch((1366, 732), (1366, 732))'
check "window guard starts with the XFCE session" grep -qx 'Exec=/usr/lib/kite/desktop/kite-window-guard' "$REPO/packages/kite-desktop/etc/xdg/autostart/kite-window-guard.desktop"
check "kite-desktop depends on Wnck for the window guard" grep -q 'gir1.2-wnck-3.0' "$REPO/packages/kite-desktop/DEBIAN/control"

echo "== touchpad defaults"
TP=$REPO/packages/kite-desktop/etc/X11/xorg.conf.d/50-kite-touchpad.conf
check "tap to click" grep -q 'Option "Tapping" "on"' "$TP"
check "natural scrolling" grep -q 'Option "NaturalScrolling" "true"' "$TP"
check "touchpads only" grep -q 'MatchIsTouchpad "on"' "$TP"

echo
echo "system tests: $pass passed, $fail failed"
[ "$fail" -eq 0 ]
