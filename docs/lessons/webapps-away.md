# Web apps that share Brave, the compositor's half (branch claude/webapps-away, 27 December 2026)

New: plug-in **kite-away** (0.5.47), patch 39 of **kite-wayfire** (+kite5), small parts of kite-animate, kite-place, kite-hang and kite-preview; one line in kite-shell-config. The interface is in docs/WEBAPPS-SHARED.md, how it is
made in compositor/kite-wayfire/README.md. Filmed (tests/film/away.py), with the address sanitiser, and tried on a desk with the real Brave 159.1.101.68.

| Point | State |
|---|---|
| Expected: never seen, not one frame, no movement, no taskbar button, no focus | done. Film `away`: nothing at all is painted. Brave on the desk, running already or started for it: the same |
| Not in Task view, Alt+Tab, previews, taskbar; no focus, no input | done, by being on no screen at all: nobody has to leave it out. Not a minimised window with a mark, which every plug-in and every new one would have to know |
| Put away and back: place, size, maximised, full screen, dialogs, desktops that came or went, another screen, a turned one, the lock screen | done. `away`, `away_screens` |
| Closing with `keep`: title bar, taskbar, Alt+F4, Task view, Alt+Tab, IPC | done, asked in one place in Wayfire (patch 39). Title bar and Alt+F4 tried with Brave |
| A program that does not answer while its window is away | no question, no veil; marked when it is back (Brave stopped with SIGSTOP) |
| "Suspended" for windows nobody sees | done for minimised and away ones, in the plug-in and not as a patch: it needs nothing of Wayfire's insides, and has to work with kite-animate. **Not for windows on another desktop:** they get no turns to draw anyway, and a swipe shows them before anybody could ask |
| No old picture when it comes back | done, and better than before: below |
| Previews and Task view | keep the last picture of a minimised window, as in Windows |

## What was learnt
- **Brave 159 is told and does not hide the page.** It answers the state, `visibilityState` stays "visible". Chromium's source: the state reached only the frame source until 159; from **160** on "WaylandWindowOcclusion" (on by default) makes
  it, or three seconds without a turn to draw, hide the page. So design point 5 comes true with the Brave made from Chromium 160, without a change of ours. GTK 4.18 hears it today (`GtkWindow:suspended`).
- **Until then it saves nothing in Brave.** Processor time of a page that moves 400 circles (desk, software of the laptop, % of one core, Brave / Wayfire): seen 24 to 31 / 5 to 6; minimised before this work 0.5 / 0; minimised now 0.7 / 0; away 1.1 / 0.
  No turn to draw already stops the drawing. What goes on is what the page does by timers: a script that never rests took 80 to 100 before, 90 now. That is what Chromium 160 will cut down.
- What goes on in a minimised Brave window (10 s and more each): sound (its clock runs on), a download (the same rate), messages from the server (0 to 1 ms), timers at full speed, recording of a canvas and a tone (as many bytes as when it is seen;
  this stands for a call: a real WebRTC connection found no address in the desk, which has no network). **All of it has to be looked at again with Chromium 160**, where the page is hidden: timers once a second, after five minutes once a minute.
- **Brave keeps up to three finished pictures from before it was minimised** and hands them in one a turn: one saw 50 to 60 ms of old picture whenever a window came back, in every release until now. Measured by a page that draws the time in black and
  white squares, read back at each commit (`-DKITE_REST_TRACE`). Given its turns at once, all three are through in 2 to 5 ms, and the new one is there 10 to 26 ms after the window was asked for; the movement begins then. A window that draws nothing
  new is shown 60 ms after it has answered, one that does not answer after 100 ms (200 before the audit: a slow computer used all of it and gained nothing).
- The first to hear of a mapped window is a listener on the window itself, before those on its screen and on the core. Taken off its screen there, it does not exist for the rest.
- A window has to lose its output **before** it leaves the scene graph: a node outside the scene cannot tell the seat that the keyboard has to go elsewhere (its dialog kept it).
- `OpenGL::render_texture` multiplies the colour by its alpha once more: a fading picture is `vec4(1, 1, 1, alpha)`, not `vec4(alpha)`. kite-preview faded too dark for that; mended.
- `list-views` said 4294967295 for "no screen", never -1. Mended in patch 39.
- pywayland: a manager object that nobody holds is collected, and its events with it. Tests: hold it.
- Wayfire loads a plug-in into a running session when the list changes. An update would so have put the new plug-in beside the old Wayfire: windows away, but in the taskbar. Patch 39 leaves a mark on the core; without it kite-away offers no
  methods until the next sign-in.

## After the audit (0.5.48)
docs/lessons/audit-25-away.md says finding by finding what was done. Learnt from it:
- **Being on no screen is a state Wayfire hardly knew.** Everything that asks "where is it?" after something that may map a window, or that takes "no screen" for "not yet on one", is a trap: the first ended the session, the second (full screen) brought the window up by itself. A state like this needs one place that says whether it is so (`on_screen`), beside the ones that make it so.
- An app id is an app's, not a window's: a page's pop-outs have it too.
- "Unmapped" is not the only way for a window to be gone. Whoever holds a window in a list also has to hear of `view_set_output` without a screen.
- Brave asks for attention for an `alert()` with an activation token without a seat. Wayfire refuses that, rightly, and told nobody.

## Costs
Nothing runs. One timer for a second when a window is minimised or put away; one of at most 100 ms when it is back. A static window comes back 60 ms later than before.

## Not done, and what only real hardware or the next Brave shows
- A Brave from Chromium 160 or later was not tried: is the first new picture whole, or empty for a moment? `NOTHING` and `AT_MOST` in `fresh_t` are the numbers to change; the page is tests/film/age.html.
- The Chromebook (N4020): whether 100 ms are enough for Brave there; it is shown with its old picture otherwise, as ever.
- A real call and real push messages while the window is away.
- A page that asks "Leave site?" when it is really closed does so unseen; the shell has to bring it back (docs/WEBAPPS-SHARED.md).
