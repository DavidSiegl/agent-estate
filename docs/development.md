# Changing agent-estate

Testing, releasing and evaluating changes to the template and the plugin, for contributors. Using them is in the
[README](../README.md).

## Changing the template

A change to a question goes in `copier.yml` and in the `init-repo` skill's table of answers. Before committing, try
a change on a scratch repo: `copier copy` with every combination it touches, then `copier update` on a repo created
from the previous commit.

`tests/run` runs every test suite in the repo, and `tests/lint-workflows` runs actionlint over the repo's workflows
and the ones the template renders for each combination of answers (it needs actionlint on PATH). The Tests workflow
runs both on every pull request into `main`, and `.github/workflows/automerge.yml`, the template's auto-merge
adapted to wait for both Tests and Plugin version, merges one once the check runs the ruleset requires passed on its
head and no other check run failed. It merges with the `AUTOMERGE_TOKEN` secret, as the template's does, and the
`ci-cd` ruleset here requires both checks:
`init/github-rules.py DavidSiegl/agent-estate --check plugin-version --check tests --app-id 15368`.

A merged change to `copier.yml`, `template/` or `init/` reaches repos only once it is in a release: a `vX.Y.Z` tag
on `main`, which `copier update` moves to. Tag when what has merged since the last tag is something you want every
repo to get on its next update. The number is the template's own and moves independently of the plugin's version in
`plugin.json`, which ships through the marketplace: raise X when an update needs the repo's owner to act (a question
renamed or removed, `init/github-rules.py` to run again), Y for a new question or file, Z for a fix.

```bash
git switch main && git pull && git tag -a vX.Y.Z -m vX.Y.Z && git push origin vX.Y.Z
```

## Changing a skill

Before merging a change to a skill, run `tests/evals`. It runs the cases in `plugins/agent-estate/evals/` with
`claude plugin eval`: trigger cases check that a prompt a user would type invokes the skill, behaviour cases that the
skill produces what it promises. Every skill the model may invoke has one trigger case, `trigger-<skill>`, and
`tests/run` fails when a new skill has none. It needs `claude`, logged in, and for the behaviour cases `bwrap` and
`socat`, which the eval's sandbox uses on Linux; `tests/evals --tag trigger` runs without those two. The runs spend your
own credential, so neither `tests/run` nor CI runs them; the script prints what each pass cost and where its report is,
under `plugins/agent-estate/evals/results/`, which is never committed. A behaviour case is a `case.yaml` whose scaffold
script sources `evals/fixtures/git-repo.sh`, which sets up the repo the skills expect: a bare origin, `origin/HEAD`, and
`.scratch/` ignored. In a run, Bash can read the repo but not write to it, so a case grades what the Write and Edit
tools leave, and a change the run would need git for is made by the scaffold. A change to the cases is a change to the
plugin, so it raises the plugin's version too.
