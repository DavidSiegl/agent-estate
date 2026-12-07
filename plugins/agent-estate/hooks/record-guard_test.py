#!/usr/bin/env python3
"""Tests for record-guard.py: run `python3 record-guard_test.py`. Each test
feeds the hook a payload as Claude Code (or pi's extension) sends it, with
AGENT_ESTATE_ROLE set as a launch line would, against a scratch directory
holding .scratch/reviews/01-b.md and .scratch/f/issues/01-t.md."""
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOOK = HERE / "record-guard.py"
RECORD = """# Review 01 — b

Stakes: normal (x)
Head: <not yet reviewed>
Verdict: requested
Audit: requested
"""
TICKET = "# 01 — t\n\nStatus: ready-for-agent\nDispatch: none\nAccepted: not yet\n"
SHA = "0123456789abcdef0123456789abcdef01234567"


def gate():
    """The review gate, git/pre-push, as a module."""
    loader = importlib.machinery.SourceFileLoader("pre_push", str(HERE / "git" / "pre-push"))
    spec = importlib.util.spec_from_loader("pre_push", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class RecordGuard(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.record = self.root / ".scratch/reviews/01-b.md"
        self.ticket = self.root / ".scratch/f/issues/01-t.md"
        self.record.parent.mkdir(parents=True)
        self.ticket.parent.mkdir(parents=True)
        self.record.write_text(RECORD)
        self.ticket.write_text(TICKET)

    def hook(self, tool, data, role="", event="PreToolUse"):
        """The hook's exit status and stderr for one tool call by a session of role."""
        env = {k: v for k, v in os.environ.items() if k != "AGENT_ESTATE_ROLE"}
        if role:
            env["AGENT_ESTATE_ROLE"] = role
        payload = {"hook_event_name": event, "tool_name": tool, "tool_input": data,
                   "cwd": str(self.root), "session_id": "sid"}
        r = subprocess.run([HOOK], input=json.dumps(payload), capture_output=True, text=True, env=env)
        return r.returncode, r.stderr

    def edit(self, old, new, role="", path=None):
        return self.hook("Edit", {"file_path": str(path or self.record), "old_string": old, "new_string": new},
                         role)[0]

    def test_only_the_reviewer_writes_a_verdict(self):
        self.assertEqual(self.edit("Verdict: requested", "Verdict: pass"), 2)
        self.assertEqual(self.edit("Verdict: requested", "Verdict: pass", "implementer"), 2)
        self.assertEqual(self.edit("Verdict: requested", "Verdict: pass", "auditor"), 2)
        self.assertEqual(self.edit("<not yet reviewed>\nVerdict: requested", f"{SHA}\nVerdict: pass", "reviewer"), 0)

    def test_a_fragment_of_a_line_is_judged_by_the_whole_line(self):
        self.assertEqual(self.edit("requested\nAudit", "pass\nAudit", "implementer"), 2)
        self.assertEqual(self.edit("<not yet reviewed>", SHA), 2)

    def test_only_the_auditor_writes_an_audit(self):
        self.assertEqual(self.edit("Audit: requested", f"Audit: pass {SHA}", "reviewer"), 2)
        self.assertEqual(self.edit("Audit: requested", f"Audit: pass {SHA}", "auditor"), 0)

    def reviewed(self):
        """Gives the record the receipt a reviewer's first verdict leaves."""
        receipts = self.record.parent / "receipts" / "01-b.md"
        receipts.parent.mkdir(exist_ok=True)
        receipts.write_text(f"verdict findings {SHA} s t\n")

    def test_an_audit_line_once_reviewed_is_never_removed_but_by_the_auditor(self):
        self.assertEqual(self.edit("Audit: requested\n", "", "reviewer"), 2)
        self.reviewed()
        for role in ("", "implementer"):
            self.assertEqual(self.edit("Audit: requested\n", "", role), 2, role)
        self.record.write_text(RECORD.replace("Audit: requested", f"Audit: findings {SHA}"))
        for role in ("", "implementer"):
            self.assertEqual(self.edit(f"Audit: findings {SHA}\n", "", role), 2, role)
            # Back to requested, which could then be dropped.
            self.assertEqual(self.edit(f"findings {SHA}", "requested", role), 2, role)
        self.assertEqual(self.edit(f"findings {SHA}", f"pass {SHA}", "auditor"), 0)

    def test_the_session_that_opens_a_record_drops_an_audit_not_due(self):
        # The template's line, copied whole and then deleted when no audit is due.
        template = (HERE.parent / "skills/cross-review/templates/record.md").read_text()
        self.record.unlink()
        for role in ("", "implementer"):
            self.record.unlink(missing_ok=True)
            rc, err = self.hook("Write", {"file_path": str(self.record), "content": template}, role)
            self.assertEqual(rc, 0, err)
            self.record.write_text(template)
            self.assertEqual(self.edit("<high / normal / low>", "normal", role), 0, role)
            self.assertEqual(self.edit("Audit: requested\n", "", role), 0, role)

    def test_a_high_stakes_line_stays_with_the_reviewer_and_auditor(self):
        self.record.write_text(RECORD + "Stakes: high (raised: y)\n")
        self.reviewed()
        for role in ("", "implementer"):
            self.assertEqual(self.edit("Stakes: high (raised: y)\n", "", role), 2, role)
            self.assertEqual(self.edit("high (raised: y)", "normal", role), 2, role)
        self.assertEqual(self.edit("high (raised: y)", "high (raised: y, z)"), 0)
        self.assertEqual(self.edit("Stakes: high (raised: y, z)\n", "", "reviewer"), 0)

    def test_a_raise_in_a_wrapped_reason_stays_with_the_reviewer_and_auditor(self):
        self.record.write_text(RECORD + "Stakes: normal (raised to\nhigh: y)\n")
        self.reviewed()
        for role in ("", "implementer"):
            self.assertEqual(self.edit("high: y)", "y)", role), 2, role)
        self.assertEqual(self.edit("high: y)", "y)", "auditor"), 0)

    def test_a_raise_reworded_by_the_implementer_still_wants_the_audit(self):
        raise_ = "Stakes: normal (raised to\nhigh: y)\n"
        for reworded in ("Stakes (raised, see\nhigh)\n", "Stakes note: (see\nhigh)\n",
                         "Stakes: normal (raised to)\nhigh: y)\n"):
            self.record.write_text(RECORD + raise_)
            self.reviewed()
            # The guard refuses the edit, or what it lets through still reads as high to the gate.
            if self.edit(raise_, reworded, "implementer") == 0:
                self.assertFalse(gate().low_stakes(RECORD + reworded), reworded)

    def test_anyone_opens_a_record_and_edits_its_other_lines(self):
        self.record.unlink()
        rc, _ = self.hook("Write", {"file_path": str(self.record), "content": RECORD}, "implementer")
        self.assertEqual(rc, 0)
        self.assertEqual(self.edit("Stakes: normal (x)", "Stakes: high (x)", "implementer"), 0)
        self.assertEqual(self.edit("Verdict: requested\nAudit: requested\n",
                                   "Verdict: requested\nAudit: requested\n\n## Round 2\n"), 0)

    def test_writing_a_reviewed_record_whole_is_refused(self):
        content = RECORD.replace("<not yet reviewed>", SHA).replace("requested\nAudit", "pass\nAudit")
        rc, err = self.hook("Write", {"file_path": str(self.record), "content": content}, "implementer")
        self.assertEqual(rc, 2)
        self.assertIn("reviewer's", err)

    def test_pi_edits_are_read_in_their_own_fields(self):
        data = {"file_path": str(self.record), "oldText": "Verdict: requested", "newText": "Verdict: pass"}
        self.assertEqual(self.hook("Edit", data)[0], 2)
        data = {"file_path": str(self.record), "edits": [{"oldText": "Verdict: requested", "newText": "Verdict: pass"}]}
        self.assertEqual(self.hook("Edit", data)[0], 2)

    def test_only_the_lead_writes_accepted_and_dispatch(self):
        for role in ("implementer", "reviewer", "auditor"):
            self.assertEqual(self.edit("Accepted: not yet", "Accepted: yes", role, self.ticket), 2, role)
            self.assertEqual(self.edit("Dispatch: none", "Dispatch: b w s", role, self.ticket), 2, role)
        self.assertEqual(self.edit("Accepted: not yet", f"Accepted: yes ({SHA}, 2026-01-01)", "", self.ticket), 0)
        self.assertEqual(self.edit("Status: ready-for-agent", "Status: needs-info", "implementer", self.ticket), 0)

    def test_receipts_are_nobodys_to_edit(self):
        path = self.record.parent / "receipts" / "01-b.md"
        for role in ("", "reviewer", "auditor"):
            rc, _ = self.hook("Write", {"file_path": str(path), "content": f"verdict pass {SHA} s t\n"}, role)
            self.assertEqual(rc, 2, role)

    def test_bash_that_writes_an_owned_line(self):
        refused = [
            "sed -i 's/^Verdict: findings/Verdict: pass/' .scratch/reviews/01-b.md",
            "printf 'Head: %s\\n' x >> rec.md",
            "python3 -c 'open(\"r\").write(\"Verdict: pass\")'",
            f"echo 'verdict pass {SHA}' >> .scratch/reviews/receipts/01-b.md",
        ]
        for cmd in refused:
            self.assertEqual(self.hook("Bash", {"command": cmd}, "reviewer")[0], 2, cmd)
        allowed = [
            "grep -m1 '^Head:' .scratch/reviews/01-b.md",
            "grep -q '^Verdict: pass' r.md 2>/dev/null && echo ok",
            "git push -u origin b 2>&1",
            "claude -p '/cross-review r.md' --output-format stream-json > \"$LOG\" 2> \"$LOG.err\"",
            "git commit -m 'Head: moves -> the fix'",
            "grep -c '^Verdict:' r.md >> /dev/null",
        ]
        for cmd in allowed:
            self.assertEqual(self.hook("Bash", {"command": cmd}, "implementer")[0], 0, cmd)

    def test_a_description_quoting_a_record_is_sent_to_the_write_tool(self):
        # The guard cannot tell a quoted line from a write, so a pull request
        # opened in the same command as a write gets no pass (review 35, S1, F1).
        for cmd in ("cat > \"$T/pr.md\" <<'EOF'\nReview 34: `Verdict: pass` at d4055d9.\nEOF\n"
                    "gh pr create --body-file \"$T/pr.md\"",
                    "sed -i 's/^Accepted:.*/Accepted: yes/' t.md && gh pr create --help",
                    "sed -i '/^Audit:/d' r.md # gh pr create"):
            rc, err = self.hook("Bash", {"command": cmd}, "implementer")
            self.assertEqual(rc, 2, cmd)
            self.assertIn("--body-file", err)
            self.assertIn("git commit -F", err)

    def test_accepted_by_bash_is_the_leads_alone(self):
        cmd = "sed -i 's/^Accepted: not yet/Accepted: yes/' t.md"
        self.assertEqual(self.hook("Bash", {"command": cmd}, "implementer")[0], 2)
        self.assertEqual(self.hook("Bash", {"command": cmd})[0], 0)

    def receipts(self):
        """What the gate reads from the record's receipts file."""
        return gate().receipts(str(self.record.parent / "receipts" / "01-b.md"))

    def test_the_reviewer_leaves_a_receipt_the_gate_reads(self):
        verdict = ("Head: <not yet reviewed>\nVerdict: requested", f"Head: {SHA}\nVerdict: pass")
        for _ in range(2):  # the same verdict again adds no line
            self.assertEqual(self.edit(*verdict, "reviewer"), 0)
        self.assertEqual(len((self.record.parent / "receipts" / "01-b.md").read_text().splitlines()), 1)
        self.assertEqual(self.receipts(), {"verdict": ("pass", SHA)})
        self.assertEqual(self.edit("Audit: requested", f"Audit: pass {SHA}", "auditor"), 0)
        self.assertEqual(self.receipts(), {"verdict": ("pass", SHA), "audit": ("pass", SHA)})

    def test_a_fragment_of_the_verdict_line_is_receipted_as_the_line_reads(self):
        self.assertEqual(self.edit("reviewed>\nVerdict: requested", f"reviewed> {SHA}\nVerdict: findings", "reviewer"), 2)
        self.assertEqual(self.edit("<not yet reviewed>\nVerdict: requested", f"{SHA}\nVerdict: findings", "reviewer"), 0)
        self.assertEqual(self.receipts(), {"verdict": ("findings", SHA)})

    def test_a_first_write_that_is_no_verdict_marks_the_record_started(self):
        # A record reviewed before receipts existed: its pass is not this reviewer's.
        self.record.write_text(RECORD.replace("<not yet reviewed>", SHA).replace("requested\nAudit", "pass\nAudit"))
        self.assertEqual(self.edit("# Review 01 — b\n", "# Review 01 — b\n\n### F1 — y\n", "reviewer"), 0)
        self.assertEqual(self.receipts(), {"verdict": ("started", "-")})

    def test_a_verdict_is_written_only_over_the_unreviewed_form(self):
        receipts = self.record.parent / "receipts" / "01-b.md"
        receipts.parent.mkdir()
        receipts.write_text(f"verdict pass {SHA} s t\n")
        self.record.write_text(RECORD.replace("<not yet reviewed>", SHA).replace("requested\nAudit", "pass\nAudit"))
        new = "fedcba9876543210fedcba9876543210fedcba98"
        # A Head moved over a previous round's pass, alone or with that pass as context.
        for old, edit in ((f"Head: {SHA}", f"Head: {new}"),
                          (f"Head: {SHA}\nVerdict: pass", f"Head: {new}\nVerdict: pass")):
            rc, err = self.hook("Edit", {"file_path": str(self.record), "old_string": old, "new_string": edit},
                                "reviewer")
            self.assertEqual(rc, 2, edit)
            self.assertIn("Verdict", err)
        self.assertEqual(self.receipts(), {"verdict": ("pass", SHA)})
        # The verdict alone, over a sha that got another: it would pass that sha.
        self.record.write_text(RECORD.replace("<not yet reviewed>", SHA).replace("requested\nAudit", "findings\nAudit"))
        self.assertEqual(self.edit("Verdict: findings", "Verdict: pass", "reviewer"), 2)
        self.record.write_text(RECORD.replace("<not yet reviewed>", SHA).replace("requested\nAudit", "pass\nAudit"))
        # The round's start: both back to their unreviewed form, in one edit.
        self.assertEqual(self.edit(f"Head: {SHA}\nVerdict: pass", "Head: <under review>\nVerdict: requested",
                                   "reviewer"), 0)
        self.assertEqual(self.receipts(), {"verdict": ("requested", "-")})

    def test_head_takes_a_sha_only_with_a_verdict(self):
        # A Head recorded early, Verdict still requested: a run ending here would leave a sha
        # beside no verdict. The refusal names the edit that works, not a reset already done.
        rc, err = self.hook("Edit", {"file_path": str(self.record), "old_string": "Head: <not yet reviewed>",
                                     "new_string": f"Head: {SHA}"}, "reviewer")
        self.assertEqual(rc, 2)
        self.assertNotIn("Set both back", err)
        self.assertIn("in one edit", err)
        self.assertEqual(self.edit("Head: <not yet reviewed>\nVerdict: requested",
                                   f"Head: {SHA}\nVerdict: findings", "reviewer"), 0)

    def test_the_auditor_leaves_head_and_verdict_as_they_are(self):
        # The auditor runs beside the reviewer; a reset of its own would erase the reviewer's verdict.
        self.record.write_text(RECORD.replace("<not yet reviewed>", SHA).replace("requested\nAudit", "pass\nAudit"))
        self.assertEqual(self.edit(f"Head: {SHA}\nVerdict: pass", "Head: <under review>\nVerdict: requested",
                                   "auditor"), 2)
        self.assertEqual(self.edit("Verdict: pass", "Verdict: requested", "auditor"), 2)

    def test_a_reset_is_allowed_whatever_the_verdict_reads(self):
        # Verdict set back to requested by another session, Head still naming a sha.
        self.record.write_text(RECORD.replace("<not yet reviewed>", SHA))
        self.assertEqual(self.edit(f"Head: {SHA}", "Head: <under review>", "reviewer"), 0)

    def test_a_receipt_after_an_undecodable_one(self):
        receipts = self.record.parent / "receipts" / "01-b.md"
        receipts.parent.mkdir()
        receipts.write_bytes(b"verdict requested - \xff t\n")
        rc, err = self.hook("Edit", {"file_path": str(self.record), "old_string": "Head: <not yet reviewed>\nVerdict: requested",
                                     "new_string": f"Head: {SHA}\nVerdict: pass"}, "reviewer")
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(self.receipts(), {"verdict": ("pass", SHA)})

    def test_a_reviewers_first_write_ends_the_opening(self):
        # A raise written, then the run ended before its verdict.
        self.record.write_text(RECORD + "Stakes: high (raised: y)\n")
        self.assertEqual(self.edit("(raised: y)", "(raised: y, z)", "reviewer"), 0)
        for role in ("", "implementer"):
            self.assertEqual(self.edit("Stakes: high (raised: y)\n", "", role), 2, role)
            self.assertEqual(self.edit("Audit: requested\n", "", role), 2, role)

    def test_a_record_reviewed_before_receipts_is_not_being_opened(self):
        self.record.write_text(RECORD.replace("<not yet reviewed>", SHA).replace("normal (x)", "high (x)"))
        for role in ("", "implementer"):
            self.assertEqual(self.edit("Stakes: high (x)", "Stakes: low (x)", role), 2, role)

    def test_an_unreadable_record_or_receipt_passes_nothing(self):
        # A directory where the gate expects a file: reading it fails, and the
        # gate must refuse rather than fail open (pre-push's records()).
        self.record.write_text(RECORD.replace("<not yet reviewed>", SHA).replace("requested\nAudit", "pass\nAudit")
                               .replace("Audit: requested\n", "").replace("Stakes: normal (x)", "Stakes: low (x)"))
        (self.record.parent / "receipts" / "01-b.md").mkdir(parents=True)
        (self.record.parent / "02-c.md").mkdir()
        passed, unaudited, summary = gate().records([str(self.record.parent)])
        self.assertEqual((passed, unaudited), ([], []))
        self.assertTrue(any("02-c.md" in line and "unreadable" in line for line in summary), summary)

    def test_no_receipt_from_anyone_else(self):
        for role in ("", "implementer"):
            self.assertEqual(self.edit("Verdict: requested", "Verdict: requested\n", role), 0)
        self.assertFalse((self.record.parent / "receipts").exists())

    def test_files_outside_scratch_pass(self):
        other = self.root / "notes.md"
        other.write_text("Verdict: requested\n")
        self.assertEqual(self.edit("Verdict: requested", "Verdict: pass", "", other), 0)


if __name__ == "__main__":
    unittest.main()
