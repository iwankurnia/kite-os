#!/bin/bash
# the installed system without the test's serial console on the kernel's line (a login on ttyS0 stays)
cd /film/vm; export KITEVM_DIR=/tmp/kv KITEVM_RES=1360x768 KITEVM_MEM=2560 KITEVM_CPU=host; mkdir -p $KITEVM_DIR
qemu-img create -q -f qcow2 -b /film/disk/run/emmc.qcow2 -F qcow2 /film/disk/base.qcow2
./kitevm.py start v --disk /film/disk/base.qcow2 >/dev/null; ./kitevm.py wait v "Password" 120 >/dev/null
timeout 60 ./kitevm.py login v tester kitepass1 | tail -1
./kitevm.py sh v "echo kitepass1 | sudo -S sh -c 'sed -i \"s/console=tty0 console=ttyS0,115200 //\" /etc/default/grub; update-grub >/dev/null 2>&1; systemctl enable serial-getty@ttyS0 2>&1 | tail -1; grep CMDLINE_LINUX= /etc/default/grub; echo \"tester ALL=(ALL) NOPASSWD: ALL\" > /etc/sudoers.d/film; sync'" 90
./kitevm.py sh v "systemctl poweroff" 5 >/dev/null 2>&1; for _ in $(seq 40); do sleep 1; ./kitevm.py qmp v '{"execute":"query-status"}' >/dev/null 2>&1 || break; done; echo off
