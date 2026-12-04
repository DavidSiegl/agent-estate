#!/usr/bin/env python3
"""Tests for init/github-rules.py: run `python3 tests/github_rules_test.py`. Each test
runs it against a fake `gh` that appends the body of every call it is sent to $GH_LOG,
one JSON document per line, and answers `rulesets` with no rulesets."""
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "init" / "github-rules.py"
FAKE_GH = """#!/bin/sh
case "$*" in
*--input*) cat >> "$GH_LOG"; echo >> "$GH_LOG"; echo '{}' ;;
*) echo '[]' ;;
esac
"""


class GithubRules(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        gh = self.tmp / "gh"
        gh.write_text(FAKE_GH)
        gh.chmod(stat.S_IRWXU)
        self.log = self.tmp / "gh.log"
        self.env = {**os.environ, "PATH": f"{self.tmp}:{os.environ['PATH']}", "GH_LOG": str(self.log)}

    def run_script(self, *args):
        return subprocess.run([sys.executable, SCRIPT, "o/n", "--check", "gate", *args],
                              capture_output=True, text=True, env=self.env)

    def required(self):
        body = json.loads(self.log.read_text().splitlines()[0])
        rule = next(r for r in body["rules"] if r["type"] == "required_status_checks")
        return rule["parameters"]["required_status_checks"]

    def test_neither_app_id_nor_any_source_is_refused_before_any_call(self):
        r = self.run_script()
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertFalse(self.log.exists())

    def test_app_id_requires_each_check_from_that_app(self):
        r = self.run_script("--app-id", "15368")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.required(), [{"context": "gate", "integration_id": 15368}])

    def test_any_source_requires_the_check_from_anyone(self):
        r = self.run_script("--any-source")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.required(), [{"context": "gate"}])

    def test_both_are_refused(self):
        r = self.run_script("--app-id", "15368", "--any-source")
        self.assertEqual(r.returncode, 2, r.stderr)


if __name__ == "__main__":
    unittest.main()
