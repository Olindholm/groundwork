#!/usr/bin/env bash
# Tests what release.py decides, in a temporary repository. Needs uv, pipx or GIT_CLIFF.
set -euo pipefail

template=$(cd "$(dirname "$0")/../../../template" && pwd)
repo=$(mktemp -d)
trap 'rm -rf "$repo"' EXIT
cd "$repo"
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null
export GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=test@localhost
export GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=test@localhost
git init --quiet --initial-branch=master
cp "$template/cliff.toml" .
git add cliff.toml

failed=0
release() { python3 "$template/scripts/release.py" "$@"; }
commit() { git commit --quiet --allow-empty "${@/#/--message=}"; }
fail() {
  echo "FAIL $1"
  failed=1
}
expect() { # NAME EXPECTED COMMAND...
  local name=$1 expected=$2 actual
  shift 2
  actual=$("$@") || true
  if [ "$actual" = "$expected" ]; then echo "ok   $name"; else fail "$name: expected '$expected', got '$actual'"; fi
}
expect_notes() { # NAME PATTERN BRANCH COMMIT...
  local name=$1 pattern=$2 notes
  shift 2
  notes=$(release notes "$@")
  if grep -q -- "$pattern" <<<"$notes"; then echo "ok   $name"; else fail "$name: no '$pattern' in: $notes"; fi
}
expect_no_notes() {
  local name=$1 pattern=$2 notes
  shift 2
  notes=$(release notes "$@")
  if grep -q -- "$pattern" <<<"$notes"; then fail "$name: '$pattern' in: $notes"; else echo "ok   $name"; fi
}
merge_release() { # BRANCH TAG
  git switch --quiet "$1"
  git merge --quiet --no-ff master --message "Merge pull request from master"
  git tag "$2"
  git switch --quiet master
}

commit "feat: Start (#1)"
expect "first release of v0" v0.1.0 release version v0
expect "first release of v1, without v0" v1.0.0 release version v1

git branch v0
git tag v0.1.0
expect "nothing new" "" release version v0 master
commit "feat!: Rename the flag (#2)"
expect "breaking change on v0" v0.2.0 release version v0 master
expect "breaking change is allowed on v0" "" release check v0 master
merge_release v0 v0.2.0

git branch v1
expect "first release of v1, without changes" v1.0.0 release version v1 master
git tag v1.0.0

for title in "ci: Add job" "docs(repo): Explain" "chore: Tidy" "Not conventional" "test: Add test"; do
  commit "$title"
  expect "nothing to release for '$title'" "" release version v1 master
done
for title in "docs: Explain" "fix: Repair" "perf: Speed up" "revert: Undo"; do
  commit "$title"
  expect "patch for '$title'" v1.0.1 release version v1 master
  git reset --quiet --hard HEAD~
done

commit "fix: Handle empty lists (#3)"
original=$(git rev-parse HEAD)
commit "feat(cli): Add colors (#4)"
expect "minor" v1.1.0 release version v1 master
expect_notes "scope in notes" '^- \*\*cli:\*\* Add colors (#4)$' v1 master

git switch --quiet v1
commit "fix: Handle empty lists (#3)" "(cherry picked from commit $original)"
expect "backport" v1.0.1 release version v1
expect_notes "backport in notes" "Handle empty lists" v1
git tag v1.0.1
git switch --quiet master
expect "minor after backport" v1.1.0 release version v1 master
expect_no_notes "backport isn't listed twice" "Handle empty lists" v1 master
merge_release v1 v1.1.0
expect "nothing left after the release" "" release version v1 v1

commit "ci!: Drop Python 3.12 (#5)" "Some text." "BREAKING CHANGE: Upgrade Python first." \
  "🤖 Generated with [Claude Code](https://claude.com/claude-code)"
expect "breaking change on v1" v2.0.0 release version v1 master
if release check v1 master >/dev/null; then fail "check"; else echo "ok   breaking change is stopped on v1"; fi
expect "first release of v2" v2.0.0 release version v2 master
expect_notes "how to upgrade in notes" "^  Upgrade Python first.$" v2 master
expect_no_notes "no Claude Code line in notes" "Generated with" v2 master
expect_no_notes "earlier releases aren't repeated" "Add colors" v2 master

git branch v2
git tag v2.0.0
commit "fix: Close files (#6)"
original=$(git rev-parse HEAD)
git switch --quiet v1
commit "fix: Close files (#6)" "(cherry picked from commit $original)"
expect "backport to an older version" v1.1.1 release version v1
git tag v1.1.1
expect "still released in the newest version" v2.0.1 release version v2 master
expect_notes "still listed in the newest version" "Close files" v2 master

# A fix on the newest Major Branch, which is released before it is copied to master.
git switch --quiet v2
commit "fix: Lock files (#7)"
original=$(git rev-parse HEAD)
expect "fix on a Major Branch" v2.0.1 release version v2
git tag v2.0.1
git switch --quiet master
git reset --quiet --hard HEAD~ # Without the unreleased fix.
commit "fix: Lock files (#8)" "Copy of #7 to \`master\`." "(cherry picked from commit $original)"
expect "copy of a released fix" "" release version v2 master
commit "feat: Add sounds (#9)"
expect_no_notes "copy of a released fix isn't listed" "Lock files" v2 master

# Copied to both from v1, so neither is the original of the other.
git switch --quiet v1
commit "fix: Lock files (#7)" "(cherry picked from commit $original)"
expect "copy of a released fix, for another version" v1.1.2 release version v1
commit "fix: Trim names (#10)"
original=$(git rev-parse HEAD)
git switch --quiet v2
commit "fix: Trim names (#11)" "(cherry picked from commit $original)"
expect_notes "fix from an older version" "Trim names" v2
git tag v2.0.2
git switch --quiet master
commit "fix: Trim names (#12)" "(cherry picked from commit $original)"
expect_no_notes "copied to both isn't listed twice" "Trim names" v2 master
merge_release v2 v2.1.0
expect "nothing left after copies" "" release version v2 master

for command in version notes check; do
  if GIT_CLIFF=false release "$command" v2 master >/dev/null; then
    fail "$command hides errors"
  else
    echo "ok   $command fails if git-cliff does"
  fi
done

# Only with the tools that are linked here, of which these print how they were called.
mkdir "$repo/bin"
ln -s "$(type -P git)" "$(type -P python3)" "$repo/bin"
fake() { # TOOL
  # shellcheck disable=SC2016 # Expanded by the tool.
  printf '#!/bin/sh\necho "%s $1 $2"\n' "$1" >"$repo/bin/$1"
  chmod +x "$repo/bin/$1"
}
# shellcheck disable=SC2329 # Called through expect.
release_with_fakes() { (
  unset GIT_CLIFF
  PATH=$repo/bin
  release notes v2 master
); }
fake pipx
expect "git-cliff through pipx without uv" "pipx run git-cliff==2.14.2" release_with_fakes
fake uvx
expect "git-cliff through uv" "uvx git-cliff@2.14.2 --config" release_with_fakes

exit "$failed"
