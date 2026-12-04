#!/usr/bin/env bash
# Tests for context-handover.sh's nudge and where it keeps its runtime files:
# run `bash context-handover_test.sh`; exits non-zero on a failure. Each case
# runs nudge with XDG_RUNTIME_DIR and TMPDIR pointing into a scratch directory,
# and a session id of its own.
set -u
HOOK=$(cd "$(dirname "$0")" && pwd)/context-handover.sh
T=$(mktemp -d) || exit 1
trap 'chmod -R u+rwX "$T"; rm -rf "$T"; rm -f /tmp/claude-context-tokens-"$$"-* /tmp/claude-handover-nudged-"$$"-*' EXIT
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
n=$((n + 1)); sid=$$-$n
mkdir -p "$T/xdg" && echo 250000 >"$T/xdg/claude-context-tokens-$sid"
out=$(XDG_RUNTIME_DIR=$T/xdg TMPDIR=$T/tmp nudge_in "$sid")
want "XDG_RUNTIME_DIR: soft reminder" grep -q 'soft handover threshold' <<<"$out"
want "XDG_RUNTIME_DIR: mark written there" test -s "$T/xdg/claude-handover-nudged-$sid"

# Without XDG_RUNTIME_DIR, a file planted in the shared temp directory is
# never read or written: another local user could plant it as a symlink to a
# file of ours, which the mark's write would then truncate.
n=$((n + 1)); sid=$$-$n
mkdir -p "$T/tmp"
echo 0 >"$T/victim"   # what an unreminded mark holds, so a followed link is written
for d in "$T/tmp" /tmp; do
    echo 250000 >"$d/claude-context-tokens-$sid"
    ln -s "$T/victim" "$d/claude-handover-nudged-$sid"
done
out=$(unset XDG_RUNTIME_DIR; TMPDIR=$T/tmp nudge_in "$sid")
want "shared temp dir: planted token file ignored" test -z "$out"
want "shared temp dir: planted symlink not followed" grep -qx 0 "$T/victim"

# Without XDG_RUNTIME_DIR, the files live in a directory of the user's own under
# TMPDIR, created 0700.
n=$((n + 1)); sid=$$-$n
priv=$T/tmp/claude-$(id -u)
out=$(unset XDG_RUNTIME_DIR; TMPDIR=$T/tmp nudge_in "$sid")
want "private dir: created" test -d "$priv"
want "private dir: mode 0700" bash -c 'case $(ls -ld "$1") in drwx------*) ;; *) exit 1 ;; esac' _ "$priv"
echo 250000 >"$priv/claude-context-tokens-$sid"
out=$(unset XDG_RUNTIME_DIR; TMPDIR=$T/tmp nudge_in "$sid")
want "private dir: soft reminder" grep -q 'soft handover threshold' <<<"$out"
want "private dir: mark written there" test -s "$priv/claude-handover-nudged-$sid"

# A private directory others can write to is refused, and nudge stays silent.
n=$((n + 1)); sid=$$-$n
echo 250000 >"$priv/claude-context-tokens-$sid"
chmod 777 "$priv"
out=$(unset XDG_RUNTIME_DIR; TMPDIR=$T/tmp nudge_in "$sid")
want "open private dir: refused" test -z "$out"
want "open private dir: no mark" test ! -e "$priv/claude-handover-nudged-$sid"
chmod 700 "$priv"

# A symlink in the private directory's place is refused.
n=$((n + 1)); sid=$$-$n
mkdir -p "$T/tmp2" "$T/elsewhere" && chmod 700 "$T/elsewhere"
ln -s "$T/elsewhere" "$T/tmp2/claude-$(id -u)"
echo 250000 >"$T/elsewhere/claude-context-tokens-$sid"
out=$(unset XDG_RUNTIME_DIR; TMPDIR=$T/tmp2 nudge_in "$sid")
want "symlinked private dir: refused" test -z "$out"

# `runtime` prints the directory nudge uses, and fails where nudge stays silent.
want "runtime: XDG_RUNTIME_DIR" test "$(XDG_RUNTIME_DIR=$T/xdg bash "$HOOK" runtime)" = "$T/xdg"
want "runtime: private dir" test "$(unset XDG_RUNTIME_DIR; TMPDIR=$T/tmp/ bash "$HOOK" runtime)" = "$priv"
want "runtime: symlinked private dir refused" bash -c '! (unset XDG_RUNTIME_DIR; TMPDIR=$1 bash "$2" runtime)' _ "$T/tmp2" "$HOOK"

[ "$fail" = 0 ] || exit 1
