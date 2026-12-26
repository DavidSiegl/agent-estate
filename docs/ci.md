# CI, auto-merge and releases

What the `gate`, `ci`, `automerge`, `jenkinsfile` and `release` answers render, and the setup each needs outside
the repo: secrets, the `ci-cd` ruleset, the Jenkins job. Applying the template is in the
[README](../README.md#applying-it-to-a-repo).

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

## Jenkins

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

## Releases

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
