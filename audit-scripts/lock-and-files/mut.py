import subprocess,sys,os
R="/w/mut/"; K="packages/kite-shell/usr/lib/kite/"
T="tests/shell/test_recovery.py tests/shell/test_lock_covered.py tests/shell/test_powerd_session.py tests/shell/test_cover.py tests/shell/test_files_engine.py tests/shell/test_busy_pointer.py tests/shell/test_locking.py".split()
L=K+"shell/kite-lock"
M=[("nothing in screen: plain not obeyed",L,'bool(os.environ.get("KITE_LOCK_PLAIN"))','False'),
("no held",K+"shell/kitelock/covered.py",'        self.tell(b"held")\n',''),
("join trusts no note",L,'if state is None and covered.noted() and covered.uncover():','if False:'),
("on_limit without patience",K+"shell/kitelock/covered.py",'        if again:\n','        if False:\n'),
("when_seen gives up",K+"shell/kitelock/covered.py",'if not self.cover.gone() and self.now() < end:','if False:'),
("log begins anew",L,'"a" if small else "w"','"w"'),
("log never begins anew",L,'"a" if small else "w"','"a"'),
("no delay: not at once",K+"shell/kiteshell/powerd.py",'            self.spawn_lock(finished, at_once=True)\n            return\n','            self.lock("before sleep")\n            return\n'),
("a file cut is broken",K+"apps/kitefiles/engine.py",'min(st.st_size, os.fstat(fd_in).st_size)','st.st_size'),
("no word of the tray",K+"shell/kiteshell/tray.py",'                self.tell_busy(sender)\n',''),
("tray without a pid",K+"shell/kiteshell/busy.py",'    if pid:\n        _order(TRAY','    if True:\n        _order(TRAY'),
("no asked",L,'            tell(b"asked")','            pass'),
("compositor not asked",L,'            truth = is_locked()','            truth = False'),
("one watcher only",L,'    for n in range(WATCHERS):','    for n in range(1):'),
("page outlives the watcher",L,'    if not die_with_the_watcher(ping_fd):','    if False:'),
("no uncover",L,'            covered.uncover()\n        plain','            pass\n        plain'),
("not looked after 6 s",L,'limit = LOOK_WAIT if begun and not looked else','limit = LOOK_WAIT if False else'),
("no rest key",L,'            if ready and keys.pressed():\n                return','            if False:\n                return'),
("watch lock not waited for",L,'            if hold_watch_lock() is None:','            if hold_watch_lock() is None and False:'),
("sysfs",K+"apps/kitefiles/engine.py",'KERNEL_TYPES','(lambda *a: ())() and KERNEL_TYPES'),
]
env=dict(os.environ,PYTHONPATH="/tools",HOME="/tmp/h",PYTHONDONTWRITEBYTECODE="1"); os.makedirs("/tmp/h",exist_ok=True)
for n,f,a,b in M:
    if f:
        s=open(R+f).read()
        if s.count(a)!=1: print("??",n,s.count(a),flush=True); continue
        open(R+f,"w").write(s.replace(a,b))
    r=subprocess.run([sys.executable,"-m","pytest","-q","-p","no:cacheprovider","-x"]+[t for t in T if f and any(w in t and v in f for v,w in (("kite-lock","recovery"),("kite-lock","lock_covered"),("covered","lock_covered"),("cover.py","test_cover"),("powerd","powerd"),("engine","engine"),("tray","busy"),("busy","busy"),("covered","recovery"),("covered","covered"),("kite-lock","locking"),("powerd","locking")))],cwd=R,env=env,capture_output=True,text=True)
    fails=[l[7:110] for l in r.stdout.splitlines() if l.startswith("FAILED")]
    print("%-32s %s %s"%(n,"SURVIVES" if r.returncode==0 and f else r.stdout.strip().splitlines()[-1][:80],fails[:1]),flush=True)
    if f: open(R+f,"w").write(s)
