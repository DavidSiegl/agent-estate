#!/usr/bin/env python3
"""Removes a repo's merged worktrees and branches, and names the branches that
have stayed off the default branch too long: the cleanup half of the
trunk-based skill.

    trunk-cleanup.py hook                 the SessionStart hook
    trunk-cleanup.py [--dry-run] [REPO]   on demand, REPO defaulting to the cwd

As the hook it reads the hook's JSON on stdin (`cwd`) and acts only in a repo
whose git config has `agent.trunkBased` set to true (the trunk-based skill's
`on`); elsewhere it prints nothing and changes nothing. On demand it acts in
any repo; --dry-run reports what it would remove and removes nothing. What it
prints is a report for Claude: SessionStart puts stdout in the session's
context. Always exits 0, so a failure here never blocks a session; a failure
is reported instead.

In a repo with a remote it first fetches origin with --prune (no credential
prompt), then judges against origin's default branch, refs/remotes/origin/HEAD;
without that ref it removes nothing and says how to set it. A failed fetch is
reported and the judgment uses the refs as last fetched, which can only make
less look merged. It never judges by the local default branch there, whose
commits may not be pushed yet.

In a repo with no remote at all (`git remote` prints nothing) it judges against
the local default branch: main or master, whichever exists. With both or
neither it removes nothing and says so.

A linked worktree is removed when all of these hold, and kept, with the
reason, otherwise:
  - its HEAD is merged (below);
  - it is not locked, and not under a dot-directory of the main checkout other
    than .claude/ (a tool's own worktrees, such as .orchestrator/worktrees/,
    are the tool's to remove);
  - no process has its cwd inside it (read from /proc; without /proc every
    worktree is kept), and no Claude Code or pi session started in it was
    written to in the last LIVE_SESSION_SECONDS;
  - `git status --ignored` shows no change, no untracked file, and no ignored
    path other than those in REGENERABLE and those the repo names (below).
The main checkout is never removed, nor is a worktree that has the default
branch checked out. Worktree records whose directory is gone are pruned (`git
worktree prune`, which leaves locked ones).

A repo names further ignored paths that its builds recreate in its local git
config, one value per path, each from the repo's root and covering what lies
below it:

    git config --local --add agent.regenerable game/.import

A value is a literal path, not a pattern. One that is the root, lies outside
the repo, or is .scratch/ or below it is refused and reported; the others
still count.

A local branch other than the default is deleted when it is checked out in no
worktree (after the removals above) and its tip is merged. The deletion is a
compare-and-delete of the tip that was judged, so a branch that moved
meanwhile stays.

A commit is merged when it is an ancestor of the default branch judged against,
or, in a repo with a remote, is the head commit of a merged pull request (`gh
pr list --state merged`, which covers squash and rebase merges); without a
working gh only the first test is made. A branch that never left the default
branch's history counts as merged: deleting it loses no commit.

Every branch that remains is reported with how far it is ahead of and behind
the default branch when its oldest unmerged commit is older than
STALE_BRANCH_SECONDS or its upstream is gone, which is the trunk-based skill's
cue to merge, rebase or ask the user about it.
"""
import argparse
import json
import os
import posixpath
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

# A session idle this long is taken as over: its transcript would have been
# written if it were still working there.
LIVE_SESSION_SECONDS = 24 * 3600
# The trunk-based skill's limit on how long work stays off the default branch.
STALE_BRANCH_SECONDS = 24 * 3600
# Ignored directories that builds and tools recreate, matched against every
# component of an ignored path; any other ignored path the repo does not name
# itself (repo_regenerable) counts as work (above all .scratch/, which holds
# tickets and review records).
REGENERABLE = {"__pycache__", "node_modules", ".venv", "venv", "target", ".pytest_cache",
               ".mypy_cache", ".ruff_cache", ".tox", ".gradle", "dist", "build"}
FETCH_TIMEOUT = 30


def git(root, *args, check=True, timeout=None):
    """git's stdout for `git -C root args`; raises CalledProcessError when git
    exits non-zero and check is set, OSError when git cannot run,
    TimeoutExpired past timeout seconds. Bytes that are not UTF-8, as a file
    name may hold, come back as surrogates, which main() lets print() escape."""
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True,
                          errors="surrogateescape", check=check, timeout=timeout, env=env).stdout


@dataclass
class Worktree:
    """One entry of `git worktree list --porcelain`. branch is the short name,
    None when detached; locked and prunable hold git's reason ("" when it gave
    none) or None when the entry is neither."""
    path: Path
    head: str
    branch: str | None = None
    locked: str | None = None
    prunable: str | None = None


@dataclass
class Report:
    """What one run did and found, as lines for the session."""
    removed: list[str] = field(default_factory=list)
    kept: list[str] = field(default_factory=list)
    lagging: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    def text(self, repo, dry_run):
        sections = [("Would remove" if dry_run else "Removed", self.removed),
                    ("Kept, though merged", self.kept),
                    ("Off the default branch too long (merge it, rebase it, or ask the user)", self.lagging),
                    ("Problems", self.problems)]
        body = [f"{title}:\n" + "\n".join(f"  {line}" for line in lines)
                for title, lines in sections if lines]
        if not body:
            return ""
        return f"trunk-cleanup ({repo}):\n" + "\n".join(body) + "\n"


def worktrees(root):
    """Every worktree of the repo at root, the main checkout first."""
    found = []
    for block in git(root, "worktree", "list", "--porcelain").split("\n\n"):
        wt = None
        for line in block.splitlines():
            word, _, rest = line.partition(" ")
            if word == "worktree":
                wt = Worktree(Path(rest), "")
            elif wt is None:
                continue
            elif word == "HEAD":
                wt.head = rest
            elif word == "branch":
                wt.branch = rest.removeprefix("refs/heads/")
            elif word == "locked":
                wt.locked = rest
            elif word == "prunable":
                wt.prunable = rest
        if wt:
            found.append(wt)
    return found


class Judge:
    """Decides whether a commit is merged into the default branch. default is
    that branch's short name, default_ref the ref that commits are judged
    against, and pr_heads the commits that count as merged without being in it."""

    def __init__(self, root, default, default_ref, pr_heads=frozenset()):
        self.root = root
        self.default = default
        self.default_ref = default_ref
        self.pr_heads = pr_heads

    def merged(self, commit):
        if commit in self.pr_heads:
            return True
        return subprocess.run(["git", "-C", str(self.root), "merge-base", "--is-ancestor",
                               commit, self.default_ref], capture_output=True).returncode == 0


def merged_pr_heads(root):
    """The head commits of the repo's merged pull requests, empty when gh
    cannot tell."""
    try:
        out = subprocess.run(["gh", "pr", "list", "--state", "merged", "--limit", "1000",
                              "--json", "headRefOid"], cwd=root, capture_output=True,
                             text=True, check=True, timeout=FETCH_TIMEOUT).stdout
        return {pr["headRefOid"] for pr in json.loads(out)}
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return set()


def judge_by_origin(root, report):
    """The Judge for a repo with a remote, after fetching origin; None, with
    the reason in report.problems, when origin's default branch is not known."""
    try:
        git(root, "fetch", "--quiet", "--prune", "--no-recurse-submodules", "origin", timeout=FETCH_TIMEOUT)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
        # Not git's stderr: this report goes into Claude's context, and the server
        # can put its own words there (sideband, ERR packets, its command's stderr)
        # under any prefix, git's `fatal:` included.
        detail = f"exit status {e.returncode}" if isinstance(e, subprocess.CalledProcessError) else "timed out"
        report.problems.append(f"git fetch origin failed ({detail}), judging on refs as last fetched; "
                               "`git fetch origin` shows why")
    try:
        default_ref = git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD").strip()
    except subprocess.CalledProcessError:
        report.problems.append("no refs/remotes/origin/HEAD, so nothing can be shown merged; "
                               "set it with `git remote set-head origin --auto`")
        return None
    return Judge(root, default_ref.removeprefix("origin/"), default_ref, merged_pr_heads(root))


def judge_by_local_branch(root, report):
    """The Judge for a repo without a remote; None, with the reason in
    report.problems, when main and master both exist or neither does."""
    refs = git(root, "for-each-ref", "--format=%(refname)", "refs/heads").splitlines()
    found = [name for name in ("main", "master") if f"refs/heads/{name}" in refs]
    if len(found) != 1:
        which = "both a main and a master" if found else "neither a main nor a master"
        report.problems.append(f"no remote, and {which} branch, so the default branch is not known "
                               "and nothing can be shown merged")
        return None
    return Judge(root, found[0], f"refs/heads/{found[0]}")


def repo_regenerable(root, report):
    """The paths the repo's agent.regenerable values name, relative to its
    root; each refused value (module docstring) goes to report.problems."""
    paths = []
    values = git(root, "config", "--local", "-z", "--get-all", "agent.regenerable", check=False)
    for value in values.split("\0")[:-1]:
        path = PurePosixPath(posixpath.normpath(value))
        if path.is_absolute() or not path.parts or path.parts[0] in ("..", ".scratch"):
            report.problems.append(f"agent.regenerable {value!r} refused: it must name a path below the "
                                   "repo's root, outside .scratch/")
            continue
        paths.append(path)
    return paths


def project_dir_name(path):
    """Claude Code's transcript directory name for a session started at path;
    a name over 200 characters is matched by its first 200 and a "-", since
    Claude Code appends a hash to it (automate-me's claude-project-dir.mjs has
    the rule)."""
    name = re.sub(r"[^A-Za-z0-9]", "-", str(path))
    return name if len(name) <= 200 else name[:200] + "-"


def recent_session(path, now):
    """True when a Claude Code transcript or a pi session file of a session
    started at path was written in the last LIVE_SESSION_SECONDS. pi sessions
    are looked for only where pi keeps them by default, under
    $PI_CODING_AGENT_DIR (~/.pi/agent) and not in a sessionDir set elsewhere."""
    config = os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude"
    projects = Path(config) / "projects"
    name = project_dir_name(path)
    try:
        dirs = [d for d in projects.iterdir()
                if d.name == name or (name.endswith("-") and d.name.startswith(name))]
    except OSError:
        dirs = []
    dirs.append(pi_session_dir(path))
    return any(now - f.stat().st_mtime < LIVE_SESSION_SECONDS
               for d in dirs for f in d.rglob("*.jsonl"))


def pi_session_dir(path):
    """pi's default session directory for a session started at path
    (getDefaultSessionDirPath in pi-coding-agent's dist/core/session-manager.js)."""
    agent = os.environ.get("PI_CODING_AGENT_DIR") or Path.home() / ".pi" / "agent"
    name = "--" + re.sub(r"[/\\:]", "-", re.sub(r"^[/\\]", "", str(path))) + "--"
    return Path(agent).expanduser() / "sessions" / name


def process_cwds():
    """The cwd of every process this user can see; None when /proc cannot be
    read, so that no worktree can be shown to be free."""
    try:
        procs = [p for p in Path("/proc").iterdir() if p.name.isdigit()]
    except OSError:
        return None
    cwds = set()
    for p in procs:
        try:
            cwds.add(Path(os.readlink(p / "cwd")))
        except OSError:
            continue
    return cwds


def unsaved_work(path, regenerable):
    """The first `git status` entry in the worktree at path that is work: a
    change, an untracked file, or an ignored path neither in REGENERABLE nor
    at or below one of the paths in regenerable; None when there is none.
    An entry with unprintable characters comes back escaped."""
    # -z, since git otherwise quotes a path with a space or a non-ASCII letter,
    # which then matches no path in regenerable.
    for entry in git(path, "status", "--porcelain", "-z", "--ignored", "--untracked-files=all").split("\0")[:-1]:
        if entry.startswith("!! "):
            ignored = PurePosixPath(entry[3:])
            if REGENERABLE & set(ignored.parts) or any(ignored.is_relative_to(r) for r in regenerable):
                continue
        return entry if entry.isprintable() else ascii(entry)
    return None


def keep_reason(wt, main, judge, regenerable, cwds, now):
    """Why the linked worktree wt must stay, or None when it may go.
    regenerable is as for unsaved_work."""
    if not judge.merged(wt.head):
        return "not merged"
    if wt.locked is not None:
        return f"locked {wt.locked}".strip()
    try:
        inside = wt.path.relative_to(main)
        if inside.parts and inside.parts[0].startswith(".") and inside.parts[0] != ".claude":
            return f"under {inside.parts[0]}/, which its tool manages"
    except ValueError:
        pass
    if cwds is None:
        return "cannot read /proc to rule out a live session"
    if any(c.is_relative_to(wt.path) for c in cwds):
        return "a process is working in it"
    if recent_session(wt.path, now):
        return "a Claude Code or pi session used it in the last day"
    work = unsaved_work(wt.path, regenerable)
    if work:
        return f"unsaved work: {work}"
    return None


def label(wt):
    return f"{wt.path} [{wt.branch or 'detached ' + wt.head[:8]}]"


def clean_worktrees(root, judge, regenerable, report, dry_run, now):
    """Removes the linked worktrees keep_reason lets go, and prunes records of
    deleted ones."""
    all_wts = worktrees(root)
    main = all_wts[0].path
    cwds = process_cwds()
    for wt in all_wts[1:]:
        if wt.prunable is not None or wt.branch == judge.default:
            continue
        why = keep_reason(wt, main, judge, regenerable, cwds, now)
        if why == "not merged":
            continue
        if why:
            report.kept.append(f"{label(wt)}: {why}")
            continue
        if not dry_run:
            try:
                git(root, "worktree", "remove", str(wt.path))
            except subprocess.CalledProcessError as e:
                report.kept.append(f"{label(wt)}: git worktree remove refused: {e.stderr.strip()}")
                continue
        report.removed.append(f"worktree {label(wt)}")
    if not dry_run:
        git(root, "worktree", "prune")


def clean_branches(root, judge, report, dry_run, now):
    """Deletes merged branches no worktree has checked out; reports the
    others that are old or whose upstream is gone."""
    checked_out = {wt.branch for wt in worktrees(root) if wt.branch}
    fmt = "%(refname:short)%00%(objectname)%00%(upstream:track)"
    for line in git(root, "for-each-ref", f"--format={fmt}", "refs/heads").splitlines():
        name, tip, track = line.split("\0")
        if name == judge.default or name in checked_out:
            continue
        if judge.merged(tip):
            if not dry_run:
                try:
                    git(root, "update-ref", "-d", f"refs/heads/{name}", tip)
                except subprocess.CalledProcessError as e:
                    report.problems.append(f"could not delete branch {name}: {e.stderr.strip()}")
                    continue
                git(root, "config", "--remove-section", f"branch.{name}", check=False)
            report.removed.append(f"branch {name} ({tip[:8]})")
            continue
        report_lag(root, name, tip, judge.default_ref, track, report, now)


def report_lag(root, name, tip, default_ref, track, report, now):
    """Adds branch name to report.lagging when its oldest commit off the
    default branch is older than STALE_BRANCH_SECONDS or its upstream is gone."""
    times = git(root, "log", "--format=%ct", f"{default_ref}..{tip}").split()
    age = int(now) - int(times[-1]) if times else 0
    gone = track == "[gone]"
    if age < STALE_BRANCH_SECONDS and not gone:
        return
    behind = git(root, "rev-list", "--count", f"{tip}..{default_ref}").strip()
    notes = [f"{len(times)} ahead", f"{behind} behind", f"oldest commit {age // 86400} days old"]
    if gone:
        notes.append("upstream gone without the branch being merged")
    report.lagging.append(f"{name}: " + ", ".join(notes))


def clean(repo, dry_run=False):
    """Runs the cleanup on the repo containing the directory repo and returns
    the report's text, "" when there is nothing to say. Raises OSError or
    SubprocessError when git cannot run or fails outside the steps the module
    docstring says are reported."""
    report = Report()
    root = Path(git(repo, "rev-parse", "--show-toplevel").strip())
    judge = judge_by_origin(root, report) if git(root, "remote").strip() else judge_by_local_branch(root, report)
    if judge:
        now = time.time()
        clean_worktrees(root, judge, repo_regenerable(root, report), report, dry_run, now)
        clean_branches(root, judge, report, dry_run, now)
    return report.text(root, dry_run)


def hook():
    """The SessionStart hook: clean the repo at the payload's cwd if it opted in."""
    try:
        cwd = json.load(sys.stdin).get("cwd") or "."
    except (ValueError, AttributeError):
        return
    if git(cwd, "config", "--get", "agent.trunkBased", check=False).strip() == "true":
        print(clean(cwd), end="")


def main():
    # A name that is not UTF-8 (git()) would otherwise stop the report after the
    # removals it tells of.
    sys.stdout.reconfigure(errors="backslashreplace")
    if sys.argv[1:] == ["hook"]:
        run = hook
    else:
        p = argparse.ArgumentParser(description="Remove merged worktrees and branches.")
        p.add_argument("--dry-run", action="store_true", help="report, remove nothing")
        p.add_argument("repo", nargs="?", default=".")
        args = p.parse_args()

        def run():
            print(clean(args.repo, args.dry_run) or "trunk-cleanup: nothing to report")
    try:
        run()
    except (OSError, subprocess.SubprocessError) as e:
        print(f"trunk-cleanup: stopped: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
