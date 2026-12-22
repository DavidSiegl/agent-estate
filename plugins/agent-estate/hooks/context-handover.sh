#!/usr/bin/env bash
# Context handover: tell Claude when its context is getting long, carry the
# handover it writes across a /clear, and, inside herdr, run that /clear and
# restart the work without the user.
#
#   context-handover.sh nudge    PostToolUse / UserPromptSubmit hook. Past a
#                                threshold, injects a reminder to run the
#                                `handover` skill, which says what follows.
#   context-handover.sh restore  SessionStart(clear|compact) hook. Injects the
#                                pending handover, then moves it aside so it is
#                                loaded once. After a /clear it also notes the
#                                title the session had, for `retitle`.
#   context-handover.sh retitle  UserPromptSubmit hook. Gives the session the
#                                title `restore` noted for it, once, unless it
#                                already has one the user set.
#   context-handover.sh path     Prints where the handover for this Claude
#                                process belongs. For the skill, from Bash.
#   context-handover.sh runtime  Prints the directory the token file belongs in
#                                (runtime_dir below), creating it if need be;
#                                exits 1, saying why, when it is refused. For
#                                pi/index.ts.
#   context-handover.sh clear    For the skill, from Bash, once the handover is
#                                written. Inside herdr, starts a detached job
#                                that waits for the turn to end, sends /clear
#                                (/new in pi, whose bash sets PI_SESSION_ID),
#                                and once `restore` has injected the handover
#                                prompts the fresh context to continue; prints
#                                where it logs and exits 0. Exits 1, with the
#                                reason on stderr and nothing started, when
#                                there is no handover or no herdr pane to drive;
#                                the user must then /clear by hand. A failure
#                                after the job started shows a herdr
#                                notification and leaves the handover pending.
#
# Hooks get no context usage in their input; only the status line does. So
# statusline-command.sh writes the input tokens of the last API response (cache
# reads and writes included, output excluded) to
# <runtime>/claude-context-tokens-<session_id>, and `nudge` reads it. <runtime>
# is $XDG_RUNTIME_DIR, else a private ${TMPDIR:-/tmp}/claude-runtime-<uid>,
# never the shared temp directory itself (runtime_dir below has the rule).
# Without a status line render (claude -p) that file never appears and nothing
# fires.
#
# Thresholds are absolute tokens, not a share of the window: recall and
# reasoning degrade with the tokens in context whatever the window's size
# (https://trychroma.com/research/context-rot), and with a 1M window a
# percentage fires far too late.
#   CLAUDE_HANDOVER_SOFT_TOKENS (default 200000): one reminder to hand over at
#     the next stopping point.
#   CLAUDE_HANDOVER_HARD_TOKENS (default 350000): a reminder to hand over now,
#     and another every 50000 tokens above it.
#
# A handover is keyed by $CLAUDE_PID, not session_id: /clear starts a new session
# in the same process, so the pid is what both sides of the /clear share. In pi,
# the agent-estate extension (pi/index.ts) sets it, and writes the token file the
# status line writes in Claude Code.
#
# /clear keeps a title the user set but drops a generated one, and the next
# prompt, "Continue from the handover ...", would generate a useless one. The
# title goes back on that prompt because Claude Code ignores a SessionStart
# hook's sessionTitle after /clear (seen in 2.1.355). It is then a title the user
# set, as far as Claude Code knows, so later /clears keep it, also one to
# unrelated work with no handover pending: no hook can make it a generated title
# again, only the user can /rename it. pi has no generated titles, and its
# session names are not carried over (TODO.md).
#
# nudge, restore and retitle fail open: any unexpected state exits 0 with no output.
set -uo pipefail

soft=${CLAUDE_HANDOVER_SOFT_TOKENS:-200000}
hard=${CLAUDE_HANDOVER_HARD_TOKENS:-350000}
step=50000
store=${XDG_STATE_HOME:-$HOME/.local/state}/claude-handover

# runtime_dir prints the directory the token file and the nudge mark live in:
# $XDG_RUNTIME_DIR, else ${TMPDIR:-/tmp}/claude-runtime-<uid>, which it creates
# mode 0700. Fails, with the reason on stderr, when that directory is a symlink,
# not the user's own, or open to anyone else: in a shared temp directory another
# local user could create it first, then plant the files, or symlinks where they
# will be written. Its name is its own, not Claude Code's /tmp/claude-<uid>,
# whose mode is Claude Code's to change. The status line, and pi/index.ts in pi,
# write the token file by the same rule.
runtime_dir() {
    if [ -n "${XDG_RUNTIME_DIR:-}" ]; then
        printf '%s\n' "$XDG_RUNTIME_DIR"
        return 0
    fi
    local dir=${TMPDIR:-/tmp}
    dir=${dir%/}/claude-runtime-$EUID
    # Made here, or already there: either way the checks below decide.
    [ -e "$dir" ] || [ -L "$dir" ] || mkdir -m 700 "$dir" 2>/dev/null
    if [ -L "$dir" ] || [ ! -d "$dir" ]; then
        echo "context-handover: $dir is a symlink or not a directory" >&2
    elif [ ! -O "$dir" ]; then
        echo "context-handover: $dir belongs to another user" >&2
    elif [[ $(ls -ld "$dir") != drwx------* ]]; then
        echo "context-handover: $dir is not mode 0700" >&2
    else
        printf '%s\n' "$dir"
        return 0
    fi
    return 1
}

# handover_path prints the pending handover's path for this Claude process, or
# fails when the process cannot be identified.
handover_path() {
    [ -n "${CLAUDE_PID:-}" ] || return 1
    printf '%s/%s.md\n' "$store" "$CLAUDE_PID"
}

# emit prints hook output that adds $2 to Claude's context for event $1.
emit() {
    jq -n --arg event "$1" --arg ctx "$2" \
        '{hookSpecificOutput: {hookEventName: $event, additionalContext: $ctx}}'
}

nudge() {
    local payload event sid agent runtime tokens mark last band file
    payload=$(cat) || return 0
    IFS=$'\037' read -r event sid agent <<<"$(
        jq -r '[.hook_event_name // "", .session_id // "", .agent_id // ""]
               | join("\u001f")' <<<"$payload" 2>/dev/null
    )" || return 0
    # A subagent's context is its own; the status line reports the main one.
    [ -n "$sid" ] && [ -z "$agent" ] || return 0

    runtime=$(runtime_dir 2>/dev/null) || return 0
    tokens=$(cat "$runtime/claude-context-tokens-$sid" 2>/dev/null) || return 0
    [[ $tokens =~ ^[0-9]+$ ]] || return 0

    # Holds the highest band already reminded about in this session: $soft, or
    # $hard plus a multiple of $step. Cleared below $soft, so a compaction that
    # frees space re-arms it.
    mark="$runtime/claude-handover-nudged-$sid"
    if [ "$tokens" -lt "$soft" ]; then
        rm -f "$mark"
        return 0
    fi
    if [ "$tokens" -lt "$hard" ]; then
        band=$soft
    else
        band=$(( hard + (tokens - hard) / step * step ))
    fi
    last=$(cat "$mark" 2>/dev/null || echo 0)
    [ "$band" -gt "$last" ] || return 0
    printf '%s\n' "$band" >"$mark" || return 0

    file=$(handover_path) || return 0
    if [ "$band" -eq "$soft" ]; then
        emit "$event" "Context holds $((tokens / 1000))k tokens (soft handover threshold $((soft / 1000))k). At the next stopping point, load the \`handover\` skill; the handover belongs at $file."
    else
        emit "$event" "Context holds $((tokens / 1000))k tokens (hard handover threshold $((hard / 1000))k). Load the \`handover\` skill now; the handover belongs at $file."
    fi
}

# title_note sid prints the file holding the title session sid is to be given,
# or fails when there is no runtime directory.
title_note() {
    local runtime
    runtime=$(runtime_dir 2>/dev/null) || return 1
    printf '%s/claude-handover-title-%s\n' "$runtime" "$1"
}

# note_title payload: after a /clear, notes the title of the context just
# cleared for the session that payload, restore's hook input, starts.
note_title() {
    local source sid title note
    IFS=$'\037' read -r source sid <<<"$(
        jq -r '[.source // "", .session_id // ""] | join("\u001f")' <<<"$1" 2>/dev/null
    )"
    [ "$source" = clear ] && [ -n "$sid" ] || return 0
    # Claude Code's own record of the process, undocumented; it still holds the
    # old title here, since the new session has none until its first prompt. A
    # derived name is a placeholder made from the directory, not a title.
    title=$(jq -r 'select(.nameSource != "derived") | .name // empty' "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/sessions/$CLAUDE_PID.json" 2>/dev/null) || return 0
    [ -n "$title" ] || return 0
    note=$(title_note "$sid") || return 0
    printf '%s\n' "$title" >"$note"
}

retitle() {
    local payload sid named note title
    payload=$(cat) || return 0
    # session_title is there only when the title is not a generated one.
    IFS=$'\037' read -r sid named <<<"$(
        jq -r '[.session_id // "", .session_title // ""] | join("\u001f")' <<<"$payload" 2>/dev/null
    )"
    [ -n "$sid" ] || return 0
    note=$(title_note "$sid") || return 0
    title=$(cat "$note" 2>/dev/null) || return 0
    rm -f "$note"
    [ -n "$title" ] && [ -z "$named" ] || return 0
    jq -n --arg title "$title" \
        '{hookSpecificOutput: {hookEventName: "UserPromptSubmit", sessionTitle: $title}}'
}

restore() {
    local payload file used
    payload=$(cat)
    file=$(handover_path) || return 0
    [ -s "$file" ] || return 0
    note_title "$payload"
    # Keep the last one consumed, in case the next session needs it again.
    used="${file%.md}.used.md"
    mv -f "$file" "$used" || return 0
    emit SessionStart "$(printf 'Handover from the previous context of this session (%s). Continue from it; verify its claims against the repo before relying on them.\n\n%s' "$used" "$(cat "$used")")"
}

clear_schedule() {
    local file log
    file=$(handover_path) || { echo "context-handover: CLAUDE_PID unset; not inside Claude Code or pi with agent-estate" >&2; return 1; }
    [ -s "$file" ] || { echo "context-handover: no handover at $file; write it first" >&2; return 1; }
    if [ "${HERDR_ENV:-}" != 1 ] || [ -z "${HERDR_PANE_ID:-}" ] || ! command -v herdr >/dev/null; then
        echo "context-handover: not in a herdr pane; the user must /clear" >&2
        return 1
    fi
    log="${file%.md}.clear.log"
    local command=/clear
    [ -z "${PI_SESSION_ID:-}" ] || command=/new
    # setsid: the job must outlive the Bash tool call that starts it.
    setsid -f "$0" clear-job "$HERDR_PANE_ID" "$file" "$command" </dev/null >>"$log" 2>&1 || {
        echo "context-handover: could not start the clear job" >&2
        return 1
    }
    echo "auto-clear scheduled for herdr pane $HERDR_PANE_ID once this turn ends; log at $log"
}

# clear_job pane file command: the detached half of `clear`; command is the
# harness's /clear. Logs each step on stdout.
clear_job() {
    local pane=$1 file=$2 command=$3 state i
    say() { printf '%s %s\n' "$(date -Is)" "$*"; }
    fail() {
        say "FAILED: $*"
        herdr notification show "Claude handover: auto-clear failed" \
            --body "$*. The handover is pending at $file; /clear by hand." --sound request >/dev/null 2>&1
        exit 1
    }
    agent_state() { herdr agent get "$pane" 2>/dev/null | jq -r '.result.agent.agent_status // empty'; }

    say "waiting for the turn in $pane to end"
    herdr agent wait "$pane" --timeout 900000 >/dev/null 2>&1 || fail "the turn did not end within 15 minutes"
    state=$(agent_state)
    # blocked: a permission prompt or question; the user's to answer, not ours.
    case $state in
        idle|done) ;;
        *) fail "agent is '$state', not ready for input" ;;
    esac

    say "sending $command"
    herdr agent prompt "$pane" "$command" >/dev/null 2>&1 || fail "herdr could not send $command"
    # restore moves the handover aside once it has injected it.
    for i in $(seq 120); do
        [ -e "$file" ] || break
        sleep 0.5
    done
    [ ! -e "$file" ] || fail "$command sent but the handover was not loaded within 60s"

    # Other SessionStart hooks may still be running; ticket-sync takes up to 120s.
    herdr agent wait "$pane" --timeout 180000 >/dev/null 2>&1 || fail "the fresh context did not become ready"
    say "prompting the fresh context"
    herdr agent prompt "$pane" "Continue from the handover injected at session start." >/dev/null 2>&1 \
        || fail "herdr could not send the continue prompt"
    say "done"
}

case "${1:-}" in
    nudge)   nudge ;;
    restore) restore ;;
    retitle) retitle ;;
    path)
        handover_path || { echo "context-handover: CLAUDE_PID unset; not inside Claude Code or pi with agent-estate" >&2; exit 1; }
        mkdir -p "$store" || exit 1
        ;;
    runtime)   runtime_dir || exit 1 ;;
    clear)     clear_schedule || exit 1 ;;
    clear-job) clear_job "$2" "$3" "$4" ;;
    *) echo "usage: context-handover.sh nudge|restore|retitle|path|runtime|clear" >&2; exit 1 ;;
esac
exit 0
