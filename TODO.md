# TODO

## Open issues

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
