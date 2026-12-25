# Audit: the shell (taskbar, Start, Quick settings, notifications, Task view, desktop, dialogs, tablet layout, keyboard)

Kept current at every commit. Rules: docs/AUDIT-2026-12-25.md.

## Mended
- wf.py: a connection to the compositor that was cut (its socket full while the shell stood still) opens again after a second and its owner looks
  at the state anew (taskbar covering, layouts, Task view, Sticky Keys, "Not responding", Mica); a length after a cut is not believed. tests/shell/test_wf_watch.py
- Clipboard card (Super+V): a switch in the head, as in Quick settings' pages, instead of a "Turn on" button (the hotspot's "Turn on" answers a
  question with Cancel beside it, and "Turn on Wi-Fi" in Cast is the remedy for an error: both stay buttons); a small picture is no longer blown
  up and blurred; the chosen row no longer goes wholly blue for a moment (the theme's shadow fade)
- Quick settings, Wi-Fi: the password being typed was wiped at every change of the list during a search (each refresh built the row's inside anew);
  rows no longer move from under the pointer or while one is open (new networks come last until the pointer leaves); a row opened at the list's
  end comes wholly into view (Connect was below the edge); WPA3-only, WEP and open-but-encrypted networks connect with the right kind of key, a
  work network (802.1X) says that Settings asks for the user name; the switch goes back when it is refused (Wi-Fi, Bluetooth)
- Quick settings, Bluetooth and VPN: the button under the pointer was made anew every 300 ms during a search, so presses were lost; a device that
  would not disconnect said "Could not connect"
- Quick settings: tiles, sliders, page switches and the password field have names for a screen reader; the page dots can be hit (18 px) and
  reached with Tab, Page Up and Page Down turn the tiles' page (the second page could not be reached by keyboard); the search ring is as large
  as the Refresh arrow
- Quick settings on a small screen (720 or 768 px at 150 %, large text, Now playing above): the card ran off the screen and its strip lay over the
  list; a page now holds as many rows of tiles as fit, and every list scrolls sooner
- Smallest words of the taskbar, Quick settings, calendar and notifications 11.3 px -> 12 px; explanations wrap instead of being cut at 125 %;
  the hotspot's "Made when you first turn it on" was cut; the chosen one of a list is told to a screen reader
- tests/desk: --scale was forgotten when the shell read its settings (every desk ran at 100 %)
- Notification cards: a body of many short lines made a card taller than the screen; cards that together do not fit leave oldest first (into the
  list); three long buttons no longer make the card wider; cut buttons have tooltips; no hyphens put into long words
- Notification list: "Show all" and an action button also counted as a click on the note (it was opened or marked read), and any new notification
  folded a text shown in full; rows that did not change stay, so a press is not lost
- Start: long words without hyphens; Menu and Shift+F10 open a tile's or a file's menu; a long search or file name does not widen Start; a folder
  name that cannot be used goes back to what it was
- Desktop: icon names (and their cells) follow the text size; a long file name wraps in its dialogs, as in the password, "Not responding" and
  permission dialogs, whose fields have names for a screen reader
- Task view: a taskbar preview left open lay over the windows it shows; none opens while it is up
- Taskbar: a program without an icon has the same one as in Task view, not an outline of a window; long app names are cut in the menu
- Emoji: a long name made the card wider; Start, emoji, dialogs: no dashed line at a field's edge when the text goes on; pale words (Start's and
  Task view's hint, "No apps match", a file's folder, the calendar's day names) are dark enough to read

## Left / could not check

## Proposals
