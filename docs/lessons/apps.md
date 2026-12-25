# Apps, video and toolkit: the phone's lessons on the desktop (26 December 2026)

The lessons' texts: `kite-os-phone/docs/desktop-lessons`. One line each: done / was there / left out and why / what only real hardware can show.

## RANKED's first lines
- **Paste moves what a web page's words name**: done. Plain words are copied, never moved (`kitefiles/names.py`, `parse_clipboard(plain=True)`).
- **One song whose name is not UTF-8 ends Music's scan**: was there (`kiteapps/music.py`: `file_uri` works on bytes, titles go through `names.shown`; 2026.12.19).
- **`test_start_app` twice in test_phone_client.py**: done, both run. No other test file has a name twice (looked through with `ast`).

## Files' interrupted copies and undo in several steps, read again
- Continue put a folder into one of the same name that was there before the copy, without a question: it asks, as the copy itself did.
- Continue asked about each link it had made itself, and about files on drives that keep no dates.
- Two windows could continue the same copy in the moment before the first had written its note.
- A Continue that ended for want of room, and a copy whose stick was pulled out, are offered again when there is room or the stick is back.
- Half files of a "keep both" name stayed. The card's bar stood still while files that were there were passed over.
- Ctrl+Z twice in a row reversed two things at the same time, though the first may need the second. They wait for each other now.
- "Undo" on the notice "Moved to the Trash" undid whatever came last, a rename for instance: it undoes what the notice names.
- An undo that is stopped keeps the rest for the next Ctrl+Z, also inside one large file.
