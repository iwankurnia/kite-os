# Start, refined (owner, 25 December 2026: three pictures, "lets refine start menu", "include that in this release")

The pictures are the owner's own (1: a search for "code"; 2: a folder opened; 3: Start as it opens). They show the look and the parts; some words in them are
stand-ins (App Centre and Brave both "Alt+B", ONLYOFFICE ">code"). Rule for all of it: **what is shown is true and works.** Where a picture cannot be taken by the letter, the
decision and its reason stand here.

## As it opens (picture 3)
- **Card** as now (580 x 600, 12 px corners, frosted; room above the on-screen keyboard and on low screens as `fit_room` gives), more air: 20 px at the sides.
- **Search field**: a rounded rectangle, 36 px high, "Search apps, files, or type >command…"; at its right a key chip and a `>_` button that puts ">" into it. The chip says **Super**, which opens
  Start. (Ctrl + Space in the picture: taken by editors for completion and by input methods; a key for all of KiteOS there would break them.) With the focus: accent outline and a soft ring, as picture 1.
- **Pinned & Recent**: white cards in a row of five, icon 40 px, name in up to two lines, a small number at the top right. What the person pinned comes first, in their order; what was used last fills the row. Pins may take a second
  row (ten). **Alt+1 to Alt+9** open them (a bare digit goes into the search, as every other character).
- **All Apps**: by the alphabet in two columns, letter headings, 32 px rows with a 20 px icon; at the right the **real** keyboard shortcut of the app, where it has one: KiteOS's own (Files Super+E, Terminal, Task Manager, Settings ...) and those
  made in Settings > Keyboard. Right click > "Keyboard shortcut…" goes there. An index A to Z at the right edge: a click or a drag jumps, letters without apps are pale; other scripts and digits under "#".
- **Foot**: picture and name (opens Your account); **the desktop's name** with a dot and "+": the name opens a list of the desktops to go to, "+" makes a new one; **CPU and RAM** (opens Task Manager), read from /proc every 2 s only while
  Start is open; Settings; Power. A right click on the foot chooses what stands there: Desktop, Downloads (picture 2: opens the folder), Processor and memory. Desktop and processor/memory are on at first.

## A folder (picture 2)
- A folder is a card with four small icons and a chevron. Opened, it unfolds **in place** under the pinned row: folder symbol, name with a pencil to rename, "(8 items)", **Launch All** (asks above eight), **Esc**; four in a row with numbers (Alt+number
  while it is open), pages with dots when there are more than eight, "Page 1 of 2". What was under it moves down.
- Folders in All Apps ("More settings", "System", those not pinned) are rows under their letter and unfold under their row the same way.

## A search (picture 1)
- **Best Match**: a card with an accent edge: icon, name, "Application · /usr/bin/code", an Enter chip; under a line its actions as chips: the launcher's own (New Window, New Private Window ...), and the last files opened with it (GTK's list of recent
  files, "Open Recent: name", at most two).
- **Apps**: further matches as rows. **Commands & Actions**: `>name` (run it in Terminal) when the search is the beginning of a program; `>kill name` "End 3 running instances" while it runs (asks once more in the row; ends it as Task Manager does); a few
  known safe ways to start an app from a small table that ships with KiteOS and is checked (VS Code without extensions ...). Matching **settings pages** as now. Each row that is in sight gets an **Alt+letter** that works.
- **Matching Files**: symbol by kind, name, folder, "12 KB · 2h ago". "Show more in Files" and the web search stay, last.
- **">" first**: a command: programs that begin so, and the last commands run from here (kept on this computer, 20, can be cleared). Enter runs it in Terminal, which stays open; Ctrl+Enter without a window.

## What must stay
Opening at once (prepared and cached), 140 ms, no work while closed; badges of notifications; the phone's apps; drag to pin, to arrange and to make a folder; Edit launcher, Uninstall and the rest of the right-click menus; typing anywhere searches;
the tablet layout and touch; dark mode, high contrast, large text, reduce motion; screen reader names; the taskbar's "start" and "start-search" actions; other words and formats by locale.
`~/.config/kite/start.json` is kept and read by an older version too: new keys only (`pinned`, `foot`, `commands`). First time: the person's own folders are pinned, nothing else; "Pinned & Recent" is filled by what was used last (a new account: KiteOS's favourites).
