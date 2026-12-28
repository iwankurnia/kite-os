# Scripts of the audit of Notes with git, 2026.12.27

Written for one machine and left as they were: the paths (`kite-os-wt/keep-start`, `keep-audit`, the image `localhost/kite-tests`)
have to be put right first.

- `fuzz*.py`: random histories of a notebook at two computers, judged against what a person would expect. Seeds that still show a
  known, low fault: 51349, 81232, 701665 (docs/lessons/audit-26-notes.md).
- `cutperson.py`, `hold.py`, `left.py`: Notes ended at a step while the person's own files are in the way.
- `k2.py`, `perf.py`: time and memory with large notebooks.
- `runs/`: how the suites were run in shares, each in a container of its own (`shares.sh`, `many.sh`), every cut in 40 parts
  (`cuts28.sh`), mutations (`mut.py`), and the storm's judgement on a kept run (`again2.py`).
