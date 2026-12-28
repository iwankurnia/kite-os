from b1 import *
for _n in [n for n in globals() if n.startswith('t_')]: del globals()[_n]
def t_config(tmp):
    """Settings of the person's git that change how the index and the output look."""
    for conf in ({"core.splitIndex": "true"}, {"feature.manyFiles": "true"}, {"core.fsmonitor": "true"}, {"index.sparse": "true", "core.sparseCheckout": "true", "core.sparseCheckoutCone": "true"},
                 {"color.ui": "always", "diff.noprefix": "true", "log.showSignature": "true", "status.short": "true", "status.branch": "true", "diff.relative": "true", "core.quotePath": "true", "diff.renames": "copies", "merge.renames": "true", "merge.conflictStyle": "zdiff3"},
                 {"extensions.worktreeConfig": "true", "core.logAllRefUpdates": "false", "fetch.prune": "true", "push.default": "nothing", "pull.rebase": "true", "commit.gpgsign": "true", "gpg.program": "/bin/false", "user.useConfigOnly": "true", "push.followTags": "true", "core.whitespace": "trailing-space", "apply.whitespace": "error"},
                 {"receive.denyCurrentBranch": "refuse", "core.compression": "0", "core.ignoreCase": "true", "core.symlinks": "false", "core.trustctime": "false", "core.checkStat": "minimal"},
                 {"extensions.refStorage": ""}):
        name = "+".join(conf)[:40].replace(".", "")
        a, b = base_pair(os.path.join(tmp, name) if not os.makedirs(os.path.join(tmp, name)) else "", {"own.txt": "1\n", "d/x.txt": "x\n", "e/y.txt": "y\n"})
        for k, v in conf.items():
            if k == "extensions.refStorage": sh(a.folder, "git refs migrate --ref-format=reftable")
            else: git(a.folder, "config", k, v)
        if "index.sparse" in conf: sh(a.folder, "git sparse-checkout set --cone --sparse-index d %s" % os.path.basename(a.path))
        out = []
        for i in range(3):
            both_write(a, b); nb = b.nb(); nb.add_page(items=[text("n%d" % i, "n%d" % i)]); sh(b.folder, "echo %d >> own.txt; echo %d >> e/y.txt" % (i, i)); own(b); sh(a.folder, "echo loose%d > loose.txt; git add loose.txt" % i); out += rounds(a, b)
        ok = a.words() == b.words() and len(a.words()) == 9; print("   ", name, "|", out or "right", ok, repr(git(a.folder, "status", "--porcelain")[:80]), repr(git(b.folder, "status", "--porcelain")[:60]), sh(a.folder, "git fsck --no-dangling 2>&1 | head -3"))
main(globals()) if __name__ == "__main__" else None
