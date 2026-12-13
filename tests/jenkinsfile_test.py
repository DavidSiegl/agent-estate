#!/usr/bin/env python3
"""Tests for the template's Jenkinsfile: run `python3 tests/jenkinsfile_test.py` (needs jinja2,
which renders the template as Copier would). Each test renders it for `ci: jenkins` with each
gate that has a report and reads the rendered pipeline's text."""
import re
import unittest
from pathlib import Path

import jinja2

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = next((ROOT / "template").glob("*Jenkinsfile*"))
# The answers the Jenkinsfile reads besides `gate`, as copier.yml's Jenkins block would give them.
ANSWERS = {"jenkins_agent_label": "linux", "jenkins_notify_email": "", "release": False,
           "jenkins_release_credential": ""}


def render(gate: str) -> str:
    """The Jenkinsfile rendered for `gate`; a variable the template reads that ANSWERS lacks
    fails the render rather than rendering empty."""
    env = jinja2.Environment(keep_trailing_newline=True, undefined=jinja2.StrictUndefined)
    return env.from_string(TEMPLATE.read_text(encoding="utf-8")).render(gate=gate, **ANSWERS)


class Archive(unittest.TestCase):
    def test_archives_both_reports_and_allows_neither(self):
        for gate in ("python", "own"):
            with self.subTest(gate=gate):
                steps = re.findall(r"(?m)^\s*archiveArtifacts\b.*$", render(gate))
                self.assertEqual(len(steps), 1, steps)
                patterns = re.search(r"artifacts: '([^']*)'", steps[0]).group(1)
                self.assertEqual({p.strip() for p in patterns.split(",")}, {"quality.md", "quality.json"})
                self.assertIn("allowEmptyArchive: true", steps[0])


if __name__ == "__main__":
    unittest.main()
