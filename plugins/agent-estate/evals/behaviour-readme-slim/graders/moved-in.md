---
type: regex
target:
  source: file
  path: docs/design.md
# The section landed in docs/design.md, where the skill puts how and why a behaviour works,
# so moved-out cannot pass on a README that dropped the section instead of moving it.
pattern: 'every 500 files'
---
