#!/usr/bin/env bash
# Tests what backport.sh pushes, in temporary repositories and with a fake gh.
set -euo pipefail

script=$(cd "$(dirname "$0")/../../../template/.github/scripts" && pwd)/backport.sh
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null
export GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=test@localhost
export GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=test@localhost
export GH_LOG=$dir/gh.log MERGE_COMMIT="" PR_MESSAGE="" GITHUB_ACTIONS="" READ_ONLY=""
export GITHUB_STEP_SUMMARY=$dir/summary

mkdir "$dir/bin"
cat >"$dir/bin/gh" <<'GH'
#!/usr/bin/env bash
case $* in
  "pr list"*) ;;
  *"--json mergeCommit"*) echo "$MERGE_COMMIT" ;;
  *"--json title"*) echo "$PR_MESSAGE" ;;
  *) printf '%s\n' "$*" >>"$GH_LOG" ;;
esac
GH
chmod +x "$dir/bin/gh"
PATH=$dir/bin:$PATH

git init --quiet --bare "$dir/origin"
git init --quiet --initial-branch=master "$dir/repo"
cd "$dir/repo"
git remote add origin "$dir/origin"

failed=0
check() { # NAME COMMAND...
  local name=$1
  shift
  if "$@"; then echo "ok   $name"; else echo "FAIL $name"; failed=1; fi
}
backport() { # PULL_REQUEST|COMMIT BRANCH...
  : >"$GH_LOG"
  git push --quiet origin master v1 v2
  status=0
  "$script" "$@" >"$dir/output" 2>&1 || status=$?
  git fetch --quiet origin
}
head_of() { echo "backport/${1:0:10}-$2"; } # COMMIT BRANCH
# shellcheck disable=SC2329 # Called through check.
message_has() { grep --quiet --fixed-strings -- "$2" <<<"$(git log -1 --format=%B "$1")"; }
# shellcheck disable=SC2329
logged() { grep --quiet --fixed-strings -- "$1" "$GH_LOG"; }
# shellcheck disable=SC2329
not() { ! "$@"; }
# shellcheck disable=SC2329
printed() { grep --quiet --fixed-strings -- "$1" "$dir/output"; }

echo one >file
git add file
git commit --quiet --message "feat: Start"
git branch v1
git branch v2

echo fixed >fix
git add fix
git commit --quiet --message "fix: Clean (#1)" --message "## Summary"
clean=$(git rev-parse HEAD)

# As if run by hand, with a hook and changes that aren't committed.
printf '#!/bin/sh\nexit 1\n' >.git/hooks/pre-commit
cp .git/hooks/pre-commit .git/hooks/commit-msg
cp .git/hooks/pre-commit .git/hooks/post-checkout
chmod +x .git/hooks/*
echo unsaved >file
before=$(git status --short --branch && git branch && git diff)
MERGE_COMMIT=$clean backport 1 v1
check "pull request: succeeds" test "$status" = 0
check "pull request: opens one" \
  logged "pr create --head $(head_of "$clean" v1) --base v1 --title fix: Clean --body Backport of #1 "
check "records the original" \
  message_has "origin/$(head_of "$clean" v1)" "(cherry picked from commit $clean)"
check "keeps headings" message_has "origin/$(head_of "$clean" v1)" "## Summary"
check "keeps local changes" test "$before" = "$(git status --short --branch && git branch && git diff)"
check "removes the worktree" test "$(git worktree list | wc -l)" = 1
git checkout --quiet file 2>/dev/null || true
rm .git/hooks/*

backport "${clean:0:7}" v1
check "commit of a pull request: isn't done twice" test ! -s "$GH_LOG"
check "commit of a pull request: says so" printed "Already backported"

backport "${clean:0:7}" v2
check "commit: opens a pull request" logged "--title fix: Clean --body Backport of $clean "

MERGE_COMMIT="" backport 5 v1
check "not merged: fails" test "$status" = 1
check "not merged: says so" printed "isn't merged"
backport abcdef1 v1
check "unknown commit: fails" test "$status" = 1
backport 1
check "no branch: shows usage" test "$status" = 2

echo two >file
git commit --quiet --all --message "feat: Change (#2)"
echo three >file
git commit --quiet --all --message "fix: Conflict (#3)" --message "## Summary"
conflict=$(git rev-parse HEAD)
GITHUB_ACTIONS=true MERGE_COMMIT=$conflict backport '#3' v1 v9 v2
head=$(head_of "$conflict" v1)
check "conflicts: opens a draft" logged "--draft"
check "conflicts: lists files" logged "- \`file\`"
check "conflicts: commits them" git grep --quiet '<<<<<<<' "origin/$head" -- file
check "conflicts: records the original" \
  message_has "origin/$head" "(cherry picked from commit $conflict)"
check "conflicts: keeps headings" message_has "origin/$head" "## Summary"
check "no such branch: comments in a workflow" logged "pr comment 3 --body Can't backport to \`v9\`"
check "no such branch: fails" test "$status" = 1
check "no such branch: continues with the next" logged "--base v2"

# What it says to do with only Git, run as it is written.
GITHUB_ACTIONS=true READ_ONLY=true MERGE_COMMIT=$clean backport 1 v1
check "read-only, already done: succeeds" test "$status" = 0
git push --quiet origin --delete "$(head_of "$clean" v1)"
git fetch --quiet --prune origin
GITHUB_ACTIONS=true READ_ONLY=true MERGE_COMMIT=$clean backport 1 v1
check "read-only: fails" test "$status" = 1
check "read-only: pushes and opens nothing" \
  test ! -s "$GH_LOG" -a -z "$(git ls-remote origin "$(head_of "$clean" v1)")"
check "read-only: shows the command" \
  grep --quiet --line-regexp --fixed-strings ".github/scripts/backport.sh 1 v1" "$dir/summary"
sed -n '/^git fetch/,/^git push/p' "$dir/summary" >"$dir/manual.sh"
bash -e "$dir/manual.sh" >/dev/null 2>&1
git switch --quiet master
check "read-only: the Git commands work" \
  message_has "origin/$(head_of "$clean" v1)" "(cherry picked from commit $clean)"

printf '#!/bin/sh\nexit 1\n' >"$dir/origin/hooks/pre-receive"
chmod +x "$dir/origin/hooks/pre-receive"
: >"$GH_LOG"
status=0
"$script" "$conflict~1" v2 >"$dir/output" 2>&1 || status=$?
rm "$dir/origin/hooks/pre-receive"
check "push fails: fails" test "$status" = 1
check "push fails: says how to do it" printed "git cherry-pick -x $(git rev-parse "$conflict~1")"
check "push fails: opens nothing" test ! -s "$GH_LOG"

git switch --quiet v1
# With -x, or it is the same commit as the original if made in the same second.
git cherry-pick -x "$clean" >/dev/null
echo only on v1 >other
git add other
git commit --quiet --message "fix: Only on v1"
git switch --quiet master
git push --quiet origin --delete "$(head_of "$clean" v1)"
backport "$clean" v1
check "nothing to change: says so" printed "changes nothing"
check "nothing to change: opens nothing" test ! -s "$GH_LOG"
backport "$(git rev-parse v1~2)" v1
check "already there: says so" printed "already there"

git switch --quiet --create topic
git commit --quiet --allow-empty --message "fix: Topic"
git switch --quiet master
git push --quiet origin topic
backport topic v1
check "on another branch: fails" test "$status" = 1
check "on another branch: says so" printed "isn't on \`master\`"
git merge --quiet --no-ff --no-edit topic
backport HEAD v1
check "merge commit: fails" test "$status" = 1
check "merge commit: says so" printed "merge commit"

# Merged directly into v2, with two commits and one that was copied before.
earlier=$(git rev-parse v1)
git switch --quiet --create direct v2
echo a >direct
git add direct
GIT_AUTHOR_NAME=Ada git commit --quiet --message "fix: First part" \
  --message "(cherry picked from commit $earlier)"
first=$(git rev-parse HEAD)
echo b >>direct
GIT_AUTHOR_NAME=Ada git commit --quiet --all --message "fix: Second part"
git switch --quiet v2
git merge --quiet --no-ff direct --message "Merge pull request #7 from direct"
merge=$(git rev-parse HEAD)
git switch --quiet master
export PR_MESSAGE=$'fix: Direct (#7)\n\n## Details'

GITHUB_ACTIONS=true READ_ONLY=true MERGE_COMMIT=$merge backport 7 v1
sed -n '/^git fetch/,/^git push/p' "$dir/summary" | tail -n 4 >"$dir/manual.sh"
GIT_EDITOR="sed -i '1s/.*/fix: Direct/'" bash -e "$dir/manual.sh" >/dev/null 2>&1
git switch --quiet master
head=$(head_of "$merge" v1)
check "merged pull request: the Git commands work" message_has "origin/$head" "fix: Direct"
check "merged pull request: they record the original" \
  message_has "origin/$head" "(cherry picked from commit $merge)"
git push --quiet origin --delete "$head"
git fetch --quiet --prune origin

MERGE_COMMIT=$merge backport 7 v1 master
check "merged pull request: succeeds" test "$status" = 0
check "merged pull request: one commit" \
  test "$(git rev-list --count "origin/v1..origin/$head")" = 1
check "merged pull request: has all changes" \
  test "$(git show "origin/$head:direct")" = "$(git show v2:direct)"
check "merged pull request: uses its title" \
  test "$(git log -1 --format=%s "origin/$head")" = "fix: Direct (#7)"
check "merged pull request: uses its description" message_has "origin/$head" "## Details"
check "merged pull request: keeps the author" \
  test "$(git log -1 --format=%an "origin/$head")" = Ada
for commit in "$merge" "$first" "$earlier"; do
  check "merged pull request: records $commit" \
    message_has "origin/$head" "(cherry picked from commit $commit)"
  check "to master: has $commit in the description" logged "(cherry picked from commit $commit)"
done
check "to master: opens a pull request" logged "--base master --title fix: Direct --body Copy of #7 "
check "to master: isn't a draft" not logged "--draft"

backport "$first" v1
check "commit on a Major Branch: succeeds" logged "--base v1 --title fix: First part "

git switch --quiet v2
git merge --quiet --no-ff master --message "Release"
git switch --quiet master
MERGE_COMMIT=$(git rev-parse v2) backport 8 v1
check "release: fails" test "$status" = 1
check "release: says so" printed "it merges \`master\`"

exit "$failed"
