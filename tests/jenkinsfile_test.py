#!/usr/bin/env python3
"""Tests for the template's Jenkinsfile and the `jenkinsfile` answer: run
`python3 tests/jenkinsfile_test.py` (needs jinja2, uv and git).

Archive and StageTimeouts render the Jenkinsfile with jinja2, as Copier would, for `ci: jenkins`
(Archive with each gate that has a report, StageTimeouts with every combination of the answers
that decide which stages render), and read the rendered pipeline's text.

Jenkinsfile renders the template with Copier from a scratch template repository holding this
checkout's copier.yml, template/ and init/ (uncommitted changes included) in two commits: the
second changes the template Jenkinsfile's first line. A project is rendered at the first commit,
its Jenkinsfile's first line edited and committed, and then updated to the second, so an update
that rewrites the file shows, and one that leaves it alone keeps the edit byte for byte. An
update to the render's own commit would replay the edit either way."""
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import jinja2

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = next((ROOT / "template").glob("*Jenkinsfile*"))
# The answers the Jenkinsfile reads besides `gate`, as copier.yml's Jenkins block would give them.
ANSWERS = {"jenkins_agent_label": "linux", "jenkins_notify_email": "", "release": False,
           "jenkins_release_credential": "", "jenkins_status_read_credential": "",
           "jenkins_status_login": "x-ci[bot]"}


def render(gate: str, **answers) -> str:
    """The Jenkinsfile rendered for `gate`, with `answers` over ANSWERS; a variable the template
    reads that neither gives fails the render rather than rendering empty."""
    env = jinja2.Environment(keep_trailing_newline=True, undefined=jinja2.StrictUndefined)
    return env.from_string(TEMPLATE.read_text(encoding="utf-8")).render(gate=gate, **{**ANSWERS, **answers})


class Archive(unittest.TestCase):
    def test_archives_both_reports_and_allows_neither(self):
        for gate in ("python", "own"):
            with self.subTest(gate=gate):
                steps = re.findall(r"(?m)^\s*archiveArtifacts\b.*$", render(gate))
                self.assertEqual(len(steps), 1, steps)
                patterns = re.search(r"artifacts: '([^']*)'", steps[0]).group(1)
                self.assertEqual({p.strip() for p in patterns.split(",")}, {"quality.md", "quality.json"})
                self.assertIn("allowEmptyArchive: true", steps[0])


def function(text: str, signature: str) -> str:
    """The body of the top-level Groovy function that `signature` opens in `text`, up to the
    first line that is a lone closing brace."""
    return text.split(signature + " {\n", 1)[1].split("\n}\n", 1)[0]


class StageTimeouts(unittest.TestCase):
    COMBINATIONS = [dict(gate=g, release=r, jenkins_status_read_credential=c, jenkins_release_credential="rel")
                    for g in ("python", "own") for r in (False, True) for c in ("", "rd")]

    def test_the_map_names_exactly_the_rendered_stages_and_each_stage_takes_its_bound_from_it(self):
        for answers in self.COMBINATIONS:
            with self.subTest(**answers):
                text = render(**answers)
                entry = r"(?m)^\s*'([^']+)': (\d+|packageMinutes(?: \+ \d+)?),$"
                minutes = dict(re.findall(entry, function(text, "Map stageMinutes()")))
                parts = re.split(r"(?m)^ {8}stage\('([^']+)'\) \{\n", text.split("\n    post {")[0])
                stages = dict(zip(parts[1::2], parts[2::2]))
                self.assertEqual(set(stages), set(minutes))
                self.assertEqual(len(stages), len(parts) // 2, "a stage name rendered twice")
                for name, body in stages.items():
                    bounds = re.findall(r"timeout\(time: ([^,]+), unit: 'MINUTES'\)|timeout --kill-after=\S+ (\S+)",
                                        body)
                    if name == "Judged at PR":
                        self.assertNotIn("options", body, "a stage timeout would abort where a hung script must judge")
                        self.assertIn(f"def minutes = minutesOf('{name}')", body)
                        self.assertEqual(bounds, [("", "${minutes}m")])
                    else:
                        # The stage's own option; a step inside may hold itself to another stage's
                        # entry (Release's packaging, to Package's), but never to a literal.
                        option = f"options {{ timeout(time: minutesOf('{name}'), unit: 'MINUTES') }}"
                        self.assertEqual(body.count(option), 1, name)
                        for bound, _ in bounds:
                            self.assertRegex(bound, r"^minutesOf\('[^']+'\)$", name)

    def test_release_packages_within_packages_minutes_and_keeps_more_for_publish(self):
        text = render("own", release=True, jenkins_release_credential="rel")
        body = function(text, "Map stageMinutes()")
        self.assertRegex(body, r"(?m)^\s*int packageMinutes = \d+$")
        self.assertRegex(body, r"(?m)^\s*'Package': packageMinutes,$")
        self.assertRegex(body, r"(?m)^\s*'Release': packageMinutes \+ [1-9]\d*,$")
        release = text.split("        stage('Release') {\n", 1)[1]
        self.assertRegex(release,
                         r"timeout\(time: minutesOf\('Package'\), unit: 'MINUTES'\) \{\n\s*sh 'scripts/package'\n")
        self.assertLess(release.index("sh 'scripts/package'"), release.index("scripts/release publish"))

    def test_the_build_timeout_is_the_stages_sum_plus_a_margin(self):
        text = render("own", release=True, jenkins_release_credential="rel", jenkins_status_read_credential="rd")
        options = text.split("\n    options {\n", 1)[1].split("\n    }\n", 1)[0]
        self.assertEqual(re.findall(r"timeout\(time: ([^,]+),", options), ["buildMinutes()"])
        body = function(text, "int buildMinutes()")
        self.assertIn("for (int minutes in stageMinutes().values())", body)
        self.assertIn("total += minutes", body)

    def test_a_stage_the_map_lacks_fails_the_build_naming_it(self):
        body = function(render("own"), "int minutesOf(String stage)")
        self.assertIn("def minutes = stageMinutes()[stage]", body)
        self.assertRegex(body, r"if \(minutes == null\) \{\n\s*error\(\"[^\"]*\$\{stage\}[^\"]*\"\)")


# tests/lint-workflows' pin; a new Copier release reaches CI only by a commit.
COPIER = "copier@9.19.1"
ENV = {**os.environ, "GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": "user.name",
       "GIT_CONFIG_VALUE_0": "t", "GIT_CONFIG_KEY_1": "user.email", "GIT_CONFIG_VALUE_1": "t@t"}
JENKINS = ["ci=jenkins", "gate=own", "jenkins_status_login=x-ci[bot]", "automerge=true"]
EDITED = "// The repo's own pipeline\n"


def run(*args, cwd):
    """Runs a command in `cwd`, failing the test with its output when it exits non-zero."""
    p = subprocess.run(args, cwd=cwd, env=ENV, capture_output=True, text=True)
    if p.returncode:
        raise AssertionError(f"{' '.join(args)} exited {p.returncode}:\n{p.stdout}{p.stderr}")
    return p.stdout


class Jenkinsfile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.tmp = Path(tmp.name)
        cls.src = cls.tmp / "template"
        cls.src.mkdir()
        files = run("git", "ls-files", "-co", "--exclude-standard", "-z", "--", "copier.yml", "template", "init",
                    cwd=ROOT).split("\0")
        for rel in filter(None, files):
            if (ROOT / rel).exists():
                (cls.src / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT / rel, cls.src / rel)
        run("git", "init", "-q", cwd=cls.src)
        run("git", "add", "--all", cwd=cls.src)
        run("git", "commit", "-qm", "first", cwd=cls.src)
        cls.first = run("git", "rev-parse", "HEAD", cwd=cls.src).strip()
        jenkinsfile = next((cls.src / "template").glob("*Jenkinsfile*.jinja"))
        lines = jenkinsfile.read_text().splitlines(keepends=True)
        jenkinsfile.write_text("// The template's new first line\n" + "".join(lines[1:]))
        run("git", "commit", "-qam", "second", cwd=cls.src)

    def render(self, answers, ref="HEAD"):
        """Renders the template at `ref` with `answers` (name=value strings) into a new git
        repository, commits it, and returns its path."""
        dst = Path(tempfile.mkdtemp(dir=self.tmp))
        data = [a for answer in ["repo=o/r", "tracker=scratch", *answers] for a in ("-d", answer)]
        run("uvx", "--quiet", COPIER, "copy", "--quiet", "--trust", "--defaults", "--skip-tasks",
            "--vcs-ref", ref, *data, str(self.src), str(dst), cwd=self.tmp)
        run("git", "init", "-q", cwd=dst)
        run("git", "add", "--all", cwd=dst)
        run("git", "commit", "-qm", "render", cwd=dst)
        return dst

    def edited_then_updated(self, answers, update_answers=()):
        """Renders at the template's first commit, replaces the Jenkinsfile's first line with
        EDITED and commits, updates to the second commit with `update_answers`, and returns
        the edited Jenkinsfile and the one the update left."""
        dst = self.render(answers, ref=self.first)
        jenkinsfile = dst / "Jenkinsfile"
        lines = jenkinsfile.read_text().splitlines(keepends=True)
        edited = EDITED + "".join(lines[1:])
        jenkinsfile.write_text(edited)
        run("git", "commit", "-qam", "edit", cwd=dst)
        data = [a for answer in update_answers for a in ("-d", answer)]
        run("uvx", "--quiet", COPIER, "update", "--quiet", "--trust", "--defaults", "--skip-tasks",
            "--vcs-ref", "HEAD", *data, cwd=dst)
        return edited, jenkinsfile.read_text()

    def ci_and_merging(self, dst):
        """Returns the text of the rendered docs/agents/README.md's "CI and merging" section, up to the next
        heading."""
        text = (dst / "docs/agents/README.md").read_text()
        return text.split("## CI and merging", 1)[1].split("\n## ", 1)[0]

    def test_update_leaves_an_owned_jenkinsfile_as_edited(self):
        edited, updated = self.edited_then_updated([*JENKINS, "jenkinsfile=own"])
        self.assertEqual(updated, edited)

    def test_update_brings_the_templates_change_to_a_jenkinsfile_it_keeps(self):
        edited, updated = self.edited_then_updated(JENKINS)
        self.assertNotEqual(updated, edited)
        self.assertIn("The template's new first line", updated)

    def test_update_answering_own_takes_over_a_jenkinsfile_the_template_kept(self):
        edited, updated = self.edited_then_updated(JENKINS, ["jenkinsfile=own"])
        self.assertEqual(updated, edited)

    def test_jenkinsfile_is_asked_only_with_jenkins(self):
        dst = self.render(["ci=github-actions", "gate=own"])
        answers = (dst / ".copier-answers.yml").read_text()
        self.assertNotRegex(answers, r"(?m)^jenkinsfile:")
        self.assertIn("jenkinsfile: template", (self.render(JENKINS) / ".copier-answers.yml").read_text())

    def test_docs_leave_an_owned_jenkinsfiles_judging_to_it_and_name_the_status(self):
        owned = self.ci_and_merging(self.render([*JENKINS, "jenkinsfile=own"]))
        kept = self.ci_and_merging(self.render(JENKINS))
        self.assertNotIn("since its last successful build", owned)
        self.assertIn("repo's own `Jenkinsfile`", owned)
        self.assertIn("since its last successful build", kept)
        for section in (owned, kept):
            self.assertIn("continuous-integration/jenkins/pr-head", section)

    def test_docs_name_no_stage_of_the_templates_jenkinsfile_for_an_owned_one(self):
        releasing = [*JENKINS, "release=true", "jenkins_release_credential=c"]
        owned = (self.render([*releasing, "jenkinsfile=own"]) / "docs/agents/README.md").read_text()
        kept = (self.render(releasing) / "docs/agents/README.md").read_text()
        for stage in ("archived with the build", "Release stage", "Version stage"):
            self.assertNotIn(stage, owned)
            self.assertIn(stage, kept)


if __name__ == "__main__":
    unittest.main()
