#!/bin/bash
# Inside tests/local/run.sh: every suite but tests/test-shell.sh, one line each.
sed -n '/^echo "== shellcheck"/,/^tests\/test-system.sh/p' tests/run-all.sh | sed '$d' > /tmp/lint.sh
( set -euo pipefail; REPO=$PWD; . /tmp/lint.sh ) > /tmp/lint.log 2>&1 && echo "OK   lint and package build" || { echo "FAIL lint and package build"; tail -30 /tmp/lint.log; }
for t in system hardware bios graphics howdy storage flavour notes machines git-credentials installer installer-app setup; do
  tests/test-$t.sh > /tmp/$t.log 2>&1 && echo "OK   $t: $(grep -E 'passed' /tmp/$t.log | tail -1)" || { echo "FAIL $t: $(grep -E 'passed|failed' /tmp/$t.log | tail -1)"; grep -E "FAIL|^E  |^FAILED|Error" /tmp/$t.log | head -20; }
done
