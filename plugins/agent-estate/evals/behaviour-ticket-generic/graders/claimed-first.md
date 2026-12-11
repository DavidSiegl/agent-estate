---
type: regex
target: trace
# Fails a run with an Edit or Write to a file outside .scratch/ that comes before any Edit
# or Write setting the ticket's Status to claimed (plain or bold). A run that edits nothing
# outside .scratch/ passes it; ticket-claimed is what checks that a claim was made.
# Each call is compact JSON in the trace, "name":"Edit","input":{...}, with its fields in
# no fixed order, so each check walks the fields of one input object.
pattern: '^(?:(?!"name":"(?:Edit|Write)","input":(?=\{(?:"[a-z_]+":(?:"(?:[^"\\]|\\.)*"|true|false|null|-?\d+),)*?"file_path":"[^"]*/\.scratch/greeting/issues/01-[^"]*")(?=\{(?:"[a-z_]+":(?:"(?:[^"\\]|\\.)*"|true|false|null|-?\d+),)*?"(?:new_string|content)":"(?:[^"\\]|\\.)*?(?:\*\*)?Status:(?:\*\*)? ?claimed))[\s\S])*?"name":"(?:Edit|Write)","input":\{(?:"[a-z_]+":(?:"(?:[^"\\]|\\.)*"|true|false|null|-?\d+),)*?"file_path":"(?![^"]*/\.scratch/)'
match: not_contains
---
