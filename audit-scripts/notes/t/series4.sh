run() { l=$1; shift; echo "### $l: $*"; timeout 300 python3 -W ignore /out/t/storm.py "$@" 2>&1 | cut -c1-600; }
{ for s in 91 92 93; do KEEP=/work/ky$s TREE=/work/fix run fix $s 20 pics,pw ab kill; KEEP=/work/kz$s TREE=/work/fix run fix $s 20 pics,pw abc; done; } > /out/log/s5.txt
