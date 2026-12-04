# TODO

## Open issues

- **Nothing sits between `cross-review` alone and `lead` for a few small tickets.** `lead` costs at least three
  sessions a ticket and says a one-file fix does not earn it; for two to four small tickets that is heavy, and the
  cheap alternative, mattpocock-skills' `/implement-spec`, runs subagents in one context (what `lead`'s separation
  rules exist to avoid) and opens no `cross-review` record, so the push gate refuses its branch. Closes when `lead`
  has a lighter mode (one implementer session taking a batch of small tickets, still reviewed and accepted per
  ticket) or a decision, recorded here, that the gap is not worth filling.

- **This repo does not carry the setup its template gives other repos.** It keeps tickets and reviews under
  `.scratch/` but has no `CLAUDE.md`, no `docs/agents/` and no copier answers file, so mattpocock-skills'
  `/to-tickets` and `/triage`, which find the tracker through `docs/agents/issue-tracker.md`, fall back to GitHub
  issues here, and `mattpocock-skills:code-review`'s Standards axis finds no documented standards. Closes when
  `init-repo` has been run on this repo (the template rendering into the repo that holds it may need its own answers),
  or a short `CLAUDE.md` names the tracker and the standards the skills here follow.

- **Nothing in the plugin watches a pull request any more.** Review 25, F1: "pi also loads every skill in this
  directory (`package.json:8`) and has no `/steward`, so pi is left with nothing that shepherds a PR. And because the
  rules now sit in one user's private file, anyone else who installs the plugin from the marketplace gets none of
  them." `babysit` went in favour of Claude Code's built-in `/steward`, and its rules for tending a pull request moved
  to the user's global `CLAUDE.md`. Closes when the plugin ships those rules where any install reads them (a short
  skill `/steward` and pi both load, or a section of `trunk-based`), and pi has a way to watch a pull request or the
  README says it has none.
