#!/usr/bin/env python3
"""PreToolUse and PostToolUse hook: who may write a review verdict, and the
receipts that prove a reviewer did.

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
    Only the auditor may remove an `Audit:` line or turn one back to
    `requested`, since either can make an audit no longer due.
    `Stakes:` mentioning high   anyone adds one; only the reviewer or the
    auditor may leave the record with fewer, since a raise taken back makes
    the audit no longer due. A Stakes line as the gate reads one
    (`low_stakes` in git/pre-push).
    Until the record has a receipt (below), no reviewer or auditor has
    written on it, so it is still being opened: the session opening it, an
    interactive one or an implementer, may set its Stakes and drop
    `Audit: requested` (the template's line, when no audit is due).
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
ruby anywhere (an inline script). A text match, not a parser, like
no-verify-push.sh: a false refusal costs one explained retry; what it misses
is a deliberate bypass, and the receipts catch that at the gate.

PostToolUse, for Write, Edit and MultiEdit by a `reviewer` or `auditor` on a
record, when the text the call wrote holds its lines whole (the reviewer's
`Head:` and `Verdict:` both, the auditor's `Audit:`): appends a receipt of
them, as written, to <records dir>/receipts/<record name>, when it differs
from the last receipt of its kind. So a receipt attests lines the session
wrote together, not one it found there: a Head moved alone over a previous
round's pass receipts nothing. A call that leaves the record's lines reading
otherwise than the last receipt (or than the unreviewed form, before any)
without writing them whole, a fragment edit say, is reported to the session
with exit 2, since the gate would not count them. A receipt line is

    <verdict|audit> <state> <sha or -> <session id> <UTC time>

and the gate counts a record's `Verdict: pass`/`Head:` and `Audit: pass <sha>`
only when the last receipt of that kind says the same. A receipt it cannot
write is reported to the session with exit 2, since the gate will then refuse
the verdict.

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
import json
import os
import re
import sys

# The role this session was launched as, one of LAUNCHED; "" for a session
# not launched by a skill (the user's own, or a lead).
ROLE = os.environ.get("AGENT_ESTATE_ROLE", "")

# Key -> the role that owns it in a record. Everyone may write the unreviewed form.
RECORD_OWNERS = {"Head": "reviewer", "Verdict": "reviewer", "Audit": "auditor"}
# Keys of a ticket that only an interactive session (the lead) writes.
TICKET_KEYS = ("Accepted", "Dispatch")
# The roles a skill's launch line sets; every other session is interactive.
LAUNCHED = ("implementer", "reviewer", "auditor")
# The roles that may take a high Stakes line off a record that has a receipt.
STAKES_OWNERS = ("reviewer", "auditor")
# The roles that may open a record: change its Stakes and Audit lines freely until it has a receipt.
OPENERS = ("", "implementer")
# Role -> the kind of receipt its writes leave.
RECEIPT_KINDS = {"reviewer": "verdict", "auditor": "audit"}

_SHA = re.compile(r"\b[0-9a-f]{7,40}\b")
_WRITE = re.compile(
    r"(?<![-=<>&|])>>?(?![>&]|\s*/dev/null|\s*&)"  # a redirect to a file
    r"|\bsed\s+(?:-[a-zA-Z]*i|--in-place)|\bperl\s+-[a-zA-Z]*i|\btee\b"
    r"|\b(?:python3?|node|ruby)\b")


def owned_lines(text: str, keys) -> list[str]:
    """The lines of text that start with one of keys and a colon, in order."""
    return re.findall(rf"^(?:{'|'.join(keys)}):.*$", text, re.M)


def high_stakes_lines(text: str) -> list[str]:
    """The lines of text that git/pre-push's low_stakes() reads as Stakes lines
    mentioning high: first word Stakes, in any case and wrapping."""
    return [line for line in re.findall(r"^(?:[^\w\n]|_)*stakes\b.*$", text, re.M | re.I)
            if re.search(r"\bhigh\b", line, re.I)]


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
    None if it may. opening: the file is a record with no receipt yet."""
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
    if ROLE not in STAKES_OWNERS and not opener and len(high_stakes_lines(now)) < len(high_stakes_lines(before)):
        return ("A Stakes line that mentions high stays on the record; only the reviewer or the auditor "
                "may take one off (cross-review, \"Stakes and severity\": the reviewer raises, never lowers).")
    return None


def bash_refusal(cmd: str) -> str | None:
    """Why this session may not run cmd; None if it may."""
    if not _WRITE.search(cmd):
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


def owned_state(text: str, kind: str) -> tuple[str, str, str] | None:
    """The receipt entry, (kind, state, sha or -), that text's lines of kind
    `verdict` (Verdict: and Head:, both needed) or `audit` (Audit:) say; None
    when text lacks them or the state is empty."""
    if kind == "verdict":
        state = re.search(r"^Verdict:[ \t]*([a-z-]*)", text, re.M)
        head = re.search(r"^Head:[ \t]*([0-9a-f]{7,40})?", text, re.M)
        entry = state and head and (kind, state.group(1), head.group(1) or "-")
    else:
        audit = re.search(r"^Audit:[ \t]*([a-z-]*)[ \t]*([0-9a-f]{7,40})?", text, re.M)
        entry = audit and (kind, audit.group(1), audit.group(2) or "-")
    return entry if entry and entry[1] else None


def after_write(record: str, written: str, session: str) -> str | None:
    """Leaves this role's receipt for a call that wrote the text written into
    the record at path record, as the module docstring says; what to tell the
    session when the record's lines now go unreceipted, else None. session is
    the id the receipt names. Raises OSError when the record or its receipts
    cannot be read, or a receipt cannot be written."""
    kind = RECEIPT_KINDS[ROLE]
    out = receipts_path(record)
    try:
        with open(out, encoding="utf-8", errors="replace") as f:
            last = [tuple(line.split()[:3]) for line in f if line.startswith(kind + " ")]
    except FileNotFoundError:
        last = []
    last = last[-1] if last else (kind, "requested", "-")
    entry = owned_state(written, kind)
    if entry is None:
        with open(record, encoding="utf-8", errors="replace") as f:
            now = owned_state(f.read(), kind)
        if now is None or now == last:
            return None
        lines = "Head: and Verdict: lines" if kind == "verdict" else "Audit: line"
        return (f"the record's {lines} now read {' '.join(now[1:])}, which no receipt says, so the review "
                f"gate will not count them. Write the {lines} whole, together, in one Edit, to leave one.")
    if entry != last:
        os.makedirs(os.path.dirname(out), exist_ok=True)
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"{' '.join(entry)} {session or '-'} {stamp}\n")
    return None


def main() -> int:
    """Reads the hook payload on stdin; returns the exit status (2 refuses or reports)."""
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0
    event, tool = payload.get("hook_event_name"), payload.get("tool_name")
    data = payload.get("tool_input") or {}
    if tool == "Bash":
        why = bash_refusal(str(data.get("command", ""))) if event == "PreToolUse" else None
    else:
        path = data.get("file_path")
        if tool not in ("Write", "Edit", "MultiEdit") or not isinstance(path, str):
            return 0
        path = os.path.join(payload.get("cwd") or "", path)
        what = scratch_kind(path)
        if what is None:
            return 0
        if event == "PostToolUse":
            if what != "record" or ROLE not in RECEIPT_KINDS:
                return 0
            written = "\n".join(new for _, new, _ in edits_of(tool, data) or [])
            try:
                why = after_write(path, written, str(payload.get("session_id", "")))
            except OSError as err:
                why = f"no receipt written for {path}, so the review gate will not count this verdict: {err}"
            if why:
                print(f"record-guard: {why}", file=sys.stderr)
                return 2
            return 0
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                before = f.read()
        except FileNotFoundError:
            before = ""
        except OSError:
            return 0
        now = text_after(tool, data, before)
        opening = what == "record" and not os.path.exists(receipts_path(path))
        why = None if now is None else edit_refusal(what, before, now, opening)
    if why:
        print(f"record-guard: {why}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
