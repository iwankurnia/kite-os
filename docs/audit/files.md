# Audit 2026-12-25: Files, the launcher editor, Task Manager

Branch `claude/audit-files`. Kept current at every commit.

## Task Manager

- Owner: "why does Task Manager not show the docker process", "put it under Machines". Containers were an anonymous row "conmon", what
  ran in them as another account was among the system's processes, a desktop in a container looked like this desktop. Now one row
  **Machines** (name and icon of the app; "Containers and virtual machines" without it) with the engines and helpers, and under it a row
  per container (its name, then its image, or its command) and per virtual machine, each with its processes. Found by cgroup, conmon's
  arguments and parents, so the account does not matter. The search finds it by "docker", "podman", a container's name.
- End task: a container ends through its engine (`podman stop -t 3`, so one that restarts by itself stays ended); a virtual machine is
  asked about (it is like pulling the plug); the whole row asks and names what stops. Helpers (conmon, pasta ...) cannot be ended alone.
- After a search every row stayed open: the rows are now open and closed as before it, and a search opens only the rows with a match.
- Reading /proc at each refresh takes half the time (no Python file objects; kernel threads are left after their first file).
- The list was empty for the first 2 s after opening. It is read at once now.
- Reading the processes held the window up for 0.1 s and more, every 2 s: it is done off the main loop, and rests while the window is
  minimised or covered (it is not drawn then).
- In a window made narrower, the last figure column took the room and the names were cut to a letter. Fixed; a cut name has a tooltip.
- Typing on Performance or Start-up apps searched a list that was not shown: it goes to Processes. Down goes from the search to the list.
- A start-up switch that could not be saved stayed as pressed, without a word: it goes back and says why. Switches and the drop-down
  have names for a screen reader.

## Files

- A long copy no longer ends in sleep: from 0.4 s on it holds kite-powerd's StayAwake ("Files", what it does; Settings > Battery shows it).
- "Copied" (and moved, extracted, compressed) is said of a stick, card or drive on a cable when the drive has everything; until then
  the card says "Writing the last of it to the drive. Leave it in until this is gone."
- What does not fit is not begun, with what it needs and what is free. Not when something there may be replaced or skipped.
- A file over 4 GB to a FAT32 drive is refused before the first byte, and says what helps (exFAT).
- A drive pulled out during a copy or move ends it with one sentence, not a question for each file; sources stay.
- An undone move that failed always said "input/output error": it says the real reason.
- Apps and terminals opened from Files get a scope of their own (kiteapps.common.launch_context, own_scope), as from Start.
