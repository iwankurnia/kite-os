# The busy pointer while an app opens (branch claude/webapps-away, 28 December 2026)

Owner: "show loading pointer when opening apps". New: plug-in **kite-busy** (0.5.50), patch 40 of **kite-wayfire** (+kite5), `kiteshell/busy.py` with a call in `appscope.py`. As in Windows: the arrow with the turning ring, over everything, until the
app's window is there.

| Point | How |
|---|---|
| When | 150 ms after an app is opened, so that a quick one shows none; ten seconds at the most |
| What ends it | a new window of the app on a screen (Wayland maps it with its first picture); a window it had that comes to the front or asks to, or that kite-away brings; a start that failed; its process has ended and left nobody in its scope, 1.5 s later; the lock screen |
| Whose window it is | the launcher's name, its `StartupWMClass`, its program, or the window's process or one of that one's parents. Several at once: until the last is there. Two of one app: a window each |
| What does not count | a window that comes and is away, or is put away; what a window away asks for; checks of web apps, which are not opened through `appscope` |
| Every way of opening | one place, `appscope.hook()`: Start, its folders, search and Recent, the taskbar, the desktop, notifications, Files and every app that opens something with `kiteui.launch_context()`; `appscope.spawned()` and `opened()` for programs started by their command, when they have a launcher (kite-lock has none). App Centre's Open now goes there too |
| Pointers of programs | kept and given back: `cursor_t::wish_t`. A hidden pointer stays hidden: no surface, one without a picture, one whose pixels are all clear, a finger, a pen's dot |
| Less motion | the ring's first picture. A theme without `progress` or `left_ptr_watch`: nothing changes |

Seen on a desk (taskbar and Start with the mouse, the rest opened as the shell does): seventeen apps, from Calculator (0.2 s) to Brave (1.7 s), Visual Studio Code, DBeaver (its splash screen calls itself "java": known by its process); Calculator once more while it was open: over
after 0.2 s; ONLYOFFICE, which ended by itself there: over with its process. Filmed: tests/film/busy.py (`busy_pointer`, `busy_ends`), rules: tests/busy-rules.cpp, shell: tests/shell/test_busy_pointer.py.

## What was learnt
- Wayfire showed whatever was wished for last and forgot it. There was nothing to go back to: that is most of patch 40.
- Programs give the pointer its surface first and the picture in the same breath. Looked at in between it is a hidden pointer; so it is looked at when all that has come has been read.
- A program that sets its pointer with every frame would have begun the ring anew each time, at its first picture: it is only shown when it was not.
- **The keyboard's focus is no news of an app.** Start closes, and the window that was in front gets it back: of Files opened from Start, that may be a Files window from before. Only somebody's request for the focus counts (`view_focus_request`).
- GLib does not tell of every start that fails. It starts a program before it returns: if neither a process nor a failure was named by the next idle, it failed. Not so what the bus starts.
- The camera of the films does not see the pointer, which has a plane of its own: `film/pointer` reads it from the screen.

## Costs
Measured on a desk, ten seconds each, twice (Wayfire, ms of processor a second / wake-ups a second): nothing 0.1 to 0.3 / 0.4; the ring 19 / 66; its still picture 0.3 / 2 at the most. So about 2 % of one core for the second or two an app takes, and nothing else: no process, no polling; the shell sends two orders for each
app. On a computer with a cursor plane the screen is not painted for it.

## Not done, and what only real hardware shows
- **Keyboard shortcuts** ([command] in wayfire.ini, a person's own) start programs in Wayfire and not in the shell: no ring.
- An app whose window has another name and another process than what was started (a remote one, a flatpak whose app id differs) turns the ring for ten seconds.
- Until the next sign-in after the update nothing changes: the Wayfire that runs does not know it, and kite-busy offers nothing.
- The Chromebook's cursor plane, two screens of different scale, a game's own pointer in full screen.

## Runs
All films at 125 %: 426 checks, none failed. The sanitiser over `busy_pointer`, `busy_ends`, `away`, `seen_again`, `hostile` three times and `crowd`, both with starts and pointers' pictures at random: nothing. The shell's tests: 4,991 passed. A desk from the unpacked packages, with a web app of Brave (window after 2.2 s and 0.4 s; put away and
brought).

## For the main session
- kite-wayfire (still +kite5, patch 40 is new) and kite-wayfire-plugins 0.5.50 go together; kite-shell needs that plug-in version. kite-storage has changed too (App Centre's Open).
- No new dependency, process, service or setting.

## Audit (28 December 2026, f1b25036, by somebody who had not built it)
**It can be released.** Three small things, none that has to be mended first. A desk from the unpacked packages, films of my own, the address sanitiser.

- **How many ordinary apps keep it for ten seconds: none.** All 32 that Start shows on the owner's laptop, opened one after the other as the shell does: 31 windows came, and the ring ended with each (0 to 4.6 s, DBeaver's splash screen the longest); ONLYOFFICE ended by itself there, and the ring after 1.7 s. None of them is begun by
  the bus, so its process is always known. "Any new window of a program started after the click" is therefore not needed, and would end the ring for somebody else's window.
- **The pointer afterwards** is the one from before: at 125 %, 200 %, on a turned screen, at sizes 48 and 96, with the ring still (same size and hot spot as turning), and when any of these changes while it turns; over a window's edge, ended in the middle of a resize or a move; into and out of a window with a pointer of its own; after
  Task view, a dark screen, a screen that goes. A pen shows its dot, a finger nothing, before, during and after.
- **Opened from Start with the keyboard:** an app that is open, in front or behind: no ring; Calculator: 0.03 s. Started without a click of the person's while it is in front already, a single-window app turns it for 1.5 to 2 s (see 1).
- **What opens no window:** by reading, commands from Start's search, tiles, sign-in's autostart and checks of web apps do not come here, or have no launcher. A link, a text file, an app in the terminal: over with the window. A program that cannot be run, or that begins another and ends: 1.5 s.
- **Lock** ends it and begins none (`busy_ends`; the desk locked itself once as well).
- **Sanitiser:** crowd with seeds 91 to 95, 50 s each, hostile eight seeds, `busy_pointer`, `busy_ends` and mine: nothing.
- **Idle:** 0.5 ms of processor and 0.7 wake-ups a second for the whole of Wayfire, 20 s.

| | Small | Mend |
|---|---|---|
| 1 (mended, 0.5.51: `ended()` looks at the window in front) | An app that is in front already and is opened once more without a click (by another program) makes no request for the focus: the ring stays until its process has ended and 1.5 s more | When the process of a start ends and a window of the app is in front, end it at once |
| 2 (mended, 0.5.51: five seconds in all once it has an icon, `kite-busy/tray`) | A program that only goes to the tray, opened by hand, turns it for the full ten seconds. None is on this laptop; tried with a stand-in | Five seconds would do as well: the slowest here took 4.6 |
| 3 | `StartupNotify=false` in a launcher is not looked at. Right so: Visual Studio Code says it, and does open a window | None |

Not proved: real cursor planes, two real screens of different scale, a real game or video call, Quick settings' tiles one by one, drag and drop of a program's data.
