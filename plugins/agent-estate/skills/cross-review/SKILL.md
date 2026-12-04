---
name: cross-review
description: Run a branch past a reviewer that is a different Claude session, and past a security auditor on high stakes or when asked, and record the verdicts where they survive a /clear — opening a review record, running reviewer and auditor from fresh contexts, and adjudicating their findings. Use before pushing a dev branch, when the review gate refuses a push, when asked to review work another session implemented, or when a review record under `.scratch/reviews/` needs a verdict. Distinct from the review passes themselves (`/code-review` and spec conformance); this is who runs them and what closes them.
---

# Cross-session review

The review passes answer *how* a branch is reviewed — `/code-review` and a
spec-conformance pass. This answers *who* reviews it, *where the verdict
lives*, and *what it takes to close a finding*.

## Why a record, and why a second session

Fanning out to subagents buys a context that did not write the code. That
isolation is then spent at the collation step, where the session that wrote the
change decides which criticism of it survives. A record and an adjudication rule
put that decision on disk instead of inside the author's head.

Three consequences shape everything below:

- **The reviewer is a separate `claude` invocation**, not a subagent and never a
  `--continue`. A reviewer that can read how the change was argued for will
  absorb the argument.
- **The verdict outlives the conversation.** A review that exists only in a
  transcript is gone at the next `/clear`, and it was expensive to derive.
- **The implementer never writes the `Head` or `Verdict` lines.** Those are the
  reviewer's. Everything else in the record is the implementer's to maintain.

## The record

```
<main checkout>/.scratch/reviews/NN-<branch-slug>.md
```

**The path is anchored at the main checkout's toplevel, not at your working
directory.** The gate reads `.scratch/reviews/` there and at the toplevel of the
checkout the push runs in, so a `.scratch/reviews/` created one directory down is
a directory the gate will never read. It will also not show up in `git status` to
tell you so: the `.gitignore` entry is `.scratch/`, unanchored, which ignores the
name at every depth. In a linked worktree, `git rev-parse --show-toplevel` is the
worktree's own path, not the main checkout's, which is the parent of
`git rev-parse --path-format=absolute --git-common-dir`. Build the path from that
every time rather than trusting the shell's cwd.

Numbered from `01` per repo, never reused. `templates/record.md` in this skill
directory is the shape; copy it rather than retyping it.

| Line | Written by | Meaning |
|---|---|---|
| `Base:` | implementer | merge-base sha, and the ref it came from |
| `Stakes:` | implementer | `high` / `normal` / `low`, and the fact in the spec or ticket that sets it — see below |
| `Head:` | **reviewer** | the sha actually reviewed |
| `Verdict:` | **reviewer** | `requested` / `findings` / `pass` / `blocked` |
| `Reviewer:` | reviewer | model and date — this is the cross in cross-validation |
| `Passes:` | reviewer | which passes ran, and which did not |
| `Audit:` | implementer writes `requested`; **auditor** the rest | only when a security audit is due (see "Security audit"): `requested` / `findings <sha>` / `pass <sha>` / `blocked <sha>`, the sha the audit read |

`Verdict: pass` means every finding is dispositioned, not that none were raised;
the same holds for `Audit: pass`. Where an audit is due (see "Security
audit"), the gate wants both `Verdict: pass` and `Audit: pass` for the same sha.

## Stakes and severity

How hard a branch is reviewed follows from what a defect that slips through
costs, not from how much code there is. The implementer sets `Stakes:` from a
fact in the spec or ticket; the reviewer may raise it and never lowers it. A
raise is a new line, `Stakes: high (raised: <why>)`, below the implementer's,
never an edit of it.

| Stakes | When | Round 1 | A later round records |
|---|---|---|---|
| `high` | production data, security, a deploy, a check that fails builds or refuses pushes | `/code-review high` | `blocking` and `should-fix` |
| `normal` | any other code that runs | `/code-review high` | `blocking` only |
| `low` | output that only informs (a report-only check, a log line), docs, a tool only the user runs | `/code-review medium` | `blocking` only |

Every finding carries one severity:

- **`blocking`** — run as written, the code gives a wrong result, crashes, fails
  what it should pass or passes what it exists to catch, on an input the spec
  puts in scope; or the diff departs from the spec.
- **`should-fix`** — a real defect with a smaller consequence: an input the spec
  does not clearly cover, a test that cannot fail, a comment or doc that states
  something false.
- **`nit`** — nothing is false or broken: wording, names, wrap, a copied block,
  a style rule from `CLAUDE.md`.

Severity decides which findings a later round may record and when a finding is
checked (see Rounds). It never lets a finding skip a disposition.

`.scratch/` is gitignored — see `scratch-issue-tracker`. So a record never
reaches a colleague, never appears in a pull request, and dies with the working
tree. That is why a finding that is *not* being fixed goes to `TODO.md`, which is
committed, and not only here.

## Role 1 — open (the implementing session)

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
`Audit: requested` when a security audit is due (see "Security audit"), and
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

When an audit is due (see "Security audit"), launch the auditor alongside it, in
a second background run of the same line with `audit` before the record path and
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
outright, no prompt), which is what makes Role 2's read-only rule structural:
the reviewer can write its record and nothing else. It is a guard rail, not a
sandbox, since `Bash` can still write a file. Swap the bare `Bash` for
`"Bash(git *)"` when the diff is privileged enough to want that shut.

When the user asks to run the reviewer themselves, print the same line without
`-p`, the output flags and the redirects, and stop. Interactively the allowlist
is an auto-approval list instead, so an edit outside the record stops and asks
the user, which is the same guard with a human in it.

### In pi

The same launch, as a `pi -p` run from bash in the foreground (pi has no
background tasks; give the bash call a timeout of 20 minutes):

```bash
LOG=<your scratchpad>/review-NN.jsonl
cd "$ROOT" && pi -p --mode json --no-session --tools read,grep,find,ls,bash,edit \
  "/skill:cross-review $REVIEWS/NN-<slug>.md" > "$LOG" 2> "$LOG.err"
jq -nr '[inputs | select(.type=="agent_end")] | last | .messages[-1] | "\(.stopReason) \(.errorMessage // "-")"' "$LOG"
```

`pi -p` exits 0 even when the model call failed; the run failed when that line
(the last attempt's: pi retries some failures itself) starts with `error` (a 429 is a rate limit: wait and relaunch), or when `Head:`
in the record is not the sha you asked for. `--tools` is the allowlist, but pi
has no per-path rule like `Edit(/$REVIEWS/**)`: the reviewer's read-only rule
rests on this skill's instruction alone. `--model <provider/id>` picks the
reviewer's model. The auditor is the same run with `audit` before the record
path and its own log.

## Role 2 — review (a separate session)

Given a record path alone, you are the reviewer; given `audit` and a record
path, you are the auditor, and "Security audit" below is your role instead.

As the reviewer, you did not write this code and you must not go looking for
the reasoning behind it: read the record, the ticket it names, and the diff.
Nothing else. The `Audit:` line and the `## Security audit` section are the
auditor's.

1. Verify the record's `Base` still resolves and that `HEAD` is what you are
   about to review. Note both in the record.
2. Run the passes the diff earns, at the depth `Stakes:` gives (the table
   above; in a later round, see Rounds). Run `/code-review <level> <Base>..<HEAD sha>`,
   plus the spec conformance pass below when the record names a ticket. pi
   has neither: there, load the `code-review` skill (mattpocock-skills) with
   `<Base>` as its fixed point; its Spec axis is the conformance pass. Give it
   the range, both ends as shas: a lone sha is taken as the commit to review, so
   on a stacked branch it reviews the branch below instead. Note in `Passes:`
   which ran, with the range, and which the diff did not earn.
3. Confirm every finding against the file before recording it — a pass working
   from a hunk can be confidently wrong about scope.
4. Write the findings into the record, worst first, each with its severity,
   `file:line`, the concrete failure, and `Disposition: open`.
5. Set `Head:` to the reviewed sha, `Reviewer:` to your model and the date, and
   `Verdict:` to `findings`, `pass` or `blocked`.

**Read-only.** Do not fix what you find, do not commit, do not touch `TODO.md`.
A reviewer that starts editing has stopped being independent, and the implementer
loses the chance to disagree.

`blocked` is for a diff you could not review — it needs a host, or an answer from
the user. Say which, on the record. It is a legitimate outcome; a hedged `pass`
is not.

### Spec conformance

Has no agent file: spawn a `general-purpose` agent with this prompt, filling in
the paths and the base.

> Read `.scratch/<slug>/spec.md` and its `issues/`. Read `git diff <BASE>`.
> Report drift in both directions: requirements with no implementation, and
> changed code no requirement asked for. Do not judge whether the code is
> correct — only whether it is what was specified. Read-only.

When a ticket has an `## Acceptance` section (the `lead` skill's), add to that
prompt: for each `A<n>`, name the test in the diff that covers it. A criterion
with no covering test is a finding, `A3 has no covering test`, at the severity of
the behaviour it leaves unverified.

### Should the reviewer run a different model?

Model diversity decorrelates blind spots, which is the point of the exercise. It
also costs: a weaker reviewer against a stronger implementer produces noise that
the implementer then has to adjudicate. Default to the same model in a genuinely
fresh context, and switch models when the diff is small and the blast radius is
a production database — `--model sonnet` on the launch line above. Either way
`Reviewer:` records which it was.

## Security audit

A second, separate session that reads the same diff for one thing only: what an
attacker, or a leaked credential, could do with it that they could not before.
The reviewer looks at whether the code does what was asked; the auditor at what
else it lets happen, which a correctness pass rarely asks.

**When it is due.** An audit is due for a record that has an `Audit:` line; that
has no `Stakes:` line; that has a `Stakes:` line other than `Stakes: normal` or
`Stakes: low` with at most one parenthesised reason; or that has any line
starting with the word Stakes that mentions `high` (a raise written below the
original or into it counts). The gate holds such a record to `Audit: pass`, so
a forgotten line refuses the push rather than skipping the audit. Role 1 writes
`Audit: requested` when `Stakes:` is `high`, when a ticket the record names
carries `Security audit: yes`, or when the user asks for one. If the reviewer
raises the stakes to `high`, the next round adds the line. Once on a record, it
stays for every later round.

**As the auditor** (`/cross-review audit <record>`), read the record, its
tickets and `git diff <Base>..<HEAD>` (in a later round whose previous `Audit:`
line names a sha, the range Rounds gives), and nothing about why the change was
made:

1. Check `Base` resolves and note the `HEAD` you audit, as the reviewer does.
2. Walk the diff for each of these that it touches, and say in the
   `## Security audit` section which applied and which did not:
   - untrusted input (a request, a file, an issue body, an environment value)
     reaching a shell, query, path, template, deserializer or eval;
   - an authentication or authorization check added, moved, loosened or removed;
   - secrets: committed, logged, put in an environment a less trusted process
     reads, or given a wider scope than the job needs;
   - permissions and exposure: file modes, privileged or root containers, a port
     or listener opened, a firewall or network rule changed;
   - supply chain: a new dependency, an action or image not pinned to a digest,
     a download run without a checksum;
   - TLS or signature verification turned off, weak crypto, a security check
     that now fails open.
3. Confirm each finding against the file. Record it under `## Security audit`
   as `S1`, `S2`, … in the findings' shape (severity, `file:line`, `Pass:
   security-audit`, `Disposition: open`), where `Failure:` names who the
   attacker is, what they control, and what they gain.
4. Set `Audit:` to `findings`, `pass` or `blocked`, followed by the sha audited.
   The rest of the record — `Head:`, `Verdict:`, `Passes:` and the `Round N`
   findings — is the reviewer's.

The auditor is read-only, exactly as the reviewer is. Severity follows the same
scale: a hole an attacker in the spec's threat model can reach is `blocking`,
one needing access they should not have is `should-fix`, hardening is `nit`.

## Role 3 — adjudicate (back in the implementing session)

Every finding, the auditor's included, ends in exactly one of these, written on the record:

| Disposition | What it requires |
|---|---|
| `fixed` | The fix, committed, and the raising pass re-run against the new head |
| `deferred` | An entry in `Open issues` in `TODO.md`, with the reviewer's wording preserved and what would close it — load `todo-ledger` |
| `rejected` | A **counter-fact at `file:line`** showing the failure cannot occur |

**A finding is never closed by argument.** "The reviewer misread the scope" is
not a disposition; the line of code that proves it is. If you cannot produce the
counter-fact, the finding is real — fix it or defer it.

Where you and the reviewer still disagree after that, say so to the user with
both positions and let them call it. That is the case the record exists for.

## Rounds

Fixing findings moves `HEAD`, and the gate compares against the sha that was
reviewed. So a fix means another round: append `## Round N` to the record, launch
a fresh reviewer on it the same way as Role 1, and let it update `Head` and
`Verdict`. A record whose audit is due gets a fresh auditor in every round
too, which checks its own findings' dispositions, then audits the fix range,
`<sha on the previous Audit: line>..<new HEAD sha>`, in place of the whole
branch (when that line names no sha, no auditor has read the branch yet, and
it reads `<Base>..<new HEAD sha>`), and writes `Audit:` for the new head.

**A later round reviews the fix, not the branch again.** The reviewer checks that
each disposition holds at the new head, then reviews the diff since the last
reviewed head (`<previous Head>..<new HEAD sha>`, the range form of Role 2),
and records a new finding only at a severity the Stakes table allows for later
rounds. Anything below that bar, or in code the fix did not
touch, goes under "Raised and not recorded" with one line each. Which passes to
re-run is the reviewer's call, not the author of the fix's.

**A round that only merges in a reviewed branch reviews the resolution.** When
the new head is a merge of exactly two parents (`<merge sha>^3` does not
resolve), whose first parent is the last sha this reader read (the reviewer's
previous `Head:`, the auditor's sha on the previous `Audit:` line) and whose
second is an ancestor of `origin/<default>` or the `Head:` of a passed record
(`lead`'s batch branch), the reader reads only what the merge itself decided,
`git show --remerge-diff <merge sha>`, instead of the range, which would hold
the other branch's already-reviewed changes. Each reader checks all three
first: when any fails, or the auditor's `Audit:` line names no sha yet, a
commit this reader never read may sit behind the merge, and it reads its range
as in any other round. A clean merge shows nothing; they check
that and pass it. What the two sides break together without conflicting is
for the tests and acceptance run at the new head to catch, not for reading.

**A closing round settles nits.** When a round leaves only `nit`s open, the
implementer fixes or defers them in one commit that touches comments, docs and
`TODO.md` alone, and says so in the round's request. The reviewer checks that the
commit touches nothing else and that each disposition holds, records nothing new,
and sets `pass`. A commit that touches code makes it an ordinary round.

**Rounds run until the record passes.** However many it takes, the implementing
session adjudicates and launches the next round on its own, without asking the
user, until a round leaves no `blocking` or `should-fix` finding open; a closing
round then settles any nits. Each later round reads only the last fix, so its
cost follows the size of that fix rather than the branch's; a fix can still
open findings of its own, which the next round records.

## The gate

`${CLAUDE_PLUGIN_ROOT}/hooks/git/pre-push` refuses a push, from a repo with a
`.scratch/reviews/` directory, that would update a ref to a commit no record
carries `Verdict: pass` for, and, where that record's audit is due,
`Audit: pass` for the same sha; a record whose due audit has not passed refuses
its head whatever other records say. A tag on a commit already on the remote's default
branch is exempt, so a release tag on the merge GitHub made needs no record; the
hook's docstring has the conditions. It is a git hook, so it sees exactly the refs git
is about to update, however the command was written. Only Claude's commands run
it: the plugin's SessionStart hook `git-hooks-path.sh` sets `core.hooksPath` to
`${CLAUDE_PLUGIN_ROOT}/hooks/git` for the commands Claude runs, and `passthrough` there runs the repo's own hooks, from wherever the
repo's own `core.hooksPath` would have taken git. `--no-verify` would skip the
gate, so `${CLAUDE_PLUGIN_ROOT}/hooks/no-verify-push.sh` refuses any command that pushes with
it. The records are those of the main checkout and of the checkout the push runs
in. The hook's docstring has the full rule; `${CLAUDE_PLUGIN_ROOT}/hooks/review-gate_test.sh`
exercises it.

- **Opt a repo in**: `mkdir -p "$(git rev-parse --show-toplevel)/.scratch/reviews"`,
  run in the main checkout.
  Repos without it are never gated, and so is anything outside a repo.
- **Bypass**: `REVIEW_GATE=off git push …`. That is the user's to type. Do not
  add it yourself, and do not suggest it as the way past a finding — say what the
  gate is asking for instead.

The gate fails open. If it fails itself (an unreadable record, say), it allows
the push with a warning, because a broken gate must never be the reason work
cannot ship.

## Before finishing

- The record has a `Head` matching the sha under discussion, and a `Verdict`.
- The implementing session wrote neither of those lines.
- A record whose audit is due reads `Audit: pass` for that same sha, written by
  the auditor.
- The record has a `Stakes` line, and every finding a severity.
- Every finding has a disposition, and every `rejected` has a counter-fact.
- Every `deferred` finding is in `TODO.md` and committed.
- A `pass` is reported as reviewed, never as tested.
