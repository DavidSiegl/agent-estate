"""What the PreToolUse(Bash) hooks that check a pull request before it opens
(readme-sync.py, plugin-version.py) share: recognising a Claude `gh pr create`
into the default branch, and the range of commits it would propose.

The match is plain text, as in no-verify-push.sh: the repo is the hook's cwd,
and a pull request opened any other way than a `gh pr create` that starts a
command (PR_CREATE says what may stand before it) is not seen: through an
alias, a script, `bash -c`, `sudo` or `xargs`, or with gh flags other than
-R/--repo before `pr`.
"""
import re
import shlex
import subprocess

# `gh pr create` where a command starts: at the top, or after a separator,
# a pipe, `(` or a backtick. Before gh may stand VAR=value assignments
# (quoted values too), the words that run the next one as a command (`{`,
# `!`, then, do, else, env, command, exec, nohup, time, `timeout N`) and a
# directory; between gh and pr, its -R/--repo flag. A mention inside a quoted
# argument (a commit message, a grep pattern) does not count. Review 35
# round 2 (S2, F4) lists the forms.
PR_CREATE = re.compile(
    r"(?:^|[;&|\n(`])\s*"
    r"(?:(?:[{!]|then|do|else|env|command|exec|nohup|time|timeout\s+\S+"
    # A value is a run of quoted parts and unquoted characters, with one way
    # to match each character: overlapping forms make a failed search try 2^n
    # splits of n assignments (review 35, S3, F5). Unquoted characters, like
    # the directory before gh, stop at the separators the shell ends a word
    # at, or the search after each separator rescans the rest (F6).
    r"""|\w+=(?:"[^"]*"|'[^']*'|[^\s"';&|()<>`])*)\s+)*"""
    r"(?:[^\s;&|(`]*/)?gh\s+(?:(?:-R|--repo)(?:\s+|=)\S+\s+)*pr\s+create\b")


def git(root: str, *args: str) -> str:
    """git's stdout for `git -C root args`; raises CalledProcessError when git
    exits non-zero, OSError when git cannot run."""
    return subprocess.run(["git", "-C", root, *args], capture_output=True,
                          text=True, check=True).stdout


def pull_request_range(payload: dict) -> tuple[str, str, str] | None:
    """(repo toplevel, base ref, head ref) when the hook payload's
    `tool_input.command` opens a pull request into the default branch of the
    repo at its `cwd`; None otherwise. The pull request's changes are
    `BASE_REF...HEAD_REF`.

    The pull request's base is `--base`/`-B` from the command, else the default
    branch (origin/HEAD, else `main`); a base other than the default branch
    gives None. The base ref is origin/<base> when it exists, else the local
    <base>, else None. The head is `--head`/`-H` from the command, an `owner:`
    prefix dropped, as the local branch of that name, else origin/<head>, else
    None; with no `--head` it is `HEAD`, the cwd's checkout, which is what
    `gh` proposes then. Malformed input and any git failure (no git, not a work
    tree) give None too, so a hook built on this lets the command through
    whenever it cannot tell.
    """
    try:
        cmd = payload.get("tool_input", {}).get("command") or ""
        cwd = payload.get("cwd") or "."
    except AttributeError:
        return None
    if not PR_CREATE.search(cmd):
        return None
    try:
        root = git(cwd, "rev-parse", "--show-toplevel").strip()
        default = _default_branch(root)
        if (_option(cmd, "--base", "-B") or default) != default:
            return None
        base = next((r for r in (f"origin/{default}", default) if _has_ref(root, r)), None)
        named = _option(cmd, "--head", "-H")
        if named is None:
            head = "HEAD"
        else:
            named = named.split(":", 1)[-1]
            head = next((r for r in (f"refs/heads/{named}", f"refs/remotes/origin/{named}")
                         if _has_ref(root, r)), None)
    except (OSError, subprocess.CalledProcessError):
        return None
    return (root, base, head) if base and head else None


def _has_ref(root: str, ref: str) -> bool:
    return subprocess.run(["git", "-C", root, "rev-parse", "--verify", "-q", ref + "^{commit}"],
                          capture_output=True).returncode == 0


def _option(cmd: str, long: str, short: str) -> str | None:
    """The value the command gives option long (or short), or None when it
    gives none."""
    try:
        words = shlex.split(cmd)
    except ValueError:
        words = cmd.split()
    for i, w in enumerate(words):
        if w in (long, short) and i + 1 < len(words):
            return words[i + 1]
        if w.startswith(long + "="):
            return w.removeprefix(long + "=")
    return None


def _default_branch(root: str) -> str:
    try:
        return git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD").strip().removeprefix("origin/")
    except subprocess.CalledProcessError:
        return "main"
