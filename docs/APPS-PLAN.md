# Plan: every extra in its own repository, updated without a KiteOS release

Status: **agreed, 2027-01-02. Work is starting with steps 1 and 2.** Base: main at `825f16f0`, release v2026.12.31.

## Goal
An extra (Phone, Notes, Machines, Firewall, Weather, Picture of the day, Git Credential Manager, Wi-Fi channels) gets a new
version, or a new extra appears in App Centre, **without a KiteOS release**. Other Linux systems are not a goal for now.

## Decided (owner, 2027-01-02)
| Question | Answer |
|---|---|
| Where the extras live | One repository each |
| Who signs the app list | GitHub, automatically: pushing a tag is enough |
| Weather, Picture of the day, Wi-Fi channels | The whole feature moves, with its part of the taskbar and of Settings |
| Order | All eight together, in one KiteOS release |
| Other Linux systems | Dropped for now |
| Oldest KiteOS an app works with | Stands in the list |

## Assumed (say so if one is wrong)
- The repositories are public (computers download without signing in), MIT, and keep the history of their files.
- Names: `kite-notes`, `kite-machines`, `kite-firewall`, `kite-phone`, `kite-weather`, `kite-daily-picture`,
  `kite-git-credentials`, `kite-wifi-channels`, and **`kite-apps`** for the list and what the eight share.
- Package names stay, so an installed extra is simply updated.
- The same applies to Machines' sign on the taskbar and Phone's tile and status: they move too, as they use the same mechanism.
- KiteOS releases themselves stay as they are: not signed.

## What there is today
- The extras are written down in four places: `EXTRAS` in `kite-update`, `KITE_EXTRAS` in App Centre, `EXTRAS` in
  `kite-setup-apply`, and `EXTRAS` in first-start setup's `pages.py`, which also says which are on by default.
- `kite-update` looks only at the releases of kite-os.
- Much of some extras is in `kite-shell` (lines of code in the package / in kite-shell modules of their own):

| Extra | Package | kite-shell |
|---|---|---|
| Weather | 396 | 1,085 |
| Picture of the day | 258 | 512 |
| Wi-Fi channels | 360 | 318 |
| Machines | 18,961 | 506 |
| Phone | 13,352 | 203 |

  On top of that come calls from `panel.py`, `clock.py`, `desktop.py`, `quick.py`, `kite-lock`, Settings' Appearance and Network pages,
  `shell.css`, `kite-shell-config`, `kite-shell-action` and the backup's list of exceptions.
- Since 1 December, 64 of the 160 commits to Phone, Notes, Machines and Firewall also changed the desktop. Each of those
  would become a change in two repositories. This is the lasting cost of the split; part 1 is there to make it rarer.

## Part 1: add-ons, a fixed way into the desktop
An extra puts its desktop parts in `/usr/lib/kite/addons/<name>/` with an `addon.json` that says what it brings. kite-shell
and Settings load what is there; they name no extra any more.

What an add-on can bring (only what the eight need today):

| Place | Used by |
|---|---|
| A part that runs with the desktop (`start(app)`, as the modules have now) | Weather, Picture of the day, Machines, Phone |
| A button at the far left of the taskbar | Weather |
| A sign in the tray, with its pop-up | Machines, Phone |
| A tile and page in Quick settings | Phone |
| A strip beside the notifications, also in the tablet layout | Weather |
| Entries in the desktop's right-click menu | Picture of the day |
| Rows in a page of Settings, found by its search | Weather, Picture of the day, Wi-Fi channels, Firewall |
| A style sheet, a `kite-shell-action` word, settings with their defaults, backup exceptions | Several |

Rules:
- **Interface version.** `kite-shell` has `Provides: kite-addons-1 (= 1.0)`; an add-on depends on `kite-addons-1 (>= 1.0)`.
  Something added makes it 1.1. Something taken away or changed makes it `kite-addons-2`, and apt then refuses an app that
  does not fit, in both directions. The window toolkit (`kiteui`, `kiteapps.common`) gets the same: `kite-ui-1`.
- **A broken add-on must not take the desktop with it.** Errors while it starts are caught today already
  (`app.py`, "a broken part must not end the shell"). New: when the desktop ends twice within a few minutes, `kite-shell-guard`
  starts it without add-ons, and a notification says which one was updated last and offers to go back.
- **The lock screen and the sign-in page load no add-on, ever.** The lock screen's words about the picture of the day come from
  a small data file instead.
- **Battery:** no new process and no timer. A folder is read once when the desktop starts, and watched with one inotify watch, so
  an extra that is added shows up without signing out.
- Shared helpers move to the core first (Weather takes `network()` from Picture of the day's module today).
- Stays in kite-os: the compositor plug-in `kite-phone-keys` (it has to match Wayfire exactly) and the icon theme.

## Part 2: the list
`kite-apps` publishes one file, `apps.json`, as the file of its newest release. Computers fetch it from a fixed address, without
GitHub's API (whose limit is 60 questions an hour for a network).

```json
{"format": 1, "number": 42, "made": "2027-01-20T09:00:00Z",
 "apps": [{"package": "kite-notes", "name": "Notes",
   "summary": "Notebooks you write in with a pen, a finger or the keyboard",
   "icon": "kite-notes", "picture": "<svg …>", "open": "org.kiteos.Notes.desktop",
   "suggest": ["pen", "touch"],
   "versions": [
     {"version": "1.2.0", "needs": {"kite-shell": "2.2.0"}, "kiteos": "v2027.1.3",
      "url": "https://github.com/iwankurnia/kite-notes/releases/download/v1.2.0/kite-notes_1.2.0_all.deb",
      "sha256": "…", "size": 108928}]}]}
```

- **Oldest KiteOS:** `needs` comes from the package's own `Depends`, never typed by hand. `kiteos` is the same for people.
- **Several versions** stay in the list. A computer gets the newest one that fits it; only when none fits does App Centre say
  "Update KiteOS first".
- **Signature:** the file begins with its signature (one download, so list and signature always belong together). `number` only
  goes up: a computer refuses an older list than it has seen.
- **What the list may not do:** name a package that KiteOS itself is made of (`kite-system`, `kite-shell`, …), or one not beginning
  with `kite-`. `kite-update` refuses such a list.
- `suggest` replaces the default choices written into first-start setup.

### Signing
- The key signs in `kite-apps` only, as a secret of a GitHub *environment* that only its main branch can use. The eight
  repositories never see it.
- Its public half goes to **`/usr/share/kite/keys/apps/`**. Not to `keys/releases/`: a key there would make every computer
  refuse KiteOS releases that are not signed.
- A second, spare key stays with the owner, off GitHub, and its public half is on the computers too. It is the way out when the
  first is lost or stolen.
- What this protects from: a file changed on its way or swapped on a release page. What it does not: somebody who controls the
  GitHub account can also sign. That is as it is for KiteOS releases today.
- The list's workflow takes a package only from the eight known repositories, and only when GitHub attests that the
  repository's own workflow built it.

## Part 3: the updater and App Centre
- `kite-update` reads the KiteOS release **and** the list, and installs both in one go, so that a desktop and an app that need
  each other arrive together. No list (offline, GitHub down): KiteOS is updated as before.
- `--add`, `--remove`, `--repair` and `--previous` work for apps too; an app can be put back alone
  (`kite-update --previous kite-notes`).
- `--check --json` gets a new part `apps`; what is there stays, so the notification and App Centre's Updates page go on working.
  They say "Notes 1.2.0" and not "KiteOS …" when only an app is new.
- The check stays at most once in 20 hours and not in Battery saver. It costs one more small download.
- App Centre, first-start setup and `kite-setup-apply` take names, words, icons and defaults from the list. A copy from the day of the
  release is in `kite-system`, for the time without a network.
- `Provides` with versions: `lacking()` skips them today; it has to compare them.

## Part 4: the repositories
- History is taken along with `git filter-repo`, in a container: the package's folder, its tests and its fetch scripts.
  - Phone: `fetch-phone-tools.sh`, `phone-tools.conf`, `tests/shell/test_phone_*.py`, `tests/measure/phone-*`.
  - Git Credential Manager: its fetch script, `.conf` and test.
  - Notes, Machines, Firewall: `tests/notes*`, `tests/machines`, `tests/firewall`, and their `test-*.sh`.
- `kite-apps` holds what all share, once: the workflow that builds, tests and releases (each repository calls it in a few lines),
  and the package build (today `scripts/build-packages.sh`).
- **Tests of each app**, at each push: its own; its windows as pictures on KiteOS's private desktop; and both of these on the
  oldest KiteOS it names **and** on the newest.
- **Tests in kite-os**, at each push: every app's newest released version is installed on the new desktop, started and
  photographed. So a change that would break an app is seen before KiteOS is released.
- **Releasing an app:** version, release note, tag. GitHub builds, tests, attaches the package and tells `kite-apps`, which checks
  it, signs the list and publishes it. Nothing by hand after the tag.

## Part 5: the change-over, one KiteOS release
1. `kite-shell` 2.2.0 without the extras' code, with `Breaks:` on the extras from before; `kite-system` with the new `kite-update`, the
   keys and the list's copy; `kite-storage` with the new App Centre.
2. **That release still carries the eight packages**, built in their new repositories. Today's `kite-update` knows nothing of the list;
   it installs everything from the release in one go, as always. So a computer on v2026.12.31 moves over in a single ordinary update.
3. Later KiteOS releases go on carrying copies of the newest apps, put there by the workflow (about 29 MB, nearly all of it Phone and
   Git Credential Manager). Without them, a computer that skipped the change-over could not update: `Breaks:` would stop it. They go
   when the owner says that no such computer is left.
4. Going back (`--previous`) puts all of it back together, from the computer's own copies.

## Steps
The owner has left the work to run unattended up to the release (2027-01-02): commits, pushes, merges into main and the nine
public repositories need no further word. Each step still ends with its tests passing and its diff read by the managing session.

1. **Add-ons inside kite-os.** The mechanism, then each extra's desktop parts moved into its own package, still in this repository.
   Done when: pictures of the taskbar, pop-ups, Settings, lock screen and tablet layout are the same before and after; an add-on
   that fails, hangs at its start or ends the desktop twice leaves a working desktop; memory and wake-ups are no higher.
2. **List, updater, App Centre, setup**, tested against a list on a local server.
   Done when: app alone, KiteOS alone, both together, too old a KiteOS, no list, wrong signature, older list, full disk, power
   cut in the middle, and going back each do what part 3 says.
3. **The nine repositories**, their workflows, and first packages as pre-releases, which no computer looks at.
   From here on, changes to an extra are made only in its new repository.
4. **Rehearsal** in the VM: a fresh v2026.12.31 with all eight extras updates to a test release, gets one app update alone, goes back.
   Then the same on one of the owner's computers.
5. **The change-over release.** Before it: the full build and VM test on main. The packages' folders leave kite-os.
6. **Proof:** the first real update of one app alone, on an installed computer. Then `CLAUDE.md`, `README.md`, `HANDOFF.md` and
   `SIGNED-RELEASES.md` are brought up to date.

Steps 1 and 2 change nothing a user sees and may go out with any KiteOS release before the change-over, so that they have been in use
by then. That makes up for part of the risk of moving all eight together.

## Only the owner can do
- Make the two signing keys and store the first as a secret in `kite-apps` (a script will prompt for each step).
- Make the GitHub token with which the eight repositories tell `kite-apps` of a release. It may start that one workflow and nothing else.

## Risks
- **Two repositories for one change** (40 % of the commits so far). The add-on interface lowers it; it does not go away.
- **Add-on code runs inside the desktop.** A hang in it hangs the taskbar. Parts that ask the network stay programs of their own.
- **All eight at once:** a fault in the new updater reaches every extra. Steps 2 and 4 are where it has to show.
- **v2026.12.31 computers** must be able to move over directly: tested with the released `kite-update`, not with today's source.

## Not in this plan
Other Linux systems; apps by other people; signing KiteOS releases; the phone edition (`kite-os-phone`).

## kite-droid (owner, 2027-01-02)
Android apps follow the same scheme: the KiteOS package is built and released in the `kite-droid` repository, stands in the
list as a further app, and reaches the desktop only through the add-on interface. Nothing named after it goes into kite-os. It is
not one of the eight and the change-over does not wait for it. Its own session does that work; faults of KiteOS that it finds,
and that concern other programs too, are still mended in kite-os.

What it needs beyond the table in part 1, agreed with its session:
- **Add-ons of data alone:** an `addon.json` without any Python, so nothing is loaded into the desktop. Every place that can do with
  paths and commands takes them that way.
- **Apps an add-on owns:** a prefix of desktop ids, with a command for "Uninstall" and one for "App settings", both given the
  desktop id. The command asks the person itself. Start and App Centre use them.
- **Settings > Storage:** folders under the home folder that count as "Installed apps", and a command to manage them.
- **Backup:** two kinds of exception, "can be fetched again" and "never touch".
- **List workflow:** a repository may bring its own build and hand over only the finished package with GitHub's attestation.
- `needs` names only kite-* packages; everything from Debian is left to apt.

General changes in kite-os that it found, useful to every program, made by its session on a branch and merged into main here: Task Manager
groups by the `app-<desktop id>-<number>.scope` a process is in; Start tells two entries of the same name apart.
Not now: a "Stop" for camera and microphone on the sign's card.
