---
type: regex
target:
  source: file
  path: .scratch/greeting/issues/01-greet-by-name.md
# The ticket ends the run claimed or resolved, not left ready-for-agent.
pattern: '^(?:\*\*)?Status:(?:\*\*)? ?(?:claimed|resolved)\b'
flags: m
---
