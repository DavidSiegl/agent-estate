---
name: drain-tickets
description: Drain a repo's `ready-for-agent` tickets unattended — take every one, build it through `lead` (or `ticket-generic` for a lone ticket), pick up each ticket that unblocks or turns ready along the way, and stop only when none is left that an agent can take. Use when asked to work, clear or finish all ready tickets in a repo, to work the backlog until it is empty, or to run the tickets without picking them one by one.
---

# Drain the ready tickets

`open-tickets` has the user pick; a **drain** takes every ticket an agent may
take and keeps going until none is left. Asking for the drain is the user's
agreement to all of them, so it asks nothing up front, and comes back to the
user only where `lead` would (its L1).

## 1 — Find the tracker

As `open-tickets` step 1 does, for a `.scratch/` tracker only. A repo that has
only GitHub issues has no `Status:` an unattended run can trust (there an
unlabelled issue counts as ready): say so and offer `open-tickets` instead.

## 2 — Collect the drain set

Read every ticket into its lane as `open-tickets` step 2 does. The **drain
set** is:

- every `takeable` ticket, and
- every `blocked` ticket whose blockers are each `resolved` or in the drain
  set themselves, added until a pass adds nothing. It is `ready-for-agent`
  apart from what this drain will build.

Leave out `claimed` tickets (another session may be on them), `ready-for-human`,
`needs-info` and anything blocked on one of those: a drain never builds past a
person.

Done when every open ticket is either in the set or in a lane with its reason.

Show the user the set (ID, title, what blocks it inside the set) and the
tickets left out by lane, in `open-tickets` step 3's tables, with one line on
the cost: about three sessions a ticket under `lead`. Then start without
waiting; the user can still stop you.

An empty set ends the drain here: say that nothing is ready for an agent, and
what the nearest `needs-info` asks.

## 3 — Build it

- **One ticket**: `ticket-generic`, in place, then `cross-review` where the repo
  has `.scratch/reviews/`, and push and open its pull request.
- **Two or more**: load `lead` and hand it the set as tickets already written
  (its L1), saying this is a drain. `lead` keeps its board in
  `.scratch/lead-<date>/` and writes `Drain: started <date>` as the board's
  first line, so a lead after a `/clear` knows to go on draining.

## 4 — Refill until nothing is left

Whenever `lead`'s frontier is empty — every ticket of the set accepted, shipped
or waiting on the user — run step 2 again. A ticket that has turned
`ready-for-agent` since (a `needs-info` the user answered, a ticket
`ticket-sync` imported, one a run split off) or has unblocked joins the set: a
dated line on the board names it, and `lead` dispatches it as one it agreed to.

A ticket joins once per drain. One that `lead` handed to the user (a second
failed acceptance, a `blocked` verdict, a `needs-info` only they can answer)
stays with the user even if its `Status:` reads `ready-for-agent` again; the
user re-adds it by saying so.

The drain is **finished** when a refill adds nothing and no run is going. A
batch whose pull request waits on a merge the repo does not make on its own
does not hold the drain open: it goes in the report. Merging is never yours.

## 5 — Report

One table: each ticket of the set with where it ended (`PR #61`, `accepted onto
<batch>`, `waiting on you: <question>`), then the tickets left out by lane, as
in step 2. Below it, the pull requests to merge, in the order the batches ship.
