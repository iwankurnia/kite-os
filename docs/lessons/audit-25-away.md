# Audit of kite-away, "suspended", Back and Reload (27 December 2026, for 2026.12.25)

Audited: 01ffff3e (plug-ins 0.5.47, kite-wayfire +kite5), by somebody who had not built it. No product code was changed.
Used: films with scenes of its own, normal build and address sanitiser; the crowd with put, bring, close, keep, expect, full screen, other screens and the plug-in unloaded at random; the real Brave 159 on a private desk.
The scenes are on the owner's laptop, `kite-os-wt/film/audit-away/repo/compositor/kite-wayfire/tests/film/audit.py` (names in brackets below); take over what is wanted.

## To mend before the release
| | What | How to see it | Cause | Mend |
|---|---|---|---|---|
| **1, critical** | **The session ends** (SIGSEGV) when (a) an *expected* window is full screen from its first commit, or (b) a dialog whose window is away calls `set_fullscreen` or `unset_fullscreen`, at its start or later. Any program can do (b) | `[c_expected]`, `[c_child]`, `[a_dialog_fullscreen]`: every time | Wayfire's `move_to_workspace()`, src/core/window-manager.cpp:194, uses `view->get_output()` without a look. (a): `set_geometry()` in `fullscreen_request()` maps the window at once, and kite-away has taken it off its screen (kite-away.cpp:331) when the next line asks where it is. (b): patch 31's rule finds no screen for the dialog | In patch 39: return when there is no output. Tried on a private build: the three scenes hold, and so does the crowd (5 seeds of 45 s; 4 of 60 s with the sanitiser) |
| **2, high** | **A window that is away comes up by itself, takes the keyboard, and then cannot be closed.** Brave: a video or page in full screen, Alt+F4 with `keep`, the page leaves full screen: the window stands over the person's work. It is in the taskbar *and* in `kite-away/list`. Closing it does nothing, put does nothing; only `bring` or `kite-away/close` ends that. X11 the same | Brave on the desk (fs.html: full screen, closed, out of it after 9 s); `[a_fullscreen]`, `[e_x11]` | `fullscreen_request()`, window-manager.cpp:255, takes a window without a screen to the active one (`move_view_to_output`), and MARK stays: `closing()` says NOTHING, `put()` returns at kite-away.cpp:186. `window-rules/configure-view` with `output_id` does the same `[d_wm]` | (a) A window that has MARK, or no screen while mapped: only note `pending().fullscreen`; `place()` acts on it when it is back. (b) As a net: in `view_set_output_signal`, a MARKed window that has got a screen from anybody else is not away any more (take MARK off, tell the watchers) |
| **3, high** | **A site's pop-out windows are put away too.** `window.open(..., 'popup')` in a Brave app gives a window with the *same app id*. With `keep` its close button hides it: compose windows, calls, sign-in pages pile up unseen, go on running, and the page that opened them never hears that they were closed | Brave on the desk: POP, then close: "AWAY", beside the app's own window | `on_close`, kite-away.cpp:382, goes by the app id alone | Keep one window: put it away only if no other window of that app id is open or away, else close it. Or `keep` by view id, which the shell knows |
| **4, high** | **Closing a kept app in the taskbar's pop-up makes every other window vanish**, while the pointer rests there: the tile stays, and the pop-up "peeks" at a window that is nowhere. A click on that tile does nothing at all (`focus_raise_view()` with a window without a screen, kite-peek.cpp:1058) | `[d_peek]`, close button and middle click, every time | kite-peek.cpp:1209 lets go of a tile only when its window is unmapped | Do the same on `view_set_output_signal` without an output (or `going_signal`), and end the peek |

## Smaller
| | What | Cause and mend |
|---|---|---|
| 5, medium | **A lost window.** A dialog of a window that is away becomes a window of its own (`set_parent(NULL)`): it is on no screen, not in `list`; `bring` answers "ok" and does nothing; it does not come back when its old window does, nor when the plug-in is unloaded. `[a_orphan]`, `[h_lost]`. (Does its old window *end*, the dialog is shown: right.) Not seen with Brave | toplevel-view.cpp, `set_toplevel_parent()`: no output, so in no set of windows. On `view_parent_changed_signal`, mark it as away; `bring()` and `fini()` should take any mapped window without a screen, and `bring()` should say when it could not |
| 6, medium | **Back and Reload do nothing in a page that takes all keys** (`preventDefault` on keydown: games, remote desktops, terminals). Brave gives an app's page its keys first: the page saw BrowserBack and BrowserRefresh, nothing happened | A key is all a title bar can send. Say so in the app's page; for "Its own" profiles the pipe could do it |
| 7, low | With one of the page's menus open, Reload does nothing, and the menu stays | kite-app-key.hpp:27: the keyboard is a popup's, no toplevel. Close the menus of that window first, or accept a popup of the target |
| 8, low | With a question of another program open over the page (a file chooser), the key goes to the question | kite-app-key.hpp:28 takes the whole family; right for the edge swipe, not for these two buttons |
| 9, low | A page's `alert()` while it is away stops the page, and nobody hears of it: no messages until the app is opened (the question is there then). Brave does not ask for the focus | Nothing in the compositor; a sentence in the design |
| 10, low | `view_id` 2^32 + N means window N | kite-away.cpp:109: compare before `get<uint32_t>()` |

## Restoring a window: what the wait costs
From the request until the window begins to show (a line of its own in `awake()`, six times each):

| | Laptop | One core shared with three busy loops |
|---|---|---|
| Brave, still page | 15 to 52 ms | 22 to 68 ms |
| Files | 35 to 84 ms | **159 to 214 ms** |

So on a slow computer GTK windows use up the whole 200 ms, and are shown with their old picture anyway: the wait buys nothing there and is felt. Suggested: 100 ms at most; look at it on the Chromebook. In that time the window has the keyboard and the pointer and cannot be seen.

## What held
- **Grabs:** put away while it is moved, resized, or another one is moved; pointer, keyboard and the next grab are right. Task view (open, opening, a card closed), Alt+Tab, `[b_*]`, `[d_switch]`.
- **State:** always on top, on every desktop, minimised before or during, maximised from the first commit, brought back behind the lock screen (not seen; the lock keeps the keyboard), brought back in the dark. A maximise asked for while away is ignored, and answered.
- **Expect:** two at once: the first alone; maximised at the start; X11; no frame and no focus. Brave begun cold on a core shared with four busy loops, three times: stays away.
- **Unloading** at 14 moments (fading, waking, Task view open, window ending): every window is back. SIGTERM with windows away, fading and waking: clean, with the sanitiser too.
- **Sanitiser, what the builder had not run:** lock_page_dies, dark_screen, field_kinds, x_draws_once and all of ends.py: 93 checks, nothing. Also my scenes, away_crowd three times, the crowd (with mend 1).
- **Memory:** 2,000 times put and brought: 130 MB from the second look on, 105 at the end; 600 expected windows: 104 MB throughout.
- **Sharing:** KiteOS shares whole screens only (kite-share-picker), so no window is cast that nobody sees.
- **IPC:** wrong kinds, missing fields, lists for objects, 1e308 seconds, ids of 60,000 letters: refused or harmless. Whoever reaches Wayfire's socket may call it, as with everything there.
- **Back and Reload:** mouse, finger, pen, with another window in front before; double click; pulled off; 360 and 240 px wide; "Reload app?" and "Leave app?" are asked. Phone windows' Back is code that was not touched (by reading).
- **Before and after** (v2026.12.24's packages, desk, ms of processor a second / wake-ups a second of Wayfire): idle 1.3 / 3 and 1.3 / 3; a page that moves 67 / 129 and 43 / 121; minimised 0 / 0 and 0 / 0; seen again 49 / 121 and 55 / 135. No difference beyond the noise of a shared laptop.

## Not proved
A drag of a program's own data (drag and drop) from a window that is put away; real kite-phone windows; two real screens; picture-in-picture, a call and a game in a minimised window (the builder's stand-ins only); screen reader and input methods with Back and Reload (by reading: the key goes past an input method's grab); GTK 4's and Chromium 160's first picture on a real slow chip.
Whether Brave ever *starts* an app in full screen (1a) was not seen; 1b needs only a program that does it.
Back and Reload have moved to the left since (39b63319): the places of the buttons have to be looked at again there, what they do does not.
