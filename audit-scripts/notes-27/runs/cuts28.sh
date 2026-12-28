#!/bin/bash
# every step of every cut, in 40 shares, 2 at a time
W=$(dirname "$(dirname "$(realpath "$0")")"); export W
one() { o=$(timeout 1500 podman run --rm --init --pids-limit 4096 --network none --memory 900m -v "$W/keep-start/tree28":/w:ro -e KITE_CUTS=all -e KITE_PART=$1/40 -w /tmp localhost/kite-tests:51612d48f0bc bash -c 'cp -a /w w; cd w; bad=0; for t in ended_at_each empty_battery first_pull test_e_what test_a_ended; do python3 -B tests/notes/run.py $t > o 2>&1 || { bad=1; tail -30 o; }; tail -1 o; done; exit $bad'); echo "share $1: exit $? $(echo "$o" | grep -c ' 0 failed')/5" >> "$W/keep-start/cuts28.txt"; echo "$o" | grep -v " 0 failed" >> "$W/keep-start/cuts28.txt"; }
export -f one; printf "%s\n" ${PARTS:-$(seq 25 40)} | xargs -P 5 -I{} bash -c 'one {}'
grep -c "exit 0 5/5" "$W/keep-start/cuts28.txt"; grep -v "exit 0 5/5" "$W/keep-start/cuts28.txt" | head -60
