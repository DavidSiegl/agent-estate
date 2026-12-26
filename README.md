# agent-estate

An agent setup for git repos, kept in one place so it can be applied to a new repo and updated across all of
them. The answers that name something in your own infrastructure, the GitHub App Jenkins posts statuses as and the
Jenkins credential it releases with, have no defaults.

- **`copier.yml`, `template/`, `init/`**: a [Copier](https://copier.readthedocs.io/) template for the per-repo part:
  the issue tracker (`.scratch/` with optional ticket-sync, or GitHub Issues), the cross-review push gate, and, for a
  project in any language, a quality gate as `scripts/gate` (octoflow-gate for a uv Python project, else the repo's
  own), run by Jenkins or GitHub Actions, with optional auto-merge and releases (`scripts/release`). `init/apply.py`
  does what isn't a template file: `.gitignore`, the `CLAUDE.md` import and `AGENTS.md` pointer, `pyproject.toml`, git config, labels. Its
  docstring lists every step.
- **`plugins/agent-estate/`**: the Claude Code plugin for the half that is not per repo: the skills every coding
  session uses (cross-review with its security audit, security-audit for a whole repo, project-review for what to build next, lead with lead-status and drain-tickets, the `.scratch/` tracker and ticket-sync, spec- and ticket-generic, todo-ledger and todo-tickets,
  readme-sync, unslop, trunk-based, make-pr-easy-to-review, explain, how, why, fix-ci, automate-me, deep-modules, design-it-twice, external-edits, handover and more), the `init-repo` skill that runs the
  template, the `chore` agent in `agents/`, which takes fully specified work (run the tests, apply a given edit) on
  Sonnet instead of the session's model, and the hooks in `hooks/hooks.json`: the review gate's pre-push hook and the guard that keeps a push from
  skipping it, the guard that keeps a review record's verdict lines with the reviewer and the auditor and leaves the
  receipts the gate checks (`hooks/record-guard.py`'s docstring has the rule), ticket-sync, the cleanup of merged branches and worktrees in repos with `agent.trunkBased` set
  (`hooks/trunk-cleanup.py`'s docstring has the rule), the README check that refuses a pull request into `main` changing what the README names
  without the README (`hooks/readme-sync.py`'s docstring has the rule), the version check that refuses one changing
  a plugin without raising the `version` in its `.claude-plugin/plugin.json`, without which installs never load the
  change (`hooks/plugin-version.py`'s docstring has the rule; `.github/workflows/plugin-version.yml` runs the same
  check on every pull request into `main`, however it was opened), the guard that refuses a `pgrep -f` or `pkill -f`
  whose pattern the command's own text matches, which never stops matching (`hooks/pgrep-self-match.py`), and the
  context handover.
  `.claude-plugin/marketplace.json` makes this repo its marketplace, and `package.json` a pi package (below).

## Applying it to a repo

In a clean git repo:

```bash
uvx copier copy --trust gh:DavidSiegl/agent-estate .
```

Copier asks the questions in `copier.yml` and records the answers in `.copier-answers.yml`; commit that file.
`--trust` lets the template run `init/apply.py`.

## Updating

```bash
uvx copier update --trust              # move to the latest tagged release
uvx copier update --trust -d tracker=github   # change an answer
```

`copier update` renders from the template `_src_path` in `.copier-answers.yml` names, and `--trust` runs that
template's tasks on your machine: check that it is still `gh:DavidSiegl/agent-estate` (or your own checkout of it,
outside the repo) before you trust it, since any merged change can rewrite it, or add a template to the repo for it
to name.

`copier update` moves to the newest `vX.Y.Z` tag, not to `main`, so template work merged since the last release
reaches no repo until it is tagged (see "Changing the template"). `--vcs-ref=<sha or tag>` picks another commit;
for a sha past the newest tag, use it on a scratch copy and discard it, never commit the result: Copier records that
sha as a newer version than the tag, so the repo's next plain `copier update` refuses it as a downgrade until a later
tag exists.

The files Copier rendered (`docs/agents/*`, `scripts/gate`, `Jenkinsfile`) are three-way merged with local edits,
except the repo-owned ones, which Copier writes once and never again: the starter `scripts/gate` of `gate: own`,
and the `Jenkinsfile` of `jenkinsfile: own` (under "Jenkins" below). `apply.py` reruns
and is idempotent. `CLAUDE.md` only gains an `@docs/agents/README.md` import line, and `AGENTS.md`, for tools other
than Claude Code, a line telling them to read that file, so neither's own text is ever rewritten. An `AGENTS.md` that
is a symlink to `CLAUDE.md` is left alone.

A repo with auto-merge whose `ci-cd` ruleset was set before it required strict status checks needs
`init/github-rules.py` run again (below): auto-merge relies on GitHub refusing to merge a pull request that is
behind `main`, and without that two pull requests that pass at the same moment can both merge.

## CI and auto-merge

`gate` picks the quality gate: `python`, octoflow-gate, for a uv-managed Python project; `own`, a starter
`scripts/gate` whose header is the contract CI relies on (exit 0, 1 or 2 on a change since BASE), for the repo to fill
with its own checks in any language; or `none`, which also leaves out CI. The `python` gate depends on a third
party: its `scripts/gate` downloads a release of [DavidSiegl/octoflow-gate](https://github.com/DavidSiegl/octoflow-gate)
at a pinned version and checks its tarball against a pinned SHA-256, so it runs only what that release holds; choose
`own` to depend on nothing outside the repo. The release's `gate` is a Linux x86_64 binary and needs git 2.34 or later
and a glibc no older than its build machine's: 2.39 for the pinned 0.16.4 (Debian 13, Ubuntu 24.04). On an older
glibc, or another platform, `scripts/gate` exits 2, could not judge.

With `ci` set, pull requests run `scripts/gate` in CI; with `automerge`, `.github/workflows/automerge.yml` merges one
into `main` once CI passed on its head commit (the generated `docs/agents/README.md` says what holds one back). It
checks who reported the result itself, so it is safe before any ruleset exists. It merges with a repository secret,
`AUTOMERGE_TOKEN`: a fine-grained personal access token of the owner, limited to the repo, with Contents, Pull
requests and Workflows read and write (the header of the generated `automerge.yml` says why not the workflow's own
token). Until it is set, nothing merges:

```bash
gh secret set AUTOMERGE_TOKEN -R OWNER/NAME
```

GitHub runs the workflow from `main`'s copy (its header), so it merges nothing before `automerge.yml` is on `main`:
the pull request that first adds it is merged by hand, and one whose CI passed before then, or before the secret was
set, waits for a new CI result.

Once CI reports on pull requests, protect `main` with the `ci-cd` ruleset (needs a gh token with Administration:
write on the repo; the docstring says what it sets):

```bash
init/github-rules.py OWNER/NAME --check continuous-integration/jenkins/pr-head --app-id APP_ID   # Jenkins
init/github-rules.py OWNER/NAME --check gate --app-id 15368                                      # GitHub Actions
```

`--check` repeats when the ruleset should require more than one check.

APP_ID is the id of the GitHub App Jenkins posts statuses with, shown on the App's settings page; it must be the App
whose login is the `jenkins_status_login` answer. 15368 is GitHub Actions' own.

### Jenkins

`jenkinsfile` says who keeps the `Jenkinsfile`: `template` (the default), which each `copier update` rewrites with
the template's, merging your edits; or `own`, for a repo whose pipeline has moved past the template's: Copier writes
the template's file on the first render and never touches it again, as with `gate: own`. Add
`-d jenkinsfile=own` to an update to take a rendered one over. An owned Jenkinsfile still has to report
`continuous-integration/jenkins/pr-head` through the GitHub App whose login is `jenkins_status_login`, since
auto-merge and the `ci-cd` ruleset trust that status alone, and template improvements to the Jenkinsfile no longer
reach it: copy them over by hand. Nor do the answers rendered only into it: `jenkins_agent_label`,
`jenkins_notify_email`, `release` and `jenkins_release_credential` shape it on the first render alone, and an update
that changes one records the new value without touching the file. `jenkins_status_read_credential` is the same for
the Jenkinsfile's Judged at PR stage: set on an update, it renders `ci/judged-at-pr.sh` (below) but no stage that runs
it, so an owned Jenkinsfile calls the script itself if it wants the skip. With `release`, an owned Jenkinsfile takes on
running `scripts/release raised` on a pull request and `scripts/release publish` on `main` (below), as the
template's Version and Release stages do. The setup below is what the template's Jenkinsfile needs; an owned one needs
whatever its own stages use.

The generated `Jenkinsfile` expects, as octoflow-ai's does (its `docs/quality-gate.md`, "Jenkins setup", has the
reasons):

- a **Multibranch Pipeline** job on the repo, "Discover pull requests from origin" building the pull request's head,
  so the status is `pr-head`, and "Filter by name (with wildcards)" including only `main PR-*`, so a branch is built
  once, as its pull request. "Discover branches" set to exclude branches that are also filed as PRs does not do that
  alone: a branch's push reaches Jenkins before its pull request is opened, when there is no PR yet to exclude it, so
  it would start a branch build beside the pull request's;
- a **GitHub App credential** as the checkout credential, the App installed on the repo with Contents: read, Pull
  requests: read and Commit statuses: read and write. Its login is the `jenkins_status_login` answer, which has no
  default; auto-merge trusts statuses from that login only, and the ruleset's APP_ID must be the same App's, or
  nothing merges. Keep the credential in the job's folder store, not the global one;
- an **agent labelled `jenkins_agent_label`** (default `untrusted`) that holds nothing an agent should not have,
  restricted per node with the Job Restrictions plugin, with `git` and what `scripts/gate` needs on it (for
  `gate: python`: `uv`, `curl`, `shellcheck` and `actionlint`, and the platform the release's `gate` runs on, above),
  and also `gh` when `release` is on or `jenkins_status_read_credential` is set, the latter with GNU coreutils'
  `timeout` (it takes `--kill-after`).
- optionally, a **string credential** named by `jenkins_status_read_credential` (default empty), holding a GitHub
  token with Contents, Pull requests and Commit statuses all read on this repo. With it, a build of `main` first runs
  `ci/judged-at-pr.sh` with that token, and skips Change and Gate when the build of a pull request into `main`
  already passed `pr-head`, posted as `jenkins_status_login`, on a head with the same tree that contains the last
  commit `main` built successfully (the script's header has the rule). It tells that pull request's build by the
  `PR-<number>` job in the status's link, so Jenkins's root URL must be set. Whatever stops the script, the build runs
  the gate itself. The script is code the agents can change and runs on their agent, so the token must not be the
  job's GitHub App credential, nor any token that posts as `jenkins_status_login`: with one, they could forge the
  status auto-merge and this check trust. A token the agents already hold, or a fine-grained one limited to this repo
  that can only read, will do. Empty, every build of `main` runs the gate;
- the **JUnit** plugin, 1.51 or later for the `junit` step's options (`skipMarkingBuildUnstable` came in 1.51), which
  shows the JUnit reports `scripts/gate` leaves (the Jenkinsfile's `post` names them), and with `jenkins_notify_email`
  set, the **Email Extension** plugin and a working mail server in Jenkins's configuration: the job then mails that
  address when a build fails, is unstable or is aborted, and when one passes after it.

### Releases

With `release`, a merge into `main` whose version has no GitHub release yet is released as `v<version>` by
`scripts/release publish`, and CI's Version stage (Jenkins, or an owned Jenkinsfile's own check) or step (GitHub
Actions) fails a pull request into `main` that changes a released path without raising the version. The `ci-cd`
ruleset merges only a pull request up to date with `main`, and auto-merge updates one that is behind, so a pull
request overtaken by another that raised to the same version fails that check on its new head and is not merged.
The version is read from the first of `pyproject.toml`, `Cargo.toml`, `package.json` or `VERSION` that holds one.
`scripts/release`'s header is the rule: which file, which paths are exempt, and how versions compare.

On GitHub Actions, the Gate workflow's `package` and `publish` jobs release on each push to `main` that passes the
gate, with the workflow's own token, so they need no secret; a merge auto-merge makes with `AUTOMERGE_TOKEN` triggers
them. `package` runs `scripts/package` with a token that can only read, and only `publish`, which runs no build code,
can write. On Jenkins, the job needs:

- a **string credential** named by `jenkins_release_credential` (no default), holding a GitHub token that may
  create releases on the repo (Contents: read and write). It is bound on the same agent that builds the agents' pull
  requests, whose code can read it, so it must be a token the agents already hold; never one they should not have;
- optionally a repo-owned, executable **`scripts/package`** that builds what the release attaches and leaves it as
  plain files directly in `dist/release/`, on either CI. The Package stage or step runs it on a pull request that
  touches a released path, and the release again on `main` when the version is due, without the token, right before
  it publishes; without it the release has only GitHub's source archives;
- optionally a repo-owned **`.release-exempt`**: more paths whose changes reach no user, one git glob pathspec per
  line, beside the built-in docs, tests and CI.

## Installing the plugin

In `~/.claude/settings.json` (dotfiles keeps it there), so that every machine has it:

```json
{
  "extraKnownMarketplaces": {
    "agent-estate": { "source": { "source": "github", "repo": "DavidSiegl/agent-estate" }, "autoUpdate": true }
  },
  "enabledPlugins": { "agent-estate@agent-estate": true },
  "permissions": { "deny": ["Bash(gh pr merge:*)"] }
}
```

then `claude plugin install agent-estate@agent-estate` once per machine. Interactively, the same is
`/plugin marketplace add DavidSiegl/agent-estate` and `/plugin install agent-estate@agent-estate`.

A plugin's own settings may set only `agent` and `subagentStatusLine`, so two things stay with the user:

- **The `gh pr merge` deny rule**, above: in a repo with `automerge`, auto-merge merges pull requests, never an
  agent. (`core.hooksPath` for the review gate does not need the user's settings: `hooks/git-hooks-path.sh` sets
  it at session start through `$CLAUDE_ENV_FILE`, for the commands Claude runs only.)
- **The context handover's token count.** The status line must write the last response's input tokens to
  `$XDG_RUNTIME_DIR/claude-context-tokens-<session_id>`, or without that variable into a private
  `${TMPDIR:-/tmp}/claude-runtime-<uid>` (`hooks/context-handover.sh`'s header has the details);
  dotfiles' `statusline-command.sh` does. Without it the handover reminder never fires.

A handover keeps the session's title across `/clear`. From then on the title stays, also when you `/clear` to start
something unrelated; `/rename` changes it.

Plugin skills are namespaced, as in `agent-estate:cross-review`.

## Installing it in pi

The repo is also a [pi](https://pi.dev) package: the root `package.json` loads the plugin's skills and
`plugins/agent-estate/pi/`, an extension that runs the hooks in `hooks/hooks.json` as Claude Code would (the header
of `pi/index.ts` maps pi's events onto Claude Code's). Once per machine:

```bash
pi install git:github.com/DavidSiegl/agent-estate
```

What differs from Claude Code:

- The skills say what to do in pi where they use a tool only Claude Code has (`AskUserQuestion`, subagents,
  background tasks); `cross-review` and `lead` start their sessions with `pi -p`.
- `lead-status` covers a lead's runs under Claude Code only: pi's logs carry no times to estimate from.
- pi has no subagents, so no `chore` agent, and no permission rules, so neither the `gh pr merge` deny rule nor
  the reviewer's write scope has a counterpart there.
- The extension writes the context handover's token count itself; no status line is needed. `/new` is pi's
  `/clear`, and a handover does not carry the session's name across it, as it does in Claude Code.
- The extension replaces pi's `bash` tool with the same tool plus the variables the SessionStart hooks export
  (the review gate's `core.hooksPath`), so they reach the agent's commands and not your own `!` ones. Another
  extension that replaces `bash` too would cancel one of the two.
- Skills are not namespaced: `/skill:cross-review`. The mattpocock skills the table below names install the same
  way from `git:github.com/mattpocock/skills`.

## Companion plugins

Some skills name skills from other plugins, which a plugin cannot declare as dependencies. Install them alongside
for the skills to work in full:

| Plugin | From | Used by |
|---|---|---|
| `plugin-dev` | `claude-plugins-official` (`/plugin install plugin-dev@claude-plugins-official`) | `automate-me` writes the skill with `plugin-dev:skill-development`, and says what to do without it |
| `mattpocock-skills` | `claude-plugins-official` (`/plugin install mattpocock-skills@claude-plugins-official`) | `automate-me` (`writing-for-agents`) and `make-pr-easy-to-review` (`pr`) run one, and say what to do without it; `fix-ci`, `spec-generic`, `ticket-generic` and `todo-ledger` only suggest one; `deep-modules`, `design-it-twice` and `scratch-issue-tracker` only mention them |

## Changing the template

A change to a question goes in `copier.yml` and in the `init-repo` skill's table of answers. Before committing, try
a change on a scratch repo: `copier copy` with every combination it touches, then `copier update` on a repo created
from the previous commit.

`tests/run` runs every test suite in the repo, and `tests/lint-workflows` runs actionlint over the repo's workflows
and the ones the template renders for each combination of answers (it needs actionlint on PATH). The Tests workflow
runs both on every pull request into `main`, and `.github/workflows/automerge.yml`, the template's auto-merge
adapted to wait for both Tests and Plugin version, merges one once the check runs the ruleset requires passed on its
head and no other check run failed. It merges with the `AUTOMERGE_TOKEN` secret, as the template's does, and the
`ci-cd` ruleset here requires both checks:
`init/github-rules.py DavidSiegl/agent-estate --check plugin-version --check tests --app-id 15368`.

A merged change to `copier.yml`, `template/` or `init/` reaches repos only once it is in a release: a `vX.Y.Z` tag
on `main`, which `copier update` moves to. Tag when what has merged since the last tag is something you want every
repo to get on its next update. The number is the template's own and moves independently of the plugin's version in
`plugin.json`, which ships through the marketplace: raise X when an update needs the repo's owner to act (a question
renamed or removed, `init/github-rules.py` to run again), Y for a new question or file, Z for a fix.

```bash
git switch main && git pull && git tag -a vX.Y.Z -m vX.Y.Z && git push origin vX.Y.Z
```

## Changing a skill

Before merging a change to a skill, run `tests/evals`. It runs the cases in `plugins/agent-estate/evals/` with
`claude plugin eval`: trigger cases check that a prompt a user would type invokes the skill, behaviour cases that the
skill produces what it promises. Every skill the model may invoke has one trigger case, `trigger-<skill>`, and
`tests/run` fails when a new skill has none. It needs `claude`, logged in, and for the behaviour cases `bwrap` and
`socat`, which the eval's sandbox uses on Linux; `tests/evals --tag trigger` runs without those two. The runs spend your
own credential, so neither `tests/run` nor CI runs them; the script prints what each pass cost and where its report is,
under `plugins/agent-estate/evals/results/`, which is never committed. A behaviour case is a `case.yaml` whose scaffold
script sources `evals/fixtures/git-repo.sh`, which sets up the repo the skills expect: a bare origin, `origin/HEAD`, and
`.scratch/` ignored. In a run, Bash can read the repo but not write to it, so a case grades what the Write and Edit
tools leave, and a change the run would need git for is made by the scaffold. A change to the cases is a change to the
plugin, so it raises the plugin's version too.

## License

MIT, in `LICENSE`. The skills `plugins/agent-estate/THIRD-PARTY-NOTICES.md` lists keep their own MIT notices.
