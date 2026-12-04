# Security audit — <repo>, YYYY-MM-DD

Repo: <repo>
Head: <sha audited>
Uncommitted: <paths git status listed, or "none">
Opened: YYYY-MM-DD
Previous: <path of the last report under .scratch/security-audits/, or "none">
Auditor: <not yet audited>
Audit: requested

## Known

<tickets under .scratch/security-audits/issues/ not resolved, one path per line,
wontfix ones marked "(wontfix)", or "none">

## Threat model

<the auditor's: what the repo is and how it runs; each attacker, what they
control, and what is theirs to read or change by design; what is out of scope>

## Checks

<the auditor's: each check in cross-review's "Security audit", step 2, and the
two whole-repo checks, with applied or not and why>

## Findings

### S1 — <one-line defect>

Severity: <blocking / should-fix / nit>
File: <path>:<line>
Pass: security-audit
Failure: <who the attacker is, what they control, what they gain; a secret by
commit, path and kind, never its value>
Fix: <one line, or "unclear: <what is unknown>">
Ticket: <written by the session that launched the audit>

## Not audited

<paths or components left out, and why: vendored, generated, needs a host>
