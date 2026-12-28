from base import *
import threading, signal
def other_git():
    "a crash of Notes left its word; the person's `git commit` waits in the editor, run in several ways"
    for how in ("cd", "-C", "--git-dir", "GIT_DIR"):
        a, b = pair(); open(a.folder+"/own.txt","w").write("own\n"); git(a.folder,"add","own.txt")
        open(a.git.cut.path,"w").close(); ed = SB+"/ed.sh"; open(ed,"w").write("#!/bin/sh\nsleep 6\necho mine >\"$1\"\n"); os.chmod(ed,0o755)
        env = dict(os.environ, GIT_EDITOR=ed); cwd = "/"; args = ["git"]
        if how == "cd": cwd = a.folder
        elif how == "-C": args += ["-C", a.folder]
        elif how == "--git-dir": args += ["--git-dir="+a.folder+"/.git", "--work-tree="+a.folder]
        else: env.update(GIT_DIR=a.folder+"/.git", GIT_WORK_TREE=a.folder)
        p = subprocess.Popen(args+["commit","-a"], cwd=cwd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE); time.sleep(1.5)
        l0 = os.path.exists(a.folder+"/.git/index.lock"); r = sync.Git(a.folder).cut.finish(1); l1 = os.path.exists(a.folder+"/.git/index.lock")
        p.wait(); print("  %-10s lock %s -> %s, finish says %r; the person's commit: rc %s %s" % (how, l0, l1, r, p.returncode, p.stderr.read()[-90:]))
def hang():
    "the server never answers"
    a, b = pair(); s = SB+"/ssh.sh"; open(s,"w").write("#!/bin/sh\nsleep 1000\n"); os.chmod(s,0o755)
    git(a.folder,"config","core.sshCommand",s); git(a.folder,"remote","set-url","origin","git@example.invalid:x/y.git")
    sync.NETWORK_TIMEOUT = 8; w = Window(a.nb(), a.git); w.write(w.nb.page_ids[0], S("x")); t = threading.Thread(target=lambda: print("  pull:", a.git.pull(), a.git.status())); t0=time.time(); t.start()
    worst = 0
    while t.is_alive():
        t1=time.time(); w.write(w.nb.page_ids[0], S("y%d"%int(t1*1000))); assert w.save_now(); worst=max(worst,time.time()-t1); time.sleep(.02)
    print("  %.1f s, slowest save meanwhile %.0f ms" % (time.time()-t0, worst*1000), "left:", os.path.exists(a.git.cut.path), subprocess.run("pgrep -f ssh.sh", shell=True, capture_output=True, text=True).stdout.split())
def rewritten():
    "the server's history is rewritten (force-push of an orphan) after both had synced; A has something unsent"
    a, b = pair(); n=a.nb(); add(n, n.page_ids[0], text("t1","FIRST")); a.go(); b.go()
    git(b.folder,"checkout","-q","--orphan","fresh"); git(b.folder,"commit","-qm","squashed"); git(b.folder,"branch","-D","main"); git(b.folder,"branch","-m","main"); git(b.folder,"push","-qf","origin","main"); git(b.folder,"branch","-u","origin/main"); b.git=sync.Git(b.folder)
    m=b.nb(); add(m, m.page_ids[0], text("t2","SECOND")); m.page(m.page_ids[0])["items"]=[i for i in m.page(m.page_ids[0])["items"] if i["id"]!="t1x"]; b.go()
    n=a.nb(); add(n,n.page_ids[0], text("t3","THIRD")); a.go(); b.go(); print(show(a), show(b)[1]==show(a)[1])
def rewritten_pw():
    "the same with a password on both"
    a, b = pair(); n=a.nb(); add(n, n.page_ids[0], text("t1","FIRST")); n.encrypt("first words"); a.go(); b.go()
    git(b.folder,"checkout","-q","--orphan","fresh"); git(b.folder,"commit","-qm","squashed"); git(b.folder,"branch","-D","main"); git(b.folder,"branch","-m","main"); git(b.folder,"push","-qf","origin","main"); git(b.folder,"branch","-u","origin/main"); b.git=sync.Git(b.folder)
    m=b.nb("first words"); m.change_password("second words"); add(m, m.page_ids[0], text("t2","SECOND")); b.go()
    n=a.nb("first words"); add(n,n.page_ids[0], text("t3","THIRD")); a.go(); b.go(); print(show(a,["second words","first words"]), show(b,"second words"))
def read_only_git():
    a, b = pair(); n=b.nb(); add(n, n.page_ids[0], S("b")); b.go(); subprocess.run(["chmod","-R","a-w",a.folder+"/.git"]); 
    print("  (root ignores modes)" if os.getuid()==0 else "", a.go()); subprocess.run(["chmod","-R","u+w",a.folder+"/.git"])
def attributes():
    "the person's repository has its own .gitattributes for *.json"
    for line in ("*.json text eol=crlf", "*.json merge=union", "*.json -merge", "* text=auto", "*.json diff=json merge=ours"):
        a, b = pair(); open(a.folder+"/.gitattributes","w").write(line+"\n"); git(a.folder,"add","."); git(a.folder,"commit","-qm","i"); git(a.folder,"push","-q"); b.git.pull()
        for c in (a,b): m=c.nb(); add(m,m.page_ids[0],S("x"+c.folder[-1]))
        a.go(True); e=b.go(True); a.go(True); 
        try: s = show(b)
        except Exception as x: s = repr(x)
        print("  %-28s %s | %s" % (line, [x[:60] for x in e], s))
def both_way_out():
    "two passwords; the way out as told"
    a, b = pair(); 
    for c,p in ((a,"first words"),(b,"second words")): m=c.nb(); add(m,m.page_ids[0],text("t"+c.folder[-1],"FROM"+c.folder[-1])); m.encrypt(p)
    a.go(); print(b.go(True)); m=b.nb("second words"); m.decrypt(); print(b.go(True)); a.go(); print(show(a,"first words"), show(b,"first words"))
    print("way out by taking it off on both:"); a, b = pair()
    for c,p in ((a,"first words"),(b,"second words")): m=c.nb(); add(m,m.page_ids[0],text("t"+c.folder[-1],"FROM"+c.folder[-1])); m.encrypt(p)
    a.go(); b.go(True); b.nb("second words").decrypt(); a.nb("first words").decrypt(); print(a.go(True), b.go(True), a.go(True)); print(show(a), show(b))
for f in (other_git, hang, rewritten, rewritten_pw, read_only_git, attributes, both_way_out): case(f)
