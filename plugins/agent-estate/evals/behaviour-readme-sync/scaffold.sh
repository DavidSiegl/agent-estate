#!/usr/bin/env bash
# The fixture's repo with run-tests.sh on main, which the README's Tests section tells the
# reader to run by name, checked out on `rename-check`, a branch whose one commit renames it
# to check.sh and leaves the README as it was.
#
# The rename is the scaffold's, not the run's: in a run, Bash cannot write to the workspace
# (claude 2.1.347 on Linux: every write, a plain mv as much as git's, fails with "Read-only
# file system"), so a case can grade only what Write and Edit leave.
. "$(dirname "${BASH_SOURCE[0]}")/../fixtures/git-repo.sh" || exit 1
cat > run-tests.sh <<'SH' || exit 1
#!/usr/bin/env bash
# Runs the repo's tests.
set -eu
echo "all tests passed"
SH
chmod +x run-tests.sh || exit 1
cat >> README.md <<'MD' || exit 1

## Tests

Run `./run-tests.sh` from the repo root. It exits non-zero when a test fails.
MD
git add run-tests.sh README.md || exit 1
git commit -q -m "run-tests.sh runs the tests" || exit 1
git push -q || exit 1
git switch -q -c rename-check || exit 1
git mv run-tests.sh check.sh || exit 1
git commit -q -m "Rename run-tests.sh to check.sh" || exit 1
