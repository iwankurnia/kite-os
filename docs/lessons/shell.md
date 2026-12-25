# The shell's lessons: state

Branch `claude/lessons-shell`; the lessons' texts are in kite-os-phone's `docs/desktop-lessons` (numbers as there). One line a lesson: done (commit) / was there / left out and why.

- **shell 7, orders are not lost**: done. `kiteshell/wf.py` has `order` (nobody waits) and `ask` (an order with an answer) over one connection that stays; everything that changes something uses them, `call` is for questions
  (a test sees to that). Seen in the sandbox desktop with Wayfire stopped for 3.5 s: the old way was lost, the order done once when it went on. On the way: Ctrl+Super+Right on a busy computer went to desktop 2 from anywhere
  (no answer counted as "desktop 1"); "8 desktops at most" was shown when the compositor only was slow. Cost: one idle socket in the shell.
- **background 5, a cut connection opens again**: was there (`wf.Watch`, `AGAIN_MS`, `again`; tests/shell/test_wf_watch.py).
