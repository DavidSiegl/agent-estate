---
name: drain-tickets
description: Drain a repo's `ready-for-agent` tickets unattended — take every one, build it through `lead` (or `ticket-generic` for a lone ticket), pick up each ticket that unblocks or turns ready along the way, and stop only when none is left that an agent can take. Use when asked to work, clear or finish all ready tickets in a repo, to work the backlog until it is empty, to run the tickets without picking them one by one, or when a lead's board starts with `Drain:`.
---

# Drain the ready tickets

`open-tickets` has the user pick; a **drain** takes every ticket an agent may
take and keeps going until none is left. Asking for the drain is the user's
agreement to all of them, so it asks nothing up front, and comes back to the
user only where `lead` would (its L1).

**Resuming** after a `/clear` or a handover, from a board whose first line is
`Drain:`: read the set, the joined and the handed-back tickets from that board.
A ticket of the board's built in place that is `claimed` and has no pull
request was cut off mid-build: finish it first, through `ticket-generic`'s
resume, then step 3's first branch from `cross-review` on. Then go on at
step 4. Steps 1 and 2 run once per drain.

## The drain set

Read every ticket into its lane as `open-tickets` step 2 does. The **drain
set** is:

- every `takeable` ticket, and
- every `blocked` ticket whose blockers are each `resolved` or in the drain
  set themselves, added until a pass adds nothing. It is `ready-for-agent`
  apart from what this drain will build.

Leave out `claimed` tickets (another session may be on them), `ready-for-human`,
`needs-info` and anything blocked on one of those: a drain builds only up to a
person, never past one.

Done when every open ticket is either in the set or in a lane with its reason.

## The board

The drain's state lives on a board in `.scratch/lead-<date>/board.md` (`lead`,
"The board", says why a drain's sits there), whichever engine step 3 picks.
Its first line is `Drain: started <date>`; below it, the set, then one dated
line per ticket that joins on a refill and per ticket handed to the user. Under
`lead`, the lead writes these lines among its own; in place, you do.

## 1 — Find the tracker

As `open-tickets` step 1 does, for a `.scratch/` tracker only. A repo that has
only GitHub issues has no `Status:` an unattended run can trust (there an
unlabelled issue counts as ready): say so and offer `open-tickets` instead.

## 2 — Collect and show

Compute the drain set. If it is empty, say that nothing is ready for an agent
and what the nearest `needs-info` asks, and stop: there is nothing to drain.

Otherwise start the board, and show the user the set (ID, title, what blocks
it inside the set) and the tickets left out by lane, in `open-tickets` step
3's tables, with one line on the cost: at least three sessions a ticket under
`lead` (its "When it earns its cost"). Then start without waiting; the user
can still stop you.

## 3 — Build it

- **One ticket**: `ticket-generic`, in place, then `cross-review` where the repo
  has `.scratch/reviews/`, and push and open its pull request.
- **Two or more**: load `lead` and hand it the set as tickets already written
  (its L1), saying this is a drain and naming the board.

## 4 — Refill until nothing is left

**Refill** whenever nothing is building: no run of `lead`'s is going and its
frontier is empty, or the in-place ticket's pull request is open. Compute the
drain set again. Every ticket in it that is not on the board yet joins: a
dated line on the board names it, then
- under `lead`, the lead gives it L1's lines and dispatches it as one it
  agreed to;
- in place, one joined ticket goes through step 3's first branch, and two or
  more go to `lead` as in step 3, on the same board.

Those are tickets that turned `ready-for-agent` since (a `needs-info` the user
answered, one `ticket-sync` imported, one a run split off) or unblocked.

A ticket joins once per drain. One handed to the user (a second failed
acceptance, a `blocked` verdict, a `needs-info` only they can answer) stays
with the user even if its `Status:` reads `ready-for-agent` again; the user
re-adds it by saying so.

The drain is **finished** when a refill adds nothing. A batch whose pull
request waits on a merge the repo does not make on its own does not hold the
drain open: it goes in the report. Merging is never yours to decide.

## 5 — Report

One table: each ticket of the set with where it ended (`PR #61`, `accepted onto
<batch>`, `waiting on you: <question>`), then the tickets left out by lane, as
in the drain set's tables. Below it, the pull requests to merge, or, in a repo
without a remote, the batches ready to merge, in the order the batches ship.
