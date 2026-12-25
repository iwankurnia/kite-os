# Audit: lock, login, setup, installer, power, recovery (area "system")

## Looked at, and mended
- Lock and login: a long message, or a long word in it, made the card wider: it wraps in the card's width, five lines at most.
- Lock and login on low screens (853 x 480, 1024 x 600; larger text): with the on-screen keyboard up the card lay over the corner buttons and
  left the screen, and what is playing lay over the card. `Screen.place_card()`: the picture goes first, then what is playing, then the small clock.
- Login: only the first nine people were there. All are, in a list that scrolls and never reaches the card or leaves the screen.
- Login: nothing said that Caps Lock is on.
- Lock killed together with its watcher (`killall kite-lock`): the screen stayed locked for ever with nothing to type into. kite-powerd starts it
  again (`covered.left_locked`). Page alone killed: back after 0.5 s; frozen: back after Ctrl+Alt+Delete (as designed).
- The lock's first picture (phone project's motion.md 5): not reproduced here in 10 of 10 locks over four windows, with and without the fade.
- Rig: `tests/desk/login.py` (the login page with a pretend greetd and any number of people), the lock screen's password in the desk is "kite"
  (`probe/pam.py`), lock windows have a place, so `desk click/check` work on them.
