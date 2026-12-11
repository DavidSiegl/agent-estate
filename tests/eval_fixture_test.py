#!/usr/bin/env python3
"""Tests for the behaviour evals' shared fixture, plugins/agent-estate/evals/fixtures/git-repo.sh,
and the scaffold scripts that source it: run `python3 tests/eval_fixture_test.py`. Each test
runs a script in an empty scratch directory, as `claude plugin eval --scaffold` does, with a
HOME holding no git identity. Nothing here calls the model."""
import os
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
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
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


if __name__ == "__main__":
    unittest.main()
