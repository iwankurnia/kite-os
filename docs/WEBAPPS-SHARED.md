# Web Apps in profiles: Brave's own process and sign-ins, and further ones beside it (27 December 2026, evening)

The owner, on the first evening after 2026.12.24:
- "each app should sharing runtime and session with brave, like brave web apps";
- "for multiple login what about this, I can choose the runtime env/profile, "Default" one is same as brave, but I can add more env, so secondary apps will share 1 runtime if they're in the same secondary env";
- on "if you quit Brave, or it crashes, all shared apps close with it": "can we fix that, since brave web app dont close when I close brave app";
- on checks that are judged from outside: "give timeout time that i can configure".

So a web app is a window of a Brave: of the person's own, or of a further one that all apps of one profile share. This took the place of the first round (docs/WEBAPPS.md: a Brave and a sign-in for each app, and one without a window for the background).

## Seen on a desk (Brave 159.1.101.68)
- `brave --app=ADDRESS`: a window of the running Brave, same process, same cookies, in 0.1 to 0.3 s. With no Brave running: that window alone, no Brave window beside it; when it is closed Brave ends.
- The window's app id is `brave-HOST__PATH-FOLDER`: host without its port, the path of the address *it was started with* with `_` for `/`, and the folder of the profile (`Default`, `Profile_1`, `kite-work1a2b`). It stays when the site leads on to another host (a sign-in page).
- Closing Brave's ordinary window leaves the app windows open, also when it was the only one.
- Chromium since version 136 refuses a debugging pipe or port on the ordinary profile: nobody looks into its pages from outside, KiteOS neither.
- **How a Brave went can be told by its lock.** Ended by its menu or with its last window it takes `SingletonLock` away; killed, crashed or ended by SIGTERM (out of memory) it leaves that link behind, naming its pid. Windows and process go within 30 to 70 ms of each other, in either order: too close to judge by.
- After a crash Brave asks its questions ("quit unexpectedly", tabs to restore) in its own first ordinary window. An app window that came back before does not take them away; the tabs of the session before are kept as well.
- Its settings pages cannot be opened from a command line (chrome://settings/... is ignored). So the page says where to look: the site in an ordinary window, the sign at the left of its address.
- An untitled page is called by its address (`HOST/PATH`), Brave's own page for a site that cannot be reached by the host alone.
- A page's question ("Save as" of a download it began by itself) is away with its window, and would come up on the screen when only the window is closed: it is closed first.

## As it is built

1. **Profiles.** Each app is in one. **Default** is the person's own Brave: its process, its session, its sign-ins, started as they would start it, with `--profile-directory` said (the person of Brave's that was in use when the app was added; the one thing read of Brave's files is `profile.last_used`). **Further ones** ("Work") are each a Brave of their own with a folder of their own, `~/.local/share/kite/webapps/profiles/ID` (0700): one process and one session for all apps in it. The same mechanism for all; only the command line differs (`brave.command`): `--user-data-dir=FOLDER --profile-directory=kite-ID`, its cache (100 MB at most) and no first-run pages. When a further profile is new its usage statistics and "run in the background" are switched off, once; from then on its settings are the person's.
   - **Adding an app:** "Profile", Default first ("Your Brave. Signed in there is signed in here."), the others, "New profile…". Two apps of the same host and path cannot be in one profile (their windows and sign-ins are one): then a free profile is chosen at once, or it is said that one is needed. An app of the same name in another profile is called "WhatsApp (Work)" unless the person says otherwise.
   - **On the app's page** the same choice; before it changes, it is said what that means (sign in there, or signed in already; what the site stored stays in the old one). The app's windows are closed first.
   - **The page "Profiles"** (from the list of the apps, or `kite-webapps --profiles`): each with its apps, "Open in Brave" (an ordinary Brave window in it, for settings, passwords, extensions), Rename, Clear, Remove. Removing names the apps in it; they go on in Default, or go too. Default has "Open in Brave" only.
   - **From 2026.12.24:** each app's own folder is a profile with the app's name now, where it lies (`~/.local/share/kite/webapps/ID/profile`, folder `kite-webapp-ID`), still signed in. Nobody has to do anything. Other apps can join it, the app can move to Default, and the folder stays until the profile is removed.
2. **Windows.** Opened again, the app's window comes to the front, from wherever it is. Whose a window is (`store.find`; the same in the plug-ins' `kite-web-icon.hpp`): the same host and profile, then the longest path the window's begins with, else any app of that host. The taskbar, Start, Task Manager, notifications and the window switcher go by that. Brave's ordinary windows and the apps it installs itself belong to nobody. In Task Manager a further profile is one line, "Web apps: Work" (the app's name when there is one in it), and Default is Brave. "End" in Start closes the app's windows, never its Brave.
3. **In the background** it is the app's own window, *away* (below): no second browser, no pipe.
   - **First a person says that the site may send messages.** A site asks for that by itself. In a window that nobody sees nobody answers, and after the fourth time Brave refuses it for a week, in the person's own Brave too. So when the background is switched on, the page asks for one step: open the app; at Brave's question choose “forever” at “Remember my decision” (it stands at "until I close this site", and is gone half a minute after the window otherwise), then “Allow”; then "Yes". A message that is surely the app's says it as well. Until then nothing is opened unseen, the list says "Waits for you: open it once", and the app's picture has a mark. It counts for the profile and the person it was said in. **In a further profile nobody is asked:** its folder is KiteOS's own, and the permission is written there before its Brave starts, for a site that has no entry yet.
   - **A question that nobody sees** (a permission, a dialog, `alert()`, which stops the page) ends a check at once. The app is told of once, gets a button on the taskbar that asks for attention, and nothing is opened unseen before somebody has opened it. A connected app keeps its window: opened, the question is there.
   - **One person of Brave at a time.** An app in Default belongs to the person of Brave it was added as. While another is in use nothing is opened unseen for it: its window would make its person the one that links open with. In a Brave with several people nothing is, either, in the first half minute after one of its windows has come: who that is, Brave writes down some seconds later.
   - **The page's own process is watched** (found by what has worked since the window came, followed by a descriptor). When only that ends, as memory runs short, the window looks as before and is dead: it is made anew, at most twice in ten minutes.
   - **The person's Brave is never harmed.** A start that gets no answer from the Brave that runs takes it for dead after 20 s and ends it, tabs and all: that is Chromium. So one that is known to stand still is not asked, and a start of ours that has not handed over its window after 10 s is ended itself, only what we have started. (Tried with a stopped Brave: there with its window afterwards.)
   - **What somebody has used is not paused.** In Battery saver, or on a paid connection, a connected app whose window a person has had since it was made stays connected: something may be typed in it, and it would come up with "Leave app?". The page says so. The others are closed.
   - **In Brave's history each check is a visit,** and "Reopen closed tab" may open the app. Nothing on the command line prevents it. The page says so at "Now and then", and that Stay connected does without it: in a Brave that runs anyway a connected app costs its page and little more.
   - **Sound is not muted.** A page that nobody has touched may not play in Brave (tried), and muting cannot be kept to one page of a browser.
   - **Stay connected:** closed, the window goes away instead and its page goes on; opened, it is there at once. At sign-in it is started away, 25 s after the desktop, one after the other. **Now and then:** opened away for a while, then closed. **Off:** closed is closed.
   - **"Close it after":** 30 seconds, 1, 2, 3 (at first), 5, 10 minutes, or a time of one's own from 15 seconds to 30 minutes. It is a hard limit, by a clock nobody can set, from the moment the page's window is there. The minutes stored by 2026.12.24 stay valid; nonsense in a record means 3 minutes.
   - **"Close it sooner when the site is quiet"** (on at first; off: always the whole time, exactly). Quiet is judged from outside: the page's processes use less than 2 % of a core for 10 s (more on a slow processor, by a small sum it is given first), and no message came; never before 40 s. The page's processes: those that came with the window, and those that had done next to nothing until then, as Brave keeps an empty one ready and takes that. A page that shares a busy process with others of its site cannot be told apart: its check ends after 40 s, or 10 s after its last message. And a site that only waits for its server looks quiet. The page says that this can be wrong, and what to do. (Seen: a chat that asks every second 0.5 to 1.5 % of a core; a page that loads something five times a second 1.5 to 4 %.)
   - **What is not known any more:** what the page asked for, how many bytes came, the icon's badge, whether the site answered with an error. "It asks for your sign-in" and "the site could not be reached" are read from the window's title alone ("Sign in …", "Log in …", the bare host): a guess, said only of an app that has told something before, once a day.
   - The rules stay as they were: one waker for all apps, one check at a time, rests after each round, nothing while offline, behind a sign-in page, on a paid connection, in Battery saver as chosen, or with a locked keyring (unless that Brave runs already: it has its passwords). The page's sentence about how often it really looks counts with the time chosen.
   - A page that could not be loaded is opened anew when the network is back or the computer wakes; one that was loaded sees that for itself.
   - After the update to this version, windows can be put away from the next sign-in on. Until then nothing is looked at, and the page says so.
4. **Messages** come from Brave itself, with the site's address and nothing about the window. `notify.py` shows one as:
   - **the app's** (name, icon, launcher), when the app has a window, open or away, in the browser that sent it and no other app of that host has one. Also while an ordinary Brave window is open: a tab of the same site would be called the app then, which harms nobody;
   - **one of two apps' of a host** (mail and calendar), when a word of its address or its window's title is in the message and not the other's; else with the site's name and the first one's icon;
   - **Brave's, untouched**, when no app of that host has a window. (So is what a page says in the tenths of a second before its window is there. One that has just closed still counts for three seconds.)

   Nothing is kept back in doubt. "Show its notifications" off, at most 20 a minute, and a greeting that goes to the list only from the second time on: all three count only with no ordinary window of that browser open and one app of the host. Else a silent app's message is shown as Brave made it.
   **A click** goes to Brave. Can nobody else have sent the message, the app's window comes to the front at once. Else Brave has 1.2 s to bring its tab or window (one that is away and asks to be seen is brought), and then the app's window comes. The app is opened only when it has no window, nothing came, and no window of Brave's was in front already. Once Brave has ended, a click in the list opens the app.
   - **"Show its notifications" off:** none are shown; while a window of Brave's own is open they may still come in Brave's name.
   - **Permission** is Brave's, asked by the site as usual, once for each profile. KiteOS does not look whether it was given: a person says so (3). The switch "Show its notifications" is KiteOS's own.
   - "3 unread" is told from the title, when no message said it.
5. **Suspended:** windows that are minimised or away are told that nobody sees them (docs/lessons/webapps-away.md). Brave 159 answers and does not hide the page: `visibilityState` stays "visible", the page has no focus and draws nothing, its timers run on. Chromium does it from version 160 on.
6. **Safety.** Nothing of the person's own profile is written, and nothing but `last_used` read. Removing an app removes its launcher and settings; its sign-in stays in its profile, and that is said.
7. **When a Brave goes** (each profile by itself; the others do not notice):
   - **A crash, a kill, out of memory** (its lock is left behind): after 3 s the apps that had a window have it again, where it was, and those that were away are connected again; told once ("Brave stopped and was started again. Mail is open again. Chat is connected again."). At most twice in ten minutes; then it says "Brave keeps stopping" and leaves it.
   - **Exit in Brave's menu, or its last window closed** (no lock): only the connected ones come back, away, after 20 s, and nothing is said.
   - **Ended in Task Manager:** half an hour of quiet.
   - **"Relaunch" and "Restore":** Brave opens the windows it had by itself, the apps' too. Those that were away are put away as they come; second ones are closed after a second and a half, the older ones stay. That holds for ten minutes after a crash and once, for the windows of several apps at one moment, or for a single one that came while a window of Brave's own was in front, as its question is. A page's own windows (a call, a sign-in) are never closed.
   - Not while the computer shuts down, and not without a Brave. While Brave is being updated (its program is younger than a minute) it waits that minute.
   - Whether a page was in the middle of something is lost with it, as in any browser: a form that was half filled in is empty.
   - **Cookies.** Clearing Brave's cookies signs the apps in Default out as well, also when Brave is set to clear them each time it is closed. The app's page says so; nothing can keep a shared sign-in then. An app that stays connected keeps Brave running, so that setting takes effect later than it would.

8. **Closing.** A window that is closed and still there after three seconds asks something ("Leave app?"): it is brought to the person. An app is not moved or removed, and its profile not cleared, before that is answered; that is said. A window stays expected for ten minutes, so one that Brave shows late does not come up over somebody's work; one that is away for nobody is closed.
9. **Another browser than Brave:** Chromium, Chrome, Edge and Vivaldi open web apps, but nothing unseen, as their windows were never tried.

| Where | What |
| --- | --- |
| `kite-webapp open, check, stay, stop ID`, `brave PROFILE` | the program behind it |
| `kitewebapps/store` | records, profiles, whose window, what 2026.12.24 made (`migrate`) |
| `kitewebapps/brave` | command lines, which of its processes run, how one ended |
| `kitewebapps/away` | a window put away: a check, a connection |
| `kiteshell/webapps.py` | the one waker; watches windows and browsers (events of the compositor, one descriptor for each browser, no polling) |

## Costs
Real Brave 159 on a desk, small pages, memory as PSS (what each shares is counted once):

| | memory |
| --- | --- |
| Brave with one ordinary window | 375 MB |
| the first, second, third app in Default | + 27, + 8, + 16 MB: 426 MB in all |
| the first app in a further profile, beside that | + 158 MB |
| each further app in it | + 13 to 14 MB |
| for comparison, 2026.12.24: three connected apps, each with its own | 500 to 550 MB, beside Brave |

Real sites take more, each its own page's memory: that part is the same in any profile.

| | processor |
| --- | --- |
| three connected apps, away, each asking its server every second | 0.6 s a minute (1 % of a core); the shell and the compositor nothing that can be measured |
| a check when Brave does not run | 2 to 3 s for Brave's start and the page, then next to nothing until it is closed |
| a check when it runs | only the page's own |
| the program of a check (`kite-webapp`) | one Python process for its time |
| without a web app | one file monitor; with one, two quiet connections to the compositor; titles of windows are listened to while an app is connected |

Seconds, on this laptop: the first window with Brave not running 1.3 to 2.4, with it 0.6 to 1; one that was away 0.1 to 0.5; back after a crash 3.6 to 5.

## Not tried, and open
- With somebody signed in, on real sites: how long a chat needs until it has brought what is new. 40 s at least are given.
- Real hardware, a real sleep, a real update of Brave while apps are open (the minute's wait is tested with a pretended clock only).
- Brave from Chromium 160 on hides the page of a window that is away: its timers slow down after a minute. What that does to checks and connections has to be looked at then.
- After a crash with a maximised window: Brave itself remembers that it was one; KiteOS puts back the place of ordinary windows only.

## Between the two halves (compositor plug-in `kite-away`, shell and Web Apps)
IPC methods, all on app ids and view ids as in window-rules/list-views:
- `kite-away/expect {"app_id": ID, "seconds": 20}`: the next new window with this app id is away from its first frame. Once; forgotten after the time.
- `kite-away/put {"view_id": N}`: puts a window away (its dialogs with it). `kite-away/bring {"view_id": N}`: brings it back, focused and raised, on the workspace in use.
- `kite-away/keep {"app_id": ID, "on": true}`: closing **the app's own window** by its title bar, the taskbar, Task view, Alt+Tab or Alt+F4 puts it away instead of asking it to close. A program that closes its window itself is left alone. A page's pop-outs (`window.open()`: calls, a message being written, a sign-in) have the same app id and close as ever. The app's own window is the one that was `expect`ed, or else the first that came while there was no other. `{"view_id": N, "on": true}` names it, for whoever knows better (both together are possible). `kite-away/close {"view_id": N}`: really closes.
- `kite-away/list` -> `{"away": [{"id", "app_id", "title", "pid", "own", "asks", "popup"}], "keep": [ID, ...], "own": {ID: view id, ...}}` (`own` at the end: of the apps in `keep` that have a window now, away or not). `kite-away/watch` on a connection of its own (as `wf.Watch(callback, method="kite-away/watch")`): from then on an event of the same form with `"event": "kite-away/changed"` whenever a window goes away, comes back or ends, `asks` or `popup` changes, or `keep` does. New titles of windows that are away come as window-rules' `view-title-changed`, as for any window.
- **`asks`**: the window waits for somebody: a dialog is open over it, or its program has asked for attention or for the focus. Brave does that for a page's `alert()`, which stops the page: no messages until it is answered. The shell should show it (the app's icon asks for attention); it is over when the window has been brought.
- **`popup`**: something one can click is open over the page: a pop-up (`xdg_popup`), or a part of the window that takes clicks (a subsurface), which is how Brave 159 asks for a site's permissions. It is not drawn while the window is away, stays open, and is there when it is brought. Menus are closed when a window is put away.
- list-views, and every view in window-rules' events, says `"away": true` for a window that is open and on no screen; its `output-id` is -1 then. It is `mapped` and a `toplevel`, so whoever counts windows has to look (`wf.order_views`). The list the taskbar gets (wlr-foreign-toplevel) does not have it at all.
- When the shell ends or starts again nothing is lost: the compositor keeps the state; when the plug-in is unloaded, everything away is brought back.

As built (plug-ins 0.5.49, kite-wayfire +kite5):
- **A window is away or it is not.** A program that enters or leaves the full screen while its window is away hears that it is so, and it is so when it is back. Whatever puts such a window on a screen without `bring` has brought it: it is off the list. `bring` answers with an error when it could not.
- `expect` may be called again for the same app: still one window, for the longer time; `"seconds": 0` calls it off; at most 600. The app id has to be the whole one.
- A window that was never shown opens in the middle of the work area, as a new one does.
- **A program never brings its own window** (xdg-activation, `window-rules/focus-view`): it `asks`, and the shell decides. What every new window asks for as it is made does not count (half a second for one that was expected). `asks` that is true already does not come as a new event.
- `close` asks the program as its title bar would. A page with a "Leave site?" question then goes on running, unseen: is it in `list` a few seconds later, bring it back.
- **Signing out:** a kept window does not close when the shell asks through the taskbar's list or `window-rules/close-view`. Use `kite-away/close`, or call `keep` off first.
- A Wayfire from before the update has the plug-in without its methods until the next sign-in (`wf.methods()`): then the shell opens and closes web apps as ordinary windows.
- A minimised window's page is hidden one second after it was minimised, and in Task view and the previews it shows its last picture.
