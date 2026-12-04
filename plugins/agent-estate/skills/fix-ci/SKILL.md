---
name: fix-ci
description: Find failing PR checks, inspect logs or external check links, and apply focused fixes. Use when a pull request's or branch's checks fail, when asked to fix CI or make the build green, and from `babysit` when a check fails.
---

# Fix CI

## Trigger

Branch or PR CI is failing and needs a fast, iterative path to green checks.

## Workflow

1. Resolve the active PR and inspect `gh pr checks --json name,bucket,state,workflow,link`.
2. Inspect failed jobs and extract the first actionable error. Use GitHub Actions logs when available; otherwise use the check link to identify the failing command or service. When the error does not point at its cause, find it with the **mattpocock-skills:diagnosing-bugs** skill.
3. Fix the cause, not the symptom.
4. Push (in a repo with `.scratch/reviews/`, after a **cross-review** round passes the fix, or the push gate refuses it), re-check the PR check set, and repeat until green.

## Guardrails

- Fix one actionable failure at a time.
- Keep `gh pr checks` as the source of truth for overall PR CI state.

## Output

- Primary failing job and root error
- Fixes applied in iteration order
- Current CI status and next action
