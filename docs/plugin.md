# What the plugin holds

The skills, agent and hooks of `plugins/agent-estate/`, for someone who wants to know what installing it brings.
Installing it is in the [README](../README.md#installing-the-plugin). Paths are under `plugins/agent-estate/` unless
they start at the repo root.

## Skills

The skills every coding session uses: cross-review with its security audit, security-audit for a whole repo,
project-review for what to build next, lead with lead-status and drain-tickets, the `.scratch/` tracker and
ticket-sync, spec- and ticket-generic, todo-ledger and todo-tickets, readme-sync, unslop, trunk-based,
make-pr-easy-to-review, explain, how, why, fix-ci, automate-me, deep-modules, design-it-twice, external-edits,
handover and more. The `init-repo` skill runs the template.

## Agent

The `chore` agent in `agents/` takes fully specified work (run the tests, apply a given edit) on Sonnet instead of
the session's model.

## Hooks

`hooks/hooks.json` registers:

- the review gate's pre-push hook, and the guard that keeps a push from skipping it;
- the guard that keeps a review record's verdict lines with the reviewer and the auditor, and leaves the receipts the
  gate checks (`hooks/record-guard.py`'s docstring has the rule);
- ticket-sync;
- the cleanup of merged branches and worktrees in repos with `agent.trunkBased` set (`hooks/trunk-cleanup.py`'s
  docstring has the rule);
- the README check that refuses a pull request into `main` changing what the README names without the README
  (`hooks/readme-sync.py`'s docstring has the rule);
- the version check that refuses one changing a plugin without raising the `version` in its
  `.claude-plugin/plugin.json`, without which installs never load the change (`hooks/plugin-version.py`'s docstring has
  the rule; the repo root's `.github/workflows/plugin-version.yml` runs the same check on every pull request into
  `main`, however it was opened);
- the guard that refuses a `pgrep -f` or `pkill -f` whose pattern the command's own text matches, which never stops
  matching (`hooks/pgrep-self-match.py`);
- the context handover.

The review gate's `core.hooksPath` does not need the user's settings: `hooks/git-hooks-path.sh` sets it at session
start through `$CLAUDE_ENV_FILE`, for the commands Claude runs only.

## Distribution

The repo root's `.claude-plugin/marketplace.json` makes this repo its marketplace, and its `package.json` a pi
package ([pi.md](pi.md)).
