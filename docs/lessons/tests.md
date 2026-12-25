# Lessons of the phone project: the tests

Branch claude/lessons-tests, 26 December 2026. One line a lesson, then what each test sees and does not see.

| Lesson | State |
|---|---|
| mobile-kit 1, pictures of every window at each push | Done: `tests/desk/pictures`, `.github/workflows/pictures.yml` |
| browser 2, a test compositor for the shell's and the apps' windows | Done with it: the desk (`tests/desk/desk`) now also runs without KiteOS and without a graphics chip, in a container (`tests/desk/ci`) |
| audit-kit's table, a memory test that proves itself | Done: `tests/desk/memory` |
| modem 1, network code against simulated Wi-Fi cards | Done at each push in a container (`tests/wifi`); in the VM test for information only |
| motion 1, films | Not here: the compositor's helper |

## The workflow "Pictures"
On pushes to main and claude/** that touch packages/, compositor/, patches/wayfire/, tests/desk/ or tests/wifi/, and by hand. The runner has no KiteOS: `tests/desk/ci/Dockerfile` makes a Debian 13 with the last release's
packages unpacked in it (patched Wayfire, plug-ins, icons, fonts, Fluent's theme); the checkout lies over it as on a laptop. What the checkout changes in compositor/ or patches/wayfire/ is built and laid over it too
(`tests/desk/ci/plugins.sh`). Image and plug-ins are kept in GitHub's cache; a branch sees main's cache and its own, not another branch's.
