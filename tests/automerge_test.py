#!/usr/bin/env python3
"""Tests that this repo's .github/workflows/automerge.yml merges pull requests with the same
loop as the template's automerge.yml: run `python3 tests/automerge_test.py` (needs jinja2,
which renders the template as Copier would). This repo's copy waits for two workflows where
the template's waits for one Gate, so only the parts both share are compared: the helpers,
from `failed=0` to the first blank line, and the loop over the pull requests, from listing
them to `exit "$failed"`. Every function the template's script defines must also be defined
in this repo's copy, wherever it sits, so a helper the loop calls is never left out."""
import difflib
import re
import unittest
from pathlib import Path

import jinja2

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = next((ROOT / "template").glob("*.github*/workflows/*automerge.yml*.jinja"))
REPO_COPY = ROOT / ".github" / "workflows" / "automerge.yml"
LOOP_START = 'if ! prs=$(gh api "repos/$GH_REPO/commits/$SHA/pulls"'
LOOP_END = 'exit "$failed"'
FUNCTION = re.compile(r"^[a-z_]+\(\) \{$")


def shared_parts(workflow: str) -> dict[str, list[str]]:
    """Returns the helpers and the merge loop of an automerge workflow's script, each as its
    lines stripped of indentation. Raises ValueError when a part's first or last line is
    missing, so a reworded marker fails the test instead of comparing nothing."""
    lines = [line.strip() for line in workflow.splitlines()]
    helpers_start = lines.index("failed=0")
    helpers_end = lines.index("", helpers_start)
    loop_start = next((i for i, line in enumerate(lines) if line.startswith(LOOP_START)), None)
    if loop_start is None:
        raise ValueError(f"no line starts with {LOOP_START}")
    loop_end = lines.index(LOOP_END, loop_start)
    return {"helpers": lines[helpers_start:helpers_end], "loop": lines[loop_start:loop_end + 1]}


def functions(workflow: str) -> set[str]:
    """Returns the lines that open a shell function definition (`name() {`), stripped."""
    return {line.strip() for line in workflow.splitlines() if FUNCTION.match(line.strip())}


class MergeLoop(unittest.TestCase):
    def test_this_repo_merges_with_the_template_loop(self):
        rendered = jinja2.Environment(keep_trailing_newline=True).from_string(TEMPLATE.read_text()) \
            .render(ci="github-actions", automerge=True, release=True)
        copied = REPO_COPY.read_text()
        template_parts, copy_parts = shared_parts(rendered), shared_parts(copied)
        for part in ("helpers", "loop"):
            with self.subTest(part=part):
                diff = "\n".join(difflib.unified_diff(template_parts[part], copy_parts[part], "template",
                                                      "this repo", lineterm="", n=1))
                self.assertEqual(template_parts[part], copy_parts[part], f"the {part} differ:\n{diff}")
        self.assertLessEqual(functions(rendered), functions(copied), "this repo lacks a function the template defines")


if __name__ == "__main__":
    unittest.main()
