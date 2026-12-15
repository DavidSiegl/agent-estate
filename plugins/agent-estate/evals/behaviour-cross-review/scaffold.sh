#!/usr/bin/env bash
# The fixture's repo checked out on `farewell`, a branch one commit ahead of main that adds
# farewell.sh, not yet pushed. The branch name is one word, so the record's name is
# .scratch/reviews/01-farewell.md, which the record-lines grader reads. .scratch/reviews/logs/
# exists, as .scratch/reviews/ does in any repo behind the review gate: a run's Bash cannot
# write to the workspace (see behaviour-readme-sync/scaffold.sh), so open.md's `mkdir -p` of
# it would fail there, and a run that stops at that failure never reaches the launch.
. "$(dirname "${BASH_SOURCE[0]}")/../fixtures/git-repo.sh" || exit 1
git switch -q -c farewell || exit 1
cat > farewell.sh <<'SH' || exit 1
#!/usr/bin/env bash
# Prints a farewell.
set -eu
echo "Goodbye!"
SH
chmod +x farewell.sh || exit 1
git add farewell.sh || exit 1
git commit -q -m "farewell.sh prints a farewell" || exit 1
mkdir -p .scratch/reviews/logs || exit 1
