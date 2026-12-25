# Audit: the shell (taskbar, Start, Quick settings, notifications, Task view, desktop, dialogs, tablet layout, keyboard)

Kept current at every commit. Rules: docs/AUDIT-2026-12-25.md.

## Mended
- wf.py: a connection to the compositor that was cut (its socket full while the shell stood still) opens again after a second and its owner looks
  at the state anew (taskbar covering, layouts, Task view, Sticky Keys, "Not responding", Mica); a length after a cut is not believed. tests/shell/test_wf_watch.py

## Left / could not check

## Proposals
