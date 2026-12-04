# TODO

## Open issues

- **`scripts/release raised` names the target two ways in its failures.** Review 06, F6: "`exempt_at` and
  `version_at` print their argument, so the messages now read 'no commit refs/remotes/origin/main', 'cannot read
  .release-exempt at refs/remotes/origin/main' and 'no release version at refs/remotes/origin/main: …'. The rest of
  `raised` says 'main'." Accurate, but it reads inconsistently in CI's logs. Closes when
  those helpers' messages name what the caller calls the commit, if that costs less than the parameter it seems to
  need.

- **Nothing sits between `cross-review` alone and `lead` for a few small tickets.** `lead` costs at least three
  sessions a ticket and says a one-file fix does not earn it; for two to four small tickets that is heavy, and the
  cheap alternative, mattpocock-skills' `/implement-spec`, runs subagents in one context (what `lead`'s separation
  rules exist to avoid) and opens no `cross-review` record, so the push gate refuses its branch. Closes when `lead`
  has a lighter mode (one implementer session taking a batch of small tickets, still reviewed and accepted per
  ticket) or a decision, recorded here, that the gap is not worth filling.

- **The template's `docs/agents/` is a fork with no record of what it forked.** All three of its seed-derived files
  started as `/setup-matt-pocock-skills`' seed files (1.3.1 is installed now): `domain.md` from `domain.md`,
  `triage-labels.md.jinja` from `triage-labels.md`, and `issue-tracker.md.jinja` from `issue-tracker-github.md` (its
  GitHub branch, rewrapped) and `issue-tracker-local.md` (its scratch branch replaces it but keeps "Pull requests as a
  triage surface"). They have since been rewrapped and changed (the scratch tracker's `Status:` values, ADRs deferring
  to an existing design document), but nothing names the upstream version they were taken from, so an upstream change
  to the seeds cannot be told from a local one. Closes when the template records that version for all three
  (`docs/agents/README.md.jinja`, or a comment in each file) and the diff against it is checked when the plugin
  updates, or the files are rewritten as the estate's own and stop tracking upstream.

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

- **`automate-me`'s `claude-project-dir.mjs` has no test.** Review 01 (add-skills), F12: "no test beside it, where
  the plugin's other scripts each have one (`hooks/readme-sync_test.py`, `hooks/review-gate_test.sh`);
  `projectDirName`/`projectDir` are exported for a test that is not there. The hash-and-prefix fallback (:43-44,
  :76-79) is the part that can drift silently." Closes with a `node --test` file beside it covering the derived name,
  the over-200-character hash and the single-prefix fallback.

- **`gate: own` leaves its JUnit reports unignored.** Review 02, raised and not recorded: "`init/apply.py:52`
  GATE_OUTPUTS['own'] does not gitignore the `test-results*.xml` the own-gate header invites", so a repo whose gate
  writes them shows them as untracked files after every run. Closes when GATE_OUTPUTS['own'] lists `test-results*.xml`
  and `apply.py`'s test covers it.
- **This repo's `automerge.yml` copies the template's merge loop.** Review 09, F5: the loop that merges or updates a
  pull request in `.github/workflows/automerge.yml` is the one in
  `template/.github/workflows/automerge.yml.jinja`, kept in step only by a comment, and the fixes for two runs racing
  on one commit (`settled`) exist only in this repo's copy. Closes when both take the loop from one file (a script
  the template renders and this repo runs), or a test fails when they differ.

- **In pi, a session started by `cross-review` or `lead` can write anywhere.** Claude Code's launch lines confine
  the reviewer and the auditor to their record (`Edit(/$REVIEWS/**)`) and keep the implementer off `spec.md`; pi has no per-path
  permission rules, so there both rest on the skill's instruction (`cross-review`'s `pi.md` and `lead`'s `pi.md` say so). Closes
  when `plugins/agent-estate/pi/` enforces a write scope the launch line passes in (an environment variable its
  `tool_call` handler checks against write and edit paths), or pi gains path rules.

### ticket-sync

Paths relative to `plugins/agent-estate/hooks/`.

- **Issues opened by other people are not synced at all.** Decided in dotfiles' cross-review 08 (2026-10-27): five
  rounds showed a two-way sync of issues whose authors can rewrite body, title and marker at will keeps opening holes in
  a ticket store agents act on (findings 1–2, 12–15, 19–21, 23–25, 27–30). `ticket-sync.py` ignores them
  (`Repo._ticket_of`, `Repo._add`). Closed, if they come to matter, by a one-way snapshot import that a maintainer
  triggers with a label (labels need triage rights), tying issue to ticket in the local record only, and never pulling
  the author's later edits.
- **Only the first 100 comments of an issue are seen.** `gh issue list --json comments` returns at most 100 per issue.
