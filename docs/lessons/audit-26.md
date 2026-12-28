# The audit of 2026.12.26 (28 December 2026, `git diff v2026.12.25..b751aa75`)

A fresh auditor, on sandbox desks with the compositor as packed (kite-wayfire +kite6, plug-ins 0.5.51) and with the sanitiser's build. Nothing is mended here.
(OLD) = it was so before this branch. The "before" desks ran the shell of 2026.12.25 on the compositor of 2026.12.24 that is installed here (+kite4).

**Verdict: nothing in this branch is worse than 2026.12.25, but for one small thing (F6). It can be released.** F1 to F4 are old gaps in what it sets out to close, each with a small mend.

## Findings, by weight

**F1. MEDIUM (OLD). A pointer that was turning as the screen went dark goes on for ever: 33 wake-ups a second in the dark, and freed memory is read when the settings are read again.**
- Steps: the busy ring is there (an app was opened less than 10 s ago, or a program shows "wait"), the screen goes dark (`dpms`), any setting of the compositor is read again. Sanitiser: heap-use-after-free, twice (once in a storm, seed 9206, once on purpose in the first round). The released build: 33 wake-ups/s against 0 in six of six
  rounds, also long after the ring's own time; it did not fall over in 24 readings of the settings. That it can end a session is likely, not proved.
- Cause: wlroots 0.18 `types/wlr_cursor.c`, `cursor_output_cursor_update` returns for a screen that is off before it takes the picture's timer away. So `wlr_cursor_unset_image` in `cursor_t::init_xcursor` (patches 13 and 40) does nothing for a dark screen, and `wlr_xcursor_manager_destroy` frees what the timer reads.
- Mend: take the picture away before a screen is switched off and show it again after; and in `init_xcursor` keep the theme when name and size are the same, and free an old one only when no screen is off.

**F2. MEDIUM (OLD). A lock screen that hangs between "held" and "locked" is never ended: a blank page for ever, and Ctrl+Alt+Delete does nothing.**
- Steps: the wallpaper's reading does not come back (a stalled network folder; here `wallpaper.sharp` was made to hang). It is read while the first frame is drawn, which is after the compositor has locked. After 170 s the caller gives up; nobody ends the lock screen. The computer is safe, its owner is shut out.
- Cause: `kite-lock:400` has a limit only until "held"; the key's check begins with "locked" (`:415` and where `HangCheck` is started).
- Mend: a limit for this stage, too (40 s: above Patience's 20), then the next one, plain; and the check from "held" on.

**F3. MEDIUM (OLD). Five lock screens that die between the compositor's lock and their hearing of it: locked for ever without a page.**
- Steps: each is killed 0.2 s after it has sent its request (`flush`, then SIGKILL in `Battery.start`). After the fifth the watcher leaves, the notification "The screen is not locked" goes out where nobody can see it, the screen is covered. `noted()` is false, so kite-powerd does not bring one back either. (A sleep, or `kite-lock` from elsewhere, does.) It takes a fault that comes every time at
  that very moment; one to four times is mended well.
- Mend: a word on the pipe before `lock.lock_lock()` (`kite-lock:599`). After it nobody can know that the screen is open, so the watcher goes on as if locked.

**F4. LOW TO MEDIUM (OLD). When the watcher itself is killed in the first 0.1 s, or it and the page at any time before the lock, the screen is open and nobody says so.**
- Steps: SIGKILL to `--watch` 0 to 0.1 s after the call (3 of 3), or to both up to 0.65 s (7 of 7). kite-lock ends with 1, no notification. (Later the page alone goes on, and locks.)
- Cause: `kite-lock:191`: the pipe's end gives `b""`, and `:196` speaks only for `b"failed"`.
- Mend: nothing said is "failed"; better, one more watcher first.

**F5. LOW (OLD). An Xwayland that ends less than five seconds after its start is the last one of the session.** Killed 0.05 s after its start: no X11 program opens until the next sign-in, and nobody says so (3 of 3 afterwards). wlroots' rule against a crash that repeats itself. Mend: start listening again after a while.

**F6. LOW, NEW. Files that say more than they hold cannot be copied any more.** Everything in `/sys` says 4096: "The drive could not be read or written". Cause: `engine.py:773`. Mend: not for `sysfs`. (`/proc` says 0 and is copied as before.) Unproved: other virtual folders whose sizes are too large.

**F7. LOW, NEW BUT BETTER THAN BEFORE. When the kernel's copy says "that was all" too early while reading by hand would work,** the file cannot be copied, also not with "Try again". Before, the half counted and a move deleted the original. Mend: go on by hand from there before calling it broken. Only pretended here; no file system seen that does it.

**F8. LOW (OLD). Two callers at the very same moment:** the watcher that stays may be the one without `lock-watch.lock` (2 of 6; always when the first page is killed). Then `left_locked()` is true and kite-safety takes the screen for open. No harm seen: always one page, one password, nothing left over. Mend: the watcher asks for the lock again at "held".

**F9. LOW (OLD).** A compositor that stands still just after the lock costs the Ctrl+Alt+Delete check for that whole lock (`no hang check (timed out)`). And a wallpaper that hangs *before* "held" leaves the screen open for 61 s (two times 30 s): after a hang, not only after two, the next should be plain.

**F10. LOW (OLD), DBeaver on X11.** After a passing window of another program closes, DBeaver's main window lies over its own modal dialog, and nothing in it answers; the same before. Its menus have black corners. Cause not looked for.

Also (OLD): a file with holes is copied in full (40 MB of nothing are 40 MB).

## Mends that no test holds
Each was taken out alone, and the tests of its area run. Found at once: the tries before the lock, SIGTERM, the limit before "held", "plain" being asked for, the notification and its exception, the second caller, Patience, AFTER, busy = no, `gone()`, the lock on waking, half a copy.
**Nothing fails** without: the page obeying `KITE_LOCK_PLAIN`; `tell(b"held")`; `on_limit` using Patience; `when_seen` waiting for `gone()`; `join` trusting the note; lock.log being added to, and beginning anew; `at_once` when there is no delay; the exception for a file that somebody cut; `tray.py` calling `tell_busy`; `busy.tray` without a pid.
The first four are the wiring in `screen()`: the tests replace that whole program. The desk's scripts below hold them.

## What held
- **Lock screen.** Killed once at 50 moments of its first three seconds, 50 of 50 locked (0.7 to 1.8 s); four times in a row at 12 moments, 12 of 12 (at most 10.8 s); twice under the sanitiser, 10 of 10. Never "covered" while open: not with Wayfire stopped for 3, 18, 20 and 34 s, not with two callers then, not locking again 0 to 300 ms after the password.
  Super+L held and ten times; twelve callers at once. Another locker: 1, no notification; after its death ours takes over. PrepareForSleep on and off after 0 to 1,200 ms, and at seven moments of a lock that had begun. Slept open: locked 1.0 and 2.3 s after waking. Everything of it killed while locked: back in 0.2 s.
  A full disk; the runtime folder not writable; no session bus; 120 to 260 MB of address space (open, and it says so after 9 s; with 300 MB it stayed covered without a page for as long as the limit was there). No wallpaper, junk, half a picture, 60,000 x 1, a folder, the person's picture broken. Three screens, one unplugged at six moments, one plugged in: each covered.
  Wrong passwords on a plain page after two that were killed.
- **Time from Super+L to covered** (median of 12, this laptop): 0.89 s before, 0.80 s now, so no slower.
- **Patch 41.** Wayfire stopped while Xwayland ends or is killed, its low file numbers taken again: the old session ended in the 4th round, the new stood 9 of 9 and 3 of 3 with the sanitiser. DBeaver itself with its menus. The clipboard both ways, 1 byte to 3 MB, 20 of 20.
- **Patch 42.** Readers that are slow, never read, vanish in the middle, send halves and junk, 200 at once: 225 of 225 slow ones had every answer (before: 45 of 124). Cut at 4 MB; twenty with 3.5 MB each waiting cost 34 MB, and it is given back. The compositor answered others within 0.03 s. More than 32 at the door are still refused if they do not wait; `wf.py` asks again.
- **The sanitiser**, 15 minutes of Wayland, X11, clipboard, input and socket storms with own seeds (9101 to 9118, 9201 to 9206, 9301 on), Xwayland killed or stopped in them, and locks: F1 only. **kite-let-go:** nothing there, and no other listener found that frees itself while it is read.
- **Files.** Empty, holes, preallocated, read-only, links, pipes, sockets, a full drive, and files that grow, shrink, are cut, rewritten, replaced or deleted while they are moved, by the kernel and by hand: nothing lost, nothing good called broken but F6. 10,000 files of 2 KB: 0.96 s before, 1.05 s now by the kernel, 0.87 and 1.05 s by hand (three runs each, they differ by as much).
- **Busy pointer.** A tray icon: 5.0 s, also from a child; one that comes after 7 s ends it then; none: 10 s.

Not tried: a real sleep, real screens, a real network folder, the owner's laptops.

## The scripts
On the laptop that built it, `kite-os-wt/film/audit26/in`: `killgrid.py`, `fault.py` (with `site/sitecustomize.py`: faults at chosen lines), `sleep.py`, `other.py`, `two.py`, `sock.py`, `storm.py`, `xstorm.c`, `xend.py`, `ring2.py` (F1). `mut.py` beside them took the mends out.

# What was done (28 December 2026, kite-shell 2.1.95, plug-ins 0.5.51, kite-wayfire +kite6, `claude/next-26`)

| | Done | The test that fails without it |
|---|---|---|
| **F1** | Patch 40: the pointer is taken away before a screen is switched off and is there again for the others at once, for this one when it is lit. The theme is read again only when its name or size was changed. | `tests/film/busy.py`, `busy_in_the_dark`: 82 wake-ups/s in the dark before, and **the compositor of before (+kite6 of 264325b4) ended in it**, so it does end a session. Under 8 now; the sanitiser finds nothing |
| **F2** | One that has asked for the lock, or has it, and is not seen after 6 s is asked whether it still answers; one that does not is ended (9 s in all), and the next comes without the pictures. One that answers has 25 s (Patience waits 20). No limit to the tries once the screen is locked, with 0.5 to 10 s between them. Ctrl+Alt+Delete works from the first moment on: a page that hangs is ended, in a pause the next one comes at once. | `test_recovery.py`: "unseen", "deaf", `..._brings_the_next_one_in_every_state`, `..._waits_for_the_compositor_is_not_ended` |
| **F3** | "asked" on the pipe before `lock_lock()`; when a page dies between that and "held" the compositor is asked whether it is locked (`kite-cover/state`, new: `locked`). Locked: it is noted, and gone on with as if "held" had been said. No answer: the same without the note. Open: a few tries, then the notification. | "asked", `test_the_compositor_knows_...`, `test_and_when_it_is_open_it_is_said`, `test_the_compositor_says_whether_it_is_locked` |
| **F4** | A watcher that ends without a word was killed: up to three, then the notification (`kiteshell/locking.py`). A page ends with its watcher (`PR_SET_PDEATHSIG`), so none hangs unwatched. kite-lock itself killed: kite-powerd and the shell start it again three times, then say so; kite-powerd also looks for a page that is missing when it starts. (Super+L's own process is the compositor's: killed itself, nobody hears of it.) | `test_a_killed_watcher_...`, `test_a_lock_screen_ends_with_its_watcher`, `test_locking.py` |
| **F5** | Patch 41: six seconds after each start it is looked whether Xwayland lives or is listened for; else it is made anew on the same display, after longer times (up to 5 min) when it goes on dying. | `tests/film/ends.py`, `xwayland_dies_at_once` |
| **F6** | `KERNEL_TYPES`: sysfs and eight others whose sizes say nothing | `test_files_of_the_kernel_...` |
| **F7** | What the kernel leaves out is read by hand | `test_what_the_kernel_leaves_out_...` |
| **F8** | The watcher without the lock waits for it in a thread | `test_two_watchers_at_the_same_moment`; 18 of 18 held on the desk |
| **F9** | The hang check is asked for again after 2, 4, 8 ... 60 s while the compositor has no time; after one that hung the next is plain; the first has 15 s until the lock, the others 30 | `test_the_hang_check_is_asked_for_again_...`, "hangs locks" |
| **F10** | Patch 43 (new). Two causes: SWT calls its dialog a normal window, and Wayfire gives a normal window no parent (a modal one has it now); and a window whose parent was not mapped yet had none for good. DBeaver's own first dialog lies over its window now, with the keyboard, in the desk. **The black corners of its menus are left.** | `x_dialog_called_normal` (21 of 22 checks failed on 264325b4), `x_dialog_before_its_window`, `x_dialog_stays_over` |

**Found on the way:** a page killed while the desktop's picture (the fade) lay over it left that there for up to 2.3 s: locked, but the desktop to be seen, and a second kite-lock said "covered" (one of 26 rounds). The watcher takes it away now (`covered.uncover`), and nobody says "covered" while it is there.

**Mends that no test held:** what `screen()` did between "locked" and the word to the watcher is a class of its own now (`covered.Seen`), tried with a clock and a compositor of the test's (`test_lock_covered.py`); the pictures are `pictures()`; the other six have a test each in `test_recovery.py`, `test_locking.py`, `test_busy_pointer.py`, `test_files_engine.py`.

**Run at the end, on the packages** (kite-wayfire +kite6 with patches to 43): the lock screen killed once at 49 moments, twice at 10 and four times at 12; it and its watcher at 11, the watcher alone at 11: 93 of 93 locked, never "covered" while open, nobody told otherwise. Of your faults: a wallpaper that hangs, seen after 10.8 s and unlocked; five that die in the request, then a sixth that works.
PrepareForSleep on and off after 0 to 1,200 ms, and with Wayfire stopped for 3 to 34 s: locked each time (before patch 43). All films at 125 %: 532 checks. The sanitiser over the new scenes, X11 programs, hostile and the crowd: 108 checks, one failed: 26 wake-ups/s in the dark, once in 20 rounds of that scene, with builds and a desk beside it; not seen again in 17 more, so the
scene measures a second time now. Shell tests: 5,070 passed; `test_cast_engine` failed under that load and passes alone. Not run: the twice-killed rounds with the sanitiser's build, a real sleep, real screens.

# Second look (28 December 2026, at 48c01e4a, packages of 7b0cc1ae)

The auditor of the first part again, on desks and with the sanitiser's build. Nothing mended here.
**Verdict: one thing to mend first, G1: a line in `kite-lock`. F1 to F10 are mended as said, and with G1 it can be released.**

**G1. MEDIUM, NEW. A lock page that is slow, not hung, is ended too soon: the screen stays open where 2026.12.25 locked it, or stays blank for ever.**
- It is ended when it does not answer for 9 s after "asked" (6 + 3). Between "asked" and its main loop it makes its windows and asks the system bus, and answers nobody. With 14 s of standing there (`fault slow=14`): **open after 54.6 s, five pages ended, exit 1 with the notification; 2026.12.25 locked after 15.2 s.** The same with 35 s.
- When the compositor has locked already the times grow, but only up to four times: a page that stands for 20 s is seen at the third try (46.7 s), one that stands for 35 s never (seven tries in 130 s, and the tries have no end). That is how somebody with the right password is shut out.
- How likely: the page run 10, 30, 60 and 100 times slower than here (stopped and let go in turns) locked each time, after 9.5, 16.9, 54 and 65 s. So it takes a standstill, not a slow processor: a small computer that swaps, a disk that wakes up, a system bus that does not answer.
- Cause: `kite-lock:494`, `limit *= min(restarts + 1, 4) if ever_locked else 1`.
- Mend: `limit *= restarts + 1`, always and without an upper end. Five pages then have 9, 15, 21, 27 and 33 s before the lock (still within WAIT), and a locked screen gets its page at some time however slow it is.

**G2. LOW (OLD). The watcher outlives its compositor.** When that dies while the screen is locked, a new page is tried every 10 s for ever, at 5 % of a processor; on the same names the next session was locked by it 2.8 s after its start (the right password opens it). Mend: leave when the compositor that locked is gone (its process, from the socket).

**G3. LOW. Page, watcher and both processes of kite-powerd killed at once: blank for ever,** Super+L and Ctrl+Alt+Delete do nothing. (With the inner kite-powerd only: back after 2 s.) Before, a page went on without its watcher and kite-powerd; now it ends with the watcher. It takes a `killall -9 python3`. Nothing starts kite-powerd again when its outer process is gone.

**The questions**
1. The rounds: the page killed once at 22 moments, with its watcher at 15, the watcher at 15, four in a row at 6, the page stopped (not killed) at 5: 63 of 63 locked, unlocked with the right password, never "covered" while open, no false word. F2 seen after 10.9 s; F3 with seven deaths, then unlocked; F3 for ever: covered, tried on.
   Ctrl+Alt+Delete in eight states (asked, held, picture, between two pages, a page stopped later): a new page 3.5 to 11 s after the press, unlocked each time. A page that answers is never ended. The tries for ever cost 0.05 of a processor; the computer's own sleep is not held up by them.
2. F1 under the sanitiser: 12 rounds of the first scene, seed 9206 again, 11 seeds of the storm (9401 to 9411), 48 rounds of a new one with the ring, the dark and another cursor size at random moments: nothing. **The 26 wake-ups are the measuring:** once in 171 rounds on the packed build 41/s were seen, and in the five looks right after it 0, 0, 0, 1, 0. The old fault stays at 33/s.
3. Patch 43: 33 of 33 checks: a dialog of a dialog, a second one beside it, a menu over it, 25 of them five deep; their window chosen, moved, minimised (they go with it and come back), maximised, full screen, always on top, in Task view; another program over all and closed again; a dialog mapped before its window, two that are each other's parent, a window that goes before its dialog; the
   keyboard is in the innermost each time. Windows without a parent, and transient ones that are not modal, as before.
4. The ten tests: each of the ten fails now without its mend, and so do those for "asked", asking the compositor, the second watcher, `uncover`, the look after 6 s, and the key in the pause. **Still nothing fails** when `screen()` does not call `die_with_the_watcher`, and when `main` does not wait for the watch lock: the tests call both by themselves.
   Not tried: the list of `KERNEL_TYPES`.

F5 again: Xwayland killed 0.05 s after its start, and the next three programs had their windows. Scripts beside the others: `cad.py`, `dead2.py`, `orphan.py`, `thr.py`, `ring3.py`, `xd.py`.

## After the second look
- **G1 mended** (`kite-lock`, `limit *= restarts + 1`, no upper end, once a page has begun or the screen is locked). `test_a_lock_screen_that_is_only_slow_gets_there` covers both cases, and both fail without it. Its first form passed the open case without the mend: "is it locked?" answered "nobody knows", which counts as locked.
- **G2, G3 are open**, low and written down for a later release.
- `tests/local/run.sh bash -c "xvfb-run ..."` hangs: a shell with one command makes way for it, and xvfb-run waits for ever as process 1. Write `; exit $?` after it.

## After the second look (28 December 2026, df6f0adb: G1 mended)

The auditor's G1 trials again, on desks, the shell from the checkout over the packages. A "standstill" is the time the page answers nobody between "asked" and its main loop.

| Trial | Before the mend | Now | 2026.12.25 |
|---|---|---|---|
| Open screen, 14 s | open after 54.6 s, notification | locked after 25.1 s, second page | locked after 15.7 s |
| Open screen, 35 s | open after 54.6 s, notification | **open after 116 s, notification**, five pages | locked after 35.9 s; its caller was told "not locked" at 20 s, no notification |
| Locked already, 20 s | page after 46.7 s | page after 48.5 s, third page, unlocked | not tried |
| Locked already, 35 s | never (seven tries in 130 s) | page after 157 s, sixth page, unlocked | not tried |

So a person with the right password always gets in, and an open screen locks for any standstill up to about 33 s (the fifth page's time, by reckoning; 14 s was tried). **Above that we are still worse than 2026.12.25,** which waits for as long as it takes; here it ends open, and says so. The sleep's own limit is shorter than either, and a computer that slept open is locked on waking.
A page that really hangs: with the wallpaper, seen after 14 s; before the lock, locked after 11.7 s; both unlocked. Kill rounds: ten of ten locked, at most 3.3 s, unlocked, no false word.

**Verdict: release it.**
- **The doubling, on a desk** (28 December, evening; a Tiger Lake laptop at a load of 15; `fault.py`, `slow=35`): the tries were ended after 10, 16 and 27 s, the fourth stood its 35 s and locked 93 and 94 s after the call (two runs), `kite-lock` ended with 0,
  and the right password opened it. The screen is open until then. Before 2.1.96 it never locked.
