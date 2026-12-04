#!/usr/bin/env python3
"""Tests that this repo's .github/workflows/automerge.yml merges pull requests with the same
loop as the template's automerge.yml: run `python3 tests/automerge_test.py` (needs jinja2,
which renders the template as Copier would). This repo's copy waits for two workflows where
the template's waits for one Gate, so only the parts both share are compared: the helpers,
from `failed=0` to the first blank line, and the loop over the pull requests, from listing
them to `exit "$failed"`."""
import difflib
import unittest
from pathlib import Path

import jinja2

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = next((ROOT / "template").glob("*.github*/workflows/*automerge.yml*.jinja"))
REPO_COPY = ROOT / ".github" / "workflows" / "automerge.yml"
LOOP_START = 'if ! prs=$(gh api "repos/$GH_REPO/commits/$SHA/pulls"'
LOOP_END = 'exit "$failed"'


def shared_parts(workflow: str) -> dict[str, list[str]]:
    """Returns the helpers and the merge loop of an automerge workflow's script, each as its
    lines stripped of indentation. Raises ValueError when a part's first or last line is
    missing, so a reworded marker fails the test instead of comparing nothing."""
    lines = [line.strip() for line in workflow.splitlines()]
    helpers_start = lines.index("failed=0")
    helpers_end = lines.index("", helpers_start)
    loop_start = next(i for i, line in enumerate(lines) if line.startswith(LOOP_START))
    loop_end = lines.index(LOOP_END, loop_start)
    return {"helpers": lines[helpers_start:helpers_end], "loop": lines[loop_start:loop_end + 1]}


class MergeLoop(unittest.TestCase):
    def test_this_repo_merges_with_the_template_loop(self):
        template = jinja2.Environment(keep_trailing_newline=True).from_string(TEMPLATE.read_text()) \
            .render(ci="github-actions", automerge=True, release=True)
        rendered, copy = shared_parts(template), shared_parts(REPO_COPY.read_text())
        for part in ("helpers", "loop"):
            with self.subTest(part=part):
                diff = "\n".join(difflib.unified_diff(rendered[part], copy[part], "template", "this repo",
                                                      lineterm="", n=1))
                self.assertEqual(rendered[part], copy[part], f"the {part} differ:\n{diff}")


if __name__ == "__main__":
    unittest.main()
