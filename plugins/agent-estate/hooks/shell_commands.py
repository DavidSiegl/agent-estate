"""The commands a Bash command line runs, read the way a shell would, only
roughly: what the PreToolUse(Bash) hooks that look for a program's call
(pgrep-self-match.py, and pr_create.py for readme-sync.py and plugin-version.py)
share, so that text which only mentions a program, a commit message or a grep
pattern say, is not taken for a call.

The text is split into words with the shell's quoting (single quotes hold
everything, double quotes still run `$(...)` and backticks, which open a
quoting context of their own), with heredoc bodies left out (they are data,
run later if at all; a heredoc is a `<<WORD`, its word maybe quoted or
after a backslash, outside quotes and arithmetic, and one whose delimiter line
never comes runs to the end, as in bash), and line breaks as command
separators. Arithmetic, `$((...))`, the `((...))` command and the older
`$[...]`, runs no command of its own and is read only for the substitutions in
it; as in bash, `$((` or `((` is arithmetic only when it closes with `))`, and
is otherwise a substitution or subshell holding a subshell. A command is a
simple command's words from its program's name: at the start, after a
separator or after a keyword such as `while`, `if`, `then` or `!`, past any
`NAME=value` prefixes and past a wrapper that runs the rest of its words as a
command (sudo, env, nice, timeout, ...) with the wrapper's options. Besides the
text itself, the scripts it hands to a shell are read the same way: the script
of bash, sh, dash or zsh -c (the first word that is not an option), the words
after `eval`, ssh's remote command (the words after the host and the options
around it, joined, as ssh joins them) and every `$(...)`, `<(...)` and backtick
substitution outside single quotes, to a depth of three (and a substitution
nested more than MAX_NESTING deep is skipped, not read). A substitution or
quote left open ends at the end of the text. Not followed: aliases, functions,
scripts in files, xargs, and `for`, `case` and `[[`, whose words are taken as a
command of their own.
"""
import functools
import re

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
# A heredoc's start and its delimiter word (group 2), quoted or after a
# backslash or bare; `<<<` is a here-string.
HEREDOC = re.compile(r"(?<!<)<<(?!<)-?[ \t]*\\?(['\"]?)([A-Za-z_][A-Za-z_0-9]*)\1")
MAX_DEPTH = 3
# Substitutions nested deeper than this are skipped by counting parentheses,
# not read, so that no text recurses past Python's stack (review 35, F9).
MAX_NESTING = 50


def commands(script: str) -> list[list[str]]:
    """Every command script runs (see the module docstring), in order, the
    scripts it hands to a shell after its own: each as its words with quoting
    removed, the program's name as written (`/usr/bin/gh`) first, up to the
    next separator. Redirections stay among the words (`>/dev/null`). Never
    raises on any text."""
    return _commands(script, 0)


def option_width(cluster: str, valued: set[str]) -> int:
    """How many words a short-option cluster such as `-fu` takes, given the
    option letters that take a value: 2 when its first value-taking letter is
    its last, the value being the next word; otherwise 1."""
    letters = cluster[1:]
    for j, c in enumerate(letters):
        if c in valued:
            return 2 if j + 1 == len(letters) else 1
    return 1


def _commands(script: str, depth: int) -> list[list[str]]:
    nested: list[str] = []
    ws = _words(script, nested)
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
        rest = _simple_command(ws[i:])
        at_command = name in WRAPPERS
        if name in WRAPPERS:
            valued, positional = WRAPPERS[name]
            i += _skip_options(rest, set(valued)) + positional
            continue
        found.append([w, *rest])
        if name in SHELLS:
            nested += _shell_script(rest)
        elif name == "eval":
            nested.append(" ".join(rest))
        elif name == "ssh":
            # Options may follow the host as well as precede it, as OpenSSH reads them.
            after_host = rest[_skip_options(rest, SSH_VALUED_SHORT) + 1:]
            nested.append(" ".join(after_host[_skip_options(after_host, SSH_VALUED_SHORT):]))
    if depth < MAX_DEPTH:
        for script in nested:
            found += _commands(script, depth + 1)
    return found


def _words(script: str, substitutions: list[str]) -> list[str]:
    """script split into words and separators, a line break being `;`.
    Appends to substitutions the text inside each substitution met outside
    single quotes."""
    return _scan(script, 0, substitutions, False, 0)[0]


def _scan(s: str, i: int, substitutions: list[str], inside: bool, level: int,
          arithmetic: bool = False) -> tuple[list[str], int]:
    """The words of s from index i, and the index where they stop: the end of
    s, or, when inside is true (i is just past a `$(`), just past the `)` that
    closes it. level is how many substitutions and arithmetic bodies enclose
    i. arithmetic true means s is an arithmetic body, read only for its
    substitutions: it has no heredocs, comments or arithmetic commands."""
    ws: list[str] = []
    buf: list[str] = []
    started = False  # a word is open, though buf may be empty (`''`)
    depth = 0  # `(` opened since i and not yet closed
    heredocs: list[str] = []  # delimiters of heredocs started on the current line

    def close() -> None:
        nonlocal started
        if started:
            ws.append("".join(buf))
            buf.clear()
            started = False

    def arithmetic_body(j: int, k: int) -> None:
        """Records the substitutions in the arithmetic body s[j:k]."""
        if level < MAX_NESTING:
            _scan(s[j:k], 0, substitutions, False, level + 1, True)

    def substitution(start: int, j: int) -> int:
        """Reads the substitution that starts at start (`$(`, `<(`, `>(` or a
        backtick) and whose body starts at j; records the body, adds the
        substitution's text to the word and returns the index just past it."""
        if s.startswith("$((", start) and (end := _arithmetic_end(s, start + 3, "))")):
            arithmetic_body(start + 3, end - 2)
            buf.append(s[start:end])
            return end
        if s[j - 1] == "(":
            end = _scan(s, j, [], True, level + 1)[1] if level < MAX_NESTING else _paren_end(s, j)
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
        elif s.startswith("$[", i) and (end := _arithmetic_end(s, i + 2, "]")):
            started = True
            arithmetic_body(i + 2, end - 1)
            buf.append(s[i:end])
            i = end
        elif s.startswith("((", i) and not started and not arithmetic and (end := _arithmetic_end(s, i + 2, "))")):
            arithmetic_body(i + 2, end - 2)
            ws.append(s[i:end])
            i = end
        elif s.startswith(("<(", ">("), i):
            started = True
            i = substitution(i, i + 2)
        elif c == "`":
            started = True
            i = substitution(i, i + 1)
        elif c == "#" and not started and not arithmetic:
            end = s.find("\n", i)
            i = len(s) if end < 0 else end
        elif c == "\n":
            close()
            ws.append(";")
            i = _after_heredoc_bodies(s, i + 1, heredocs)
            heredocs.clear()
        elif c == "<" and not arithmetic and (m := HEREDOC.match(s, i)):
            heredocs.append(m.group(2))
            buf.append(m.group(0))
            started = True
            i = m.end()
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


def _after_heredoc_bodies(s: str, i: int, delimiters: list[str]) -> int:
    """Where the text resumes after the bodies of heredocs with these
    delimiters, in order, given i at the start of the line after their
    command: past each one's delimiter line, or the end of s when one never
    comes, as bash reads it."""
    for delimiter in delimiters:
        while i < len(s):
            nl = s.find("\n", i)
            line, i = (s[i:], len(s)) if nl < 0 else (s[i:nl], nl + 1)
            if line.strip(" \t") == delimiter:
                break
    return i


def _arithmetic_end(s: str, j: int, closer: str) -> int | None:
    """Just past the end of the arithmetic whose body starts at j: the `))`
    (closer "))", after `((` or `$((`) or `]` (closer "]", after `$[`) that
    closes it, counting nested brackets of its kind and skipping quoted text
    and backtick substitutions. None when it never comes, when its brackets
    nest more than MAX_NESTING deep, or when a `)` alone closes the `((`, which
    bash then reads as a subshell inside a subshell or substitution.

    This only scans forward, never through _scan, so that reading a text that
    is not arithmetic after all costs no more than the scan; and the nesting
    bound keeps a run of unclosed `((`, each looking for its end, linear."""
    opener, close = ("(", ")") if closer == "))" else ("[", "]")
    depth = 0
    i = j
    while i < len(s):
        c = s[i]
        if c == "\\":
            i += 1
        elif c in "'`":
            i = s.find(c, i + 1)
            if i < 0:
                return None
        elif c == '"':
            i += 1
            while i < len(s) and s[i] != '"':
                i += 2 if s[i] == "\\" else 1
        elif c == opener:
            depth += 1
            if depth > MAX_NESTING:
                return None
        elif c == close:
            if depth == 0:
                if closer == "]":
                    return i + 1
                return i + 2 if s.startswith("))", i) else None
            depth -= 1
        i += 1
    return None


def _paren_end(s: str, j: int) -> int:
    """Just past the `)` that closes the `(` at j - 1, counting nested
    parentheses and nothing else, or the end of s when none does."""
    return _closers(s).get(j - 1, len(s))


@functools.lru_cache(maxsize=8)
def _closers(s: str) -> dict[int, int]:
    """For each `(` in s that a `)` matches, its index -> the index just past
    that match. Found in one pass and kept per text, so that the
    substitutions nested past MAX_NESTING, each looking for its match, stay
    linear."""
    stack, ends = [], {}
    for i, c in enumerate(s):
        if c == "(":
            stack.append(i)
        elif c == ")" and stack:
            ends[stack.pop()] = i + 1
    return ends


def _simple_command(rest: list[str]) -> list[str]:
    """The words of rest up to its first separator."""
    for i, a in enumerate(rest):
        if a in SEPARATORS:
            return rest[:i]
    return rest


def _shell_script(args: list[str]) -> list[str]:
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


def _skip_options(args: list[str], valued: set[str]) -> int:
    """How many of args' leading words are options, `--` included, given the
    short options that take a value (a long one is taken as `--name=value`)."""
    i = 0
    while i < len(args) and args[i].startswith("-") and args[i] != "-":
        a = args[i]
        if a == "--":
            return i + 1
        i += option_width(a, valued) if not a.startswith("--") else 1
    return i
