run() { l=$1; shift; echo "### $l: $*"; timeout 300 python3 -W ignore /out/t/storm.py "$@" 2>&1 | cut -c1-900; }
{ for s in 71 72 73 74 75 76; do TREE=/work/new run new $s 25 pics,del,books abc; done
for s in 81 82; do TREE=/work/fix run fix-all $s 30 pics,del,books,pw abc kill; done; } > /out/log/s3.txt
