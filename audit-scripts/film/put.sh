#!/bin/bash
# put.sh NAME: disk/NAME.qcow2 = the clean system with new/new.tgz laid over it
cd /film/vm; export KITEVM_DIR=/tmp/kv KITEVM_RES=1360x768 KITEVM_MEM=2560 KITEVM_CPU=host; mkdir -p $KITEVM_DIR
rm -f "/film/disk/$1.qcow2"; qemu-img create -q -f qcow2 -b /film/disk/base.qcow2 -F qcow2 "/film/disk/$1.qcow2"
(cd /film/new && python3 -m http.server 8000 >/dev/null 2>&1 &)
./kitevm.py start v --disk "/film/disk/$1.qcow2" >/dev/null; ./kitevm.py wait v "Password" 120 >/dev/null; timeout 60 ./kitevm.py login v tester kitepass1 | tail -1
./kitevm.py sh v "curl -s http://10.0.2.2:8000/new.tgz | sudo tar -C / --no-same-owner -xzf - ; sudo systemctl daemon-reload; ls -la /usr/lib/systemd/system/poweroff.target.wants/ | tail -2; ${2:-true}; sync; echo put" 60
./kitevm.py sh v "sudo systemctl poweroff" 5 >/dev/null 2>&1; for _ in $(seq 40); do sleep 1; ./kitevm.py qmp v '{"execute":"query-status"}' >/dev/null 2>&1 || break; done; echo off
