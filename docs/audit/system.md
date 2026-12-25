# Audit: lock, login, setup, installer, power, recovery (area "system")

## Looked at, and mended
- Lock and login: a long message, or a long word in it, made the card wider: it wraps in the card's width, five lines at most.
- Lock and login on low screens (853 x 480, 1024 x 600; larger text): with the on-screen keyboard up the card lay over the corner buttons and
  left the screen, and what is playing lay over the card. `Screen.place_card()`: the picture goes first, then what is playing, then the small clock.
- Login: only the first nine people were there. All are, in a list that scrolls and never reaches the card or leaves the screen.
- Login: nothing said that Caps Lock is on.
- Rig: `tests/desk/login.py` (the login page with a pretend greetd and any number of people), the lock screen's password in the desk is "kite"
  (`probe/pam.py`), lock windows have a place, so `desk click/check` work on them.
