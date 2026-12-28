"""How long the window waits (sync.Files held) in a pull, with FILES files of the person's own in the repository."""
from base import *
def t_hold(tmp):
    a, b = pair(tmp); n = int(os.environ.get("FILES", "20000"))
    sh(a.folder, "mkdir big; cd big; for d in $(seq 200); do mkdir $d; for f in $(seq %d); do echo $d$f > $d/$f; done; done; git add .; git commit -qm big; git push -q origin main" % (n // 200)); b.git.pull()
    F = sync.Files; was = F.take, F.leave; held = []
    def take(self, wait=True):
        r = was[0](self, wait)
        if r and self.depth == 1: self.at = time.time()
        return r
    def leave(self):
        if self.depth == 1: held.append(round(time.time() - self.at, 2))
        was[1](self)
    F.take, F.leave = take, leave
    for own in (0, 1, 5000):
        nb = a.nb(); a.add(nb, nb.page_ids[0], text("x%d" % own, "w")); a.git.commit([a.path], "x")
        if own: sh(a.folder, "for f in $(git ls-files big | head -%d); do echo more >> $f; done; git commit -qam more" % own)
        sh(a.folder, "git push -q origin main")
        nb = b.nb(); b.add(nb, nb.page_ids[0], text("y%d" % own, "w")); b.git.commit([b.path], "x"); held.clear()
        t = time.time(); r = b.git.pull(); print("    %d own files changed there: pull %.2f s, %s, files held" % (own, time.time() - t, r["error"]), held); b.git.push(); a.git.pull()
main(globals())
