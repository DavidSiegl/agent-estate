#!/bin/sh
# Exit 0 when a pull request's Jenkins build already judged the tree of HEAD, a commit on main, and everything
# since the last successful build of main, so that this build of main need not run the gate again; exit non-zero,
# saying why on standard error, when it must. The Jenkinsfile's "Judged at PR" stage runs it on builds of main.
# Ported from octoflow-gate's ci/judged-at-pr.sh.
#
# Judged means: some pull request into main has a head with HEAD's tree that contains HEAD^1 and carries a
# successful continuous-integration/jenkins/pr-head status that $PR_STATUS_CREATOR posted, with HEAD^1 the commit of
# main's last successful build, $GIT_PREVIOUS_SUCCESSFUL_COMMIT. The same tree means that build tested HEAD's own code
# with HEAD's own tests; a head containing HEAD^1 means it judged every line since. A pull request build judges by
# the rules its base holds (for gate: python, the base's gate.toml and pyproject.toml), which are HEAD^1's, the rules
# this build would judge by, when HEAD^1 came to main as a merge: a head containing that merge was built after main
# reached HEAD^1, and main stayed there until HEAD. A HEAD^1 pushed to main by a fast-forward may have been in the
# head before main had it, so the rules it brings need not have judged the head: a known gap, reachable only by a
# push to main that bypasses pull requests. $PR_STATUS_CREATOR is Jenkins's own GitHub App, so a status the agents post
# with their own token never counts; the check is as strong as that App's token is out of their reach, which the
# Jenkins job does not fully ensure (the agent-estate TODO.md, "An agent can reach the Jenkins checkout App's token").
# The heads tried are those of the pull requests GitHub associates with HEAD whose base is main, and a status counts
# only from that pull request's own build, the one built against main: Jenkins posts pr-head per commit, so a head
# that is also another pull request's, into another branch, can carry that build's status too. Which build posted a
# status is read from its target URL, which links the build in the multibranch job's PR-<number> branch job (the
# job's "main PR-*" filter, agent-estate's docs/ci.md, "Jenkins").
#
# Runs in the checkout, with gh logged in through GH_TOKEN; needs PR_STATUS_CREATOR, the App's "<slug>[bot]" login,
# and GIT_PREVIOUS_SUCCESSFUL_COMMIT, which Jenkins sets. Any failure, such as an unset variable or a GitHub error,
# exits non-zero, so the build then judges HEAD itself.
set -eu

context=continuous-integration/jenkins/pr-head
if [ -z "${PR_STATUS_CREATOR:-}" ]; then
    echo "judged-at-pr.sh: PR_STATUS_CREATOR is empty, so no pull request build is trusted" >&2
    exit 1
fi
parent=$(git rev-parse HEAD^1)
tree=$(git rev-parse 'HEAD^{tree}')

if [ "$parent" != "${GIT_PREVIOUS_SUCCESSFUL_COMMIT:-}" ]; then
    echo "judged-at-pr.sh: the last successful build of main was not of HEAD^1 ($parent)" >&2
    exit 1
fi

# "<number> <head sha>" per line. Each gh call's output is assigned before it is compared, so that a failing call
# stops the script under set -e, naming its own error, rather than read as a mismatch.
pulls=$(gh api "repos/{owner}/{repo}/commits/$(git rev-parse HEAD)/pulls" \
    --jq '.[] | select(.base.ref == "main") | "\(.number) \(.head.sha)"')
while read -r number head; do
    # No pull request leaves one empty line.
    [ -n "$head" ] || continue
    head_tree=$(gh api "repos/{owner}/{repo}/git/commits/$head" --jq .tree.sha)
    [ "$head_tree" = "$tree" ] || continue
    comparison=$(gh api "repos/{owner}/{repo}/compare/$parent...$head" --jq .status)
    case $comparison in
        identical | ahead) ;;
        *) continue ;;
    esac
    # Newest first; the newest of Jenkins's own from this pull request's build, since Jenkins posts pending before
    # the result. The / after the number keeps PR-1 from matching PR-12's build.
    state=$(PR_STATUS_CONTEXT=$context PR_BUILD_PATH="/PR-$number/" \
        gh api "repos/{owner}/{repo}/commits/$head/statuses?per_page=100" \
        --jq '[.[] | select(.context == env.PR_STATUS_CONTEXT and .creator.login == env.PR_STATUS_CREATOR
                            and ((.target_url // "") | contains(env.PR_BUILD_PATH)))][0].state')
    if [ "$state" = success ]; then
        echo "judged-at-pr.sh: $head, the head of pull request $number, has HEAD's tree and passed its build"
        exit 0
    fi
done <<EOF2
$pulls
EOF2
echo "judged-at-pr.sh: no pull request build by $PR_STATUS_CREATOR passed on HEAD's tree on top of $parent" >&2
exit 1
