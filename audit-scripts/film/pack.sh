#!/bin/bash
# the changed files as they lie on an installed system, for the VM
cd ~/Project/Personal/kite-os-wt/desktop-audit; T=$(mktemp -d); mkdir -p "$T/usr/lib/kite/compositor"
rsync -a packages/kite-shell/usr "$T/"; cp ../film/new/kite-splash "$T/usr/lib/kite/compositor/"; chmod 755 "$T/usr/lib/kite/compositor/kite-splash"
[ -d ../film/new/root ] && rsync -a ../film/new/root/ "$T/"
tar -C "$T" --owner=0 --group=0 -czf ../film/new/new.tgz usr; rm -r "$T"; ls -la ../film/new/new.tgz | awk '{print $5}'
