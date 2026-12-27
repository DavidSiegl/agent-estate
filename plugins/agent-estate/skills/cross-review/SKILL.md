---
name: cross-review
description: Run a branch past a reviewer that is a different Claude session, and past a security auditor on high stakes or when asked, and record the verdicts where they survive a /clear — opening a review record, running reviewer and auditor from fresh contexts, and adjudicating their findings. Use before pushing a dev branch, when the review gate refuses a push, when asked to review work another session implemented, or when a review record under `.scratch/reviews/` needs a verdict. Distinct from the review passes themselves (`/code-review` and spec conformance); this is who runs them and what closes them.
---

# Cross-session review

The review passes answer *how* a branch is reviewed — `/code-review` and a
spec-conformance pass. This answers *who* reviews it, *where the verdict
lives*, and *what it takes to close a finding*.

`/code-review`, here and in every file of this skill, is Claude Code's built-in
review, which takes an effort level; `mattpocock-skills:code-review` is a
different skill, used only in pi (`review.md`).

## Which role you are

- **Given a record path alone**, you are the reviewer: read `review.md`, beside
  this file.
- **Given `audit` and a record path**, you are the auditor: read `audit.md`.
- **Otherwise you are the implementing session.** Open the record and launch
  the reviewer as `open.md` says (`pi.md` for the launch in pi), then
  adjudicate as Role 3 below.

Every role reads the rest of this file: the record, stakes and severity, when
an audit is due, the dispositions, the rounds, the gate and the checks before
finishing.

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
  reviewer's, and `Audit:` past `requested` is the auditor's. Everything else in
  the record is the implementer's to maintain, except that once a reviewer or
  auditor has written on it, a `Stakes:` line mentioning `high` stays unless
  one of them takes it off, and the `Audit:` line stays. The plugin's `record-guard` hook
  holds this: each launch line names its session's role in `AGENT_ESTATE_ROLE`,
  the hook refuses an edit of a line by a session that does not own it, and when
  the reviewer or the auditor writes its line, the hook leaves a receipt under
  `.scratch/reviews/receipts/` that the gate checks (`hooks/record-guard.py`'s
  docstring has the rules and their limit).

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

## Security audit

A second, separate session that reads the same diff for one thing only: what an
attacker, or a leaked credential, could do with it that they could not before.
The reviewer looks at whether the code does what was asked; the auditor at what
else it lets happen, which a correctness pass rarely asks.

**When it is due.** An audit is due for a record that has an `Audit:` line; that
has no `Stakes:` line; that has a `Stakes:` line other than `Stakes: normal` or
`Stakes: low` with at most one parenthesised reason (which may hold
parentheses and wrap onto the lines below, and ends at the parenthesis that
closes it); or that has any line starting with the word Stakes that mentions
`high`, on it or on the lines its open parenthesis wraps onto (a raise written
below the original or into it counts). A line with text before the word Stakes
(a `(`, a bullet) that says normal or low and then nothing but punctuation, such
as prose wrapped onto `(Stakes: low).`, is not a `Stakes:` line: it neither
asks for an audit nor stands in for the record's own line. The gate holds a
record an audit is due for to `Audit: pass`, so
a forgotten line refuses the push rather than skipping the audit. Role 1 writes
`Audit: requested` when `Stakes:` is `high`, when a ticket the record names
carries `Security audit: yes`, or when the user asks for one. If the reviewer
raises the stakes to `high`, the next round adds the line. Once on a record, it
stays for every later round.

**As the auditor** (`/cross-review audit <record>`), follow `audit.md`.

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
reviewed. So a fix means another round: append `## Round N` to the record,
launch a fresh reviewer on it the same way as Role 1 (`open.md`), and let it
update `Head` and `Verdict`. A record whose audit is due gets a fresh auditor in
every round too, which checks its own findings' dispositions, then audits the
fix range, `<previous sha>..<new HEAD sha>`, in place of the whole branch,
and writes `Audit:` for the new head.

**Each reader starts where it last read, as only it could have recorded.** A
reader's previous sha is the sha on its last `findings` or `pass` receipt in
`receipts/<record name>` beside the record (`verdict` lines for the reviewer,
`audit` lines for the auditor) that names a sha other than the head now under
review: such a receipt names a head that reader read, and only the hook writes
there. None of these counts: a `blocked` sha, which was not read; a receipt for
the head under review, which is a run judged failed and being rerun
(`open.md`); a round's section, which the implementer may edit; `Head:` and
`Audit:` themselves, which a record from before receipts carries unguarded and
`review.md` step 1 sets back. Where no receipt counts (that reader has not
given a findings or pass verdict on this record since receipts began), it reads
the whole branch, `<Base>..<new HEAD sha>`, walked as below where it merges in
reviewed branches.

**A later round reviews the fix, not the branch again.** The reviewer checks
that each disposition holds at the new head, then reviews the diff since its
previous sha (`<previous sha>..<new HEAD sha>`, the range form of
`review.md` step 2), and records a new finding only at a severity the Stakes
table allows for later rounds. Anything below that bar, or in code the fix did
not touch, goes under "Raised and not recorded" with one line each. Which passes
to re-run is the reviewer's call, not the author of the fix's.

**A range that merges in reviewed branches is read as their resolutions.** A
reader's start is its own previous sha (above), not the other reader's, or
`Base:` when it has none. A **reviewed merge** is a commit that merges exactly
two parents (`<sha>^3` does not resolve), the second an ancestor of
`origin/<default>` (in a repo with no remote, of the local default branch) or
the `Head:` of a record the gate counts for that sha:
`Verdict: pass` with the reviewer's receipt and, where that record's audit is
due, `Audit: pass` for the same sha with the auditor's (The gate). When the
start is on the new head's first-parent chain
(`git rev-list --first-parent <new HEAD sha>` lists it) and that chain from
the start (`git rev-list --first-parent --reverse <start>..<new HEAD sha>`)
holds a reviewed merge, the reader walks it instead of reading the range,
which would hold the merged branches' already-reviewed changes: each reviewed
merge as what the merge itself decided, `git show --remerge-diff <sha>`, and
each run of other commits between them as one range, `git diff <first>^1
<last>`, which for a merge that is not a reviewed one holds everything it
brought in. Otherwise it reads the range as in any other round. A clean merge
shows nothing; the reader checks that and passes it.
What the two sides break together without conflicting is for the tests and
acceptance run at the new head to catch, not for reading.

**A closing round settles nits.** When a round leaves only `nit`s open, the
implementer fixes or defers them in one commit that touches comments, docs and
`TODO.md` alone, and says so in the round's request. The reviewer checks that the
commit touches nothing else and that each disposition holds, records nothing new,
and sets `pass`. A commit that touches code makes it an ordinary round.

**Rounds run on their own up to the third.** The implementing session
adjudicates and launches the next round without asking the user until a round
leaves no `blocking` or `should-fix` finding open; a closing round then settles
any nits. Each later round reads only the last fix, so its cost follows the
size of that fix rather than the branch's; a fix can still open findings of its
own, which the next round records. If the third round still leaves a `blocking`
or `should-fix` finding open, stop: give the user each open finding with the
reviewer's position and yours, and let them choose another round, a narrower
change, or deferring the finding. Fixes that keep failing review usually mean
the spec or the approach is wrong, and another unattended round will not show
that. A closing round and a round of only merges of reviewed branches, with
what a pull request asks beside them (a version raise), do not count toward the
three.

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
it. A `Verdict: pass` or `Audit: pass` counts only with the matching receipt in
`.scratch/reviews/receipts/`, so a record reviewed by a reviewer launched
without `AGENT_ESTATE_ROLE=reviewer` (or before the plugin had receipts) needs
one more reviewer run, and one whose audit is due one more auditor run with
`AGENT_ESTATE_ROLE=auditor`; the gate marks each line it did not count with
"(no reviewer's receipt)" or "(no auditor's receipt)". The records are those of the main checkout and of the checkout the push runs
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
