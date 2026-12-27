# Web Apps that share Brave: its process, its sign-ins, its session (27 December 2026, evening)

Owner, the first evening after 2026.12.24: "on web apps, give back and reload button on the title bar on the right" and **"also each app should sharing runtime and session with brave, like brave web apps"**.

So: a web app is a window of the Brave that the person uses anyway. Signed in there is signed in here. This turns the first design round (docs/WEBAPPS.md: a profile and a Brave of its own per app).

## Seen on a desk (Brave 159.1.101.68, 27 December)
- `brave --app=ADDRESS` with nothing else: a window of the running Brave, same process, cookies shared; app id `brave-<host>__<path>-Default`; there after 0.12 s. Brave with one page window and two app windows: 428 MB in all (before: 330 to 600 MB for each app).
- KiteOS draws such a window's title bar (kite-decor), so Back and Reload are in it already (`page_window` in kite-web-icon.hpp; keys KEY_BACK, KEY_REFRESH; plug-ins 0.5.46).
- A minimised window's page goes on believing it is visible: no `visibilitychange`. wlroots 0.18 has `wlr_xdg_toplevel_set_suspended`, Chromium knows the state, our Wayfire does not send it. (Looked at since: it is sent now, and Chromium **hides the page for it from version 160 on**; Brave 159 only answers. Until then the page of a window that is away draws nothing, and its timers run on.)
- Chromium since version 136 refuses a debugging pipe or port on the ordinary profile. So checks by a headless Brave (background.py, page.js) cannot be done in the shared session, and a second Brave on the same profile cannot run anyway.

## Design
1. **Each app chooses where it is signed in** ("Sign-in"): **Shared with Brave** (default for new apps) or **Its own** (as in 2026.12.24: for a second account of the same site). Changing it says what happens (signed in or not there; what was stored stays until "Clear its data"). Apps made in 2026.12.24 keep their own until the person changes it.
2. **The window (shared):** `brave --app=START` in the profile the person uses (Brave's last used one; "Default" when unsure). No flag that would differ from the person's own Brave, no setting of theirs changed. Opened again: its window comes to the front. Windows are told apart by app id: host and path of the start address; the shell finds the launcher for `brave-<host>__*-<profile>` by host, the longest matching path first; the launcher's StartupWMClass is the id for the start address. Two shared apps of one host and path are not possible: said when adding, "Its own" offered.
3. **In the background (shared):** the app's own window, put away. No second browser, no pipe:
   - The compositor keeps a window *away*: it is not drawn, not in the taskbar, Task view, window switcher, previews, Recent or casts, takes no focus, and is told that it is suspended, so its page is hidden and rests. Asked for before the window is there (it must never flash up), by app id and only for a window the shell has just started. Brought back it is an ordinary window at once.
   - **Stay connected:** closing the window puts it away instead (the page goes on, messages at once); opening the app is instant. At sign-in it is started away. **Now and then:** started away, or woken, for its time, then closed. **Off:** closed is closed.
   - Is Brave not running, a check starts it with that window alone; when the window is closed, Brave ends as always. The person may open Brave at any moment: it is the same process, nothing collides. Quitting Brave from its menu ends the connection; the shell says so on the page and begins again at the next moment, not at once.
   - What a check cannot know any more (requests, bytes): it ends after a time measured from what can be seen (window's title, notifications, the processes' processor time and sockets), at most the person's minutes. Say only what is known.
4. **Messages** come from Brave itself with the site's name in them: KiteOS gives them the app's name, icon and launcher by the site's address (notify.py), a click goes to Brave while it runs and opens the app at the address otherwise. The site's permission: asked by Brave as usual, once; the app's page explains it, and its switch "Notifications" is KiteOS's own (what the app shows).
5. **Suspended** for all minimised and put-away windows (a patch to kite-wayfire, with every toplevel that knows xdg-shell 6): saves power in every app that listens. Sound goes on; check that calls, music and downloads in a minimised Brave window do.
6. Nothing of the person's profile is read or written by KiteOS, but through Brave itself. Removing a shared app removes the launcher and its settings only, and says that the sign-in stays in Brave.

## Between the two halves (compositor plug-in `kite-away`, shell and Web Apps)
IPC methods, all on app ids and view ids as in window-rules/list-views:
- `kite-away/expect {"app_id": ID, "seconds": 20}`: the next new window with this app id is away from its first frame. Once; forgotten after the time.
- `kite-away/put {"view_id": N}`: puts a window away (its dialogs with it). `kite-away/bring {"view_id": N}`: brings it back, focused and raised, on the workspace in use.
- `kite-away/keep {"app_id": ID, "on": true}`: closing such a window by its title bar, the taskbar, Task view, Alt+Tab or Alt+F4 puts it away instead of asking it to close. A program that closes its window itself is left alone. `kite-away/close {"view_id": N}`: really closes.
- `kite-away/list` -> `{"away": [{"id", "app_id", "title", "pid"}], "keep": [ID, ...]}`. `kite-away/watch` on a connection of its own (as `wf.Watch(callback, method="kite-away/watch")`): from then on an event of the same form with `"event": "kite-away/changed"` whenever a window goes away, comes back or ends, or `keep` changes. New titles of windows that are away come as window-rules' `view-title-changed`, as for any window.
- list-views, and every view in window-rules' events, says `"away": true` for a window that is open and on no screen; its `output-id` is -1 then. It is `mapped` and a `toplevel`, so whoever counts windows has to look (`wf.order_views`). The list the taskbar gets (wlr-foreign-toplevel) does not have it at all.
- When the shell ends or starts again nothing is lost: the compositor keeps the state; when the plug-in is unloaded, everything away is brought back.

As built (plug-ins 0.5.47, kite-wayfire +kite5):
- `expect` may be called again for the same app: still one window, for the longer time; `"seconds": 0` calls it off; at most 600. The app id has to be the whole one.
- A window that was never shown opens in the middle of the work area, as a new one does.
- **A program may ask for its own window** (xdg-activation: a click on Brave's notification, a second start of the app). In its first three seconds away that is ignored, as every browser window asks with its first frames; later it brings the window back.
- `close` asks the program as its title bar would. A page with a "Leave site?" question then goes on running, unseen: is it in `list` a few seconds later, bring it back.
- **Signing out:** a kept window does not close when the shell asks through the taskbar's list or `window-rules/close-view`. Use `kite-away/close`, or call `keep` off first.
- A Wayfire from before the update has the plug-in without its methods until the next sign-in (`wf.methods()`): then the shell opens and closes web apps as ordinary windows.
- A minimised window's page is hidden one second after it was minimised, and in Task view and the previews it shows its last picture.
