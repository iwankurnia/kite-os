# The phone project's four faults, on laptops (28 December 2026, for 2026.12.26)

kite-shell 2.1.95, plug-ins 0.5.51, kite-wayfire +kite6. The plug-ins need nothing of the new Wayfire, so their `Depends` stays at +kite5.

| Fault | Mend | The test that fails without it |
|---|---|---|
| The session ends ten seconds after the last X11 program | patch 41 | `tests/film/ends.py`, `xwayland_goes_while_busy`: died in its first round on +kite5 |
| kite-place frees a pop-up inside the search | `kite-let-go.hpp` | `tests/let-go.cpp` (with `erase(remove_if)` the entry is freed while it is in the list). `menus_never_shown` goes the same way, but passes on the old code here, also under the sanitiser: our compiler reads what it needs before the entry is freed. The phone's run did not have that luck |
| The computer stays open when the lock screen has an accident | `kite-lock`, `covered.py`, `powerd.py`, `cover.py` | `test_recovery.py`, `test_lock_covered.py`, `test_powerd_session.py`, `test_cover.py` |
| Slow readers of the compositor's socket were cut off | patch 42 | `odd_requests` |
| Half a file counted as the copy, and a move deleted the original | `kitefiles/engine.py` | `test_an_end_in_the_middle_is_no_copy` |

Run: shell tests 5,023 passed; all films at 125 % with 447 checks; the sanitiser over the new scenes, the busy pointer, web apps put away, hostile and the crowd, with Xwayland ending between its rounds: 158 checks. On a desk: the lock screen killed one to three times in its first second, ten of ten locked, the last after 4.9 s (before: open after the first that was killed early enough); Wayfire stopped for six seconds at nine moments of locking: never "covered" too early. Not tried: a real sleep, a real laptop.

## What to know
- **Xwayland's file.** xcb closes it, wlroots 0.18 closes the number again. Ours forgets the number as Xwayland is ready, after wlroots' own listener (it must be connected later than `wlr_xwayland_create`). Compared with upstream's 879243e3: the same number is set to -1 at the
  same moment; upstream also lets go of the connection when the window manager cannot be made, which costs one small object here. Before, a busy compositor could also keep a dead window manager for ever: its file was closed under it, so nobody heard of the end. Three starts and a killed Xwayland are in the scene.
- **A listener that ends itself** must take its entry out of the list first and free it last (`kite::let_go`, `let_go_of`). All plug-ins were looked through: kite-place (pop-ups, their watches, a window's surfaces) and kite-decor (decorations, pens) use it now; kite-damage did it by hand.
- **The lock screen** says "held" (the compositor has locked) and "locked" (it can be seen). One that ends or hangs before "held" is followed by up to four more, 0.1 to 5 s apart, the last three without the wallpaper and the person's picture, which may be what is wrong. After "held" there is no limit to the tries, as before. A refusal, a missing protocol and a SIGTERM end it at once.
  Then a notification says that the screen is not locked. A second `kite-lock` waits for the first.
- **"Covered" was said too early in a second way:** `cover.gone()` took no answer for "nothing is over it", so with a busy compositor the desktop's own picture (the fade) was still there. Seen with Wayfire stopped for six seconds; both are waited for now, 20 s at most.
- **Sleep does not wait for ever:** logind goes on after its limit. A computer that slept before it was locked is locked as it wakes (`asleep_open` in powerd.py): the desktop can be seen for the second that takes.
- **The socket** keeps up to 4 MB for a client that does not read, then ends its connection; the shell's `Watch` makes a new one, as before.
- **No ring for keyboard shortcuts still:** Wayfire's command plug-in starts them. It would take a signal from its `run()` and a look-up of which commands are apps: a patch and some 40 lines.

## The phone's other lessons, not mended here (docs/desktop-lessons there)
What can lose work, all in Notes with git (kite-notes, small to medium, the phone's `model.py`, `sync.py` and `window.py` have it; they build on each other, so take them together):
1. A pull that comes in while Notes saves: the other computer's new pages leave `notebook.json`; a password it has just put on is lost with them, and those pages can never be opened again (audit-new.md).
2. Git's merge over a page that Notes has saved in the same moment: 14 of 80 strokes in their storm (audit-new.md).
3. Other paper, or a password, put on a page just merged: the other computer's strokes are gone (audit-last.md).
4. Notes ended while git works: it never syncs again until somebody deletes git's locks; 73 of 140 (audit-last.md).

Not as serious: Restore from the trash to another drive fails and leaves a hidden copy (audit-new.md); no login keyring on a new account's first day, Eject's error without the program `eject`, printers named `.local`, files by Bluetooth never arrive, Battery saver may outlast the charger (services.md); an input method's deletions (enhance.md 1); an open Settings window not brought forward by a busy compositor (slow.md).
