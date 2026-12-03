# On-screen keyboard (KiteOS 2.x)

A keyboard like Android's or iOS's. Switch it on with the **Keyboard** tile in
quick settings (tooltip "On-screen keyboard"). While it is on, it slides up
from the bottom of the screen when a text field gets the focus and slides away
when the focus leaves the field. Switched off, it never appears.

Not done yet, on purpose (owner, 2026-12-04): it is not tied to the kernel's
tablet-mode switch or to a detached keyboard. The hook is in place (see
"Hook for tablet mode").

## What it does

- **Layout**: QWERTY letters; **Shift** (tap once for one capital, tap twice
  quickly for Caps Lock, tap again to turn it off); a **123** page (numbers and
  common punctuation); a **#+=** page of more symbols; Backspace (hold to
  repeat), Enter, space, comma, full stop, and a **hide keyboard** key. A field
  that wants a number, digits or a phone number opens on the 123 page.
- **Keys**: large (about a thirteenth of the screen's height each, 44 to 76 px),
  rounded, drawn in the shell's colours: light, dark and mixed mode and the
  accent colour apply like everywhere else (Enter and an active Shift take the
  accent). The key under a finger is magnified in a pop-up above it, as on
  phones. A character is typed when the finger lifts on it, so a finger can
  slide to the right key first; several fingers can type at once.
- **Hide key**: hides the keyboard until the focus leaves the field and enters a
  field again (Wayland tells the keyboard about focus changes, not about a tap in
  a field that already has it).
- **Not covering the field**: the keyboard's layer-shell exclusive zone is its
  height, so maximised and snapped windows shrink above it and the taskbar moves
  up with them. **Floating windows are not moved**: Wayfire does not move them
  for a layer-shell zone, so a floating window low on the screen can be covered;
  drag it up. (Move-the-window-into-view is the first follow-up if you want it.)
- Not done: long-press accents, other languages' layouts, word suggestions,
  swipe typing, the lock and sign-in screens.

## How it works, and why this shape

Wayfire 0.9 (Debian 13) has no input-method-v2. Its stock `input-method-v1`
plug-in relays **text-input-v3** (GTK 3 and 4, Chromium/Brave, kite apps) and
text-input-v1 from the focused program to **one** program that bound the old
weston `zwp_input_method_v1`: `activate` when a text field gets the focus,
`deactivate` when it loses it, and the program answers with `commit_string`.
That is exactly "show on focus, hide on leave", and it works for every program
that speaks text-input, with no per-application work.

```
 focused app  --text-input-v3-->  Wayfire input-method-v1 plug-in
                                     |  activate / deactivate / content type
                                     v
   kite-osk (this keyboard) --commit_string--> the field (text)
                            --virtual-keyboard-v1--> Backspace, Enter (keys)
```

Shapes considered:

| Shape | Verdict |
|---|---|
| **kite-osk**: its own small program, layer-shell window, talks input-method-v1 and virtual-keyboard directly in plain ctypes over libwayland-client | **Chosen.** Nothing new installed, looks like the shell (same CSS names), a crash cannot take the shell down, nothing exists while the tile is off |
| A Wayfire plug-in that reports focus over IPC | Not needed: the stock plug-in already does the focus part, and C++ would add a compiled piece to keep in step with Wayfire's ABI |
| squeekboard / wvkbd | They speak input-method-v2 (squeekboard) or virtual-keyboard only (wvkbd), neither of which Wayfire 0.9 can drive for show-on-focus; they would not follow the kite-ui look; and each is a new package |
| pywayland (`python3-pywayland`) | A new dependency (the bindings are about 1.5 MB installed); ctypes over the library GTK already needs does the same for ~300 lines |

Files (all in `kite-shell`, package `packages/kite-shell/`):

| File | What |
|---|---|
| `usr/lib/kite/shell/kite-osk` | the program (dies with the shell) |
| `kiteshell/oskview.py` | the window, drawing, touch and mouse, slide, show/hide timing |
| `kiteshell/oskmodel.py` | layouts, Shift/Caps, visibility rule, sizes (no GTK) |
| `kiteshell/oskwl.py` | input-method-v1 and virtual-keyboard in ctypes |
| `kiteshell/osk.py` | the setting, starting and stopping kite-osk, the tablet-mode hook |
| `kiteshell/quick.py` | the Keyboard tile |
| `usr/bin/kite-shell-config` | puts `input-method-v1` in the plug-in list |
| `usr/share/kite/shell/osk.css` | colour names for the keys |
| `tests/shell/test_osk_*.py` | tests |

The setting is `[kite-shell] osk = true` in `~/.config/kite/shell.ini`
(`kite-shell-config set kite-shell osk true`), so it survives a restart. The
shell watches the file (its shared inotify monitor); on `true` it starts
`kite-osk`, on `false` it stops it. If `kite-osk` dies it is started again,
at most three times a minute.

### Why the compositor plug-in is loaded even when the tile is off

A program binds the text-input interface when it starts. One that started
before the plug-in was loaded (checked in the test VM with a GTK 3 window, and
with the Text Editor's shared host) never sees it and never reports text
focus, so a plug-in loaded only when the tile goes on would leave every open
window, and the Start menu, without a keyboard until restarted. So
`kite-shell-config` keeps Wayfire's `input-method-v1` in the plug-in list
whenever `kite-osk` is installed. With the tile off nothing binds the input
method, so the plug-in only sees programs enable and disable text-input and
relays them to nobody. **After an update from a version without the keyboard,
sign out and in once** so that every program starts with the plug-in loaded.

Chromium/Brave needed no flag (checked: omnibox shows the keyboard, page focus
hides it, typing works). Brave must also have been started after the plug-in
was loaded.

### Hook for tablet mode

`osk.set_condition(name, bool)` records a named condition; `kite-osk` runs only
while the tile is on **and** every recorded condition is true. With none
recorded (today) the tile alone decides. A later module that watches the
kernel's tablet-mode switch (or a keyboard-detach event) calls
`osk.set_condition("tablet", True)` or `False`. See `osk.wanted()` and
`tests/shell/test_osk_shell.py`.

## Battery

Event-driven only. Tile off: no keyboard process, no timer, no animation; the
only thing that stays is the idle plug-in (a little extra protocol traffic when
a GTK program's text field gains focus: a few messages, nothing continuous).
Tile on: one extra Python+GTK process, **about 59 MB resident**, sleeping in
`poll` until the compositor reports a focus change. Measured in the test VM
over 40 s with the keyboard on screen and idle: 0 CPU ticks and 0 voluntary
context switches, which is the same as hidden. The only timers are a 120 ms
one-shot after a field loses the focus (so a move from one field to another does
not blink) and, while a finger holds Backspace, the repeat timer. Showing and
hiding slide for 180 ms on the frame clock (a single jump with Reduce motion);
the tick callback is removed when it ends. Not measured: the slide's cost on the
Chromebook's panel and what the extra 59 MB does to a 4 GB machine under
memory pressure (only the device can tell). The resident cost could be cut to
nothing by starting `kite-osk` on first activate, if you want that.

## Tested

Unit tests: `tests/shell/test_osk_model.py`, `test_osk_wl.py`,
`test_osk_shell.py` (27 tests). Live, in the VMware test VM (2026-12-04): the
tile switches `kite-osk` on and off; the keyboard shows on focus and hides on
leave in a GTK 3 window, the Text Editor, the Start menu's search box and
Brave's address bar; letters, Shift, the 123 page, Backspace (virtual keyboard)
and the Hide key work; a maximised window ends above the keyboard; dark mode
restyles it live. **Not tried:** a touch screen (the VM has none; the touch
handler is written but unseen), the Chromebook and the Yoga, a Qt program,
GTK 4 apps, Brave page text fields, the lock screen.
