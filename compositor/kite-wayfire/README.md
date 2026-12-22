# kite-wayfire: KiteOS's own Wayfire plug-ins

Built against Debian 13's Wayfire 0.9 (`wayfire-dev`) and packaged as
`kite-wayfire-plugins` by `scripts/build-compositor.sh [OUT_DIR]` (run as root
on Debian 13, as build.sh's container does). The package Depends on
`wayfire (>= 0.9.0), wayfire (<< 0.10~)`: a plug-in only loads into the
Wayfire ABI it was built for, so a Wayfire update past 0.9 needs a rebuild
(and a look at the API).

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

Checked in a headless Wayfire 0.9 at 125 % with Wayfire's `stipc` test pen (a real `WLR_TABLET_TOOL_TYPE_PEN` through the
same `wlr_cursor` signals) and a GTK 3 text entry, photographed with grim after each step: I-beam with the mouse, the dot
near, moving and writing (GTK's own tablet cursor refused), nothing after proximity out, GTK's I-beam back at the first
mouse motion, the dot on the bare desktop, hidden by a finger and back with the pen, unloaded and loaded again with the
dot showing (no crash, the arrow back), switched off and on in the config. **Not tried with a real pen, the eraser end
(stipc has only a pen), Brave, XWayland apps, or a second screen at another scale.**

## Only what changed is copied (0.5.36, 2026-12-17)

`kite-damage`: an app that draws into shared memory reports which part of its window changed, and wlroots copies just that
part to the graphics chip while nobody else holds the window's texture. Wayfire 0.9 holds it (`surface_state_t::merge_state`)
without counting itself in `n_ignore_locks`, as wlroots' own scene graph does, so every commit copied the whole window. The
plug-in sets that count before each commit, when the only holders are the surface and one other, Wayfire's node
(`kite-damage-rule.hpp`, checked by `tests/damage-rule.cpp`); with anyone more, or another size or format, wlroots makes a
new texture as before.

It was visible: SWT (DBeaver) paints outside the part it reports, so rows, tabs and buttons went blank under the pointer;
a compositor that copies only the reported part never shows it. Battery: one comparison per commit, less copied; the
compositor's processor time went from 2.57 to 1.42 s over 20 s of moving the pointer over DBeaver (1920 x 1080, scale 1.25).
Can go once Wayfire marks its own lock.

## KiteOS's title bar for Qt apps (0.5.35, 2026-12-17)

Qt asks for no decoration mode (xdg-decoration `unset_mode`), so Wayfire answered with `preferred_decoration_mode`, "client",
and every Qt app drew its own small bar, learning it late enough to squeeze it into dialogs of a fixed size. `kite-decor`
(`undecided_t`) answers "server" to a window that leaves the choice open; one that asks for a mode keeps it. A Qt pop-up no
click opened becomes an ordinary window and would get a bar too: kite-qt-style makes those frameless. `kite-decor` now needs
`xdg-shell-protocol.h`, made with wayland-scanner as for `kite-hang`.

The title is semi-bold in the middle of the bar (it was on the left), as KiteOS's and GTK's own. The bar's colour is the
window's own, in front and behind: `kite-shell-config look` sends it with the accent.

## Sharp app icons in the switcher and the peek (0.5.34, 2026-12-16)

`find_icon_file` took the smallest PNG an app has (16 px, stretched on a scaled screen); it now takes the smallest
with enough pixels, else the largest. Icons are drawn on whole device pixels, and a web app's own picture gives way
to the KiteOS theme's drawing of the same name, as in the shell (kiteshell/appicon.py).

## No frame on a maximised window's edges (0.5.34, 2026-12-16)

`kite-decor` keeps its 1 px frame only on the edges a window is not tiled to (`border_on`): none when maximised, only
towards the middle of the screen when snapped. The line is see-through (8 % white, 10 % black), and the margin left for
it on a maximised window showed the window behind all round. The margins and the drawing both go by the toplevel's
`tiled_edges`, as they did for full screen. A floating window is as it was.

## Phone windows keep drawing under their own picture (0.5.32, 2026-12-13)

`kite-phone-keys` sends a KiteOS Phone window (`kite-phone-window`) its frame
callbacks 16 ms after each commit of its own surface (`kite-phone-frames.hpp`).
The phone's picture is an opaque waylandsink subsurface covering the whole
GTK window, so with `enable_opaque_region_damage_optimizations` (2.1.36)
Wayfire counted the window as covered and stopped its frame callbacks; GTK 3
then never applied a new size (the phone's display did not follow a resize)
and Edit keys... never appeared. Battery: nothing while the window's GTK side
is still; one timer per GTK commit while it resizes or the editor is open.

## Task view close buttons for a finger (0.5.31, 2026-12-13)

`kite-scale-titles` gives every window in Task view its close button while a
finger is in use (kite-touch's shield is up, the cursor hidden), as a
tablet's task switcher does; a tap on one closes that window (`tv_tap`, before
scale sees the tap). As soon as the mouse moves the shield goes down, the
buttons go, and only the window under the pointer shows one, on hover, as
before (owner, 2026-12-13). The buttons are close-only label nodes
(`label_node_t` with `close_only`), kept by `sync_touch_closes` and placed by
the same frame hook as the labels. Battery: nothing new while Task view is
closed; while it is open one node per window, drawn once.

## Top-edge swipe over full-screen apps (0.5.30, 2026-12-13)

`kite-edge` recognises a one-finger swipe DOWN from the top edge of the
touch screen, for the tablet layout's status bar over a full-screen app (as
on an Android tablet; owner, 2026-12-13). The top strip is watched only when
a client switched it on with `kite-edge/top` `{"on": true}` (reply
`{"result": "ok", "top": true}`), somebody watches `kite-edge/watch`, and the
topmost window on that output's current workspace is full screen (no title
bar to keep safe); otherwise the touch is the app's, as before. It goes off
by itself when the last watcher disconnects. The rules are the bottom
edge's, downwards (`edge_t::TOP`, `tests/edge-swipe.cpp`); events are the
right edge's (`"edge": "top"`, begin/move/end/cancel, speed positive
downwards); with nobody watching it does nothing. Cost: one list of the
workspace's windows per touch-down in the top strip, only while it is on.

## Previews of covered windows stay live (0.5.29, 2026-12-12)

KiteOS's wayfire.ini (kite-shell 2.1.28) turns on
`workarounds/enable_opaque_region_damage_optimizations`, so a window hidden
behind others gets no frame callbacks and does not make the screen repaint
(a browser animating behind another window had kept the screen at 60 frames
a second). A preview (`kite-preview.hpp`: kite-peek, kite-switcher,
kite-scale-titles) makes its own render instances, so `refresh()` now
computes the whole window as visible for them: the window keeps drawing,
and its damage reaches the preview, for as long as the preview lives. No
cost while no preview is shown.

## Touch gestures (0.5.13, owner 2026-12-07)

- `kite-edge` (new, built with the IPC plug-ins; `kite-shell-config` lists it
  right after `kite-touch`): one finger swiped in from an edge of the touch
  screen. It starts in a strip 3 mm wide at the very edge (from the output's
  physical width, 10 to 40 px) and counts after 10 mm inwards, at least 1.5
  times more inwards than sideways, within 700 ms (`kite-edge-swipe.hpp`,
  `tests/edge-swipe.cpp`). Until then the touch is the app's. Then the app's
  touch is cancelled (`kite-touch-cancel.hpp`, the same cancel as the long
  press, also through a menu's grab) and the finger's motion is IGNOREd.
  Bottom edge up: Task view; right edge left: the notification centre, which
  follows the finger (events on `kite-edge/watch`, answered by
  kiteshell/gestures.py; `kite-shell-action` without a watcher); left edge
  right: Back, Android style (owner, 2026-12-07). A floating Back bubble
  (kiteshell/backbubble.py: a layer-shell OVERLAY strip with no input
  region, made on the first swipe, unmapped between swipes) comes out of the
  edge at the finger's height and follows it; past the commit line (12 mm in
  from where the finger went down, `commit_mm`; recognition is at 10 mm) its
  arrow fills with the accent. Back is decided only by the plug-in, only on
  the lift and only past the line (`edge_swipe_t::commits()`): then one
  XF86Back key (`KEY_BACK`) goes to the app in front (no pointer button 8
  as well: nothing goes back twice). Pulled back towards the edge first and
  lifted, or a second finger: nothing, and the bubble slides away. "The app
  in front" (0.5.13 fix, owner 2026-12-07): the 3 mm strip usually lies over
  the desktop (a layer-shell surface that takes the keyboard when touched)
  or the wallpaper, not over a window that is not maximised, so the
  touch-down moved the keyboard to the desktop and Back went there. Now the
  window that had the keyboard on that output is recorded before Wayfire
  handles the touch-down (else the topmost window on the current workspace;
  layer-shell surfaces never count: `choose_back_target()`); once the swipe
  is recognised it gets its keyboard back (`focus_raise_view`, as a focus
  request), the key goes out only while it (or a dialog of it) has the
  keyboard, and a swipe that does not commit leaves the keyboard where it
  was (`refocus_on_recognition()`, `back_end()`, `tests/edge-swipe.cpp`).
  The desktop's touch is cancelled at recognition, before any lift, so the
  swipe selects nothing there and it never keeps the keyboard. Left-edge events carry `x`, `y`, `armed`, `threshold` and, on
  `end`, `commit`; without the shell Back still works, with no bubble. The
  touch stays taken from the app from recognition on. Off in Touchpad
  mode, in Task view and on the lock screen. Wayfire's own `edge-swipe`
  activator does not fire for one finger, hence the plug-in.
- The long press (`kite-touchpad`, Touchscreen mode) follows the touch rule:
  held still 500 ms (14 px) the touch is HELD and nothing is sent; moved on
  past the drag threshold (4 mm, at least 16 px, as `ui/kitetouch.py`
  `drag_px()`) the app drags; lifted without that, the app's touch is
  cancelled before Wayfire hands the lift on and the right click goes out at
  the finger (`longpress_t`, `tests/touchpad-gesture.cpp`). A touch another
  plug-in has taken (`kite-touch-mark.hpp` `taken()`, Task view) is left
  alone.
- Task view (`kite-scale-titles`, `kite-taskview-touch.hpp`,
  `tests/taskview-touch.cpp`): a touch on scale's input grab (a window) is
  taken from scale. A tap is replayed to scale's grab node as finger 0, so
  scale picks the window as for a click; a sideways swipe goes to the next
  or previous desktop (`{"event": "swipe"}` on the drop watch for the shell,
  else its own switch); touch and hold grabs the window through scale's
  `core_drag_t` without snap-off, lifted by 4 %, shrinking to a desktop tile
  under the finger (`drop_zones_t::zone_at`, `shrink_factor`) and dropped by
  the drag's own done signal (a tile moves it to that desktop). Held and
  lifted in place: it goes back, no menu. Empty space is the shell's backdrop,
  which has the same swipe (kiteshell/taskview.py `backdrop_touch`).
- Battery: no timers but the existing 500 ms one-shot per touch (long press,
  Task view hold); a few comparisons per touch event; one small IPC message
  per motion only while a right- or left-edge swipe follows the finger. The
  Back bubble costs nothing at rest (unmapped); during a swipe one move per
  motion, then a 140 ms slide or fade on the frame clock (none with Reduce
  motion).

## No hover from a finger (0.5.13)

Owner: "make sure there is no hover thing when I use the touchscreen". Wayfire
0.9 hides the cursor picture while touch is used (`cursor.cpp`,
`set_touchscreen_mode`) but leaves the mouse pointer's focus where it was, and
any change in the scene makes it look again under the hidden cursor
(`pointer.cpp`, `on_root_node_updated`). kite-decor put that cursor under every
finger 0 (0.5.11's drag fix) and kite-touchpad under a long press, so the
widget just tapped got a real `wl_pointer.enter`: a stuck highlight, its
tooltip, the taskbar's hover previews.

- `kite-touch` (new; `kite-shell-config` lists it right after `ipc` when it
  is installed, so its listeners run after kite-decor's and before
  kite-hang's): once Wayfire has handled a finger going down, an input-only
  node at the front of the root's DWIDGET layer answers `find_node_at` for
  the cursor's exact position, so it becomes the pointer focus and the
  surface that had it gets a leave. While a touch-down is dispatched it
  stands aside within a pixel of that finger (where kite-decor has put the
  cursor) and keeps the pointer anywhere else; it never takes a touch, and
  comes down at the first mouse, touchpad or pen event (pre-event signal),
  so the enter and the event reach the surface under the cursor as before.
  A long press's right click (kite-touchpad's virtual pointer) takes it
  down too; it goes up again when the last finger lifts. Touchpad mode is
  left alone. The pointer and pen listeners are connected once, in init (a
  comparison per event while the shield is down), so they keep their place
  before kite-hang's. Rules in `src/kite-touch-shield.hpp`, checked by
  `tests/touch-shield.cpp` (`meson test`).
- `src/kite-touch-mark.hpp`, shared with the other plug-ins: a flag on core
  while the shield is up, a signal when it goes up or down, and
  `find_node_under()`, a scene lookup with the shield standing aside.
  `kite-hang` looks up what a touch or a click on a frozen window lands on
  with it (so taps after the first, and a click with no motion before it,
  are still swallowed and ask to close, whatever the plug-in order);
  `kite-scale-titles` shows no whole-title label or hot close button from
  the hidden cursor's position while the shield is up; `kite-peek` works
  out its hovered tile only while the card has the pointer.
- `kite-decor`: the cursor it puts under the finger for the move plugin's
  grab point goes back where it was in the post-event signal of the same
  touch-down (the move plugin follows the finger itself from then on). That
  listener is connected while the touch-down is handled, so it runs after
  kite-touch's: the shield holds the pointer before the cursor goes back,
  and the surface under the resting mouse gets no enter and leave per tap.
- `kite-touchpad`: after a long press the hidden cursor goes back where it
  was once Wayfire has handled the last finger's lift (the same late
  post-event listener; the menu stays where it opened).

The shell's taskbar previews and the Task view button's desktops flyout also
ignore the enter GTK 3 makes from a finger (`taskbar.from_touch`: crossing
mode TOUCH_BEGIN/END or a touch-screen source device).

Cost: no timer, no polling. A touch-down or lift costs a few comparisons and
one scene update (one look under the cursor); the first pointer event after
touch removes the node (one more look), any other pointer event costs one
comparison. Nothing else without a touch screen.

Left as it is: while Wayfire handles finger 0's touch-down, kite-decor's
cursor is under the finger and the shield has to stand aside there (or the
touch would land on it), as it is not up at all on the first tap after the
mouse was used. A scene change in that moment (a window raised by the tap)
can give the tapped surface a brief enter, taken back when the shield rises
at the end of the same touch-down.

## Not responding (0.5.12)

`kite-hang`: a window whose program stops responding is shown as in Windows.
The program is pinged (`xdg_wm_base.ping`, `_NET_WM_PING` for X11 windows that
list it in WM_PROTOCOLS) only when the person uses it: a click or a key press
(at most once per program every 2 s), the keyboard going to one of its
windows, an attempt to close one. Never on a timer. An unanswered ping
(`[kite-hang] timeout_ms`, 5000, for Wayland apps, set on wlroots' xdg-shell;
wlroots' fixed 10 s for X11) marks every window of that program (a Wayland
connection, or an X11 pid; kite-apphost's apps share one):

- a veil over the window, white at 50 % (light) or black at 40 % (dark and
  mixed, read from `[kite-scale-titles] bg_color`), and a "Not responding"
  pill near the top in Task view's pill colours and font; it fades in over
  150 ms, at once with `[kite-animate] reduce_motion`;
- kite-decor's title reads "Title (Not responding)" and its close button
  asks instead of closing (`src/kite-hang-mark.hpp`: a mark by name on the
  view, and `kite::hang::close_request_signal` on core);
- clicks, touches and keys for the window are dropped (`swallow_input`, on),
  with their releases; title bars, the compositor's and the shell's keys
  (keys are dropped after Wayfire's bindings, in
  `pre_client_input_event_signal`) and Super+drag still work;
- a click into it, its close button or `[core] close_top_view` (Alt+F4)
  sends `close-asked` to the shell, which shows "Close the program?"
  (`kiteshell/hang.py`, `hangdialog.py`).

It responds again at the first commit on one of its windows, or when the 5 s
recheck (running only while something is marked) finds the last ping
answered (wlroots keeps only the wait: `ping_serial` / `pinging`). A close
attempt whose ping then times out asks for the dialog by itself.

| Method | Data | Answer |
|---|---|---|
| `kite-hang/watch` | `{}` | then events `{"event": "kite-hang", "state": "hung"\|"responding"\|"close-asked"\|"gone", "reason": "click"\|"close", "view": {"id", "pid", "app-id", "title"}}` |
| `kite-hang/state` | `{}` | `{"hung": [ids], "views": [view, ...]}` |
| `kite-hang/ping` | `{"id": n, "close": bool}` | `{"hung": bool}`; pings that window's program (with close: a timeout asks for the dialog; already hung: `close-asked` at once) |

The rules are in `src/kite-hang-state.hpp` (no Wayfire), checked by
`tests/hang-state.cpp` (`meson test`). wlroots' xdg-shell header needs
`xdg-shell-protocol.h`, which wayfire-dev does not ship: meson makes it with
`wayland-scanner` from `wayland-protocols` (both added to
`scripts/build-compositor.sh`). The `_NET_WM_PING` atom is private to
wlroots' XWM; it is read from the first members of `struct wlr_xwm` as in
wlroots 0.18.x, only after two checks against public fields agree with that
layout (otherwise X11 windows are not pinged). `kite-shell-config` adds the
plug-in after `ipc-rules` when it is installed.

Cost: nothing while nothing happens. A click or key costs a set lookup and,
at most every 2 s per program, one ping; while a window is marked, one
commit listener on it, one 5 s timer for all, and 150 ms of frames for the
fade.

## Touch screens and Task view drops (0.5.11)

- `kite-touchpad` (loaded only on computers with a touch screen): Touchpad
  mode turns the screen into a touchpad through a virtual pointer, and in
  Touchscreen mode a still half-second long press becomes a right click. The
  gesture rules are in `src/kite-touchpad-gesture.hpp`, checked by
  `tests/touchpad-gesture.cpp`. See docs/DESKTOP2.md.
- `kite-decor`: a finger drag of a title bar no longer jumps to the old mouse
  position; the hidden cursor is put under the finger before Wayfire's move
  plug-in records the grab point (left alone in Touchpad mode).
- `kite-scale-titles`: dropping a Task view tile on a desktop thumbnail moves
  the window there (`drop-zones` and `drop-watch` IPC calls from the shell;
  hit-testing in `src/kite-drop-zones.hpp`, checked by `tests/drop-zones.cpp`).

## A drag raises the window under it (0.5.10)

`kite-drag-raise`: hold a drag (a file, text, a picture: the Wayland data
device) over the part of a window that shows from behind others, and after
`[kite-drag-raise] delay` ms (700, as the taskbar's drag-over-a-button) the
window comes to the front. It listens to the seat's `start_drag` and the
drag's `focus` signal (wlroots), not to pointer motion, so nothing runs while
nothing is dragged; during a drag there is one one-shot timer. The window is
raised, not focused (the keyboard and the drop are left alone). The window the
drag started in, layer-shell surfaces, pop-ups and windows kept above or
below never come up. The timing rule lives in `src/kite-drag-hover.hpp`
(no Wayfire) and is checked by `meson test` (`tests/drag-hover.cpp`).

## Dark and mixed mode (0.5.9)

The plug-ins have no dark switch of their own. The shell's theme engine
(`kite-shell theme_mode` light|dark|mixed, `theme_shell` light|dark;
kiteshell/thememode.py) writes the colours through kite-shell-config, and
mixed mode is the dark set for these surfaces (title bars and overlays dark,
app content light):

| Option | Light (default) | Dark |
|---|---|---|
| `[kite-decor] active_color` / `inactive_color` | the accent's page colour, both | #202020, both |
| `[kite-decor] text_color` / `inactive_text_color` | #1B1B1B / #6E6E6E | #FFFFFF / #9A9A9A |
| `[kite-decor] border_color` | #000 at 10 % | #FFF at 8 % |
| `[kite-switcher] card_color` / `text_color` (+ `accent_color`) | #F3F3F3 / #1B1B1B | #2C2C2C / #FFFFFF |
| `[kite-peek] card_color` / `text_color` | #ECECEC / #1B1B1B | #2C2C2C / #FFFFFF |
| `[kite-scale-titles] bg_color` / `text_color` | #FFFFFF / #1B1B1B | #2C2C2C / #FFFFFF |

Colours in wayfire.ini are written `\#RRGGBBAA`: an unescaped `#` starts a
comment and Wayfire keeps the old value.

Every option is watched (an option-changed callback): a change marks the
textures dirty and damages what is on screen, so each bar, card or label is
drawn again once, at the next frame, and nothing at all while it is hidden.
No timer, no polling. Whatever is not an option follows the surface it is
drawn on (`kite::preview::is_dark`, relative luminance under 0.5), so the
light defaults give exactly the light look of 0.5.8:

- hover and pressed fills: black at 6 / 9 % on a light surface, white at
  6 / 9 % on a dark one (caption buttons; a hovered peek tile is the card
  lightened instead of darkened);
- hairlines (the cards' 1 px line, the pictures' edges, the tile close
  button's ring): black at 8-10 % on light, white at 8-10 % on dark;
- shadows (window, cards, Task view pills and close button) 1.8 times as
  strong on dark, as Windows 11's dark flyouts, since a light-mode shadow is
  lost against a dark desktop; kite-decor's two shared shadow pictures are
  made again only when the scheme flips;
- Task view's tile close button rests as a #3A3A3A circle with a white X on
  a dark pill (#F3F3F3 with a #1B1B1B X on light); red #C42B1C under the
  pointer and #A82518 pressed in both, as the title bar's close and the peek
  close button;
- the selection ring's inner 1 px line is the pill colour (white, or #2C2C2C);
  the ring itself is the accent, which also redraws live;
- minimised pictures fade towards the card colour, whatever it is; the
  muted desktop label in the peek card is the title colour at 66 % (light)
  or 55 % (dark: #A0A0A0 on #2C2C2C).

kite-animate draws no colour of its own (it fades and scales the window with
its bar), so there is no light flash on open or close in dark mode;
kite-magnifier draws nothing; the Task view desktop pictures are rendered on
a clear background, so the shell's strip behind them sets their colour.

## kite-animate

Windows 11's window motion, in place of Wayfire's `animate`:

| Action | What it does | Option (default) |
|---|---|---|
| Open | grows from `start_scale` to full size around the centre while fading in | `open_duration` (180 ms) |
| Close | shrinks to `start_scale` while fading out (a snapshot of the window is shown, its surfaces may be gone) | `close_duration` (150 ms) |
| Minimise | shrinks and moves to the taskbar button while fading; restore is the reverse | `minimize_duration` (220 ms) |
| Menus, tooltips (unmanaged views) | fade in and out | `menu_duration` (100 ms) |

Also `enabled` (true), `reduce_motion` (false: fades only, for Battery saver),
`start_scale` (0.92), `minimize_scale` (0.2: the smallest a minimising window
gets when its button is tiny). Every option is read when an animation starts,
so `kite-shell-config set kite-animate KEY VALUE` applies at once. A duration
of 0 turns that animation off.

All of them use Windows 11's decelerate curve, cubic-bezier(0.1, 0.9, 0.2, 1)
(`src/kite-easing.hpp`; `tests/easing-table.cpp` prints and checks it).

The minimise target is the rectangle a panel sets through the
foreign-toplevel protocol (Wayfire keeps it as the view's minimise hint);
without one, the window goes to the bottom centre of its screen.

Not touched: layer-shell surfaces (the bar, Start, pop-ups, notifications;
they animate themselves). Maximise, restore and snapping are the `grid`
plug-in's own crossfade (`[grid] type = crossfade`, `duration = 200`): it
already moves and resizes the frame smoothly, so it is configured, not
duplicated.

### How it stays cheap and safe

- Nothing is connected while no window animates: each animation adds one
  pre-render hook to its view's output and removes it the frame it ends;
  damage is the animated view's box only (the transformer's update).
- An animation holds a reference to its view, so a view destroyed
  mid-animation stays valid until the animation is dropped. It is dropped
  when the view leaves its output, when the output is removed, when the view
  unmaps during anything but its close animation, and when the plug-in
  unloads. Finished animations are freed on the next idle, never inside their
  own hook or signal handler.
- A second animation on the same view (close while opening, restore while
  minimising) starts from the pose the first one had reached.
- Minimising a dialog that has a parent is not animated: Wayfire refuses it.
  A minimised window closes unseen; one closed while it flies to its button
  vanishes on the way there.
- When an animation is dropped, the whole area it drew on is repainted once,
  so no stale picture of the window can stay behind.
- Build with `-Dcpp_args=-DKITE_ANIMATE_VERBOSE` to log each animation's
  start and end (`kite-animate: start ID` / `drop ID`); otherwise these are
  debug-level lines.

### wayfire.ini

```
[core]
plugins = kite-animate autostart command kite-decor ... (animate and decoration removed)

[kite-animate]
enabled = true
reduce_motion = false
start_scale = 0.92
open_duration = 180
close_duration = 150
minimize_duration = 220
menu_duration = 100

[grid]
duration = 200
type = crossfade
```

The `[animate]` section can go (or stay; it is unused while `animate` is not
loaded). Loading both plug-ins would animate windows twice.

### Building by hand

```
apt-get install wayfire-dev g++ meson ninja-build pkg-config
meson setup build --prefix=/usr && ninja -C build && meson test -C build
ninja -C build install
```

## kite-decor

The title bar for windows that do not draw their own (foot, some Qt and SDL
apps, X11 apps under XWayland that ask for a frame), in place of Wayfire's
`decoration`, which draws a dark bar with a large white title. It matches
KiteOS's GTK title bars and Windows 11:

- a light bar, `title_height` (32 px), in `active_color` / `inactive_color`
  (#f3f3f3 / #fafafa), rounded 8 px at the top while the window floats and
  square when it is maximised or tiled;
- the title in `font` (Inter 10), `text_color` / `inactive_text_color`
  (#1b1b1b / #6e6e6e), left-aligned 12 px in and ellipsised; no app icon;
- minimise, maximise/restore and close on the right, 46 px wide and as
  high as the bar, 1 px glyphs drawn with cairo, a square hover fill (#000 at
  6 %, pressed 9 %), close red #c42b1c with a white glyph (pressed darker);
  the buttons run edge to edge, the last one to the window's right edge (a
  lit cell covers the frame line, so the red follows the rounded corner);
  dialogs with a parent get no minimise button;
- a 1 px frame in `border_color` (#000 at 10 %); the frame and a 6 px
  invisible margin outside it resize (with the resize cursors), as does the
  top 3 px of the bar outside the caption buttons; drag the bar to move it, double click it to maximise
  or restore; right click does nothing (Wayfire has no window menu);
- `ignore_views` (a matcher, `none`) lists windows that get no bar.

The bar is drawn with cairo into a texture only when its title, focus, size,
tiling, hovered or pressed button, or an option changes, and only the bar is
damaged then. Nothing runs per frame. Options apply live (dark mode: see
"Dark and mixed mode" above).

A floating window gets a soft shadow, the same as GTK's own windows with
the Fluent theme (`decoration`: 0 1 3 / 0 16 18 / 0 11 23 px at 10, 15 and
13 %; behind, `decoration:backdrop`: 0 1 2 / 0 3 4 / 0 1 6 px), so a
window with this bar (foot, the polkit prompt, X11 and Qt apps) looks like
the others. None when maximised, tiled or full screen. The shadow is two
small textures (178 px square, focused and not) made once for all windows
per output scale and drawn in nine pieces round the frame, the corners as
they are and the edges stretched, so a resize costs no new blur; its inside
is cleared, so a see-through window does not show it. It reaches 40 px out
and takes no input. Cost: where the window's area is repainted anyway, eight
more textured quads (a GTK window's shadow is part of its own buffer and
costs about the same); nothing runs while idle.

## kite-place

Keeps every window's title bar on screen (the Wayland version of the X11
desktop's kite-window-guard). A separate plug-in, not part of kite-decor,
because it must also guard windows that draw their own title bar.

- When a window opens taller or wider than the work area, it is resized to
  fit (each side clamped, never below the app's minimum size plus the
  frame) and centred; when even the minimum does not fit, its top-left goes
  to the work area's top-left. Runs on the idle after the map, so after
  Wayfire's `place` has centred it.
- For every floating window, on map, on any geometry change (the app resizes
  itself or asks to move), on an output change and on a work area change:
  the top never above the work area, the top 32 px never below it, and
  `keep_visible` (100) px of the width inside it.
- During a drag with `move`, only the top rule applies; during an
  interactive resize nothing is corrected. Maximised, tiled, full screen and
  minimised windows are left alone.
- An app that answers the fit with a size still larger than the work area
  is fitted once more (not only moved).
- A new window that would open exactly over another one (same top-left, as
  `[place] mode = center` puts windows of one size) is moved 24 px down and
  right, as often as needed; out of room, a new diagonal starts at the top
  of the work area, a step further right each time (as Windows cascades).
- Desktops: a window belongs to the desktop under its centre and is kept in
  that desktop's work area, so windows on other desktops are never pulled
  onto this one. Nothing is corrected while scale (Task view), vswitch (the
  desktop slide), expo, vswipe or wsets is active, nor when a window kept
  its size and moved by a whole number of screens onto a desktop that exists
  (a desktop switch, "Move to"): those are the compositor's own moves, and a
  correction in the middle of one could drag a window onto the wrong
  desktop. When such a plug-in ends, that screen's windows are checked once.
  Positions are worked out from the pending geometry, so a move asked for
  by someone else and not applied yet is never undone. A window found on a
  desktop that does not exist (any more) goes, whole, to the nearest one
  that does, at the same place, instead of being squeezed against the edge.
- At a scale such as 125 % a floating window is put on whole screen pixels
  (`whole_pixels`, on). Wayfire 0.9 draws a window exactly where its logical
  place says: at 125 % only one place in sixteen is sharp, and anywhere else
  an app's own sharp picture is mixed with its neighbouring pixels. What is
  lined up is the app's surface, not the window's edge (KiteOS's frame is
  1 px and 32 px, an app's own shadow whatever it is), by at most 2 px, when
  the window opens, at the drop of a drag, after a resize and when it moves
  itself. After opening, a resize by the user or a change of scale its size
  is rounded too, by at most 2 px, only for an app that draws at the
  screen's scale. Not on a screen the scale does not divide evenly
  (1366 x 768 at 125 %, 1920 x 1080 at 175 %): Wayfire stretches the whole
  picture there and no place is sharp. The arithmetic is in
  `src/kite-pixel-grid.hpp`, checked by `tests/pixel-grid.cpp`.

  Measured 2026-12-18 in a headless Wayfire, 1920 x 1080 at 125 %, Brave
  showing a checkerboard of single pixels (share of them still pure black or
  white): 0 to 1 % before, 100 % after opening, moving, dragging, resizing
  and changing desktop; the same at 150 % and on a turned screen. X11 apps are
  sharp too with kite-wayfire (`patches/wayfire`, 2026-12-22); with Debian's
  Wayfire they are drawn at 100 % and enlarged.

Found in the rig: Wayfire 0.9 with GTK already fits an app that only asks
for a big default size; what kite-place adds is the case of a minimum size
bigger than the screen (a GTK window with a 1000 x 900 minimum opened at
y = -101 without it, y = 0 with it), and every later move or resize that
would lift the title bar off the screen.

## kite-scale-titles

Task view's window labels, through the signals scale emits for plug-ins
that extend it (`scale_transformer_added` / `removed`), with
`[scale] title_overlay = never`. Chosen over a copy of scale: 400 lines of
our own instead of 1 500 copied, and scale keeps its own updates. A white
pill (radius = half its height), 16 px padding at the sides, Inter 10
regular in #1b1b1b, a soft shadow (2 px down, about 8 px, black at 18 %),
across the bottom edge of the picture. A label may be wider than its
picture: up to 12 px short of the next picture's centre line in its row, at
most 280 px (with 40 windows scale makes pictures of about 60 px but leaves
wide gaps, so titles read "Rindfle... ction 1" instead of "D..."). A cut
title loses its middle, so the end that tells windows of one app apart
stays. The window under the pointer gets a second label, over everything,
with its whole title (up to 560 px, kept on the screen); the pointer is
listened to only while scale is active. Each label is drawn once when Task
view opens, again on a title change or when its room changes by more than a
tenth; damage is pushed only when it moves. Options: `font`, `bg_color`,
`text_color`.

Since 0.5.3 it also serves the shell's Task view over IPC (built when
nlohmann-json3-dev is there):

- **Keyboard selection (A3-7).** `kite-scale-titles/select {"direction":
  left|right|up|down|next|prev, "start": id}` shows an accent ring (3 px,
  8 px outer radius, 3 px outside the picture, a 1 px light line inside,
  under the label's pill; the accent is `kite-switcher/accent_color`) on
  the window Enter would open, then moves it: Left/Right in reading order,
  Up/Down to the nearest picture in the next row, Tab/Shift+Tab round.
  `state` answers `{"selected", "keyboard", "views"}`; `close-selected`
  closes the ringed window and the ring goes to its neighbour. Moving the
  pointer hides the ring (last input wins). scale-title-filter adds the
  control character of Tab, Delete or Ctrl+W to its text; the plug-in takes
  it off again with a BackSpace given to the filter alone.
- **Desktops with Task view open.** `workspace {"x", "y", "output-id"}`
  switches with vswitch's slide while scale stays on: one window scale shows
  is sticky while Wayfire moves the others (scale ends the moment its
  desktop is empty) and goes back straight after; the old desktop's windows
  are filtered out of scale once the new desktop is current, so scale's own
  choice (where it goes when it ends) is on the new desktop. A desktop
  without windows ends scale; the shell then shows its strip alone.
- **The slide between desktops** (0.5.4). The labels are placed in a damage
  hook (`OUTPUT_EFFECT_DAMAGE`, run after every pre-render hook, so after
  scale has moved its pictures for that frame) of each output Task view is
  open on, so they move in the same frame as their pictures instead of one
  frame behind; the hook runs only when the output draws a frame and goes
  when the last label goes. The old desktop's windows keep the picture they
  had (size, place, opacity) and their labels, and slide out with their
  desktop: scale would send a window it hides back to full size while
  fading it, so their transforms are put back before each frame until
  vswitch's slide ends (only while vswitch slides). The new desktop's
  windows arrive already in their tiles: for the switch scale's duration is
  1 ms (put back once its own duration has passed), so scale lays them out
  before the first frame of the slide instead of shrinking them from their
  real places. Coming back to a desktop, its tiles slide in as tiles too.
  A hidden label's box is an empty box at its picture, no longer at (0, 0):
  Wayfire joins children's boxes by their corners, so the old box stretched
  a window of the desktop just left over the whole screen after a switch to
  the left, and the shell's click catcher then let every click through.
- **Tiles to and from an empty desktop** (0.5.6). `switch {"x", "y",
  "output-id"}` (`workspace` is the same call) answers `{"scale", "windows",
  "parked"}`, and the windows are only ever shown as tiles. To a desktop
  without windows, the anchor stays sticky and hidden ("parked", its picture
  moved with its own desktop) until vswitch's slide is over, so scale stays
  on and the old tiles slide out as tiles; then it goes home and scale ends
  with the old desktop off the screen. From a desktop without windows (scale
  off, the shell showing the empty desktop), the slide starts and scale is
  switched on for the new desktop in the same call (its duration 1 ms), so
  its windows arrive as tiles. No desktop picture shows the parked window.
- **Close button on the tiles** (0.5.7). The window under the pointer, or
  the one the keyboard chose, gets a close button at its picture's top right
  corner, 6 px inside: a 30 px circle, light (#F3F3F3) with a soft shadow and
  a dark X, red (#C42B1C, the title bar's close) with a white X under the
  pointer, darker while pressed. It is drawn by the whole-title label, so it
  is over every picture. A left click on it closes that window, as Delete
  and a middle click do: the press and the release are taken from scale
  (`input_event_signal` with mode IGNORE), so the click never opens the
  window; Task view stays open and the others flow again (the last one
  closed: the shell shows the empty desktop). The button lies inside the
  picture, so the shell's click catcher already lets its clicks through.
  Pointer buttons are heard only while scale runs.
- **Desktop pictures.** `desktop-picture {"x", "y", "width", "height",
  "output-id"}` renders that desktop's windows laid out the way scale lays
  them out (minimised ones faded) on a clear background into
  `$XDG_RUNTIME_DIR/kite-taskview/desktop-OUTPUT-X-Y.png`, for the shell's
  strip of desktops. Only when called.

## kite-magnifier

The screen magnifier with Windows' keys, in place of `zoom` (Super+scroll
only): `zoom_in` (Super+= / Super+Shift+= / Super+keypad +), `zoom_out`
(Super+- / Super+keypad -), `reset` (Super+Esc, only while magnified),
`scroll_modifier` (Super), `step` (1.0 = 100 % a press), `max_level` (8),
`scroll_speed`, `duration` (200 ms). zoom redraws every frame for as long as
the screen is magnified; this one only while the level changes, when the
pointer moves and when the screen changes anyway. Nothing at 100 %.

## kite-follow-focus

Focus follows the mouse: the window under the pointer gets the keyboard
after the pointer rests on it for `delay` ms (250); `raise` (false) also
brings it to the front. Shell surfaces that hold the keyboard (menus, Task
view's search) and grabs (moves, Task view) are left alone. A motion only
re-arms a timer; nothing runs while the pointer is still.

## kite-cover, and kite-splash (0.5.40)

Owner, 2026-12-22: "make sure desktop is render correctly before login page dismiss, put some loading while waiting,
do the same for login/logout, lock/unlock". The plug-in keeps a picture over everything while what is behind it is
made ready; the shell and kite-lock ask over Wayfire's IPC (`kiteshell/cover.py`):

| Method | Data | Does |
|---|---|---|
| `kite-cover/show` | `file` (a pattern with one `%ux%u`), `fade`, `limit` | shows the picture for each screen's size |
| `kite-cover/hold` | `limit` | keeps the next frame as it is |
| `kite-cover/release` | `delay`, `fade` | fades it into what is behind it |
| `kite-cover/state` | | `covered`: every screen is; `active`: any has a cover |

At the start of a session it is there from the first frame when `KITE_COVER` names a pattern (or says `plain`).
Each cover goes by itself after its limit. There is no hook and no timer while there is none.

`kite-splash PATTERN` is a program, not a plug-in: it draws the same picture into `/dev/fb0` between two compositors
and ends by itself. The file format is `src/kite-cover-file.h`; `patches/wayfire` and `patches/cage` carry copies of
it (a test compares them), and `kitelock/cover.py` writes it.

## Not done

- The startup fade of `animate` (`startup_duration`) is not reproduced.
- kite-decor: no app icon; dragging the bar and the frame was not
  driven in the rig (it has no press-and-hold pointer tool); the resize
  cursors and every button click were checked there.

## kite-switcher

Alt+Tab, in place of Wayfire's `switcher` (its sliding, turning carousel):
as Windows 11 and KiteOS's X11 switcher, one light card centred in the work
area with a row of live window previews (wrapping to more rows, then
shrinking), each with its app icon (16 px, from the app's desktop file, the
KiteOS icon theme first, else the theme's generic application icon) and
title (Inter 10, cut in the middle) above it; the chosen one has a 2 px
accent frame (8 px corners), the card 12 px corners, opaque #F3F3F3 (no
blur, so see-through would show the windows behind), a 1 px line (#000 at
10 %) and a soft shadow. When any title is cut, a line along the bottom of
the card (at least 480 px wide then) shows the chosen window's whole title.
Minimised windows are included, after all the others (so a quick Alt+Tab
never brings back what was just minimised), their pictures faded towards
the card. However many windows there are, the card stays inside the work
area: past what even the smallest previews hold (about 140 at 1366 x 768)
the least recently used are left out. Nothing moves but the frame; the card
fades in on the windows' decelerate curve and out on Windows 11's accelerate
curve (solid, then gone; no lingering ghost), 100 ms each.

Alt+Tab opens it on the previous window (last-used order), Tab / Shift+Tab /
arrow keys move, letting go of Alt goes there (restoring a minimised
window), Escape stays, Enter or Space go now, Delete closes the chosen
window, a click goes to the window clicked. A quick Alt+Tab, let go within
`show_delay` (150 ms), switches without showing the card.

IPC, for the shell's three-finger swipe (each answers the state):
`kite-switcher/next`, `/prev` (open, or move), `/commit`, `/cancel`, and
`/state` → `{"open", "shown", "selected": id|null, "views": [ids]}`.

Options: `next`, `prev` (`<alt> KEY_TAB`, `<alt> <shift> KEY_TAB`),
`accent_color` (#1A73E8; the shell can set the theme's), `card_color`,
`text_color`, `font`, `preview_max_width` (220), `preview_max_height` (150),
`show_delay` (150).

```
[core]
plugins = ... kite-switcher ...   (in place of switcher)

[kite-switcher]
next = <alt> KEY_TAB
prev = <alt> <shift> KEY_TAB
accent_color = \#1A73E8FF
preview_max_width = 220
preview_max_height = 150
show_delay = 150
```

## kite-peek

The pop-up above a taskbar button, which a Wayland panel cannot draw itself
(it gets no pictures of other windows): as Windows 11 and the X11 taskbar's
pop-up, a #ECECEC card (8 px corners, 1 px line, soft shadow) just above the
button, centred on it and kept on the screen (below it for a bar at the top),
one tile per window: icon and title at the top, a live preview 120 px high
and 160 to 264 px wide by the window's shape (all shrink together when the
screen is too narrow, down to 60 %). With more windows than that holds, the
card becomes a list of titles (icon, title, close button; 320 px columns,
filled top to bottom, as many as the room above the button needs, narrowed
to 200 px if many are needed; resting on a row still peeks), as Windows 11
does; it never leaves the screen (past about 100 rows at 1366 x 768 the
last windows are left out, and `view_ids` in the answer says which are
shown). Only the card takes the pointer, never its shadow, which reaches
over the taskbar: the neighbouring buttons stay clickable and moving along
the bar switches the pop-up. Under the pointer a tile turns grey (6 px corners)
and shows a close button (red under the pointer); a click goes to the window
and closes the pop-up, a middle click closes the window. Resting on a tile
300 ms peeks: the window is drawn at its place over the others, which fade
out (150 ms), and all is put back when the pointer leaves without a click; a
minimised window is shown the same way without being restored. Minimised
windows' previews are faded towards the card. The pop-up closes 300 ms after the pointer has
left the button (the shell calls `hide`) and the card, at once on a click
anywhere else or when its last window closes.

IPC contract (coordinates output-local, logical pixels):

| Call | Data | Answer / effect |
|---|---|---|
| `kite-peek/show` | `{"view_ids": [ids], "anchor": {"x", "y", "width", "height"}, "output": name or id (optional), "labels": {"id": "Desktop 2"} (optional, 0.5.6: drawn muted after that title, "Title · Desktop 2")}` | shows or updates it; `{"result": "ok", "view_ids": [ids shown]}`; cancels a waiting hide |
| `kite-peek/hide` | `{"now": bool}` (optional) | hides after the grace time (not while the pointer is on the card), or at once |
| `kite-peek/watch` | `{}` | this connection then receives `{"event": "kite-peek/clicked", "view_id": id}` and `{"event": "kite-peek/closed"}` |
| `kite-peek/state` | `{}` | `{"shown", "view_ids", "hovered", "peeking", "tiles": [...]}` |

Options: `card_color`, `text_color`, `font`, `preview_height` (120),
`preview_min_width` (160), `preview_max_width` (264), `hide_delay` (300),
`peek_delay` (300). In `[core] plugins` it is added (no stock plug-in to
replace).

### How both stay cheap

`src/kite-preview.hpp` is shared: a window's picture is rendered from its
own surfaces into a small framebuffer twice the size shown and drawn scaled
down, and rendered again only after that window reported damage; only its
rectangle is repainted. The card's background, titles and icons are one
cairo texture made when the layout, a title or the hover changes; kite-peek
keeps the card's shadow (two blurs) in a texture of its own, made only when
the card's size changes, never on a hover change. The cards fade in on the
windows' decelerate curve and out on the accelerate one. Nothing is
connected while the cards are hidden; a pre-render hook runs only while
something fades. Building them needs `nlohmann-json3-dev` (IPC) and, for
the icons, `libgdk-pixbuf-2.0-dev`; without the first they are skipped with
a meson warning.

### Not done (kite-switcher, kite-peek)

- No hover look in the Alt+Tab card (Windows has one); clicks only.
- Only the focused output's windows (current workspace) are listed.
- Tested in the rig by injected keys and pointer (stipc), not on a device:
  speed and battery cost on real hardware are unmeasured.

## kite-keyboard

Which keyboard layout is in use, for the taskbar's "ENG" (Wayfire 0.9 tells
IPC clients nothing about layouts, and a panel never has the keyboard focus
that would bring it `wl_keyboard`'s group). Methods:

| Method | Data | Answer |
|---|---|---|
| `kite-keyboard/state` | `{}` | `{"index", "layouts": [names from the keymap]}`; index -1 with no keyboard |
| `kite-keyboard/set` | `{"index": n}` | like state; every keyboard switches |
| `kite-keyboard/next` | `{}` | like state; the next layout, wrapping round |
| `kite-keyboard/watch` | `{}` | then events `{"event": "kite-keyboard/changed", "index", "layouts"}` |

The layout in use is the seat's current keyboard's (the last one typed on).
Changes come from each keyboard's own `modifiers` and `keymap` signals
(a layout key such as `grp:alt_shift_toggle`, a new `xkb_layout`, a
keyboard plugged in); an event goes out only when the index or the names
changed. No timer; nothing runs while no key is pressed.
`kite-shell-config` adds the plug-in after `ipc-rules` when it is installed.

## kite-a11y-keys

Sticky Keys and Slow Keys, as in Windows (0.5.4; two keys, sounds and the
shortcut's question 0.5.5). Switched on with
`kite-shell-config plugin on kite-a11y-keys`; each part has its own option
(`kite-shell-config set kite-a11y-keys KEY VALUE`, applied at once):

| Option (default) | What it does |
|---|---|
| `sticky` (false) | Shift, Ctrl, Alt or Super pressed and let go on its own stays on for the next key or click (Shift then a types "A", Ctrl then C copies); pressed twice it locks, a third time it is off. Several can be latched together. A latched one is also let go when the keyboard goes to another window (Super on its own opens Start: the next letter is a search). |
| `slow` (false) | a key counts only after it has been held `slow_delay` ms; a shorter tap is dropped (press and release). A second key pressed while one waits takes its place. |
| `slow_delay` (300) | Slow Keys' delay, 50 to 2000 ms |
| `shortcut_sticky` (true) | Shift pressed five times in a row (each within 2 s of the last, nothing else between), as in Windows: with Sticky Keys on it turns them off at once; with them off it asks first (a `kite-a11y-keys/shortcut` event; the shell shows "Turn on sticky keys?" and its Yes sets the option). With nobody watching it turns them on at once. The plug-in keeps its own changes (`kite-shell-config set kite-a11y-keys sticky ...`) |
| `off_on_two_keys` (true) | a key pressed while Shift, Ctrl, Alt or Super is held down on the same keyboard turns Sticky Keys off (Windows' "when two keys are pressed at the same time"): the user can hold keys together after all (0.5.5) |
| `sound` (true) | a `kite-a11y-keys/sound` event for the shell to play: `latch` (first press), `lock` (second), `unlock` (third), and `on`/`off` when the shortcut or two keys switch Sticky Keys; a latched key used up by the next key is silent (0.5.5) |

The modifiers are the keyboard's own xkb state: a latched one goes in the
keyboard's latched mods, a locked one in its locked mods, so the window and
Wayfire's key bindings both see it (Super latched then D works). A virtual
keyboard (on-screen keyboard, `rig-keys`) sends its whole modifier state
after every key; the plug-in puts its bits back each time (in Wayfire's
modifier signal, before the state reaches the window). Slow Keys drops a
key in Wayfire's `input_event_signal` (mode IGNORE) and, once it has been
held long enough, emits the press on the keyboard's own key signal, so
Wayfire handles it as a fresh press (bindings, input method, window).

IPC: `kite-a11y-keys/state` answers `{"sticky", "slow", "slow_delay",
"shortcut_sticky", "off_on_two_keys", "sound", "latched": ["shift", "ctrl",
"alt", "super"...], "locked": [...], "waiting"}` ("waiting": a key is held
under Slow Keys); `kite-a11y-keys/watch` makes the connection receive
`{"event": "kite-a11y-keys/state", ...the same but "waiting"..., "reason":
"keys"|"options"|"shortcut"|"two_keys"}` whenever any of it changes,
`{"event": "kite-a11y-keys/sound", "sound": "latch"|"lock"|"unlock"|"on"|"off"}`
while `sound` is on, and `{"event": "kite-a11y-keys/shortcut", "ask":
"sticky"}` when Shift five times should turn Sticky Keys on. The shell's
`kiteshell/stickykeys.py` watches it: it plays the sounds
(`/usr/share/kite/sounds/sticky-*.wav` through `pw-play`, so the system's mute
silences them; Do not disturb does not, as in Windows) and asks the question.

What Wayfire 0.9 does not let a plug-in do cleanly: wlroots has already
counted a key as held, and for a real keyboard updates its xkb state after
the signal whatever the plug-in decides. So under Slow Keys a modifier counts
as held from the moment it is pressed (it changes nothing until an accepted
key comes with it), and a dropped key stays in wlroots' list of held keys
until it is let go.

Cost: with sticky, slow and shortcut_sticky off nothing is connected.
Otherwise a handler per key event and per modifier change (a comparison or
two; with Sticky Keys on, a look at the few keys held for "two keys"); a
click and a focus handler only while a modifier is latched; one timer only
while a key is held under Slow Keys. Nothing runs while no key is pressed. A
sound is one IPC message and one short `pw-play` in the shell.

## kite-power-key (0.5.27, owner 2026-12-12)

The power button for the shell (kiteshell/power.py), and the screen switched
off on request.

- `kite-power-key/watch`: the connection receives `kite-power-key/press`
  (`screen_was_off`: any output in DPMS when the key went down, read before
  the seat's activity wakes it) and `kite-power-key/release` (`held_ms`, from
  the key events' own times; -1 when no press was seen). While a watcher is
  connected the key is IGNOREd for Wayfire's bindings and the apps; without
  one it is left alone (the shell's older key binding, logind).
- `kite-power-key/screen-off`: every output SELF → DPMS, as Wayfire's idle
  plug-in does, until the next seat activity (a key, the pointer), except
  the power key's own release and anything within 300 ms
  (`kite-power-key-state.hpp`, `tests/power-key-state.cpp`).
- Touchscreen and pen off while the screens are dark (0.5.28, owner
  2026-12-12): at least one output in DPMS and none SELF or MIRROR
  (`screens_dark`), whoever darkened them (this plug-in or the idle timer;
  `output_layout_configuration_changed_signal` comes with every source
  change). Touch, tablet and tablet-pad devices are switched off with
  `wf::input_device_t::set_enabled(false)` (libinput's send-events off, so
  they cause no seat activity and cannot wake the screen) and only those
  are switched on again when a screen shows. A device plugged in while dark
  is switched off too.
- `kite-power-key/state`: `screen_off`, `down`.
- Why a plug-in: Wayfire's key binding fires after the press's activity has
  already switched an idle screen back on, so the shell could not tell
  "locked and off" from "locked and on"; and nothing else switches the
  screen off on demand (no wlopm on the ISO).
- Many buttons cannot report a hold: ACPI's Power Button and intel-hid send
  down and up together (the owner's Fujitsu: 0 ms on a 2 s hold, 2026-12-12),
  so `held_ms` is 0 there; the shell only offers a hold once it has seen one.
- Cost: one comparison per key event; a seat-activity handler only while a
  screen it switched off is off. No timer.
