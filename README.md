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
- **`plugins/agent-estate/`**: the Claude Code plugin for the half that is not per repo: skills, an agent and
  hooks; [docs/plugin.md](docs/plugin.md) lists them.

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

[docs/template.md](docs/template.md) says what an update merges and what it leaves alone.

## CI and auto-merge

[docs/ci.md](docs/ci.md) says what the `gate`, `ci`, `automerge`, `jenkinsfile` and `release` answers need set up
outside the repo: the `AUTOMERGE_TOKEN` secret, the `ci-cd` ruleset, the Jenkins job and the release credential.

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

Plugin skills are namespaced, as in `agent-estate:cross-review`.

## Installing it in pi

The repo is also a [pi](https://pi.dev) package: the root `package.json` loads the plugin's skills and
`plugins/agent-estate/pi/`, an extension that runs the hooks in `hooks/hooks.json` as Claude Code would (the header
of `pi/index.ts` maps pi's events onto Claude Code's). Once per machine:

```bash
pi install git:github.com/DavidSiegl/agent-estate
```

[docs/pi.md](docs/pi.md) lists what differs from Claude Code.

## Companion plugins

Some skills name skills from other plugins, which a plugin cannot declare as dependencies. Install them alongside
for the skills to work in full:

| Plugin | From | Used by |
|---|---|---|
| `plugin-dev` | `claude-plugins-official` (`/plugin install plugin-dev@claude-plugins-official`) | `automate-me` writes the skill with `plugin-dev:skill-development`, and says what to do without it |
| `mattpocock-skills` | `claude-plugins-official` (`/plugin install mattpocock-skills@claude-plugins-official`) | `automate-me` (`writing-for-agents`) and `make-pr-easy-to-review` (`pr`) run one, and say what to do without it; `fix-ci`, `spec-generic`, `ticket-generic` and `todo-ledger` only suggest one; `deep-modules`, `design-it-twice` and `scratch-issue-tracker` only mention them |

## Changing it

[docs/development.md](docs/development.md) covers testing a template change, tagging a release and running the
skill evals.

## License

MIT, in `LICENSE`. The skills `plugins/agent-estate/THIRD-PARTY-NOTICES.md` lists keep their own MIT notices.
