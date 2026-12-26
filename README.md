# agent-estate

An agent setup for git repos, kept in one place so it can be applied to a new repo and updated across all of
them. It has two parts:

- **A [Copier](https://copier.readthedocs.io/) template** (`copier.yml`, `template/`, `init/`) for what each repo
  holds: the issue tracker (`.scratch/` with optional ticket-sync, or GitHub Issues), the cross-review push gate, and a
  quality gate in any language, run by Jenkins or GitHub Actions, with optional auto-merge and releases.
- **A Claude Code plugin** (`plugins/agent-estate/`) for what every session uses: skills, an agent and hooks.
  [docs/plugin.md](docs/plugin.md) lists them.

## Applying it to a repo

In a clean git repo:

```bash
uvx copier copy --trust gh:DavidSiegl/agent-estate .
```

Copier asks the questions in `copier.yml` and records the answers in `.copier-answers.yml`; commit that file.
`--trust` lets the template run `init/apply.py`, whose docstring lists what it changes besides the template's files.
The answers that name something in your own infrastructure, the GitHub App Jenkins posts statuses as and the Jenkins
credential it releases with, have no defaults.

## Updating

```bash
uvx copier update --trust              # move to the latest tagged release
uvx copier update --trust -d tracker=github   # change an answer
```

`copier update` renders from the template `_src_path` in `.copier-answers.yml` names, and `--trust` runs that
template's tasks on your machine: check that it is still `gh:DavidSiegl/agent-estate` (or your own checkout of it,
outside the repo) before you trust it, since any merged change can rewrite it, or add a template to the repo for it
to name.

An update moves to the newest `vX.Y.Z` tag, not to `main`. [docs/template.md](docs/template.md) says what it merges
and what it leaves alone, and when a repo with auto-merge must run `init/github-rules.py` again.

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
  agent.
- **The context handover's token count.** The status line must write the last response's input tokens to
  `$XDG_RUNTIME_DIR/claude-context-tokens-<session_id>`, or without that variable into a private
  `${TMPDIR:-/tmp}/claude-runtime-<uid>` (`hooks/context-handover.sh`'s header has the details);
  dotfiles' `statusline-command.sh` does. Without it the handover reminder never fires.

A handover keeps the session's title across `/clear`. From then on the title stays, also when you `/clear` to start
something unrelated; `/rename` changes it.

Plugin skills are namespaced, as in `agent-estate:cross-review`.

## Installing it in pi

The repo is also a [pi](https://pi.dev) package, with the plugin's skills and an extension that runs its hooks.
Once per machine:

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
