# The safety audit of 2026.12.22 (27 December 2026)

A fresh auditor, `git diff 1a8cb2ee..HEAD`. Everything below was made to happen, in containers; nothing is mended here. Order: weight.
(OLD) = it was there in 2026.12.21 too.

## Findings

**S1. HIGH (OLD, but the start of the computer does it since .21): an ordinary account becomes root through a folder it had moved.**
kite-storage works as root on names in the person's home and looks at their words only (`realpath -s`, `packages/kite-storage/usr/sbin/kite-storage:1149`; `cmd_verify:1224`; `heal_out:467`; `heal_back:510`; `relocate_dir`, `unrelocate_dir`).
A folder above may be a link by then.
- Proof 1: an administrator once lets `mal` move `~/a/greetd.service.d` to the external disk. `mal` takes the link away and makes `~/a` a link to `/etc/systemd/system`. The next `verify --repair` (every uninstallation in App Centre ends with it,
  `cmd_remove:1394`) moves root's own `/etc/systemd/system/greetd.service.d` into `mal`'s folder on the disk and leaves a link: `mal` writes `ExecStartPre=` there, and root runs it at the next start.
- Proof 2: the power goes in a move (the person pulls the plug), `~/a` becomes the link before the next start: `heal`, at the start of the computer, makes `/etc/systemd/system/getty@.service.d` a link to a folder of `mal`'s. Nobody is asked anything.
- Proof 3 (same cause): `move-dir /home/mal/a/kite` with `~/a -> /etc` passes `dir_is_protected`; the administrator reads “a” in the question.
- Mend: what belongs to a person is done as that person (`setpriv --reuid … --regid … --init-groups` for every mv, ln, rm, rmdir, mktemp in their home, in heal and verify too): the kernel then says no. At the least: refuse, in each of those functions, when `realpath` of the
  folder above differs from its name, or when it is not the person's; the record then keeps the real path. A test with these three cases.

**S2. MEDIUM: an own “no” to the internet check is not heard.** Debian's documented way to switch it off is an empty `/etc/NetworkManager/conf.d/20-connectivity-debian.conf`. KiteOS's file has another name (21-kite-connectivity.conf), so the update switches
the hourly request on again for whoever did that (`NetworkManager --print-config`: uri, interval=3600). `enabled=false` or `uri=` in any file of theirs are heard. Mend: kite-shell's postinst, when that file exists and is empty and there is no 21-… in /etc, makes an empty
/etc/NetworkManager/conf.d/21-kite-connectivity.conf; or name the file 20-connectivity-debian.conf's way (same name, so the same mask covers both).

**S3. MEDIUM: a hotel's page puts a file into Downloads unasked.** `kite-wifi-signin:46` (PREFERENCES): in the real window (Chromium, the program as it is) a page that opens by itself saved `x.deb` to ~/Downloads without a click or a question, and the file stays when the profile is thrown away.
Mend: `"download_restrictions": 3` and `"download": {"prompt_for_download": True}` in PREFERENCES (Firefox: `browser.download.useDownloadDir: False`, `browser.download.always_ask_before_handling_new_types: True`).

**S4. SMALL: a network's name is taken for markup.** `netsignin.py:84` puts the SSID into the notification's *body*, which is markup: the network `<a href="http://x.io">OK</a>` (28 of 32 bytes) makes a link of its own in KiteOS's “You are online”; `</b>&<b` makes the words end. Mend: `html.escape(ssid, quote=False)`.

**S5. SMALL: the page opens again and again.** “Once for each connection”, but a network that drops the computer makes a new connection each time: 20 drops within the two minutes after joining by hand opened 20 windows (each takes the keyboard). `netsignin.py:71`, `netcheck.joined_by_hand`.
Mend: take the note away when it has been used (`joined_by_hand` true once), so once for each time a person joined.

**S6. SMALL: the sign-in page can fill /run/user/UID.** Its profile is there (memory): a page put 422 MB of 700 there by itself (Cache API; the browser's quota stopped it). On 4 GB of memory the whole folder is about 380 MB, and dconf, PipeWire and the lock file live in it.
Mend: `--incognito`/`--guest` for the profile (its quota is then a share of the memory), or a scope of its own with `MemoryMax=`, and `--disk-cache-dir`.

**S7. SMALL: a file without a language beats one with it.** kite-shell's postinst: “the newer of the two counts”, also when the newer /etc/default/locale is empty or only Debian's comment line: /etc/locale.conf with `LANG=de_DE.UTF-8` is then written over, and login is in English. Mend: only where `grep -q '^\(export \)\?LANG=..' "$old"`.
Also: where /etc/locale.conf is a link to default/locale (older Debian) `mv` refuses (“are the same file”), nothing is lost, but /etc/default/locale.kite-new stays; the same with a full disk (an empty /etc/locale.conf.kite-new). Mend: `rm -f` of both names at the end.

**S8. SMALL: with the guard gone there are two questions, and the right password at the second is refused.** kite-password-ask: guard missing, not executable or crashing: unix asks, the password is wrong, pam_userdb asks again; the right one there goes to sss, ldap and the counter, none of which lets a local person in. A right one at the first question
works in each case. Mend: `pam_unix.so use_first_pass nodelay` in the ask profile's place after the question is not worth it; say it in the profile, or let the ask line stand only when `/usr/lib/kite/kite-password-guard` is there (`success=1 open_err=1`… of pam_exec cannot be told apart: leave).

**S9. SMALL: notes are a way to ask root whether a file exists.** The note belongs to the person (`note()`, chown), so they can write another path into it, `/root/x`: `notes_heal` lets the note stay when that exists and deletes it when not. Mend: leave it root's and give the person's group/an ACL the reading, or `chown root:"$(id -g)"` with 440 where the
group is the person's own; else take only an `other` that lies beside the folder or on the external disk.

**S10. SMALL: lacking() does not see what an installed package provides.** `kite-update:1974` collects Provides of the new files only. A new package with `Depends: kite-desktop` (virtual, from kite-shell) in a release that has no new kite-shell would refuse the whole update for everybody, with “not complete on GitHub”. No package of today
does that: every one of the 512 sets of optional packages, and 2026.12.18 to .21 to the coming one, pass. Mend: `dpkg-query -W -f '${Package}\t${Provides}\n' 'kite-*'` into `provided`. A Conflicts with a name a *new* package provides is not seen either (apt then refuses: harmless).

