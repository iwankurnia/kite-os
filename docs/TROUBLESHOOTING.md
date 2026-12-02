# Troubleshooting

**Show the boot menu / boot messages.** Hold **Esc** right after the firmware
logo for the GRUB menu. Press `e` on an entry and remove `quiet splash` to see
messages.

**Hibernation doesn't work.**
```bash
sudo kite-hibernate-setup --check      # tells you what is missing
sudo kite-hibernate-setup              # (re)creates swap + resume config
sudo reboot
```
- "lockdown is active": Secure Boot is on. Disable it in the firmware setup (Esc → Device Manager).
- Resume starts a fresh boot instead of restoring: check `cat /proc/cmdline` has
  `resume=UUID=… resume_offset=…`, and that `/etc/initramfs-tools/conf.d/resume` exists; then
  `sudo update-initramfs -u -k all`.
- Logs: `journalctl -b -1 -u systemd-hibernate`.

**No sound.**
- `sudo /usr/lib/kite/chromebook/kite-chromebook-setup` then reboot.
- `aplay -l` should list a `sof-glk…` card. If not: `sudo dmesg | grep -i sof`;
  `firmware-sof-signed` must be installed, and Intel ME must not be disabled in the firmware.
- Pick the right output in `pavucontrol`.
- Upstream help: <https://github.com/WeirdTreeThing/chromebook-linux-audio>.

**Keyboard keys wrong.** `sudo keyd monitor` shows what each key sends.
Regenerate the map with `sudo systemctl restart kite-chromebook-setup keyd`.
To switch it off: `sudo systemctl disable --now keyd`.

**Black screen / login loop after the splash.** Switch to a text console with
Ctrl+Alt+(top-row key 2), log in, and check `journalctl -b -u greetd` (the
login screen) and `~/.local/state/kite/session.log` (your desktop: Wayfire and
the shell write there; the previous session's is `session.log.old`).
`/usr/sbin/kite-session-switch status` says which login screen is chosen;
`sudo kite-session-switch wayland` sets the KiteOS one up again. Resetting your
desktop settings: `mv ~/.config/kite ~/.config/kite.bak`, then log in again
(the KiteOS desktop is set up afresh; your wallpaper choice goes with it).

**Start does not open with the Search key.** The key is Wayfire's
(`binding_start` in `~/.config/kite/wayfire.ini`, built from
`/usr/share/kite/shell/wayfire.ini` and your choices in
`~/.config/kite/shell.ini`). `kite-shell-config build` writes it again;
`kite-shell-action start` (or clicking Start) shows whether Start itself
works.

**External disk app won't start.** `kite-storage status` shows each moved
folder's state; `sudo kite-storage verify --repair` fixes links. To bring
everything back: `sudo kite-storage restore-app <pkg>`.

**Running low on memory.** Close Brave tabs (use Brave's Memory Saver), check
`cat /sys/kernel/debug/zswap/*` (as root) and `journalctl -u earlyoom`.

**Go back to ChromeOS.** Use the stock-firmware backup with the MrChromebox
script ("Restore stock firmware"), then a ChromeOS recovery USB.

## The screen flickers or the pointer lags on battery

In Battery saver and Balanced, KiteOS switches on the panel's self refresh
where the panel offers it. A few panels do it badly. `sudo kite-power` shows
"Screen: self refresh on (PSR1, switched on by KiteOS)" when it did. Switch it
off for good with `PANEL_SELF_REFRESH=0` in `/etc/kite/display.conf`, then
plug the charger in and out once (or restart).

## The touchpad or keyboard is slow to answer on battery

In Battery saver and Balanced, idle I2C and SPI devices may sleep. `kite-power`
lists them under "Idle devices". Put the name of the one that misbehaves in
`IDLE_DEVICES_SKIP` in `/etc/kite/power.conf` (or `IDLE_DEVICES=0` for none at
all), then plug the charger in and out once.
