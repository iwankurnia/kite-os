#!/bin/bash
# look.sh DISK 'commands': the system started, at the login page, commands as tester on the serial line
cd /film/vm; export KITEVM_DIR=/tmp/kv KITEVM_RES=1360x768 KITEVM_MEM=2560 KITEVM_CPU=host; mkdir -p $KITEVM_DIR
qemu-img create -q -f qcow2 -b "/film/disk/$1.qcow2" -F qcow2 /tmp/kv/d.qcow2
./kitevm.py start v --disk /tmp/kv/d.qcow2 >/dev/null; ./kitevm.py wait v "Password" 120 >/dev/null; timeout 60 ./kitevm.py login v tester kitepass1 | tail -1
./kitevm.py sh v "$2" 60; ./kitevm.py shot v /film/out/look.png >/dev/null; ./kitevm.py stop v
