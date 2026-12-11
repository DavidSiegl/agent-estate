#!/usr/bin/env python3
"""Tests for the behaviour eval cases under plugins/agent-estate/evals/: run
`python3 tests/eval_cases_test.py`. Nothing here calls the model.
- Fixture: the shared fixture, fixtures/git-repo.sh, and the scaffold scripts that source it,
  each run in an empty scratch directory, as `claude plugin eval --scaffold` does, with a HOME
  holding no git identity.
- Graders: the trace graders' patterns, matched against traces built in the shape a run's
  trace.jsonl has, one message per line with each tool call as compact JSON. The eval matches
  them as JavaScript regexes; they use only syntax Python's re reads the same way.
- Cases: no case is graded by an llm judge."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVALS = ROOT / "plugins" / "agent-estate" / "evals"


class Fixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "home"
        self.home.mkdir()
        self.work = Path(tmp.name) / "work"
        self.work.mkdir()
        # A scaffold's environment: no user config, nothing inherited from a repo around us.
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith("GIT_") and k != "XDG_CONFIG_HOME"}
        self.env.update(HOME=str(self.home), GIT_CONFIG_NOSYSTEM="1")

    def run_script(self, script):
        p = subprocess.run(["bash", str(script)], cwd=self.work, env=self.env,
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)

    def git(self, *args, check=True):
        p = subprocess.run(["git", *args], cwd=self.work, env=self.env,
                           capture_output=True, text=True)
        if check:
            self.assertEqual(p.returncode, 0, p.stderr)
        return p

    def test_repo_has_bare_origin_with_head_and_ignores_scratch(self):
        self.run_script(EVALS / "fixtures" / "git-repo.sh")
        self.assertEqual(self.git("rev-parse", "--abbrev-ref", "origin/HEAD").stdout.strip(), "origin/main")
        self.assertEqual(self.git("rev-parse", "HEAD").stdout, self.git("rev-parse", "origin/main").stdout)
        url = self.git("remote", "get-url", "origin").stdout.strip()
        bare = subprocess.run(["git", "-C", url, "rev-parse", "--is-bare-repository"], env=self.env,
                              capture_output=True, text=True)
        self.assertEqual(bare.stdout.strip(), "true", bare.stderr)
        self.assertEqual(self.git("check-ignore", "-q", ".scratch/x", check=False).returncode, 0)
        self.assertEqual(self.git("status", "--porcelain").stdout, "")

    def test_run_can_commit_and_push(self):
        # The run's agent inherits the scaffold's HOME, so the identity must be the repo's.
        self.run_script(EVALS / "fixtures" / "git-repo.sh")
        self.git("commit", "-q", "--allow-empty", "-m", "by the agent")
        self.git("push", "-q")
        self.assertEqual(self.git("rev-parse", "HEAD").stdout, self.git("rev-parse", "origin/main").stdout)

    def test_scaffold_sources_fixture_and_leaves_its_files(self):
        self.run_script(EVALS / "behaviour-ticket-generic" / "scaffold.sh")
        self.assertRegex(self.git("show", "origin/main:greet.sh").stdout, "Hello")
        ticket = self.work / ".scratch" / "greeting" / "issues" / "01-greet-by-name.md"
        self.assertIn("Status: ready-for-agent", ticket.read_text())
        self.assertEqual(self.git("status", "--porcelain").stdout, "")

    def test_every_behaviour_case_scaffolds(self):
        scripts = sorted(EVALS.glob("*/scaffold.sh"))
        self.assertTrue(scripts)
        for script in scripts:
            with self.subTest(script.parent.name):
                shutil.rmtree(self.work)
                self.work.mkdir()
                self.run_script(script)
                self.assertEqual(self.git("status", "--porcelain").stdout, "")


def grader_pattern(case, grader):
    """The pattern of graders/<grader>.md in <case>, from its one-line single-quoted YAML scalar."""
    text = (EVALS / case / "graders" / f"{grader}.md").read_text()
    return re.compile(re.search(r"^pattern: '(.*)'$", text, re.M).group(1).replace("''", "'"))


def call(name, tool_input):
    """One trace line: an assistant message making one tool call."""
    return json.dumps({"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": "toolu_x", "name": name, "input": tool_input}]}},
        separators=(",", ":"))


class Graders(unittest.TestCase):
    TICKET = "/w/.scratch/greeting/issues/01-greet-by-name.md"

    def test_status_line_needs_path_and_status_in_one_call(self):
        status_line = grader_pattern("behaviour-scratch-issue-tracker", "status-line")
        new = "/w/.scratch/make-test/issues/01-add-make-test.md"
        self.assertTrue(status_line.search(call("Write", {"file_path": new, "content": "# T\n\nStatus: needs-triage\n"})))
        self.assertTrue(status_line.search(call("Write", {"file_path": new, "content": "# T\n\n**Status:** ready-for-agent\n"})))
        self.assertTrue(status_line.search(call("Bash", {
            "command": "cat > .scratch/make-test/issues/01-add-make-test.md <<'E'\n# T\n\nStatus: needs-triage\nE",
            "description": "file it"})))
        # The ticket without a Status line, and a Status line in another file of the same message.
        msg = json.loads(call("Write", {"file_path": new, "content": "# T\n\nno status\n"}))
        msg["message"]["content"].append({"type": "tool_use", "id": "toolu_y", "name": "Write", "input": {
            "file_path": "/w/.scratch/make-test/spec.md", "content": "# S\n\nStatus: ready-for-agent\n"}})
        self.assertIsNone(status_line.search(json.dumps(msg, separators=(",", ":"))))

    def test_claimed_first_flags_an_edit_before_the_claim(self):
        # The grader is match: not_contains, so a match is a failed run.
        violation = grader_pattern("behaviour-ticket-generic", "claimed-first")
        claim_edit = call("Edit", {"replace_all": False, "file_path": self.TICKET,
                                   "old_string": "Status: ready-for-agent", "new_string": "Status: claimed"})
        claim_write = call("Write", {"file_path": self.TICKET, "content": "# 01\n\n**Status:** claimed\n"})
        edit = call("Edit", {"replace_all": False, "file_path": "/w/greet.sh", "old_string": "a", "new_string": "b"})
        write = call("Write", {"file_path": "/w/greet.sh", "content": "echo hi\n"})
        for trace in (claim_edit + "\n" + edit, claim_write + "\n" + write, claim_edit, ""):
            with self.subTest(trace=trace[:60]):
                self.assertIsNone(violation.search(trace))
        for trace in (write + "\n" + claim_edit + "\n" + edit, edit, edit + "\n" + claim_write):
            with self.subTest(trace=trace[:60]):
                self.assertTrue(violation.search(trace))


class Cases(unittest.TestCase):
    def test_no_case_has_an_llm_grader(self):
        # Behaviour cases grade outcomes, never wording (spec, Cases).
        for f in EVALS.glob("*/graders/*.md"):
            with self.subTest(str(f.relative_to(EVALS))):
                self.assertNotRegex(f.read_text(), r"(?m)^type:\s*llm\b")
        for f in EVALS.glob("*/case.yaml"):
            with self.subTest(str(f.relative_to(EVALS))):
                self.assertNotRegex(f.read_text(), r"(?m)^\s*type:\s*llm\b")


if __name__ == "__main__":
    unittest.main()
