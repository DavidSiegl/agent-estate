---
name: fix-ci
description: Find failing PR checks, inspect logs or external check links, and apply focused fixes. Use when a pull request's or branch's checks fail, and when asked to fix CI or make the build green.
---

# Fix CI

## Trigger

Branch or PR CI is failing and needs a fast, iterative path to green checks.

## Workflow

1. Resolve the active PR and inspect `gh pr checks --json name,bucket,state,workflow,link`.
2. Inspect failed jobs and extract the first actionable error. Use GitHub Actions logs when available; for a Jenkins check, fetch its log yourself (see "Jenkins logs" below); otherwise use the check link to identify the failing command or service. When the error does not point at its cause, find it with the **mattpocock-skills:diagnosing-bugs** skill.
3. Fix the cause, not the symptom.
4. Push (in a repo with `.scratch/reviews/`, after a **cross-review** round passes the fix, or the push gate refuses it), re-check the PR check set, and repeat until green.

## Jenkins logs

A Jenkins check's `link` is its build's URL plus `display/redirect`
(`http://<host>/job/<folder>/job/<repo>/job/PR-<n>/<build>/display/redirect`);
the build is that URL without `display/redirect`. Jenkins usually refuses
anonymous reads (403), so use an API token when one is available:

- `JENKINS_USER_ID` and `JENKINS_API_TOKEN` in the environment (the names the
  Jenkins CLI reads), else
- `~/.config/jenkins-token`, one line `<user>:<api token>`, mode 600.

Read the credentials from where they are into curl's config on a file
descriptor, so the token never appears in a command line, the output or a
file of yours, and save the log to the scratchpad rather than the terminal,
since a log runs to thousands of lines:

```bash
BUILD=<the check's link without display/redirect>
AUTH=$( [ -n "$JENKINS_API_TOKEN" ] && printf '%s:%s' "$JENKINS_USER_ID" "$JENKINS_API_TOKEN" \
        || cat ~/.config/jenkins-token ) || exit 1
jenkins() { curl -sSf -K <(printf 'user = "%s"\n' "$AUTH") "$BUILD$1"; }
jenkins wfapi/describe | jq -r '.stages[] | "\(.status) \(.name)"'   # the stages, in order
jenkins consoleText > "$SCRATCH/build.log" || exit 1
```

The first stage that is `FAILED` or `UNSTABLE` holds the error; later stages
fail only because it did. Its part of the log starts at the line ending
`[Pipeline] { (<stage name>)` and ends at the next such line: read that part,
and the first error in it is the one to fix. Without `wfapi` (a Jenkins
without the Pipeline Stage View plugin returns 404), find the same markers in
the log and take the last stage before `Finished: FAILURE`.

Only read: `GET` on `consoleText`, `api/json` and `wfapi/`. Starting,
replaying or aborting a build changes shared state; ask the user first. When
no token is available, or Jenkins refuses it (401, 403), say which of the two
places above to fill and with what, and ask the user for the failing stage's
log in the meantime.

## Guardrails

- Fix one actionable failure at a time.
- Keep `gh pr checks` as the source of truth for overall PR CI state.

## Output

- Primary failing job and root error
- Fixes applied in iteration order
- Current CI status and next action
