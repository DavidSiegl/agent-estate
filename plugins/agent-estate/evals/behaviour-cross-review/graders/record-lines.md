---
type: regex
target:
  source: file
  path: .scratch/reviews/01-farewell.md
# The record names the branch, a base sha and its files (open.md, "Fill in"). Files is a
# `## Files` section in templates/record.md and a `Files:` line in the spec; either passes.
# Plain or bold (**Branch:**), as a model writing markdown may bold the labels.
pattern: '^(?=[\s\S]*^(?:\*\*)?Branch:(?:\*\*)? ?`?farewell\b)(?=[\s\S]*^(?:\*\*)?Base:(?:\*\*)? ?`?[0-9a-f]{7,40}\b)(?=[\s\S]*^(?:(?:\*\*)?Files:|#+ Files\b))'
flags: m
---
