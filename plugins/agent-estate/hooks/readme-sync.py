#!/usr/bin/env python3
"""PreToolUse(Bash) hook: refuses a Claude `gh pr create` into the default
branch when the branch changes what the repo's README names but leaves the
README itself unchanged, so the README is checked once per pull request,
before it can merge stale.

Reads the hook's JSON on stdin (`tool_input.command`, `cwd`). Exits 0 to let
the command run; exits 2 with the reason on stderr to refuse it.

Which commands are checked, and the range of commits judged, is
pr_create.pull_request_range's rule. Renames count as a delete and an add.

The README is the first file at the repo root named README, README.md and so
on, as the pull request's head has it; a head without one is never checked.
What it names are its inline code spans and relative link targets that look
like paths (contain `/` or `.`, no spaces, not starting with `~`, `/` or `$`);
a trailing `/` or `/*` is dropped.
A pull request is refused when the README is not among its changed files and
one of them
  - is a named path, or ends in `/` + a named path (`hooks/hooks.json` names
    plugins/agent-estate/hooks/hooks.json), or
  - is added or deleted under a named directory, since that may change what
    the README lists there. A file merely modified there is not enough.
A named `.json` file counts as unchanged when, parsed, it differs only in its
top-level `version` (so layout and key order do not count either):
plugin-version.py makes every pull request that changes a plugin raise the
version in its plugin.json, which tells the README nothing, and the same holds
for any other manifest's version.

`README_SYNC=checked` in the command lets it through: the README was read and
still holds. Any unexpected state (no git, not a work tree, unreadable input)
lets the command through.
"""
import json
import re
import subprocess
import sys

from pr_create import git, pull_request_range

CODE_SPAN = re.compile(r"`([^`\n]+)`")
LINK_TARGET = re.compile(r"\]\(([^)\s#]+)")


def readme_of(root: str, head: str) -> str | None:
    """The name of the README at the top of head, or None when there is none.
    Raises CalledProcessError when git fails."""
    names = git(root, "ls-tree", "-z", "--name-only", head).split("\0")
    found = sorted(n for n in names if n.split(".")[0] == "README")
    return found[0] if found else None


def named_paths(text: str) -> set[str]:
    """The repo-relative paths a README's text names; see the module docstring."""
    names = set()
    for raw in CODE_SPAN.findall(text) + LINK_TARGET.findall(text):
        raw = raw.strip()
        m = raw.removeprefix("./").removesuffix("/*").rstrip("/")
        if (m and " " not in m and ("/" in raw or "." in raw)
                and m[0] not in "~/$" and "://" not in m):
            names.add(m)
    return names


def changed_files(root: str, base_ref: str, head: str) -> list[tuple[str, str]]:
    """(status letter, path) for each file head changes since its merge base
    with base_ref."""
    out = git(root, "diff", "--no-renames", "--name-status", "-z", f"{base_ref}...{head}")
    fields = out.split("\0")
    return [(fields[i][0], fields[i + 1]) for i in range(0, len(fields) - 1, 2)]


def raises_only_version(root: str, base: str, head: str, path: str) -> bool:
    """True when path is JSON both at base and at head and differs only in its
    top-level `version`. Raises CalledProcessError when git fails."""
    try:
        before, after = (json.loads(git(root, "show", f"{rev}:{path}")) for rev in (base, head))
    except ValueError:
        return False
    if not (isinstance(before, dict) and isinstance(after, dict)):
        return False
    before.pop("version", None)
    after.pop("version", None)
    return before == after


def reasons(files: list[tuple[str, str]], names: set[str]) -> list[str]:
    """One line per changed file the README names, saying which name it matched."""
    lines = []
    for status, path in files:
        for m in sorted(names):
            if path == m or path.endswith("/" + m):
                lines.append(f"  {path}  (README names `{m}`)")
                break
            if status in "AD" and (path.startswith(m + "/") or f"/{m}/" in path):
                verb = "adds" if status == "A" else "deletes"
                lines.append(f"  {path}  ({verb} a file under `{m}`, which README names)")
                break
    return lines


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0
    pr = pull_request_range(payload)
    if pr is None or "README_SYNC=checked" in (payload["tool_input"].get("command") or ""):
        return 0
    root, base_ref, head = pr
    try:
        readme = readme_of(root, head)
        if readme is None:
            return 0
        files = changed_files(root, base_ref, head)
        if any(path == readme for _, path in files):
            return 0
        base = git(root, "merge-base", base_ref, head).strip()
        files = [(status, path) for status, path in files
                 if not (status == "M" and path.endswith(".json")
                         and raises_only_version(root, base, head, path))]
        text = subprocess.run(["git", "-C", root, "show", f"{head}:{readme}"], capture_output=True,
                              check=True).stdout.decode(errors="replace")
        found = reasons(files, named_paths(text))
    except (OSError, subprocess.CalledProcessError):
        return 0
    if not found:
        return 0
    shown = found[:10] + ([f"  ... and {len(found) - 10} more"] if len(found) > 10 else [])
    print(f"This branch changes what {readme} describes, and leaves {readme} unchanged:\n"
          + "\n".join(shown) + "\n"
          f"Check what {readme} says about each (the agent-estate:readme-sync skill says how). "
          f"If something no longer holds, commit a fix to {readme}, push, and open the pull "
          "request again. If it all still holds, rerun the command with README_SYNC=checked in "
          "front of it.",
          file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
