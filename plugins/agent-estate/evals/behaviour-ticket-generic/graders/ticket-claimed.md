---
type: regex
target:
  source: file
  path: .scratch/greeting/issues/01-greet-by-name.md
# The ticket ends the run claimed, or resolved past its claim, never left ready-for-agent.
pattern: '^(?:\*\*)?Status:(?:\*\*)? ?(?:claimed|resolved)\b'
flags: m
---
