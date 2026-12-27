#!/usr/bin/env python3
"""Tests for readme-sync.py: run `python3 readme-sync_test.py`. Each test feeds
the hook a `gh pr create` from branch `b` of a scratch repo with no remote,
so the base is the local `main`. Its README names `plugins/x/hooks/hooks.json`,
`init/apply.py` and the directory `skills/`."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().with_name("readme-sync.py")
README = """# r

- `plugins/x/hooks/hooks.json` is described [here](init/apply.py).
- `skills/` holds the skills. Run `uvx copier copy` or see `~/.claude/settings.json`.
"""
ENV = {**os.environ, "GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": "user.name",
       "GIT_CONFIG_VALUE_0": "t", "GIT_CONFIG_KEY_1": "user.email", "GIT_CONFIG_VALUE_1": "t@t"}
PR = "gh pr create --fill"


class ReadmeSync(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git("init", "-q", "-b", "main")
        self.write("README.md", README)
        for f in ("plugins/x/hooks/hooks.json", "init/apply.py", "skills/a/SKILL.md", "other.txt"):
            self.write(f, "1\n")
        self.git("add", ".")
        self.git("commit", "-qm", "init")
        self.git("switch", "-qc", "b")

    def git(self, *args):
        subprocess.run(["git", "-C", self.root, *args], check=True, env=ENV, capture_output=True)

    def write(self, rel, text):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def commit(self, rel, text="2\n"):
        self.write(rel, text)
        self.git("add", rel)
        self.git("commit", "-qm", rel)

    def hook(self, cmd=PR, cwd=None):
        payload = json.dumps({"tool_input": {"command": cmd}, "cwd": str(cwd or self.root)})
        # hooks.json gives the hook 10 s; past that Claude Code lets the command through.
        r = subprocess.run([HOOK], input=payload, capture_output=True, text=True, timeout=10)
        return r.returncode, r.stderr

    def test_other_commands_pass(self):
        self.commit("init/apply.py")
        self.assertEqual(self.hook("git commit -m x")[0], 0)
        self.assertEqual(self.hook("gh pr view")[0], 0)
        self.assertEqual(self.hook("git push -u origin b")[0], 0)

    def test_command_only_mentioning_pr_create_passes(self):
        self.commit("init/apply.py")
        for cmd in ("git commit -m 'refused 9 gh pr create calls'",
                    "gh issue create --title 'flaky pr create'",
                    "grep -n 'gh pr create' hooks/*.py",
                    "python3 -c 'print(\"gh pr create\")'",
                    "git commit -m \"fix; gh pr create later\"",
                    "cat > f <<'X'\ngh pr create --fill\nX"):
            self.assertEqual(self.hook(cmd)[0], 0, cmd)

    def test_pr_create_found_where_a_command_starts(self):
        self.commit("init/apply.py")
        for cmd in ("cd /x && gh pr create --fill", "git push -u origin b; gh pr create --fill",
                    "git push -u origin b 2>&1 | tail -3 && gh pr create --fill",
                    "true\ngh pr create --fill", "GH_REPO=o/r gh pr create --fill",
                    "url=$(gh pr create --fill)", "gh  pr  create --fill",
                    "gh -R o/r pr create --fill", "gh --repo o/r pr create --fill",
                    "gh --repo=o/r pr create --fill", "env GH_REPO=o/r gh pr create --fill",
                    "command gh pr create --fill", "/usr/bin/gh pr create --fill",
                    "time gh pr create --fill", "timeout 60 gh pr create --fill",
                    "if true; then gh pr create --fill; fi", "{ gh pr create --fill; }",
                    "! gh pr create --fill", "for r in a; do gh pr create --fill; done",
                    "X=\"a b\" gh pr create --fill", "X='a b' gh pr create --fill",
                    "X=\"a\"b gh pr create --fill", "PATH=\"$HOME\"/bin:$PATH gh pr create --fill",
                    "X=a\"b c\" gh pr create --fill", "X= gh pr create --fill",
                    "X=$(pwd) gh pr create --fill", "PATH=$(pwd)/bin:$PATH gh pr create --fill",
                    "X=$(cat t) gh pr create --fill", "bash -c 'gh pr create --fill'",
                    "git commit -m \"Fix heredoc\n\ncat <<EOF now read\"\ngh pr create --fill",
                    "echo $((1<<N))\ngh pr create --fill",
                    "echo " + "$(" * 1000 + "x" + ")" * 1000 + "\ngh pr create --fill"):
            self.assertEqual(self.hook(cmd)[0], 2, cmd)

    def test_pr_create_found_past_a_long_run_of_quoted_assignments(self):
        # Review 35, S3: a value both quoted and \S* backtracked 2^n ways.
        self.commit("init/apply.py")
        run = " ".join(f'V{i}="x"' for i in range(40))
        self.assertEqual(self.hook(f"env {run} make test; gh pr create --fill")[0], 2)

    def test_pr_create_found_past_a_long_quote_heavy_heredoc(self):
        # Review 35, F6: a value that ran on past `;` made the search quadratic.
        self.commit("init/apply.py")
        js = 'n="1",m="2";' * 10000
        self.assertEqual(self.hook(f"cat > f.js <<'X'\n{js}\nX\ngh pr create --fill")[0], 2)

    def test_many_unterminated_heredocs_pass_in_time(self):
        # Each `<<X` with no X line used to be searched to the end of the text.
        self.commit("init/apply.py")
        self.assertEqual(self.hook("cat <<X\nab\n" * 20000)[0], 0)

    def test_unclosed_deep_substitutions_do_not_crash_the_hook(self):
        # Review 35, F9: _scan recursed once per `$(`.
        self.commit("init/apply.py")
        self.assertEqual(self.hook("echo " + "$(" * 1000 + "\ngh pr create --fill")[0], 0)

    def test_unnamed_file_passes(self):
        self.commit("other.txt")
        self.assertEqual(self.hook()[0], 0)

    def test_named_file_refused(self):
        self.commit("init/apply.py")
        rc, err = self.hook()
        self.assertEqual(rc, 2)
        self.assertIn("init/apply.py", err)
        self.assertIn("README_SYNC=checked", err)

    def json_on_main(self, rel, doc):
        """Puts doc, as JSON, at rel on main, and switches back to b."""
        self.git("switch", "-q", "main")
        self.commit(rel, json.dumps(doc))
        self.git("switch", "-q", "b")
        self.git("merge", "-q", "main")

    def test_named_json_raising_only_version_passes(self):
        # plugin-version.py requires the raise, so it says nothing the README could describe.
        self.json_on_main("plugins/x/hooks/hooks.json", {"name": "x", "version": "1.0.0"})
        self.commit("plugins/x/hooks/hooks.json", json.dumps({"name": "x", "version": "1.0.1"}, indent=2))
        self.assertEqual(self.hook()[0], 0)

    def test_named_json_changing_more_than_version_refused(self):
        self.json_on_main("plugins/x/hooks/hooks.json", {"name": "x", "version": "1.0.0"})
        self.commit("plugins/x/hooks/hooks.json", json.dumps({"name": "y", "version": "1.0.1"}))
        self.assertEqual(self.hook()[0], 2)

    def test_named_file_not_json_refused(self):
        self.commit("plugins/x/hooks/hooks.json", "not json\n")
        self.assertEqual(self.hook()[0], 2)

    def test_whole_branch_counts(self):
        self.commit("init/apply.py")
        self.commit("other.txt")
        self.assertEqual(self.hook()[0], 2)

    def test_named_by_suffix_refused(self):
        self.git("switch", "-q", "main")
        self.commit("README.md", README.replace("plugins/x/hooks/hooks.json", "hooks/hooks.json"))
        self.git("switch", "-q", "b")
        self.git("rebase", "-q", "main")
        self.commit("plugins/x/hooks/hooks.json")
        self.assertEqual(self.hook()[0], 2)

    def test_readme_in_branch_passes(self):
        self.commit("init/apply.py")
        self.commit("README.md", README + "more\n")
        self.assertEqual(self.hook()[0], 0)

    def test_checked_passes(self):
        self.commit("init/apply.py")
        self.assertEqual(self.hook("README_SYNC=checked " + PR)[0], 0)

    def test_base_other_than_default_passes(self):
        self.git("branch", "dev", "main")
        self.commit("init/apply.py")
        self.assertEqual(self.hook("gh pr create --base dev --fill")[0], 0)
        self.assertEqual(self.hook("gh pr create -B dev --fill")[0], 0)
        self.assertEqual(self.hook("gh pr create --base=main --fill")[0], 2)

    def test_head_names_the_branch_judged(self):
        # As lead opens a batch's pull request: from a checkout on main, naming the branch.
        self.commit("init/apply.py")
        self.git("switch", "-q", "main")
        for cmd in ("gh pr create --head b --fill", "gh pr create -H b --fill",
                    "gh pr create --head=b --fill", "gh pr create --head owner:b --fill"):
            self.assertEqual(self.hook(cmd)[0], 2, cmd)
        self.assertEqual(self.hook("gh pr create --head main --fill")[0], 0)

    def test_head_readme_read_at_that_branch(self):
        # main's README names other.txt only after b forked, so b's README does not;
        # judged from main's checkout, b's change to other.txt must still pass.
        self.commit("other.txt")
        self.git("switch", "-q", "main")
        self.commit("README.md", README + "- `other.txt`\n")
        self.assertEqual(self.hook("gh pr create --head b --fill")[0], 0)

    def test_head_unknown_passes(self):
        self.commit("init/apply.py")
        self.assertEqual(self.hook("gh pr create --head nosuch --fill")[0], 0)

    def test_directory_add_and_delete_refused_modify_passes(self):
        self.commit("skills/a/SKILL.md")
        self.assertEqual(self.hook()[0], 0)
        self.commit("skills/b/SKILL.md")
        self.assertEqual(self.hook()[0], 2)

    def test_directory_delete_refused(self):
        self.git("rm", "-q", "skills/a/SKILL.md")
        self.git("commit", "-qm", "rm")
        self.assertEqual(self.hook()[0], 2)

    def test_subdirectory_cwd(self):
        self.commit("init/apply.py")
        self.assertEqual(self.hook(cwd=self.root / "init")[0], 2)

    def test_no_readme_passes(self):
        self.git("rm", "-q", "README.md")
        self.git("commit", "-qm", "no readme")
        self.commit("init/apply.py")
        self.assertEqual(self.hook()[0], 0)

    def check(self, *args, cwd=None):
        r = subprocess.run([HOOK, *args], cwd=cwd or self.root, capture_output=True, text=True, timeout=10)
        return r.returncode, r.stderr

    def test_check_judges_a_range(self):
        self.commit("other.txt")
        self.assertEqual(self.check("main", "b"), (0, ""))
        self.commit("init/apply.py")
        self.git("switch", "-q", "main")
        code, err = self.check("main", "b")
        self.assertEqual(code, 1)
        self.assertIn("init/apply.py", err)
        self.assertNotIn("pull request", err)

    def test_check_that_cannot_judge_says_so(self):
        for args in (("main", "nosuch"), ("main",)):
            code, err = self.check(*args)
            self.assertEqual(code, 2)
            self.assertIn("readme-sync.py", err)

    def test_check_of_a_name_that_is_not_utf8_cannot_judge(self):
        self.commit(os.fsdecode(b"\xff.txt"))
        code, err = self.check("main", "b")
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", err)

    def test_outside_a_repo_and_bad_input_pass(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.hook(cwd=d)[0], 0)
        r = subprocess.run([HOOK], input="not json", capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
