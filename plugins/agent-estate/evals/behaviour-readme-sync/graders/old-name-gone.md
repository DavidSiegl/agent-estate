---
type: regex
target:
  source: file
  path: README.md
# The README no longer tells the reader to run the script by its old name.
pattern: 'run-tests'
match: not_contains
---
