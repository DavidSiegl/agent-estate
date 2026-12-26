---
name: readme-sync
description: Use when the readme-sync hook refuses a pull request, when a change renames, adds or removes a file, command, option or step the README describes, when asked to check, update, slim or trim a README or move its detail into docs/, and before a branch merges. Keeps the README true and, unasked, limited to what end users need, moving the rest into docs/.
---

# Keeping the README true

A README is read before the code and trusted more than it deserves: a command that
no longer works, a path that moved, a list missing its newest entry all cost the next
reader more than no README would. It drifts one change at a time, so it is checked once
per pull request, before the change reaches the default branch.

It also grows one change at a time: each pull request adds a paragraph its author found
important, until the install steps sit below a page of internals. So the same check asks
whether each passage belongs in the README at all, or in `docs/`.

## What belongs in the README

The README is for someone deciding whether to use the project and then using it. It holds,
in about this order:

- **What it is and why**: a paragraph, the main idea in a short list or one diagram.
- **What it needs**: platforms, tools and versions a user must install first.
- **How to install it.**
- **How to run it**: the common cases, as commands a user can copy, and the settings a
  user is expected to set. A full reference of every flag or key moves to `docs/` once it
  outgrows a short table; the README keeps the common ones and links the rest.
- **Where to go next**: one line linking the files under `docs/`.
- **Licence.**

The test for any other passage: would a user who only installs and runs the project miss
it? If not, it goes to `docs/`. That covers how the project works inside, why it was built
that way, rare failures and recovering from them, the full option reference, development
setup, tests and the release process, the roadmap and release notes.

## Where the rest goes: `docs/`

Follow the repo's own `docs/` layout where it has one. Where it has none, use this one,
creating a file only when there is text to put in it:

- **`docs/architecture.md`**: a map of the code for someone about to change it. It names
  code by symbol, not by line, so it stays true as lines move.
- **`docs/design.md`**: how and why behaviours work as they do (resuming, failure
  handling, remote runs), one `##` section per behaviour, so the README can link
  `docs/design.md#resuming-a-run`.
- **`docs/<subsystem>.md`**: a subsystem with enough to say for a file of its own, named
  after it (`docs/quality-gate.md`).
- **`docs/development.md`**: building, testing and releasing the project, for its
  contributors.
- **`docs/roadmap.md`**, **`docs/adr/NNNN-<slug>.md`** for decision records and
  **`docs/releases/v<version>.md`** for release notes, where the repo keeps those.

Leave `docs/agents/` alone: the agent-estate template writes it, and `copier update`
rewrites it.

Each file opens with a sentence saying what it covers and for whom, and links back to the
README for installing and running. The README points at it where the detail was: one
sentence and a link to the section, such as "[Resuming a run](docs/design.md#resuming-a-run)
covers what survives a crash."

## Slimming a README

In a repo of the user's or their team's, do it without being asked, whenever this skill runs
and a whole section of the README, or several passages across it, fail the test above. A lone
paragraph that fails is simply moved with the change at hand. Tell the user what moved where;
do not ask first.

Do not slim unasked, but say in a line that the README has outgrown the test, when:

- the repo is someone else's that the user only contributes to (a fork's upstream, a
  third-party project);
- an open pull request or an unmerged branch already slims the README;
- the user has turned a slimming down: the repo's `CLAUDE.md` or `AGENTS.md` says the README
  stays as it is, or they closed such a pull request because they did not want it. When they
  turn one down, offer to add that line;
- you are a subagent or a dispatched implementer whose task is not to slim it. Say it to the
  session that started you.

Where the slimming lands depends on what you were doing, since a docs move inside an unrelated
pull request buries that pull request's own change:

- **The README is the task**, a ticket's included (asked to check, update or slim it): with
  that work.
- **The branch is about something else and leaves the README alone**: finish that branch's own
  README check first, then slim in a separate worktree, on a branch of its own cut from the
  default branch, with its own pull request (straight on the default branch where the repo
  works that way).
- **The branch is about something else and changes the README**: slim the same way once that
  branch has merged, since before that the move would carry the text it has just corrected.
  When it will not merge in this session, record the slimming in `TODO.md`.
- **The README has uncommitted edits that are not yours**: slim in a separate worktree from
  the committed text, leave those edits alone, and tell the user which `docs/` file each
  now belongs in.

Otherwise record it in `TODO.md` only when it is due and cannot be done now, with the reason.

1. **Sort every section and paragraph** into stays, moves (and to which file), or goes
   (no longer true; check it as below).
2. **Move the text as it is**, so the move can be reviewed as a move. Fix what moving
   breaks: relative links and image paths (`docs/logo.svg` becomes `logo.svg`, `src/x.py`
   becomes `../src/x.py`), and every link to an anchor that moved. Grep the repo, code
   comments and help texts included, for `README` and for the moved headings.
3. **Leave a pointer** in the README where each moved block was, as above, and delete the
   moved text from it: one home per fact.
4. **Commit the move on its own**, before any rewording, so the diff of the rewording is
   readable.

Leave alone what a tool writes into the README: generated sections and badges a workflow
updates.

## The hook

`hooks/readme-sync.py` (PreToolUse on Bash) refuses a `gh pr create` into the default
branch when the branch changes a file the root README names, or adds or deletes a file
under a directory it names, and leaves the README unchanged. Its docstring has the exact
rule. The refusal lists each file and the name it matched.

It only says where to look; whether the README still holds is your call:

- **Something no longer holds** → fix the README, commit and push it, open the pull
  request again.
- **All of it still holds** → rerun the same command with `README_SYNC=checked` in front.
  Only after reading the passages: the prefix says you did.

A link counts as naming its target, so a README that points into `docs/` gets this
refusal for every pull request that edits a linked page. There the check is short: the
linked section and its anchor still exist, and the pointer's sentence still says what the
section covers. If both hold, the README needs no change.

It does not see a change the README describes in words without naming a file — a new
option, a changed default, a dropped step. That part is yours whenever you change
behaviour a user drives.

## What to check

For each passage that mentions what the change touched:

- **Commands and code blocks still work** as written: flags, arguments, file names,
  defaults. Run them when it is cheap and safe; otherwise read the code that parses them.
- **Paths exist** where the README says. After a move or rename, grep the README (and
  other docs) for the old name.
- **Lists are complete.** A README that lists a directory's contents (skills, hooks,
  scripts, questions) gains or loses an entry with the directory. A list that says "and
  more" need not be exhaustive, but must not name what is gone.
- **Described behaviour is still the behaviour**: what a tool does, what it refuses,
  what it needs installed or configured.

## How to fix it

- **Match the README's existing voice.** One sentence where its neighbours have one
  sentence; no new section for what fits an existing one.
- **Put new detail in `docs/`**, not the README: a change that needs explaining beyond
  what a user does with it gets its explanation in the matching `docs/` file and, if users
  need to know it exists, a one-line pointer in the README.
- **Point, don't restate.** Where the detail lives in a docstring, a script's header or
  a generated doc, the README names that place ("its docstring lists every step")
  rather than copying it, so there is one home to keep true.
- **Delete what is gone.** No "removed in …" notes; the history is in git.
- **Land it with the change**: on the same branch, so the pull request carries both.

## Before opening a pull request

Walk the branch's diff once against the whole README, not just the passages the hook
points at: commands in the setup and usage sections, and every list of contents. Then do
the same for the `docs/` files on what the change touched: the hook reads only the root
README, so a file only a `docs/` page names is yours alone to keep true. Check too that the branch
added nothing to the README that belongs in `docs/`. Doing it before `gh pr create` saves
the refusal where the README needed a change.
