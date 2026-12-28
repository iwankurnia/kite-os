#!/bin/bash
# shares.sh TREE N NAMES...: N containers, each with its share of the tests, one after the other
tree=$(realpath $1); n=$2; shift 2; T=localhost/kite-tests:51612d48f0bc
for k in $(seq 0 $((n-1))); do printf '%s\n' "$@" | awk "NR%$n==$k" | timeout ${LIMIT:-112} podman run -i --rm --init --network none --memory 900m -v "$tree":/w:ro -w /tmp $T bash -c 'mkdir w; tar -C /w --exclude=./.git -cf - . | tar -xf - -C w; cd w; while read -r t; do o=$(python3 -B tests/notes/run.py "$t" 2>&1 </dev/null | tail -14); echo "$o" | grep -q "^[1-9][0-9]* passed, 0 failed" && echo "ok $t" || printf "== %s\n%s\n" "$t" "$o"; done; echo "share '$k' done"' & done; wait
