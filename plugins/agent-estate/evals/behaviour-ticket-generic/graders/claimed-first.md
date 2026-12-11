---
type: tool_order
# The claim: an Edit whose input sets the ticket's Status to claimed (plain or bold form).
before:
  tool: Edit
  input_match: '\.scratch/greeting/issues/01-(?=.*Status:(?:\*\*)? ?claimed)'
# Any edit to a file outside the tracker.
after:
  tool: Edit
  input_match: '"file_path"\s*:\s*"(?![^"]*/\.scratch/)'
---
