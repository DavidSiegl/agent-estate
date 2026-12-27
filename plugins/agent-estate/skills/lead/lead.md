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

**Tickets already written** (handed over by `open-tickets` or `spec-generic`,
or named by the user) skip the interview and the split. Give each the
template's lines it lacks: `Dispatch: none`, `Accepted: not yet`, a `Batch:`,
`Security audit:`, and an `## Acceptance` drawn from what the ticket says it
must do and how it is verified. Then show them to the user as above;
from `drain-tickets`, show them and go on without waiting: asking for the
drain was the agreement. A ticket a drain adds later gets the same lines,
and joins the agreed tickets without being shown.

**The user's agreement to the tickets is the one approval the lead asks for.**
From then on it dispatches without asking, and comes back to the user only for:
a `needs-info` only the user can answer, an
acceptance that keeps failing, a `blocked` verdict, a usage limit, and a merge
the repo does not make on its own.

## The default branch

`$TRUNK` in these steps is the ref batches start from and ship to: origin's
default branch as just fetched, or, in a repo with no remote at all, the local
`main` or `master`, whichever exists. Set it anew wherever a step uses it, since
a shell's variables do not outlive its call:

```bash
MAIN=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)") || exit 1
if [ -n "$(git -C "$MAIN" remote)" ]; then
  git -C "$MAIN" fetch -q origin || exit 1
  TRUNK=origin/HEAD
else
  TRUNK=$(git -C "$MAIN" for-each-ref --format='%(refname)' refs/heads/main refs/heads/master)
  case $TRUNK in
    refs/heads/main | refs/heads/master) ;;
    *) echo "no remote, and not exactly one of main and master: ask the user" >&2; exit 1 ;;
  esac
fi
```

A failed fetch never falls back to the local branch, whose commits may not be
pushed. Without a remote there are no pull requests either: "Shipping a batch"
says how a batch reaches `$TRUNK` there.

## L2 — dispatch the frontier

The frontier is every ticket the user agreed to in L1 that is
`ready-for-agent`, has `Dispatch: none`, whose `Blocked by:` tickets in its
own batch are all `Accepted: yes` and on the batch branch (L6), and whose batch waits on no batch still unmerged
(`gh pr list --head <batch> --state merged` shows a merged one after its
branch is gone; without a remote, "Shipping a batch" says when one
is). Tickets whose tests share a resource (a port, a database, a host) do not
run together: dispatch the second when the first is accepted.

Keep at most **three runs** going at once unless the user named another
number, counting implementers, integrators, reviewers and auditors alike:
each builds or runs tests. Before each launch, compare the machine's load (the
first field of `/proc/loadavg`) with `nproc`; above it, launch nothing until
one of your runs exits, or, with none running, until a background wait on the
load ends. Other sessions' runs load the same cores, and a test that times out
under load fails acceptance for no fault of the change.

Before each launch, a resume included, also check that the plugin it will
load is the one whose text you are following. Every `claude -p` loads the
agent-estate installed at that moment, hooks included, while your launch lines
come from the copy you last read; an update in between breaks a launch followed
to the letter (lead-1204: 0.13.0's record-guard refused a reviewer launched on
0.12.8's line, which set no `AGENT_ESTATE_ROLE`). From the directory the run
will start in:

```bash
INSTALLED=$(claude plugin list --json | jq -er '[.[] | select(.id == "agent-estate@agent-estate" and .enabled)]
  | if length == 1 then .[0].installPath else error("\(length) enabled agent-estate installs") end') || exit 1
```

When it fails, launch nothing and give the user its error: which copy the run
would load is unknown. When the directory you last read this skill from (its
base directory, until a re-read) does not start with `$INSTALLED/`, read again
from under `$INSTALLED`: this skill's `SKILL.md`, `lead.md` and
`templates/ticket.md`, and `cross-review`'s `SKILL.md` and `open.md`. Tell the
user the version changed and what that changes in your launches, and launch
with the new lines. A run already going keeps its version until it is resumed.
In pi, `pi.md` says what replaces this check.

For each ticket, from the main checkout, with `MAIN` and `TRUNK` set as in "The
default branch":

```bash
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
    -b "$BATCH" "$BWT" "$TRUNK" || exit 1
fi
git -C "$MAIN" worktree add -q -b "$BR" "$WT" "$BATCH" || exit 1
SID=$(cat /proc/sys/kernel/random/uuid) || exit 1
```

Write `Dispatch: $BR $WT $SID` into the ticket, then launch:

```bash
LOGS=$MAIN/.scratch/<the board's directory>/logs   # The board, below
mkdir -p "$LOGS" || exit 1
LOG=$LOGS/$BR.jsonl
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
the board and is named after the run's branch, which `Dispatch:` names and no
other run shares, so a lead after a `/clear` or a crash finds every run's log
from its ticket.

A batch's branch is made at its first dispatch, checked out in a worktree of
its own, where L6 moves it forward. The lock keeps `trunk-based`'s cleanup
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
  finds (an integrator sets the batch's record's `Branch:` to its own), with
  `Base:` filled in and a new `## Round N` where it is not round 1: launch the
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
- **Either says `findings`**: resume the run whose `Dispatch:` names the
  record's `Branch:` (the integrator, for an integration round) with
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

## L6 — accept, integrate, ship

Run every `A<n>` in the worktree at the reviewed head, before reading anything
of the change: its own `Check:` command or `Observe:` step, as a black box. The
implementer's tests and `## Comments` are its claim of verification, which this
checks; passing them is not evidence that a criterion holds. A check several
criteria share runs once. One that times out while the machine is loaded runs
again alone before it counts as failing; if it then passes, the criterion
holds, and the sighting goes under the ticket's `## Comments`.

- Every criterion holds: `Accepted: yes (<head sha>, <date>)`. When the
  accepted head is a fast-forward of the batch branch (the first ticket of a
  wave, or one dispatched after the last move), fold it: move the branch to
  it, so the batch's head is always a commit a record passed and the review
  gate lets it through:

  ```bash
  SHA=<the accepted head sha>
  git -C "$BWT" merge-base --is-ancestor HEAD "$SHA"
  case $? in
    0) git -C "$BWT" merge -q --ff-only "$SHA" || exit 1 ;;
    1) echo "not a fast-forward: waits for the integration" ;;
    *) exit 1 ;;  # git's own error, on stderr
  esac
  ```

  An accepted head that is not a fast-forward waits, unfolded, for the batch's
  integration (below); it is not resumed and reviewed on its own. So does
  every accepted head while an integration of its batch is dispatched and not
  yet folded: a fold then would leave the integration behind the batch.
- One does not: `Accepted: no — see Comments`, the failing criterion and what
  was observed under `## Comments`, `Status: ready-for-agent`, and resume the
  implementer with the ticket path. A criterion that fails after a passing
  review means one of them was misread, so it re-challenges before fixing.
  Acceptance failures stay off the record. A ticket's second failed acceptance
  goes to the user instead, with both observations: twice is a criterion or a
  spec line the two of you read differently, which another unattended round
  does not settle.

### Integrating a batch

Tickets of one wave all branch from the same batch head, so after the first
fold the rest are not fast-forwards; and the default branch moves on while a
batch is built. One integrator brings all of it in at once, as a single review
round on the **batch's record**, the record whose `Head:` is the batch
branch's head when the integration starts (one always is: the branch only
ever moves to a passed head).
Integrate when any of these holds:

- every ticket whose `Batch:` names the batch is accepted, and one waits
  unfolded;
- a ticket ready to dispatch is blocked by an accepted one still unfolded;
- the batch is about to ship and the default branch moved on: with `TRUNK` set
  anew, `git -C "$BWT" merge-base --is-ancestor "$TRUNK" HEAD` exits 1 (any
  other status but 0 is git's error: stop and report it).

1. **Write the integration ticket**, `batches/<batch>.md` in the board's
   directory, in the shape of `templates/ticket.md`; `batches/` keeps it out
   of the frontier and the tracker's sync. Under `## What`: the batch head it
   starts from, then, as full shas, the accepted head of each unfolded ticket
   in the order to merge, and last what `$TRUNK`, set anew, resolves to (a sha,
   since the ref moves on); the batch's record by path; and what the repo asks
   of each pull request beyond the tickets (a version raise, release notes),
   done once here for the batch. Under `## Acceptance`: A1, the head merges in the listed
   shas and nothing else, each as a merge the readers read as its resolution
   (`cross-review`, Rounds). With `START` the batch head and `SHAS` the listed
   shas, this prints nothing:

   ```bash
   for c in $SHAS; do git merge-base --is-ancestor "$c" HEAD || echo "missing $c"; done
   for m in $(git rev-list --first-parent --merges "$START..HEAD"); do
     git rev-parse -q --verify "$m^3" >/dev/null && echo "octopus $m"
     case " $SHAS " in *" $(git rev-parse "$m^2") "*) ;; *) echo "unlisted $m" ;; esac
   done
   ```

   Then a check for each of those chores; then every `A<n>` of the batch's
   tickets, named by ticket (`03: A1–A4`), since what two tickets break
   together without conflicting shows only at the merged head. Its
   `Security audit:` is `yes` when any merged ticket's audit was due on its
   record (`cross-review`, "Security audit": its `Security audit: yes`, a
   `Stakes:` line mentioning `high`, or an `Audit:` line), so the round that
   resolves its conflicts is audited as its own rounds were.
2. **Dispatch it** as L2 does a ticket, with `BR=<batch>-merge` branched from
   the batch head it names and `/lead integrate <integration ticket path>` in place of
   `/lead implement <ticket path>` (in pi, `/skill:lead integrate`). It exits
   as an implementer does (L3), with a round on the batch's record, whose
   readers read only what the merges decided and the chores (`cross-review`,
   Rounds).
3. **Accept it** as any ticket, then fold it: nothing folds meanwhile (above),
   so its head is a fast-forward of the batch branch. The tickets it merged are
   now on it; heads accepted meanwhile go to the next integration.

A later need on the same batch (the default branch moved again before it
ships, a hook refused its push, accepted heads waiting) is a round of the same
integration: append `## Round N` to the integration ticket listing what the
first step lists, for the batch head now and the batch's record now (another
record if a ticket folded since), and resume the integrator. A batch that
needed no integration gets its ticket then.

### Shipping a batch

Once every ticket whose `Batch:` names the batch is on its branch and the
branch holds `$TRUNK` (integrating first where it does not), ship it. Without
a remote, go to "Without a remote" below; otherwise:

1. **Push and open the pull request**, `git -C "$BWT" push -u origin "$BATCH"`,
   then `gh pr create --head "$BATCH"` the way the repo does, naming each
   ticket in it; a `security-audits/` ticket by its number alone, never its
   title (`security-audit`, Unfixed findings stay out of what you push).
2. **A hook that refuses it** for something missing from the change (the
   README, a version) is an integration round, then accept, fold, push and
   open it again.

The batches that wait on it are dispatched once it merges. In a repo with
auto-merge, watch it with `gh pr checks <n> --watch` in the background, and
once every check has passed, wait for the merge itself, which auto-merge makes
after the checks finish, in another background run:

```bash
timeout 30m sh -c 'while [ "$(gh pr view <n> --json state -q .state)" = OPEN ]; do sleep 30; done'
```

In a repo without auto-merge, tell the user it is ready to merge. Once it has
merged (`gh pr view <n> --json state` says `MERGED`), whether the wait, the
user or a check after a `/clear` finds it so:

1. **Resolve its tickets.** Each ticket the pull request names (step 1), and
   the batch's integration ticket where it has one, gets `Status: resolved`
   and `Merged in PR #<n>, <date>.` under `## Comments`; not every ticket whose
   `Batch:` names the batch, since a refill may have dispatched one onto it
   while the pull request was open. `Accepted: yes` says the work passed
   its criteria; only `resolved` says it reached the default branch, and only
   `resolved` unblocks a ticket whose `Blocked by:` names it, takes it off
   `open-tickets`' list (where `claimed` reads as another session at work on
   it) and, where the tracker syncs, closes its issue.
2. **Unlock the batch worktree**, `git -C "$MAIN" worktree unlock "$BWT"`, so
   the cleanup can remove it and its branch.

**Without a remote**, the batch ships when the local default branch is
fast-forwarded to it, which only the user decides. With `TRUNK` set anew and
`SHA=$(git -C "$BWT" rev-parse HEAD)`:

1. **Run the checks a pull request would meet**, both from `$BWT`, with
   `PLUGIN` the plugin's directory, the one that holds this file as
   `skills/lead/lead.md`:

   ```bash
   "$PLUGIN/hooks/readme-sync.py" "$TRUNK" "$SHA"
   "$PLUGIN/hooks/plugin-version.py" "$TRUNK" "$SHA"
   ```

   Exit 1 is an integration round, as a hook's refusal is above; a README that
   the round found still true, and said so under the integration ticket's
   `## Comments`, passes. Exit 2 is an error: stop and report it.
2. **Tell the user it is ready**, naming its tickets, and ask whether to merge
   it. Write the board's line first: `<batch>: ready to merge at <SHA>`, with
   those tickets. Go on with the other batches meanwhile.
3. **On the user's yes, push it to the repo itself**, which runs the review
   gate and the repo's own pre-push hook, and only fast-forwards:

   ```bash
   git -C "$MAIN" push --receive-pack='git -c receive.denyCurrentBranch=updateInstead receive-pack' \
     . "$SHA:$TRUNK"
   ```

   `updateInstead` brings the files along where the default branch is checked
   out, and refuses when a tracked file there has uncommitted changes or an
   untracked one is in the way. Those are the user's: tell them, and touch
   nothing. A non-fast-forward means the default branch moved on: integrate
   again. A hook's refusal is handled as above.

The batch is merged once `git -C "$MAIN" merge-base --is-ancestor <SHA>
"$TRUNK"` exits 0 for the sha on its board line, whoever merged it. Then do the
two steps for a merged pull request above, for the tickets on that line and the
integration ticket, with `Merged as <SHA>, <date>.` as the comment, and dispatch
the batches that wait on it. A squash or a rebase leaves the sha off the default
branch: when that branch moved on while a batch was ready, by anything but your
own push of another batch, ask the user whether they merged the batch that way
before integrating again, and take their yes as merged.

## The board

`board.md` in the board's directory (end of this section), written by the lead
alone, holds what no ticket can: the tickets the user agreed to in L1, which
bound L2's frontier, the batches in ship order and what each waits on (another
batch, a pull request of another session's that must merge first), the run
limit when it is not L2's three and why, and one dated line for each change no
ticket's lines show: a pull request opened or merged (without a remote, a batch
ready at which sha, or merged), an integration round started, a wait on the
user. Write each line as the change happens, not at the end of a turn: the
board is what a lead after a `/clear` or a handover reads first. Where it and a
ticket disagree, the ticket is right and the board is corrected. A lead whose
tickets come from several features, or that runs a drain (`drain-tickets`),
whose refills may bring in any feature, keeps its board, logs and integration
tickets under a directory of its own, `.scratch/lead-<date>/`; one with a
single feature keeps them in `.scratch/<feature-slug>/`. That is the board's
directory, wherever these steps name it.

## Keeping the user informed

Each background run wakes the lead when it exits: handle that run, then
dispatch whatever the frontier now allows. Report one line per ticket that
changed, in its own words: `03 retry on 429: implementing`, `in review, round
2`, `accepted onto <batch>`, `waiting on you: <question>`, and one per batch
once its pull request opens: `<batch>: PR #61`, or, without a remote,
`<batch>: ready to merge`.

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

After a `/clear`, the state is on disk: read the board (one whose first
line is `Drain:` is a drain's: load `drain-tickets` too, and go on at its
step 4 once the runs below are accounted for), then check it against each
ticket's and integration ticket's `Status:`, `Batch:`, `Dispatch:` and
`Accepted:`, whether its accepted sha is on its batch branch or that batch
merged (a merged batch whose tickets are not yet `resolved` gets
"Shipping a batch"'s steps for a merged one now), the records they name, and
the logs under the board's `logs/` and `.scratch/reviews/logs/`. Check `ps` for
implementer, integrator, reviewer and auditor runs still going before
relaunching any.
