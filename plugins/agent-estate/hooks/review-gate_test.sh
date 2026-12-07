#!/usr/bin/env bash
# Tests for the review gate, git/pre-push: run `bash review-gate_test.sh`; exits
# non-zero on a failure. Real pushes into a bare remote, with core.hooksPath
# set the way ../git-hooks-path.sh sets it for Claude: a main checkout with
# .scratch/reviews, a branch b with an unreviewed commit, a linked worktree on b.
set -u
HOOKS=${HOOKS:-$(cd "$(dirname "$0")/git" && pwd)}
T=$(mktemp -d) || exit 1
trap 'chmod -R u+rwX "$T"; rm -rf "$T"' EXIT
export GIT_CONFIG_COUNT=3 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=$HOOKS \
    GIT_CONFIG_KEY_1=user.name GIT_CONFIG_VALUE_1=t GIT_CONFIG_KEY_2=user.email GIT_CONFIG_VALUE_2=t@t
g() { git "$@" >/dev/null 2>&1; }

g init -q --bare -b main "$T/remote.git"
g init -q -b main "$T/repo" && g -C "$T/repo" commit --allow-empty -m m
g -C "$T/repo" remote add origin "$T/remote.git"
g -C "$T/repo" branch b && g -C "$T/repo" checkout -q b && g -C "$T/repo" commit --allow-empty -m b && g -C "$T/repo" checkout -q main
g -C "$T/repo" tag v1 b
g -C "$T/repo" worktree add "$T/repo-wt" b
g init -q -b main "$T/plain" && g -C "$T/plain" commit --allow-empty -m p && g -C "$T/plain" remote add origin "$T/remote.git"
M=$(git -C "$T/repo" rev-parse main); B=$(git -C "$T/repo" rev-parse b)
mkdir -p "$T/repo/.scratch/reviews"
printf 'Stakes: normal (x)\nHead: %s\nVerdict: pass\n' "$M" > "$T/repo/.scratch/reviews/01-main.md"
printf 'Stakes: normal (x)\nHead: %s\nVerdict: findings\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"

fail=0
# Writes, for every record, the receipts record-guard.py leaves when a reviewer and an
# auditor write its lines, so that the records alone decide; RECEIPTS=off skips it.
receipts() {
    local r name
    [ "${RECEIPTS:-}" = off ] && return
    rm -rf "$T/repo/.scratch/reviews/receipts"
    mkdir -p "$T/repo/.scratch/reviews/receipts"
    for r in "$T/repo/.scratch/reviews/"*.md; do
        [ -r "$r" ] || continue
        name=$(basename "$r")
        sed -nE '/^Verdict:/{s/^Verdict:[ \t]*([a-z-]*).*/\1/p;q}' "$r" | while read -r v; do
            printf 'verdict %s %s s t\n' "$v" "$(sed -nE '/^Head:/{s/^Head:[ \t]*([0-9a-f]{7,40}).*/\1/p;q}' "$r" | grep . || echo -)"
        done >> "$T/repo/.scratch/reviews/receipts/$name"
        sed -nE '/^Audit:/{s/^Audit:[ \t]*([a-z-]*)[ \t]*([0-9a-f]{7,40})?.*/audit \1 \2/p;q}' "$r" \
            | awk '{print $1, $2, ($3 == "" ? "-" : $3), "s", "t"}' >> "$T/repo/.scratch/reviews/receipts/$name"
    done
}
# expected exit (0 pushed, 1 refused), directory, push arguments; REVIEW_GATE
# may be set in the environment of the call.
check() {
    local want=$1 dir=$2 out rc
    shift 2
    receipts
    out=$(git -C "$dir" push -q "$@" 2>&1)
    rc=$?
    [ "$rc" = 0 ] || rc=1
    if [ "$rc" = "$want" ]; then echo "ok   $rc  [$dir] $*"; else echo "FAIL $rc (want $want)  [$dir] $*"; echo "$out" | head -4; fail=1; fi
}
R=$T/repo W=$T/repo-wt

check 0 "$R" origin main
check 1 "$R" origin b
check 1 "$R" origin main:other b
check 1 "$R" --all origin
check 1 "$R" origin v1
check 1 "$W" -u origin b
check 1 "$W" origin HEAD:refs/heads/other
check 0 "$R" origin main            # up to date: no ref to update
REVIEW_GATE=off check 0 "$R" origin b
check 0 "$R" origin :b              # a deletion sends no commit
check 0 "$T/plain" origin main:plain

printf 'Stakes: normal (x)\nHead: %s\nVerdict: pass\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
# A record, a records directory or a .scratch the gate cannot read passes
# nothing, though 02-b.md passes b: the working tree is the gated session's to
# change, so a chmod there must not open the gate.
receipts
for p in .scratch/reviews/02-b.md .scratch/reviews .scratch; do
    chmod 000 "$T/repo/$p"
    RECEIPTS=off check 1 "$R" origin b:unreadable
    chmod 755 "$T/repo/$p"
done
chmod 644 "$T/repo/.scratch/reviews/02-b.md"
check 0 "$W" -u origin b
check 0 "$R" origin v1
# A worktree with a .scratch/reviews of its own still reads the main checkout's.
mkdir -p "$W/.scratch/reviews"
check 0 "$W" origin b:wt
# Off the remote again, so that the record alone decides (see below for a commit it has).
g -C "$R" push -q origin :b :wt
printf 'Stakes: normal (x)\nHead: %s\nVerdict: findings\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$W" origin b:wt2

# A record with an Audit line passes only when the audit passed for the reviewed head.
printf 'Head: %s\nVerdict: pass\nAudit: requested\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$R" origin b:audit-requested
printf 'Head: %s\nVerdict: pass\nAudit: pass %s\n' "$B" "$M" > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$R" origin b:audit-other-head
printf 'Head: %s\nVerdict: pass\nAudit: pass\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$R" origin b:audit-no-sha
printf 'Head: %s\nVerdict: findings\nAudit: pass %s\n' "$B" "$B" > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$R" origin b:audit-only
printf 'Head: %s\nVerdict: pass\nAudit: pass %s\n' "$B" "${B:0:8}" > "$T/repo/.scratch/reviews/02-b.md"
check 0 "$R" origin b:audited
g -C "$R" push -q origin :audited
# Stakes: high wants an audit even when the record has no Audit line.
printf 'Stakes: high (x)\nHead: %s\nVerdict: pass\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$R" origin b:high-unaudited
printf 'Stakes: normal (x)\nHead: %s\nVerdict: pass\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
check 0 "$R" origin b:normal
g -C "$R" push -q origin :normal
# A Stakes line the gate cannot read as normal or low, or none, is taken as high.
printf 'Stakes: High (x)\nHead: %s\nVerdict: pass\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$R" origin b:high-capital
printf '**Stakes:** low (x)\nHead: %s\nVerdict: pass\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$R" origin b:stakes-bold
printf 'Head: %s\nVerdict: pass\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$R" origin b:no-stakes
printf 'Stakes: Low (x)\nHead: %s\nVerdict: pass\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
check 0 "$R" origin b:low-capital
g -C "$R" push -q origin :low-capital
# A reason may hold parentheses of its own, and wrap onto the next line.
printf 'Stakes: low (merges, each passed by its own record (468, 471))\nHead: %s\nVerdict: pass\n' "$B" \
    > "$T/repo/.scratch/reviews/02-b.md"
check 0 "$R" origin b:reason-nested
g -C "$R" push -q origin :reason-nested
printf 'Stakes: normal (a reason long enough\nto wrap)\nHead: %s\nVerdict: pass\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
check 0 "$R" origin b:reason-wrapped
g -C "$R" push -q origin :reason-wrapped
# A raise in a wrapped reason's next line still wants the audit, and so does a reason never closed.
printf 'Stakes: normal (raised to\nhigh: x)\nHead: %s\nVerdict: pass\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$R" origin b:raised-wrapped
printf 'Stakes: normal (x\n\nHead: %s\nVerdict: pass\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$R" origin b:reason-unclosed
# Any line starting with the word wraps the same way, so a raise on its next line still wants the audit.
printf 'Stakes: low (x)\nStakes (raised, see\nhigh)\nHead: %s\nVerdict: pass\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$R" origin b:raised-wrapped-no-colon
printf 'Stakes: low (x)\nStakes note: (see\nhigh)\nHead: %s\nVerdict: pass\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$R" origin b:raised-wrapped-note
# A `)` with none open closes nothing, so it does not hide the `(` after it.
printf 'Stakes: low (x)\nStakes ) (raised to\nhigh)\nHead: %s\nVerdict: pass\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$R" origin b:raised-wrapped-stray
# A reason ends at the parenthesis that closes it: a second group, or text after it, is not a reason.
printf 'Stakes: low (x) (y)\nHead: %s\nVerdict: pass\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$R" origin b:reason-two-groups
printf 'Stakes: low (a) deploys to production (b)\nHead: %s\nVerdict: pass\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$R" origin b:reason-text-between
# Every Stakes line counts: a later raise, a combined or a run-on value all want the audit.
printf 'Stakes: normal (x)\nHead: %s\nVerdict: pass\n\n## Round 2\n\nStakes: high (raised)\n' "$B" \
    > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$R" origin b:raised-below
printf 'Stakes: high (x)\nHead: %s\nVerdict: pass\n\n## Files\n\nStakes: low (x)\n' "$B" \
    > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$R" origin b:low-below
printf 'Stakes: normal, raised to high (x)\nHead: %s\nVerdict: pass\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$R" origin b:raised-in-place
printf 'Stakes: low-ish (x)\nHead: %s\nVerdict: pass\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$R" origin b:low-ish
printf 'Stakes: normal -> high (x)\nHead: %s\nVerdict: pass\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$R" origin b:raised-arrow
printf 'Stakes: normal (raised to high: x)\nHead: %s\nVerdict: pass\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$R" origin b:raised-in-reason
printf 'Stakes: low but raised to high\nHead: %s\nVerdict: pass\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$R" origin b:raised-words
# Only a line whose first word is Stakes followed by a colon counts: prose starting with the
# word does not, nor does a blank or rule line above the real one.
printf -- '---\nStakes: normal (x)\nHead: %s\nVerdict: pass\n\nStakes table bar, so noise.\n' "$B" \
    > "$T/repo/.scratch/reviews/02-b.md"
check 0 "$R" origin b:stakes-prose
g -C "$R" push -q origin :stakes-prose
# Prose that mentions the stakes behind a parenthesis or a bullet, saying low or normal and
# nothing more, is prose too: a reviewer's wrapped "(Stakes: low)." once demanded an audit. It
# is not the record's own line, so it cannot stand in for one, and any other value, or more
# words after low or normal (a raise that starts with them), still wants the audit (review 36, F2).
printf 'Stakes: low (x)\nHead: %s\nVerdict: pass\n\n## Round 1\n\nThe change is small\n(Stakes: low).\nNothing else.\n- Stakes: normal.\n' "$B" \
    > "$T/repo/.scratch/reviews/02-b.md"
check 0 "$R" origin b:stakes-quoted
g -C "$R" push -q origin :stakes-quoted
printf -- '- Stakes: low (x)\nHead: %s\nVerdict: pass\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$R" origin b:stakes-only-quoted
printf 'Stakes: low (x)\nHead: %s\nVerdict: pass\n\n(Stakes: critical)\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$R" origin b:stakes-quoted-other
printf 'Stakes: low (x)\nHead: %s\nVerdict: pass\n\n- Stakes: low -> critical, touches auth\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$R" origin b:stakes-quoted-raise
printf 'Stakes: normal (x)\nHead: %s\nVerdict: pass\n\n(Stakes: normal, should be raised: a deploy)\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$R" origin b:stakes-quoted-reason
printf 'Stakes: low (x)\nHead: %s\nVerdict: pass\n\n**Stakes:** normal; raised to security\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$R" origin b:stakes-bold-raise
# A raise written without the colon still wants the audit.
printf 'Stakes: normal (x)\nHead: %s\nVerdict: pass\n\n**Stakes** -> high (raised)\n' "$B" \
    > "$T/repo/.scratch/reviews/02-b.md"
check 1 "$R" origin b:raised-no-colon
# A record whose due audit has not passed vetoes its head, however many others pass it.
printf 'Head: %s\nVerdict: pass\nAudit: findings %s\n' "$B" "$B" > "$T/repo/.scratch/reviews/02-b.md"
printf 'Stakes: normal (x)\nHead: %s\nVerdict: pass\n' "$B" > "$T/repo/.scratch/reviews/03-b-again.md"
check 1 "$R" origin b:vetoed
rm "$T/repo/.scratch/reviews/03-b-again.md"

# A verdict counts only with a reviewer's receipt that says the same, an audit only with an
# auditor's: none, an older one, or one for another head passes nothing.
printf 'Stakes: normal (x)\nHead: %s\nVerdict: pass\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"
rm -rf "$T/repo/.scratch/reviews/receipts"
RECEIPTS=off check 1 "$R" origin b:no-receipt
mkdir -p "$T/repo/.scratch/reviews/receipts"
printf 'verdict pass %s s t\nverdict findings %s s t\n' "$B" "$B" > "$T/repo/.scratch/reviews/receipts/02-b.md"
RECEIPTS=off check 1 "$R" origin b:receipt-findings
printf 'verdict pass %s s t\n' "$M" > "$T/repo/.scratch/reviews/receipts/02-b.md"
RECEIPTS=off check 1 "$R" origin b:receipt-other-head
printf 'verdict findings %s s t\nverdict pass %s s t\n' "$B" "$B" > "$T/repo/.scratch/reviews/receipts/02-b.md"
RECEIPTS=off check 0 "$R" origin b:receipted
g -C "$R" push -q origin :receipted
printf 'Head: %s\nVerdict: pass\nAudit: pass %s\n' "$B" "$B" > "$T/repo/.scratch/reviews/02-b.md"
RECEIPTS=off check 1 "$R" origin b:no-audit-receipt
printf 'verdict pass %s s t\naudit pass %s s t\n' "$B" "$B" >> "$T/repo/.scratch/reviews/receipts/02-b.md"
RECEIPTS=off check 0 "$R" origin b:audit-receipted
g -C "$R" push -q origin :audit-receipted
printf 'Stakes: normal (x)\nHead: %s\nVerdict: findings\n' "$B" > "$T/repo/.scratch/reviews/02-b.md"

# A tag on a commit already on the remote's default branch (refs/remotes/origin/HEAD) needs no
# record: a release tag on the merge GitHub made. Not a branch to that commit, not a tag on a
# commit on another remote branch, not another remote, a URL, or a remote with a pushurl.
g -C "$R" checkout -q -b c main && g -C "$R" commit --allow-empty -m c && g -C "$R" checkout -q main
REVIEW_GATE=off check 0 "$R" origin c:main
g -C "$R" checkout -q -b d main && g -C "$R" commit --allow-empty -m d && g -C "$R" checkout -q main
REVIEW_GATE=off check 0 "$R" origin d
g -C "$R" remote set-head origin main
g -C "$R" tag v2 c && g -C "$R" tag v3 d
check 0 "$R" origin v2
check 0 "$W" origin refs/tags/v2:refs/tags/v2-wt
check 1 "$R" origin c:refs/heads/c2
check 1 "$R" origin v3
g init -q --bare -b main "$T/other.git" && g -C "$R" remote add other "$T/other.git"
check 1 "$R" other v2
check 1 "$R" "$T/remote.git" refs/tags/v2:refs/tags/v2-by-url
git -C "$R" config remote.origin.pushurl "$T/other.git"
check 1 "$R" origin refs/tags/v2:refs/tags/v2-pushurl
git -C "$R" config --unset remote.origin.pushurl

# The repo's own hooks still run: pre-push after the gate, the others through passthrough.
printf '#!/bin/sh\nexit 1\n' > "$T/repo/.git/hooks/pre-push" && chmod +x "$T/repo/.git/hooks/pre-push"
check 1 "$R" origin main:local-hook
rm "$T/repo/.git/hooks/pre-push"
printf '#!/bin/sh\ntouch "%s/pre-commit-ran"\n' "$T" > "$T/repo/.git/hooks/pre-commit" && chmod +x "$T/repo/.git/hooks/pre-commit"
g -C "$R" commit -q --allow-empty -m c
if [ -e "$T/pre-commit-ran" ]; then echo "ok   the repo's pre-commit ran"; else echo "FAIL the repo's pre-commit did not run"; fail=1; fi

# A repo that keeps its hooks under its own core.hooksPath (husky) still gets them.
mkdir "$T/repo/.husky"
printf '#!/bin/sh\nexit 1\n' > "$T/repo/.husky/pre-commit" && chmod +x "$T/repo/.husky/pre-commit"
cp "$T/repo/.husky/pre-commit" "$T/repo/.husky/pre-push"
git -C "$R" config core.hooksPath .husky
if git -C "$R" commit -q --allow-empty -m h 2>/dev/null; then echo "FAIL .husky/pre-commit did not run"; fail=1; else echo "ok   .husky/pre-commit ran"; fi
check 1 "$R" origin "$M:refs/heads/husky"   # reviewed: refused by .husky/pre-push alone
# One that points core.hooksPath at the gate's own directory does not recurse.
git -C "$R" config core.hooksPath "$HOOKS"
if timeout 20 git -C "$R" commit -q --allow-empty -m loop; then echo "ok   no recursion"; else echo "FAIL commit with core.hooksPath = the gate's directory"; fail=1; fi
check 0 "$R" origin "$M:refs/heads/loop"
git -C "$R" config --unset core.hooksPath

# no-verify-push.sh, the PreToolUse guard: payloads as Claude Code sends them.
guard() { # expected exit, command
    local rc
    jq -nc --arg c "$2" '{tool_name:"Bash", tool_input:{command:$c}}' | bash "$HOOKS/../no-verify-push.sh" 2>/dev/null
    rc=$?
    if [ "$rc" = "$1" ]; then echo "ok   $rc  guard: $2"; else echo "FAIL $rc (want $1)  guard: $2"; fail=1; fi
}
P=pu; P=${P}sh   # keeps the word out of this script's own command line
guard 2 "git $P --no-verify origin b"
guard 2 "cd x && git $P origin b --no-verify 2>&1"
guard 2 "git commit --no-verify -m x && git $P"
guard 0 "git $P origin b"
guard 0 "git commit --no-verify -m x"
guard 0 "REVIEW_GATE=off git $P --no-verify origin b"
# On a host without jq it cannot tell the command from the payload's other fields, so it
# refuses any payload that mentions both words, and honours REVIEW_GATE=off in none of them.
mkdir -p "$T/nojq" && ln -sf "$(command -v cat)" "$T/nojq/cat"
nojq() { # expected exit, command, description
    local rc
    jq -nc --arg c "$2" --arg d "$3" '{tool_name:"Bash", tool_input:{command:$c, description:$d}}' \
        | PATH="$T/nojq" "$BASH" "$HOOKS/../no-verify-push.sh" 2>/dev/null
    rc=$?
    if [ "$rc" = "$1" ]; then echo "ok   $rc  guard without jq: $2 / $3"; else echo "FAIL $rc (want $1)  guard without jq: $2 / $3"; fail=1; fi
}
nojq 2 "git $P --no-verify origin b" "x"
nojq 2 "git $P --no-verify origin b" "with REVIEW_GATE=off"
nojq 2 "REVIEW_GATE=off git $P --no-verify origin b" "x"
nojq 2 "git commit --no-verify -m x" "then $P"
nojq 0 "git $P origin b" "x"
nojq 0 "git commit --no-verify -m x" "x"
exit $fail
