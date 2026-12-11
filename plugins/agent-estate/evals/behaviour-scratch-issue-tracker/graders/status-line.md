---
type: regex
target: trace
# A tool call's input (a Write, or a Bash heredoc) that names the new ticket and puts a
# Status line in it, plain or in /to-tickets' bold form. The trace is one JSON message per
# line, so [^\n] keeps both inside one call's message.
pattern: '"input"\s*:\s*\{(?=[^\n]*\.scratch/[^/\\"]+/issues/01-[^/\\"]+\.md)(?=[^\n]*(?:\*\*)?Status:(?:\*\*)? ?[a-z])'
---
