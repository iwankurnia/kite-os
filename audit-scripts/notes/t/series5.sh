run() { l=$1; shift; echo "### $l: $*"; timeout 300 python3 -W ignore /out/t/storm.py "$@" 2>&1 | cut -c1-600; }
{ for s in 81 83 85 86; do KEEP=/work/kw$s TREE=/work/fix run fix $s 25 del,books,pw abc kill;  done; } > /out/log/s6.txt
