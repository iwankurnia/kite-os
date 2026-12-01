# Audit of KiteOS desktop 2: outcome

Branch `desktop2-wayland`, 2026-12-02. This is the closing record of the full
audit (`docs/desktop2-briefs/Z-audit.md`): what the six reviewers found, what
the fix rounds did about it, and what is left. The reviewers' own reports stay
in `docs/audit/1-install-e2e-regressions.md` to `6-settings-gap.md`; finding
ids (A1-* to A5-*, G-*) are theirs.

The audit was read at checkpoint 34 (`ed7b089`). Since then the branch has
nine commits (checkpoints 35 to 42): shell, apps, compositor 0.5.0 and 0.5.1,
lock and login, a system-side gap build and a Settings gap build.

**How "fixed" was decided.** Mostly from the fix rounds' own reports. A sample
of about 40 claims was checked against the code with grep; those say
"(checked)" in the last column. A finding marked fixed without "(checked)" is
the round's word only. Nothing here was run on a screen or on hardware: this
pass read code and reports, it did not rebuild or re-walk the audit.

## 1. Summary

Findings by area, severity and status (reviewer 6's gap table is counted
separately, below).

| Area | Findings | Blocker | Should | Nice | Not verified | Fixed | Partly | Open | Owner decision | On purpose | Needs hardware |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A1 Install, end-to-end, regressions | 33 | 9 | 13 | 10 | 1 | 23 | 4 | 5 | 0 | 0 | 1 |
| A2 Shell | 30 | 3 | 13 | 14 | 0 | 21 | 2 | 6 | 1 | 0 | 0 |
| A3 Windows and fluid | 23 | 3 | 14 | 6 | 0 | 17 | 2 | 2 | 2 | 0 | 0 |
| A4 Settings and apps | 39 | 2 | 20 | 17 | 0 | 26 | 4 | 6 | 1 | 1 | 1 |
| A5 Lock, login, one design | 30 | 1 | 19 | 10 | 0 | 24 | 1 | 4 | 1 | 0 | 0 |
| **All A-findings** | **155** | 18 | 79 | 57 | 1 | 111 | 13 | 23 | 5 | 1 | 2 |
Nothing was dropped between the reports and the table: every id above is in
section 2. Reading the totals:

- **All 18 blockers are closed or nearly.** 16 fixed, 2 partly (A1-5 battery
  dimming and screen-off times, A1-10 the 1.5.16 losses).
- **66 of 79 "should" findings are fixed**, 6 partly, 4 wait for the owner, 3
  are open (A1-9, A1-20, A3-7).
- **Open items are mostly "nice"**: 20 of the 23 open findings.
- The three open "should" findings: the Drivers launcher still hides itself
  (A1-9, one line), the polkit prompt is still MATE's (A1-20), and Task view
  cannot be driven by arrow keys (A3-7).

Reviewer 6's settings-gap table (61 gaps against XFCE and 1.x):

| Importance | Gaps at the audit | Now fixed | Partly | Open |
|---|---|---|---|---|
| must | 7 | 6 | 1 (VPN) | 0 |
| should | 12 | 10 | 0 | 2 (primary screen, notifications page) |
| nice | 42 | 2 reported (dim on battery, metered connection) | not counted | about 40 |

The nice-gap counts are approximate: those rows have no ids and the fix rounds
did not report on them one by one. All seven "must" gaps now have an answer.

## 2. Every finding

Status key: **fixed**; **partly**; **open**; **owner decision** (code is not
the blocker, he must choose); **on purpose** (left as it is deliberately);
**needs hardware** (cannot be settled in the rig). Severity is the
reviewer's. A finding that two reviewers made (for example A1-7 and A5-9) is
listed under both ids.

| Id | Title | Severity | Status | Where / note |
|---|---|---|---|---|
| A1-1 | Date and time cannot change time zone (timedated on demand) | blocker | fixed | datetime.py; unverified on a real install |
| A1-2 | Shell vanished, nothing restarted it | blocker | fixed | kite-shell-guard, shell log |
| A1-3 | Power button powers off at once | blocker | fixed | kiteshell/power.py (inhibitor + KEY_POWER) |
| A1-4 | No hibernate after 30 min idle on battery | blocker | fixed | kite-idle-sleep, idlepolicy.py |
| A1-5 | No dimming on battery; one screen-off time | blocker | partly | dim done (kite-idle); separate battery / mains screen-off times not confirmed |
| A1-6 | earlyoom may kill wayfire or the shell | blocker | fixed | earlyoom.service.d/kite.conf (checked) |
| A1-7 | Accent not taken from the wallpaper at login | blocker | fixed | kite-shell-init (checked) |
| A1-8 | No shadow on compositor title bars | blocker | fixed | kite-decor (compositor round; not re-checked) |
| A1-10 | Gone: Reset desktop, animation opt-outs, blueman send-file, Ctrl+Shift+W, Super+R | blocker | partly | Ctrl+Shift+W is back (checked); no Reset desktop button, no reduce-motion switch, no send-file |
| A1-9 | Drivers launcher has OnlyShowIn=XFCE | should | open | kite-drivers.desktop:9 (still there, checked) |
| A1-11 | Two entries named Settings in Start | should | fixed | start.py |
| A1-12 | Three different default account pictures | should | fixed | shared avatar (Settings gap build) |
| A1-13 | Date and time shows 12-hour time with 24-hour on | should | fixed | datetime.py |
| A1-14 | Tray tooltip covers open quick settings | should | fixed | panel.py, quick.py |
| A1-15 | About: Debian name and version, no KiteOS logo | should | fixed | about.py |
| A1-16 | Start-up apps lists system plumbing | should | fixed | apps.py |
| A1-17 | Power menu offers Hibernate under Secure Boot | should | fixed | start.py |
| A1-18 | Images has no empty state | should | fixed | kite-images |
| A1-19 | Task view search shows the last match | should | fixed | taskview.py |
| A1-20 | Polkit prompt is MATE's (title, wording, icon) | should | open | mate-polkit; in no fix round |
| A1-21 | Always-resident Xwayland, polkit agent, printer applet | should | fixed | shell round; memory saving not measured |
| A1-27 | USING.md out of date | should | fixed | system gap build |
| A1-22 | Greeter user gets a full audio session | nice | partly | lock/login round |
| A1-23 | Pop-up stays open over a new window | nice | fixed | popup.py |
| A1-24 | Volume slider gone after sound server restart | nice | fixed | media.py |
| A1-25 | Screenshot notification has no action | nice | open | kite-screenshot (no action, checked) |
| A1-26 | Drivers page repeats itself | nice | fixed | drivers.py |
| A1-28 | Files clash dialog wording | nice | partly | apps round |
| A1-29 | Desktop menu has no Paste | nice | fixed | desktop.py |
| A1-30 | Wrong 'go back to x11' hint | nice | fixed | lock/login round |
| A1-32 | Resource report still says XFCE, Xorg, lightdm | nice | open | kite-resource-report:40-42 (checked) |
| A1-33 | Transitional kite-desktop vanishes on upgrade | nice | open | harmless; left |
| A1-31 | Brave Wayland flags, hardware decode, web-app buttons | not verified | needs hardware | check brave://gpu on the device |
| A2-1 | Taskbar overflow pushes tray and clock off screen | blocker | fixed | panel.py, taskbar.py ("…" overflow) |
| A2-2 | Notification pop-up covers open quick settings | blocker | fixed | notify.py (suppressed flag, checked) |
| A2-3 | Shell died, nothing restarted it (double destroy) | blocker | fixed | kite-shell-guard + notify.py |
| A2-4 | No keyboard focus ring in pop-ups | should | fixed | shell.css |
| A2-5 | Super tap, Super+A, Super+N missing | should | fixed | wayfire.ini binding_start_tap (checked) |
| A2-6 | Cut-off text has no tooltip | should | fixed | start.py, quick.py, clock.py |
| A2-7 | Notification in the centre cannot be clicked or read | should | fixed | clock.py (invoke, checked) |
| A2-8 | Long app name widens notification cards | should | fixed | notify.py |
| A2-9 | No CJK font on the ISO | should | fixed | fonts-wqy-microhei (checked) |
| A2-10 | Desktop icon labels hard to read | should | fixed | desktop.py |
| A2-11 | Start hides ordinary apps in System | should | fixed | start.py classify() |
| A2-12 | Two Settings in Start | should | fixed | start.py |
| A2-13 | Quick-settings tile labels cut at 11 characters | should | fixed | quick.py (limit gone, checked; in no round report) |
| A2-14 | Hover previews run off screen with many windows | should | fixed | kite-peek (compositor 0.5.0) |
| A2-15 | Tray menu gutter and square corners | should | fixed | tray.py (checked) |
| A2-16 | Clock mixes fixed date names with locale calendar | should | owner decision | clock.py DAY_NAMES still fixed (checked) |
| A2-17 | No Airplane mode tile | nice | open | quick.py |
| A2-18 | Wi-Fi errors all 'Could not connect' | nice | partly | hidden network added in Settings; quick-settings reasons not |
| A2-19 | Bluetooth devices without icon get a phone | nice | fixed | quick.py (fallback checked; in no round report) |
| A2-20 | Burst of notifications trickles for a minute | nice | open | notify.py |
| A2-21 | Notification centre not grouped by app | nice | open | clock.py |
| A2-22 | Start search not in natural order | nice | fixed | start.py natural_key (checked) |
| A2-23 | Tooltips dark and very wide | nice | partly | light style done (A5-21); width cap and anchor overlap not confirmed |
| A2-24 | Filled glyph in the desktop menu | nice | fixed | desktop.py (as A5-19) |
| A2-25 | Taskbar right-click menu differs from desktop's | nice | fixed | taskbar.py |
| A2-26 | No per-app volume | nice | fixed | Settings sound page (not in the quick-settings card) |
| A2-27 | Today loses its mark when another day is clicked | nice | open | clock.py (no mark_day, checked) |
| A2-28 | Right-to-left notifications aligned left | nice | open | notify.py, clock.py (no base-direction code, checked) |
| A2-29 | (null) as a sound output's name | nice | fixed | quick.py parse_sinks |
| A2-30 | Stale comment in shell.css | nice | open | trivial |
| A3-1 | Hover pop-up eats clicks on the taskbar | blocker | fixed | kite-peek.cpp (accepts, checked) |
| A3-2 | Sideways three-finger swipe off by one | blocker | fixed | gestures.py (checked) |
| A3-3 | Files 5,000-file folder freezes up to 3.75 s | blocker | fixed | kitefiles/view.py; 321 ms left in the rig, re-measure on the device |
| A3-4 | Escape in Task view changes the focused window | should | fixed | taskview.py |
| A3-5 | Task view search field grows with the query | should | fixed | taskview.py |
| A3-6 | Task view with 40 windows: labels cut, spacing | should | partly | labels fixed (compositor); spacing and sizes are the owner's call |
| A3-7 | Task view cannot be driven by arrow keys | should | open | taskview.py, kite-scale-titles; not done |
| A3-8 | Titles unreadable with many windows | should | fixed | kite-switcher, kite-peek |
| A3-9 | Alt+Tab card shows windows behind it | should | fixed | kite-switcher |
| A3-10 | Minimised windows: grey slab, first Alt+Tab target | should | fixed | kite-switcher |
| A3-11 | Fixed blue and greys in compositor plug-ins | should | fixed | shell round (accent pushed to plug-ins) |
| A3-12 | Compositor text ignores text scale | should | fixed | shell round |
| A3-13 | No CJK font (as A2-9) | should | fixed | fonts-wqy-microhei |
| A3-14 | Hover previews of 18+ windows run off screen | should | fixed | kite-peek (as A2-14) |
| A3-15 | Desktop strip names, tooltips, wallpaper cache | should | fixed | taskview.py |
| A3-16 | Title alignment differs (left vs centred) | should | owner decision | kite-decor vs kiteui header bar |
| A3-17 | Oversize window opened unfitted once | should | partly | kite-place hardened; intermittent, not re-proved |
| A3-18 | Animation lengths above 150 ms; reduce_motion not tied to Battery saver | nice | owner decision | wayfire.ini [kite-animate] |
| A3-19 | New windows land exactly on top of each other | nice | fixed | kite-place |
| A3-20 | No icon in Alt+Tab misaligns the column | nice | fixed | kite-preview.hpp |
| A3-21 | Linear fades; shadow redrawn at every hover | nice | fixed | compositor 0.5.0 |
| A3-22 | Ninth desktop does nothing, silently | nice | fixed | desktops.py |
| A3-23 | Docstrings say one compositor watch, there are three | nice | open | wording only |
| A4-1 | Long sound output name breaks the Output row | blocker | fixed | widgets.py dropdown (ellipsize, checked) |
| A4-2 | Non-ASCII device names show as (null) | blocker | fixed | sound.py, quick.py |
| A4-3 | Tab walks the side bar, switching pages | should | fixed | app.py |
| A4-4 | Side bar does not fit at 1366 x 768 | should | fixed | app.py, settings.css |
| A4-5 | No CJK font | should | fixed | fonts-wqy-microhei |
| A4-6 | Files tabs: chosen tab gets least room | should | fixed | tabstrip.py |
| A4-7 | Files 'Type' column in Trash, search, Computer | should | fixed | view.py |
| A4-8 | Files has no Undo | should | fixed | kitefiles/undo.py (checked) |
| A4-9 | Files dialogs: no focus ring | should | partly | apps round |
| A4-10 | Dialogs look different in every app | should | fixed | kiteui dialog |
| A4-11 | About 'Check for updates' opens a terminal | should | fixed | about.py |
| A4-12 | No way to change your password | should | fixed | users.py (Settings gap build) |
| A4-13 | Network: no hidden network, VPN, flight mode | should | partly | hidden network and VPN page done; flight mode open (A2-17) |
| A4-14 | Date and time 12-hour while 24-hour is on | should | fixed | datetime.py |
| A4-15 | Drivers missing-list wording | should | fixed | drivers.py |
| A4-16 | Text Editor search matches pure yellow | should | fixed | kite-text style scheme |
| A4-17 | Terminal tabs a second row, Files' in the title bar | should | owner decision | as A5-14 |
| A4-18 | Side-bar icon weights, Drivers icon | should | fixed | pages/*.py |
| A4-19 | Settings search 'Nothing found' far from the field | should | fixed | app.py |
| A4-20 | Calculator 40-digit number runs off the display | should | partly | apps round |
| A4-21 | CJK file name takes six lines in Icons view | should | fixed | view.py |
| A4-22 | Files has no Open in Terminal | should | fixed | openwith.py (checked) |
| A4-23 | Drop-downs have different widths | nice | open | should follow A4-1; not separately confirmed |
| A4-24 | Unselected segmented parts read as disabled | nice | fixed | kite-ui.css |
| A4-25 | Uppercase labels in some apps | nice | fixed | dialogs.py, kite-terminal |
| A4-26 | Conflict dialog wording | nice | partly | apps round (as A1-28) |
| A4-27 | Files menus: no icons or shortcuts | nice | open |  |
| A4-28 | Arabic file name shows extension first | nice | open |  |
| A4-29 | Files Computer view is a plain list | nice | open |  |
| A4-30 | Archive contents list is bare | nice | open |  |
| A4-31 | Files 5,000 files: 'Loading…' 4 to 8 s | nice | needs hardware | re-check on the Chromebook |
| A4-32 | Screenshot window jumps; flat 'Save as' | nice | fixed | kite-screenshot-app |
| A4-33 | Task Manager widens when page names open | nice | open |  |
| A4-34 | Settings pages keep old scroll position | nice | fixed | app.py |
| A4-35 | Sign-in options: two cards for two rows | nice | on purpose | left on purpose |
| A4-36 | Your account: empty grey disc | nice | fixed | users.py |
| A4-37 | Wi-Fi password: no show eye | nice | fixed | network.py |
| A4-38 | Firmware: grey tick before any check | nice | fixed | firmware.py |
| A4-39 | Small wording and naming points | nice | fixed | Battery page name, App Centre, Terminal padding |
| A5-1 | Long account name pushes the login card off screen | blocker | fixed | kite-greeter |
| A5-2 | Login screen not reachable by keyboard | should | fixed | kite-greeter |
| A5-3 | Two-step login hides what is asked | should | fixed | kitelock/ui.py |
| A5-4 | Programmer text in login and lock errors | should | fixed | kite-greeter, auth.py |
| A5-5 | Login forces Papirus-Light | should | fixed | kite-greeter |
| A5-6 | No tooltips on the lock surface | should | fixed | kitelock/ui.py (visible labels) |
| A5-7 | Lock card grows when finger / face line appears | should | fixed | lock.css |
| A5-8 | Lock and login ignore text scale | should | fixed | lock.css |
| A5-9 | Accent not applied on first login (as A1-7) | should | fixed | kite-shell-init |
| A5-10 | Installer branding says 1.3.1 | should | fixed | branding.desc |
| A5-11 | Installer is the one dark, Qt-styled screen | should | fixed | branding, qss, fontconfig |
| A5-12 | Installer taskbar icon and pin | should | fixed | StartupWMClass=io.calamares.calamares (checked) |
| A5-13 | Two looks for the search field | should | fixed | kite-ui.css |
| A5-14 | Two tab models (title bar vs second row) | should | owner decision | Files vs Terminal and Text Editor |
| A5-15 | Files side-bar rows differ | should | fixed | files.css |
| A5-16 | Page title sizes differ | should | fixed | tasks.css, drivers |
| A5-17 | Button gradient on some buttons only | should | fixed | kite-ui.css |
| A5-18 | Dialog bottom corners square | should | fixed | gtk-apps.css |
| A5-19 | Filled glyph in the desktop menu | should | fixed | desktop.py |
| A5-20 | Ellipsised text with no tooltip | should | partly | shell round; lock and login names not |
| A5-21 | Tooltips: edge margin, light style, clock tooltip | nice | fixed | gtk-apps.css (light tooltip, checked) |
| A5-22 | Battery '76%' vs '76 %'; Log in vs Sign in | nice | fixed | lock/login round |
| A5-23 | Second row of people left-aligned | nice | fixed | kite-greeter |
| A5-24 | Hover tints differ | nice | fixed | apps round |
| A5-25 | Radius table small misses; docs disagree | nice | open | taskview.css, shell.css, DESKTOP2.md |
| A5-26 | Calendar marks today with a bar (as A2-27) | nice | open | shell.css |
| A5-27 | Toast shows no app icon; third button style | nice | open | notify.py |
| A5-28 | App Centre and Drivers copy shared styles | nice | open |  |
| A5-29 | First-login docstring; Cantarell document font | nice | fixed | kite-shell-init |
| A5-30 | Missing CJK font (as A2-9) | nice | fixed | fonts-wqy-microhei |
### Settings gap table (reviewer 6), must and should rows

The 42 nice rows are not listed one by one; see section 5 for the groups.

| Id | Gap | Importance | Status | Where / note |
|---|---|---|---|---|
| G-1 | Second screen only / switch a screen off | must | fixed | display page |
| G-2 | Lid closed with a monitor attached | must | fixed | docked-lid code; needs a real dock to prove |
| G-3 | Sleep when idle | must | fixed | kite-idle-sleep, Battery page |
| G-4 | Power button | must | fixed | power.py (as A1-3) |
| G-5 | Low battery warning | must | fixed | system gap build |
| G-6 | Work Wi-Fi (802.1X) | must | fixed | 802.1X page and NM secret agent done; certificate-based TLS not confirmed |
| G-7 | VPN | must | partly | VPN page for WireGuard; OpenVPN and other plug-ins not on the ISO (owner) |
| G-8 | Primary screen (where the taskbar sits) | should | open | panel.py still uses the first monitor |
| G-9 | Hidden network | should | fixed | network.py |
| G-10 | Change your password | should | fixed | users.py (as A4-12) |
| G-11 | Microphone level meter | should | fixed | sound page |
| G-12 | Notifications page, per-app off | should | open | no page, not built |
| G-13 | Several keyboard layouts and a switch key | should | fixed | keyboard page |
| G-14 | Your own shortcuts | should | fixed | keyboard page |
| G-15 | When I close the lid (choice) | should | fixed | Battery page; 'Do nothing' is an owner decision |
| G-16 | Fixed IP, DNS, proxy | should | fixed | network page |
| G-17 | Volume per app | should | fixed | sound page (as A2-26) |
| G-18 | Printers page | should | fixed | printers.py |
| G-19 | About > Check for updates | should | fixed | as A4-11 |
## 3. Needs the owner

Decisions only he can make. Each says what is waiting and what is safe to do
meanwhile.

1. **VPN plug-ins on the ISO** (G-7). The VPN page works for WireGuard (kernel
   support). OpenVPN and the other NetworkManager VPN plug-ins are not on the
   ISO, so an `.ovpn` import fails. `network-manager-openvpn` is the likely
   minimum; his call on the disk cost against work VPNs.
2. **Terminal and Text Editor tabs** (A4-17, A5-14, same decision). Files has
   tabs in the title bar; Terminal and Text Editor keep a second row of chips
   (76 px of chrome in Terminal, 32 px lost in Text Editor at 768). Not
   changed: one tab strip everywhere is a bigger change.
3. **Clock language and calendar** (A2-16). The bar and pop-up use fixed
   English names and DD/MM/YYYY while the calendar follows the locale.
   Options: follow the locale, or follow Settings > Date and time.
4. **Spacing and animation lengths** (A3-6, A3-18). Task view spacing with
   many windows, and whether motion stays at 180 to 220 ms or goes to 150 ms;
   also whether Battery saver should switch on `reduce_motion`.
5. **Title alignment** (A3-16). Compositor bars put titles on the left (as
   Windows 11), our apps' header bars centre them. One rule for both.
6. **Default account picture.** A1-12 is fixed with one shared picture; the
   audit did not say which one (silhouette, initial on an accent disc, or the
   current purple person). Confirm the choice that was made.
7. **Lid "Do nothing"** (G-15). The Battery page now offers lid choices; whether
   "Do nothing" should be offered at all (a closed laptop in a bag on
   battery) is his call.
8. **The four 1.5.16 losses the audit called blockers by the regression rule.**

   | Id | What 1.5.16 had | Status now |
   |---|---|---|
   | A1-5 | Dim after 2 min on battery; screen off 5 min battery / 10 min mains | **partly.** Dimming is back (`kite-idle`, `idlepolicy.py`). Separate screen-off times for battery and mains were not confirmed. |
   | A1-7 | Accent from the wallpaper at every login | **fixed** (`kite-shell-init` runs `kite-accent`, checked). |
   | A1-8 | Shadows round every window | **fixed** for compositor title bars (kite-decor, compositor round; not re-checked). |
   | A1-10 | Reset desktop, animation opt-outs, blueman send-file, Ctrl+Shift+W, Super+R | **partly.** Ctrl+Shift+W is back (checked). No "Reset the desktop" button, no reduce-motion switch in Settings, no send-file to a phone. Super+R not mentioned in any round. He decides which of these he accepts as gone. |

9. **Smaller calls waiting in the reports.** Accepting `A4-35` as is (done:
   marked on purpose), a manual accent colour beside "from the wallpaper", and
   screenshots saved without asking (both in reviewer 4's "could be better").

## 4. Needs real hardware

The rig draws with software GL on a fast host and has stand-ins for NetworkManager,
BlueZ and UPower. These cannot be settled there:

- **Real frame times and judder**, and the battery cost of everything that was
  added this round: idle dimming, idle sleep, the NM secret agent, the lid
  watcher, low-battery warning, the shell guard. Idle wake-ups were 2 a minute
  at the audit; re-measure with these on.
- **Files in a 5,000-file folder** (A3-3, A4-31): 321 ms longest stall left in
  the rig; check on the Chromebook's eMMC and N4020.
- **Power button, lid, dock** (A1-3, G-2, G-15): the power key on the Chromebook's
  top row, lid closed with a monitor attached, lid after hibernate, a projector
  (G-1).
- **Idle dim and sleep, low battery warning, hibernate** (A1-4, A1-5, G-3, G-5).
- **A1-1 on a real install**: Settings > Date and time with timedated started
  on demand.
- **Brave** (A1-31): `brave://gpu`, hardware decode, Wayland or XWayland, web
  apps on their own taskbar buttons.
- **Finger and face sign-in** (fprintd, Howdy), real logind and real greetd
  (the rig used stubs and a mock), the lock screen on a second monitor,
  1920 x 1080.
- **Three-finger swipes** (A3-2 was fixed from a D-Bus trace, no touchpad).
- **Calamares past its first page** and the new branding on a real install.
- **802.1X and VPN against a real network**, per-app volume and the microphone
  meter with real PipeWire, printers against CUPS.
- **earlyoom under real memory pressure** (A1-6), and the memory saved by A1-21
  on the 4 GB Chromebook.
- **kite-decor on X11 apps**, dragging and resizing by the bar, a second monitor
  with the taskbar and primary screen (G-8).
- **A3-17** (oversize window opened unfitted once): intermittent, not
  re-proved.

## 5. Open items for the next round

In the order he would meet them.

**Should, still open or partly**

1. **A1-9** Drivers launcher: delete `OnlyShowIn=XFCE;` in
   `kite-drivers.desktop` (one line).
2. **A3-7** Task view by keyboard: arrow keys, a visible selection ring, Enter.
3. **A1-20** Polkit prompt: MATE's title, wording and icon. Needs an app id
   mapping or a small KiteOS agent.
4. **G-8** Primary screen: the taskbar always sits on the first monitor.
5. **G-12** Notifications page with per-app off.
6. **Partly:** A1-5 (separate screen-off times), A1-10 (Reset desktop,
   reduce-motion switch), A4-9 (focus ring in Files dialogs), A4-13 / A2-17
   (flight mode), A4-20 (Calculator long numbers), A5-20 (tooltips for lock and
   login names), A3-17.

**Nice, open**

- Shell: A2-17 Airplane mode tile, A2-18 Wi-Fi error reasons, A2-20 notification
  burst summary, A2-21 group by app, A2-27 / A5-26 today's mark in the
  calendar, A2-28 right-to-left notifications, A2-23 tooltip width, A2-30 stale
  comment, A5-27 app icon in toasts, A5-25 radius table and docs disagree.
- Apps: A4-23 drop-down widths (confirm), A4-27 Files menu icons and shortcuts,
  A4-28 Arabic extension order, A4-29 Computer view, A4-30 archive contents,
  A4-33 Task Manager width, A5-28 shared card styles.
- System: A1-25 screenshot notification action, A1-32 resource-report labels,
  A1-33 transitional package, A3-23 docstrings.
- Settings gaps (about 40 rows, reviewer 6): reduce-motion switch, manual accent,
  pointer theme, UI fonts, focus follows mouse, wallpaper style / per monitor /
  slideshow, taskbar autohide, night light, scroll and click methods, touchpad
  off with a mouse, accessibility (sticky keys, magnifier, high contrast), Bluetooth
  file transfer and adapter name, hotspot, balance, card profiles, add or remove
  accounts, date formats and language, "Reset the desktop".

**Housekeeping**

- Re-run the reviewers' screens on a fresh build: nothing in this pass was seen
  on screen.
- Update `docs/DESKTOP2.md`'s "known gaps" and the A1-27 text in `USING.md` to
  match the table (another agent is editing `DESKTOP2.md`; not touched here).
- Rig containers from the audit were removed by the reviewers.
