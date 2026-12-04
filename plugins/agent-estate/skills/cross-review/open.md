# Role 1 — open (the implementing session)

Part of `cross-review`; `SKILL.md` beside this file has the record, stakes,
dispositions and rounds.

**Commit first.** The reviewer reads `git diff`, so anything uncommitted is
invisible to it, and a review of a tree that has since moved is worse than none.

```bash
ROOT=$(git rev-parse --show-toplevel) || exit 1   # not a repo: there is nothing to gate
# The records' home: the main checkout's, also when ROOT is a linked worktree.
REVIEWS=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")/.scratch/reviews
BASE=$(git merge-base HEAD origin/HEAD)  # the default branch; name the PR's base if it is another
mkdir -p "$REVIEWS"
git diff --name-only "$BASE"
```

A session whose cwd is the parent of several repos is not in a repo at all.
`git rev-parse` fails there, and the record belongs under whichever repo the
branch lives in, not beside them.

Fill in `Repo`, `Branch`, `Base`, `Stakes`, `Opened`, `Files`, `Tickets`,
`Audit: requested` when a security audit is due (see `SKILL.md`, "Security
audit"), and
nothing else. **Facts only — no summary
of what you did or why.** The framing is precisely what the isolation exists to
keep out, because this record is all the reviewer gets.

Then launch the reviewer yourself and wait for it. A headless `claude -p` started
from the Bash tool is a separate invocation with a fresh context, which is all
the isolation needs; the user does not have to run it.

```bash
LOG=<your scratchpad>/review-NN.jsonl
cd "$ROOT" && claude -p "/cross-review $REVIEWS/NN-<slug>.md" \
  --output-format stream-json --verbose \
  --allowedTools Read Grep Glob Bash Skill Agent Task "Edit(/$REVIEWS/**)" \
  > "$LOG" 2> "$LOG.err"
```

Run it with `run_in_background: true`, so the harness wakes you when it exits,
and with the sandbox disabled: the nested CLI needs the API and its own
`~/.claude` state. A review takes several minutes, longer at `high` stakes.

When an audit is due (see `SKILL.md`, "Security audit"), launch the auditor
alongside it, in a second background run of the same line with `audit` before the record path and
its own log:

```bash
cd "$ROOT" && claude -p "/cross-review audit $REVIEWS/NN-<slug>.md" \
  --output-format stream-json --verbose \
  --allowedTools Read Grep Glob Bash Skill Agent Task "Edit(/$REVIEWS/**)" \
  > "$LOG.audit" 2> "$LOG.audit.err"
```

The two write different lines and sections of one record, so they can run at
once; an edit refused because the other changed the file is retried after a
re-read. Check the auditor's log and its `Audit:` sha as below, the same way as
the reviewer's `Head:`.

Details in that line, each of which fails loudly if you get it wrong:

- **`cd "$ROOT"` and an absolute record path.** The reviewer's `git diff`
  resolves against the directory it starts in, which for a worktree is the
  worktree, not the checkout that holds the record.
- **`Edit(/$REVIEWS/...)`, an absolute rule.** `$REVIEWS` already starts with `/`, so
  the rule reads `//home/...`, which is the permission syntax for an absolute
  path. A relative `Edit(.scratch/reviews/**)` resolves against the reviewer's
  *current* directory, so once its Bash `cd`s into a subdirectory, the write to
  its own record is denied.
- **`--allowedTools` goes last.** It is variadic, so a prompt placed after it is
  swallowed as another tool name and the session aborts with *"Input must be
  provided either through stdin or as a prompt argument"*.
- **`Edit(...)`, never `Write(...)`.** `Edit` rules cover every file-editing
  tool; a `Write(...)` rule matches nothing, and the CLI warns that it is not
  matched by file permission checks.
- **`Agent` and `Task` both.** The subagent tool is `Agent` in current CLIs and
  `Task` in older ones; without it the reviewer cannot fan out to its review
  agents.

While it runs, check on it from the log rather than guessing:

```bash
jq -r 'select(.type=="assistant") | .message.content[]
  | if .type=="tool_use" then "TOOL \(.name) \(.input|tostring|.[0:120])"
    elif .type=="text" then "TEXT \(.text[0:160])" else empty end' "$LOG" | tail
jq -r 'select(.type=="user") | .message.content[]?
  | select(.type=="tool_result" and .is_error==true) | .content|tostring|.[0:200]' "$LOG"
```

A tool denied by the allowlist shows up in the second query; stop the run and fix
the launch line rather than letting it review with a pass missing.

**The verdict lives in the record, not the log.** When the run exits, first ask
the log whether it ran at all, then read the record:

```bash
jq -r 'select(.type=="result") | "\(.is_error) \(.api_error // "-") \(.result[0:160])"' "$LOG"
grep -m1 '^Head:' "$REVIEWS/NN-<slug>.md"
```

The run failed when `is_error` is `true`, or when `Head:` is not the sha you
asked it to review. `subtype` reads `success` even then. A usage limit gives
`usage_limit_reached` and the reset time in the result text, after a few
seconds and two turns. The record keeps the previous round's `Verdict`, so a
round-2 failure still reads `findings`. Read `$LOG.err` too, say why to the
user, and relaunch the same round after the reset.

With `-p` the allowlist is a hard restriction (an unlisted tool is denied
outright, no prompt), which is what makes the reviewer's read-only rule (`review.md`) structural:
the reviewer can write its record and nothing else. It is a guard rail, not a
sandbox, since `Bash` can still write a file. Swap the bare `Bash` for
`"Bash(git *)"` when the diff is privileged enough to want that shut.

### Should the reviewer run a different model?

Model diversity decorrelates blind spots, which is the point of the exercise. It
also costs: a weaker reviewer against a stronger implementer produces noise that
the implementer then has to adjudicate. Default to the same model in a genuinely
fresh context, and switch models when the diff is small and the blast radius is
a production database — `--model sonnet` on the launch line above. Either way
`Reviewer:` records which it was.

When the user asks to run the reviewer themselves, print the same line without
`-p`, the output flags and the redirects, and stop. Interactively the allowlist
is an auto-approval list instead, so an edit outside the record stops and asks
the user, which is the same guard with a human in it.
