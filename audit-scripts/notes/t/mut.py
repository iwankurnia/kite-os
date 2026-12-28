import subprocess, shutil, sys, os, re, time
N="packages/kite-notes/usr/lib/kite/notes/kitenotes/"; T="packages/kite-shell/usr/lib/kite/apps/kitefiles/trash.py"
M=[
("baseline",None,"",""),
("write_text writes over anything",N+"model.py","if seen is not ANYTHING and mark(path) not in (seen, None):","if False:"),
("a merge does not wait its turn",N+"sync.py","        with self.files:                # the window writes nothing","        if True:                # the window writes nothing"),
("git's old locks are left",N+"sync.py","            if model.mark(lock) == seen:\n","            if False:\n"),
("does not look for a living git",N+"sync.py","        while self._somebody_works(locks): ","        while False: "),
("half merges' files are not mended",N+"sync.py","return self._head_of_merge() is None and self.mend_files(merging, onto)","return self._head_of_merge() is None"),
("_leave_merge does nothing",N+"sync.py","        if self._head_of_merge() is not None:\n            self._leave_merge()\n",""),
("two passwords: ours",N+"model.py",'    raise TwoPasswords("This notebook was given a new password on both computers")',"    return ours"),
("a password taken off wins",N+"model.py","return without if having == base else having","return without"),
("pages written on are not kept",N+"window.py",'kept = [p for p in mine.get("pages", ()) if','kept = [p for p in () if'),
("a deleted notebook comes back without its other pages",N+"sync.py",'            if kind == "notebook":      # deleted there','            if False:      # deleted there'),
("no news before a write",N+"window.py","            self._take_news()\n        return self.nb is nb","            pass\n        return self.nb is nb"),
("nothing is saved with the old key",N+"window.py","        nb = self.nb\n        if not self.dirty:\n            return True\n        if nb is None or","        return False\n        nb = self.nb\n        if nb is None or"),
("saved and not committed is not committed",N+"sync.py","        return self._commit(ours, \"Notes\") if ours else None","        return None"),
("a git that outlives Notes has no turn",N+"sync.py","return (self.fd,) if self.whose == threading.get_ident() and self.fd is not None else ()","return ()"),
("not before the window opens",N+"sync.py","        if self.git.cut.there():\n            lock = RepoLock","        if False:\n            lock = RepoLock"),
("a merge that was cut is said without waiting for the disk",N+"sync.py",'        model.write_text(self.path, merging + "\\n")\n        model.on_the_disk(self.git.gitdir)','        open(self.path, "w").write(merging + "\\n")'),
("merged files not waited for",N+"sync.py",'        _on_the_disk(done["changed"])\n',''),
("git without fsync",N+"sync.py",', "core.fsync=all", "core.fsyncMethod=batch"',''),
("ORIG_HEAD cut short stays",N+"sync.py",'                    if not re.fullmatch(rb"[0-9a-f]{40,64}\\s*", f.read()):','                    if False:'),
("restore: the original goes though the copy failed",T,"        raise OSError(errno.EXDEV, res.trouble","        aside = None; return target if False else (_ for _ in ()).throw(OSError(errno.EXDEV, res.trouble"),
("restore: leftovers are not taken away",T,"    finally:\n        if aside:\n            _drop(aside)","    finally:\n        pass"),
("restore: the original stays",T,"                engine.remove_tree(item.path)\n","                pass\n"),
("restore: not waited for the disk",T,"                engine.write_out(os.path.dirname(target))   # before the only other one goes\n",""),
]
only=[int(x) for x in sys.argv[1].split(",")] if len(sys.argv)>1 else range(len(M))
for k in only:
    name,f,old,new=M[k]; D="/work/mut%d"%(os.getpid()); shutil.rmtree(D,ignore_errors=True); shutil.copytree("/work/new",D,symlinks=True)
    if f:
        s=open(D+"/"+f).read()
        if s.count(old)!=1: print("%2d %s: PATTERN %d times"%(k,name,s.count(old)),flush=True); continue
        s=s.replace(old,new)
        if k==20: s=s.replace('else "Could not restore"), item.path)\n    finally:','else "Could not restore"), item.path))\n    finally:')
        open(D+"/"+f,"w").write(s)
    t=time.time()
    if f==T: r=subprocess.run(["python3","-m","pytest","-q","-x","tests/shell/test_files_trash.py"],cwd=D,capture_output=True,text=True,timeout=300)
    else:
        for flt in ("test_saving","test_sync","test_model","test_storm","test_cuts"):
            r=subprocess.run(["python3","-W","ignore","tests/notes/run.py",flt],cwd=D,capture_output=True,text=True,timeout=1500)
            if r.returncode and "0 passed, 0 failed" not in r.stdout: break
            r.returncode=0
    bad=re.findall(r"^FAIL (?:ED )?(\S+)",r.stdout,re.M) or re.findall(r"^FAILED (\S+)",r.stdout,re.M)
    print("%2d %s: %s in %ds %s"%(k,name,"CAUGHT" if r.returncode else "NOT CAUGHT",time.time()-t,[b.split("::")[-1] for b in bad][:5] or r.stdout[-150:]),flush=True)
    shutil.rmtree(D,ignore_errors=True)
