#!/usr/bin/env python3
"""PreToolUse(Bash) guard: refuses a command that runs `pgrep -f` or `pkill -f`
with a pattern the command's own text matches.

With -f, pgrep and pkill match a pattern against every process's whole command
line. Claude Code runs a command as `bash -c '<the command>'`, and ssh runs a
remote one the same way, so the shell running the command carries the pattern
in its own command line. pgrep leaves out only itself, not that shell, so the
pattern always matches: `while pgrep -f 'x'; do sleep 5; done` never ends,
`pgrep -f x && ...` always takes the branch, and `pkill -f x` kills its own
shell. Seen on agentbox0, 2026-12-06: two such wait loops had been polling for
two and five days.

A pattern the command's text cannot match is let through: one built from a
variable (`pgrep -f "$pat"`, where the text holds `$pat`, not its value), the
bracket trick (`pgrep -f '[c]ross-review'`), an anchored one the text does not
start with, or a pid instead (`while kill -0 "$pid"`).

Reads the hook's JSON on stdin (`tool_input.command`). Exits 2 with the reason
on stderr to refuse the command, 0 to let it run. The command is split as a
POSIX shell would split words, and a quoted word that itself holds `pgrep` or
`pkill`, such as the script given to `bash -c`, `sh -c` or `ssh`, is split
again. A pattern is read as a Python regular expression, which agrees with
pgrep's extended ones for the literals such loops use; one that does not
compile, and a command that does not split (an unclosed quote, a heredoc
shlex cannot follow), are let through, as is any unreadable input.
"""
import json
import re
import shlex
import sys

PROGRAMS = {"pgrep", "pkill"}
# Options of procps-ng's pgrep and pkill that take a value, as a separate word
# when not attached (`-u 1000`, `-u1000`).
VALUED_SHORT = set("dgGPstuUFr")
VALUED_LONG = {"--delimiter", "--pgroup", "--group", "--parent", "--session", "--terminal", "--euid", "--uid",
               "--pidfile", "--runstates", "--signal", "--ns", "--nslist", "--env", "--cgroup"}
SEPARATORS = {";", "&", "&&", "|", "||", "(", ")", "\n"}
MAX_DEPTH = 3


def patterns(command: str, depth: int = 0) -> list[str]:
    """The patterns of every `pgrep -f` and `pkill -f` call in command, in the
    order they appear, nested scripts included (see the module docstring).
    Raises ValueError when command does not split into words."""
    lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|()")
    lexer.whitespace_split = True
    lexer.commenters = ""
    words = list(lexer)
    found = []
    for i, word in enumerate(words):
        if word.rsplit("/", 1)[-1] in PROGRAMS:
            pattern = full_match_pattern(words[i + 1:])
            if pattern is not None:
                found.append(pattern)
        elif depth < MAX_DEPTH and any(p in word for p in PROGRAMS) and any(c.isspace() for c in word):
            try:
                found += patterns(word, depth + 1)
            except ValueError:
                pass
    return found


def full_match_pattern(args: list[str]) -> str | None:
    """The pattern of one pgrep or pkill call given the words after its name,
    when the call has -f (or --full); None otherwise, and when it has no
    pattern."""
    full = False
    i = 0
    while i < len(args):
        a = args[i]
        if a in SEPARATORS:
            return None
        if a == "--":
            return args[i + 1] if full and i + 1 < len(args) and args[i + 1] not in SEPARATORS else None
        if a.startswith("--"):
            name = a.split("=", 1)[0]
            full = full or name == "--full"
            i += 2 if name in VALUED_LONG and "=" not in a else 1
            continue
        if a.startswith("-") and len(a) > 1:
            letters = a[1:]
            # pkill's signal, -9, -HUP, -USR1: not a cluster of options.
            if letters.isdigit() or (len(letters) > 1 and letters.isalnum() and letters.isupper()):
                i += 1
                continue
            for j, c in enumerate(letters):
                if c == "f":
                    full = True
                if c in VALUED_SHORT:
                    # The value is the rest of the word, or else the next word.
                    i += 1 if j + 1 < len(letters) else 2
                    break
            else:
                i += 1
            continue
        return a if full else None
    return None


def self_matching(command: str) -> list[str]:
    """The patterns of command's `pgrep -f` and `pkill -f` calls that command's
    own text matches. Raises ValueError when command does not split."""
    hits = []
    for p in patterns(command):
        try:
            if re.search(p, command):
                hits.append(p)
        except re.error:
            pass
    return hits


def main() -> int:
    try:
        command = json.load(sys.stdin)["tool_input"]["command"]
        hits = self_matching(command)
    except (ValueError, KeyError, TypeError):
        return 0
    if not hits:
        return 0
    named = ", ".join(repr(p) for p in hits)
    print(f"""pgrep/pkill -f with {named}, which this command's own text matches. The shell that runs
the command (bash -c, as Claude Code and ssh run it) carries that text in its command line, and
pgrep leaves out only itself: the pattern always matches, so a wait loop on it never ends and
pkill kills its own shell. Wait on a pid instead (`while kill -0 "$pid"`), or give a pattern the
text cannot match: from a variable (pat=x; pgrep -f "$pat"), or with the bracket trick
(pgrep -f '[x]yz').""", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
