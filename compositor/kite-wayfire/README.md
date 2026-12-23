# kite-wayfire: KiteOS's own Wayfire plug-ins

Built against Debian 13's Wayfire 0.9 (`wayfire-dev`) and packaged as
`kite-wayfire-plugins` by `scripts/build-compositor.sh [OUT_DIR]` (run as root
on Debian 13, as build.sh's container does). The package Depends on
`wayfire (>= 0.9.0), wayfire (<< 0.10~)`: a plug-in only loads into the
Wayfire ABI it was built for, so a Wayfire update past 0.9 needs a rebuild
(and a look at the API).

## Task view like GNOME's overview (0.5.40, owner 2026-12-22)

Owner: "please do research how gnome task viewer look and behave, please implement the same to our task viewer". What GNOME
does and what KiteOS takes from it: `docs/notes/gnome-task-view.md`. `kite-overview` is new and takes the place of Wayfire's
`scale` and of `kite-scale-titles` (gone; its history is in git): see "kite-overview" below.

## A dot for the pen (0.5.38, owner 2026-12-19)

Owner: "make pen cursor become dot instead of mouse cursor ... I mean everywhere". `kite-pen-dot`: while a pen is in use
the pointer is a dot 6 px across (dark, with a 1 px light ring, so it shows on white pages and dark windows; the eraser end
a ring 10 px across, open in the middle), in every app and on the desktop. When the pen leaves the screen
the dot goes and nothing is drawn; the first mouse or touchpad event brings the normal pointer back, the app's own included
(an I-beam over text). Fingers change nothing (Wayfire hides the pointer for them as before).

- **The dot is the cursor's own picture** (`wlr_cursor_set_buffer`), not something drawn in the scene: it moves with the
  cursor the pen moves, on the hardware cursor plane where there is one, and the compositor draws and damages nothing for
  it. The picture is made once per screen scale, sized so that the screen shows it pixel for pixel (wlroots turns a buffer
  of N pixels at scale S into int(N / S) logical pixels): at 125 % a 10 x 10 buffer, the dot 8 pixels across, sharp.
- **Nothing can put the arrow back:** the plug-in holds one of Wayfire's cursor-hiding references while the pen is in use.
  Wayfire 0.9 then refuses every other picture (`cursor.cpp` checks `hide_ref_counter` in both `set_cursor`s): an app's
  `wl_pointer.set_cursor`, the tablet protocol's `set_cursor` that GTK and Brave send for a pen (`tablet.cpp` passes it on as
  a pointer request), Wayfire's own "crosshair" at proximity in, a plug-in's resize arrows. References are counted, so
  Wayfire's own hiding for touch is undisturbed (it takes the dot off; the next pen event puts it back).
- **The pointer comes back right:** Wayfire gives the pointer its focus back when the pen leaves, so the surface under the
  resting cursor would get an enter (a hover where the pen was) and ask for a cursor picture that is refused; the mouse
  would then come back as a plain arrow over a text field. A shield as kite-touch's (an input-only node that answers
  `find_node_at` for the cursor's exact position only) goes up at proximity out, before Wayfire looks; the first mouse or
  touchpad event takes it down with a look, and the app gets a fresh enter and sets its own cursor. The pen coming back
  takes it down too (it stops answering before Wayfire looks for the pen's surface, and leaves the scene after the event).
  It stands aside while a finger's touch-down is dispatched and during kite-touch's `find_node_under()`.
- A tablet's puck or lens counts as a mouse. `[kite-pen-dot] enabled = false` turns it off at once (no UI).
- Order: `kite-shell-config` lists it after kite-touch and kite-edge, before kite-hang (`OWN_ADDONS`).
- Rules and picture in `src/kite-pen-dot-state.hpp`, checked by `tests/pen-dot.cpp` (`meson test`): the hiding reference
  stays balanced over 200 random event sequences, the shield's timing, the picture never resampled at ten scales, round,
  premultiplied, with a clear border.

Battery: no timer, no polling, nothing composited: a pen event costs a few comparisons and a look-up of the screen under
the pen, a mouse or touchpad event one comparison, and the picture is copied to the graphics chip only when it changes
(pen and eraser, a new scale). Nothing at all without a pen.

**The pen in Task view (0.5.41, 2026-12-23).** Wayfire 0.9 hands a pen's tip to apps only (`tablet.cpp`, `handle_tip`: nothing
happens without a surface under it that takes tablets), so in Task view, which the compositor draws, the dot showed but a tap
did nothing. `kite-overview` now takes the tip itself, through the same three functions as a finger (`taken_down`,
`taken_motion`, `taken_up`): a tap opens a window, a sideways pull changes the desktop, touch and hold picks a window up.
The other things the compositor draws take the pen too: see the next section.

Checked in a headless Wayfire 0.9 at 125 % with Wayfire's `stipc` test pen (a real `WLR_TABLET_TOOL_TYPE_PEN` through the
same `wlr_cursor` signals) and a GTK 3 text entry, photographed with grim after each step: I-beam with the mouse, the dot
near, moving and writing (GTK's own tablet cursor refused), nothing after proximity out, GTK's I-beam back at the first
mouse motion, the dot on the bare desktop, hidden by a finger and back with the pen, unloaded and loaded again with the
dot showing (no crash, the arrow back), switched off and on in the config. **Not tried with a real pen, the eraser end
(stipc has only a pen), Brave, XWayland apps, or a second screen at another scale.**

## The pen on title bars, Alt+Tab's card and the previews (2026-12-23)

`tablet.cpp`'s limit (the tip is for apps only) also held for what else the compositor draws: only the dot showed there and a tap
did nothing. Now `src/kite-pen.hpp`, one mechanism, serves the three plug-ins:

- **kite-decor:** tap minimise, maximise, close and a phone window's buttons; tap a bar to bring its window up; double tap to
  maximise; pull the bar to move (with the snapping at the screen's edges, off a maximised window, and to another screen); resize by
  the frame. A window follows from the place where the pen took it.
- **kite-switcher:** tap a window to go to it, tap off the card to close it. On the lift, and only when it lifts on what it was
  pressed on.
- **kite-peek:** pointing at the card lights a tile, shows its close button, peeks and keeps the card open, as with the mouse; tap
  to go there or to close; a tap elsewhere closes the card. The taskbar opens the previews for a pen resting on a button already
  (`from_touch` in taskbar.py leaves out fingers only), but the card then went before the pen could reach it.

How it works:

- **Who takes the tip:** each plug-in owns a `pen_t`, which listens after Wayfire has handled an event (the cursor is then at the
  pen) and asks what lies under a tip that lands. A plug-in takes only its own node. The topmost node is one plug-in's or an app's, so
  nothing answers twice: Task view's node and the lock screen are over these. Events are never changed or held back, so apps hear
  what they heard before.
- **Move and resize** are Wayfire's plug-ins'. They put a node of their own over the screen for the pointer's input, but with a pen
  near the pointer is switched off; `drag_t` hands the pen's movements and lift to that node, and takes it off core at once: left
  there, the resize plug-in went on resizing after the lift, and read a window that had closed (a crash). For a move, the place
  where the window is held comes from the pen (the move plug-in only knows the last mouse press or touch), through Wayfire's shared
  drag helper.
- **Awkward cases:** a pen out of reach without a lift presses nothing and drops the window where it is; a finger that lands in the
  middle does the same (the move plug-in would follow the finger), also between the press and the pull; with a finger on the screen first, a bar leaves the pen alone; a
  second pen takes over from the first; a puck or lens is a mouse and is not handled.
- **A finger's resize while a pen is near** never ended in Debian's Wayfire: the window then followed the pen, down to 9 px wide,
  and took the session with it when it closed. Mended in Wayfire (`patches/wayfire` 04 and 06), for apps' own edges too. For a
  Wayfire without them, kite-decor's frame starts no resize for a finger while any tool is near (`near_t`: pens, erasers and pucks,
  as each of them keeps the pointer switched off); an app's own edge has no such guard there.
- **A button pressed on a bar acts only when it is let go on that bar:** not when the lock screen or Task view has come over it
  meanwhile (`covered`, for the pen and the mouse; Wayfire ends a finger's press itself).
- **Alt+Tab's card hands the pointer's focus on** before it lets go of the input (`idle_node`): with a pen near core kept the card's node,
  and used it after its screen was unplugged or the plug-in unloaded.
- **Not covered:** the pen shows no hover fill on a caption button before it is pressed.

**An app's own title bar** (GTK's, so most KiteOS apps). There the tip is the app's, and the app asks to be moved or resized
(`xdg_toplevel.move`, `.resize`) with the serial of the press. Wayfire 0.9 takes only the last serial of a mouse button or a finger
(`xdg-toplevel-view.cpp`, `last_press_release_serial`), so the pen moved nothing. kite-decor answers such a request itself:

- **Who may:** only the window the pen's tip is down on, while it is down (that window's requests are listened to from the landing to the
  lift, no other's), only with a serial that its client was given for this very tip (`serials_t`), and once per tip. Everything else is
  left to Wayfire, which refuses it as before.
- **The app's tip ends properly:** it hears `up` and then `proximity_out` when the window starts to move (`end_for_app`), through
  Wayfire's own handling of a lift. Only taking the surface away would leave wlroots with a tip that is down, and the next tap would not
  reach any app.
- From there on it is the same as pulling kite-decor's bar: lift, pen lost, a finger landing, the window closing.
- Not for X11 apps (they name no serial).

Rules in `src/kite-pen-rules.hpp`, checked by `tests/pen-rules.cpp`. Battery: no timer, nothing without a pen; with one, a
comparison or two per event (kite-switcher and kite-peek listen only while their card is up), one look at what lies under the tip when it lands,
and one per movement over the previews' card.

**A finger's first pull after the mouse (2026-12-24).** After the mouse had been used, the first pull or tap of a finger on a
kite-decor bar did nothing, wherever the mouse was: kite-decor puts the cursor under the finger, so the mouse was on the bar for a
moment, and kite-touch takes it away again once the finger has landed; that leave undid the finger's press. The mouse's events now count for
nothing while a finger is on the frame (`fingered`). A finger that a swipe from the screen's edge has taken presses nothing any more:
a swipe in from the right that began on a maximised window's close button closed the window (`on_finger_moved`, connected only
while a finger is on the frame).

**A finger on Alt+Tab's card and the previews (2026-12-24).** Taps do what a click does: go to a window, close it with its X, close
the card from anywhere else. They count on the lift, on what the finger was put on, and only for the first finger (`kite-finger.hpp`). A tile
is lit only while the finger is on it, and a finger does not peek. After an X the previews stay 3 s (`FINGER_STAY_MS`; a one-shot
timer), as nothing points at them to keep them.

**A window pulled off hangs by its title bar (2026-12-24).** Wayfire holds a dragged window by a share of its box, shadow and all;
one restored in the middle of the pull is smaller and has a shadow, so it hung up to 48 px too low. `kite-place` (`keep_hanging`)
sets that share anew when the window gets its new size: the same distance from the top, the same share of the width. It is kept in
the drag's own transformer, which everybody reads.

**A pen's next tap is not lost** after something came over the app it was pressed on (Alt+Tab, minimised, an app that died):
`patches/wayfire/09-pen-lift-owed.patch`.

