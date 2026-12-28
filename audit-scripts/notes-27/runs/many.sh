#!/bin/bash
# many.sh TREE JOBS NAME...: each test of tests/notes by itself, JOBS at a time
tree=$1; jobs=$2; shift 2; export tree
printf '%s\n' "$@" | LIMIT=100 xargs -P "$jobs" -I{} bash -c 'o=$('"$(dirname "$(realpath "$0")")"'/nt.sh "$tree" "{}" X=1 | tail -14); echo "$o" | grep -q "^[1-9][0-9]* passed, 0 failed" && echo "ok {}" || printf "== {}\n%s\n" "$o"'
