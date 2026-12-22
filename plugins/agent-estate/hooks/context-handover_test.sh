#!/usr/bin/env bash
# Tests for context-handover.sh's nudge, where it keeps its runtime files, and the
# session title carried across a /clear:
# run `bash context-handover_test.sh`; exits non-zero on a failure. Each case
# runs the hook with XDG_RUNTIME_DIR and TMPDIR pointing into a scratch directory,
# and a session id of its own.
set -u
HOOK=$(cd "$(dirname "$0")" && pwd)/context-handover.sh
# The cases plant 250000 tokens: past the soft threshold, short of the hard one.
export CLAUDE_HANDOVER_SOFT_TOKENS=200000 CLAUDE_HANDOVER_HARD_TOKENS=350000
T=$(mktemp -d) || exit 1
# Session ids start with mktemp's random suffix, so runs do not collide. It is
# no secret ($T is listed in /tmp): what keeps another user's file from being
# written through is the planting case's refusal of a name that already exists.
run=${T##*.}
trap 'chmod -R u+rwX "$T"; rm -rf "$T"; rm -f /tmp/claude-context-tokens-"$run"-* /tmp/claude-handover-nudged-"$run"-*' EXIT
fail=0
n=0

# nudge_in sid: runs nudge for session sid with the environment the caller
# set, and prints its output.
nudge_in() {
    printf '{"hook_event_name":"PostToolUse","session_id":"%s"}' "$1" \
        | CLAUDE_PID=1 bash "$HOOK" nudge
}

# want name condition...: reports the case and records a failure.
want() {
    local name=$1
    shift
    if "$@"; then echo "ok   $name"; else echo "FAIL $name"; fail=1; fi
}

# The runtime directory with XDG_RUNTIME_DIR set is that directory.
n=$((n + 1)); sid=$run-$n
mkdir -p "$T/xdg" && echo 250000 >"$T/xdg/claude-context-tokens-$sid"
out=$(XDG_RUNTIME_DIR=$T/xdg TMPDIR=$T/tmp nudge_in "$sid")
want "XDG_RUNTIME_DIR: soft reminder" grep -q 'soft handover threshold' <<<"$out"
want "XDG_RUNTIME_DIR: mark written there" test -s "$T/xdg/claude-handover-nudged-$sid"

# Without XDG_RUNTIME_DIR, a file planted in the shared temp directory is
# never read or written: another local user could plant it as a symlink to a
# file of ours, which the mark's write would then truncate.
n=$((n + 1)); sid=$run-$n
mkdir -p "$T/tmp"
echo 0 >"$T/victim"   # what an unreminded mark holds, so a followed link is written
for d in "$T/tmp" /tmp; do
    (set -o noclobber; echo 250000 >"$d/claude-context-tokens-$sid") \
        && ln -s "$T/victim" "$d/claude-handover-nudged-$sid" \
        || { echo "FAIL $d/claude-*-$sid already existed"; exit 1; }
done
out=$(unset XDG_RUNTIME_DIR; TMPDIR=$T/tmp nudge_in "$sid")
want "shared temp dir: planted token file ignored" test -z "$out"
want "shared temp dir: planted symlink not followed" grep -qx 0 "$T/victim"

# Without XDG_RUNTIME_DIR, the files live in a directory of the user's own under
# TMPDIR, created 0700.
n=$((n + 1)); sid=$run-$n
priv=$T/tmp/claude-runtime-$EUID
out=$(unset XDG_RUNTIME_DIR; TMPDIR=$T/tmp nudge_in "$sid")
want "private dir: created" test -d "$priv"
want "private dir: mode 0700" bash -c 'case $(ls -ld "$1") in drwx------*) ;; *) exit 1 ;; esac' _ "$priv"
echo 250000 >"$priv/claude-context-tokens-$sid"
out=$(unset XDG_RUNTIME_DIR; TMPDIR=$T/tmp nudge_in "$sid")
want "private dir: soft reminder" grep -q 'soft handover threshold' <<<"$out"
want "private dir: mark written there" test -s "$priv/claude-handover-nudged-$sid"

# A private directory others can write to is refused, and nudge stays silent.
n=$((n + 1)); sid=$run-$n
echo 250000 >"$priv/claude-context-tokens-$sid"
chmod 777 "$priv"
out=$(unset XDG_RUNTIME_DIR; TMPDIR=$T/tmp nudge_in "$sid")
want "open private dir: refused" test -z "$out"
want "open private dir: no mark" test ! -e "$priv/claude-handover-nudged-$sid"
chmod 700 "$priv"

# A symlink in the private directory's place is refused.
n=$((n + 1)); sid=$run-$n
mkdir -p "$T/tmp2" "$T/elsewhere" && chmod 700 "$T/elsewhere"
ln -s "$T/elsewhere" "$T/tmp2/claude-runtime-$EUID"
echo 250000 >"$T/elsewhere/claude-context-tokens-$sid"
out=$(unset XDG_RUNTIME_DIR; TMPDIR=$T/tmp2 nudge_in "$sid")
want "symlinked private dir: refused" test -z "$out"

# `runtime` prints the directory nudge uses, and fails where nudge stays silent.
want "runtime: XDG_RUNTIME_DIR" test "$(XDG_RUNTIME_DIR=$T/xdg bash "$HOOK" runtime)" = "$T/xdg"
want "runtime: private dir" test "$(unset XDG_RUNTIME_DIR; TMPDIR=$T/tmp/ bash "$HOOK" runtime)" = "$priv"
err=$(unset XDG_RUNTIME_DIR; TMPDIR=$T/tmp2 bash "$HOOK" runtime 2>&1 >/dev/null)
want "runtime: symlinked private dir refused, saying why" grep -q 'is a symlink' <<<"$err"

# The title of a cleared session comes back on the next prompt.
export XDG_RUNTIME_DIR=$T/xdg XDG_STATE_HOME=$T/state CLAUDE_CONFIG_DIR=$T/claude
mkdir -p "$T/state/claude-handover" "$T/claude/sessions"

# restore_in source sid [origin]: runs restore for a session of process 77, whose
# record holds the title $title from origin (default auto, a generated one), with
# a handover pending; prints its output.
restore_in() {
    echo "the handover" >"$T/state/claude-handover/77.md"
    jq -n --arg t "$title" --arg o "${3:-auto}" '{name: $t, nameSource: $o}' >"$T/claude/sessions/77.json"
    printf '{"hook_event_name":"SessionStart","source":"%s","session_id":"%s"}' "$1" "$2" \
        | CLAUDE_PID=77 bash "$HOOK" restore
}

# retitle_in sid [name]: runs retitle for session sid, which the user named name;
# prints the title it sets.
retitle_in() {
    jq -n --arg s "$1" --arg n "${2:-}" \
        '{hook_event_name: "UserPromptSubmit", session_id: $s} + if $n == "" then {} else {session_title: $n} end' \
        | CLAUDE_PID=77 bash "$HOOK" retitle | jq -r '.hookSpecificOutput.sessionTitle'
}

title='Fix "quotes" & ümlauts'
n=$((n + 1)); sid=$run-$n
out=$(restore_in clear "$sid")
want "title: restore still injects the handover" grep -q 'the handover' <<<"$out"
want "title: another session gets none" test -z "$(retitle_in "$sid-other")"
want "title: set on the next prompt" test "$(retitle_in "$sid")" = "$title"
want "title: set once" test -z "$(retitle_in "$sid")"

n=$((n + 1)); sid=$run-$n
restore_in clear "$sid" >/dev/null
want "title: one the user set stands" test -z "$(retitle_in "$sid" mine)"

n=$((n + 1)); sid=$run-$n
restore_in clear "$sid" derived >/dev/null
want "title: a placeholder name is not carried" test -z "$(retitle_in "$sid")"

n=$((n + 1)); sid=$run-$n
restore_in compact "$sid" >/dev/null
want "title: a compaction notes none" test -z "$(retitle_in "$sid")"

n=$((n + 1)); sid=$run-$n
echo "the handover" >"$T/state/claude-handover/78.md"
out=$(printf '{"source":"clear","session_id":"%s"}' "$sid" | CLAUDE_PID=78 bash "$HOOK" restore)
want "title: no process record, handover still injected" grep -q 'the handover' <<<"$out"
want "title: no process record, none set" test -z "$(retitle_in "$sid")"

[ "$fail" = 0 ] || exit 1
