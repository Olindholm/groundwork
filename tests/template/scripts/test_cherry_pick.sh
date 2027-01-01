#!/usr/bin/env bash
# Tests what cherry-pick.sh pushes, in temporary repositories and with a fake gh.
set -euo pipefail

script=$(cd "$(dirname "$0")/../../../template/.github/scripts" && pwd)/cherry-pick.sh
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null
export GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=test@localhost
export GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=test@localhost
export GH_LOG=$dir/gh.log MERGE_COMMIT="" PR_MESSAGE=""

mkdir "$dir/bin"
cat >"$dir/bin/gh" <<'GH'
#!/usr/bin/env bash
case $* in
  "pr list"*) ;;
  *"--json mergeCommit"*) echo "$MERGE_COMMIT" ;;
  *"--json title"*) echo "$PR_MESSAGE" ;;
  *)
    printf '%s\n' "$*" >>"$GH_LOG"
    echo https://example.com/9
    ;;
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
reject_pushes() {
  printf '#!/bin/sh\nexit 1\n' >"$dir/origin/hooks/pre-receive"
  chmod +x "$dir/origin/hooks/pre-receive"
}
# Runs what it says to do with only Git, as it is written.
run_manual() {
  rm "$dir/origin/hooks/pre-receive"
  sed -n '/^git fetch/,/^git push/p' "$dir/output" >"$dir/manual.sh"
  GIT_EDITOR="sed -i '1s/.*/fix: Edited/'" bash -e "$dir/manual.sh" >/dev/null 2>&1
  git switch --quiet master
}
cherry_pick() { # PULL_REQUEST|COMMIT BRANCH...
  : >"$GH_LOG"
  [ -n "${REJECT:-}" ] || git push --quiet origin master v1 v2
  status=0
  "$script" "$@" >"$dir/output" 2>"$dir/errors" || status=$?
  git fetch --quiet origin
}
head_of() { echo "cherry-pick/${1:0:10}-$2"; } # COMMIT BRANCH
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
MERGE_COMMIT=$clean cherry_pick 1 v1
check "pull request: succeeds" test "$status" = 0
check "pull request: opens one" \
  logged "pr create --head $(head_of "$clean" v1) --base v1 --title fix: Clean --body Cherry-pick of #1 "
check "pull request: says so, and nothing else" \
  test "$(cat "$dir/output")" = "Opened a pull request to \`v1\`: https://example.com/9"
check "records the original" \
  message_has "origin/$(head_of "$clean" v1)" "(cherry picked from commit $clean)"
check "keeps headings" message_has "origin/$(head_of "$clean" v1)" "## Summary"
check "keeps local changes" test "$before" = "$(git status --short --branch && git branch && git diff)"
check "removes the worktree" test "$(git worktree list | wc -l)" = 1
git checkout --quiet file 2>/dev/null || true
rm .git/hooks/*

cherry_pick "${clean:0:7}" v1
check "commit of a pull request: isn't done twice" test ! -s "$GH_LOG"
check "commit of a pull request: says so" printed "Already cherry-picked"

cherry_pick "${clean:0:7}" v2
check "commit: opens a pull request" logged "--title fix: Clean --body Cherry-pick of $clean "

MERGE_COMMIT="" cherry_pick 5 v1
check "not merged: fails" test "$status" = 1
check "not merged: says so" printed "Merge it first"
cherry_pick abcdef1 v1
check "unknown commit: fails" test "$status" = 1
cherry_pick 1
check "no branch: shows usage" test "$status" = 2

echo two >file
git commit --quiet --all --message "feat: Change (#2)"
echo three >file
git commit --quiet --all --message "fix: Conflict (#3)" --message "## Summary"
conflict=$(git rev-parse HEAD)
MERGE_COMMIT=$conflict cherry_pick '#3' v1 v9 v2
head=$(head_of "$conflict" v1)
check "conflicts: opens a draft" logged "--draft"
check "conflicts: says so, and nothing else" test "$(head -n 1 "$dir/output")" = \
  "Opened a draft to \`v1\`, with conflicts to resolve: https://example.com/9"
check "conflicts: lists files" logged "- \`file\`"
check "conflicts: commits them" git grep --quiet '<<<<<<<' "origin/$head" -- file
check "conflicts: records the original" \
  message_has "origin/$head" "(cherry picked from commit $conflict)"
check "conflicts: keeps headings" message_has "origin/$head" "## Summary"
check "no such branch: says so" printed "Can't cherry-pick to \`v9\`"
check "no such branch: fails" test "$status" = 1
check "no such branch: continues with the next" logged "--base v2"

git push --quiet origin --delete "$(head_of "$clean" v1)"
git fetch --quiet --prune origin
reject_pushes
REJECT=true MERGE_COMMIT=$clean cherry_pick 1 v1
check "push fails: fails" test "$status" = 1
check "push fails: opens nothing" test ! -s "$GH_LOG"
check "push fails: shows the command" \
  grep --quiet --line-regexp --fixed-strings ".github/scripts/cherry-pick.sh 1 v1" "$dir/output"
run_manual
check "push fails: the Git commands work" \
  message_has "origin/$(head_of "$clean" v1)" "(cherry picked from commit $clean)"

git switch --quiet v1
# With -x, or it is the same commit as the original if made in the same second.
git cherry-pick -x "$clean" >/dev/null
echo only on v1 >other
git add other
git commit --quiet --message "fix: Only on v1"
git switch --quiet master
git push --quiet origin --delete "$(head_of "$clean" v1)"
cherry_pick "$clean" v1
check "nothing to change: says so" printed "changes nothing"
check "nothing to change: opens nothing" test ! -s "$GH_LOG"
cherry_pick "$(git rev-parse v1~2)" v1
check "already there: says so" printed "already there"

git switch --quiet --create topic
git commit --quiet --allow-empty --message "fix: Topic"
git switch --quiet master
git push --quiet origin topic
cherry_pick topic v1
check "on another branch: fails" test "$status" = 1
check "on another branch: says so" printed "isn't on \`master\`"
git merge --quiet --no-ff --no-edit topic
cherry_pick HEAD v1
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

git push --quiet origin v2
reject_pushes
REJECT=true MERGE_COMMIT=$merge cherry_pick 7 v1
run_manual
head=$(head_of "$merge" v1)
check "merged pull request: the Git commands work" message_has "origin/$head" "fix: Edited"
check "merged pull request: they record the original" \
  message_has "origin/$head" "(cherry picked from commit $merge)"
git push --quiet origin --delete "$head"
git fetch --quiet --prune origin

MERGE_COMMIT=$merge cherry_pick 7 v1 master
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
check "to master: opens a pull request" logged "--base master --title fix: Direct --body Cherry-pick of #7 "
check "to master: isn't a draft" not logged "--draft"

cherry_pick "$first" v1
check "commit on a Major Branch: succeeds" logged "--base v1 --title fix: First part "

git switch --quiet v2
git merge --quiet --no-ff master --message "Release"
git switch --quiet master
MERGE_COMMIT=$(git rev-parse v2) cherry_pick 8 v1
check "release: fails" test "$status" = 1
check "release: says so" printed "it merges \`master\`"

exit "$failed"
