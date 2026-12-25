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

## Calculator (done)

- After "=", a number was put behind the answer (5 + 3 =, then 2: "82"). It begins a new sum; + − × ÷ go on with the answer.
- History: too narrow, too tall or cut, by chance; its size fits the answers now, and its first answer has the keyboard.
- π typed or pasted was "Unknown word"; 1,234.50 pasted was an error. + − × ÷ are 4.5 : 1 in light mode.

## Fonts (done)

- Several fonts with long names held the window at 468 px and more (the choice in the title bar). A caret blinked in the font's name.
- "Install" came back for a font that had just been uninstalled, and failed.

## Text Editor (done)

- Ctrl+S while a file was still being read wrote it empty. The page cannot be typed in, or saved, until the text is there.
- Unsaved text is kept 3 s after the last change (`kiteapps/drafts.py`) and offered again after a crash, a power cut or a sign-out. Closing asks as before.
- A file deleted by another program: "Saving will write it again" with a grey Save, and closing lost it. It counts as changed now.
- Find in a long text held the window up for seconds with each letter; it looks beside it now. "-1 matches", "1 matches". Matches are in the accent's tint.
- Opening a long text (8 MB) froze every window of the app for 5 to 13 s: slices of 200,000 letters, at most 0.15 s each.
- A character that Latin-1 has not: the file was written as UTF-8, the status line went on saying Latin-1.
- Switches in the menu of another window showed the old state. A broken text.json kept the app from opening.
- Not mended: one line of some 100,000 letters is slow to move in (GTK lays the whole line out).
