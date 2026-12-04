# Role 1 in pi

Part of `cross-review`: `open.md` with pi in place of Claude Code.

`open.md`'s launch, as a `pi -p` run from bash in the foreground (pi has no
background tasks; give the bash call a timeout of 20 minutes):

```bash
mkdir -p "$REVIEWS/logs"
LOG=$REVIEWS/logs/NN-<slug>-rN.jsonl   # N: the round
cd "$ROOT" && AGENT_ESTATE_ROLE=reviewer pi -p --mode json --no-session --tools read,grep,find,ls,bash,edit \
  "/skill:cross-review $REVIEWS/NN-<slug>.md" > "$LOG" 2> "$LOG.err"
jq -nr '[inputs | select(.type=="agent_end")] | last | .messages[-1] | "\(.stopReason) \(.errorMessage // "-")"' "$LOG"
```

`pi -p` exits 0 even when the model call failed; the run failed when that line
(the last attempt's: pi retries some failures itself) starts with `error` (a 429 is a rate limit: wait and relaunch), or when `Head:`
in the record is not the sha you asked for. `--tools` is the allowlist, but pi
has no per-path rule like `Edit(/$REVIEWS/**)`: the reviewer's read-only rule
rests on this skill's instruction alone. `--model <provider/id>` picks the
reviewer's model. The auditor is the same run with `AGENT_ESTATE_ROLE=auditor`,
`audit` before the record path, and its own log. `AGENT_ESTATE_ROLE` works as
in `open.md`: the package's extension runs the `record-guard` hook in pi too.
