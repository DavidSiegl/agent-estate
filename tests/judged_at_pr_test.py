#!/usr/bin/env python3
"""Tests for Judged at PR, the Jenkins stage by which a build of main whose tree a pull
request build already passed skips the gate: run `python3 tests/judged_at_pr_test.py`
(needs jinja2, which renders the template as Copier would, and jq). Render tests render the
Jenkinsfile, docs/agents/README.md and the script's path with and without the
jenkins_github_app_credential answer. Script tests run ci/judged-at-pr.sh, straight from
template/, in a scratch repository whose HEAD has a parent that main last built
successfully, against a fake `gh` that answers from JSON fixtures a test writes."""
import json
import os
import re
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

import jinja2

ROOT = Path(__file__).resolve().parent.parent
JENKINSFILE = next((ROOT / "template").glob("*Jenkinsfile*.jinja"))
README = ROOT / "template" / "docs" / "agents" / "README.md.jinja"
SCRIPT_DIR = next((ROOT / "template").glob("*jenkins_github_app_credential*ci*"))
SCRIPT = SCRIPT_DIR / "judged-at-pr.sh"
ENV = {**os.environ, "GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": "user.name",
       "GIT_CONFIG_VALUE_0": "t", "GIT_CONFIG_KEY_1": "user.email", "GIT_CONFIG_VALUE_1": "t@t"}
TRUSTED = "jenkins-app[bot]"
CONTEXT = "continuous-integration/jenkins/pr-head"
# A gh that answers `gh api ENDPOINT --jq FILTER` by running FILTER through jq over
# $GH_FIXTURES/<pulls|commit|compare|statuses>.json, picked by ENDPOINT's shape, and exits 1
# with an HTTP error on stderr when $GH_FAIL names that fixture. jq, like gh's own, reads env.
FAKE_GH = r"""#!/bin/sh
[ "$1" = api ] && [ "$3" = --jq ] || { echo "unexpected gh $*" >&2; exit 3; }
case $2 in
*/pulls) f=pulls ;;
*/git/commits/*) f=commit ;;
*/compare/*) f=compare ;;
*/statuses*) f=statuses ;;
*) echo "unexpected endpoint $2" >&2; exit 3 ;;
esac
if [ "${GH_FAIL:-}" = "$f" ]; then echo "HTTP 502: Bad Gateway" >&2; exit 1; fi
exec jq -r "$4" "$GH_FIXTURES/$f.json"
"""
# The reason the script gives when it found no passing build to trust; a negative case that
# ends with it got through every gh call, rather than stopping on one the fake did not expect.
NOT_JUDGED = "no pull request build by"


def render(path, **answers):
    """``path``'s text rendered with the answers of a Jenkins render with gate own, plus
    ``answers``; an answer left out is absent, as jinja2 renders an undefined name empty."""
    base = {"ci": "jenkins", "gate": "own", "jenkins_agent_label": "untrusted",
            "jenkins_status_login": TRUSTED, "release": False, "automerge": False}
    return jinja2.Environment(keep_trailing_newline=True).from_string(path.read_text()).render(
        **{**base, **answers})


def stages(jenkinsfile):
    """The stages of a rendered Jenkinsfile, by name, each the text from its stage( line to
    the next stage's or the end of stages."""
    parts = re.split(r"(?m)^ {8}stage\('([^']+)'\)", jenkinsfile.split("\n    post {")[0])
    return dict(zip(parts[1::2], parts[2::2]))


SKIPPED_WHEN_JUDGED = "when { expression { return env.JUDGED_AT_PR != 'true' } }"


class Render(unittest.TestCase):
    def test_with_the_credential_main_alone_asks_and_change_and_gate_skip_on_its_say_so(self):
        for release in (False, True):
            with self.subTest(release=release):
                s = stages(render(JENKINSFILE, jenkins_github_app_credential="app", release=release,
                                  jenkins_release_credential="c"))
                names = list(s)
                self.assertEqual(names[0], "Judged at PR")
                self.assertIn("when { branch 'main' }", s["Judged at PR"])
                self.assertIn("env.JUDGED_AT_PR = 'true'", s["Judged at PR"])
                for name in ("Change", "Gate"):
                    self.assertIn(SKIPPED_WHEN_JUDGED, s[name], name)
                for name in names:
                    if name not in ("Change", "Gate"):
                        self.assertNotIn("JUDGED_AT_PR !=", s[name], name)
                if release:
                    self.assertIn("Package", names)
                    self.assertIn("when { branch 'main' }", s["Release"])

    def test_without_the_credential_no_stage_renders_and_change_and_gate_always_run(self):
        for answers in ({}, {"jenkins_github_app_credential": ""}):
            with self.subTest(answers=answers):
                text = render(JENKINSFILE, **answers)
                self.assertNotIn("Judged at PR", stages(text))
                self.assertNotIn("JUDGED_AT_PR", text)
                self.assertNotIn("usernamePassword", text)
                self.assertNotIn("PR_STATUS_CREATOR", text)

    def test_the_stage_binds_the_app_credential_as_the_token_and_nothing_else(self):
        stage = stages(render(JENKINSFILE, jenkins_github_app_credential="app-cred"))["Judged at PR"]
        bindings = re.findall(r"withCredentials\(\[(.*?)\]\)", stage, re.S)
        self.assertEqual(len(bindings), 1)
        self.assertEqual(re.sub(r"\s+", " ", bindings[0]),
                         "usernamePassword(credentialsId: 'app-cred', usernameVariable: 'GITHUB_APP',"
                         " passwordVariable: 'GH_TOKEN')")
        self.assertIn("timeout --kill-after=30s 10m ci/judged-at-pr.sh", stage)
        self.assertNotIn("options", stage, "a stage timeout would abort where a hung script must judge")

    def test_the_trusted_login_is_rendered_once_into_the_jenkinsfile_never_the_script(self):
        login = "other-app[bot]"
        text = render(JENKINSFILE, jenkins_github_app_credential="app", jenkins_status_login=login)
        self.assertEqual(text.count(login), 1)
        self.assertIn(f"PR_STATUS_CREATOR = '{login}'", stages(text)["Judged at PR"])
        self.assertFalse(SCRIPT.name.endswith(".jinja"), "the script is copied as it is, not rendered")
        self.assertNotRegex(SCRIPT.read_text(), r"[a-z0-9-]+\[bot\]", "a login written into the script")

    def test_the_script_ships_only_with_the_credential(self):
        name = jinja2.Template(SCRIPT_DIR.name)
        self.assertEqual(name.render(ci="jenkins", jenkins_github_app_credential="app"), "ci")
        self.assertEqual(name.render(ci="jenkins", jenkins_github_app_credential=""), "")
        self.assertEqual(name.render(ci="github-actions", jenkins_github_app_credential="app"), "")
        self.assertTrue(SCRIPT.stat().st_mode & stat.S_IXUSR, "the stage runs it as a command")

    def test_the_docs_say_main_skips_the_gate_on_a_tree_a_pull_request_build_passed(self):
        claim = "a build of `main` whose tree it passed skips the gate"
        self.assertIn(claim, " ".join(render(README, jenkins_github_app_credential="app").split()))
        self.assertNotIn("whose tree it passed", render(README))


class Script(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.root = self.tmp / "repo"
        self.root.mkdir()
        self.git("init", "-q", "-b", "main")
        (self.root / "x").write_text("1")
        self.git("add", "x")
        self.git("commit", "-qm", "built")
        self.parent = self.rev("HEAD")
        (self.root / "x").write_text("2")
        self.git("commit", "-qam", "merged")
        self.tree = self.rev("HEAD^{tree}")
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        gh = self.bin / "gh"
        gh.write_text(FAKE_GH)
        gh.chmod(0o755)
        self.fixtures = self.tmp / "fixtures"
        self.fixtures.mkdir()
        # One pull request into main, number 5, whose head has HEAD's tree on top of the last
        # build; each test gives it statuses.
        self.head = "a" * 40
        self.fixture("pulls", [{"number": 5, "base": {"ref": "main"}, "head": {"sha": self.head}}])
        self.fixture("commit", {"sha": self.head, "tree": {"sha": self.tree}})
        self.fixture("compare", {"status": "ahead"})

    def git(self, *args):
        subprocess.run(["git", "-C", self.root, *args], check=True, env=ENV, capture_output=True)

    def rev(self, name):
        return subprocess.run(["git", "-C", self.root, "rev-parse", name], check=True, env=ENV,
                              capture_output=True, text=True).stdout.strip()

    def fixture(self, name, body):
        (self.fixtures / f"{name}.json").write_text(json.dumps(body))

    def statuses(self, *entries):
        """Give the pull request's head these (state, creator login[, build job]) statuses on
        pr-head, newest first, as GitHub lists them; the build job, PR-5 unless given, is the
        multibranch branch job the status's target URL links."""
        self.fixture("statuses", [
            {"context": CONTEXT, "state": e[0], "creator": {"login": e[1]},
             "target_url": f"https://jenkins.example/job/repo/job/{e[2] if len(e) > 2 else 'PR-5'}/3/display/redirect"}
            for e in entries])

    def assertNotJudged(self, reason=NOT_JUDGED, **env):
        r = self.judge(**env)
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn(reason, r.stderr)

    def judge(self, **env):
        return subprocess.run([SCRIPT], cwd=self.root, capture_output=True, text=True,
                              env={**ENV, "PATH": f"{self.bin}:{os.environ['PATH']}",
                                   "GH_FIXTURES": str(self.fixtures), "PR_STATUS_CREATOR": TRUSTED,
                                   "GIT_PREVIOUS_SUCCESSFUL_COMMIT": self.parent, **env})

    def test_a_pass_by_the_trusted_login_on_heads_tree_is_judged(self):
        self.statuses(("success", TRUSTED), ("pending", TRUSTED))
        r = self.judge()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("the head of pull request 5", r.stdout)

    def test_a_pass_by_another_login_is_not_judged(self):
        self.statuses(("success", "someone-else"), ("failure", TRUSTED))
        self.assertNotJudged()
        self.statuses(("success", "someone-else"))
        self.assertNotJudged()

    def test_no_pr_head_status_is_not_judged(self):
        self.statuses()
        self.assertNotJudged()
        self.fixture("statuses", [{"context": "other", "state": "success", "creator": {"login": TRUSTED},
                                   "target_url": "https://jenkins.example/job/repo/job/PR-5/3/"}])
        self.assertNotJudged()

    def test_a_pass_by_another_pull_requests_build_of_the_same_head_is_not_judged(self):
        # The head is also another pull request's, into another branch, whose newer build passed;
        # PR-55 shares PR-5's digits.
        for job in ("PR-7", "PR-55"):
            with self.subTest(job=job):
                self.statuses(("success", TRUSTED, job), ("failure", TRUSTED))
                self.assertNotJudged()
        self.statuses(("failure", TRUSTED, "PR-7"), ("success", TRUSTED))
        self.assertEqual(self.judge().returncode, 0)

    def test_gh_failing_is_not_judged_naming_its_error(self):
        self.statuses(("success", TRUSTED))
        for endpoint in ("pulls", "commit", "compare", "statuses"):
            with self.subTest(endpoint=endpoint):
                r = self.judge(GH_FAIL=endpoint)
                self.assertNotEqual(r.returncode, 0)
                self.assertIn("HTTP 502", r.stderr)
                self.assertNotIn(NOT_JUDGED, r.stderr, "a failing call read as no passing build")

    def test_no_pull_request_into_main_is_not_judged(self):
        self.statuses(("success", TRUSTED))
        self.fixture("pulls", [{"number": 5, "base": {"ref": "x"}, "head": {"sha": self.head}}])
        self.assertNotJudged()
        self.fixture("pulls", [])
        self.assertNotJudged()

    def test_a_pass_on_another_tree_or_since_another_build_is_not_judged(self):
        self.statuses(("success", TRUSTED))
        self.assertNotJudged("not of HEAD^1", GIT_PREVIOUS_SUCCESSFUL_COMMIT="")
        self.fixture("compare", {"status": "diverged"})
        self.assertNotJudged()
        self.fixture("compare", {"status": "ahead"})
        self.fixture("commit", {"sha": self.head, "tree": {"sha": "b" * 40}})
        self.assertNotJudged()

    def test_an_empty_trusted_login_trusts_nobody(self):
        self.statuses(("success", ""))
        r = self.judge(PR_STATUS_CREATOR="")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("PR_STATUS_CREATOR is empty", r.stderr)


if __name__ == "__main__":
    unittest.main()
