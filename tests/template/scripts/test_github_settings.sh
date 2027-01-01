#!/usr/bin/env bash
# Tests what github-settings.sh sends to GitHub, with a fake gh. Needs jq.
set -euo pipefail

script=$(cd "$(dirname "$0")/../../../template/.github/scripts" && pwd)/github-settings.sh
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
export GH_LOG=$dir/gh.log POLICY=true

# Has the ruleset for master, GitHub Pages and its environment already, but nothing else.
mkdir "$dir/bin"
cat >"$dir/bin/gh" <<'GH'
#!/usr/bin/env bash
case "$*" in
  "repo view"*) echo owner/example ;;
  *"rulesets?"*) echo '[{"id": 7, "name": "Groundwork: master"}, {"id": 8, "name": "Mine"}]' ;;
  "api --silent repos/owner/example/"*)
    [[ "$*" == *pages ]] && [[ "$*" != *branches* ]]
    ;;
  *github-pages*"--jq .branch_policies"*) echo github-pages ;;
  *"--jq .branch_policies"*) ;;
  *"--jq .deployment_branch_policy"*) echo "$POLICY" ;;
  *)
    echo "$*" >>"$GH_LOG"
    if [[ "$*" == *"--input -"* ]]; then jq --compact-output . >>"$GH_LOG"; fi
    ;;
esac
GH
chmod +x "$dir/bin/gh"
PATH=$dir/bin:$PATH

mkdir -p "$dir/repo/.github/scripts"
cp "$script" "$dir/repo/.github/scripts/"

failed=0
check() { # NAME COMMAND...
  local name=$1
  shift
  if "$@"; then echo "ok   $name"; else echo "FAIL $name"; failed=1; fi
}
apply() { # TYPE [DOCS]
  : >"$GH_LOG"
  printf 'docs: %s\ntype: %s\n' "${2:-false}" "$1" >"$dir/repo/.copier-answers.yml"
  "$dir/repo/.github/scripts/github-settings.sh" >/dev/null 2>&1
}
# shellcheck disable=SC2329 # Called through check.
sent() { grep --quiet --fixed-strings -- "$1" "$GH_LOG"; }
# shellcheck disable=SC2329
not() { ! "$@"; }

apply generic
check "generic: no merge commits" sent "repos/owner/example -F allow_squash_merge=true -F allow_merge_commit=false"
check "generic: replaces its own ruleset" sent "PUT repos/owner/example/rulesets/7"
check "generic: allows direct pushes" not sent '"pull_request"'
check "generic: no Major Branches" not sent "Major Branches"

apply python
check "python: allows merge commits" sent "allow_merge_commit=true"
check "python: squashes into master" sent '"allowed_merge_methods":["squash"]'
check "python: merges into Major Branches" sent '"allowed_merge_methods":["merge"]'
check "python: creates the missing ruleset" sent "POST repos/owner/example/rulesets"
check "python: workflows can open pull requests" sent "can_approve_pull_request_reviews=true"
check "python: creates the environment for PyPI" sent "PUT repos/owner/example/environments/pypi"
check "python: Major Branches can release to PyPI" \
  sent "environments/pypi/deployment-branch-policies -f name=v[0-9]* -f type=branch"
check "python: no site without documentation" not sent "pages"

apply python true
check "docs: protects github-pages" sent "refs/heads/github-pages"
check "docs: keeps GitHub Pages" sent "PUT repos/owner/example/pages -f build_type=workflow"
check "docs: keeps the environment" not sent "PUT repos/owner/example/environments/github-pages"
check "docs: Major Branches can deploy" \
  sent "environments/github-pages/deployment-branch-policies -f name=v[0-9]* -f type=branch"
check "docs: doesn't add a pattern twice" not sent "-f name=github-pages"

POLICY=null apply python true
check "leaves environments that allow all branches" not sent "deployment-branch-policies"
check "leaves other rulesets alone" not sent "rulesets/8"

check "stops for an unknown type" not apply rust
check "sends nothing for an unknown type" test ! -s "$GH_LOG"

exit "$failed"
