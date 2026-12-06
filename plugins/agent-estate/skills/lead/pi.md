# The lead in pi

Part of `lead`: `lead.md`'s dispatch (L2) and resumes (L3) with pi in place of
Claude Code.

pi has no background tasks, so dispatch the frontier as jobs of one bash call
and wait for all of them, with a timeout long enough for the slowest:

```bash
AGENT_ESTATE_ROLE=implementer timeout -k 2m 120m \
  pi -p --mode json --session-id "$SID" --tools read,grep,find,ls,bash,edit,write \
  "/skill:lead implement $TICKET" > "$LOG" 2> "$LOG.err" &
# … one per ticket, each from its own worktree
wait
```

`LOG` is the ticket's, as in `lead.md`'s L2. The `timeout` ends a hung run,
so the `wait`, and the bash call's own timeout, which must be longer than
that limit, are never what stops the wave. Resume with the same
`--session-id`. Check each log as `cross-review`'s `pi.md`
says, since `pi -p` exits 0 even when the run failed. pi has no per-path deny,
so the implementer leaving `spec.md` alone rests on this skill's instruction,
as it would against `bash` anyway.

L2's check that the installed plugin is the copy you read is Claude Code's:
`claude plugin list` does not name pi's install of the package, so pi skips
it, and a pi lead whose package is updated mid-run launches on its old lines
(`TODO.md`).
