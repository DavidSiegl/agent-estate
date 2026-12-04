#!/usr/bin/env bash
# PreToolUse(Bash) guard for the review gate, git/pre-push: refuses a Claude
# command that pushes with --no-verify, which makes git skip every pre-push
# hook and with it the gate.
#
# A plain text match, not a parser: any command that contains both `push` and
# `--no-verify` is refused, `git commit --no-verify && git push` included. A
# false refusal costs one explained retry; what it misses is a flag spelt so
# that no text match sees it, which is a deliberate bypass, not a slip.
# REVIEW_GATE=off in the command lets it through, as it does the gate.
#
# Without jq it cannot pick the command out of the payload, so it matches the
# whole payload (a description or cwd naming either word counts) and honours
# no REVIEW_GATE=off, since that could sit in any field; its refusal says so.
set -uo pipefail

payload=$(cat) || exit 0
if ! command -v jq >/dev/null; then
    [[ $payload == *push* && $payload == *--no-verify* ]] || exit 0
    cat >&2 <<'EOF'
This command, or its description or working directory, mentions both push and
--no-verify, and without jq the agent-estate plugin's no-verify guard cannot
tell which: it refuses all such commands, REVIEW_GATE=off included. Install jq,
or reword the command so it does not name both.
EOF
    exit 2
fi
cmd=$(jq -r '.tool_input.command // empty' <<<"$payload" 2>/dev/null) || exit 0
[[ $cmd == *push* && $cmd == *--no-verify* ]] || exit 0
[[ $cmd == *REVIEW_GATE=off* ]] && exit 0

cat >&2 <<'EOF'
No --no-verify on a push: it skips git's pre-push hooks, and with them the review
gate (the agent-estate plugin's hooks/git/pre-push) and the repo's own pre-push hook. Push
without it. If a hook refuses the push, its message says what it needs: for
the review gate, a cross-review record that passed the commit being pushed.
EOF
exit 2
