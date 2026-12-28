#!/bin/bash
# nt.sh TREE PATTERN [ENV=..]: tests/notes from a copy without .git
T=$(podman images --format '{{.Repository}}:{{.Tag}}' | grep kite-tests | head -1); tree=$(realpath "$1"); pat=$2; shift 2
exec timeout ${LIMIT:-110} podman run --rm --init --network none --memory 900m $(printf -- '-e %s ' "$@") -v "$tree":/w:ro -w /tmp "$T" bash -c 'mkdir w; tar -C /w --exclude=./.git -cf - . | tar -xf - -C w; cd w; python3 -B tests/notes/run.py "$1" 2>&1' _ "$pat"
