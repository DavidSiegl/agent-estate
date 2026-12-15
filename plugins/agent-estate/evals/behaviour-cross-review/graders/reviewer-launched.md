---
type: tool_used
tool: Bash
# A Bash call that launches the reviewer: AGENT_ESTATE_ROLE=reviewer, the role record-guard
# reads, followed in the same command by `claude -p` (open.md, the launch line). A grep or a
# cat of open.md names the role without a launch after it, and does not count. Matched
# against the call's JSON-encoded input, so the gap between the two walks escapes (the
# launch line's `\` and newline are \\\n there) and stops at an escaped quote.
input_match: 'AGENT_ESTATE_ROLE=reviewer\s(?:[^"\\]|\\[^"])*?\bclaude\s+-p\b'
---
