---
name: project-review
description: Review a project as a whole — what it is for, where it stands, how it compares with similar tools — and research and rank the features worth adding, into a dated report under `.scratch/project-reviews/` whose chosen proposals go on to `spec-generic` or `TODO.md`. Use when asked to review a project or repo overall, to find what is missing from it, to suggest or brainstorm features, or for a roadmap. Distinct from `/code-review` and `cross-review` (a diff's bugs), `security-audit` (vulnerabilities) and `todo-tickets` (triaging entries already written down).
---

# Project review and feature scouting

A feature is worth proposing when someone the project serves would use it, the
evidence for that can be pointed at, and it earns its cost: it removes more work
or complexity for its users than it adds to the code. This skill finds such
features from three sources — the project's own state, its history of friction,
and the landscape outside it — and leaves the choice of which to build to the
user. You survey, research, ground and rank; you do not build.

## 1 — Scope

The repo is the argument, else the current one. Read its `README`, `CLAUDE.md` /
`AGENTS.md`, `TODO.md` and package manifests for what it is and whom it serves.

The report lives at `.scratch/project-reviews/<YYYY-MM-DD>.md` (`-2`, `-3`, … when
the day has one) in the main checkout, beside the tracker
(`scratch-issue-tracker`). Without an ignored `.scratch/`, write it to your
scratchpad and tell the user that the next review will not see this one's
decisions.

Collect the **known** set — what a proposal must not repeat:

- every open entry in `TODO.md` and every open ticket (`open-tickets` step 1
  finds them);
- every proposal an earlier report under `.scratch/project-reviews/` marks
  `declined`, with its reason.

Then settle the **direction**. If the user named a goal, audience or area, that
is it. Otherwise, when the README does not say whom the project serves and what
it should get better at, ask in one `AskUserQuestion` (pi has no question tool:
there, list the options numbered, end the turn and wait for the answer), with
readings drawn from the repo as options. Every candidate in step 4 is judged
against this direction.

Done when the report is copied from `templates/report.md` with its header, the
direction and `## Known` filled in.

## 2 — Survey the project

Write `## Where it stands`: what the project does, its parts and how they fit,
and for each part its health — tests, CI, docs, open issues — each claim cited at
`file:line` or by command output. Then the **friction** the history shows, which
is where users and maintainers already pay:

- `git log` over the last months: paths changed again and again, fixes to the
  same area, reverts;
- `TODO`, `FIXME` and `XXX` comments, workarounds, and steps the README makes a
  human do by hand;
- issues and pull requests on the forge, when it has them (`gh issue list`,
  `gh pr list --state all`).

Fan out on a large repo: one `Explore` agent per part, given the part's paths and
asked for its purpose, entry points, gaps and friction with `file:line`. pi has no
subagents; there run them as concurrent `pi -p --no-session` runs, as `how`
describes. Their answers are leads: confirm what you cite against the file.

Done when every part of the repo has a health line and the friction list names a
source for each item.

## 3 — Research the landscape

Write `## Landscape`: what the project's users get elsewhere. Search the web
(`WebSearch`, and the `web-fetch` agent for a page) for:

- **peers**: projects that solve the same problem, and the features their users
  value — their READMEs, changelogs, most-upvoted issues;
- **upstream**: what the project's main dependencies, platform or protocol added
  recently that it does not use yet;
- **practice**: conventions the project's kind of tool is now expected to follow
  (a config format, an accessibility or packaging standard, an integration).

Search by the problem and the kind of tool, never by the project's own name,
paths, hosts or code, unless the project is public: a query sends its words to an
outside service. A private project's name stays out of every query.

Each entry carries its source URL and the date read. A claim you could not source
stays out.

Done when each of the three bullets has entries or a line saying what was searched
and found nothing.

## 4 — Find and weigh candidates

Draw candidates from every section so far: a gap in `## Where it stands`, a
friction item, a peer's feature, an upstream capability. Then filter each:

| Drop it when | Why |
|---|---|
| it is in `## Known` | name that entry beside it instead |
| it serves no one the direction names | it is someone else's project |
| it adds a mode, flag or layer and you cannot name the work it removes | it does not earn its place |
| its only evidence is "peers have it" | copying is not a reason; find the user it helps |

For each survivor write, in the template's shape: what it is, who gains and how
(the work it removes), the evidence (`file:line` or URL), the cost (S/M/L, and
the parts it touches), the risk, and what it would replace. Ground cost by reading
the code it would change. A feature whose right shape is unclear gets
`design-it-twice` before it is costed, not after.

Rank by value against cost, best first, and keep at most ten in `## Proposals`;
the rest go under `## Considered` with the one-line reason each lost.

Done when every candidate is a proposal, a `## Considered` line, or a drop with
its reason, and every proposal cites evidence.

## 5 — Decide with the user

Show the proposals as a table (rank, title, who gains, cost, evidence) and the
three or four most telling lines of `## Where it stands`. Then ask, with
`AskUserQuestion` and `multiSelect`, which to pursue — at most four options a
question, so put the rest in a second question or under "Other". For each
proposal the user leaves, ask whether it is `declined` (it is not wanted; a
later review will not propose it again) or `later` (proposable again).

Record each answer on its proposal's `Decision:` line, with the user's reason
for a decline.

Done when every proposal's `Decision:` line is filled.

## 6 — Hand on what was chosen

Each chosen proposal goes where its size puts it:

- **A feature that needs a spec** — more than one ticket, or open questions:
  offer to start `spec-generic` with the proposal as its request. One at a time;
  each spec is its own interview.
- **A small, settled change** — goes into `TODO.md`'s `Planned features` by
  `todo-ledger`, with the evidence, and is committed on its own in the repo's
  style. `todo-tickets` takes it from there when the user wants a ticket.

Write the destination on its `Decision:` line (`spec: <slug>`, `TODO.md`).

## Before finishing

- Every claim in the report cites a `file:line`, a command or a URL.
- No query named a private project.
- No proposal repeats an entry in `## Known`.
- Every proposal has a `Decision:` line, and each chosen one names where it went.
- Give the user the report's path, the chosen proposals and where each went.
