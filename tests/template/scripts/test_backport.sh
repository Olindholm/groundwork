#!/usr/bin/env bash
# Tests what backport.sh pushes, in temporary repositories and with a fake gh.
set -euo pipefail

script=$(cd "$(dirname "$0")/../../../template/.github/scripts" && pwd)/backport.sh
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null
export GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=test@localhost
export GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=test@localhost
export GH_LOG=$dir/gh.log MERGE_COMMIT="" GITHUB_ACTIONS="" READ_ONLY=""
export GITHUB_STEP_SUMMARY=$dir/summary

mkdir "$dir/bin"
cat >"$dir/bin/gh" <<'GH'
#!/usr/bin/env bash
case $2 in
  list) ;;
  view) echo "$MERGE_COMMIT" ;;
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
backport v1 v2
check "not on master: fails" test "$status" = 1
check "not on master: says so" printed "isn't on \`master\`"
backport "$(git rev-parse v1~2)" v1
check "already there: says so" printed "already there"

git switch --quiet --create topic
git commit --quiet --allow-empty --message "fix: Topic"
git switch --quiet master
git merge --quiet --no-ff --no-edit topic
backport HEAD v1
check "merge commit: fails" test "$status" = 1
check "merge commit: says so" printed "merge commit"

exit "$failed"
