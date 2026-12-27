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

# What was done (plug-ins 0.5.48, kite-wayfire +kite5; tests/film/away.py unless said otherwise)
The scenes were also run against 0.5.47 and +kite5 as they were audited: `on_a_screen_or_not` failed 20 checks and then ended the session, `pop_outs` 2 (all it could ask), `closed_in_a_card` 6. `page_buttons` cannot be compared: the buttons were at the
other end of the bar.

| | Done | Scene |
|---|---|---|
| 1 | Patch 39: `move_to_workspace()` returns without a screen; `fullscreen_request()` only notes it for a window that is on none. Gone through: every use of a window's output in Wayfire and in our plug-ins. One more was open: `take_snapshot()` (the plug-in view-shot, which KiteOS does not load). The rest asks first, or runs on a signal of the window's own screen | `on_a_screen_or_not`; `hostile`, `away_crowd` and `crowd` have windows that are away, full screen or maximised from the first commit, with dialogs, their programs in and out of the full screen, other screens, desktops and grid slots |
| 2 | (a) and (b) as suggested. A window that leaves the full screen while it is away has its place and size from before when it is back, also when it draws nothing meanwhile, as Brave (found on the desk) | `on_a_screen_or_not`, 13 ways over IPC and all of the program's |
| 3 | The app's own window is kept: the one that was expected, or named by `keep {"view_id"}`, or that came while there was none. App ids go on as the key, so the shell need not change | `pop_outs`, `away-rules.cpp` |
| 4 | kite-peek and kite-switcher lose a window that has no screen any more as one that closes; kite-peek makes no tile for one. kite-hang had it; kite-overview looks at the screen's windows anew; kite-animate and the grid's movement end with the screen; nobody else waits for "unmapped" with a window in hand but kite-phone-frames, which is about its surface | `closed_in_a_card` |
| 5 | Wayfire says on the core that a parent has changed; such a window is marked as away. `bring` and unloading take any window without a screen, and `bring` answers with an error if there is none afterwards. A dialog whose window *ends* is shown, as before | `on_a_screen_or_not` |
| 6 | Nothing dependable exists (below) | |
| 7 | The page's menus are closed, and the key goes when the page has the keyboard back (looked at every 20 ms, half a second at most) | `page_buttons` |
| 8 | Greyed and without effect while a question is open over the page, whoever's it is | `page_buttons`, at 700 and 360 px |
| 9 | **It does ask:** Brave asks for its window with a token that no click has made (xdg-activation), and Wayfire dropped that. Patch 39 passes it on, and `kite-away/list` says `asks` | `away`; Brave's `alert()` on the desk |
| 10 | Compared first | `pop_outs` |
| The wait | 100 ms at most | `away-rules.cpp` |

Runs with all of it: every film at 125 % (one check of `snapped` failed once while the packages were built beside it, and not in four more runs), the sanitiser over the scenes above, `away_crowd` eight times, `hostile` and `crowd` six seeds each: nothing. Brave 159 on the desk: full
screen, Alt+F4, out of it after 9 s (stays away, back at its old place); a pop-out closes and the app's own window is put away; `alert()` while away says `asks`; Back and Reload in a window 360 px wide.

**6, pages that take all keys.** Looked for: a key that Chromium takes before the page (in an app's window none was found: F5, Shift+F5, Ctrl+F5, Ctrl+R, Alt+Left and the browser keys all went to the page first, which kept them; tried with Brave 159), the mouse's Back button (a page can take it as well, there is none for Reload, and it would need the pointer inside the page), a request over D-Bus or on the command line (we know
of none for a window that is open), the debugging pipe (refused on the person's own profile since Chromium 136). So a page that takes all keys keeps these two. "Its own" profiles have the pipe; that would be the shell's to use.


# Second look (the same evening, a6703752, by the auditor)
**It can be released.** Nothing critical, high or medium is left; four small ones are new (11 to 14). First a desk was started from the unpacked packages (they are the packages: compared file by file): it comes up, and Brave runs in it.
My scenes were run against the Wayfire with this patch 39 and these plug-ins; what was the real Brave 159 the first time was the real Brave again.

| | |
|---|---|
| 1, the session ends | **holds**: `c_expected`, `c_child`, `a_dialog_fullscreen`, and at random |
| 2, comes up by itself | **holds**. Brave: full screen, Alt+F4, out of it after 9 s: stays away, back at its old place and size; F11 in and out after that, and full screen kept over away and back. X11 too |
| 3, pop-outs | **holds** in Brave. Two windows the person opened: the first is the app's own and goes away, the second closes, in whatever order. The own one ended, the second left: it closes, and the next one opened is the own |
| 4, the taskbar's pop-up | **holds**, close button and middle click |
| 5, a lost window | **holds**: listed, brought, back when the plug-in goes |
| 6, pages that take all keys | stays, for the reasons given |
| 7, a menu open | **holds**, Brave and puppet: menu closed, page reloaded, once |
| 8, a question open | **holds**: greyed, no key; also when it comes while Back is held down |
| 9, `alert()` while away | **holds**: `asks`, once however often the page asks (300 requests: one event), nobody disturbed. But see 11 |
| 10, large ids | **holds** |

## New, all small
| | What | Cause and mend |
|---|---|---|
| 11, low | **Asked in the first three seconds, it is forgotten**: a page that calls `alert()` 2 s after it went away (as "your session has ended" may, when it is started away at sign-in) stands still, and `asks` stays false. Seen with Brave, and `[k_asks]` | kite-away.cpp, `on_attention`: too early is dropped. Remember it, and look once more after the three seconds; or drop it only for a window that was expected, never for one that was put |
| 12, low | A dialog that is full screen *from its first commit* while its window is away is **1 x 1 pixel**, also when it is back, until its program leaves the full screen. One that asks later says full screen in its own size. (Before, this ended the session.) `[n_question]`, `[k_full]` | Patch 39's early return in `fullscreen_request()` leaves a window without a size: give it the active screen's. In `place()`, ask for the full screen for dialogs that have it noted |
| 13, low | An away window put on a screen by `window-rules/configure-view` with `output_id` is back, but full screen or maximised in the *old* screen's size. Nothing of KiteOS does that | `on_screen` could call `place()` on the next idle |
| 14, low | A question that gets its window only after it is there (`set_parent` later), or loses it: Back and Reload work rightly, but what is drawn may lag until the bar is drawn again | kite-decor.cpp, `question_changed`: listen to `view_parent_changed_signal` on the core as well |

## What was attacked and held
- **Full screen only noted** `[k_full]`: from maximised, from snapped (and then to where it began), in and out six times while away; on a 640 x 480 screen that has gone when it is brought; on a turned screen; turned back meanwhile. Whole and on the screen each time.
- **Random use with up to four screens** `[k_rand]`: 40 rounds a seed, windows and dialogs that change parents, full screen, maximised, turned screens, close with keep. After each round every open window is either in `kite-away/list` and on no screen, or on one and in the taskbar. 34 seeds, 15 of them with the
  sanitiser: never neither, never both, nothing lost (1,386 windows found away in those 15). What it did find is 12 and 13; a full-screen window in the size of another screen came up without kite-away too, less often (2 of 16 seeds).
- **The left of the bar** `[k_bar]`: mouse, finger and pen; the first and the last pixel; the resize edges outside it, also above Back and at the corner; a pull from beside the buttons moves; a double click beside them maximises, on Back goes back twice; maximised, the screen's very corner is Back;
  360, 260 and 200 px wide. Phone windows: their one Back, no key, and nothing where Reload would be. Languages from right to left: the bar is drawn the same in all.
- **Sanitiser, own seeds:** crowd 71 to 76, a minute each; hostile 15 seeds; away_crowd; all scenes named here; the new scenes of away.py: nothing.
- **Ordinary windows:** windows_move, dialog_closes, task_view, task_view_lives, cards, snapped, slow_answer, minimised_video, copies_wait, seen_again, picked: 123 checks, none failed. Wayfire, ms of processor / wake-ups a second, v2026.12.24 and now: idle 1.3 / 3 and 0.7 / 3; a page that
  moves 49 / 120 and 57 / 119; minimised 0 / 0 and 0 / 0; seen again 67 / 117 and 75 / 117. The wake-ups are the same; the milliseconds follow Brave's own (155 and 178, 211 and 223), and lay the other way round in part of the first look.

What only hardware shows is as listed under "Not proved".

# What was done about 11 to 14 (plug-ins 0.5.49, tests/film/away.py)
| | Done | Scene |
|---|---|---|
| 11 | A window that was *put* away is heard from the first moment. One that was *expected* after half a second: Brave asks for every new window as it makes it, twice, before its first picture (seen in its protocol log), and that is not meant | `away`, `away-rules.cpp` |
| 12 | Full screen while away is the active screen's size, and maximised the work area's when it is left. Dialogs that have it noted are asked to fill the screen when their window is back | `on_a_screen_or_not` |
| 13 | Put on a screen by somebody else, a full-screen or maximised window is asked to fill that one, on the next idle | `on_a_screen_or_not` |
| 14 | The bar listens to changes of parents too, and is drawn anew only when "asks" is no longer as it was drawn | `page_buttons` |

The same scenes against 0.5.48 fail six checks, at least one for each.

# From the shell's side (audit-25-webapps.md, finding 1; the same 0.5.49)
- **An away window came up by itself** when its page called `alert()` more than three seconds after it had been mapped: Brave's request for the focus was carried out then. No request of a program brings a window any more; it `asks`.
- **A site's question for a permission gave no sign.** It is not a pop-up of the protocol but a part of the window (a subsurface): `popup` tells of both, by whether it takes clicks. Seen with Brave: notifications and location, away and brought.
- Beside that: a real pop-up of a window that is away was closed by Wayfire (it had no screen to be on). It stays open now, is not drawn, and goes and comes with its window. Menus, which take the keyboard, are closed as before. Scene `away`.

Runs of 0.5.49: the sanitiser over `away`, `on_a_screen_or_not`, `page_buttons`, `pop_outs`, `closed_in_a_card`, `away_screens`, the menus' scenes, `away_crowd` three times, `hostile` and `crowd`: nothing. At 125 % fifteen films of ordinary windows, menus and screens: none failed. A desk from the unpacked packages, with Brave: right.
