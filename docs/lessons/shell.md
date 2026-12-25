# The shell's lessons: state

Branch `claude/lessons-shell`; the lessons' texts are in kite-os-phone's `docs/desktop-lessons` (numbers as there). One line a lesson: done (commit) / was there / left out and why.

- **shell 7, orders are not lost**: done. `kiteshell/wf.py` has `order` (nobody waits) and `ask` (an order with an answer) over one connection that stays; everything that changes something uses them, `call` is for questions
  (a test sees to that). Seen in the sandbox desktop with Wayfire stopped for 3.5 s: the old way was lost, the order done once when it went on. On the way: Ctrl+Super+Right on a busy computer went to desktop 2 from anywhere
  (no answer counted as "desktop 1"); "8 desktops at most" was shown when the compositor only was slow. Cost: one idle socket in the shell.
- **background 5, a cut connection opens again**: was there (`wf.Watch`, `AGAIN_MS`, `again`; tests/shell/test_wf_watch.py).
- **shell 5, the frost's dark foot**: done (`kiteshell/mica.py`, VERSION 2). Measured: it does happen on a laptop, a 1366 x 768 screen held upright (143 instead of 192 in the last row); the usual lying sizes round the right way. The login page's own frost (`kitelock/wallpaper.py`) is even in all of 63 picture and screen sizes.
- **shell 9, the administrator's question**: done: "Terminal wants to run the program “id” as an administrator".
- **shell 3 / mobile-kit 4, icons of one size to the eye**: done in the tablet layout's dock (`appicon.even`), for icons of the KiteOS theme only, at most 12 % larger or smaller and never cut off. Measured over 21 icons at 36 px: what an icon
  fills to the eye differs by 2 % now, 9 % before. The taskbar's 24 px icons are left alone: they are drawn on the pixel grid at that size, another size would blur them. Not in Start and Task view for the same reason (42 px).
- **shell 10a, an alarm's sound does not hold up its card**: done (`kiteapps/clockring.py`): the card is asked for first, the sound 0.25 s later, also when no shell is there. Tested on a private bus with a sound that takes half a second to
  make: the old order rang first. GStreamer's first start after a restart was not measured on a laptop.
- **shell 10b, a sign-in screen that goes dark**: done (`kitelock/dark.py`): after a minute without a key, a touch or the mouse the login page is black and the built-in screen's backlight goes off (logind's SetBrightness); what lights it does
  nothing else (seen in the sandbox: the key was not typed, a tap on Power did not press it). While dark the power button only lights it. The brightness is kept in a file, so a login screen that ends in the dark leaves the next one its light.
  Not on while a finger, face or password is looked at. **Only a laptop can show**: the backlight really going off and on, the power button in the dark. An external monitor stays on, black: cage has no way to switch a screen off
  (it would need `wlr-output-power-management` in kite-cage: compositor's).
- **image 1, buttons above the on-screen keyboard**: was there (302b936b; `Screen.fit_keyboard`, setup's `lift_corners`). Seen again: the login page with the keys up, scale changed to 1.5 and back while they show; the lock screen is the same class,
  setup's page was tested in the audit (`test_the_card_fits_every_screen`).
- **system 14, the hotspot beside a connected modem**: done (`kiteshell/hotspot.py`, "spare"), also for a phone's internet by Bluetooth. **Only a laptop with a modem can show it.**
- **audio 3, the charge limit is offered once**: done (`kiteshell/chargehint.py`): when the charger is plugged in, 200 charge cycles or 85 % of the design capacity, `kite-power charge-limit` says "off", never told before. No timer; the /sys
  files are read only until it was told. **Only a laptop with such a control can show it for real.**
- **shell 8, a short tap is no long press when something is busy**: done, in three places. (1) `kite-touchpad` (compositor plug-in, **needs the next kite-wayfire-plugins**): a finger held still is a right click in every app; its timer could run
  out before the lift was read. The lift's own time decides now (tests/touchpad-gesture.cpp; the plug-in compiled, not run: the desk uses the installed one). (2) `kitetouch.still_down`: Files, the desktop and other lists (hold selects), the long
  press on a tile of Quick settings, the on-screen keyboard's Backspace: the compositor is asked for all it has first, two round trips a long press. Seen in the desk with Wayfire stopped for 0.7 s between touch and lift: 4 of 4 taps were taps,
  0 of 4 before. (3) The power button's hold (`power.py`), as a hold may shut the computer down.
- **shell 4, permission questions as KiteOS's cards**: done (`kiteshell/access.py`, `kiteos-portals.conf` Access=kite;gtk). One card at a time, the keyboard is on "Don’t allow", a click beside the card is no answer (the portal keeps a "no" for good),
  an app can take its question back, the portal's extra choices show. Seen light and dark with questions made by hand over D-Bus; Debian's xdg-desktop-portal in the desk chose it ("Using kite.portal for ...Access"). **Not tried: a real Flatpak.**
  A question in the first seconds of a session, before the shell has its name on the bus, is refused, as the lesson says.
