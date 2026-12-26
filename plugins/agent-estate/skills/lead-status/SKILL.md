---
name: lead-status
description: Report where the lead's running implementations stand and estimate the time left until each, and the whole set, is done.
disable-model-invocation: true
argument-hint: "[repo, if not the current one]"
---

# Lead status

The user asked where things stand. Answer now, in this reply, from what is on
disk; waiting for a run to exit first would defeat the question. It is a
reading only: tickets, records, the board and the runs stay as they are.

It covers runs under Claude Code only. In pi, or for a lead that dispatches with
`pi -p`, say that it is not supported and stop: those runs would read as
stopped.

## 1. Collect

```bash
node ${CLAUDE_PLUGIN_ROOT}/skills/lead-status/scripts/lead-status.mjs [repo]
```

It prints a line per dispatched ticket still open, what it is doing and the
time to a passed review, and then what a ticket or an integration not yet
dispatched usually takes. Its header says how to read the numbers. When it
fails, show the user its error and report the rest without estimates.

Then read the board (`lead`'s "The board" says where; the newest `board.md`
under `.scratch/` when you are not the lead) for what the script cannot know:
the agreed tickets not dispatched yet and what blocks each, the run limit, the
batches in ship order, and any pause or question that is with the user. The
lead's own rule holds here: states, never a log's body or a diff.

## 2. Estimate the whole

The set is done when its last batch ships. Take the longer of these two, from
the middle figures for the estimate and the quartiles for the range:

- **the longest chain**: the time left of a running ticket plus every ticket
  that has to wait for it in turn;
- **the queue**: the time left of all tickets together, divided by the run
  limit.

Add one integration for each batch that still needs one, and its pull
request's checks, where the repo has them
(`gh pr list --state merged --limit 5 --json createdAt,mergedAt` shows what they usually
take). Batches that ship one after another add up.

Acceptance, usage limits and pauses are in none of these figures, so the real
end is later rather than earlier: round up. What waits on the user has no
end time until they answer: give the time from their answer on.

## 3. Report

Lead with one sentence: how much is done, and when the rest should be, as a
clock time with its range ("7 of 11 tickets are accepted; the rest should be done around
18:30, between 17:45 and 20:00"). Then:

- a table, one row per ticket not finished: ticket, what it is doing and for
  how long, time left. Mark an overdue run as such; it may be hanging, and its
  `timeout` ends it.
- **Waiting on you**, only when something is: each question or merge, first
  the one that holds up the most.
- one line on what the estimate rests on: how many finished runs, and which
  part is a guess for want of them.

Tickets the board still holds back count as unfinished, also when nothing is
dispatched. Only when none is left either way, say that in one sentence
instead. If you are the lead, go on afterwards with whatever you were doing.
