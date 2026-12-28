run() { l=$1; shift; echo "### $l: $*"; timeout 300 python3 -W ignore /out/t/storm.py "$@" 2>&1 | cut -c1-1600; }
{
for s in 11 12 13 14; do TREE=/work/new run new $s 25 pics,del,books ab; done
for s in 21 22 23 24; do KEEP=/work/kp$s TREE=/work/fix run fix-pw $s 30 pics,del,books,pw ab; done
} > /out/log/s1.txt
{
for s in 31 32 33; do KEEP=/work/kk$s TREE=/work/fix run fix-kill $s 30 pics,del,books ab kill; done
for s in 41 42; do KEEP=/work/ko$s TREE=/work/fix run fix-old $s 25 pics,del,books aB; done
for s in 51 52; do KEEP=/work/kc$s TREE=/work/fix run fix-clock $s 25 pics,del,books,clock ab; done
for s in 61 62; do KEEP=/work/kq$s TREE=/work/fix run fix-pw-kill $s 30 pics,del,books,pw abc kill; done
} > /out/log/s2.txt
echo done >> /out/log/s2.txt
