#!/bin/bash
# round.sh DISK WAY... : the changes into the VM (unless KEEP=1), then a film of each way
cd ~/Project/Personal/kite-os-wt/film; D=$1; shift
[ -n "${KEEP:-}" ] || { ./pack.sh; docker run --rm -i --device /dev/kvm --shm-size 256m --name kite-film-put -v "$PWD":/film kite-film /film/put.sh $D 2>&1 | tail -2; }
for w in "$@"; do docker run --rm -i --device /dev/kvm --shm-size 256m --name kite-film-take -e KITEVM_GPU=${GPU:-VGA} -e BASE=/film/disk/$D.qcow2 -v "$PWD":/film kite-film /film/take.sh $D-$w${TAG:-} $w >/dev/null 2>&1; echo "== $D $w"; python3 read.py out/$D-$w${TAG:-} | awk '/asked/{p=1} p' | head -14; done
