#!/usr/bin/env python3
"""Tests for tests/evals: run `python3 tests/evals_test.py`. Each test copies the script
into a scratch tree with its own plugins/agent-estate/evals/ cases and runs it with a PATH
holding only the tools a test gives it, among them a fake `claude` that records its
arguments and writes the aggregate-result.json a real eval would. Nothing here calls the
model or costs money."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# A claude that appends its arguments to $CLAUDE_LOG as one line, writes an
# aggregate-result.json costing $CLAUDE_COST into its --output-dir, keeps a sandbox in
# $TMPDIR sealed the way a real eval keeps a failed run's (a read-only claude-eval-<tag>
# holding a mode-000 sealed/), and exits with the status $CLAUDE_STATUS_<tag> gives the pass
# its --tag names (0 when unset).
FAKE_CLAUDE = r"""#!/bin/sh
echo "$*" >> "$CLAUDE_LOG"
out= tag=
while [ $# -gt 0 ]; do
    case $1 in --output-dir) out=$2 ;; --tag) tag=$2 ;; esac
    shift
done
mkdir -p "$out" && printf '{"costUsd": %s}' "$CLAUDE_COST" > "$out/aggregate-result.json"
kept=$TMPDIR/claude-eval-$tag
mkdir -p "$kept/sealed/home" && chmod 000 "$kept/sealed" && chmod 500 "$kept"
eval "exit \${CLAUDE_STATUS_$tag:-0}"
"""
# What tests/evals runs besides claude, bwrap and socat.
TOOLS = ["bash", "dirname", "basename", "grep", "date", "mkdir", "python3", "mktemp", "chmod",
         "rm"]


class Evals(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        (self.tmp / "tests").mkdir()
        shutil.copy(ROOT / "tests" / "evals", self.tmp / "tests" / "evals")
        self.evals = self.tmp / "plugins" / "agent-estate" / "evals"
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        for tool in TOOLS:
            path = shutil.which(tool)
            self.assertIsNotNone(path, f"{tool} is not on PATH")
            (self.bin / tool).symlink_to(path)
        self.log = self.tmp / "claude.log"
        # The TMPDIR the script is started with; a real eval keeps sandboxes in it.
        self.tmpdir = self.tmp / "tmp"
        self.tmpdir.mkdir()

    def tearDown(self):
        # A sealed sandbox left behind would make the scratch tree's cleanup fail.
        subprocess.run(["chmod", "-R", "u+rwx", str(self.tmp)], check=True)

    def case(self, name, tag):
        """A case directory under evals/ named name, tagged tag."""
        (self.evals / name).mkdir(parents=True)
        (self.evals / name / "prompt.md").write_text(f"---\ntags: [{tag}]\n---\n\nprompt\n")

    def tool(self, name, script="#!/bin/sh\n"):
        (self.bin / name).write_text(script)
        (self.bin / name).chmod(0o755)

    def run_evals(self, *args, **statuses):
        env = {"PATH": str(self.bin), "TMPDIR": str(self.tmpdir), "CLAUDE_LOG": str(self.log),
               "CLAUDE_COST": "0.254",
               **{f"CLAUDE_STATUS_{k}": str(v) for k, v in statuses.items()}}
        return subprocess.run([str(self.bin / "bash"), str(self.tmp / "tests" / "evals"), *args],
                              env=env, capture_output=True, text=True)

    def calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def test_behaviour_without_socat_names_it_and_runs_nothing(self):
        self.case("b", "behaviour")
        self.tool("claude", FAKE_CLAUDE)
        self.tool("bwrap")
        for args in (["--tag", "behaviour"], []):
            r = self.run_evals(*args)
            self.assertEqual(r.returncode, 1, r.stderr)
            self.assertIn("not on PATH: socat", r.stderr)
        self.assertEqual(self.calls(), [])

    def test_missing_claude_is_named(self):
        self.case("t", "trigger")
        r = self.run_evals("--tag", "trigger")
        self.assertEqual(r.returncode, 1)
        self.assertIn("not on PATH: claude", r.stderr)

    def test_trigger_pass_needs_no_sandbox_and_prints_cost_and_results(self):
        self.case("t", "trigger")
        self.tool("claude", FAKE_CLAUDE)
        r = self.run_evals("--tag", "trigger")
        self.assertEqual(r.returncode, 0, r.stderr)
        [call] = self.calls()
        args = call.split()
        for flag in ("--ablation none", "--tag trigger", "--threshold 0.8", "--trust-plugin",
                     "--no-publish"):
            self.assertIn(flag, call)
        self.assertNotIn("--max-cost-usd", args)
        self.assertNotIn("--scaffold", args)
        out = Path(args[args.index("--output-dir") + 1])
        self.assertTrue(out.is_relative_to(self.evals / "results"), out)
        self.assertIn("$0.25", r.stdout)
        self.assertIn(str(out.relative_to(self.tmp)), r.stdout)

    def test_behaviour_pass_scaffolds_and_grants_shell_tools(self):
        self.case("b", "behaviour")
        for tool in ("bwrap", "socat"):
            self.tool(tool)
        self.tool("claude", FAKE_CLAUDE)
        r = self.run_evals("--tag", "behaviour")
        self.assertEqual(r.returncode, 0, r.stderr)
        [call] = self.calls()
        self.assertIn("--scaffold --allow-tools Bash Write Edit", call)
        self.assertNotIn("--ablation", call)

    def test_exits_with_the_worst_pass(self):
        self.case("t", "trigger")
        self.case("b", "behaviour")
        for tool in ("bwrap", "socat"):
            self.tool(tool)
        self.tool("claude", FAKE_CLAUDE)
        cases = (({"trigger": 2, "behaviour": 0}, 2),
                 ({"trigger": 1, "behaviour": 2}, 1),
                 ({"trigger": 2, "behaviour": 1}, 1),
                 ({"trigger": 2, "behaviour": 130}, 1),
                 ({"trigger": 127, "behaviour": 0}, 1))
        for statuses, want in cases:
            r = self.run_evals(**statuses)
            self.assertEqual(r.returncode, want, (statuses, r.stdout))
        self.assertEqual(len(self.calls()), 2 * len(cases))

    def test_a_tag_only_sharing_a_prefix_is_not_the_pass(self):
        self.case("t", "trigger-slow")
        self.tool("claude", FAKE_CLAUDE)
        r = self.run_evals("--tag", "trigger")
        self.assertEqual(r.returncode, 1)
        self.assertIn("no case matches", r.stderr)
        self.assertEqual(self.calls(), [])

    def test_a_tag_anywhere_in_the_list_counts(self):
        (self.evals / "t").mkdir(parents=True)
        (self.evals / "t" / "prompt.md").write_text("---\ntags: [slow, trigger]\n---\n")
        self.tool("claude", FAKE_CLAUDE)
        r = self.run_evals("--tag", "trigger")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(self.calls()), 1)

    def test_case_glob_filters_and_skips_a_pass_left_empty(self):
        self.case("trigger-x", "trigger")
        self.case("b", "behaviour")
        for tool in ("bwrap", "socat"):
            self.tool(tool)
        self.tool("claude", FAKE_CLAUDE)
        r = self.run_evals("--case", "trigger-*")
        self.assertEqual(r.returncode, 0, r.stderr)
        [call] = self.calls()
        self.assertIn("--tag trigger", call)
        self.assertIn("--case trigger-*", call)
        self.assertIn("behaviour: no case to run; skipped", r.stdout)

    def test_no_matching_case_fails(self):
        self.case("t", "trigger")
        self.tool("claude", FAKE_CLAUDE)
        r = self.run_evals("--tag", "trigger", "--case", "nothing")
        self.assertEqual(r.returncode, 1)
        self.assertIn("no case matches", r.stderr)
        self.assertEqual(self.calls(), [])

    def test_removes_the_sandboxes_its_evals_kept_and_nothing_else(self):
        self.case("t", "trigger")
        self.case("b", "behaviour")
        for tool in ("bwrap", "socat"):
            self.tool(tool)
        self.tool("claude", FAKE_CLAUDE)
        other = self.tmpdir / "claude-eval-another-run"
        other.mkdir()
        for statuses in ({}, {"trigger": 1, "behaviour": 130}):
            r = self.run_evals(**statuses)
            self.assertEqual(list(self.tmpdir.iterdir()), [other], r.stderr)

    def test_every_model_invocable_skill_has_one_trigger_case(self):
        # Each skill the model may invoke is named by exactly one trigger case's Skill grader,
        # and each trigger case names exactly one skill.
        plugin = ROOT / "plugins" / "agent-estate"
        skills = [d.name for d in sorted((plugin / "skills").iterdir())
                  if (d / "SKILL.md").exists() and not re.search(
                      r"^disable-model-invocation:\s*true", (d / "SKILL.md").read_text(), re.M)]
        self.assertIn("cross-review", skills)
        self.assertNotIn("direct-to-main", skills)
        named = {s: [] for s in skills}
        for prompt in (plugin / "evals").glob("*/prompt.md"):
            if not re.search(r"^tags:.*\btrigger\b", prompt.read_text(), re.M):
                continue
            patterns = []
            for grader in (prompt.parent / "graders").glob("*.md"):
                text = grader.read_text()
                if re.search(r"^type:\s*tool_used$", text, re.M) and \
                        re.search(r"^tool:\s*Skill$", text, re.M):
                    m = re.search(r"^input_match:\s*'(.*)'$", text, re.M)
                    self.assertIsNotNone(m, grader)
                    patterns.append(m.group(1))
            self.assertEqual(len(patterns), 1, prompt.parent)
            hits = [s for s in skills
                    if re.search(patterns[0], json.dumps({"skill": f"agent-estate:{s}"}))
                    and re.search(patterns[0], json.dumps({"skill": s}))]
            self.assertEqual(len(hits), 1, (prompt.parent.name, hits))
            named[hits[0]].append(prompt.parent.name)
        for s, cases in named.items():
            self.assertEqual(len(cases), 1, (s, cases))

    def test_shipped_cases_are_tagged_for_a_pass(self):
        # Every shipped case carries the tags line this script finds a pass's cases by.
        shipped = ROOT / "plugins" / "agent-estate" / "evals"
        for f in [*shipped.glob("*/prompt.md"), *shipped.glob("*/case.yaml")]:
            if f.parent.name == "results":
                continue
            tags = [line for line in f.read_text().splitlines() if line.startswith("tags:")]
            self.assertEqual(len(tags), 1, f)
            self.assertRegex(tags[0], r"\b(trigger|behaviour)\b", f)


if __name__ == "__main__":
    unittest.main()
