# Security audit — the auditor

Part of `cross-review`; `SKILL.md` beside this file has the record, stakes,
when an audit is due, dispositions and rounds.

**As the auditor** (`/cross-review audit <record>`), read the record, its
tickets and `git diff <Base>..<HEAD>` (in a later round whose previous `Audit:`
line names a sha, the range `SKILL.md`'s Rounds gives), and nothing about why
the change was made:

1. Check `Base` resolves and that `HEAD` is the branch head you are about to audit,
   and note it in your section. Leave `Head:` and `Verdict:` as they are: they
   are the reviewer's, which may be running beside you, and the hook refuses
   you any change to them.
2. Walk the diff for each of these that it touches, and say in the
   `## Security audit` section which applied and which did not:
   - untrusted input (a request, a file, an issue body, an environment value)
     reaching a shell, query, path, template, deserializer or eval;
   - an authentication or authorization check added, moved, loosened or removed;
   - secrets: committed, logged, put in an environment a less trusted process
     reads, or given a wider scope than the job needs;
   - permissions and exposure: file modes, privileged or root containers, a port
     or listener opened, a firewall or network rule changed;
   - supply chain: a new dependency, an action or image not pinned to a digest,
     a download run without a checksum;
   - TLS or signature verification turned off, weak crypto, a security check
     that now fails open.
3. Confirm each finding against the file. Record it under `## Security audit`
   as `S1`, `S2`, … in the findings' shape (severity, `file:line`, `Pass:
   security-audit`, `Disposition: open`), where `Failure:` names who the
   attacker is, what they control, and what they gain.
4. Set `Audit:` to `findings`, `pass` or `blocked`, followed by the sha audited,
   with the Edit or Write tool, as the reviewer writes its verdict (`review.md` step 5).
   The rest of the record — `Head:`, `Verdict:`, `Passes:` and the `Round N`
   findings — is the reviewer's.

The auditor is read-only, exactly as the reviewer is. Severity follows the same
scale: a hole an attacker in the spec's threat model can reach is `blocking`,
one needing access they should not have is `should-fix`, hardening is `nit`.
