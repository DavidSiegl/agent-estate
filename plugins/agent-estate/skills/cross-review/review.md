# Role 2 — review (a separate session)

Part of `cross-review`; `SKILL.md` beside this file has the record, stakes,
dispositions and rounds.

As the reviewer, you did not write this code and you must not go looking for
the reasoning behind it: read the record, the ticket it names, and the diff.
Nothing else, but the record's receipts file in a later round, for the
previous Head (`SKILL.md`'s Rounds). The `Audit:` line and the `## Security audit` section are the
auditor's.

1. Verify the record's `Base` still resolves and that `HEAD` is what you are
   about to review. Note both in the round's section. If `Head:` names a sha
   or `Verdict:` reads anything but `requested` (a later round, a record
   reviewed before receipts, one another session half set back), first set
   `Head:` back to `<under review>` and `Verdict:` to `requested`, in one edit: the
   hook lets a verdict be written only over that form, so no sha stands
   beside a verdict given for another.
2. Run the passes the diff earns, at the depth `Stakes:` gives (`SKILL.md`'s
   Stakes table; in a later round, its Rounds). Run
   `/code-review <level> <Base>..<HEAD sha>`, plus the spec conformance pass
   below when the record names a ticket. pi has neither: there, load the
   `code-review` skill (mattpocock-skills) with `<Base>` as its fixed point; its
   Spec axis is the conformance pass. Give it the range, both ends as shas: a
   lone sha is taken as the commit to review, so on a stacked branch it reviews
   the branch below instead. Note in `Passes:` which ran, with the range, and
   which the diff did not earn.
3. Confirm every finding against the file before recording it — a pass working
   from a hunk can be confidently wrong about scope.
4. Write the findings into the record, worst first, each with its severity,
   `file:line`, the concrete failure, and `Disposition: open`.
5. Set `Head:` to the reviewed sha, `Reviewer:` to your model and the date, and
   `Verdict:` to `findings`, `pass` or `blocked`, `Head:` and `Verdict:` in one
   edit with the Edit or Write tool: the receipt the gate needs is left only
   by an edit through them, in a session launched as
   `AGENT_ESTATE_ROLE=reviewer` (`SKILL.md`, "Why a record"). If the hook
   refuses the edit for want of that role, it refuses every verdict alike:
   stop and say in your reply that the launch line lacked it.

**Read-only.** Do not fix what you find, do not commit, do not touch `TODO.md`.
A reviewer that starts editing has stopped being independent, and the implementer
loses the chance to disagree.

`blocked` is for a diff you could not review — it needs a host, or an answer from
the user. Say which, on the record. It is a legitimate outcome; a hedged `pass`
is not.

## Spec conformance

Has no agent file: spawn a `general-purpose` agent with this prompt, filling in
the paths and the base.

> Read `.scratch/<slug>/spec.md` and its `issues/`. Read `git diff <BASE>`.
> Report drift in both directions: requirements with no implementation, and
> changed code no requirement asked for. Do not judge whether the code is
> correct — only whether it is what was specified. Read-only.

When a ticket has an `## Acceptance` section (the `lead` skill's), add to that
prompt: for each `A<n>`, name the test in the diff that covers it. A criterion
with no covering test is a finding, `A3 has no covering test`, at the severity of
the behaviour it leaves unverified.
