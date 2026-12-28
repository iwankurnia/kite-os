#!/bin/bash
# run.sh [-e VAR=..] SCRIPT.py [filter]   (from anywhere)
W=/home/eyvan/Project/kite-os-wt; T=localhost/kite-tests:51612d48f0bc
E=(); while [ "$1" = -e ]; do E+=(-e "$2"); shift 2; done
exec timeout ${LIMIT:-110} podman run --rm --init --pids-limit 4096 --network none --memory 1500m "${E[@]}" -v $W/audit27-notes:/w:ro -v $W/keep-audit:/keep -w /w $T python3 -B /keep/t/"$@"
