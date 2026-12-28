#!/bin/bash
# round.sh DISK WAY... : the changes into the VM, then a film of each way
cd ~/Project/Personal/kite-os-wt/film; D=$1; shift
[ -n "${KEEP:-}" ] || docker run --rm -i --device /dev/kvm --shm-size 256m --name kite-film-put -v "$PWD":/film kite-film /film/put.sh $D 2>&1 | tail -4
for w in "$@"; do docker run --rm -i --device /dev/kvm --shm-size 256m --name kite-film-take -e BASE=/film/disk/$D.qcow2 -v "$PWD":/film kite-film /film/take.sh $D-$w $w >/dev/null 2>&1; echo "== $D $w"; python3 read.py out/$D-$w | awk '/asked|power button/{p=1} p' | head -14; done
