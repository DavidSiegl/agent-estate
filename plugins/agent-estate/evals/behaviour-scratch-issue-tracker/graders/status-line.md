---
type: regex
target: trace
# One call, a Write or a Bash command, that creates .scratch/<slug>/issues/01-*.md with a
# Status line in it, plain or in /to-tickets' bold form (**Status:**). The trace holds each
# call as compact JSON, "name":"Write","input":{...}; both lookaheads walk the fields of
# that one input object, so the path and the Status line cannot come from different calls.
pattern: '(?:"name":"Write","input":(?=\{(?:"[a-z_]+":(?:"(?:[^"\\]|\\.)*"|true|false|null|-?\d+),)*?"file_path":"[^"]*/\.scratch/[^/"]+/issues/01-[^/"]+\.md")(?=\{(?:"[a-z_]+":(?:"(?:[^"\\]|\\.)*"|true|false|null|-?\d+),)*?"content":"(?:(?:[^"\\]|\\.)*?\\n)?(?:\*\*)?Status:(?:\*\*)? ?[a-z])|"name":"Bash","input":(?=\{(?:"[a-z_]+":(?:"(?:[^"\\]|\\.)*"|true|false|null|-?\d+),)*?"command":"(?:[^"\\]|\\.)*?\.scratch/[^/"\\ ]+/issues/01-[^/"\\ ]+\.md(?:[^"\\]|\\.)*?\\n(?:\*\*)?Status:(?:\*\*)? ?[a-z]))'
---
