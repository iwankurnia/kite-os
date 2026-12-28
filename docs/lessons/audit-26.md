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
