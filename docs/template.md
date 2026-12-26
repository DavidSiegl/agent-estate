# How the template updates a repo

What `copier update` moves to, what it merges and what it leaves alone. The commands are in the
[README](../README.md#updating).

`copier update` moves to the newest `vX.Y.Z` tag, not to `main`, so template work merged since the last release reaches
no repo until it is tagged (see [Changing the template](development.md#changing-the-template)). `--vcs-ref=<sha or tag>`
picks another commit; for a sha past the newest tag, use it on a scratch copy and discard it, never commit the result:
Copier records that sha as a newer version than the tag, so the repo's next plain `copier update` refuses it as a
downgrade until a later tag exists.

The files Copier rendered (`docs/agents/*`, `scripts/gate`, `Jenkinsfile`) are three-way merged with local edits, except
the repo-owned ones, which Copier writes once and never again: the starter `scripts/gate` of `gate: own`, and the
`Jenkinsfile` of `jenkinsfile: own` ([Jenkins](ci.md#jenkins)). `apply.py` reruns and is idempotent. `CLAUDE.md` only
gains an `@docs/agents/README.md` import line, and `AGENTS.md`, for tools other than Claude Code, a line telling them to
read `CLAUDE.md` and what it imports, so neither's own text is ever rewritten. An `AGENTS.md` that is a symlink, or that
`CLAUDE.md` is a symlink to, is left alone.

A repo with the `python` gate whose `.copier-answers.yml` has a `_commit` of `v0.4.0`, an earlier version or a commit
after it (`v0.4.0-<n>-g<sha>`) needs its next update made by an older Copier, `uvx copier@9.18.0 update --trust`. Copier
runs the old version's `apply.py` too, in a scratch render, and since Copier 9.19.2 that one takes the render for the
repo and stops at "no pyproject.toml at the repo root". Later updates take any Copier.

A repo with auto-merge whose `ci-cd` ruleset was set before it required strict status checks needs
`init/github-rules.py` run again ([CI and auto-merge](ci.md)): auto-merge relies on GitHub refusing to merge a pull
request that is behind `main`, and without that two pull requests that pass at the same moment can both merge.
