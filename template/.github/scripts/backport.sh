#!/usr/bin/env bash
# Copies a change on master to Major Branches, and opens a pull request for each of them.
#
# Usage: backport.sh PULL_REQUEST|COMMIT BRANCH...
# Such as: backport.sh 123 v1, or: backport.sh 1a2b3c4 v1 v2
#
# Needs gh, signed in with write access. Your own files and branches are left as they are. Without
# write access, set READ_ONLY=true to only get instructions.
set -euo pipefail

if [ $# -lt 2 ]; then
  echo "Usage: $0 PULL_REQUEST|COMMIT BRANCH..." >&2
  exit 2
fi
source=$1
shift

# Nobody reads the log of a workflow, so it also uses the summary, and comments on the pull request.
report() {
  echo "$1" >&2
  if [ -n "${GITHUB_ACTIONS:-}" ]; then
    printf '%s\n\n' "$1" >>"$GITHUB_STEP_SUMMARY"
    if [ -n "$number" ] && [ "${READ_ONLY:-}" != true ]; then
      gh pr comment "$number" --body "$1"
    fi
  fi
}

report_manual() { # REASON BRANCH HEAD
  report "$1

To do it yourself, with the GitHub CLI:

\`\`\`sh
.github/scripts/backport.sh ${number:-$commit} $2
\`\`\`

Or with only Git:

\`\`\`sh
git fetch origin
git switch --no-track --create $3 origin/$2
git cherry-pick -x $commit
git push --set-upstream origin $3
\`\`\`

If there are conflicts, resolve them and run \`git cherry-pick --continue\` before pushing. Then open a
pull request from \`$3\` to \`$2\` on GitHub."
}

# Without hooks, which could stop conflicts from being committed, for example.
worktree_git() { git -c core.hooksPath=/dev/null -C "$worktree" "$@"; }

backport() { # BRANCH
  local branch=$1
  # The same for a pull request and its commit, so that neither is copied twice.
  local head=backport/${commit:0:10}-$branch
  local body="Backport of $source to \`$branch\`. Merge this to release it."
  local options=(--base "$branch") existing

  if [[ ! $branch =~ ^v[0-9]+$ ]] || ! git rev-parse --quiet --verify "origin/$branch" >/dev/null; then
    report "Can't backport to \`$branch\`, since there is no such Major Branch."
    return 1
  fi
  if git merge-base --is-ancestor "$commit" "origin/$branch"; then
    report "Not backported to \`$branch\`, since it is already there."
    return
  fi
  existing=$(gh pr list --state all --head "$head" --json url --jq '.[].url')
  if [ -n "$existing" ]; then
    echo "Already backported to $branch: $existing"
    return
  fi
  if git rev-parse --quiet --verify "origin/$head" >/dev/null; then
    echo "Already backported to $branch, on the branch $head."
    return
  fi

  if [ "${READ_ONLY:-}" = true ]; then
    echo "::error::Can't backport to $branch without write access, which GitHub doesn't give to" \
      "pull requests from forks. The summary of this run describes how to do it yourself."
    report_manual "Can't backport $source to \`$branch\` without write access." "$branch" "$head"
    return 1
  fi

  worktree_git switch --quiet --detach "origin/$branch"
  if ! worktree_git cherry-pick -x "$commit"; then
    local conflicts
    conflicts=$(worktree_git diff --name-only --diff-filter=U)
    if [ -z "$conflicts" ]; then
      worktree_git cherry-pick --abort
      report "Not backported to \`$branch\`, since it changes nothing there."
      return
    fi

    # Without cleaning up the message, which would remove Markdown headings.
    worktree_git add --all
    { git log -1 --format=%B "$commit" && printf '\n(cherry picked from commit %s)\n' "$commit"; } |
      worktree_git commit --quiet --cleanup=verbatim --file=-

    local file files=""
    while read -r file; do files+="- \`$file\`"$'\n'; done <<<"$conflicts"

    options+=(--draft)
    body+="

**These files have conflicts**, which are committed as they are. Some may have no conflict markers,
such as files that don't exist on \`$branch\`:

$files
Resolve them in a new commit, such as \`chore: Resolve conflicts\`:

\`\`\`sh
git fetch origin
git switch $head
\`\`\`"
  fi

  # GitHub doesn't let a workflow push changes to workflows, for example.
  if ! worktree_git push --quiet origin "HEAD:refs/heads/$head"; then
    report_manual "Couldn't push the backport of $source to \`$branch\`." "$branch" "$head"
    return 1
  fi
  gh pr create --head "$head" "${options[@]}" --title "$title" --body "$body"
}

git fetch --quiet origin

# Git shortens commits to at least 7 characters, so fewer digits are a pull request.
number=""
if [[ $source =~ ^#?([0-9]{1,6})$ ]]; then
  number=${BASH_REMATCH[1]}
  source="#$number"
  commit=$(gh pr view "$number" --json mergeCommit --jq '.mergeCommit.oid // empty')
  if [ -z "$commit" ]; then
    echo "Can't backport $source, since it isn't merged." >&2
    exit 1
  fi
else
  if ! commit=$(git rev-parse --quiet --verify "$source^{commit}"); then
    echo "There is no commit $source." >&2
    exit 1
  fi
  source=$commit
fi
if ! git merge-base --is-ancestor "$commit" origin/master; then
  report "Can't backport $source, since it isn't on \`master\`."
  exit 1
fi
if git rev-parse --quiet --verify "$commit^2" >/dev/null; then
  report "Can't backport $source, since it is a merge commit. Backport the commits in it instead."
  exit 1
fi
title=$(git log -1 --format=%s "$commit" | sed -E 's/ \(#[0-9]+\)$//')

worktree=$(mktemp -d)
trap 'git worktree remove --force "$worktree"' EXIT
git -c core.hooksPath=/dev/null worktree add --quiet --detach "$worktree" "$commit"

failed=0
for branch in "$@"; do
  # In a subshell with its own errexit, which "||" would turn off.
  set +e
  (
    set -e
    backport "$branch"
  )
  status=$?
  set -e
  [ "$status" = 0 ] || failed=1
done
exit "$failed"
