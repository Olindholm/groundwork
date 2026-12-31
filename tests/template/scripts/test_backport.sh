#!/usr/bin/env bash
# Tests what backport.sh pushes, in temporary repositories and with a fake gh. Needs jq.
set -euo pipefail

script=$(cd "$(dirname "$0")/../../../template/.github/scripts" && pwd)/backport.sh
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null
export GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=test@localhost
export GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=test@localhost
export RUNNER_TEMP=$dir GH_LOG=$dir/gh.log

mkdir "$dir/bin"
cat >"$dir/bin/gh" <<'GH'
#!/usr/bin/env bash
[ "$2" = list ] || printf '%s\n' "$*" >>"$GH_LOG"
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
backport() { # NUMBER COMMIT LABELS
  : >"$GH_LOG"
  git push --quiet origin master v1
  git fetch --quiet origin
  NUMBER=$1 COMMIT=$2 LABELS=$3 TITLE="fix: Something" "$script" >"$dir/output" 2>&1 || cat "$dir/output"
  git switch --quiet master
}
# shellcheck disable=SC2329 # Called through check.
message_has() { grep --quiet --fixed-strings -- "$2" <<<"$(git log -1 --format=%B "$1")"; }
# shellcheck disable=SC2329
logged() { grep --quiet --fixed-strings -- "$1" "$GH_LOG"; }

echo one >file
git add file
git commit --quiet --message "feat: Start"
git branch v1

echo fixed >fix
git add fix
git commit --quiet --message "fix: Clean (#1)" --message "## Summary"
clean=$(git rev-parse HEAD)
backport 1 "$clean" '["bug", "backport v1"]'
check "opens a pull request" logged "pr create --head backport/1-v1 --base v1"
check "records the original" message_has origin/backport/1-v1 "(cherry picked from commit $clean)"
check "keeps headings" message_has origin/backport/1-v1 "## Summary"
backport 1 "$clean" '["backport v1"]'
check "isn't done twice" test ! -s "$GH_LOG"

echo two >file
git commit --quiet --all --message "feat: Change (#2)"
echo three >file
git commit --quiet --all --message "fix: Conflict (#3)" --message "## Summary"
conflict=$(git rev-parse HEAD)
backport 3 "$conflict" '["backport v1", "backport v9"]'
check "opens a draft on conflicts" logged "--draft"
check "lists files with conflicts" logged "- \`file\`"
check "commits the conflicts" git grep --quiet '<<<<<<<' origin/backport/3-v1 -- file
check "records the original on conflicts" \
  message_has origin/backport/3-v1 "(cherry picked from commit $conflict)"
check "keeps headings on conflicts" message_has origin/backport/3-v1 "## Summary"
check "comments if the branch doesn't exist" logged "no such branch"

git switch --quiet v1
git cherry-pick "$clean" >/dev/null
git switch --quiet master
backport 4 "$clean" '["backport v1"]'
check "comments if there is nothing to change" logged "changes nothing"

exit "$failed"
