---
name: trunk-based
description: Trunk-based development in a git repo. Branches live for hours, not days. They start from a fresh default branch, take in its new commits often, and merge back fast. Merged branches and worktrees are cleaned up, automatically in a repo that opts in. Related changes ship as one batch per pull request, pushed once, so CI builds once rather than per change. Use when starting, updating or finishing a branch; when deciding what goes in one pull request or when to push; when a session start reports branches off the default branch too long; when asked to clean up, prune or list stale branches or worktrees, or when `git worktree list` shows `prunable` entries or a branch is `[gone]` upstream; and with on, off or status to set automatic cleanup for the repo.
argument-hint: "[on | off | status | clean [repo | all]]"
---

# Trunk-based development

The default branch (`main` or `master`, whichever `origin/HEAD` names) is the
only long-lived branch. Everything else is a short detour from it. In a repo
without a remote it is the local `main` or `master`, whichever exists: read
`origin/<default>` below as that branch, and skip the fetches and pushes. Whether an
agent branches at all is `~/.claude/CLAUDE.md`'s rule (Git → Commit handling,
`agent.directToMain`). This skill covers what happens once it does.

## The branch lifecycle

1. **Start from the trunk as it is now.** Run `git fetch origin`, then branch
   from `origin/<default>`, not from a local default branch that may lag:
   `git switch -c <name> origin/<default>`, or
   `git worktree add <path> -b <name> origin/<default>`.
2. **One logical change per commit, one batch per branch.** A batch is what
   ships together in one pull request: a single change, or several small
   related ones, such as the tickets of one feature or fixes in one area, each
   in its own commit. Batch rather than open a pull request per change: CI
   builds every push to a pull request (and in some setups every pushed
   branch), and each merge sends every other open pull request through
   catching up and building again, so N pull requests cost several times the
   builds of one. Keep a batch small enough to review and merge the same day;
   bigger work splits into batches that each leave the default branch working
   and merge one at a time. Don't stack branches on unmerged branches, except
   `lead`'s ticket branches, which join their batch branch.
3. **Take in the trunk often**: before every push, and whenever you resume
   work on the branch. How depends on whether the branch is published:
   - Not pushed yet: `git rebase origin/<default>`.
   - Pushed: `git merge origin/<default>`. A rebase would rewrite what
     reviewers, CI and the review gate's records (they name commits) already
     saw. If the repo's history shows its pull requests catch up another way,
     follow the repo. `reconcile-prs` covers conflicts.
4. **Push once the batch is whole, and merge as soon as it is green.** Commit
   locally as you go; a push per commit is a build per commit. Open the pull
   request when the batch is whole, not when it is perfect, and after that
   push only what review or catching up needs, gathered into one push. Small
   follow-ups go in their own branch, batched with the next related work rather
   than opened alone.
5. **Clean up.** A merged branch and its worktree are deleted (below). Never
   reuse a merged branch for new work. Start again from step 1.

When a session start reports a branch as off the default branch too long,
deal with it before new work. If the branch is yours and unfinished, bring it
up to date (step 3) and finish or split it. If it is not yours, or its upstream
is gone without a merge, ask the user whether to finish it, hand it over or
drop it. Only the user decides to delete unmerged work.

Sessions working in one repo at the same time do not push to each other's
branches or pull requests. With auto-merge, a pull request can merge between
two sessions' pushes, and each session's review records name only its own
commits. When several sessions' work should ship as one pull request, run it
through `lead`, which builds the tickets in parallel and batches them onto one
branch.

## Cleanup

`${CLAUDE_PLUGIN_ROOT}/hooks/trunk-cleanup.py` removes merged worktrees and
branches and reports the branches that lag. Its docstring is the rule for what
counts as merged and what keeps a worktree: unsaved work, a live process or a
recent session, a lock, or being a tool's own. Everything it removes is
provably on `origin/<default>` already, or is the head of a merged pull
request. In a repo without a remote, it is on the local default branch; with
both a `main` and a `master` there, or neither, nothing is removed.

### Automatic, per repo

Setting `agent.trunkBased` in the repo's local git config makes the plugin's
SessionStart hook run the cleanup at every session start and resume. It
removes without asking and puts its report in the session's context. Like
`agent.directToMain`, it covers every worktree of the repo and is never
committed.

An ignored file counts as unsaved work unless it lies in a folder that builds
are known to recreate (`node_modules`, `target` and the like). When the report
keeps worktrees over a folder that the repo's own build or import step
recreates, offer to name it, and set it only on the user's yes, since what
lies below it is then deleted with a merged worktree:
`git config --local --add agent.regenerable <path from the repo's root>`, once
per folder. It holds for runs on demand too. The docstring says which values
are refused.

The skill's argument (`$ARGUMENTS`) sets it for the repo at the current
directory (`git rev-parse --show-toplevel`; outside a repo, say so and stop):

- `on`: `git config --local agent.trunkBased true`, then run the cleanup once
  (below) so the user sees what it does.
- `off`: `git config --local --unset agent.trunkBased`. Exit status 5 means it
  was already unset.
- `status`: `git config --local --get agent.trunkBased`. Exit status 1 means
  off.

Report the repo's path and the state now in one line.

### On demand

With `clean`, no argument, or a request to clean up, scope the run to one of
these: the repo at the current directory, a repo the user names, or with `all`
every git repo directly under `~/GitHub`.

- In a repo with `agent.trunkBased` on, run
  `${CLAUDE_PLUGIN_ROOT}/hooks/trunk-cleanup.py <repo>` and relay its report.
- In any other repo, the user approves removals. Run it with `--dry-run`
  first and show what it would remove and what it keeps, and why. Then ask
  with AskUserQuestion, with "remove all of these" as the first option (pi has no question tool: there, list the same options numbered, end the turn and wait for the answer). Run it
  without `--dry-run` only on a yes. For a subset, remove each approved item by
  hand: `git worktree remove <path>`, then `git branch -d <branch>`. Use
  `git branch -D` only for a branch the dry run listed, because `-d` checks
  against the current HEAD and refuses a branch that was squash-merged.

What it keeps stays kept. Never reach for `git worktree remove --force` or
`git branch -D` on an item it kept. Its reason says what would free the item:
commit or discard the file, push the branch, wait for the session, or ask the
tool that owns it. Delete remote branches only when the user asks. A merged
pull request's branch is usually gone already. Leave the transcripts under
`~/.claude/projects/` alone.
