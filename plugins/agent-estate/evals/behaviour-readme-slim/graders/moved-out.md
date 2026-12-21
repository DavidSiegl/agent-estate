---
type: regex
target:
  source: file
  path: README.md
# The checkpoint interval, which only the body of How resuming works states, is no longer in the
# README; a pointer sentence may still name the journal or its checkpoints.
pattern: 'every 500 files'
match: not_contains
---
