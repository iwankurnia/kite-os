# Audit 25: web apps in profiles (27 December 2026, for 2026.12.25)

Audited: 2c7f9fee, by somebody who had not built it. No product code was changed. The compositor's half has an audit of its own (audit-25-away.md on claude/webapps-away); its known faults are not repeated.
Used: the real Brave 159.1.101.68 on a private desk with a small site, a home made by 2026.12.24's own code, the Keeper's pretended world and the tests' container. Never the owner's Brave.
The scenes are on the owner's laptop, `kite-os-wt/film/audit-shared/` (names in brackets). `W` = packages/kite-shell/usr/lib/kite/webapps/kitewebapps, `K` = .../shell/kiteshell/webapps.py, `U` = .../apps/kite-webapps.

**In one sentence:** profiles, the upgrade, the return after a crash and the costs are good; but a window that nobody sees also answers questions that a person should have answered, and KiteOS takes "the window is there" for "it works".

## To mend before the release
| | What happens | How it was seen | Cause | Mend |
|---|---|---|---|---|
| **1, high** | **Four checks and the site's messages are blocked for a week.** A site that asks for notifications by itself does so in a window nobody sees; the window closes, and Brave counts that as "ignored". After the fourth time it refuses for 7 days, in the person's own Brave too. Whoever then opens the app is never asked, though KiteOS tells them "When Brave asks … choose Allow" | [e17]: page with `Notification.requestPermission()`, five checks: `default` four times, then `denied`; opened by the person: `denied`, no question; Preferences: `ignore_count: 4, ignore_embargo_days` | away.py `look`: a check is made before anybody has allowed or refused; "Now and then" can be chosen while adding, before the app was ever opened. One more is counted each time a connected window closes with the question open | No check and no connection while the site's permission is still open. It can be known: read the origin's entry under `content_settings.exceptions.notifications` (reading only, as `last_used`), and `permission_autoblocking_data` to say "Brave has blocked it". At the least: nothing in the background until the app has been opened once (`state.opened`), and the page says "Open it once and allow its messages". In a further profile KiteOS may allow it itself, as 2026.12.24 did |
| **2, high** | **"Connected since 22:37" while the page is dead.** When only the page's process ends, the window stays: no messages from then on, and the person finds a dead page when they open it. It is what the out-of-memory killer takes first (`oom_score_adj` 300, Brave itself 0), so with little memory it is likelier than a crash of the whole browser, which is the case that was looked after | [e4]: renderer killed, 25 s later no request, title and list unchanged, page says "Connected since" | K `settle`: a window with a title counts as connected; no event is looked at that says the page has gone | `kite-webapp stay` knows the process that came with the window (`Window.used`): hand its pid to the shell, which follows it with a pidfd as it does Brave's (no polling), and opens the window anew when it ends; count it like a crash (Comebacks). During a check: result "it did not work", made again once |
| **3, high for whoever has several persons in Brave** | **A check changes who Brave is.** An app of person A is looked at while B is in use: from then on a link, or Brave's own icon, opens as A. With Brave closed and with it open | [e3], [e20], and [e21] without a check: `last_used` "Profile 1" becomes "Default"; the link opens there and is in that history. Without a check it opens in Profile 1 | brave.py `command`: `--profile-directory=A` makes Brave note A as used last. The design says nothing of the person's is changed | Not in the background for an app of another person than `person_in_use()` when Brave has more than one (and say so on its page), or keep the choice of person out of Default: each further person is a profile. The page should name the person in any case; today it says only "Your Brave" |
| **4, high** | **Messages of an ordinary Brave tab are taken for the app's.** They carry the app's name and icon; with "Show its notifications" off **the tab's messages are gone too, without a word**; more than 20 a minute are dropped. A click, with that tab in front already, opens the app's window as well: two of them, where WhatsApp Web for one goes on in one window only | [e5], [e6]: a tab at the app's address, no app window: named "App mail1"; switched off: not even in the list; clicked: the page hears it, 1.2 s later a second window | K `of_message` goes by process and site only; K `clicked` compares what is in front | In Default: the app's only while it has a window (open or away), else Brave's own. When both are there it cannot be told: name it, but do not swallow it. Do not open the app when the window in front is that browser's |
| **5, medium** | **An app's switch rules other sites and other apps of the same host.** Outlook mail and calendar are two apps: the calendar connected and silent, the mail looked at: the mail's message comes as "Calendar", or, switched off, not at all, and the check does not hear of it. An app "google.com" that is silent silences mail.google.com in Brave | the Keeper's world, `test_zz_audit.py` k8 | K `of_message`: the first that has a window, else the first by name; a host and everything under it | Only the same host. Of several apps of one host: the one being looked at just now (its `.heard` file), then the one whose window came or was used last; silence only when all of them are silent |
| **6, high** | **A window away is forgotten when its page asks "Leave app?".** A connected app with something typed in it, then switched off (or paused, or its address changed): it stays, unseen, with the question on it, in no list, and Brave cannot end. The design asked for "still there a few seconds later: bring it back" | [e4]: typed, closed, switched off: 16 s later in `kite-away/list`, the page stands still | K `close_away`, `drop`, `end` order the closing and do not look again; only `kite-webapp stop` does. With `end()` the link also stays `ours` for good | After `kite-away/close` one timer of about 3 s: still there → `bring` |
| **7, medium** | **After "Relaunch" in Brave (its updates) the connected apps' windows come up on the screen**, and stay. After a crash, **"Restore" in Brave's question opens every app a second time**, the put-away ones in sight | [e12]: `brave://restart`: "conn" was away, is seen, 30 s later still. [e16]: Restore: chat twice, conn away and seen | Brave restores app windows itself, without `expect`; K `mapped` takes any window as opened by a person | A window of an app that was away when its browser went, and that comes from a new browser within half a minute without `open` having been asked: put it away. A second window of the same app from Restore: close the newer one, or the one that was away |
| **8, medium** | **A window that is late comes up over the person's work, with the keyboard.** Is Brave's window not there after 25 s, the check gives up, and nobody expects it any more | [e5]: Brave stopped for 27 s: result "it did not work", then the window seen and active. On a Chromebook that starts and updates at once this is thinkable; how likely was not measured | away.py `COMES` is both the patience and the time of `expect` | `expect` for longer than the patience (up to 600 s are allowed); when it gives up, the window that comes is closed: `Real` sees it in `kite-away/changed` |
| **9, medium** | **Moved to another profile, or its profile cleared, a connected app is not connected for half an hour**; its page says "Not connected now" and no reason | [e19]: from Default to Work with Brave open: nothing in 70 s; the Keeper: 1805 s. [e18]: "Clear…": nothing in 40 s. (Did the browser end with the window, it is 20 s) | `kite-webapp stop` writes `ended`, brave.py `end` writes `PID.ended`: both mean "a person wants quiet" | Stop for a move or a clearing without these notes; or K `read`: another profile, address or person takes `link.timer` away |
| **10, medium** | **Any window that changes its title makes every check last the whole time**, and "it took all its time" is said. A terminal with a turning sign is enough. Three minutes instead of 40 s is four times the power | [e7]: a calm page alone 41 s; beside a window with ten titles a second 75.5 s, the limit then set, "limit" | `Events` wakes at every title of every window; `Quiet.look` divides one tick of 10 ms by 0.1 s: 10 % | Look at the processor at most every `EVERY` s, whatever woke it. And hear titles of the app's own window only, or none: the title is read at the end anyway |
| **11, medium** | **Each check goes into the person's history as a visit and into "recently closed".** Ctrl+Shift+T after a check opens the app instead of the tab they had just closed; Brave's new tab shows the app as a favourite. 96 a day would push the tabs a person has closed out of the list (by reasoning) | [e2]: tab closed, one check, Ctrl+Shift+T: the app's window. `History`: visits counted | the check is an ordinary app window | Nothing on the command line was found that prevents it. Say it, or make "Now and then" for apps in Default a window that stays (Stay connected) and advise a further profile for the rest |

## Smaller
| | What | Cause and mend |
|---|---|---|
| 12 | **Move:** (a) the page asks "Leave app?": the app is moved all the same, and the old window belongs to nobody when one chooses Cancel [e11]; (b) Back pressed while its window closes: closed, **not moved**, nothing said (seen); (c) the question does not say that open windows close | U `move`/`stopped`: look at the exit status; write the record even when the page has gone; one more sentence |
| 13 | **Remove a profile whose app cannot go to Default:** the box "Keep the app" is greyed, and nowhere is it said that WhatsApp (Work) itself is removed | U `remove`: "The app WhatsApp (Work) is removed too." Or offer another profile |
| 14 | **Chromium, Chrome, Edge or Vivaldi instead of Brave** (`BROWSERS` allows them): by reading, `window_class()` always begins with "brave-", theirs begin otherwise, as `store.BROWSERS` knows. `expect` and `keep` then miss: **each check would be seen on the screen**. No such browser was here to try | store.py `window_class`: the prefix of `brave.find()`; or say that only Brave is supported. Brave as a Flatpak or Snap is not found, and "is not installed" is then not true |
| 15 | Opened twice within the first second (0.4 s apart, Brave not running): two windows of the app | away.py `open`: a short lock for each app, or `returning`-like note "is being opened" |
| 16 | A shell that starts again closes nobody's window: one that is away and belongs to an app that is "Off", or to a check that was killed, stays (`test_zz_audit.py` k6; for "Now and then" until its next check). Check killed after the app was switched off: the same | K `seen`/`plan`: away, not connected, and no `checks.lock` held: close |
| 17 | The apps' windows did not come after a crash: hours later, when the person opens one, "Brave stopped and was started again. Chat is open again." (k12) | K `returning`: forget it after a minute |
| 18 | The first person ("Default") was deleted in Brave: opening the app makes a new empty one | away.py `with_person`: ask the folder for "Default" too, when `Local State` is there |
| 19 | A profile's folder that is a link: "Remove" deletes the record, leaves link and sign-in, and says nothing. (What the link leads to is not touched: right.) The same for any error, as `ignore_errors=True` | store.py `forget_profile`: unlink a link; look afterwards, and say what is left |
| 20 | From 2026.12.24, by reading: at the first opening each app says "When Brave asks … choose Allow". It never asks, as the old version had allowed it | brave.py `migrate`: note `opened` |
| 21 | A minimised window comes back unminimised after a crash [e12]. Mail and Calendar of one site are both offered as "Outlook" and are then two equal names in Start and in the list | keep `minimized` in `places`; add the path's word, or ask for another name |

## The tests (18 mutations, 195 tests)
**Caught, 12:** the check closes a person's window; other processes counted as the page's; person not said; lock of a running Brave deleted; folder readable by all; profile with apps removed; longest path; pause between connections; "keeps stopping" not told; paid connection; click without a window; Task Manager's note.
**Survived, 6:** `expect` for 1 s instead of 25 (see 8); `fresh()` (Brave being updated); `leaving()` (computer goes off); the page's questions before its window; **notify.py without the app's switch "Show its notifications"**; checks that do not wait for their turn. Three of them are in `Real`, which hardly any test runs: the pretended `World` stands in its place. Wanted: `Real` against `webapps_compositor.py`, one message through `Notify` for a switched-off app, two `check` at once.
Not looked at: whether `tests/webapps/run` (real Brave, by hand) catches some of the six.

## What held
- **Upgrade with apps in all three ways, running** [e9]: an open window of 2026.12.24, a connection and a check without a window, all made by its own code. The open one goes on, the connected one is there anew after 10 s, all signed in, "Forbidden" is taken back, five minutes stay five minutes. **Back to 2026.12.24:** opens, signed in; "Close it after" is 3 minutes there. An app that was moved, and is changed there, is in its old profile again when one comes forward once more.
- **His Brave's session** [e1, e2, e13 to e15]: tabs of the day before are there after two checks, after a connected app came first, after SIGTERM at the end of the session (`SessionEnded`, no question), and after a crash, whether the apps came back first or a check ran between: the same as without web apps. Size and place of his windows are not touched. In Default nothing but `--profile-directory` and `--app` is added; KiteOS's own flags come from the same start script as always.
- **Crashes:** SIGSEGV and SIGABRT, the person opening Brave 1.2 s later: each app once, connected ones away, told once; the third time "keeps stopping".
- **Addresses:** 16 odd ones (`~`, `%20`, `;`, `@`, `//`, a trailing dot, 240 letters, `#`, `?x=/y#/z`, umlauts): the app id is the one KiteOS counts on each time.
- **Two apps of a new profile at once,** seven gaps from 0 to 0.6 s: always one browser.
- **Rest:** listening to titles costs nothing that can be measured: shell and compositor 0.07 and 0.11 s in 20 s with ten titles a second, no more than without. A calm check: 0.27 s of processor for `kite-webapp`.
- **Safety:** folders 0700, records 0600, no name in a command, what a link leads to is not deleted.
- **Looks:** dark at 125 %, light with larger words at 360 px, long and Arabic names: nothing cut without "…", `desk check` finds nothing but one long name without a tooltip.

## Not proved
Real sites and accounts; two real persons with Brave's sync; a policy file; "Continue running background apps"; "clear on exit" (the page's sentence is by the design); sleep, lock and a paid connection on real hardware; keyboard only and high contrast on the new pages; sound: a window that is away is no longer muted, as 2026.12.24's checks were, so a site that may play by itself would be heard and not found (by reading). Whether Brave's Memory Saver, which KiteOS sets to its strongest on 4 GB, lets a window that is away go once Chromium 160 hides it: look at it together with that version.

# What was done (28 December 2026, by the one who had built it)

Decisions on 1, 3, 4, 5, 6, 7, 8, 11, 12 and 14 are the coordinator's. Each mend has a test that fails without it (tests/shell/test_webapps_*.py); "real" says that tests/webapps/run or a scene on a desk showed it with Brave 159 too.

| | Done |
|---|---|
| **1** | Nothing is opened unseen before a person has said "Yes, it does" on the app's page, after they have opened it once and chosen Allow (`allowed` in the record, for the profile and the person it was said in; moved elsewhere, it is asked anew). "Now and then" and "Stay connected" wait, and the page says for what. The preferences of the person's Brave are still not read. A question while the window is away (`asks` or `popup` of kite-away 0.5.49) ends a check at once; it is told once, the app gets a button on the taskbar that asks for attention, and nothing is opened unseen until somebody has opened the app. Real: geolocation and `alert()` |
| **2** | The shell looks which process has the page: 8 s after the window came, of those that had none before the one that has worked most (Brave gives the page an empty process it keeps ready, and makes a new one: the newest is the wrong one). Right in five of five trials. Followed by a descriptor, no polling; when it goes, the window is made anew, twice in ten minutes at most, then after half an hour. "Not connected now: its page has stopped" meanwhile. In a check: "it did not work", made again once. Real. **Not known** after a page has led on to another site in somebody's hands (that has a process of its own): it is then made anew when they close the window. Two reads of /proc for each window of an app. (A browser that ends with the window we closed starts again at once, not after 20 s) |
| **3** | An app in Default belongs to the person it was added as. While another is in use no window of it is opened by KiteOS, not after a crash either; the page says so and offers a profile. Real. When a *person* opens it, Brave does what it does for its own web apps: that one is the last used. Names of persons are not read, so the page cannot say whose it is |
| **4, 5** | (Decided anew on 28 December: the owner has Brave open all day.) An app with a window, open or away, in the browser that sent a message, and the only one of that host there, gives it its name, icon and launcher, whether an ordinary Brave window is open or not. Was it a tab's of the same site, that is a small untruth. **Nothing is kept back for it:** the app's switches, the 20 a minute and the quiet greetings count only when it is sure, that is, with no ordinary window of that browser open; else a silent app's message is shown as Brave made it. Two apps of one host: the one of whose address or window title a word is in the message that the other does not have ("mail", "calendar"); else the message has the site's name and the first one's icon, and is never silent. No window of an app: Brave's, untouched. **A click goes to Brave.** Is it sure, the app's window comes at once; else Brave has 1.2 s to bring a tab or a window (one that is away and asks to be seen is brought), then the app's window comes; opened anew it is only when there is none and no window of Brave's was in front already. Only the same host, port and all |
| **6** | Three seconds after `kite-away/close` the shell looks: still there, it is brought, and it is the person's window from then on. The settings that were changed hold when it has been closed |
| **7** | After "Relaunch" the windows of apps that were away are put away within a few ms of their coming (seen for a moment). After "Restore" the second windows are closed, 1.5 s after they came; the older ones stay. Known by: a crash before, an ordinary window since, and the windows of several apps at one moment, or of one that is called by its address. A single app whose page was there at once is not told from a page's pop-out, and stays twice. Real, both |
| **8** | A window stays expected for ten minutes: one that comes late is away, and closed 6 s later. Does a person open the app meanwhile, it is theirs and no second one is started |
| **9** | "Move" and "Clear" stop without the note that means quiet (`stop --again`, "again" in PID.ended). Moved: at once; cleared: 20 s |
| **10** | The processor is looked at every 2 s at most, whatever woke the check, and it does not hear titles any more |
| **11** | Nothing against it was found either. Said at "Now and then" for apps in Default, with the advice to stay connected |
| 12 | (a) not moved when the window asks something, said, and the window is in front; (b) moved also when the page has been left; (c) "Its window closes." |
| 13 | "Talk is removed too: Default has an app of the same address …" |
| 14 | The start of the app ids goes by the browser. Unseen only with Brave; with another Chromium the page says why not. A Flatpak or Snap of Brave is named |
| 15 | A lock and a note "is being opened" (20 s) |
| 16 | A window that is away for no connection and no check is closed after 6 s; looked at when a shell starts, a window goes away or a check was cut off |
| 17 | Forgotten after a minute |
| 18 | "Default" is asked for as well |
| 19 | A link goes, what it leads to stays; what is left is said, and the profile's record stays |
| 20 | Noted as opened and allowed |
| 21 | Minimised again. "Outlook (Calendar)" is proposed: a word of the address |

**The six mutations** have tests now, `Real` its own file (test_webapps_real.py, against webapps_compositor.py).

**Sound is not muted, not in checks either.** A page in a window that nobody has touched may not play: Brave 159 leaves an AudioContext "suspended" and refuses `play()` (`NotAllowedError`), tried in a window that was away. Only sites on which somebody plays much may. And muting cannot be kept to one page: Brave has one stream-maker for all its windows, and WirePlumber keeps volume and mute by the program's name, so the person's own Brave would be mute the next time (by its documentation, not tried).

**Found on the way:** a window that somebody had moved came back after a crash where it had first opened, when the browser's end was heard before its windows' (now and then on a busy computer): the shell waits a second for them now. A page's second question ("Save as") came up on the screen when its window had closed two tenths of a second earlier: a check waits two seconds after the first.

**Runs:** tests/webapps/run with Brave 159.1.101.68 and the plug-ins 0.5.49: all of it. After the new rule for messages: all but one line, which the test itself had got wrong; that part twice more, mended. 36 mutations of the mends: 35 caught at once, the last after one more test.

# Second look (28 December 2026, by the auditor, at 7a23f4ee with the plug-ins 0.5.49)

The same scenes again with the real Brave, and new ones ([e30] to [e56], same folder). **Not yet: five of the new ones (22 to 26) want mending first.**

| # | | Seen now |
|---|---|---|
| 1 | holds for the embargo | the check ends at the question, no second one: `ignore_count` 1. **But see 22** |
| 2 | holds | page's process killed 12 s after the window came: made anew, messages again. In the first 8 s it does not: 28 |
| 3 | holds | refused, `last_used` stays, the link opens with the right person. In the first seconds after a change of person it still flips (33) |
| 4, 5 | hold | a tab's message with no app window is Brave's, also when the app is silent; clicked, no second window |
| 6 | holds | brought back with its question. See 30 |
| 7 | **"Relaunch" does not hold, "Restore" does** | see 24. Restore: nothing twice |
| 8 | holds | late window away, no focus. **But see 26** |
| 9 | holds | moved with Brave open: there in 12 s |
| 10 | holds | 40.4 s beside ten titles a second |
| 11 | not cured, bearable | said honestly at "Now and then", but five lines long: "Each check is in Brave's history, and “Reopen closed tab” may open the app. Stay connected does without." says it |
| 12 | holds | not moved, said; moved also after Back |
| 13, 14, 20 | by reading | |
| 15, 16, 17, 18, 19 | hold | |
| 21 | by the builder's tests | |
| tests | hold | all six that had survived are caught now |

## New
| | What happens | How it was seen | Cause | Mend |
|---|---|---|---|---|
| **22, critical** | **"Choose Allow" is not enough.** Brave's question has a line "Remember my decision", and it stands at **"until I close this site"**. Half a minute after the window has closed the permission is gone. So "Now and then" never gets a message, and "Stay connected" loses it at each sign-in, crash or end of Brave: the app "has a question for you" each time | [e40], [e41]: Allow as offered, "Yes, it does"; `permission_lifetime.expirations` in Preferences; window closed, 35 s later no permission, the question again. Brave ended and there again: `default`, "Ask has a question for you". With "forever" it lasts | words.py `allow`, `FIRST_OPEN` | Say it, in the page and in the notification: "When Brave asks, choose **forever** under “Remember my decision”, then Allow." In a further profile KiteOS can write the permission itself when "Yes" is pressed (its own folder, Brave not running), as 2026.12.24 did. When an app that had been allowed asks again, say why: "Its permission has ended. Choose forever this time" |
| **23, high** | **A check ends the person's Brave, with all its tabs, when Brave stands still for 20 s.** Every second start of Chromium kills a browser that does not answer; a person who sees nothing move does not start it again, KiteOS does, unseen. On 4 GB that swaps, or just after waking, that is when it would happen | [e54]: Brave stopped, a check begun: 20 s later Brave is gone | away.py `Window.open`/`start`: the start waits for ever. (2026.12.24 had a Brave of its own for it) | When that Brave runs already, the start is over in a moment: after 10 s end it (SIGTERM to its group), then "it did not work". Look at the group, as the start script and the scope stand before it. The same for `stay`. (Not tried) |
| **24, high** | **The first "Relaunch" brings the connected apps' windows up, and they stay.** The next ones within a minute do not | [e50] once, [e51]: first of four; new windows 0.4 to 0.5 s after the old Brave had gone | K `mapped`: since the mend for places `died()` runs 1 s (`NEW`) after the end; `was_away` is set there, too late, and is then left over for the next time | Note who was away at once, when the descriptor says that the browser has ended; only the rest may wait. The pretended World wants a new browser half a second later |
| **25, high** | **After a crash the first pop-out of an app is closed after a second:** a call in Teams, a message being written, a sign-in window. Any time later that day, with one ordinary Brave window open | [e33]: crash, 30 s, `window.open(…, 'popup')` of a page that takes 2.5 s: gone; the second one stays. Before a crash: stays. (Not with a port in the address: `first` has none, so the tests with localhost cannot see it) | K `double`: a single window "called by its address" is taken for one of Restore's; every new window is called so while its page loads, and `crashed` has no end | Only when several apps' windows come at once, or when an ordinary Brave window (its question) was in front and not the app's own; and `crashed` ends after ten minutes. One app twice does less harm than a call that closes |
| **26, high** | **Opened, and nothing happens.** After a check that gave up, a click on the app does nothing, nor the second and third; after 20 s it works | [e55]: Brave late, check over, its window come and closed; three clicks in 24 s: no window | away.py `_open_seen`: the note "unseen" stays when `open()` fails or is stopped, and counts for ten minutes if Brave runs | Clear the note in a `finally`; if somebody's click relies on it, look after 3 s and start it all the same |
| 27, medium | **Sentences.** (a) "Off: it shows none, open or closed." With a Brave window open they are shown, as Brave's: the owner's whole day. (b) "WhatsApp may send messages now?" – "Yes, it does" do not fit: "Did you choose Allow?" – "Yes". (c) The list says "Stays connected" while it waits for that, and nothing calls one back to the page after allowing | [e40], pictures | U, words.py | (a) "Off: none are shown. While a Brave window is open, they may still come in Brave's name." (c) List: "Waits for you". A message that is surely the app's proves the permission: note it as allowed then, and nobody has to come back |
| 28, low | A tab opened in the first 8 s of a connected window is taken for its page when it works more: closed, the app is made anew for nothing [e30]. A page that dies in these 8 s is never missed: "Connected since" [e4] | | brave.py `page_of` | Look twice (3 and 8 s), take the one that is the same; none alive that worked: broken |
| 29, low | While Teams has a question, a click on WhatsApp's message brings Teams too [e52] | | K `browser_clicked` | In `clicked` only the app's own window |
| 30, low | The charger is pulled, or the connection is a paid one: a connected app with something typed in it jumps to the front with "Leave app?" [e56] | | K `end` for `paused` | For these two reasons let it be when it asks |
| 31, low | The connection in use is marked as paid: noticed only when something else changes (10 s: not) [e43] | | quick.py `Status` has no `notify::metered` | Add it |
| 32, low | "… is in front of you now": the message itself covers it (picture) | | U `move` | "Its window asks something. Answer it there …" |
| 33, low | Another person of Brave's opened less than some 10 s ago: `Local State` does not know it yet, a check still makes the app's person the one in use [e20] | | brave.py `person_in_use` | None known but time: no check in the first half minute after an ordinary window has come |

## What held
- **The day, Brave open all the time:** WhatsApp and Teams in Default, a second WhatsApp in "Work". Right names each time, two accounts told apart; the silent one in "Work" silent. A click brings the app's window: away, open behind another, minimised. Over a full screen window nothing comes up. A question: told once, orange button, a click on it opens the app with the question there.
- **The shell ended by force:** all windows known again, messages go on. A crash 15 s later: back after some 30 s.
- **A page that alerts every second:** one notification, also after it was answered and closed.
- **Battery saver:** gone and back in 5 s. A pretended sleep and the lock: the same window, its timers go on.
- **Cookies cleared on exit:** true as the page says it, signed out once Brave has ended, not before. **Policies:** KiteOS's own file was in force in all runs; it switches "Continue running background apps" off, so Brave ends with its last window.
- **Keyboard only, high contrast:** the new steps are reached in order and pressed; edges, ring and words clear.
- **Upgrade from 2026.12.24** with the final code: as in the first round, allowed without a word. **With the compositor of before:** nothing opened unseen, the page and "Check now" say why, windows open, close and come back after a crash.
- **"Leave app?"** holds up no sign-out: the shell closes nothing when it ends (by reading).

## Not proved
Real accounts; a Brave that stands still by itself; what real sites ask, and when; the paid connection beyond 31.

# What was done after the second look (28 December 2026)

"Real": a scene in tests/webapps/run, with Brave 159 and the plug-ins 0.5.49.

| | Done |
|---|---|
| **7, 24** | Who was away is written down at the moment the browser ends, not a second later, and is forgotten when it has been used. Real: "Relaunch" twice, away each time |
| **22** | The page, the notification at the first opening and the one when it asks again say it in the order it is met: “Remember my decision”, “forever”, “Allow”. In further profiles KiteOS writes the permission itself while their Brave does not run; one that a person has set there stays. Asks an allowed app's site again, it is said why. Real: "forever" pressed in Brave's own question, 35 s without a window, still allowed; in a further profile `granted` without a question |
| **23** | Before a start: is the Brave that runs stopped, or known to the compositor as not responding, it is not asked. A start that has not handed over after 10 s is ended with its group (its script and itself), unless it has become the browser itself meanwhile. For checks, connections and clicks; a person hears "Brave does not answer". Real, with a stopped Brave: our start gone after 10 s, his Brave there after 24 s, and with its window when it went on |
| **25** | A single window is Restore's only when one of Brave's own was in front before it; the rule ends after ten minutes and after its first use. Real: the first pop-out after a crash stays |
| **26** | The note goes when the check gives up, however that ends. A click that relies on a window which is just coming looks for 3 s and then starts another; whatever comes after a click is expected no more, so it is seen. Real: the first click |
| 27 | (a) "Off: none are shown. While a window of Brave's own is open, they may still come in Brave's name." (b) "Did you choose “forever” and “Allow”?" [Yes]; a message that is surely the app's answers it too. (c) "Waits for you: open it once" in the list, a mark on its picture, and a click leads to the button |
| 28 | Two looks, at 3 and at 8 s: what had worked at the first is the page; is it gone at the second, the window is made anew |
| 29 | Only the window of the app whose message it was. A message that stayed Brave's: any that asks |
| 30 | See WEBAPPS-SHARED, "What somebody has used is not paused". What is typed cannot be seen from outside, so it goes by "somebody has had this window". That keeps some apps connected in Battery saver that need not be. Real |
| 31 | `notify::metered` |
| 32 | "Its window asks something. Answer it there, close the window, then try again." |
| 33 | No check in the first 30 s after a window of a Brave with several people. "Check now" does not wait for that |
| 11 | "Each check is in Brave's history, and “Reopen closed tab” may open the app. Stay connected does without." |

**Found on the way:** what is away is told on a line of its own, and could come after the news that the window had closed: the shell then believed in a window that was gone, said "Connected", and did not open it again (seen when Battery saver ended). A closed window's number is not taken back any more. And of a fresh Brave's first two processes the wrong one could be taken for the page, as that has done most of its work before its first picture: the processes are noted when the window says whose it is, some tenths of a second before. A further profile that was cleared has its permissions written again.

**Runs (28 December, d64b2b42):** the whole of tests/webapps/run with Brave 159.1.101.68 and the plug-ins 0.5.49: 83 of 83, nothing changed after it but these lines. Notify, Web Apps, taskbar, checkin and quick settings' tests: 499. 23 mutations of the mends: 22 caught at once, the last after its test was made sharper. The whole suite was not run.
Learnt for such runs: a desk that nobody touches locks its own screen after ten minutes and then takes no keys; one command inside a desk has ten minutes; Brave asks questions of its own after crashes, and with two tabs.

# Last check (28 December 2026, by the auditor, at d64b2b42 with the plug-ins 0.5.49)

Only what had changed, with the real Brave. **Nothing stands in the way of the release.**

| # | Seen now |
|---|---|
| 7, 24 | hold: "Relaunch" eight times, away each time (on a busy laptop: the new windows came later than the half second in which it had failed). "Restore": the second windows are there for a moment, then closed |
| 22 | holds: "forever", Allow; Brave ended and there again: no question, messages come. The sentences follow Brave's question word for word |
| 23 | holds, both ways: a stopped Brave is not asked at all; and with that look taken out, our start is over after 10 s, nothing of it left, Brave there after 26 s and with its two tabs when it goes on |
| 25 | holds: the first slow pop-out after a crash stays |
| 26 | holds: the first click opens it |
| 27 | holds. A message that is surely the app's noted "allowed" by itself |
| 28 | the dead page is noticed; in the first seconds a heavier tab was still taken for the page (laptop at a load of 11), so the app was made anew once for nothing. Low, no harm |
| 29, 30 | hold: only WhatsApp comes; a window with something typed in it stays away in Battery saver |
| 31, 32, 33 | by reading |

**Permissions in further profiles:** written for the app's own origin only (with its port), and not while that Brave runs: a second app added meanwhile asks as in Default. There again after Clear; what a person has blocked stays blocked; moved to Default, the app asks anew, and nothing is written there. Two starts at the same moment could still cross (by reading; the site would ask then).

**The first ten minutes:** one app in Default and one in "Work", both "Stay connected", added in the window. Default asks for one step, "Work" for none; for the second account the free profile was chosen by itself; both told their messages under their own names, also after both Braves had ended. (The site of the test could not be looked up, so names and icons of the real WhatsApp were not seen again.)

Small, for later:
- 34: a new profile called as one that is there already is shown as "Work (new)" while adding, names the app "… (Work)", and is then "Work 2".
- 35: the address of an app is changed to another site: it still counts as allowed (by reading; its first question tells).

**Not proved:** as before, real accounts and sites, and a Brave that stands still by itself.

**After the last check:** 28: of what has worked in the first seconds, the process that was there before the window counts first: Brave gives a page the one it keeps ready, a tab opened since has a newer one. 34: the name it will have is shown at once ("Work 2 (new)"). 35: at another site the app has to be allowed anew; in a further profile the permission is written for the new address. Each with a test.
