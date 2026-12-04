---
name: lead
description: Run a feature from one lead session that talks with the user, owns the spec and acceptance, and builds nothing itself — it dispatches a headless implementer per ticket into its own worktree, in parallel, then cross-review's reviewer and, on high stakes or opt-in, its security auditor; it rules on scope, accepts each ticket by running its criteria, and ships the accepted tickets as one pull request per batch, so CI builds once per batch. Use when the user wants a feature or a set of tickets built end to end, asks for a lead, master or orchestrating session, asks to dispatch or parallelise tickets or to spawn implementer, reviewer or auditor sessions, or when a ticket carries `Batch:`, `Dispatch:`, `Accepted:`, `## Acceptance` or `## Challenge`. Builds on `cross-review`, which runs the review.
---

# Lead session

The session the user talks to is the **lead**. It holds the request, the spec
and every decision, and it writes no code. Each ticket is built by a headless
implementer session in a worktree of its own, reviewed by `cross-review`'s
reviewer (and auditor), and accepted by the lead running the ticket's criteria.
Accepted tickets fold onto their batch branch, and each batch goes out as one
pull request, so CI builds once per batch rather than once per ticket
(`trunk-based`, "The branch lifecycle").

Separate sessions close three gaps a single one leaves:

1. **Nobody validates the spec.** The session that wrote it reads it into code,
   so a wrong requirement is implemented faithfully. The implementer challenges
   it first.
2. **Code is checked by reading, never by running against what was asked.** The
   reviewer reads the diff; the lead runs the acceptance criteria as a black box.
3. **The implementer rules on its own review.** "The ticket did not ask for that"
   is decided by the party that benefits. Here the lead rules.

And one a long conversation adds: a session that implements fills its context
with code and logs, and stops being a good place to hold the user's intent. The
lead reads *states*, not work, so it lasts the whole feature.

| Role | Runs as | Produces | Validates | May write |
|---|---|---|---|---|
| **Lead** (L) | the user's session, in the main checkout | spec, tickets, `## Acceptance`, `Batch:`, `Dispatch:`, rulings, `Accepted:`, a batch's pull request | the spec, with the user; behaviour, by running the criteria | `.scratch/<slug>/`, `Ruling (L):` lines on a review record, and batch branches: making, fast-forwarding and pushing them — never code |
| **Implementer** (I) | `claude -p`, one per ticket, in its worktree | code, tests, the record's facts | the spec, by challenging it before building | its worktree; the ticket's `Status`, `## Challenge`, `## Comments`; the record's lines `cross-review` Role 1 (`open.md`) fills in |
| **Reviewer** (R) | `claude -p`, `cross-review` Role 2 (`review.md`) | findings, `Head:`, `Verdict:` | the diff, against the ticket | `.scratch/reviews/**` |
| **Auditor** (A) | `claude -p`, `cross-review`'s "Security audit" | `S` findings, `Audit:` | the diff, for what it lets an attacker do | `.scratch/reviews/**` |

## When it earns its cost

A ticket here costs at least three sessions. Use the lead for a feature of
several tickets, for `ready-for-agent` work nobody will read the
interpretation of, and when the user asks for it. A one-file fix with an
obvious test is cheaper done in place with `cross-review` alone.
`ready-for-human` tickets are never dispatched: the lead hands them to the user,
with `Batch: none`.

## The separation rules

- **Separate `claude` invocations**, never subagents. The only `--resume` is a
  role resuming *itself*: the implementer, for its adjudication and rounds.
- **Every hand-off is a file path.** Facts on disk, never a summary in a prompt.
  Load `scratch-issue-tracker` for the layout.
- **Write scope is on the launch line**: the allowlists below.
- **Nothing is closed by argument.** A finding closes on a counter-fact at
  `file:line`, a scope dispute on a spec line, a challenge on an amended ticket.
- **The lead reads states, not work.** From a finished run it reads the log's
  result line, and from the files only these: `Status:`, `## Challenge`,
  `Head:`, `Verdict:`, `Audit:`, each finding's title, severity and
  `Disposition:`, and `## Comments` entries addressed to it. Never the diff, the
  code, or a log's body. A lead that reads the implementer's work absorbs its
  argument, and its context fills with what the user never asked about.

## The ticket carries the state

`templates/ticket.md` in this skill directory is the shape; copy it. Beyond the
tracker's `Status:` and `Blocked by:` it adds:

| Line / section | Written by | Meaning |
|---|---|---|
| `Security audit:` | L | `yes` when the user asked for an audit of this ticket, or it touches authentication, secrets or what is exposed whatever its stakes; else `no`. `cross-review` audits `high` stakes regardless. |
| `Batch:` | L | The branch the ticket ships on, one pull request per batch; `none` for a `ready-for-human` ticket, which the user builds, so its batch can ship without it. `<feature-slug>` by default: the whole feature in one pull request. Split it into batches that can each be reviewed and merged the same day (`trunk-based`, step 2), and where part must reach the default branch before the rest can be built. A ticket blocked by one in another batch makes its whole batch wait for that batch's merge. |
| `Dispatch:` | L | `<branch> <worktree path> <implementer session id>`, written before launch; `none` until then. After a `/clear` it is how the lead finds the run again. |
| `Accepted:` | **L only** | `not yet` / `yes (<sha>, <date>)` / `no — see Comments`. Deliberately not `Status:`, which the frontier scan reads. |
| `## Acceptance` | L, before dispatch | Numbered criteria `A1..An`, each observable without reading the code |
| `## Challenge` | I, before claiming | What the spec could not tell it; `none — checked A1–An against file:line` is a valid entry, an absent section is not |
| `## Comments` | anyone | Conversation, rulings, rounds |

**An acceptance criterion is something the lead can run.** "Given X, when Y,
then Z", followed by how to check it: a command, or a named manual observation.
One only a code reader could confirm belongs in `## Verification`; one nobody
can check outside production is a `needs-info` before it is a criterion.

The criteria do three jobs: I writes a test for each, R names the test that
covers each, and L runs them at the end. They are frozen once I is launched;
changing one is a round (below).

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
LOG=<your scratchpad>/impl-NN.jsonl
cd "$WT" && claude -p "/lead implement $TICKET" --session-id "$SID" \
  --output-format stream-json --verbose \
  --disallowedTools "Edit(/$MAIN/.scratch/**/spec.md)" \
  --allowedTools Read Grep Glob Bash Edit Write Skill Agent Task \
  > "$LOG" 2> "$LOG.err"
```

Each with `run_in_background: true` and the sandbox disabled, for the reasons
`cross-review` gives for the reviewer's launch, whose launch-line notes also
explain the absolute `Edit(/…)` rule, `Agent` and `Task` both, and
`--allowedTools` going last. The ticket lives in the main checkout because
`.scratch/` is gitignored and a new worktree has none.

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

## I1 — challenge, implement, open the record (the implementer)

Given `implement <ticket path>`, you are the implementer, in a worktree the lead
made for you on a branch of its own: work and commit there, and make no other
branch. The spec is the thing under test first.

1. **Challenge before claiming.** Read the spec, the ticket, and every
   `file:line` the spec cites for it. Write `## Challenge` with anything of these three kinds:
   a requirement you cannot ground in the code; an acceptance criterion you
   cannot see how to make observable or test; two readings of a sentence that
   lead to different code. If any is real, set `Status: needs-info`, address it
   to the lead under `## Comments`, and **stop**: do not implement past it by
   picking the likelier reading. If none, write the explicit `none` with what you
   checked.
2. **Implement** via `ticket-generic`: claim, build, verify. Every `A<n>` gets a
   test where the lane has a test layer, and `## Comments` names which test
   covers which criterion, or says which has none and why.
3. **Commit and open the review record**: `cross-review` Role 1 (`open.md`),
   facts only,
   with `Base:` the merge base with the ticket's `Batch:` branch
   (`git merge-base HEAD <batch>`) rather than the default branch, since the
   tickets folded onto it before this one passed their own records, and with
   `Audit: requested` when that skill's "Security audit" says one is due
   (the ticket's `Security audit: yes` is one such case). Then **stop**. The
   lead launches the reviewer and the auditor; you do not, and you do not push.

Never touch `spec.md`, `Dispatch:`, `Accepted:`, `Head:`, `Verdict:`, or
`Audit:` past `requested`. If the spec is wrong, that is a challenge, not an
edit.

## L3 — when an implementer exits

First ask the log whether the run worked, as `cross-review` says for the
reviewer's: `is_error`, a usage limit, `$LOG.err`. Then read the ticket's
`Status:`.

- **`needs-info`.** If the spec answers it, amend the ticket (a round, below) and
  resume the implementer. If only the user can, ask them; the other tickets keep
  running meanwhile.
- **A record is open**, the one `grep -l "^Branch: $BR\$" "$MAIN"/.scratch/reviews/*.md`
  finds, with `Base:` filled in: launch the
  reviewer, and the auditor when an audit is due (`cross-review`'s "Security
  audit" says when), with
  `cross-review`'s Role 1 lines (`open.md`), `ROOT` being the worktree and
  `REVIEWS` the main checkout's.
- **Neither** (the run stopped half way): resume it once with "continue the
  ticket"; a second such stop goes to the user with the log's last error.

Resuming is always from the worktree, the directory the session was started in,
with the same flags:

```bash
cd "$WT" && claude -p --resume "$SID" "<prompt>" \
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

Rounds run until the record passes, as `cross-review` says; none goes to the user.

## I2 — adjudicate (the implementer, resumed)

`cross-review` Role 3 (`fixed`, `deferred`, `rejected` with a counter-fact) for
every open finding, the auditor's included, plus one disposition:

| Disposition | What it requires |
|---|---|
| `escalated` | The finding turns on **whether the ticket required it**, not on what the code does. One line each for the reviewer's position and yours, then leave it to the lead. |

If your rejection would begin "the ticket didn't ask for", you do not get to
decide it: you are the party that benefits from that answer.

Commit the fixes, append `## Round N` to the record as `cross-review` says, and
stop. The lead rules on anything `escalated` and launches the next round.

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
  Acceptance failures stay off the record.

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
   ticket in it.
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

After a `/clear`, the state is on disk: each ticket's `Status:`, `Batch:`,
`Dispatch:` and `Accepted:`, whether its accepted sha is on its batch branch
or that batch's pull request merged, and the records they name. Rebuild the board from those, and check `ps` for
implementer, reviewer and auditor runs still going before relaunching any.

## In pi

pi has no background tasks, so dispatch the frontier as jobs of one bash call
and wait for all of them, with a timeout long enough for the slowest:

```bash
pi -p --mode json --session-id "$SID" --tools read,grep,find,ls,bash,edit,write \
  "/skill:lead implement $TICKET" > "$LOG" 2> "$LOG.err" &
# … one per ticket, each from its own worktree
wait
```

Resume with the same `--session-id`. Check each log as `cross-review`'s `pi.md`
says, since `pi -p` exits 0 even when the run failed. pi has no per-path deny,
so the implementer leaving `spec.md` alone rests on this skill's instruction
(`TODO.md` tracks it).

## Rounds

- **Code changed**: a `cross-review` round; R and A update their lines.
- **Spec or a criterion changed**: L appends `## Round N` to the ticket saying
  what changed and which ruling or challenge caused it; I re-challenges that
  ticket before continuing. Criteria never change silently.
- **Acceptance failed**: as in L6.

## Before finishing a ticket

- `## Challenge` exists, with an explicit `none` or a resolved `needs-info`.
- The record carries `Verdict: pass` for the head sha, written by R, and
  `Audit: pass` for the same sha where an audit is due, written by A.
- Every `escalated` finding has a `Ruling (L):` that cites a line.
- `Accepted: yes` names the same head sha, written by L from running the
  criteria, not from the diff or the implementer's report, and that sha is
  folded onto the ticket's batch branch.
- No role wrote a line that belongs to another. If one did, the line is void and
  its owner rewrites it.
