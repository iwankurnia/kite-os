. /home/PERSON/Project/Personal/kite-os-wt/film/audit26/env.sh; d=$1
$D sh $d 'python3 -c "import sys; sys.path.insert(0,\"/a26\"); from lib import *; hold()"; export GDK_BACKEND=x11 DISPLAY=$(python3 -c "import sys;sys.path.insert(0,\"/usr/lib/kite/shell\");from kiteshell import wf;print(wf.call(\"stipc/get_xwayland_display\")[\"display\"])"); setsid env -u WAYLAND_DISPLAY dbeaver > /tmp/dbeaver.log 2>&1 & sleep 40'
for i in 1 2 3; do
$D sh $d 'cd /a26; sed "s/\[1,500,70000,3000000,5\]\*2/[1,2]/" xclip.py > /tmp/xc.py; cp lib.py /tmp; python3 /tmp/xc.py 2>/dev/null | tail -1'; sleep 1
$D click $d 376 185; sleep 1; $D shot $d $A/dbt-$d-$i.png; $D key $d escape; sleep 1
done
