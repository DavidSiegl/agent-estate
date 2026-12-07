#!/usr/bin/env python3
"""PreToolUse hook: who may write a review verdict, and the receipts that
prove a reviewer did.

The review gate, git/pre-push, passes a commit on lines of a cross-review
record. This hook keeps those lines with the session that owns them, and
leaves a receipt the gate checks when that owner writes them. A session's
role is the AGENT_ESTATE_ROLE it was launched with (the cross-review and lead
skills' launch lines set it): `reviewer`, `auditor` or `implementer`. Unset
means an interactive session: the user's own, or a lead.

Lines owned (a line is one that starts with the key, as the gate reads them):

  in a record, .scratch/reviews/<name>.md
    `Head:` and `Verdict:`   the reviewer's
    `Audit:`                 the auditor's
    Any session may write these in their unreviewed form: `Verdict: requested`,
    `Head:` naming no sha, `Audit: requested`. That is how a record is opened.
    The reviewer and the auditor are held tighter on `Head:` and `Verdict:`,
    below.
    Only the auditor may remove an `Audit:` line or turn one back to
    `requested`, since either can make an audit no longer due.
    Stakes mentioning high   anyone adds one; only the reviewer or the
    auditor may leave the record with fewer, since a raise taken back makes
    the audit no longer due. A Stakes block as the gate reads one
    (`stakes_blocks` in git/pre-push), which wants the audit while any
    block mentions high.
    The reviewer may change `Head:` and `Verdict:` in two ways only: set
    both back to their unreviewed form, from any state, or write a verdict
    (a state other than requested) with a sha on `Head:` over that form. So a
    sha never stands beside a verdict given for another, nor beside none.
    The auditor leaves both as they are: it may run beside the reviewer, and
    a reset of its own would erase the reviewer's verdict.
    While a record has no receipt (below) and its `Head:` names no sha, no
    reviewer or auditor has written on it, so it is still being opened: the
    session opening it, an interactive one or an implementer, may set its
    Stakes and drop `Audit: requested` (the template's line, when no audit
    is due).
  in a ticket, any other .md under a .scratch/ directory
    `Accepted:` and `Dispatch:`   the lead's: no launched role may write them.
  .scratch/reviews/receipts/      nobody's: only this hook writes there.

PreToolUse, for Write, Edit and MultiEdit (and pi's write and edit, which the
pi extension passes as Write and Edit with their own fields): rebuilds the
file as the call would leave it and refuses the call, with exit 2, when an
owned line changes and the session's role does not own it.

PreToolUse, for Bash: refuses a command that names an owned key (`Verdict:`,
`Head:`, `Audit:`, `Accepted:`, `Dispatch:`, as the role may not write it; the
record's three for every role, since a reviewer writing its verdict through
Bash would leave no receipt) or the receipts directory, and also has a
write-shaped part: a `>` or `>>` redirect to anything but /dev/null or
another descriptor, `sed -i`, `perl -i`, `tee`, or the word python, node or
ruby anywhere (an inline script). A command that opens a pull request
(pr_create.PR_CREATE) passes: its description quotes the records it passed
and their verdicts, and the hook cannot tell that text from a write. A text
match, not a parser, like no-verify-push.sh: a false refusal costs one
explained retry; what it misses, that exemption included, is a deliberate
bypass, and the receipts catch that at the gate.

Receipts, for a Write, Edit or MultiEdit it lets a `reviewer` or `auditor`
make to a record: when the call changes the role's state (`Verdict:` and
`Head:` for the reviewer, `Audit:` for the auditor), appends to
<records dir>/receipts/<record name> that state, with the sha beside it
(`Head:`'s, or `Audit:`'s own), as the call leaves the record. The role's
first write to a record that has none of its receipts yet, if it changes no
such state, appends `started` instead, which passes nothing and ends the
record's opening. Nothing is appended that repeats the last receipt of its
kind. A receipt line is

    <verdict|audit> <state> <sha or -> <session id> <UTC time>

and the gate counts a record's `Verdict: pass`/`Head:` and `Audit: pass <sha>`
only when the last receipt of that kind says the same. The receipt is left
before the call runs, since only then are the record's lines before and
after it both known; a call that then fails leaves a receipt the record
does not match, which the gate ignores. A receipt it cannot write refuses
the call with exit 2, since the gate would not count it.

The limit, stated once: every session runs as the same user, with Bash. A
session set on forging a verdict can append a receipt by hand, or copy a
record and its receipts to another name, and the gate cannot tell: a receipt
records neither the record's content nor anything the gate verifies about
the session. What this stops is the shortcut, an agent writing
`Verdict: pass` itself through any editing tool or an obvious shell edit, so
anything past that takes a deliberate act with Bash on files no instruction
sends a session to.

Anything this hook cannot read (no file path, an unreadable file, a payload
that is not JSON) it lets through: the gate stays the check that matters.
"""

import datetime
import importlib.machinery
import importlib.util
import json
import os
import re
import sys

from pr_create import PR_CREATE


def _load_gate():
    """The review gate, git/pre-push beside this file, as a module; the guard
    holds Stakes lines as the gate reads them."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "git", "pre-push")
    loader = importlib.machinery.SourceFileLoader("pre_push", path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("pre_push", loader))
    loader.exec_module(module)
    return module


GATE = _load_gate()

# The role this session was launched as, one of LAUNCHED; "" for a session
# not launched by a skill (the user's own, or a lead).
ROLE = os.environ.get("AGENT_ESTATE_ROLE", "")

# Key -> the role that owns it in a record. Everyone may write the unreviewed form.
RECORD_OWNERS = {"Head": "reviewer", "Verdict": "reviewer", "Audit": "auditor"}
# Keys of a ticket that only an interactive session (the lead) writes.
TICKET_KEYS = ("Accepted", "Dispatch")
# The roles a skill's launch line sets; every other session is interactive.
LAUNCHED = ("implementer", "reviewer", "auditor")
# The roles that may take a high Stakes line off a record no longer being opened.
STAKES_OWNERS = ("reviewer", "auditor")
# The roles that may open a record: lower its Stakes and drop Audit: requested
# while it is being opened (the module docstring says when that ends).
OPENERS = ("", "implementer")
# The (state, sha) of Head: and Verdict: before any reviewer has written them.
UNREVIEWED = ("requested", "-")
# Role -> the kind of receipt its writes leave, and the key of its state line.
RECEIPT_KINDS = {"reviewer": ("verdict", "Verdict"), "auditor": ("audit", "Audit")}

_SHA = re.compile(r"\b[0-9a-f]{7,40}\b")
_WRITE = re.compile(
    r"(?<![-=<>&|])>>?(?![>&]|\s*/dev/null|\s*&)"  # a redirect to a file
    r"|\bsed\s+(?:-[a-zA-Z]*i|--in-place)|\bperl\s+-[a-zA-Z]*i|\btee\b"
    r"|\b(?:python3?|node|ruby)\b")


def owned_lines(text: str, keys) -> list[str]:
    """The lines of text that start with one of keys and a colon, in order."""
    return re.findall(rf"^(?:{'|'.join(keys)}):.*$", text, re.M)


def high_stakes_blocks(text: str) -> list[str]:
    """The Stakes blocks of text that mention high: git/pre-push's
    stakes_blocks(), whose docstring says what a block is."""
    return [block for block in GATE.stakes_blocks(text) if re.search(r"\bhigh\b", block, re.I)]


def unreviewed(line: str) -> bool:
    """Whether a record line is in the form any session may write."""
    key, _, value = line.partition(":")
    value = value.strip()
    if key == "Head":
        return not _SHA.search(value)
    return value == "requested"


def scratch_kind(path: str) -> str | None:
    """`record`, `receipt` or `ticket` for a path the hook guards, else None."""
    parts = os.path.normpath(path).split(os.sep)
    if ".scratch" not in parts:
        return None
    rest = parts[len(parts) - 1 - parts[::-1].index(".scratch") + 1:]
    if rest[:2] == ["reviews", "receipts"]:
        return "receipt"
    if not path.endswith(".md"):
        return None
    if len(rest) == 2 and rest[0] == "reviews":
        return "record"
    return None if rest[:1] == ["reviews"] else "ticket"


def edits_of(tool: str, data: dict) -> list[tuple[str | None, str, bool]] | None:
    """The call's edits in order, as (old text, new text, whether every
    occurrence of old is replaced); a Write is one edit with old None. None
    when the call's shape is unknown. Reads Claude Code's old_string,
    new_string and replace_all, pi's oldText and newText, and either's edits list."""
    if tool == "Write":
        content = data.get("content")
        return [(None, content, False)] if isinstance(content, str) else None
    edits = data.get("edits") if isinstance(data.get("edits"), list) else [data]
    result = []
    for e in edits:
        if not isinstance(e, dict):
            return None
        old = e.get("old_string", e.get("oldText"))
        new = e.get("new_string", e.get("newText"))
        if not isinstance(old, str) or not isinstance(new, str):
            return None
        result.append((old, new, bool(e.get("replace_all"))))
    return result


def text_after(tool: str, data: dict, before: str) -> str | None:
    """The file's text, before, as the call would leave it; None when the call's shape is unknown."""
    edits = edits_of(tool, data)
    if edits is None:
        return None
    text = before
    for old, new, every in edits:
        text = new if old is None else text.replace(old, new) if every else text.replace(old, new, 1)
    return text


def edit_refusal(what: str, before: str, now: str, opening: bool) -> str | None:
    """Why this session may not turn before into now, for a file of kind what;
    None if it may. opening: the file is a record still being opened, as the
    module docstring defines it."""
    if what == "receipt":
        return "Only the record-guard hook writes receipts; no session edits them."
    if what == "ticket":
        if ROLE in LAUNCHED and owned_lines(before, TICKET_KEYS) != owned_lines(now, TICKET_KEYS):
            return (f"A launched {ROLE} may not change a ticket's Accepted: or Dispatch: line; "
                    "those are the lead's (the lead skill, \"The ticket carries the state\").")
        return None
    old, new = owned_lines(before, RECORD_OWNERS), owned_lines(now, RECORD_OWNERS)
    added = [line for line in new if line not in old]
    removed = [line for line in old if line not in new]
    for line in added:
        owner = RECORD_OWNERS[line.split(":", 1)[0]]
        if ROLE != owner and not unreviewed(line):
            return (f"`{line.strip()}` is the {owner}'s to write, and this session is "
                    f"{ROLE or 'not one launched as ' + owner}. The cross-review skill has the roles: "
                    f"launch the {owner} and let it write the line.")
    opener = opening and ROLE in OPENERS
    dropped = [line for line in removed if line.startswith("Audit:")]
    if ROLE != "auditor" and dropped and (
            any(not unreviewed(line) for line in dropped)
            or not (opener or any(line.startswith("Audit:") for line in added))):
        return "Once on a record, the Audit: line stays for every later round (cross-review, \"Security audit\")."
    was, will = owned_state(before, "verdict"), owned_state(now, "verdict")
    if ROLE == "auditor" and was != will:
        return ("Head: and Verdict: are the reviewer's, which may run beside the auditor; leave both as they "
                "are (cross-review's audit.md, step 1).")
    verdict_over_unreviewed = was == UNREVIEWED and will[0] not in ("", UNREVIEWED[0]) and will[1] != "-"
    if ROLE == "reviewer" and was != will and will != UNREVIEWED and not verdict_over_unreviewed:
        if was == UNREVIEWED:
            return ("Head: takes a sha only beside a verdict: write `Head: <sha>` and `Verdict:` as findings, "
                    "pass or blocked in one edit (cross-review's review.md, step 5).")
        return ("A verdict is written only over Head: and Verdict: in their unreviewed form, together with "
                "the sha it is for, so no sha stands beside a verdict given for another. Set both back first, "
                "`Head: <under review>` and `Verdict: requested` in one edit (cross-review's review.md, step 1).")
    if ROLE not in STAKES_OWNERS and not opener and len(high_stakes_blocks(now)) < len(high_stakes_blocks(before)):
        return ("A Stakes line that mentions high, on it or on the lines its open parenthesis wraps onto, "
                "stays on the record; only the reviewer or the auditor "
                "may take one off (cross-review, \"Stakes and severity\": the reviewer raises, never lowers).")
    return None


def bash_refusal(cmd: str) -> str | None:
    """Why this session may not run cmd; None if it may."""
    if not _WRITE.search(cmd) or PR_CREATE.search(cmd):
        return None
    keys = list(RECORD_OWNERS) + (list(TICKET_KEYS) if ROLE in LAUNCHED else [])
    named = [k for k in keys if f"{k}:" in cmd]
    if named or ".scratch/reviews/receipts" in cmd:
        return (f"This command writes and names {', '.join(f'`{k}:`' for k in named) or 'the receipts'}. "
                "Write a record's or ticket's Head:, Verdict:, Audit:, Accepted: and Dispatch: lines with "
                "the Edit or Write tool, where the record-guard hook checks who owns them and leaves the "
                "receipt the review gate needs. (A text match: if the command only reads them, split the "
                "write out of it.)")
    return None


def receipts_path(record: str) -> str:
    """Where the receipts for the record at path record are kept."""
    return os.path.join(os.path.dirname(record), "receipts", os.path.basename(record))


def owned_state(text: str, kind: str) -> tuple[str, str]:
    """The (state, sha or -) that text's lines say for receipts of kind
    `verdict` (Verdict: and Head:) or `audit` (Audit:); state "" when there
    is no such line."""
    if kind == "verdict":
        state = re.search(r"^Verdict:[ \t]*([a-z-]*)", text, re.M)
        head = re.search(r"^Head:[ \t]*([0-9a-f]{7,40})", text, re.M)
        return (state.group(1) if state else "", head.group(1) if head else "-")
    audit = re.search(r"^Audit:[ \t]*([a-z-]*)[ \t]*([0-9a-f]{7,40})?", text, re.M)
    return (audit.group(1), audit.group(2) or "-") if audit else ("", "-")


def leave_receipt(record: str, before: str, now: str, session: str) -> None:
    """Appends this role's receipt for a call that turns the record at path
    record from before into now, as the module docstring says. session is the
    id the receipt names. Raises OSError when the receipts cannot be read or
    written."""
    kind, key = RECEIPT_KINDS[ROLE]
    out = receipts_path(record)
    try:
        with open(out, encoding="utf-8", errors="replace") as f:
            mine = [tuple(line.split()[1:3]) for line in f if line.startswith(kind + " ")]
    except FileNotFoundError:
        mine = []
    if owned_state(before, kind) != owned_state(now, kind):
        entry = owned_state(now, kind)
    elif not mine:
        entry = ("started", "-")
    else:
        return
    if not entry[0] or (mine and mine[-1] == entry):
        return
    os.makedirs(os.path.dirname(out), exist_ok=True)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open(out, "a", encoding="utf-8") as f:
        f.write(f"{kind} {entry[0]} {entry[1]} {session or '-'} {stamp}\n")


def main() -> int:
    """Reads the hook payload on stdin; returns the exit status (2 refuses or reports)."""
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0
    if payload.get("hook_event_name") != "PreToolUse":
        return 0
    tool = payload.get("tool_name")
    data = payload.get("tool_input") or {}
    if tool == "Bash":
        why = bash_refusal(str(data.get("command", "")))
    else:
        path = data.get("file_path")
        if tool not in ("Write", "Edit", "MultiEdit") or not isinstance(path, str):
            return 0
        path = os.path.join(payload.get("cwd") or "", path)
        what = scratch_kind(path)
        if what is None:
            return 0
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                before = f.read()
        except FileNotFoundError:
            before = ""
        except OSError:
            return 0
        now = text_after(tool, data, before)
        if now is None:
            return 0
        opening = (what == "record" and not os.path.exists(receipts_path(path))
                   and owned_state(before, "verdict")[1] == "-")
        why = edit_refusal(what, before, now, opening)
        if why is None and what == "record" and ROLE in RECEIPT_KINDS:
            try:
                leave_receipt(path, before, now, str(payload.get("session_id", "")))
            except OSError as err:
                why = f"no receipt written for {path}, so the review gate would not count this verdict: {err}"
    if why:
        print(f"record-guard: {why}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
