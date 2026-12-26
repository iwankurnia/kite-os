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
