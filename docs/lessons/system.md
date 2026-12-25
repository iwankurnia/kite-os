# Lessons of the phone, area "system" (updates, power, start, firewall)

One line a lesson: done / was there / left out and why. "Costs" is what it takes on battery.

## Updates (updates.md)
- **1, finished also offline: done.** What is being installed (an update, going back, an extra, a repair) lies in `/var/cache/kite-update/pending`
  until it is set up; `recover()` goes on with it, and `kite-update-finish.service` does that before the sign-in when a power cut left something
  (`kite-update --finish`). `tests/test-update.sh`: the real program, dpkg and apt with made-up packages, killed at many moments, finished
  without a network each time. Found on the way, and mended: after some cuts only dpkg's own notes (`/var/lib/dpkg/updates`) say so, `dpkg --audit`
  is silent and apt refuses everything; "Repair updates" then said all was well. And a package that needed something new of Debian's was given up before
  `apt-get -f install` was asked. A computer coming from 2026.12.19 has all this from the update after that one. Costs nothing: two conditions looked at once per start.
- **2, room looked at before: done.** What the packages hold, two copies, what apt says Debian's part takes, and 100 MB to spare; else one sentence and nothing is changed.
- **3, downloads on the disk: done.** `/var/tmp` and the cache; `/tmp` is memory.
- **4, a wrong clock is called one: done**, in kite-update and App Centre.
- **5, signed releases: built, off.** No public key in the package, so nothing changes. `scripts/sign-release.sh`, `docs/SIGNED-RELEASES.md`; tried with throw-away keys.
- **Two at once: done**, a lock in /run. **A download that breaks off is tried again twice: done.**
- GitHub's cache of 10 GB in a workflow: `build-iso.yml` builds what it needs itself (was there).
