p="/work/fix/packages/kite-notes/usr/lib/kite/notes/kitenotes/sync.py"; s=open(p).read()
s=s.replace('''    def _merge_it(self, merged, old, url):
''','''    def _merge_it(self, merged, old, url):
        def names(*args):
            return set(filter(None, self._git([*args, "-z"])[1].split("\\0")))
        if old:
            touched = names("diff", "--no-renames", "--name-only", "HEAD..." + merged)
            own = names("diff", "--cached", "--name-only", "HEAD") or \\
                touched & (names("diff", "--name-only", "HEAD") | names("ls-files", "--others"))
            if own:
                return self._fail("Couldn't merge: %s not committed in git" % ", ".join(sorted(own)[:3]), changed=[])
''',1); open(p,"w").write(s)
