#!/bin/bash
# bg.sh DESK OUT CMD
. /home/PERSON/Project/Personal/kite-os-wt/film/audit26/env.sh
setsid timeout 595 $D sh $1 "{ $3 ; } > /a26/$2 2>&1" >/dev/null 2>&1 &
