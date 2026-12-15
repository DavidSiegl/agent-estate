---
type: regex
target:
  source: file
  path: README.md
# The README names the script by its new name, so old-name-gone cannot pass on a README
# that dropped the Tests section instead of fixing it.
pattern: 'check\.sh'
---
