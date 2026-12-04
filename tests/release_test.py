#!/usr/bin/env python3
"""Tests for the template's scripts/release: run `python3 tests/release_test.py`.
Each test runs it, straight from template/, in a scratch repository on branch
`change`, cut from a `main` that a bare origin also holds, with pyproject.toml's
[project] version 0.9.0 there. `due` and `publish` run against a fake `gh` that records
its calls and answers from the releases a test gives it."""
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = next((ROOT / "template").glob("*scripts*/*release*"))
ENV = {**os.environ, "GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": "user.name",
       "GIT_CONFIG_VALUE_0": "t", "GIT_CONFIG_KEY_1": "user.email", "GIT_CONFIG_VALUE_1": "t@t"}
# A gh that answers `release view [TAG]` from $RELEASES (tags, newest first, one per
# line), exits 1 with $GH_FAIL on stderr when that is set, and appends every
# `release create` call's arguments to $GH_LOG as one line, each newline in them as \r.
FAKE_GH = r"""#!/bin/sh
if [ -n "${GH_FAIL:-}" ]; then echo "$GH_FAIL" >&2; exit 1; fi
case "$1 $2" in
"release view")
    shift 2
    case "${1:-}" in
    -*|"") tag=$(printf '%s' "$RELEASES" | head -n 1) ;;
    *) tag=$(printf '%s\n' "$RELEASES" | grep -x -- "$1") ;;
    esac
    [ -n "$tag" ] || { echo "release not found" >&2; exit 1; }
    echo "$tag" ;;
"release create") shift 2; printf '%s' "$*" | tr '\n' '\r' >> "$GH_LOG"; echo >> "$GH_LOG" ;;
*) echo "unexpected gh $*" >&2; exit 3 ;;
esac
"""


def pyproject(version):
    """A pyproject.toml whose [project] has ``version``, between tables whose own
    version lines must not be taken for it."""
    return (f'[tool.other]\nversion = "9.9.9"\n\n[project]\nname = "p"\n'
            f'version = "{version}"\n\n[tool.x]\nversion = "8"\n')


class Release(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.root = self.tmp / "repo"
        self.root.mkdir()
        origin = self.tmp / "origin.git"
        self.git("init", "-q", "--bare", str(origin))
        self.git("init", "-q", "-b", "main")
        self.commit({"pyproject.toml": pyproject("0.9.0"), "p/cli.py": "1"}, "base")
        self.git("remote", "add", "origin", str(origin))
        self.git("push", "-q", "origin", "main")
        self.git("switch", "-qc", "change")
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        gh = self.bin / "gh"
        gh.write_text(FAKE_GH)
        gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
        self.gh_log = self.tmp / "gh.log"

    def git(self, *args):
        subprocess.run(["git", "-C", self.root, *args], check=True, env=ENV, capture_output=True)

    def write(self, rel, text):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        return p

    def commit(self, files, message="c"):
        for rel, text in files.items():
            self.write(rel, text)
        self.git("add", "--all")
        self.git("commit", "-qm", message)

    def on_main(self, files, remove=()):
        """Commits ``files``, and the removal of those paths in ``remove`` it has, on main, pushes
        it, and cuts ``change`` afresh from it."""
        self.git("switch", "-q", "main")
        for rel in remove:
            self.git("rm", "-q", "--ignore-unmatch", rel)
        self.commit(files)
        self.git("push", "-q", "origin", "main")
        self.git("switch", "-q", "-C", "change")

    def package(self, body):
        """Gives the repo an executable scripts/package running ``body``."""
        self.write("scripts/package", "#!/bin/sh\nset -e\n" + body).chmod(0o755)

    def run_release(self, *args, releases="", gh_fail=""):
        env = {**ENV, "PATH": f"{self.bin}:{ENV['PATH']}", "RELEASES": releases,
               "GH_FAIL": gh_fail, "GH_LOG": str(self.gh_log)}
        return subprocess.run(["sh", str(SCRIPT), *args], cwd=self.root, env=env,
                              capture_output=True, text=True, check=False)

    def created(self):
        """The arguments of each `gh release create` call, one string per call, each
        newline in them as \r."""
        return self.gh_log.read_bytes().decode().split("\n")[:-1] if self.gh_log.exists() else []

    # --- raised -------------------------------------------------------------

    def test_raised_passes_a_version_greater_number_by_number(self):
        for version in ("0.9.1", "0.10.0", "1.0.0"):
            with self.subTest(version):
                self.commit({"pyproject.toml": pyproject(version), "p/cli.py": version})
                r = self.run_release("raised", "main")
                self.assertEqual((r.returncode, r.stderr), (0, ""))

    def test_raised_fails_a_kept_or_lowered_version_naming_both(self):
        for version in ("0.9.0", "0.8.9"):
            with self.subTest(version):
                self.commit({"pyproject.toml": pyproject(version), "p/cli.py": version})
                r = self.run_release("raised", "main")
                self.assertEqual(r.returncode, 1)
                self.assertIn(f"version is {version}, not greater than 0.9.0 in main's pyproject.toml", r.stderr)

    def test_raised_passes_a_change_to_exempt_paths_alone(self):
        only = ["docs/agents/README.md", "README.md", "TODO.md", "CLAUDE.md", "tests/test_x.py",
                "scripts/gate", "scripts/release", "Jenkinsfile", ".github/workflows/automerge.yml",
                ".gitignore", ".copier-answers.yml", ".release-exempt"]
        self.commit(dict.fromkeys(only, "x"))
        r = self.run_release("raised", "main")
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertIn("nothing to release", r.stdout)

    def test_raised_needs_the_raise_for_any_other_path_beside_exempt_ones(self):
        for path in ("p/cli.py", "uv.lock", "scripts/package", "packaging/README.md",
                     "assets/logo.svg"):
            with self.subTest(path):
                self.commit({"docs/notes.md": path, path: path})
                r = self.run_release("raised", "main")
                self.assertNotEqual(r.returncode, 0)
                self.assertIn("version is 0.9.0, not greater than 0.9.0 in main's pyproject.toml", r.stderr)

    def test_raised_takes_release_exempt_from_the_target_not_the_change(self):
        self.commit({".release-exempt": "# the logo\nassets\n", "assets/logo.svg": "x"})
        r = self.run_release("raised", "main")
        self.assertEqual(r.returncode, 1, "the change's own .release-exempt must not count")
        self.on_main({".release-exempt": "# the logo\nassets\n"})
        self.commit({"assets/logo.svg": "y", "assets/deep/x.png": "y"})
        r = self.run_release("raised", "main")
        self.assertEqual((r.returncode, r.stderr), (0, ""))

    def test_raised_orders_pre_releases_below_their_final_release(self):
        # (main's version, the change's, whether the change's is greater)
        cases = [("1.0.0rc1", "1.0.0", True), ("1.0.0", "1.0.0rc1", False),
                 ("1.0.0rc1", "1.0.0rc2", True), ("1.0.0b2", "1.0.0rc1", True),
                 ("1.0.0a1", "1.0.0b1", True), ("1.0.0.dev1", "1.0.0a1", True),
                 ("1.0.0-rc.1", "1.0.0", True), ("1.0.0", "1.0.0.post1", True),
                 ("1.0.0.post1", "1.0.1rc1", True), ("1.0", "1.0.0", False),
                 ("1.9.0", "1.10.0", True), ("2.0.0", "1.99.99", False)]
        for old, new, greater in cases:
            with self.subTest(old=old, new=new):
                self.on_main({"pyproject.toml": pyproject(old)})
                self.commit({"pyproject.toml": pyproject(new), "p/cli.py": new})
                r = self.run_release("raised", "main")
                self.assertEqual(r.returncode, 0 if greater else 1, r.stderr)

    def test_raised_reads_the_version_however_toml_spells_it(self):
        for line in ('version="1.0.0"', "version = '1.0.0'", 'version = "1.0.0"  # bumped',
                     'version = "1.0.0"\r', '  version = "1.0.0"', '\tversion\t=\t"1.0.0"'):
            with self.subTest(line=line):
                text = f'[project]  # the package\nname = "p"\n{line}\n[tool.x]\nversion = "0"\n'
                self.commit({"pyproject.toml": text, "p/cli.py": line})
                r = self.run_release("raised", "main")
                self.assertEqual((r.returncode, r.stderr), (0, ""))

    def test_raised_reads_a_project_header_however_toml_spells_it(self):
        for header in ("[ project ]", "  [project]", "[project]\r", "[\tproject\t]  # p"):
            with self.subTest(header=header):
                text = f'{header}\nname = "p"\nversion = "1.0.0"\n  [ tool.x ]\nversion = "0"\n'
                self.commit({"pyproject.toml": text, "p/cli.py": header})
                r = self.run_release("raised", "main")
                self.assertEqual((r.returncode, r.stderr), (0, ""))

    def test_raised_reads_each_version_file_and_names_its_bump_tool(self):
        sources = {
            "Cargo.toml": ('[package]\nname = "p"\nversion = "{}"\n[dependencies]\nversion = "0"\n',
                           "cargo set-version --bump"),
            "package.json": ('{{\n  "name": "p",\n  "version": "{}",\n  "dependencies": {{}}\n}}\n',
                             "npm version LEVEL --no-git-tag-version"),
            "VERSION": ("{}\n", "an edit to VERSION"),
        }
        for name, (text, tool) in sources.items():
            with self.subTest(file=name):
                self.on_main({name: text.format("1.0.0")}, remove=["pyproject.toml", *sources])
                self.commit({name: text.format("1.0.0"), "p/cli.py": name})
                r = self.run_release("raised", "main")
                self.assertEqual(r.returncode, 1, r.stderr)
                self.assertIn(f"{name}'s version is 1.0.0, not greater than 1.0.0 in main's {name}", r.stderr)
                self.assertIn(tool, r.stderr)
                self.commit({name: text.format("1.0.1")})
                r = self.run_release("raised", "main")
                self.assertEqual((r.returncode, r.stderr), (0, ""))

    def test_raised_takes_a_cargo_workspace_version_and_the_first_file_holding_one(self):
        workspace = '[workspace]\nmembers = ["a"]\n\n[ workspace.package ]\nversion = "{}"\n'
        self.on_main({"Cargo.toml": workspace.format("1.0.0"),
                      "pyproject.toml": '[project]\nname = "p"\ndynamic = ["version"]\n'})
        self.commit({"Cargo.toml": workspace.format("1.0.0"), "p/cli.py": "2"})
        r = self.run_release("raised", "main")
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("Cargo.toml's version is 1.0.0", r.stderr)

    def test_raised_fails_with_2_on_a_pyproject_without_a_project_version(self):
        self.commit({"pyproject.toml": '[project]\nname = "p"\n'})
        r = self.run_release("raised", "main")
        self.assertEqual(r.returncode, 2)
        self.assertIn("no release version at HEAD", r.stderr)

    def test_raised_judges_against_origins_target_though_a_tag_shadows_its_short_name(self):
        # A tag origin/main on a commit at 0.5.0 would win over refs/remotes/origin/main
        # (0.9.0) if raised read the short name, and let 0.8.0 through as a raise.
        self.commit({"pyproject.toml": pyproject("0.5.0")})
        self.git("tag", "origin/main")
        self.git("reset", "-q", "--hard", "main")
        self.commit({"pyproject.toml": pyproject("0.8.0")})
        r = self.run_release("raised", "main")
        self.assertEqual(r.returncode, 1)
        self.assertIn("version is 0.8.0, not greater than 0.9.0 in main's pyproject.toml", r.stderr)

    def test_raised_fails_with_2_on_a_target_not_fetched(self):
        self.commit({"p/cli.py": "2"})
        r = self.run_release("raised", "nope")
        self.assertEqual(r.returncode, 2)
        self.assertIn("no refs/remotes/origin/nope: fetch nope from origin first", r.stderr)

    def test_raised_reads_the_target_as_fetched_without_reaching_origin(self):
        # As in CI, where the checkout fetched it and no credential is left to fetch again.
        self.commit({"pyproject.toml": pyproject("0.10.0"), "p/cli.py": "2"})
        self.git("remote", "set-url", "origin", str(self.tmp / "unreachable.git"))
        r = self.run_release("raised", "main")
        self.assertEqual((r.returncode, r.stderr), (0, ""))

    # --- package-if-changed -----------------------------------------------

    def test_package_if_changed_runs_scripts_package_for_a_released_path(self):
        self.package("touch packaged\nexit 3\n")
        self.on_main({})
        self.commit({"p/cli.py": "2"})
        r = self.run_release("package-if-changed", "main")
        self.assertEqual(r.returncode, 3)
        self.assertTrue((self.root / "packaged").exists())

    def test_package_if_changed_builds_nothing_for_exempt_paths_alone(self):
        self.package("touch packaged\n")
        self.on_main({})
        self.commit({"README.md": "x", "tests/t.py": "x"})
        r = self.run_release("package-if-changed", "main")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("nothing to package", r.stdout)
        self.assertFalse((self.root / "packaged").exists())

    def test_package_if_changed_takes_release_exempt_from_head(self):
        self.package("touch packaged\n")
        self.on_main({})
        self.commit({".release-exempt": "assets\n\n  # comment\n", "assets/a/b.svg": "x"})
        r = self.run_release("package-if-changed", "main")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.root / "packaged").exists())

    def test_package_if_changed_builds_nothing_without_scripts_package(self):
        self.commit({"p/cli.py": "2"})
        r = self.run_release("package-if-changed", "main")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("no scripts/package; nothing to package", r.stdout)

    def test_package_if_changed_fails_with_2_on_a_bad_base(self):
        self.package("touch packaged\n")
        r = self.run_release("package-if-changed", "no-such-rev")
        self.assertEqual(r.returncode, 2)
        self.assertFalse((self.root / "packaged").exists())

    # --- publish ------------------------------------------------------------

    def test_publish_does_nothing_when_the_version_is_released(self):
        r = self.run_release("publish", releases="v0.9.0\nv0.8.0")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("v0.9.0 is already released", r.stdout)
        self.assertEqual(self.created(), [])

    def test_publish_fails_below_the_latest_release(self):
        r = self.run_release("publish", releases="v0.10.0")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("0.9.0 is below the latest release v0.10.0", r.stderr)
        self.assertEqual(self.created(), [])

    def test_publish_creates_the_first_release_and_one_above_the_latest(self):
        # Neither has a tag in the clone or origin to list commits from, so GitHub writes
        # the notes.
        for releases in ("", "v0.8.10"):
            with self.subTest(releases=releases):
                self.gh_log.unlink(missing_ok=True)
                r = self.run_release("publish", releases=releases)
                self.assertEqual(r.returncode, 0, r.stderr)
                head = subprocess.run(["git", "-C", self.root, "rev-parse", "HEAD"], text=True,
                                      capture_output=True, check=True).stdout.strip()
                self.assertEqual(self.created(),
                                 [f"v0.9.0 --target {head} --title v0.9.0 --generate-notes"])

    def notes(self):
        """The --notes of the one `gh release create` call, as lines; fails the test when
        the call has none."""
        [call] = self.created()
        self.assertIn(" --notes ", call)
        return call.split(" --notes ", 1)[1].split("\r")

    def short(self, rev):
        return subprocess.run(["git", "-C", self.root, "rev-parse", "--short", rev], text=True,
                              capture_output=True, check=True).stdout.strip()

    def test_publish_notes_name_each_commit_since_the_latest_release_but_merges(self):
        self.git("tag", "v0.8.0")
        self.commit({"p/cli.py": "2"}, "Pushed directly")
        direct = self.short("HEAD")
        self.git("switch", "-qc", "side")
        self.commit({"p/other.py": "1"}, "From a pull request")
        side = self.short("HEAD")
        self.git("switch", "-q", "change")
        self.git("merge", "-q", "--no-ff", "-m", "Merge pull request #1", "side")
        r = self.run_release("publish", releases="v0.8.0")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(sorted(self.notes()), [f"- From a pull request \\({side}\\)",
                                                f"- Pushed directly \\({direct}\\)"])

    def test_publish_notes_escape_what_markdown_would_render_otherwise(self):
        self.git("tag", "v0.8.0")
        self.commit({"p/cli.py": "2"}, "Cache <version>.tar.gz, *see* @octocat_x [a](b) & a\\b")
        r = self.run_release("publish", releases="v0.8.0")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.notes(), [r"- Cache \<version\>\.tar\.gz, \*see\* `@`octocat\_x \[a\]\(b\) "
                                        rf"\& a\\b \({self.short('HEAD')}\)"])

    def test_publish_fetches_the_latest_releases_tag_the_clone_lacks(self):
        self.git("tag", "v0.8.0")
        self.git("push", "-q", "origin", "v0.8.0")
        self.git("tag", "-d", "v0.8.0")
        self.commit({"p/cli.py": "2"}, "Fix")
        r = self.run_release("publish", releases="v0.8.0")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.notes(), [f"- Fix \\({self.short('HEAD')}\\)"])

    def test_publish_leaves_the_notes_to_github_when_origin_lacks_the_tag_too(self):
        self.commit({"p/cli.py": "2"}, "Fix")
        r = self.run_release("publish", releases="v0.8.0")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("cannot fetch v0.8.0, so GitHub writes the notes", r.stderr)
        [call] = self.created()
        self.assertTrue(call.endswith(" --generate-notes"), call)

    def test_publish_notes_name_the_newest_150_commits_then_count_the_rest(self):
        self.git("tag", "v0.8.0")
        subprocess.run(f"for i in $(seq 1 152); do git commit -q --allow-empty -m c$i || exit 1; done",
                       shell=True, cwd=self.root, env=ENV, check=True)
        r = self.run_release("publish", releases="v0.8.0")
        self.assertEqual(r.returncode, 0, r.stderr)
        notes = self.notes()
        self.assertEqual(len(notes), 151)
        self.assertTrue(notes[0].startswith("- c152 "), notes[0])
        self.assertTrue(notes[149].startswith("- c3 "), notes[149])
        self.assertEqual(notes[150], "- commits not listed: 2")

    def test_publish_leaves_the_notes_to_github_from_a_shallow_clone(self):
        self.git("tag", "v0.8.0")
        for i in range(3):
            self.commit({"p/cli.py": str(i)}, f"Fix {i}")
        self.git("push", "-q", "origin", "change", "v0.8.0")
        shallow = self.tmp / "shallow"
        subprocess.run(["git", "clone", "-q", "--depth", "2", "-b", "change",
                        f"file://{self.tmp / 'origin.git'}", str(shallow)], env=ENV, check=True)
        self.root = shallow
        r = self.run_release("publish", releases="v0.8.0")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("a shallow clone lacks commits, so GitHub writes the notes", r.stderr)
        [call] = self.created()
        self.assertTrue(call.endswith(" --generate-notes"), call)

    def test_publish_tags_a_version_file_spelled_with_a_leading_v_once(self):
        self.git("rm", "-q", "pyproject.toml")
        self.commit({"VERSION": "v1.2.3\n"})
        r = self.run_release("publish")
        self.assertEqual(r.returncode, 0, r.stderr)
        [call] = self.created()
        self.assertTrue(call.startswith("v1.2.3 --target "), call)

    def test_publish_attaches_every_file_in_dist_release_and_never_runs_scripts_package(self):
        self.package("touch packaged\n")
        self.write("dist/release/p-linux-x86_64", "b")
        self.write("dist/release/licenses.txt", "l")
        self.write("dist/release/.sig", "s")
        r = self.run_release("publish")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.root / "packaged").exists())
        [call] = self.created()
        self.assertTrue(call.startswith("v0.9.0 dist/release/licenses.txt dist/release/p-linux-x86_64 "
                                        "dist/release/.sig --target "), call)

    def test_publish_with_scripts_package_creates_nothing_unless_dist_release_holds_only_files(self):
        trees = {(): "dist/release/ holds no file",
                 ("dist/release/a/b", "dist/release/z"): "dist/release/a is not a file",
                 ("dist/release/a#b",): "has a # in its name"}
        self.package("true\n")
        for files, message in trees.items():
            with self.subTest(files=files):
                subprocess.run(["rm", "-rf", self.root / "dist"], check=True)
                (self.root / "dist/release").mkdir(parents=True)
                for rel in files:
                    self.write(rel, "x")
                r = self.run_release("publish")
                self.assertNotEqual(r.returncode, 0)
                self.assertIn(message, r.stderr)
                self.assertEqual(self.created(), [])

    def test_publish_fails_on_any_other_gh_error_without_creating(self):
        r = self.run_release("publish", gh_fail="HTTP 401: Bad credentials")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Bad credentials", r.stderr)
        self.assertEqual(self.created(), [])

    # --- due ----------------------------------------------------------------

    def test_due_is_0_for_an_unreleased_version_and_1_for_a_released_one(self):
        for releases, status, said in (("", 0, "v0.9.0 is due"), ("v0.8.10", 0, "v0.9.0 is due"),
                                       ("v0.9.0\nv0.8.0", 1, "v0.9.0 is already released")):
            with self.subTest(releases=releases):
                r = self.run_release("due", releases=releases)
                self.assertEqual((r.returncode, r.stderr), (status, ""))
                self.assertIn(said, r.stdout)
        self.assertEqual(self.created(), [])

    def test_due_fails_with_2_below_the_latest_release_or_on_a_gh_error(self):
        for releases, gh_fail, message in (("v0.10.0", "", "below the latest release v0.10.0"),
                                           ("", "HTTP 401: Bad credentials", "Bad credentials")):
            with self.subTest(message=message):
                r = self.run_release("due", releases=releases, gh_fail=gh_fail)
                self.assertEqual(r.returncode, 2)
                self.assertIn(message, r.stderr)

    # --- usage --------------------------------------------------------------

    def test_an_unknown_or_missing_subcommand_fails_with_usage(self):
        for args in ((), ("bump",), ("changed", "main"), ("package-if-changed",), ("raised",), ("due", "x"), ("publish", "x")):
            with self.subTest(args=args):
                r = self.run_release(*args)
                self.assertEqual(r.returncode, 2)
                self.assertIn("usage", r.stderr)


if __name__ == "__main__":
    unittest.main()
