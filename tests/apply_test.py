#!/usr/bin/env python3
"""Tests for init/apply.py: run `python3 tests/apply_test.py`. They cover what it does
outside a git work tree, where its steps never start, in a scratch render of `copier update`,
and, in a scratch repo with the scratch tracker and no ticket sync, so no step calls gh: its
AGENTS.md step with no gate, the review gate's directory, and the .gitignore lines an own
gate gets."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

APPLY = Path(__file__).resolve().parent.parent / "init" / "apply.py"
ANSWERS = ["--repo=o/n", "--tracker=scratch", "--ticket-sync=false", "--review-gate=true"]
# The environment without git's repository overrides, which a hook or `git rebase -x` exports:
# with GIT_DIR set, apply.py and git init would act on that repo instead of the scratch one.
ENV = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}


def init_repo(root):
    """Make root a git repo with a commit, as every repo `copier update` runs in is."""
    subprocess.run(["git", "init", "-q", root], env=ENV, check=True)
    subprocess.run(["git", "-C", root, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty",
                    "--no-verify", "--no-gpg-sign", "-m", "init"], env=ENV, check=True)


class OutsideAWorkTree(unittest.TestCase):
    def apply(self, operation):
        with tempfile.TemporaryDirectory() as tmp:
            r = subprocess.run([sys.executable, APPLY, *ANSWERS, f"--operation={operation}"], cwd=tmp, env=ENV,
                               capture_output=True, text=True, check=False)
            return r, list(Path(tmp).iterdir())

    def test_copy_fails_naming_the_reason_and_writes_nothing(self):
        r, written = self.apply("copy")
        self.assertEqual(r.returncode, 1)
        self.assertIn("is not in a git work tree", r.stderr)
        self.assertEqual(written, [])

    def test_update_is_a_scratch_render_left_alone(self):
        r, written = self.apply("update")
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
        self.assertEqual(written, [])


class ScratchRender(unittest.TestCase):
    """copier update runs apply.py in renders of its own, git repos without a commit."""

    def apply(self, prepare):
        """apply.py's run, on update with ticket sync and a Python gate, in a repo prepare made; and its files."""
        with tempfile.TemporaryDirectory() as tmp:
            prepare(tmp)
            r = subprocess.run([sys.executable, APPLY, "--repo=o/n", "--tracker=scratch", "--ticket-sync=true",
                                "--review-gate=true", "--gate=python", "--python-package=p", "--operation=update"],
                               cwd=tmp, env=ENV, capture_output=True, text=True, check=False)
            config = subprocess.run(["git", "-C", tmp, "config", "--get", "agent.ticketSync"], env=ENV,
                                    capture_output=True, text=True, check=False).stdout.strip()
            return r, config, {p.name for p in Path(tmp).iterdir()} - {".git"}

    def test_a_repo_without_a_commit_gets_the_files_alone(self):
        r, config, files = self.apply(lambda tmp: subprocess.run(["git", "init", "-q", tmp], env=ENV, check=True))
        self.assertEqual((r.returncode, r.stderr, config), (0, "", ""))
        self.assertEqual(files, {".gitignore", "CLAUDE.md", "AGENTS.md"})

    def test_a_repo_with_a_commit_gets_every_step(self):
        r, config, _ = self.apply(init_repo)
        self.assertEqual(config, "o/n")
        self.assertIn("no pyproject.toml", r.stderr)


class AgentsPointer(unittest.TestCase):
    POINTER = "Read CLAUDE.md"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        init_repo(self.root)
        self.agents = self.root / "AGENTS.md"

    def apply(self):
        r = subprocess.run([sys.executable, APPLY, *ANSWERS, "--operation=update"], cwd=self.root, env=ENV,
                           capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_missing_is_created_holding_the_pointer(self):
        self.apply()
        self.assertIn(self.POINTER, self.agents.read_text(encoding="utf-8"))

    def test_present_without_it_gains_the_pointer_after_its_own_text(self):
        self.agents.write_text("# Ours\n\nKeep this.\n", encoding="utf-8")
        self.apply()
        text = self.agents.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# Ours\n\nKeep this.\n"), text)
        self.assertIn(self.POINTER, text)

    def test_present_with_it_is_left_as_it_is(self):
        self.apply()
        before = self.agents.read_text(encoding="utf-8")
        out = self.apply()
        self.assertEqual(self.agents.read_text(encoding="utf-8"), before)
        self.assertNotIn("AGENTS.md", out)

    def test_another_wording_of_the_pointer_is_not_added_to(self):
        self.agents.write_text("# Ours\n\nRead CLAUDE.md first.\n", encoding="utf-8")
        self.apply()
        self.assertEqual(self.agents.read_text(encoding="utf-8"), "# Ours\n\nRead CLAUDE.md first.\n")

    def test_a_mention_of_claude_md_that_sends_nobody_there_gains_the_pointer(self):
        self.agents.write_text("# Ours\n\nKeep this file in sync with CLAUDE.md.\n", encoding="utf-8")
        self.apply()
        self.assertIn(self.POINTER, self.agents.read_text(encoding="utf-8"))

    def test_a_pointer_at_the_agents_doc_alone_gains_the_one_at_the_repo_s_own_rules(self):
        self.agents.write_text("# Ours\n\nRead docs/agents/README.md.\n", encoding="utf-8")
        self.apply()
        text = self.agents.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# Ours\n\nRead docs/agents/README.md.\n"), text)
        self.assertIn(self.POINTER, text)

    def test_a_symlink_to_claude_md_is_left_alone(self):
        os.symlink("CLAUDE.md", self.agents)
        self.apply()
        self.assertTrue(self.agents.is_symlink())
        self.assertNotIn(self.POINTER, (self.root / "CLAUDE.md").read_text(encoding="utf-8"))

    def test_a_claude_md_linked_to_it_does_not_point_it_at_itself(self):
        self.agents.write_text("# Ours\n", encoding="utf-8")
        os.symlink("AGENTS.md", self.root / "CLAUDE.md")
        self.apply()
        self.assertEqual(self.agents.read_text(encoding="utf-8"), "# Ours\n\n@docs/agents/README.md\n")


class ReviewGate(unittest.TestCase):
    """`copier update` removes a directory that its scratch renders hold and that is empty in the repo."""

    def reviews_after(self, prepare):
        """The names in .scratch/reviews/ after an update of a repo in which prepare made that directory's state."""
        with tempfile.TemporaryDirectory() as tmp:
            init_repo(tmp)
            reviews = Path(tmp) / ".scratch" / "reviews"
            prepare(reviews)
            r = subprocess.run([sys.executable, APPLY, *ANSWERS, "--operation=update"], cwd=tmp, env=ENV,
                               capture_output=True, text=True, check=False)
            self.assertEqual(r.returncode, 0, r.stderr)
            return [p.name for p in reviews.iterdir()]

    def test_a_missing_or_empty_directory_ends_up_holding_a_file(self):
        self.assertEqual(self.reviews_after(lambda reviews: None), [".keep"])
        self.assertEqual(self.reviews_after(lambda reviews: reviews.mkdir(parents=True)), [".keep"])

    def test_one_with_a_record_gains_nothing(self):
        def with_record(reviews):
            reviews.mkdir(parents=True)
            (reviews / "01-a.md").write_text("# Review 01\n", encoding="utf-8")
        self.assertEqual(self.reviews_after(with_record), ["01-a.md"])


class GateOutputs(unittest.TestCase):
    def test_own_gate_s_reports_are_ignored_whatever_its_script_says(self):
        """The script may name a report by a glob, by a file's name, or leave writing it to what it calls."""
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "init", "-q", tmp], env=ENV, check=True)
            script = Path(tmp) / "scripts" / "gate"
            script.parent.mkdir()
            script.write_bytes(b"#!/bin/sh\n# gr\xfc\xdfe, in Latin-1\nexec make gate\n")
            r = subprocess.run([sys.executable, APPLY, *ANSWERS, "--gate=own", "--operation=copy"], cwd=tmp,
                               env=ENV, capture_output=True, text=True, check=False)
            self.assertEqual(r.returncode, 0, r.stderr)
            ignored = (Path(tmp) / ".gitignore").read_text(encoding="utf-8").splitlines()
        for report in ("quality.md", "quality.json", "test-results*.xml"):
            self.assertIn(report, ignored)


if __name__ == "__main__":
    unittest.main()
