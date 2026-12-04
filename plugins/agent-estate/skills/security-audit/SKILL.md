---
name: security-audit
description: Audit a whole repo for vulnerabilities and security problems, not a diff — launching an auditor in a fresh session that writes a dated report under `.scratch/security-audits/`, then turning each blocking or should-fix finding into a ticket in the repo's `.scratch/` tracker. Use when asked for a security audit, a security review or a vulnerability scan of a project, repo or codebase as a whole, or to re-audit one. Distinct from `cross-review`'s auditor and `/security-review`, which read only a branch's changes.
---

# Whole-repo security audit

`cross-review`'s auditor reads what a branch changes, so code that predates the
review gate, or that no high-stakes branch touched, is never read for what an
attacker could do with it. This reads all of it, against the same checklist.

Two roles, in two sessions:

| Role | Runs as | Writes |
|---|---|---|
| **Caller** | the session asked for the audit | the report's header lines and `Ticket:` lines; the tickets |
| **Auditor** | `claude -p "/security-audit run <report>"` | everything else in the report, and nothing outside it |

The auditor is a separate session for the reason `cross-review` gives for its
reviewer: one that wrote or argued for the code reads it with that argument. It
also keeps a whole repo's file dumps out of the caller's context.

## 1 — Open the report (the caller)

The repo is the argument, else the current one. The report lives in the main
checkout's `.scratch/`, also when you run in a linked worktree:

```bash
REPO=<the argument, or .>
ROOT=$(git -C "$REPO" rev-parse --show-toplevel) || exit 1
MAIN=$(dirname "$(git -C "$REPO" rev-parse --path-format=absolute --git-common-dir)") || exit 1
# A path inside, since the usual `.scratch/` pattern matches only a directory that exists.
git -C "$MAIN" check-ignore -q .scratch/x || echo "no .scratch tracker"
AUDITS=$MAIN/.scratch/security-audits
mkdir -p "$AUDITS/issues" || exit 1
git -C "$ROOT" status --porcelain
```

Without a tracker, the findings have nowhere to go but the report, which would
then be in the working tree for anyone to commit: stop and ask the user whether
to add `.scratch/` to `.gitignore` (`scratch-issue-tracker`, "Adopting it").

The auditor reads the working tree, so the head it names must be what is on
disk. With uncommitted changes, say so and ask whether to audit them as they
are or wait for a commit.

Copy `templates/report.md` from this skill directory to
`$AUDITS/<YYYY-MM-DD>.md` (`-2`, `-3`, … when the day already has one). Fill in
`Repo`, `Head` (`git -C "$ROOT" rev-parse HEAD`), `Uncommitted` (the paths
`git status` listed, or `none`), `Opened`, `Previous` (the report opened last,
by `ls -t "$AUDITS"/*.md | head -1` run before the copy, since names sort `-10`
before `-2`) and `## Known`: every ticket under `$AUDITS/issues/` whose
`Status:` is not `resolved`, a `wontfix` one marked so, so a finding the user
declined is named rather than ticketed again. An open one whose `## Why` lacks
the line step 4 gives it, or carries an older wording of it, gets it now.
Nothing else: no summary of the code and no suspicion of your own, for the
reason `cross-review` keeps its record to facts.

## 2 — Launch the auditor (the caller)

```bash
REPORT=$AUDITS/<YYYY-MM-DD>.md
LOG=<your scratchpad>/security-audit.jsonl
cd "$ROOT" && claude -p "/security-audit run $REPORT" \
  --output-format stream-json --verbose \
  --allowedTools Read Grep Glob Bash Skill Agent Task "Edit(/$REPORT)" \
  > "$LOG" 2> "$LOG.err"
```

First `touch "$LOG.start"`, which "Before finishing" checks against. Run it with
`run_in_background: true`, the sandbox disabled, and a `timeout` of 7200000: a
whole repo takes longer than a branch, a large one an hour, and a run cut off
leaves the report at `Audit: requested`. `cross-review` Role 1 (`open.md`)
explains each detail of that line (the absolute `Edit(/…)` rule, `Agent` and
`Task` both, `--allowedTools` last), how to follow the run from its log, and how
to tell a run that failed: here the check is the report's `Audit:` line, which
must name the `Head:` sha. A `blocked` one goes to the user with its reason.

In pi, the same run as `cross-review`'s `pi.md` describes, with
`"/skill:security-audit run $REPORT"`, `--tools read,grep,find,ls,bash,edit` and
a bash timeout of two hours; there the auditor writing only its report rests on
this skill's instruction.

## 3 — Audit (the auditor)

Given `run <report>`, you are the auditor. Read the report, then the repo. You
do not fix, commit, or write any file but the report.

1. **Check the head.** `git rev-parse HEAD` must equal `Head:`; if not, set
   `Audit: blocked <the Head: sha>`, write the sha you found under
   `## Not audited` as the reason, and stop. Write `Auditor:` (your
   model and the date).
2. **Write the threat model first**, in `## Threat model`, from what the repo
   is and how it runs: its entry points (listeners, CLIs, hooks, CI workflows,
   scheduled jobs, files and issues it reads), the privileges each runs with,
   and who can reach each. Name every attacker, what they control, and what is
   theirs by design. Severity is judged against this, so a reader who disagrees
   with a finding's severity can see which assumption to change.
3. **Walk the checklist** over the code as it stands: the six checks in
   `cross-review`'s `audit.md`, step 2, where "added, moved, loosened or
   removed" reads as "present". Then two that a diff never shows:
   - **history**: a secret ever committed is still in every clone, even when a
     later commit deleted it (`git log -p --all -G '<pattern>'` for key, token
     and password shapes, and `git log --all --name-only -- '*.pem' '*.key'
     ':(glob)**/.env' ':(glob)**/.env.*'` for files named like one, at the root
     too);
   - **dependencies**: lockfiles present and pinned, and the ecosystem's own
     advisory check where it is installed (`npm audit`, `pip-audit`,
     `cargo audit`, `govulncheck`); say which ran and which could not.

   Fan out when the repo is large: one `general-purpose` agent per component,
   given the threat model, the checklist and the paths, returning candidate
   findings with `file:line`. Their candidates are leads, not findings.
4. **Confirm each finding against the file** yourself, then record it under
   `## Findings` as `S1`, `S2`, … in the template's shape, worst first. A
   finding a ticket in `## Known` already covers is not recorded again: name
   that ticket under its check instead, and say whether it still holds. A
   secret is named by commit, path and kind, never by its value: the finding
   is copied into a ticket that may be published.
5. **Fill `## Checks`** (each check: applied, or why not) and `## Not audited`.
   A component you could not read (vendored, generated, needs a host) is named
   there, never dropped.
6. **Set `Audit:`** to `findings <sha>`, `pass <sha>` or `blocked <sha>`.

Severity follows `cross-review`'s scale, against your threat model: a hole an
attacker in it can reach is `blocking`, one that needs access they should not
have is `should-fix`, hardening is `nit`.

## 4 — Tickets (the caller)

Read the report's `Audit:` line and each finding's title, severity and `Fix:`.
Each `blocking` or `should-fix` finding gets a ticket; a `nit` stays in the
report, whose findings section is its only record.

**First, ask where tickets go.** A repo with ticket-sync on
(`git -C "$MAIN" config --get agent.ticketSync` prints `owner/name`) publishes
every open ticket as a GitHub issue the moment it is written, and a finding
published before its fix is a disclosure. There, write no ticket until the user
answers, telling them the repo the sync publishes to and whether it is public
(`gh repo view <owner/name> --json visibility`). They may let it publish,
turn the sync off, or keep the findings in the report only; then each
finding's `Ticket:` reads `none (<their answer>)`.

Each ticket is `$AUDITS/issues/NN-<slug>.md`, numbered after the highest there,
in the shape of `lead`'s `templates/ticket.md`, so `lead` can dispatch it and
`open-tickets` lists it as `security-audits/NN`. The report is its spec:
`security-audits/` has no `spec.md`, and an implementer or a conformance pass
reads the report's threat model and finding in its place.

- `# NN — <the finding's title>`, and `Blocked by: none`.
- `Status: ready-for-agent` when the fix is code in this repo that a test can
  check; `ready-for-human` when it needs a secret rotated, history rewritten, a
  host or a setting outside the repo.
- `Security audit: yes`, so `cross-review` audits the fix.
- `## Why`: the finding's `File:` and `Failure:`, with the report's path and
  `S<n>`, and the line "Describe this fix in commits and its pull request only
  as what the code now does, citing this ticket by number alone, never its
  title or the attack. Push nothing, `TODO.md` included, that describes
  another finding of this report until its fix is merged (`security-audit`,
  Unfixed findings stay out of what you push)." `## What`: its `Fix:`.
  `## Acceptance` stays the template's placeholder: it is `lead`'s to write.

Write `Ticket: security-audits/NN` on each finding in the report, and
`Ticket: none (nit)` on each `nit`.

## Unfixed findings stay out of what you push

The report and its tickets stay on this machine until the user publishes them
(step 4). Anything pushed does not: a committed file (`TODO.md` above all), a
commit message, a pull request's title or description, an issue or a comment can
be read by anyone who can read the remote. Until a finding's fix is merged, none
of those may describe it: not what is vulnerable, not where, not how to reach
it. Two exceptions:

- The fix's own pull request, its commits included, may describe the change
  as what the code now does ("the record path must resolve under
  `.scratch/reviews/`") and cite its ticket, if it has one, by number alone as
  `security-audits/NN`. Not the ticket's title, which is the finding's, and
  not the attack: no "vulnerability", "exploit" or severity, and no way to
  reach the hole. The diff shows a careful reader what changed; naming what it
  lets an attacker do saves them the work of reading that out of it. The
  reviewer and the auditor read the ticket, whose `## Why` holds the rest.
- Tickets ticket-sync publishes as issues with the user's answer in step 4.

Any other pull request that an audit prompted, or that changes this skill, may
say that an audit ran, and lists no finding. A finding met while working on
something else, or deferred from a fix's review, goes to a ticket under
`security-audits/issues/`, never to `TODO.md`, which other skills' "defer to
TODO.md" would otherwise send it to; reference it by `security-audits/NN`. In a
synced repo, ask step 4's question first and write the ticket only once the user
has answered; if they decline, the finding stays in the review record or report
that already holds it, or else with the user, and nowhere that is pushed.

This binds every session that reads the report, not only this one. The one
that fixes a ticket reads it through the ticket's `## Why`, which is why that
section says so (step 4).

## 5 — Report to the user (the caller)

The report's path, the counts by severity, one line per ticket, and the threat
model's attackers in a sentence, so the user can say if one is missing or
wrong. Then offer `open-tickets` to pick what to fix. A `pass` is reported as
"no findings against this threat model", never as "secure".

## Before finishing

- The report's `Audit:` names its `Head:` sha, and the auditor wrote nothing
  else: `git -C "$ROOT" status --porcelain` is as it was in step 1, and
  `find "$MAIN/.scratch" -type f -newer "$LOG.start"` lists only the report
  and tickets you wrote. Ignored paths elsewhere (`node_modules`, `.venv`) are
  not checked; an advisory tool may have written them.
- Every `blocking` and `should-fix` finding has a `Ticket:` line.
- No ticket was written in a synced repo without the user's answer.
- Nothing pushed in this session describes a finding whose fix is not merged,
  outside the two exceptions in "Unfixed findings stay out of what you push".
