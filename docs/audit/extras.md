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
