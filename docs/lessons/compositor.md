# The compositor's lessons (branch claude/lessons-compositor)

Ships in **kite-wayfire 0.9.0-5+kite3** and **kite-wayfire-plugins 0.5.43**. Tried with `desk up NAME --over DIR` (new: packages just built, unpacked,
over the laptop's own) against the same desk with the installed 0.9.0-5+kite2 and 0.5.42.

| Lesson | State |
|---|---|
| shell 11, a dark screen that no key lights | done: patch 17 and `kite-power-key` (`light()`, `screen-on`). Desk, a window that fills the screen in the dark: a key lit it 0 times of 5 before, 5 of 5 now; its end lit an empty room 5 of 5 before, 0 now; dark again in its time 5 of 5 |

## What only a laptop can show
- shell 11: the lid closed with an external screen dark (a screen the lid switched off has the source NONE and is not touched, by the code); monitors that leave the cable as they sleep.
