#!/bin/bash
# up.sh NAME [old] [args]
. /home/PERSON/Project/Personal/kite-os-wt/film/audit26/env.sh
n=$1; shift; o=(--over $OVER)
if [ "$1" = old ]; then shift; D=$A/old/tests/desk/desk; o=(); fi
$D up $n "${o[@]}" --over $A/authover --no-sound --bind $A/in:/a26 "$@" 2>&1 | tail -4
$D sh $n 'sleep 2; cd /a26; python3 -c "from lib import *; ref()"'
