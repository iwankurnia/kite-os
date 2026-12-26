# First auditor (data, lock-out, secrets), 26 December 2026: 11 findings on what was merged at edc9fa03, all but one mended

1. **The clock went back after a wrong password: the right one was refused for hours** (login, lock, administrator's question): `tries.left()` takes a wait longer than that count's own for none; PAM and its guard judge.
2. **A password typed elsewhere went to a chat**: the next message rebuilt the reply card, which took the keyboard. It takes it only if it had it.
3. **An old draft over a newer file** (Text Editor): the draft knows the file's time and size; the bar says so, and saving asks before it writes over what another program wrote, also when that happens while the file is open.
4. Continue replaced an edited copy that kept its date: only a copy that is whole, cut short or hollow is replaced unasked.
5. The place in a moving photo's film or second picture stayed: the copy that is sent ends with the first picture; HEIC, TIFF, RAW, and PNG or WebP with such words say in their row that they cannot be checked.
6. NotificationReplied went to the whole bus: to the sender only.
7. A failed undo drops the steps before it. 8. No message over ssh. 9. A guard file that cannot be written refuses nobody. 11. `1e999` in a note; a source's empty mount point is not the drive.
10. **Left:** a computer whose PAM has no "unix" profile but sss alone (company accounts set up by hand): the wait's profile makes sss the second one, which does not ask. Not tried with a login; no KiteOS computer is set up so. If one ever is: `pam-auth-update --disable kite-password-wait`.

## Second round (at 722d1bc0)
The mends of 1, 2, 4, 5, 6 held; patch 19 and the rest of the compositor held. Mended after it: Text Editor compares the file itself at each save (it forgot its warning when closed without an answer, and noticed nothing behind a link or within 0.6 s of
its own saving); photos with fill bytes; a hand-made note; patch 24, a dark screen that a screen tool switched off for good.

## Third round (updates, start, firewall, memory), mended 26 December, 11:00
1. Going back that a power cut broke off opened the sign-in in the middle, and could leave the start-up picture for good: the finishing service works from copies in /run (`kite-finish-picture begin`), which the old kite-system does not take away.
2. A set-up that hangs cost ten minutes at every start: after two failures the service leaves it to "Repair updates" (`pending/gave-up`; a power cut is no failure).
3. A KiteOS package that cannot be set up, or is half unpacked with nothing on the disk to go on with: `--previous` lays the earlier ones over it with dpkg, `--repair` and the next update fetch the newest release's (`rescue()`). Six cases in tests/update/made_up.py.
   What stays: cut while 2026.12.19 itself unpacks the new kite-system or kite-shell, a computer has that one's kite-update. The release notes say: plug in.
4. A pending list that is no text; 5. ModemManager stays where a modem's connection is set up; 6. kite-powerd knows after a restart what scores it gave; 7. `"allowed": true` in firewall.json; 9. what is pending is kept when its rest cannot be installed. All done.
8. (a signed release's key and older unsigned releases): only once there is a key; in docs/SIGNED-RELEASES.md's hands.

Looked at again at 2086e359: the mends hold, nothing left that must be mended. Two more done: switching off properly in the middle is no failure (only a time-out or an error is counted); the start-up image with the new picture is made by a
service of its own after the installation (`kite-start-picture`): inside dpkg one that cannot be made blocked every update. May wait: `--previous` beside a Debian package that cannot be set up says it did not work, though KiteOS's own went back;
`rescue()` does not look at holds; a release that lacks one of its own files needs a second `--repair`.
