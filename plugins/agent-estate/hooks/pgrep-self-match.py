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
is split into words with the shell's quoting (single quotes hold everything,
double quotes still run `$(...)` and backticks, which open a quoting context of
their own), with heredoc bodies left out (they are data, run later if at all)
and line breaks as command separators. A call is the program's name first in a
simple command: at the start, after a separator or after a keyword such as
`while`, `if` or `!`, past any `NAME=value` prefixes and past a wrapper that
runs the rest of its words as a command (sudo, env, nice, timeout, ...) with
the wrapper's options. Besides the command itself, the scripts it hands to a
shell are read the same way: the script of bash, sh, dash or zsh -c (the first
word that is not an option), the words after `eval`, ssh's remote command (the
words after the host and the options around it, joined, as ssh joins them) and
every `$(...)`, `<(...)` and backtick substitution outside
single quotes. Text that only mentions pgrep, a commit message say, is none of
these. A pattern is read as a Python regular expression, which agrees with
pgrep's extended ones for the literals such loops use. What cannot be read (a
pattern that does not compile, unreadable input) is let through, and a
substitution or quote left open ends at the end of the text: the guard catches
the common slip, not every spelling.
"""
import json
import re
import sys

PROGRAMS = {"pgrep", "pkill", "pidwait"}
SHELLS = {"bash", "sh", "dash", "zsh"}
# Words that, in command position, leave the next word in command position.
KEYWORDS = {"while", "until", "if", "then", "do", "else", "elif", "!", "{"}
# Longest first, so that `&&` is not read as two `&`.
SEPARATORS = ["&&", "||", ";;", "|&", ";", "&", "|", "(", ")"]
# Commands that run the rest of their words as a command: their short options
# that take a value, and how many words they take before the command
# (timeout's duration).
WRAPPERS = {"sudo": ("CDghpRrtTUu", 0), "env": ("CSu", 0), "nice": ("n", 0), "ionice": ("cnp", 0),
            "timeout": ("ks", 1), "stdbuf": ("ioe", 0), "setsid": ("", 0), "nohup": ("", 0),
            "time": ("fo", 0), "command": ("", 0), "exec": ("a", 0)}
SSH_VALUED_SHORT = set("BbcDEeFIiJLlmOoPpQRSWw")
# Options of bash, sh, dash and zsh that take a value: -o pipefail, +O extglob, --rcfile file.
SHELL_VALUED_SHORT = set("oO")
SHELL_VALUED_LONG = {"--rcfile", "--init-file"}
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z_0-9]*\+?=")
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
MAX_DEPTH = 3


def words(script: str, substitutions: list[str]) -> list[str]:
    """script split into words and separators as a shell would roughly split
    it (see the module docstring), a line break being `;`. Appends to
    substitutions the text inside each substitution met outside single
    quotes."""
    script = HEREDOC.sub(lambda m: m.group(0).split("\n", 1)[0], script)
    return scan(script, 0, substitutions, False)[0]


def scan(s: str, i: int, substitutions: list[str], inside: bool) -> tuple[list[str], int]:
    """The words of s from index i, and the index where they stop: the end of
    s, or, when inside is true (i is just past a `$(`), just past the `)` that
    closes it."""
    ws: list[str] = []
    buf: list[str] = []
    started = False  # a word is open, though buf may be empty (`''`)
    depth = 0  # `(` opened since i and not yet closed

    def close() -> None:
        nonlocal started
        if started:
            ws.append("".join(buf))
            buf.clear()
            started = False

    def substitution(start: int, j: int) -> int:
        """Reads the substitution that starts at start (`$(`, `<(`, `>(` or a
        backtick) and whose body starts at j; records the body, adds the
        substitution's text to the word and returns the index just past it."""
        if s[j - 1] == "(":
            end = scan(s, j, [], True)[1]
            body = s[j:end - 1] if s[end - 1:end] == ")" else s[j:end]
        else:
            end = j
            while end < len(s) and s[end] != "`":
                end += 2 if s[end] == "\\" else 1
            body = s[j:end].replace("\\`", "`")
            end += 1
        substitutions.append(body)
        buf.append(s[start:end])
        return end

    while i < len(s):
        c = s[i]
        if c == "\\":
            if s[i + 1:i + 2] != "\n":
                buf.append(s[i + 1:i + 2])
                started = True
            i += 2
        elif c == "'":
            end = s.find("'", i + 1)
            end = len(s) if end < 0 else end
            buf.append(s[i + 1:end])
            started = True
            i = end + 1
        elif c == '"':
            started = True
            i += 1
            while i < len(s) and s[i] != '"':
                if s[i] == "\\" and s[i + 1:i + 2] in ('"', "\\", "$", "`", "\n"):
                    buf.append(s[i + 1] if s[i + 1] != "\n" else "")
                    i += 2
                elif s.startswith("$(", i):
                    i = substitution(i, i + 2)
                elif s[i] == "`":
                    i = substitution(i, i + 1)
                else:
                    buf.append(s[i])
                    i += 1
            i += 1
        elif s.startswith("$(", i):
            started = True
            i = substitution(i, i + 2)
        elif s.startswith(("<(", ">("), i):
            started = True
            i = substitution(i, i + 2)
        elif c == "`":
            started = True
            i = substitution(i, i + 1)
        elif c == "#" and not started:
            end = s.find("\n", i)
            i = len(s) if end < 0 else end
        elif c == "\n":
            close()
            ws.append(";")
            i += 1
        elif c in " \t":
            close()
            i += 1
        elif c == "&" and (s[i - 1:i] in ("<", ">") or s[i + 1:i + 2] == ">"):
            # 2>&1, >&2, &>file: a redirection, not a separator.
            buf.append(c)
            started = True
            i += 1
        elif c in ";&|()":
            close()
            if inside and c == ")":
                if depth == 0:
                    return ws, i + 1
                depth -= 1
            depth += c == "("
            op = next(o for o in SEPARATORS if s.startswith(o, i))
            ws.append(op)
            i += len(op)
        else:
            buf.append(c)
            started = True
            i += 1
    close()
    return ws, i


def patterns(script: str, depth: int = 0) -> list[str]:
    """The patterns of the calls in script (see the module docstring) that
    could match their own shell, in order, nested scripts included."""
    nested: list[str] = []
    ws = words(script, nested)
    found = []
    at_command = True
    i = 0
    while i < len(ws):
        w = ws[i]
        i += 1
        if w in SEPARATORS:
            at_command = True
            continue
        if not at_command or w in KEYWORDS or ASSIGNMENT.match(w):
            continue
        name = w.rsplit("/", 1)[-1]
        rest = simple_command(ws[i:])
        at_command = name in WRAPPERS
        if name in WRAPPERS:
            valued, positional = WRAPPERS[name]
            i += skip_options(rest, set(valued)) + positional
        elif name in PROGRAMS:
            pattern = self_matchable_pattern(rest)
            if pattern is not None:
                found.append(pattern)
        elif name in SHELLS:
            nested += shell_script(rest)
        elif name == "eval":
            nested.append(" ".join(rest))
        elif name == "ssh":
            # Options may follow the host as well as precede it, as OpenSSH reads them.
            after_host = rest[skip_options(rest, SSH_VALUED_SHORT) + 1:]
            nested.append(" ".join(after_host[skip_options(after_host, SSH_VALUED_SHORT):]))
    if depth < MAX_DEPTH:
        for script in nested:
            found += patterns(script, depth + 1)
    return found


def simple_command(rest: list[str]) -> list[str]:
    """The words of rest up to its first separator."""
    for i, a in enumerate(rest):
        if a in SEPARATORS:
            return rest[:i]
    return rest


def shell_script(args: list[str]) -> list[str]:
    """The script a shell runs with -c, given the words after the shell's
    name: [the script], the first word that is not an option, wherever -c
    stands among the options; [] without -c or a script."""
    command = False
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--":
            i += 1
            break
        if a.startswith("--"):
            i += 2 if a in SHELL_VALUED_LONG else 1
        elif a[:1] in ("-", "+") and len(a) > 1:
            command = command or (a[0] == "-" and "c" in a[1:])
            i += option_width(a, SHELL_VALUED_SHORT)
        else:
            break
    return args[i:i + 1] if command else []


def skip_options(args: list[str], valued: set[str]) -> int:
    """How many of args' leading words are options, `--` included, given the
    short options that take a value (a long one is taken as `--name=value`)."""
    i = 0
    while i < len(args) and args[i].startswith("-") and args[i] != "-":
        a = args[i]
        if a == "--":
            return i + 1
        i += option_width(a, valued) if not a.startswith("--") else 1
    return i


def option_width(cluster: str, valued: set[str]) -> int:
    """How many words a short-option cluster such as `-fu` takes: 2 when its
    first value-taking letter is its last, the value being the next word;
    otherwise 1."""
    letters = cluster[1:]
    for j, c in enumerate(letters):
        if c in valued:
            return 2 if j + 1 == len(letters) else 1
    return 1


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
            # Letters after the first value-taking one are its value.
            options = re.split(f"[{''.join(VALUED_SHORT)}]", letters, maxsplit=1)[0]
            full = full or "f" in options
            safe = safe or bool(SAFE_SHORT & set(options))
            i += option_width(a, VALUED_SHORT)
            continue
        pattern = a
        break
    else:
        return None
    return pattern if full and not safe else None


def self_matching(command: str) -> list[str]:
    """The patterns of command's calls that command's own text matches."""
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
