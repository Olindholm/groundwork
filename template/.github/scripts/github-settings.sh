#!/usr/bin/env bash
# Applies the settings on GitHub that this repository needs, which Copier can't. Safe to run again.
#
# Needs gh, signed in as an administrator of the repository. Other rulesets are left as they are.
set -euo pipefail

cd "$(dirname "$0")/../.."
type=$(sed -n 's/^type: *//p' .copier-answers.yml)
if [[ ! $type =~ ^(generic|python)$ ]]; then
  echo "Unknown type of project in .copier-answers.yml: '$type'" >&2
  exit 1
fi
repo=$(gh repo view --json nameWithOwner --jq .nameWithOwner)
echo "Applying settings for a $type project to $repo"
package=$([ "$type" = python ] && echo true || echo false)

# Creates or replaces the ruleset with the name in the JSON on stdin.
ruleset() {
  local json name id
  json=$(cat)
  name=$(jq --raw-output .name <<<"$json")
  id=$(gh api --paginate "repos/$repo/rulesets?includes_parents=false" |
    jq --raw-output --arg name "$name" '.[] | select(.name == $name) | .id')
  if [ -n "$id" ]; then
    gh api --silent --method PUT "repos/$repo/rulesets/$id" --input - <<<"$json"
  else
    gh api --silent --method POST "repos/$repo/rulesets" --input - <<<"$json"
  fi
  echo "Applied ruleset: $name"
}

# Rules for pull requests, with the only allowed way to merge them.
pull_request_rules() {
  jq --null-input --arg method "$1" '[
    {type: "pull_request", parameters: {
      allowed_merge_methods: [$method],
      dismiss_stale_reviews_on_push: false,
      require_code_owner_review: false,
      require_last_push_approval: false,
      required_approving_review_count: 0,
      required_review_thread_resolution: false
    }},
    {type: "required_status_checks", parameters: {
      # 15368 is GitHub Actions.
      required_status_checks: ["CI Passed", "Conventional Commits"
        | {context: ., integration_id: 15368}],
      # Major Branches always have merge commits that master lacks, so it is never up to date.
      strict_required_status_checks_policy: false,
      do_not_enforce_on_create: true
    }}
  ]'
}

# Merge commits are only for Major Branches. The rulesets below keep them away from master.
gh api --silent --method PATCH "repos/$repo" \
  -F allow_squash_merge=true \
  -F allow_merge_commit="$package" \
  -F allow_rebase_merge=false \
  -f squash_merge_commit_title=PR_TITLE \
  -f squash_merge_commit_message=PR_BODY
echo "Applied merge methods"

master_rules='[]'
if [ "$package" = true ]; then
  master_rules=$(pull_request_rules squash)
fi
jq --null-input --argjson rules "$master_rules" '{
  name: "Groundwork: master", target: "branch", enforcement: "active",
  conditions: {ref_name: {include: ["refs/heads/master"], exclude: []}},
  rules: ([{type: "deletion"}, {type: "non_fast_forward"}] + $rules)
}' | ruleset

if [ "$package" = true ]; then
  jq --null-input --argjson rules "$(pull_request_rules merge)" '{
    name: "Groundwork: Major Branches", target: "branch", enforcement: "active",
    conditions: {ref_name: {include: ["refs/heads/v[0-9]*"], exclude: []}},
    rules: ([{type: "deletion"}, {type: "non_fast_forward"}] + $rules)
  }' | ruleset

  # Lets workflows open the pull requests for releases and backports.
  gh api --silent --method PUT "repos/$repo/actions/permissions/workflow" \
    -f default_workflow_permissions=read -F can_approve_pull_request_reviews=true
  echo "Allowed workflows to open pull requests"
fi
