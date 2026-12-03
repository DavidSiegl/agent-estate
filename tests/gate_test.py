#!/usr/bin/env python3
"""Tests for the template's python scripts/gate: run `python3 tests/gate_test.py` (needs jinja2,
which renders the template as Copier would). Each test runs the rendered gate in a scratch
repository whose tag `main` sits on its first commit, with an empty cache of releases and a
`curl` that always fails, so a run that reaches the download stops there. Release tests
instead pin the rendered script to a fake release, whose `gate` logs its arguments and the
settings it was given, and fake `curl` and `uv` serve it and stand in for pytest."""
import hashlib
import io
import os
import re
import stat
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

import jinja2

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = next((ROOT / "template").glob("*scripts*/*gate == 'python'*"))
ENV = {**os.environ, "GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": "user.name",
       "GIT_CONFIG_VALUE_0": "t", "GIT_CONFIG_KEY_1": "user.email", "GIT_CONFIG_VALUE_1": "t@t"}


class Gate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.root = self.tmp / "repo"
        self.root.mkdir()
        self.git("init", "-q", "-b", "trunk")
        self.write("pkg/x.py", "1")
        self.gate = self.write("scripts/gate", jinja2.Environment(keep_trailing_newline=True)
                               .from_string(TEMPLATE.read_text()).render(ci="jenkins", python_package="pkg"))
        self.gate.chmod(self.gate.stat().st_mode | stat.S_IEXEC)
        self.write("pyproject.toml", "rules = 'main'\n")
        self.git("add", "--all")
        self.git("commit", "-qm", "first")
        self.git("tag", "main")
        self.write("pkg/x.py", "2")
        self.git("commit", "-qam", "second")
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        curl = self.bin / "curl"
        curl.write_text("#!/bin/sh\necho 'curl: offline' >&2\nexit 22\n")
        curl.chmod(0o755)

    def release(self, gate_exit=0, sha256=None, report=True):
        """Pin the gate to a fake release, which `curl` serves, and put a `uv` on PATH that
        finds uv.lock current and runs what it is given, but for pytest, which it fakes by
        writing both reports. The
        release's gate logs to gate.log its arguments, then the settings directory's files,
        writes quality.md unless `report` is false, and exits with `gate_exit`."""
        gate = (f"#!/bin/sh\necho \"$*\" > gate.log\n"
                f"for a; do case $a in */gate.toml) ls \"$(dirname \"$a\")\" >> gate.log;"
                f" cat \"$(dirname \"$a\")\"/* >> gate.log;; esac; done\n"
                + ("echo 'GATE: OK' > quality.md\n" if report else "")
                + f"exit {gate_exit}\n").encode()
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tar:
            info = tarfile.TarInfo("gate")
            info.size, info.mode = len(gate), 0o755
            tar.addfile(info, io.BytesIO(gate))
        tarball = self.tmp / "release.tar.gz"
        tarball.write_bytes(buf.getvalue())
        pin = sha256 or hashlib.sha256(buf.getvalue()).hexdigest()
        self.gate.write_text(re.sub(r"(?m)^gate_sha256=.*$", f"gate_sha256={pin}", self.gate.read_text()))
        self.write_bin("curl", f'#!/bin/sh\nwhile [ "$1" != -o ]; do shift; done\ncp "{tarball}" "$2"\n')
        self.write_bin("uv", "#!/bin/sh\n"
                       'case "$1 $2" in "lock --check") exit 0;; esac\nshift\n'
                       "case $1 in pytest) touch test-results.xml coverage.xml; exit 0;; esac\n"
                       'exec "$@"\n')

    def write_bin(self, name, text):
        p = self.bin / name
        p.write_text(text)
        p.chmod(0o755)

    def git(self, *args):
        subprocess.run(["git", "-C", self.root, *args], check=True, env=ENV, capture_output=True)

    def write(self, rel, text):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        return p

    def run_gate(self, *args):
        env = {**ENV, "PATH": f"{self.bin}:{ENV['PATH']}", "XDG_CACHE_HOME": str(self.tmp / "cache")}
        return subprocess.run(["scripts/gate", *args], cwd=self.root, env=env,
                              capture_output=True, text=True, check=False)

    def test_the_default_base_is_the_branch_main_never_a_tag_main(self):
        r = self.run_gate()
        self.assertEqual(r.returncode, 2)
        self.assertIn("gate: refs/heads/main is not a commit", r.stderr)

    def test_a_base_that_is_no_commit_fails_naming_it_before_the_download(self):
        r = self.run_gate("nope")
        self.assertEqual(r.returncode, 2)
        self.assertIn("gate: nope is not a commit", r.stderr)
        self.assertNotIn("curl", r.stderr)

    def test_a_download_that_is_not_the_pinned_release_is_refused(self):
        self.release(sha256="0" * 64)
        r = self.run_gate("main")
        self.assertEqual(r.returncode, 2)
        self.assertIn("does not match the pinned SHA-256", r.stderr)
        files = [p for p in (self.tmp / "cache").rglob("*") if p.is_file()]
        self.assertEqual(files, [])

    def test_the_change_is_judged_by_bases_settings_with_the_tests_reports(self):
        self.release()
        self.write("pyproject.toml", "rules = 'change'\n")
        r = self.run_gate("main")
        self.assertEqual(r.returncode, 0, r.stderr)
        log = (self.root / "gate.log").read_text()
        self.assertIn("--tests test-results.xml --coverage coverage.xml --out quality.md", log)
        self.assertIn("gate.toml\npyproject.toml\nrules = 'main'\n", log)

    def test_a_uv_lock_out_of_date_fails_as_could_not_judge(self):
        self.release()
        # uv as it is with a stale uv.lock: `lock --check` exits 1, and `run` re-locks and runs.
        self.write_bin("uv", "#!/bin/sh\n"
                       'case "$1 $2" in "lock --check") echo "error: The lockfile needs to be updated" >&2; exit 1;; esac\n'
                       "shift\ncase $1 in pytest) touch test-results.xml coverage.xml; exit 0;; esac\n"
                       'exec "$@"\n')
        r = self.run_gate("main")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("gate: uv.lock is out of date with pyproject.toml", r.stderr)
        self.assertFalse((self.root / "gate.log").exists())

    def test_a_change_to_docs_alone_passes_a_report_of_no_tests(self):
        self.release()
        # The pinned scripts/gate is no docs: main takes it, so the change is README.md alone.
        self.git("commit", "-qam", "pin")
        self.git("tag", "-f", "main")
        self.write("README.md", "docs")
        r = self.run_gate("main")
        self.assertEqual(r.returncode, 0, r.stderr)
        # A report of no tests, so the gate runs no gate.toml [[test]] command either.
        self.assertRegex((self.root / "gate.log").read_text(), r"--tests \S*/no-tests\.xml --out")
        self.assertFalse((self.root / "test-results.xml").exists())

    def test_bases_gate_toml_is_the_settings_with_bases_rules_beside_it(self):
        self.write("gate.toml", "settings = 'main'\n")
        self.git("add", "gate.toml")
        self.git("commit", "-qm", "settings")
        self.git("tag", "-f", "main")
        self.release()
        self.write("gate.toml", "settings = 'change'\n")
        r = self.run_gate("main")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("gate.toml\npyproject.toml\nsettings = 'main'\nrules = 'main'\n",
                      (self.root / "gate.log").read_text())

    def test_the_gates_error_is_1_and_anything_else_it_exits_with_is_2(self):
        for gate_exit, want in ((1, 1), (2, 2), (130, 2), (101, 2)):
            with self.subTest(gate_exit=gate_exit):
                (self.root / "gate.log").unlink(missing_ok=True)
                self.release(gate_exit=gate_exit)
                self.assertEqual(self.run_gate("main").returncode, want)
                self.assertTrue((self.root / "gate.log").exists(), "the gate did not run")

    def test_a_gate_exiting_1_without_quality_md_could_not_judge(self):
        # As the dynamic loader does where the machine's glibc is older than the release's.
        self.release(gate_exit=1, report=False)
        self.assertEqual(self.run_gate("main").returncode, 2)

    def test_a_cached_release_changed_since_its_download_is_refused(self):
        self.release()
        self.assertEqual(self.run_gate("main").returncode, 0)
        cached = next((self.tmp / "cache" / "octoflow-gate").glob("*/*.tar.gz"))
        cached.write_bytes(b"changed")
        r = self.run_gate("main")
        self.assertEqual(r.returncode, 2)
        self.assertIn("delete it to download it again", r.stderr)


if __name__ == "__main__":
    unittest.main()
