#!/bin/bash
# the ISO installed into disk/, with the VM test's own steps, up to the first desktop
cd ~/Project/Personal/kite-os-wt/film
until [ -s iso/kiteos.iso ] && [ ! -e iso/kiteos-2026.12.23-amd64.iso.part01 ] && docker image inspect kite-film >/dev/null 2>&1; do sleep 5; done
exec nice docker run --rm -i --device /dev/kvm --name kite-film-install -e KITE_VM_BIOS=0 -e KITE_VM_ALONGSIDE=0 -e KITEVM_MEM=3072 -e KITEVM_DIR=/film/disk/run -v "$PWD":/film kite-film bash -c 'cd /film/vm && ./ci-vm-test.sh /film/iso/kiteos.iso /film/disk'
