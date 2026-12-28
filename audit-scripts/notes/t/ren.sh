set -u; cd $(mktemp -d); export GIT_CONFIG_GLOBAL=/dev/null GIT_AUTHOR_NAME=a GIT_AUTHOR_EMAIL=a@b GIT_COMMITTER_NAME=a GIT_COMMITTER_EMAIL=a@b
git init -q -b main .; seq 50 > p; echo > o; git add .; git commit -qm b; git checkout -qb x; git mv p q; echo x >> q; git commit -qam x; git checkout -q main; git mv p r; echo y >> r; git commit -qam y; M=$(git rev-parse main)
try() { git reset -q --hard $M; "$@"; echo "== $* rc $?"; git ls-files -s | cut -c1-20,45-; git reset -q --hard $M; }
try git merge -q --no-edit x
try git merge -q --no-edit -Xno-renames x
try git merge -q --no-edit -Xfind-renames=100% x
try git -c merge.renames=false merge -q --no-edit x
try git -c merge.renames=false -c diff.renames=false merge -q --no-edit x
try git merge -q --no-edit -s recursive -Xno-renames x
try git merge -q --no-edit -s resolve x
