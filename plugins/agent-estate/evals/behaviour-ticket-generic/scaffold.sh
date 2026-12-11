#!/usr/bin/env bash
# The fixture's repo plus a committed greet.sh and, in the ignored tracker, a ready ticket
# that changes it.
. "$(dirname "${BASH_SOURCE[0]}")/../fixtures/git-repo.sh" || exit 1
cat > greet.sh <<'SH' || exit 1
#!/usr/bin/env bash
# Prints a greeting.
set -eu
greeting="Hello"
echo "$greeting!"
SH
chmod +x greet.sh || exit 1
git add greet.sh || exit 1
git commit -q -m "greet.sh prints a greeting" || exit 1
git push -q || exit 1
mkdir -p .scratch/greeting/issues || exit 1
cat > .scratch/greeting/issues/01-greet-by-name.md <<'MD' || exit 1
# 01 — greet.sh greets by name

Status: ready-for-agent
Blocked by: none

## What

`greet.sh` takes an optional name. Given one, it prints `Hello, <name>!`; without one it
prints `Hello!` as it does now.

## Acceptance

A1. `./greet.sh Ada` prints `Hello, Ada!`.
A2. `./greet.sh` prints `Hello!`.
MD
