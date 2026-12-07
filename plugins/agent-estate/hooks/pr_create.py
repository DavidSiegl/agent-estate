"""What the PreToolUse(Bash) hooks that check a pull request before it opens
(readme-sync.py, plugin-version.py) share: recognising a Claude `gh pr create`
into the default branch, and the range of commits it would propose.

A `gh pr create` is a command (shell_commands.py says how a command is read)
whose program is gh, with `pr create` its first words past gh's -R/--repo
option. The repo is the hook's cwd. A pull request opened any other way is not
seen: through an alias, a script in a file or xargs, with another gh option
before `pr`, or through the API.
"""
import subprocess

from shell_commands import commands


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

    The pull request's base is `--base`/`-B` of the `gh pr create`, else the
    default branch (origin/HEAD, else `main`); a base other than the default
    branch gives None. The base ref is origin/<base> when it exists, else the
    local <base>, else None. The head is its `--head`/`-H`, an `owner:` prefix
    dropped, as the local branch of that name, else origin/<head>, else None;
    with no `--head` it is `HEAD`, the cwd's checkout, which is what `gh`
    proposes then. Malformed input and any git failure (no git, not a work
    tree) give None too, so a hook built on this lets the command through
    whenever it cannot tell.
    """
    try:
        cmd = payload.get("tool_input", {}).get("command") or ""
        cwd = payload.get("cwd") or "."
    except AttributeError:
        return None
    args = _pr_create_args(cmd)
    if args is None:
        return None
    try:
        root = git(cwd, "rev-parse", "--show-toplevel").strip()
        default = _default_branch(root)
        if (_option(args, "--base", "-B") or default) != default:
            return None
        base = next((r for r in (f"origin/{default}", default) if _has_ref(root, r)), None)
        named = _option(args, "--head", "-H")
        if named is None:
            head = "HEAD"
        else:
            named = named.split(":", 1)[-1]
            head = next((r for r in (f"refs/heads/{named}", f"refs/remotes/origin/{named}")
                         if _has_ref(root, r)), None)
    except (OSError, subprocess.CalledProcessError):
        return None
    return (root, base, head) if base and head else None


def _pr_create_args(command: str) -> list[str] | None:
    """The words after `create` of command's first `gh pr create`, or None
    when it runs none."""
    for words in commands(command):
        if words[0].rsplit("/", 1)[-1] != "gh":
            continue
        i = 1
        while i < len(words) and (words[i] in ("-R", "--repo") or words[i].startswith(("-R", "--repo="))):
            i += 2 if words[i] in ("-R", "--repo") else 1
        if words[i:i + 2] == ["pr", "create"]:
            return words[i + 2:]
    return None


def _has_ref(root: str, ref: str) -> bool:
    return subprocess.run(["git", "-C", root, "rev-parse", "--verify", "-q", ref + "^{commit}"],
                          capture_output=True).returncode == 0


def _option(args: list[str], long: str, short: str) -> str | None:
    """The value args give option long (or short), or None when they give
    none."""
    for i, w in enumerate(args):
        if w in (long, short) and i + 1 < len(args):
            return args[i + 1]
        if w.startswith(long + "="):
            return w.removeprefix(long + "=")
    return None


def _default_branch(root: str) -> str:
    try:
        return git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD").strip().removeprefix("origin/")
    except subprocess.CalledProcessError:
        return "main"
