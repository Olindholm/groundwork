# 3. Run releases on GitHub

This describes how GitHub runs the [release process](0002-release-process.md), and why. Every step
is still a script that [can be run without GitHub Actions](0001-ci-automates.md).

## Overview

```text
master                ──●──●
                            \   1. merging into master opens or updates the draft
release-draft/master         M──R
                            /    \   2. checks run, and you merge
release/master        ─────●──────●
                           1.4.0  1.5.0   3. merging publishes
```

1. **Draft.** A pull request from `release-draft/master` to `release/master` is kept up to date. Its
   description shows the version, the changelog, and the
   [fixes that other branches lack](0002-release-process.md#fixes-in-several-versions).
2. **Check.** The pull request can't be merged until the checks have passed.
3. **Publish.** The merged commit is published to PyPI, GitHub Releases and GitHub Pages.

Usually, releasing is only to start the checks and merge. When something must be decided, you
[comment on the pull request](#commands).

## What starts each step

| Step            | Started by                                                     | On                                 |
| --------------- | -------------------------------------------------------------- | ---------------------------------- |
| **Draft**       | A merge into a development or release branch, or `/recreate`   | `release-draft/*`                  |
| **Write**       | The draft, if there is nothing to decide. Otherwise `/release` | A pull request to a release branch |
| **Check**       | Every change to the pull request                               | A pull request to a release branch |
| **Publish**     | A merge into a release branch                                  | The merged commit                  |
| **Cherry-pick** | `/cherry-pick`                                                 | A merged pull request              |

A release also updates the draft, since the next version then changes.

## Commands

| Comment                | On                                 | What it does                                             |
| ---------------------- | ---------------------------------- | -------------------------------------------------------- |
| `/release`             | A pull request to a release branch | Writes the version and the changelog                     |
| `/release major`       | A pull request to a release branch | The same, as the next major version                      |
| `/release overwrite`   | A pull request to a release branch | The same, and replaces your edits to the changelog entry |
| `/recreate`            | A release draft                    | Starts over from the development branch. Edits are lost  |
| `/cherry-pick BRANCH…` | A merged pull request              | Opens a pull request with the change to each branch      |

- **Only people with write access can use them**, as anyone can comment in a public repository.
- **The result is a reply**, which also says how to do the same locally.
- **The scripts always come from `master`.** Comments can write to the repository, so they never run
  code from the pull request. The scripts must therefore work for all versions.

### When `/release` is needed

| Situation                                                         | What happens                                               |
| ----------------------------------------------------------------- | ---------------------------------------------------------- |
| No conflicts, and not a new major version                         | `R` is written automatically                               |
| The draft has a breaking change                                   | Waits for `/release major`, except on `v0`                 |
| `v0` should become `v1`                                           | `R` is written as `v0`, until you comment `/release major` |
| The draft had conflicts, which you have resolved                  | Waits for `/release`                                       |
| You made a pull request with a fix yourself                       | Waits for `/release`                                       |
| You pushed something else than an edit of the changelog after `R` | The check fails, and asks for `/release` again             |

GitHub can't know when you have finished, so you say so. If you forget, the check fails and tells
you what to comment.

### `/release overwrite` or `/recreate`

Use `/release overwrite` when the draft is right, but its changelog entry is out of date. Use
`/recreate` to start over, or to include what has since been merged into `master`.

|                                           | `/release overwrite` | `/recreate` |
| ----------------------------------------- | -------------------- | ----------- |
| **Your edits to the changelog entry**     | Lost                 | Lost        |
| **Resolved conflicts, and other commits** | Kept                 | Lost        |
| **New work on the development branch**    | Not included         | Included    |

### Why comments

They are written where the release is reviewed, and the pull request shows who asked for what. A
comment is also only a way to start a script, so another CI can start it differently.

## The draft

### With conflicts

If `master` conflicts with the release branch, the draft is opened **without `M`**. GitHub then
shows the conflicts, and prevents merging. Resolve them in GitHub's editor, or with `git merge`.
Either way, the merge commit becomes `M`:

```text
master                ──●──●
                            \
release-draft/master         ○        ✗ conflicts
                              \
                               M      you merge release/master and resolve them
                                \
                                 R    /release
```

This way, no unresolved conflicts are ever committed to the draft.

### With edits

The draft is started over when `master` changes, unless it has a commit that **wasn't made by the
workflow**, such as a resolved conflict or an edited changelog. The draft is then left alone, and a
comment says what it lacks:

```text
This draft has been edited, so it isn't updated. It lacks:
  feat: Add colors (#45)

Merge it to release without them, or comment /recreate to start over. Your edits are then lost.
```

It's one comment that is updated, and not a new one for each change.

## Checks

| Required check           | Development branches                 | Release branches                                |
| ------------------------ | ------------------------------------ | ----------------------------------------------- |
| **CI Passed**            | Tests, types, linting, documentation | The same                                        |
| **Conventional Commits** | The title, which becomes the commit  | Every commit, as they aren't squashed           |
| **Release**              |                                      | The [Check step](0002-release-process.md#steps) |

Rulesets require them, allow only squashing or only merging, and prevent force-pushes and deletion
of the branches.

### The checks need a click

GitHub doesn't start the checks by itself when a workflow has made or changed the pull request.
Someone with write access must click **Approve workflows to run**. This
[prevents workflows from starting each other forever](https://docs.github.com/en/actions/concepts/security/github_token#when-github_token-triggers-workflow-runs).

It's only needed once per release, when you want to merge. The alternative is a GitHub App or a
personal token, whose key would be stored in every repository, and could be stolen. One click is
cheaper than that.

### When GitHub Actions is down

Administrators can merge without the checks, but only through a pull request. GitHub asks for a
confirmation, and keeps a record of it. Run the checks locally first, and publish locally
afterwards.

## Publishing

| To                  | What                                          | Access from CI                                                  |
| ------------------- | --------------------------------------------- | --------------------------------------------------------------- |
| **PyPI**            | The package                                   | [Trusted publishing](https://docs.pypi.org/trusted-publishers/) |
| **GitHub Releases** | The tag, the package, and the changelog entry | The workflow's own token                                        |
| **GitHub Pages**    | The documentation of all versions             | The workflow's own token                                        |

- **The package is built once**, and the same files are published everywhere.
- **It can be run again.** What is already published is skipped, so a failure halfway is fixed by
  running the workflow again.
- **A commit that is already released publishes nothing**, such as when `release/v2` is created.
- **Only release branches can publish.** PyPI only accepts the workflow and environment that are
  registered there, and GitHub limits that environment to `release/*`.
- **Releases are
  [immutable](https://docs.github.com/en/code-security/concepts/supply-chain-security/immutable-releases)**,
  a setting on GitHub that prevents the tag and the files from being changed.

Trusted publishing means that there is no password to store or steal. It only works from CI, so
publishing locally needs a PyPI token. Create one when it's needed, limited to the package, and
delete it afterwards.

## Settings

Copier can't change settings on GitHub. A script applies them instead, and can be run again:

- The rulesets, and the ways to merge
- That workflows may open pull requests
- The environments that publish
- Immutable releases
- `release/master`, created at the first commit of `master` if it's missing

The trusted publisher is added by hand on PyPI.

## Rejected options

### How a person starts a step

| Option                        | Why not                                                                                         |
| ----------------------------- | ----------------------------------------------------------------------------------------------- |
| A button under _Actions_      | Away from the pull request, which must then be chosen by hand                                   |
| Labels                        | Describe a state and not an action, so they must be removed to be used again                    |
| Checkboxes in the description | Easy to click by accident, and the description is replaced when it's updated                    |
| Write `R` after merging       | The version and changelog couldn't be reviewed, and the workflow would have to bypass the rules |

### How the checks start

| Option                                      | Why not                                                                                                                                                               |
| ------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A GitHub App, or a personal token           | A key to store in every repository, to save one click                                                                                                                 |
| Start them from the workflow                | GitHub [doesn't count them](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks) as required checks |
| `pull_request_target`, which needs no click | Runs the code of a pull request with access to the repository                                                                                                         |
| Don't require the checks                    | A release can't be changed, so it must be checked before                                                                                                              |

## Consequences

### Better

- Everything about a release is in one pull request: the version, the changelog, the checks, and who
  decided what.
- No passwords or keys are stored.
- If GitHub Actions is down, releases are still possible.

### Worse

- Each release needs a click to start the checks.
- **Old branches keep their old workflows.** `release/v2` checks and publishes with the workflows it
  has, so a fix to them must be cherry-picked there. Comments always use those on `master`.
- **The workflow that publishes can't be renamed**, since PyPI knows it by its file name.
- Commands can't push to a fork. Write the release commit locally, or make the branch in the
  repository itself.
