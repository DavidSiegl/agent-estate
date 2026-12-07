#!/usr/bin/env python3
"""PreToolUse(Bash) guard: refuses a command that runs `pgrep -f`, `pkill -f`
or `pidwait -f` with a pattern the command's own text matches.

With -f these match a pattern against every process's whole command line.
Claude Code runs a command as `bash -c '<the command>'`, and ssh runs a remote
one the same way, so the shell running the command carries the pattern in its
own command line. pgrep leaves out only itself, not that shell, so the pattern
always matches: `while pgrep -f 'x'; do sleep 5; done` never ends,
`pgrep -f x && ...` always takes the branch, `pidwait -f x` never returns and
`pkill -f x` kills its own shell. Seen on agentbox0, 2026-12-06: two such wait
loops had been polling for two and five days.

Let through, as they cannot match that shell: a call with -A
(--ignore-ancestors, procps-ng 4.0.3 and later), -x (--exact) or -v
(--inverse); a pattern the text does not match, such as one from a variable
(`pgrep -f "$pat"`, where the text holds `$pat`, not its value), the bracket
trick (`pgrep -f '[c]ross-review'`) or an anchored one; and a pid
(`while kill -0 "$pid"`).

Reads the hook's JSON on stdin (`tool_input.command`). Exits 2 with the reason
on stderr to refuse the command, 0 to let it run.

What counts as a call is read the way a shell would, only roughly: the command
is split into words as a POSIX shell splits them, with heredoc bodies left out
(they are data, run later if at all) and line breaks as command separators. A
call is the program's name first in a simple command: at the start, after a
separator or after a keyword such as `while`, `if` or `!`. Besides the command
itself, the scripts it hands to a shell are read the same way: the word after
`-c` of bash, sh, dash or zsh, the words after `eval`, the remote command of
`ssh`, and the contents of `$(...)` and backticks in any word. Text that only
mentions pgrep, a commit message say, is none of these. A pattern is read as a
Python regular expression, which agrees with pgrep's extended ones for the
literals such loops use. What cannot be read (a pattern that does not compile,
a command that does not split, unreadable input) is let through: the guard
catches the common slip, not every spelling.
"""
import json
import re
import shlex
import sys

PROGRAMS = {"pgrep", "pkill", "pidwait"}
SHELLS = {"bash", "sh", "dash", "zsh"}
# Words after which the next word is in command position.
KEYWORDS = {"while", "until", "if", "then", "do", "else", "elif", "!", "time", "{", "exec", "nohup", "command"}
SEPARATORS = {";", "&", "&&", "|", "||", "(", ")", ";;"}
# procps-ng's options that take a value, as a separate word when not attached (`-u 1000`, `-u1000`).
VALUED_SHORT = set("dgGOpPstuUFrq")
VALUED_LONG = {"--delimiter", "--pgroup", "--group", "--older", "--pid", "--parent", "--session", "--terminal",
               "--euid", "--uid", "--pidfile", "--runstates", "--signal", "--ns", "--nslist", "--env", "--cgroup",
               "--queue"}
# Options under which the calling shell cannot match.
SAFE_SHORT = set("Axv")
SAFE_LONG = {"--ignore-ancestors", "--exact", "--inverse"}
REDIRECTION = re.compile(r"^\d*(>>?|<<?|>&|<&|&>>?)")
HEREDOC = re.compile(r"<<-?[ \t]*(['\"]?)([A-Za-z_][A-Za-z_0-9]*)\1[^\n]*\n(.*?\n)?[ \t]*\2[ \t]*(?=\n|$)", re.S)
SUBSTITUTION = re.compile(r"\$\(([^()]*)\)|`([^`]*)`")
MAX_DEPTH = 3


def words(script: str) -> list[str]:
    """script split into words and separators as a shell would roughly split
    it (see the module docstring). Raises ValueError when it does not split."""
    script = HEREDOC.sub(lambda m: m.group(0).split("\n", 1)[0], script)
    script = script.replace("\\\n", " ").replace("\n", " ; ")
    lexer = shlex.shlex(script, posix=True, punctuation_chars=";&|()")
    lexer.whitespace_split = True
    lexer.commenters = ""
    return list(lexer)


def patterns(script: str, depth: int = 0) -> list[str]:
    """The patterns of the calls in script (see the module docstring) that
    could match their own shell, in order, nested scripts included. Raises
    ValueError when script does not split into words."""
    ws = words(script)
    nested = []
    found = []
    for i, w in enumerate(ws):
        for m in SUBSTITUTION.finditer(w):
            nested.append(m.group(1) if m.group(1) is not None else m.group(2))
        at_command = i == 0 or ws[i - 1] in SEPARATORS or ws[i - 1] in KEYWORDS
        if not at_command:
            continue
        name = w.rsplit("/", 1)[-1]
        rest = ws[i + 1:]
        if name in PROGRAMS:
            pattern = self_matchable_pattern(rest)
            if pattern is not None:
                found.append(pattern)
        elif name in SHELLS:
            for j, a in enumerate(rest[:-1]):
                if a in SEPARATORS:
                    break
                if a.startswith("-") and not a.startswith("--") and "c" in a:
                    nested.append(rest[j + 1])
                    break
        elif name == "eval":
            nested.append(" ".join(simple_command(rest)))
        elif name == "ssh":
            nested += [a for a in simple_command(rest) if " " in a]
    if depth < MAX_DEPTH:
        for script in nested:
            try:
                found += patterns(script, depth + 1)
            except ValueError:
                pass
    return found


def simple_command(rest: list[str]) -> list[str]:
    """The words of rest up to its first separator."""
    for i, a in enumerate(rest):
        if a in SEPARATORS:
            return rest[:i]
    return rest


def self_matchable_pattern(args: list[str]) -> str | None:
    """The pattern of one pgrep, pkill or pidwait call given the words after
    its name, when the call matches full command lines (-f) and nothing in it
    keeps its own shell out (-A, -x, -v); None otherwise, and when it has no
    pattern."""
    full = safe = False
    args = simple_command(args)
    i = 0
    while i < len(args):
        a = args[i]
        if REDIRECTION.match(a):
            # `>/dev/null` is one word; `> /dev/null` two.
            i += 1 if REDIRECTION.sub("", a) else 2
            continue
        if a == "--":
            pattern = args[i + 1] if i + 1 < len(args) else None
            break
        if a.startswith("--"):
            name = a.split("=", 1)[0]
            full = full or name == "--full"
            safe = safe or name in SAFE_LONG
            i += 2 if name in VALUED_LONG and "=" not in a else 1
            continue
        if a.startswith("-") and len(a) > 1:
            letters = a[1:]
            # pkill's signal, -9, -HUP, -USR1: not a cluster of options.
            if letters.isdigit() or (len(letters) > 1 and letters.isalnum() and letters.isupper()):
                i += 1
                continue
            step = 1
            for j, c in enumerate(letters):
                full = full or c == "f"
                safe = safe or c in SAFE_SHORT
                if c in VALUED_SHORT:
                    # The value is the rest of the word, or else the next word.
                    step = 1 if j + 1 < len(letters) else 2
                    break
            i += step
            continue
        pattern = a
        break
    else:
        return None
    return pattern if full and not safe else None


def self_matching(command: str) -> list[str]:
    """The patterns of command's calls that command's own text matches.
    Raises ValueError when command does not split."""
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
    print(f"""pgrep/pkill/pidwait -f with {named}, which this command's own text matches. The shell that
runs the command (bash -c, as Claude Code and ssh run it) carries that text in its command line,
and pgrep leaves out only itself: the pattern always matches, so a wait loop on it never ends and
pkill kills its own shell. Wait on a pid instead (`while kill -0 "$pid"`), add -A
(--ignore-ancestors, procps-ng 4.0.3+), or give a pattern the text cannot match: from a variable
(pat=x; pgrep -f "$pat"), or with the bracket trick (pgrep -f '[x]yz').""", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
