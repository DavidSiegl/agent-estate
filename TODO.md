# TODO

## Open issues

- **Three skills do the job of a mattpocock-skills skill without saying how they differ.** `handover`, `/handoff` and
  `/claude-handoff` all write a document for a fresh context to continue from (`handover` is hook-driven and read back
  after `/clear`; `/handoff` writes to `$TMPDIR` for another agent; `/claude-handoff`, under pocock's `in-progress/`,
  starts a background agent on it at once). `ticket-generic` and `/implement` both implement a ticket. `lead`
  and `/implement-spec` both build a spec's tickets in parallel from one coordinating session (`lead` dispatches
  headless implementer sessions and accepts each ticket itself; `/implement-spec` runs implementer subagents onto one
  integration branch), and `/chief-of-staff`, also under `in-progress/`, coordinates subagents toward a long-running
  goal. The pocock ones only run when typed, so they never compete for a trigger, but a user or agent picking between
  them has nothing to go on. Closes for an estate skill when it is merged with its pocock counterparts, or when its
  description names every pocock skill set beside it here and when to prefer each, as `deep-modules` and
  `design-it-twice` do for `codebase-design`.
