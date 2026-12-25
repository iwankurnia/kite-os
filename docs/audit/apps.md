# Audit: the apps (except Files and the launcher editor)

Worktree `~/Project/Personal/kite-os-wt/audit-apps`, branch `claude/audit-apps`. State of each app: **looked** (light, dark, text 1.25,
360 x 400, `desk check` / `long`), **used** (mouse, keyboard, awkward input, failures), **fluid**.

## Clock (done)

- An alarm did not ring with a full disk: the ring saved first. It rings; settings without room are kept in memory (`clockdata.spare_path`), and
  Clock says so in a banner.
- An alarm did not ring when the shell (its card) was not there or did not answer: the sound comes first, the card as soon as there is a shell, and
  again from a shell that was started again (before, nothing could stop the ring then).
- An alarm in the hour that summer time skips did not ring that day (a line of its own in the timer's file, `clockdata.skipped`).
- "Alarms cannot be set" was a yellow bar without its words.
- One long name made every card as wide as the window; cards ask for 16 letters now, the rest of the room is used.
- The small margins and digits for narrow windows never came (the window's allocation has the shadow in it).
- Adding a city: Escape did nothing. A timer of 0 seconds was thrown away without a word: Save is grey. Enter in a number saves.
- Space on Lap or Reset of the stopwatch started or paused it instead.
- An alarm or timer changed in the dialog while another one rang: the change was lost.
- Number boxes in dialogs had a ring round both + and −. Day letters on the accent's tint are 4.5 : 1. A switch is named by its alarm.
