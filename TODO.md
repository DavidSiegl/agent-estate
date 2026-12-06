# TODO

## Open issues

- **The gate's opt-in lives in the tree the gated session controls.** A repo is gated only while
  `.scratch/reviews/` exists in its main checkout, so a `mv` or `rm -r` of that directory, which no hook refuses,
  turns the gate off for every push without a word; a chmod on it now refuses instead (review 29). Closes when the
  opt-in is a setting the session does not write (a git config key, as `agent.trunkBased` is) and the gate refuses
  a push from an opted-in repo whose records directory is gone. From review 29's audit, S6.

- **With `ci: jenkins` and `automerge`, a draft marked ready waits for its next push.** The template's
  `automerge.yml` runs on a `status` event, and marking a draft ready makes Jenkins post none, so the pull request
  the README has an agent open as a draft (a Python gate's findings to weigh, or one kept for a human) does not
  merge until something pushes to it again. It fails safe. Closes when `automerge.yml` also runs on
  `pull_request: ready_for_review` (and `unlabeled`) and checks the head's status there, or when the README says to
  push again after marking it ready. From review 28.

- **Nothing sits between `cross-review` alone and `lead` for a few small tickets.** `lead` costs at least three
  sessions a ticket and says a one-file fix does not earn it; for two to four small tickets that is heavy, and the
  cheap alternative, mattpocock-skills' `/implement-spec`, runs subagents in one context (what `lead`'s separation
  rules exist to avoid) and opens no `cross-review` record, so the push gate refuses its branch. Closes when `lead`
  has a lighter mode (one implementer session taking a batch of small tickets, still reviewed and accepted per
  ticket) or a decision, recorded here, that the gap is not worth filling.

- **Each batch after the first ships through a serial catch-up.** In a repo where every merge releases and so every
  pull request raises the version (octoflow-ai), only one batch's pull request can be open at a time, and each
  waits for the one before to merge, then integrates main again: a version raise, every criterion rerun at load, a
  review round, CI. On agentbox0 (lead-1204, 2026-12-04 to 06) five batches all passed review within six hours of
  dispatch, and the second merged 34 hours later. The catch-up's review round is cheap (the remerge-diff rule,
  about a minute); its suites and the wait are not. Closes when `lead`'s L1 batches a backlog with no ordering
  between its tickets as one pull request, or L6 lets a catch-up whose merges are clean take the repo's CI for the
  suites in place of rerunning every criterion, or a decision recorded here that neither is worth it; the version
  race itself is the repo's to fix (raising the version at release, not in each pull request).

- **`lead` runs every role on the session's model.** The implementer, reviewer and auditor launch lines name no
  `--model` or effort, so a mechanical ticket costs what a subtle one does; `open.md` only advises a different
  reviewer model case by case. Closes when the launch lines take a model per role from one place, as pstack's
  `pstack-models.md` sheet does, or a decision recorded here that one model is right.

- **No shared design precedes a parallel wave.** Implementers each choose names and shapes for what their tickets
  share, and the lead never reads code, so only `/code-review` sees two tickets naming one thing differently.
  Closes when `lead`'s L1 fixes the shared types, names and seams in the spec before dispatch (pstack's `architect`,
  or `design-it-twice`), or the spec-conformance pass checks the tickets of a batch against each other.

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

- **Auto-merge's `settled` misreads two races.** Both copies of the merge loop (`.github/workflows/automerge.yml`,
  and the template's, which `tests/automerge_test.py` holds to the same text). Review 27, F3: "GitHub's
  update-branch is asynchronous: the PUT returns 202 before the head moves. So when run A has just started an update
  and run B's PUT with `expected_head_sha=$SHA` is refused (422, update in progress), B's `settled` still sees head
  `$SHA` and returns 1. B then logs 'a conflict waits for a human' and goes red, while the pull request is being
  updated normally." Not confirmed against GitHub. F4: "If `gh pr merge` merges and still exits non-zero (for example
  a network error after the merge), `settled` prints 'already merged' and the run goes green. The head branch is never
  deleted and nothing warns." Closes when a refused update re-reads the head after a short wait before calling the
  pull request stuck, once GitHub's response to concurrent update-branch calls has been seen; and the merge arm
  deletes the branch, or warns, when `settled` finds the pull request merged after its own `gh pr merge` failed.

- **`apply.py` writes a second `.gitignore` header when a gate gains an output.** Review 27, F5: "An existing
  own-gate repo already has `# What scripts/gate writes` above `quality.md`. On update, only `test-results*.xml` is
  missing, so it is appended under a second copy of the same header." `ensure_lines` (`init/apply.py:96-105`) always
  writes its comment above the lines it adds. Closes when it appends missing lines under an existing copy of its
  comment, and `tests/apply_test.py` covers an update that adds one line.
