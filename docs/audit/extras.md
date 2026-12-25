# Audit: extras (App Centre and kite-storage, Notes, Machines, KiteOS Phone, Firewall, kite-update's words)

Worktree `../audit-extras`, branch `claude/audit-extras`. Each fault in one line with its fix. State of each part at the end of its heading.

## Rig
- The bare desk (`--app`) showed Adwaita's icons and letters: it now runs `kite-shell-init` as a login does.

## Shared toolkit (kite-shell; the main session's file)
- `kiteui.SideList`: the list of pages beside a window's content is one stop for Tab. In a `Gtk.ListBox` Tab went from row to row and opened each
  page, so the keyboard never got into any page but the last. Used by Firewall, Machines, Notes, App Centre. Test: tests/shell/test_card_focus.py.
  These packages then need the kite-shell that has it.

## Firewall (kite-firewall): done
- Two changes at once (NetworkManager and the person) could lose one or load the rules of a moment ago: the lock comes before the settings are read.
- A line end in an access point's name could read as one more, trusted, connection: names are asked for apart.
- `$` in the checks of UUIDs, ports and interface names let a line end through: fullmatch.
- At start-up the login waited for nmcli, which nobody can answer yet: not asked before NetworkManager has run (`/run/NetworkManager`). nmcli costs 0.18 s
  warm here; the gain at start-up itself is not measured.
- Settings are on the disk (fsync) before they take the old ones' name.
- "Clear the list" hid new entries after a restart; the empty list then said "nothing since it started", which was not true.
- Every blocked connection made the page anew: the keyboard's place, a click in that moment and the drop-down were lost, and the page blinked at its top.
  Now only when what it shows has changed, with the same place and focus and no fade.
- Networks: "Looking for your networks…" for ever when NetworkManager did not answer: says so, with Try again. A network joined while the window is open appears.
- pkexec missing or failing: a message, and the switch goes back. The Overview's switch had no name. Enter in the Add dialog's fields adds.
- Narrow with large text: the trust question's and the allowed list's buttons go on a second line.

## App Centre, kite-storage, kite-update: code done, last look at Home in steps and the .deb question still to do
- An installation died with App Centre (nobody read what apt printed) and with signing out: `kite-storage` and `kite-update` as root now go on in a systemd scope of their own
  with a reader that stays (`keep_going`). Tests: tests/test-storage.sh, with the reader gone after one line.
- A .deb could be exchanged between the question and the installation: `--expect-sha256`, all read from root's own copy; the package's name is checked before it is a path.
- An external disk could bring setuid programs: `nosuid,nodev`; disks set up before get it once, at the next apt run, unless an app moved there needs a setuid helper; such apps
  (VirtualBox) are no longer offered for moving.
- /etc/fstab and the list of moved folders were written in place: a power cut could leave half a file. Now in one step.
- Moving an app or folder deleted the original before the copy was on the disk (`sync -f` first); a failed copy left its half behind.
- `verify --repair` deleted the external copy of a person's folder when the folder was a real one again: kept beside it.
- Updating one package from the list marked libraries as wanted for good; another installation that runs is now waited for (5 minutes) instead of failing.
- "Check for updates" did not ask Debian: it does (own polkit action without a password, as PackageKit has), says so when the lists did not come, and the note says how old they are.
- Keyboard: app pages could be opened with the mouse only; Tab in the side bar; Escape clears a search.
- A slow answer to an earlier search replaced the newer one. Messages in the progress area were cut ("Update all" partly done). Long names wrap within a word.
- Setting up a disk looked for disks on the main loop; Home and large categories were built in one go (100 ms here, several times that on the Chromebook).
- The first sight of a page sometimes showed the page before: a relayout is asked for.
- "(status 0)" in kite-update's failures. "gimp" where the app is called GIMP.
