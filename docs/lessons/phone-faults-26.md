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

## The faults that lose work: Notes with git, and Files' Restore (branch claude/notes-26)
All in kite-notes and kite-shell (`kitefiles/trash.py`); no new dependency, no new file on the disk but two small ones in `.git`. The phone's `model.py`, `sync.py` and `window.py` were read and used as a pattern, not copied: here a save is written by the window itself, so its thread that writes aside, its `guard` and its page heads are not needed.

| Fault | Mend | The test that fails without it |
|---|---|---|
| A pull while Notes saves: the other computer's pages leave `notebook.json`, its new password with them | A `Notebook` knows which state of each file it has read (`own_mark`, `marks`) and writes over no other (`Changed`). In the window everything that writes goes through `_with_news()`: what came is taken first | `test_saving.py`; the old code fails all 16 of its tests |
| Git's merge over a page saved in the same moment | `sync.Files`: git's turn or the window's. A save that is due while git merges comes back after 0.2 s, so the pen does not stop | `test_storm.py`: the old code loses 25 to 37 of 120 strokes |
| Other paper, or a password, over a page just merged | the same `_with_news()`: it looks at all pages, not only those written on | `test_strokes_that_a_pull_has_just_brought_are_not_written_away` |
| Never syncs again after Notes was ended while git worked | `sync.Cut` and the file `kite-notes-work`: only what Notes had begun is brought to its end | `test_cuts.py` |
| Restore from the Trash to another drive | copied beside its place in a folder that says "not finished", then named; the original goes last | `test_put_back_to_another_drive`, `test_what_cannot_go_back_...` |

**After the audit most of this was done anew** (docs/lessons/audit-26-notes.md): Notes makes its merges beside the work tree and never runs `git merge`. What stands below about half merges is how it was before; the faults are the phone's still.

### What the phone's solution did not cover (worth taking back there)
- **Two new passwords** (one on each computer, before they sync): the merge took one computer's settings and the other's pages. Nobody could ever open those again. Now it is no merge: both go on, and the sync line says that the password has to be removed on one of them.
- **A password taken off here while the other computer writes:** what that one had sealed was left without its password. It stays on now, until it is taken off once more.
- **A half merge that had already lost its conflict** was committed at the next start, with one side's file only: `git merge --abort` clears the index first and MERGE_HEAD last. A merge that was cut is never committed now, always taken back and made anew.
- **What the half merge had deleted, or taken away to write it anew**, was committed as deleted here. It is put back, and before the window opens (`Syncer._before_anybody_writes`): on a page that was missing just then, the window began an empty one.
- **The person's own files in the repository** (not notes) were left half merged: git then refuses every merge for "changes not committed".
- **MERGE_HEAD or ORIG_HEAD empty** after a power cut. **A full disk in the middle of a merge** (tried with a disk of 24 MB, with 0 to 900 KB free): half files stay known until there is room to put them back.
- **Between looking for a living git and deleting its lock** another git could begin: the locks are listed first, so a lock without a git was there before. Also seen: git in another worktree, `sudo git`, programs that hold the lock under another name.
- **Locks from Notes up to 1.1.10** say nothing of who made them. They go when they are older than this start of the computer and the folder is on a disk of its own.
- **A git that outlives Notes** (closed or killed in the middle of a merge) keeps its turn: it holds the lock file, too.
- **Saved and never committed** (ended in between): the next pull commits it, also a new or a deleted notebook.
- **A page written on here and deleted there**, and **a notebook deleted there and written on here**: the page stays, and the notebook comes back with all its pages, not only the one.
- **`core.fsync=all` alone** makes a first commit of 1,500 pages take 18 s, with a limit of 20: a slow disk would never have finished. With `core.fsyncMethod=batch` 3.5 s.

### How it was tried
- **At every step:** `tests/notes/cut.c` counts each file that Notes, git and the merge driver make, write, rename or delete, and ends them all at the n-th, in the middle of a write. All steps of commit, pull and push in four cases (pages and own files changed on both sides, deletions, a merge that cannot be, an empty folder's first pull), some 450 to 620 each: nothing lost, everything sent afterwards. The old code: 8 of 30 steps never synced again.
- **An empty battery** also empties, halves or zeroes what nobody had waited for the disk to have.
- **The storm:** two copies of the window's own code, real git without a pause, strokes, rubbing out, pages, paper, order, passwords. 1,500 rounds without and 1,500 with passwords, ten minutes, 6,000 strokes: none lost, none that was rubbed out came back.
- The real window in cage (`tests/notes-ui/run.sh`): 121 checks. The old and the new Notes by turns on one repository, plain and with three passwords: nothing lost by the new one.
- `tests/test-notes.sh` takes some steps and a short storm; `KITE_CUTS=all` and `KITE_STORM=2000` all of it. The steps need a C compiler with libc's headers: in the container.

### What to know
- 1,500 pages: a save 60 ms, a look at all files 7 ms, a merge some 150 ms for each page that both computers changed. A password on so many pages takes 25 s in which the window stands, as before.
- Costs: no timer while idle; a commit waits for the disk (some 40 ms, in the thread that syncs).
- **Both computers need the new version** for the two password faults: the merge is made by whichever pulls.
- **Not covered:** a server that is only a folder (a stick, a network drive) and was cut off itself keeps git's lock there; pictures of a notebook deleted on the other computer while it is open here come back only with the merge of git's, not when Notes writes the pages anew; somebody's own `git pull` in a terminal does not wait its turn (seen at the last moment before the new file gets its name, some microseconds remain); a real power cut on a real disk.

## The phone's other lessons, not mended here (docs/desktop-lessons there)
No login keyring on a new account's first day, Eject's error without the program `eject`, printers named `.local`, files by Bluetooth never arrive, Battery saver may outlast the charger (services.md); an input method's deletions (enhance.md 1); an open Settings window not brought forward by a busy compositor (slow.md).
