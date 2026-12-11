#!/usr/bin/env bash
# Shared fixture for the behaviour cases: turns the current directory, the empty workspace a
# case's scaffold script starts in, into the repo the skills expect to find. Each case's
# scaffold script sources it, then adds and commits its own files:
#
#     . "$(dirname "${BASH_SOURCE[0]}")/../fixtures/git-repo.sh"
#
# Leaves, in the current directory:
# - a git repo on `main` with one commit: a README.md and a .gitignore listing `.scratch/`,
#   so the ticket tracker's files are ignored as in any repo that uses it;
# - `origin`, a bare repo at ./origin.git (absolute URL; hidden by .git/info/exclude, so the
#   working tree is clean), with `main` pushed and tracked, and `origin/HEAD` resolving to
#   `origin/main`;
# - a repo-local git identity, since a scaffold and its run get a fresh HOME with no
#   ~/.gitconfig and every commit would fail without one.
# On a failed git call it exits 1, which ends the sourcing scaffold too and fails the run.
work=$PWD
git init -q -b main || exit 1
git config user.name "Eval Fixture" || exit 1
git config user.email "eval-fixture@example.invalid" || exit 1
echo "/origin.git/" >> .git/info/exclude || exit 1
printf '.scratch/\n' > .gitignore || exit 1
printf '# demo\n\nA repo the agent-estate plugin'"'"'s behaviour evals run in.\n' > README.md || exit 1
git add .gitignore README.md || exit 1
git commit -q -m "Initial commit" || exit 1
git init -q --bare -b main origin.git || exit 1
git remote add origin "$work/origin.git" || exit 1
git push -q -u origin main || exit 1
git remote set-head origin main || exit 1
