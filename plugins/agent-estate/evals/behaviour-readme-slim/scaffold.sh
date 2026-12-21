#!/usr/bin/env bash
# The fixture's repo with a README that runs from a one-line pitch through install and usage
# into a section on how resuming works inside: a journal replayed from its last checkpoint.
# A user who only installs and runs the tool would not miss that section, so readme-sync
# moves it to docs/design.md. No docs/ exists yet.
. "$(dirname "${BASH_SOURCE[0]}")/../fixtures/git-repo.sh" || exit 1
cat > README.md <<'MD' || exit 1
# demo

A command-line tool that copies a directory tree to a remote host and picks up where it
stopped after a crash.

## Install

```bash
pip install demo-tool
```

## Usage

```bash
demo copy ./photos backup-host:/srv/photos
```

`--resume` continues a copy that stopped.

## How resuming works

Every file copied is appended to a journal under `.demo/journal`, one line per file with
its size and checksum. On `--resume`, demo replays the journal from its last checkpoint,
which it writes every 500 files, and checks each journaled file's checksum on the remote
host before skipping it. A file whose checksum differs is copied again. Checkpoints keep a
replay short on large trees: without them, resuming a copy of a million files would read
every journal line. The journal is deleted when a copy finishes.
MD
git add README.md || exit 1
git commit -q -m "README: install, usage and how resuming works" || exit 1
git push -q || exit 1
