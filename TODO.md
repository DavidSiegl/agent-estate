# TODO

## Planned features

- **Cost and turns per launched run.** Every `claude -p` launch writes a stream-json log (`lead/lead.md:101`, `:158`,
  `cross-review/open.md:38`, `:54`, `security-audit/SKILL.md:65`), and nothing reads what the run cost from it.
  Planned: read the log's `result` event (cost in USD, turns, duration) when a run ends, write it on the run's line in
  the review record or lead board, and have `lead`'s and `drain-tickets`' final reports total it per ticket and per
  role, reporting a missing field rather than a zero. pi: the same from its usage totals (`pi.appendUsage`, 1.8.0).
  This gives "`lead` runs every role on the session's model" the numbers it needs.

- **Skill descriptions keep their triggers inside the listing's cut.** The descriptions total 12,417 characters
  (about 3k tokens a turn), and Claude Code's skill listing cuts long ones: on 2026-12-11 about a dozen of this
  plugin's (`drain-tickets`, `init-repo`, `fix-ci`, `how`, `why`, `trunk-based`, …) were cut before or inside their
  "Use when" triggers. Planned: put the triggers first and within the length the listing keeps, check each with
  `/skill-doctor`, and set `disable-model-invocation` on skills only the user starts. The skill evals' trigger cases
  hold the result once they exist.

- **A cross-reference check for the skills.** Renames and removals are chased through the other skills by hand
  (`b26dae9`, `9063ef7`, `83cffa7`). Planned: a suite under `tests/` that `tests/run` picks up, failing when a
  backticked skill name resolves to no skill here or in a companion plugin the README lists, when "`<skill>`'s
  `<file>.md`" names no file, or when "`<skill>` step N" / "Role N" names no heading. Generic hyphenated words
  (`should-fix`, `ready-for-agent`) need an allowlist.

## Open issues

- **readme-sync's hook reads `docs/` only as link targets.** `hooks/readme-sync.py` matches a branch's files against
  the names in the root README, links included. So a change to a file only a `docs/` page names opens its pull request
  unchallenged (the skill's pre-PR walk covers `docs/` by hand), while every edit to a `docs/` page the README links is
  refused and answered with `README_SYNC=checked` once its pointer is checked, which risks the prefix becoming a
  reflex. Scanning `docs/*.md` too would refuse far more pull requests (an architecture map names most files), so it
  needs a narrower rule than the README's. Closes when the hook treats `docs/` by such a rule, or the skill says why
  it does not.

- **A handover in pi drops the session's name.** In Claude Code `hooks/context-handover.sh` carries the title across
  `/clear` (`note_title`, `retitle`), reading the old one from Claude Code's own process record. pi has no such record,
  and `pi/claude-hooks.ts` drops a hook's `sessionTitle`, so a name the user gave a pi session is gone after `/new`.
  Closes when `restore` learns the old name in pi and `pi/index.ts` passes a `sessionTitle` to `pi.setSessionName`.

- **An eval run's Bash cannot write to its workspace.** Under `claude plugin eval` 2.1.347 on Linux, with Bash
  granted, every write from Bash fails with "Read-only file system" (a plain `mv` as much as `git commit`), though
  the docs say writes are confined to the workspace, not refused there. So no behaviour case can grade a commit, a
  branch or a rename the run makes, and `evals/fixtures/git-repo.sh`'s repo-local identity, there so a run can
  commit, does nothing in a run (`tests/eval_cases_test.py`'s `test_run_can_commit_and_push` checks it outside one).
  Found by ticket 04 of `skill-evals`. Closes when a run's Bash can write the workspace, or the docs say it cannot
  and the fixture stops claiming otherwise.

- **`behaviour-readme-sync` passes without the plugin too.** Its run scores 1.00 in both arms (Δ 0): the model
  finds the branch's rename of `run-tests.sh` from git and fixes the README unaided, so the case cannot fail when
  `readme-sync` is broken or never fires. The `skill-evals` spec asks only for the with-plugin outcome, and the lead
  ruled so on review 05, F1. Open for the whole suite: whether a behaviour case must also tell its skill from the
  no-plugin baseline, as `tests/evals` already runs that arm. Closes when that is decided, and either the suite (or
  `tests/evals`) requires a positive Δ for a behaviour case and `behaviour-readme-sync` asks for something only the
  skill brings, or the README says a behaviour case grades only the outcome.

- **A release whose upload is cut off stays half published.** Review 13 (jenkinsfile-own-04), raised and not
  recorded: "any abort during publish (timeout, a manual abort, a lost agent) leaves a GitHub release missing assets
  for good, since `gh release create` makes the release and uploads in one step and `is_due` then says it exists
  (`scripts/release` :318-320, :343)." The template's `scripts/release` (`template/{% if gate != 'none' %}scripts{% endif %}/{% if release %}release{% endif %}`)
  is where it lives; ticket 04 only keeps the Jenkins Release stage from cutting publish short by its own timeout.
  Closes when publish creates the release as a draft and publishes it after the upload, or uploads missing assets
  with `gh release upload --clobber` when the release exists, so a rerun completes it.

- **An agent can reach the Jenkins checkout App's token, which auto-merge trusts.** Review 12 (jenkinsfile-own-03),
  S2: "Multibranch builds an origin pull request with that PR's own `Jenkinsfile`, so a PR can add
  `withCredentials([usernamePassword(credentialsId: '<id>', …)])` and get the same statuses-write installation token
  in its own build, with no merge needed. The checkout also hands that token to git on the `untrusted` node during
  every fetch, where a leftover process can capture it. … The README's Jenkins setup says nothing about either route,
  and the job's trust model (auto-merge trusts that App alone) assumes the agents cannot get its token." A token that
  posts as `jenkins_status_login` can forge the `pr-head` status that auto-merge, the `ci-cd` ruleset and Judged at PR
  trust. Closes when docs/ci.md's "Jenkins" names the job settings that close both routes, if they exist (for
  example, a Jenkinsfile read from a trusted source for pull requests, and a checkout credential with no status
  write, separate from the App Jenkins posts statuses with), or says plainly that the agents can reach that token,
  and the comments that call the App's status unforgeable by the agents say so too: `ci/judged-at-pr.sh`'s header and
  the Jenkinsfile's `PR_STATUS_CREATOR` (both qualified, pointing here) and `automerge.yml.jinja`'s header ("which the
  agents' own token cannot post as", true only while they cannot reach the App's).

- **A Jenkins build of main judged at PR still runs Install under `gate: python`.** Review 12 (jenkinsfile-own-03),
  F6: "`uv sync --frozen` runs, and can fail on an index outage, on exactly the builds the skip is for." The template
  Jenkinsfile's Judged at PR stage skips Change and Gate alone, as ticket 03 asked; Install stays because Release, which
  still runs on such a build, runs the repo's `scripts/package`, which may need the environment Install made. Closes
  when Install is skipped on a judged build where nothing after it needs it (no `release`), or when Release syncs
  what `scripts/package` needs itself.

- **A batch merged after its lead has gone leaves its tickets claimed.** Review 39, F1: "Nothing tells whoever
  merges later to resolve the tickets. … the drain finishes and the session ends, and the user merges PR #61 the next
  day. Tickets 01–04 stay `Status: claimed` for good." `lead.md`'s "Shipping a batch" resolves a merged batch's tickets
  only in a lead that is still running or resumed on that board after a `/clear`; in a repo without auto-merge,
  `drain-tickets` (step 4) ends with the pull request open. Then `open-tickets` lists the tickets as another session's
  work, a drain leaves out what they block, and their synced issues stay open. Closes when a check that runs without
  that lead (the SessionStart hook that already runs `trunk-cleanup.py`, say) resolves each ticket a merged batch pull
  request names, or when `drain-tickets`' report hands the user that step.

- **ticket-sync fails on a `gh` without `stateReason`.** `ISSUE_FIELDS` (`hooks/ticket-sync.py:114`) asks
  `gh issue list` and `gh issue view` (`:317`, `:321`) for `stateReason`, which gh 2.46.0 (Ubuntu 26.04's package)
  does not know, so every sync stops at "Unknown JSON field: \"stateReason\"" before it reads or writes anything. Seen
  on 2026-12-11, turning the sync on for this repo. Nothing tells a user which gh the sync needs: neither the
  `ticket-sync` skill nor the README names a version. The value is read at `:236` (an issue closed as not planned
  becomes `wontfix`, else `resolved`) and at `:657`/`:664` (a pushed `wontfix` closes its issue as not planned), against
  `STATE_REASONS` (`:105`), which spells reasons as GraphQL does (`NOT_PLANNED`); REST's `state_reason` spells them
  `not_planned`. A fallback that loses the reason is no fix: it rewrites every `wontfix` ticket to `resolved` on pull,
  and reopens and recloses its issue on every push. Closes when the sync reads the closing reason on an older gh
  without losing not-planned (`gh api`'s `state_reason`, mapped onto `STATE_REASONS`), or when the skill and the README
  name the oldest gh it supports and the error message says to upgrade.

- **A pi lead does not notice its package updated mid-run.** `lead.md`'s L2 checks before each launch that the
  installed agent-estate is the copy whose launch lines the lead follows, with `claude plugin list`; pi installs the
  package on its own, so `pi.md` skips the check, and a launch there can follow lines the version it loads has
  changed. Review 32, F2. Closes when `pi.md` names how pi reports its installed package's path and runs the same
  comparison.

- **The gate's opt-in lives in the tree the gated session controls.** A repo is gated only while
  `.scratch/reviews/` exists in its main checkout, so a `mv` or `rm -r` of that directory, which no hook refuses,
  turns the gate off for every push without a word; a chmod on it now refuses instead (review 29). Closes when the
  opt-in is a setting the session does not write (a git config key, as `agent.trunkBased` is) and the gate refuses
  a push from an opted-in repo whose records directory is gone. From review 29's audit, S6.

- **A Stakes line written as an ordered list item is no Stakes line.** Review 31, round 3, raised and not
  recorded: "A Stakes line written as an ordered list item (`1. Stakes: high (raised: y)`) does not start with the
  word Stakes as `(?:[^\w\n]|_)*stakes\b` reads it, so neither the gate nor the guard sees the raise." The gate's
  `stakes_blocks()` (`hooks/git/pre-push`) skips only non-word characters before the word, and a digit is not one,
  so a reviewer's raise written that way neither makes the audit due nor stays with the reviewer. Closes when a leading
  list marker, numbered or not, is skipped like a bullet, with a gate test for `1. Stakes: high`.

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

- **A batch's second integration leaves two records naming `<batch>-merge`.** Review 30, round 2, raised and not
  recorded: "after an integration folds and a later ticket folds by fast-forward, a later integration round sets
  that ticket's record's Branch line to `<batch>-merge` while the earlier batch record still says the same, so L3's
  `grep -l "^Branch: $BR$"` finds two records where it says 'the one'; the one with the new `## Round N` is meant,
  and the text does not say so." A lead that takes the first match launches the readers on a record whose head the
  integrator did not move, and they pass or fail the wrong round. Closes when the integration ticket's round names
  the record and L3 reads it from there rather than by grep, or I3 step 5 takes `Branch:` off the record it leaves.

- **The template's `release` has every pull request raise the version.** With `release`, CI fails a pull request
  that changes a released path without raising the version (README, Releases), so two open pull requests raise to
  the same one, and the one merged second fails the check on its updated head and waits for a raise past main's new
  version: one more push, CI run and, under `lead`, integration round per pull request overtaken. octoflow-ai, which
  works the same way, lost a day to it on agentbox0 (lead-1204) and plans to derive the version at release from a
  level each pull request declares in a change file of its own. Closes when the template's `release` works that way
  (`scripts/release` derives the version from the last release tag and the change files added since, stamped into
  the build rather than committed), or a decision recorded here that the race is acceptable for the template's repos.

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

- **`apply.py` writes a second `.gitignore` header when a gate gains an output.** Review 27, F5: "An existing own-gate
  repo already has `# What scripts/gate writes` above `quality.md`. On update, only `test-results*.xml` is missing, so
  it is appended under a second copy of the same header." `ensure_lines` in `init/apply.py` always writes its comment,
  now `# What scripts/gate may write`, above the lines it adds. Closes when it appends missing lines under an existing
  copy of its comment, and `tests/apply_test.py` covers an update that adds one line.

- **A linked worktree in which `apply.py` ran is never cleaned up automatically.** Review 42, round 2: "`.keep` is an
  ignored file, so `unsaved_work` (`plugins/agent-estate/hooks/trunk-cleanup.py`) counts it as work. After apply.py runs
  in a linked worktree, `git status --porcelain --ignored --untracked-files=all` there prints `!!
  .scratch/reviews/.keep`, so automatic cleanup keeps that worktree and its branch once merged." Nothing is lost; the
  worktree is removed by hand. Closes when `unsaved_work` passes over `.scratch/reviews/.keep`, with a test.

- **The trunk cleanup removes a linked worktree that has the default branch checked out.** `keep_reason`
  (`plugins/agent-estate/hooks/trunk-cleanup.py`) judges a worktree by its HEAD alone, and the default branch's is
  always merged once pushed (without a remote, always). So where the main checkout is on another branch and a linked
  worktree holds `main`, a clean one unused for a day is removed, seen with `--dry-run`. No commit is lost, as the
  branch stays; the worktree has to be added again. Closes when `keep_reason` keeps a worktree on `judge.default`, with
  a test for a repo with a remote and one without.
