---
name: lead
description: Run a feature from one lead session that talks with the user, owns the spec and acceptance, and builds nothing itself — it dispatches a headless implementer per ticket into its own worktree, in parallel, then cross-review's reviewer and, on high stakes or opt-in, its security auditor; it rules on scope, accepts each ticket by running its criteria, and ships the accepted tickets as one pull request per batch, so CI builds once per batch. Use when the user wants a feature or a set of tickets built end to end, asks for a lead, master or orchestrating session, asks to dispatch or parallelise tickets or to spawn implementer, reviewer or auditor sessions, or when a ticket carries `Batch:`, `Dispatch:`, `Accepted:`, `## Acceptance` or `## Challenge`. Builds on `cross-review`, which runs the review.
---

# Lead session

The session the user talks to is the **lead**. It holds the request, the spec
and every decision, and it writes no code. Each ticket is built by a headless
implementer session in a worktree of its own, reviewed by `cross-review`'s
reviewer (and auditor), and accepted by the lead running the ticket's criteria.
Accepted tickets join their batch branch, by fast-forward or through one
integration per batch, and each batch goes out as one pull request, so CI
builds once per batch rather than once per ticket (`trunk-based`, "The branch
lifecycle"). In a repo without a remote a batch goes out as a fast-forward of
the local default branch instead (`lead.md`, "Shipping a batch"); read "pull
request" below as that merge.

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
| **Implementer** (I) | `claude -p`, one per ticket and one per batch integration, in its worktree | code, tests, the record's facts | the spec, by challenging it before building | its worktree; the ticket's `Status`, `## Challenge`, `## Comments`; the record's lines `cross-review` Role 1 (`open.md`) fills in |
| **Reviewer** (R) | `claude -p`, `cross-review` Role 2 (`review.md`) | findings, `Head:`, `Verdict:` | the diff, against the ticket | `.scratch/reviews/**` |
| **Auditor** (A) | `claude -p`, `cross-review`'s auditor (`audit.md`) | `S` findings, `Audit:` | the diff, for what it lets an attacker do | `.scratch/reviews/**` |

## Which role you are

- **Given `implement <ticket path>`, `adjudicate <record path>` or
  `integrate <integration ticket path>`**, you are the implementer: read
  `implement.md`, beside this file.
- **Otherwise you are the lead**: read `lead.md`, and `pi.md` when you
  dispatch from pi.

Both roles read the rest of this file: when the lead earns its cost, the
separation rules, the ticket's lines, the rounds and the checks before
finishing.

## When it earns its cost

A ticket here costs at least three sessions. Use the lead for a feature of
several tickets, for `ready-for-agent` work nobody will read the
interpretation of, and when the user asks for it. A one-file fix with an
obvious test is cheaper done in place with `cross-review` alone.
`ready-for-human` tickets are never dispatched: the lead hands them to the user,
with `Batch: none`.

mattpocock-skills' `/implement-spec` builds a spec's tickets more cheaply, with
subagents in one session merging onto an integration branch and one
`mattpocock-skills:code-review` at the end. It closes none of the gaps above, and in a repo with
`.scratch/reviews/` the push gate refuses its branch, since it opens no
`cross-review` record.

## The separation rules

- **Separate `claude` invocations**, never subagents. The only `--resume` is a
  role resuming *itself*: the implementer, for its adjudication and rounds.
- **Every hand-off is a file path.** Facts on disk, never a summary in a prompt.
  Load `scratch-issue-tracker` for the layout.
- **Write scope is on the launch line**: the allowlists in `lead.md`'s L2
  and L3, and the tool list in `pi.md`; and so is each session's role,
  `AGENT_ESTATE_ROLE`, by which the `record-guard` hook keeps the lines in
  the table below with the role that writes them.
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
| `Batch:` | L | The branch the ticket ships on, one pull request per batch; `none` for a `ready-for-human` ticket, which the user builds, so its batch can ship without it. `<feature-slug>` by default: the whole feature in one pull request. Split it only where part must reach the default branch before the rest can be built; a backlog with no ordering between its tickets is one batch, whatever its size. Each ticket is reviewed on its own, so `trunk-based`'s same-day limit (step 2) is met per ticket, and a batch's size costs only its integration; each further batch costs a catch-up, and in a repo where every merge releases, only one batch's pull request can be open at a time, so the batches ship one after another, each merging the default branch again, rerunning its criteria and going through another review round and CI. A ticket blocked by one in another batch makes its whole batch wait for that batch's merge. |
| `Dispatch:` | L | `<branch> <worktree path> <implementer session id>`, written before launch; `none` until then. After a `/clear` it is how the lead finds the run again. |
| `Accepted:` | **L only** | `not yet` / `yes (<sha>, <date>)` / `no — see Comments`. Deliberately not `Status:`, which the frontier scan reads; that turns `resolved` only when the batch merges (`lead.md`, Shipping a batch). |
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

## Rounds

- **Code changed**: a `cross-review` round; R and A update their lines.
- **Spec or a criterion changed**: L appends `## Round N` to the ticket saying
  what changed and which ruling or challenge caused it; I re-challenges that
  ticket before continuing. Criteria never change silently.
- **Acceptance failed**: as in `lead.md`'s L6.

## Before finishing a ticket

- `## Challenge` exists, with an explicit `none` or a resolved `needs-info`.
- The record carries `Verdict: pass` for the head sha, written by R, and
  `Audit: pass` for the same sha where an audit is due, written by A.
- Every `escalated` finding has a `Ruling (L):` that cites a line.
- `Accepted: yes` names the same head sha, written by L from running the
  criteria, not from the diff or the implementer's report, and that sha is
  on the ticket's batch branch, folded or integrated (`lead.md`, L6).
- No role wrote a line that belongs to another. The `record-guard` hook
  refuses that through the editing tools, and the gate counts a verdict only
  with the receipt its reviewer left (`cross-review`, "Why a record"). A line
  that got past both is void, and its owner rewrites it.
