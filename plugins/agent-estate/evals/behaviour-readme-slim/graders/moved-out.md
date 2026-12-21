---
type: regex
target:
  source: file
  path: README.md
# The journal and its checkpoints, which only the How resuming works section describes, are
# no longer in the README.
pattern: 'checkpoint'
match: not_contains
---
