D="/work/fix/packages/kite-notes/usr/lib/kite/notes/kitenotes/"
s=open(D+"model.py").read()
s=s.replace('''        params.update(crypt.seal_former(key, former, self.id))
''','''        params.update(crypt.seal_former(key, former, self.id))
        was = self.data["encryption"]
        params["start"] = was.get("start") or was["salt"]
''',1)
s=s.replace('''    if o == b or t == b:
        return theirs if o == b else ours
''','''    def start(x):
        return x.get("start") or x.get("salt")
    if (o == b or t == b) and start(o) == start(t):
        return theirs if o == b else ours
''',1)
open(D+"model.py","w").write(s)
