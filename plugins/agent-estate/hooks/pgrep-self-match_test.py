#!/usr/bin/env python3
"""Tests for pgrep-self-match.py: run `python3 pgrep-self-match_test.py`. Each
test feeds the hook a Bash payload as Claude Code sends it."""
import json
import subprocess
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parent / "pgrep-self-match.py"


def run(command):
    """The hook's exit status and stderr for one Bash command."""
    payload = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command}}
    # The hook's timeout in hooks.json: past it, the call goes through unchecked.
    r = subprocess.run([HOOK], input=json.dumps(payload), capture_output=True, text=True, timeout=10)
    return r.returncode, r.stderr


class Refused(unittest.TestCase):
    def assertRefused(self, command):
        status, err = run(command)
        self.assertEqual(status, 2, command)
        self.assertIn("kill -0", err)

    def test_a_wait_loop_on_a_literal(self):
        self.assertRefused('while pgrep -f "cross-review /home/x/r.md" >/dev/null; do sleep 5; done')

    def test_a_one_off_check_and_pkill(self):
        self.assertRefused("pgrep -f 'sleep 0.05' && echo running")
        self.assertRefused("pkill -9 -f mybuild")

    def test_options_before_the_pattern(self):
        self.assertRefused("pgrep -u agent -af 'claude -p'")
        self.assertRefused("pgrep --full -d, server.py")
        self.assertRefused("pkill -USR1 --full -- worker")

    def test_inside_a_script_given_to_a_shell_or_ssh(self):
        self.assertRefused("""bash -c 'until ! pgrep -f "cargo test"; do sleep 1; done'""")
        self.assertRefused("ssh box 'while pgrep -f nextest; do sleep 5; done'")
        self.assertRefused("eval 'while pgrep -f nextest; do sleep 5; done'")

    def test_pidwait_and_a_command_substitution(self):
        self.assertRefused('pidwait -f "cargo test"')
        self.assertRefused('while [ -n "`pgrep -f cargo`" ]; do sleep 1; done')
        self.assertRefused('while [ -n "$(pgrep -f cargo)" ]; do sleep 1; done')

    def test_options_with_values_and_redirections_before_f(self):
        self.assertRefused('pgrep -O 10 -f "cargo test"')
        self.assertRefused('pgrep -p 1 -f "cargo test"')
        self.assertRefused("pkill -q 5 -f worker")
        self.assertRefused("while pgrep >/dev/null -f worker; do sleep 1; done")
        self.assertRefused("while pgrep 2> /dev/null -f worker; do sleep 1; done")

    def test_quotes_inside_a_substitution(self):
        self.assertRefused('while [ "$(pgrep -f "cargo test")" ]; do sleep 1; done')

    def test_behind_an_assignment_or_a_wrapper(self):
        self.assertRefused("x=1 pgrep -f worker")
        self.assertRefused("sudo -u agent pgrep -f worker")
        self.assertRefused("env A=1 pgrep -f worker")
        self.assertRefused("nice -n 5 pgrep -f worker")
        self.assertRefused('timeout 600 bash -c "while pgrep -f worker; do sleep 5; done"')
        self.assertRefused('timeout -k 5 600 bash -c "while pgrep -f worker; do sleep 5; done"')

    def test_an_unquoted_ssh_remote_command(self):
        self.assertRefused("ssh host pgrep -f worker")
        self.assertRefused("ssh -p 22 host pgrep -f worker")
        self.assertRefused("ssh host -- pgrep -f worker")
        self.assertRefused('ssh host bash -c "\\"pgrep -f worker\\""')
        self.assertRefused('bash -c -- "pgrep -f worker"')

    def test_shell_options_before_c(self):
        self.assertRefused('bash -euo pipefail -c "while pgrep -f worker; do sleep 5; done"')
        self.assertRefused('bash -o pipefail -c "while pgrep -f worker; do sleep 5; done"')
        self.assertRefused('bash --norc -c "while pgrep -f worker; do sleep 5; done"')
        self.assertRefused('bash -O extglob -c "while pgrep -f worker; do sleep 5; done"')

    def test_ssh_options_after_the_host(self):
        self.assertRefused("ssh host -t 'while pgrep -f worker; do sleep 5; done'")
        self.assertRefused("ssh host -p 22 -o BatchMode=yes pgrep -f worker")

    def test_a_call_on_a_later_line(self):
        self.assertRefused("cd /tmp\nwhile pgrep -f worker; do\n  sleep 1\ndone")

    def test_after_a_heredoc_start_the_shell_does_not_read_as_one(self):
        # Review 35, F8: a `<<` in quotes or arithmetic opens no heredoc.
        self.assertRefused('git commit -m "see <<EOF"\nwhile pgrep -f foo; do sleep 1; done')
        self.assertRefused("echo $((1<<N))\npgrep -f foo")
        self.assertRefused("cat <<EOF\nbody\nEOF\npgrep -f foo")
        # The arithmetic command and bash's older $[...] shift too.
        self.assertRefused("((x<<N))\npgrep -f foo")
        self.assertRefused("echo $[1<<N]\npgrep -f foo")

    def test_a_command_in_parentheses_inside_a_substitution(self):
        # `$((` is arithmetic only when it closes with `))`; otherwise it opens
        # a substitution holding a subshell, as bash reads it.
        self.assertRefused("echo $((pgrep -f foo) )")
        self.assertRefused('echo "$((pgrep -f foo); (true))"')
        # Each `((` looks for its `))`: a run of unclosed ones once took quadratic time.
        self.assertRefused("((" * 50000 + "\npgrep -f foo")
        self.assertRefused("(( (x) " * 20000 + "\npgrep -f foo")

    def test_a_substitution_inside_arithmetic(self):
        # Arithmetic runs no command of its own, but bash still runs the
        # substitutions in it (review 36, F1).
        self.assertRefused("while (( $(pgrep -fc foo) > 0 )); do sleep 1; done")
        self.assertRefused("echo $[ $(pgrep -fc foo) + 1 ]")
        self.assertRefused('echo $(( "$(pgrep -fc foo)" + 1 ))')

    def test_a_bracket_in_quotes_inside_arithmetic(self):
        # A quoted bracket does not close the arithmetic (review 36, F3).
        self.assertRefused('echo $[ "]" ]; pgrep -f foo')
        self.assertRefused('((echo "))"); pgrep -f foo)')
        self.assertRefused("echo $(( ')' )); pgrep -f foo")


class LetThrough(unittest.TestCase):
    def assertAllowed(self, command):
        self.assertEqual(run(command), (0, ""), command)

    def test_a_pattern_from_a_variable_or_the_bracket_trick(self):
        self.assertAllowed('pat="cross-review /x"; while pgrep -f "$pat"; do sleep 5; done')
        self.assertAllowed("while pgrep -f '[c]ross-review'; do sleep 5; done")

    def test_without_full_matching(self):
        self.assertAllowed("pgrep sshd && echo up")
        self.assertAllowed("pgrep -u sshd -x sshd")

    def test_a_pattern_the_text_does_not_start_with(self):
        self.assertAllowed("pgrep -f '^/usr/bin/python3 serve'")

    def test_text_that_only_names_pgrep(self):
        self.assertAllowed("grep -rn 'pgrep -f worker' docs/")
        self.assertAllowed("man pgrep")
        self.assertAllowed('git commit -m "A hook refuses a pgrep -f or pkill -f whose pattern matches"')
        self.assertAllowed('echo "use pgrep -f foo"')

    def test_substitutions_in_single_quotes(self):
        self.assertAllowed("git commit -m 'The hook refuses `pgrep -f worker` in a loop'")
        self.assertAllowed("gh issue comment 5 --body 'Run `pgrep -f worker` and see'")
        self.assertAllowed("echo 'x $(pgrep -f worker)'")
        self.assertAllowed('echo "x \\$(pgrep -f worker)"')

    def test_a_script_file_given_to_a_shell(self):
        self.assertAllowed("bash -e script.sh -c 'pgrep -f worker'")

    def test_a_heredoc_body(self):
        self.assertAllowed("cat > w.sh <<EOF\nwhile pgrep -f worker; do sleep 1; done\nEOF\nbash w.sh")
        self.assertAllowed("cat > w.sh <<'EOF'\npgrep -f worker\nEOF")
        self.assertAllowed("cat > w.sh <<\\EOF\npgrep -f worker\nEOF")

    def test_options_that_keep_the_shell_out(self):
        self.assertAllowed('while pgrep -A -f "cargo test"; do sleep 1; done')
        self.assertAllowed('pgrep --ignore-ancestors --full "cargo test"')
        self.assertAllowed('pgrep -fx "sleep 100"')
        self.assertAllowed('pgrep -vf "cargo test"')

    def test_what_it_cannot_read(self):
        self.assertAllowed("echo 'unclosed")
        self.assertAllowed("pgrep -f '(' ")
        r = subprocess.run([HOOK], input="not json", capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
