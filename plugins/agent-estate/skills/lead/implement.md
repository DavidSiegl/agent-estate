# The implementer's steps

Part of `lead`; `SKILL.md` beside this file has the separation rules, the
ticket's lines, rounds and the checks before finishing.

## I1 — challenge, implement, open the record (the implementer)

You work in a worktree the lead made for you, on a branch of its own: work and
commit there, and make no other branch. The spec is the thing under test first.

1. **Challenge before claiming.** Read the spec, the ticket, and every
   `file:line` the spec cites for it. Write `## Challenge` with anything of these three kinds:
   a requirement you cannot ground in the code; an acceptance criterion you
   cannot see how to make observable or test; two readings of a sentence that
   lead to different code. If any is real, set `Status: needs-info`, address it
   to the lead under `## Comments`, and **stop**: do not implement past it by
   picking the likelier reading. If none, write the explicit `none` with what you
   checked.
2. **Implement** via `ticket-generic`: claim, build, verify. Where its step 5
   and its "Before finishing" ask for `Status: resolved`, leave `Status:` as
   claiming set it instead: the lead resolves the ticket when its batch
   merges (`lead.md`, Shipping a batch). Every `A<n>` gets a
   test where the lane has a test layer, and `## Comments` names which test
   covers which criterion, or says which has none and why.
3. **Commit and open the review record**: `cross-review` Role 1 (`open.md`),
   facts only, with `Base:` the merge base with the ticket's `Batch:` branch
   (`git merge-base HEAD <batch>`) rather than the default branch, since the
   tickets folded onto it before this one passed their own records, and with
   `Audit: requested` when that skill's "Security audit" says one is due (the
   ticket's `Security audit: yes` is one such case). Then **stop**. The lead
   launches the reviewer and the auditor; you do not, and you do not push.

Never touch `spec.md`, `Dispatch:`, `Accepted:`, `Head:`, `Verdict:`, or
`Audit:` past `requested`; the launch line and the `record-guard` hook refuse
it anyway. If the spec is wrong, that is a challenge, not an edit.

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

## I3 — integrate a batch (the integrator)

Given `integrate <integration ticket path>`, you bring a batch's accepted
tickets and the default branch onto one head, in a worktree the lead made on
`<batch>-merge` from the batch branch. The tickets' own changes passed their
records; your work is what joining them decides.

1. **Challenge** as in I1: every sha the ticket lists resolves, the record it
   names has `Head:` at the batch head it names, and each chore it asks is one
   the repo defines. Then claim it. In a later round, first
   `git merge --ff-only <that batch head>`: the batch has only moved forward
   from your last head, by your fold and any after it.
2. **Merge**, in the order listed, each sha the ticket lists, the default
   branch's last: merges only, never a rebase or cherry-pick, so every accepted sha stays an
   ancestor and each merge reads as its resolution (`cross-review`, Rounds).
   A conflict keeps what both sides keep. One you cannot resolve without
   changing what a ticket's criteria say goes to the lead as a `needs-info`:
   stop there.
3. **Do the chores** the ticket lists (a version raise), each in a commit of
   its own.
4. **Run every criterion** of the integration ticket at the head, and say
   under its `## Comments` what each showed, and for each conflict what you
   kept.
5. **Append `## Round N`** to the batch's record, as `cross-review` says,
   naming the merges and the chores. Set its `Branch:` to yours and its
   `Tickets:` to the integration ticket, so the lead finds the round's run and
   the readers the ticket it answers to. When the ticket says
   `Security audit: yes` and the record has no `Audit:` line, add
   `Audit: requested`; when a merged ticket's record has a `Stakes:` line
   mentioning `high` and this one has none, add
   `Stakes: high (merges <ticket>, high on its record)` under its own. Then
   stop: the lead launches the readers, and you do not push.

A `## Round N` the lead appends to the integration ticket later (the default
branch moved again, a hook refused the push) is the same steps for what it
names.
