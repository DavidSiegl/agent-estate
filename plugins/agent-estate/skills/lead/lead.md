# The lead's steps

Part of `lead`; `SKILL.md` beside this file has the separation rules, the
ticket's lines, rounds and the checks before finishing.

## L1 — specify, with the user

Load `spec-generic` for the interview and the split, and write every ticket in
the shape of `templates/ticket.md`, whatever shape `spec-generic` gives: its
`Dispatch: none` and `Accepted: not yet` lines are what L2's frontier selects
on, and its `Batch:`, `## Acceptance` and `Security audit:` are yours to fill.
In place of `spec-generic`'s approval of the breakdown, show the user the
tickets in dispatch order, each with its criteria, and settle breakdown and
criteria together.

**The user's agreement to the tickets is the one approval the lead asks for.**
From then on it dispatches without asking, and comes back to the user only for:
a `needs-info` only the user can answer, an
acceptance that keeps failing, a `blocked` verdict, a usage limit, and a merge
the repo does not make on its own.

## L2 — dispatch the frontier

The frontier is every ticket that is `ready-for-agent`, has `Dispatch: none`,
whose `Blocked by:` tickets in its own batch are all `Accepted: yes` and
folded (L6), and whose batch waits on no batch still unmerged
(`gh pr list --head <batch> --state merged` shows a merged one after its
branch is gone). Run up to **three implementers at once** unless the user
named another number. Tickets whose tests share a resource (a port, a database,
a host) do not run together: dispatch the second when the first is accepted.

For each ticket, from the main checkout:

```bash
MAIN=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)") || exit 1
git -C "$MAIN" fetch -q origin || exit 1
BR=<feature-slug>-NN
WT=$(dirname "$MAIN")/$(basename "$MAIN")-$BR
TICKET=$MAIN/.scratch/<feature-slug>/issues/NN-<slug>.md
BATCH=<the ticket's Batch:>
BWT=$(dirname "$MAIN")/$(basename "$MAIN")-$BATCH
if [ -e "$BWT" ]; then
  git -C "$MAIN" worktree list --porcelain | awk -v p="worktree $BWT" \
    -v r="locked lead batch $BATCH" '$0==p {w=1; next} /^worktree / {w=0}
    w && $0==r {ok=1} END {exit !ok}' ||
    { echo "$BWT is not this batch's worktree: rename the batch" >&2; exit 1; }
else
  git -C "$MAIN" worktree add -q --lock --reason "lead batch $BATCH" \
    -b "$BATCH" "$BWT" origin/HEAD || exit 1
fi
git -C "$MAIN" worktree add -q -b "$BR" "$WT" "$BATCH" || exit 1
SID=$(cat /proc/sys/kernel/random/uuid) || exit 1
```

Write `Dispatch: $BR $WT $SID` into the ticket, then launch:

```bash
mkdir -p "$MAIN/.scratch/<feature-slug>/logs" || exit 1
LOG=$MAIN/.scratch/<feature-slug>/logs/NN.jsonl
cd "$WT" && AGENT_ESTATE_ROLE=implementer timeout -k 2m 120m \
  claude -p "/lead implement $TICKET" --session-id "$SID" \
  --output-format stream-json --verbose \
  --disallowedTools "Edit(/$MAIN/.scratch/**/spec.md)" \
  --allowedTools Read Grep Glob Bash Edit Write Skill Agent Task \
  > "$LOG" 2> "$LOG.err"
```

Each with `run_in_background: true` and the sandbox disabled, for the reasons
`cross-review`'s `open.md` gives for the reviewer's launch, whose launch-line
notes also explain the absolute `Edit(/…)` rule, `Agent` and `Task` both, and
`--allowedTools` going last. The ticket lives in the main checkout because
`.scratch/` is gitignored and a new worktree has none. `AGENT_ESTATE_ROLE` and
`timeout` are there for the reasons `open.md` gives for the reviewer's; an
implementer's limit is longer because it builds and tests. The log sits beside
the ticket, so a lead after a `/clear` or a crash finds every run's log from
the ticket's number alone.

A batch's branch is made at its first dispatch, checked out in a worktree of
its own where L6 folds tickets onto it. The lock keeps `trunk-based`'s cleanup
from removing that worktree, and with it the branch, while the branch still has
nothing of its own, and its reason, `lead batch <name>`, is how a later
dispatch tells the batch's worktree from anyone else's at that path. A path
that holds something else, or a `-b` refused because the branch exists, means
the name is taken: give the batch another name rather than reuse it.

The bare `Bash` is the cost of unattended work, and `ready-for-agent` is the
judgement that it is affordable. If it is not, the ticket was mislabelled: hand
it to the user rather than narrowing the allowlist until the implementer cannot
run its tests. Hooks run in the spawned sessions too, so the review gate
applies to every push.

## L3 — when an implementer exits

First ask the log whether the run worked, as `cross-review`'s `open.md` says
for the reviewer's: exit status 124 or 137 (the timeout), `is_error`, a usage limit,
`$LOG.err`. Then read the ticket's `Status:`.

- **`needs-info`.** If the spec answers it, amend the ticket (a round,
  `SKILL.md`'s Rounds) and resume the implementer. If only the user can, ask
  them; the other tickets keep running meanwhile.
- **A record is open**, the one `grep -l "^Branch: $BR\$" "$MAIN"/.scratch/reviews/*.md`
  finds, with `Base:` filled in: launch the
  reviewer, and the auditor when an audit is due (`cross-review`'s "Security
  audit" says when), with
  `cross-review`'s Role 1 lines (`open.md`), `ROOT` being the worktree and
  `REVIEWS` the main checkout's.
- **Neither** (the run stopped half way, or timed out): resume it once with
  "continue the ticket"; its commits and its worktree are where it left them.
  A second such stop goes to the user with the log's last error.

Resuming is always from the worktree, the directory the session was started in,
with the same flags:

```bash
cd "$WT" && AGENT_ESTATE_ROLE=implementer timeout -k 2m 120m \
  claude -p --resume "$SID" "<prompt>" \
  --output-format stream-json --verbose \
  --disallowedTools "Edit(/$MAIN/.scratch/**/spec.md)" \
  --allowedTools Read Grep Glob Bash Edit Write Skill Agent Task \
  >> "$LOG" 2>> "$LOG.err"
```

## L4 — when a review round exits

Wait for both runs when the round has an auditor. Check each log, then read
`Head:`, `Verdict:` and, where present, `Audit:`, and take the first of these
that holds:

- **A run failed**, or its sha is not the head you launched it on (`Head:` for
  the reviewer, `Audit:`'s sha for the auditor): relaunch that run alone.
- **Either says `blocked`**: to the user, with the reason the record gives.
- **Either says `findings`**: resume the implementer with
  `/lead adjudicate <record>`; it adjudicates the reviewer's and the auditor's
  findings together.
- **`Verdict: pass`, and `Audit: pass` for the same sha where an audit is due**:
  go to L6.

Rounds run as `cross-review`'s Rounds says: on their own up to the third,
then to the user with the findings still open. The other tickets keep running
meanwhile.

## L5 — rule on scope

Given an `escalated` finding, rule by pointing at a line, never by reading the
code:

- **Required**: cite the spec or ticket line that requires it. The finding is
  real; resume the implementer to fix it.
- **Not required**: cite the absence, then decide: amend the ticket (a round,
  with the criterion added) or decline it, with the reason, in the ruling; it
  goes in `TODO.md` only if it stays open for later work (`todo-ledger`).

Write the ruling on the record finding as `Ruling (L): …` and under the
ticket's `## Comments`. A ruling that cannot point at a line means the spec is
ambiguous, and the fix is to the spec.

## L6 — accept

Run every `A<n>` in the worktree at the reviewed head, before reading anything
of the change: its own `Check:` command or `Observe:` step, as a black box. The
implementer's tests and `## Comments` are its claim of verification, which this
checks; passing them is not evidence that a criterion holds.

- Every criterion holds: `Accepted: yes (<head sha>, <date>)`, then fold the
  ticket onto its batch branch by moving that branch to the accepted head, as a
  fast-forward only, so the batch's head is always a commit a record passed and
  the review gate lets it through:

  ```bash
  SHA=<the accepted head sha>
  git -C "$BWT" merge-base --is-ancestor HEAD "$SHA"
  case $? in
    0) git -C "$BWT" merge -q --ff-only "$SHA" || exit 1 ;;
    1) echo "not a fast-forward" ;;
    *) exit 1 ;;  # git's own error, on stderr
  esac
  ```

  Not a fast-forward means another ticket was folded in since this one
  started. Resume the implementer to merge `$BATCH` into its branch and
  commit; that is a review round, which `cross-review`'s Rounds limits to what
  the merge resolved. Then accept again at the new head, and fold.
- One does not: `Accepted: no — see Comments`, the failing criterion and what
  was observed under `## Comments`, `Status: ready-for-agent`, and resume the
  implementer with the ticket path. A criterion that fails after a passing
  review means one of them was misread, so it re-challenges before fixing.
  Acceptance failures stay off the record. A ticket's second failed acceptance
  goes to the user instead, with both observations: twice is a criterion or a
  spec line the two of you read differently, which another unattended round
  does not settle.

Once every ticket whose `Batch:` names that batch is folded, ship it:

1. **Catch up.** After `git -C "$MAIN" fetch -q origin`, run
   `git -C "$BWT" merge-base --is-ancestor origin/HEAD HEAD`. Status 1 means
   the default branch moved on since the batch began: resume the implementer
   of the last ticket folded, whose branch is the batch's head, to merge
   `origin/HEAD` into it (a merge, not `trunk-based`'s rebase, though the
   branch is unpushed: a rebase would void the shas the records passed), a
   review round as above, then accept and fold again. Any other status but 0
   is git's error: stop and report it.
2. **Push and open the pull request**, `git -C "$BWT" push -u origin "$BATCH"`,
   then `gh pr create --head "$BATCH"` the way the repo does, naming each
   ticket in it; a `security-audits/` ticket by its number alone, never its
   title (`security-audit`, Unfixed findings stay out of what you push).
3. **A hook that refuses it** for something missing from the change (the
   README, a version) is for that same implementer to fix: a review round,
   then accept, fold, push and open it again.

The batches that wait on it are dispatched once it merges. In a repo with
auto-merge, watch it with `gh pr checks <n> --watch` in the background; in one
without, tell the user it is ready to merge. Once it has merged, unlock the
batch worktree, `git -C "$MAIN" worktree unlock "$BWT"`, so the cleanup can
remove it and its branch.

## Keeping the user informed

Each background run wakes the lead when it exits: handle that run, then
dispatch whatever the frontier now allows. Report one line per ticket that
changed, in its own words: `03 retry on 429: implementing`, `in review, round
2`, `accepted onto <batch>`, `waiting on you: <question>`, and one per batch
once its pull request opens: `<batch>: PR #61`.

A usage limit stops dispatch: launch nothing until the reset time the log
gives, and tell the user that time. Runs already going finish on their own.
Wait for the reset in a background run that ends then (`open.md`, the usage
limit), since no run's exit will wake you.

Every run you start has a timeout, so each one wakes you in the end. Keep it
so: whenever nothing is running, either the frontier is empty and every
ticket accepted, a question is with the user, or a background wait is
running. Never end a turn waiting on nothing.

On the user's stop, launch nothing more and stop every run still going (the
background task; for one started before a `/clear`, `pkill -f "$SID"` for an
implementer and `pkill -f "[c]ross-review .*<record path>"` for a reviewer or auditor, whose
launch line (`/cross-review`, or pi's `/skill:cross-review`) names its
record's absolute path and no session id; the bracket
keeps the pattern from matching the shell that runs pkill). Each
keeps its commits and its worktree; when the user lets you go on, resume each
from L3's "Neither".

After a `/clear`, the state is on disk: each ticket's `Status:`, `Batch:`,
`Dispatch:` and `Accepted:`, whether its accepted sha is on its batch branch
or that batch's pull request merged, the records they name, and the logs
under `.scratch/<feature-slug>/logs/` and `.scratch/reviews/logs/`. Rebuild the board from those, and check `ps` for
implementer, reviewer and auditor runs still going before relaunching any.
