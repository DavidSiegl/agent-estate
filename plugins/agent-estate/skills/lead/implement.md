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
2. **Implement** via `ticket-generic`: claim, build, verify. Every `A<n>` gets a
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
