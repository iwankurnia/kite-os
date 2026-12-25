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
