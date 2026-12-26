# Running it in pi

Where the plugin behaves differently in [pi](https://pi.dev) than in Claude Code. Installing it is in the
[README](../README.md#installing-it-in-pi).

The root `package.json` loads the plugin's skills and `plugins/agent-estate/pi/`, an extension that runs the hooks
in `hooks/hooks.json` as Claude Code would (the header of `pi/index.ts` maps pi's events onto Claude Code's).

- The skills say what to do in pi where they use a tool only Claude Code has (`AskUserQuestion`, subagents,
  background tasks); `cross-review` and `lead` start their sessions with `pi -p`.
- `lead-status` covers a lead's runs under Claude Code only: pi's logs carry no times to estimate from.
- pi has no subagents, so no `chore` agent, and no permission rules, so neither the `gh pr merge` deny rule nor
  the reviewer's write scope has a counterpart there.
- The extension writes the context handover's token count itself; no status line is needed. `/new` is pi's
  `/clear`, and a handover does not carry the session's name across it, as it does in Claude Code.
- The extension replaces pi's `bash` tool with the same tool plus the variables the SessionStart hooks export
  (the review gate's `core.hooksPath`), so they reach the agent's commands and not your own `!` ones. Another
  extension that replaces `bash` too would cancel one of the two.
- Skills are not namespaced: `/skill:cross-review`. The mattpocock skills the README's
  [Companion plugins](../README.md#companion-plugins) table names install the same
  way from `git:github.com/mattpocock/skills`.
