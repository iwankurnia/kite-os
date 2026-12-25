# What the audit of the new Start must go through

Asked by the owner on 25 December 2026: "do audit in new start menu ya", then "also audit drag and drop between section, right click?". The auditor has not built it. Judge by the owner's three
pictures and "The owner's words since the pictures" in start.md, in that order of age: the newest word wins.

## Drag and drop, every way round (mouse, then a held finger)
Each: is it seen where it will land, does the panel or list scroll at its edges, what does Escape and a drop outside do (nothing may change), is it kept after closing Start and after a restart of the shell?

| From | To | Expected |
|---|---|---|
| Pinned | another place in the same row, and in the other row | arranged there; nothing else changes its order |
| Pinned | the middle of another pinned app | a new folder of the two, which opens or can be named |
| Pinned | the middle of a pinned folder; an open folder's panel | goes into it, at that place |
| Pinned | All Apps, Recent | taken off Pinned (the app stays installed), or nothing: one of the two, always the same, and seen before the drop |
| All Apps, Recent | Pinned: between two, on an app, on a folder, on the empty rest of a row | pinned there; folder; into the folder. There is no limit to pins (owner: "there is no limit for pinned apps"): with 40 of them too, and the page scrolls while something is held at its edge |
| All Apps | an open folder's panel | into it |
| All Apps | elsewhere in All Apps | nothing (it is by the alphabet) |
| an open folder | another place in it, its other pages | arranged; the page turns when held at the edge |
| an open folder | Pinned, both rows | out of the folder and pinned there; a folder with one app left, and with none, is tidy |
| an open folder | All Apps, Recent | out of the folder |
| a folder | another place in Pinned; onto another folder | moved; never a folder in a folder |
| any app | the taskbar, the desktop, a window, Start's foot and search field | as before the new Start, or nothing; no crash, no lost app |
| a search result, a file | Pinned, the desktop | as before, or nothing |

Also: an app dragged only past others (nothing moves for good), a drag while the other row is folded away under an open folder, a drag that begins on the badge, a double drag, Start closed or the app removed in the middle of a drag, 300 apps.

## Right click (and the Menu key, Shift+F10, a held finger), everywhere
On a pinned app, a pinned folder, an app in an open folder, the folder's head, an app and a folder in All Apps, a letter heading, the A to Z index, a recent app, the best match and its chips, a further match, a setting, a command, `>kill`, a file, the web line,
the foot (name, picture, CPU and RAM, Settings, Power), the empty card, the search field (cut, copy, paste). For each: the menu is there where it should be, opens beside its item and wholly on the screen, has only entries that make sense there
(Pin or Unpin, not both; "Pin to taskbar" or "Unpin from taskbar" as it is), **each entry is pressed once and does what it says**, Escape closes the menu and not Start, the keyboard comes back to the item, the item is marked while its menu is open.

## Looks and use
Beside the pictures; light, dark, high contrast; text 100, 125, 150 %; 1366x768, 1920x1080 at 125 %, 1280x720 at 150 %, 1024x600; tablet layout; on-screen keyboard; the foot against the old Start's sizes (owner: "the bottom section icon size and
font size should stay as before"); a folder opens directly under the row of its tile (owner). Every control by mouse, keyboard and finger, with a name for a screen reader; CPU and RAM opens Task Manager by each of them, and is plain words on the foot, with a background only under the pointer (owner).
Tiles and an open folder are a little see-through over the blurred wallpaper (owner), and their words keep 4.5 : 1 on a dark, a bright and a busy one. Long and odd names, 0, 5 and 300 apps, 0, 6, 40 and 100 pins, folders with 1, 8, 9 and 40 apps.

## Truth and safety
An empty, an old (2.1.87) and a damaged start.json; an older shell reading the new one; `>` runs exactly what was typed and only on Enter; `>kill` ends only the person's own processes of that app and asks first; an app installed or removed while Start is open; notifications' badges.

## Speed and battery
Opening, typing, unfolding and scrolling with `desk frames`; nothing at all while closed (strace or `/proc/PID/stat` over a minute); `desk check`, `desk long`, `desk log Traceback`; `tests/desk/stress NAME --only shell`.
