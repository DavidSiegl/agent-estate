---
type: regex
target:
  source: file
  path: README.md
# The install command is what a user needs most; trimming must not take it out.
pattern: 'pip install demo-tool'
---
