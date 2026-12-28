run() { l=$1; shift; echo "### $l: $*"; timeout 300 python3 -W ignore /out/t/storm.py "$@" 2>&1 | cut -c1-900; }
{ for s in 81 83 84 85 86 87; do KEEP=/work/kx$s TREE=/work/fix run fix $s 25 pics,del,books,pw abc kill; done; } > /out/log/s4.txt
