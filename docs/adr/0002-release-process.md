# 2. Release process for Python packages

**Status:** Proposed, 2027-01-02

This describes how Python packages are versioned and released, and why.

Breaking changes should be rare, so several of them must be able to gather into one major version,
while the current version still gets fixes. It should also be certain which version a commit has,
and what it contains.

## Overview

Work gathers on `master`. Merging it into `release/master` releases it.

```text
master                ──●──●──●─────────●──●──
                               \            \
release-draft/master            M──R         M──R
                               /    \       /    \
release/master        ────────●──────●────────────●──
                              1.4.0  1.5.0        1.6.0
```

- `M` merges the release branch into the draft, where any conflicts are resolved.
- `R` is the **release commit**. It writes the version and the changelog. Only edits to the
  changelog may come after it.

## Principles

1. **A release is reproducible.** The release commit contains its own version and changelog, so they
   are the same whenever and wherever it's built.
2. **Output is never input.** Tags and published packages are results of a release. They never
   decide a version, and neither do dates or the names of branches. They may only stop a mistake.
3. **Commit messages decide.** The version and the changelog are generated from them. Only the text
   of the changelog may be edited.
4. **Merging isn't releasing.** Work on `master` is released when you choose to.
5. **Releases are never changed.** A changelog is like a printed book: mistakes are corrected in the
   next edition.
6. **Nothing depends on CI.** Every step [can be done locally](0001-ci-automates.md) too.

## Branches

|                   | Development  | Draft, temporary       | Release          |
| ----------------- | ------------ | ---------------------- | ---------------- |
| **Always**        | `master`     | `release-draft/master` | `release/master` |
| **Older version** | `v2`, rarely | `release-draft/v2`     | `release/v2`     |

Most packages only need the first row. The second is supported, and works the same way, but is only
created [when it's needed](#older-versions).

|                       | Development branch | Release branch     |
| --------------------- | ------------------ | ------------------ |
| **Version**           | Always `0`         | The latest release |
| **Changelog**         | None               | `CHANGELOG.md`     |
| **Pull requests are** | Squashed           | Merged             |
| **Merging releases**  | Nothing            | Always             |

The version is the one in `pyproject.toml`.

### Why squash into one and merge into the other

**Squashing into development branches** makes each change one commit, with one title to get right.
Merge commits would also keep every "fix typo".

**Merging into release branches** records which commits are released, so Git itself can tell what is
left. We tried squashing there too: the second release conflicted, and changes that were already
released counted as unreleased.

### Each version belongs to one release branch

There is one release branch per line of compatible versions: `release/v1`, `release/v2`, and on `v0`
one per minor version, such as `release/v0.1`. Versions without a branch of their own belong to
`release/master`.

CI rejects a version on the wrong branch, and so does the script that publishes:

```text
release/v2      ──●──fix──R──●            2.6.1  ✓
                  2.6.0
                  └──feat!──R──✗          3.0.0  ✗ belongs to release/master
```

The name of the branch only stops a mistake here. It doesn't choose the version.

### Why there is no `release/v2.1`

Minor versions are compatible, so users of 2.1 can upgrade to 2.2 to get a fix. More branches would
mean cherry-picking every fix to more of them.

**The drawback:** a user who can't upgrade to 2.2 gets no more fixes. Our definition of a
[breaking change](#what-is-a-breaking-change) is meant to make that rare.

**When to reconsider:** if a user can't upgrade within a major version, and there is no other way to
give them a fix they need. The branch can still be added then, starting from the commit of `2.1.0`.

## What is a breaking change

A breaking change needs a new major version, or a new minor version on `v0`. It's marked with `!`,
such as `feat!:`. Ask two questions:

> 1. **Must users change their own code**, if they use the package as documented?
> 2. **Must users change their environment**, beyond letting the installer upgrade packages?

If either answer is yes, the change is breaking. If you can't tell, treat it as breaking.

### The package itself

| Change                                                                                                  | Breaking?                                   |
| ------------------------------------------------------------------------------------------------------- | ------------------------------------------- |
| Remove or rename something public                                                                       | **Yes**                                     |
| Add a required argument, or change a default that affects the result                                    | **Yes**                                     |
| Raise another type of exception than documented                                                         | **Yes**                                     |
| Remove something that was deprecated                                                                    | **Yes**, the warning doesn't change that    |
| Deprecate something, which still works                                                                  | No, release it as `feat:`                   |
| Add a function, or an optional argument that changes nothing if unset                                   | No, release it as `feat:`                   |
| Fix behaviour that contradicts the documentation                                                        | No, even if someone relied on the bug       |
| Change something private, such as names that start with `_`                                             | No                                          |
| Change the wording of messages and logs                                                                 | No, unless documented as stable             |
| Correct a type hint that was wrong, such as `str` to `str \| None` for something that can return `None` | No, even if a type checker finds new errors |
| Narrow a type hint for something that worked, such as `str \| int` to `str`                             | **Yes**                                     |

Type hints are part of the documentation, so they follow the same rule: correcting a mistake is a
fix, but taking away something that worked is breaking.

**Public** means documented, or importable without a leading underscore.

### Python and the system

| Change                                                                 | Breaking? |
| ---------------------------------------------------------------------- | --------- |
| Drop a Python version                                                  | **Yes**   |
| Drop an operating system                                               | **Yes**   |
| Require something new of the system, such as a newer driver or library | **Yes**   |
| Support another Python version or operating system                     | No        |

An installer can't upgrade these, and users often can't either, such as on a shared server. It keeps
them on the last version that works, and without `release/v2.1` they would get no more fixes.

This is stricter than many projects, which drop Python versions in minor releases. Python versions
are dropped rarely, so the cost is low. **Save it for a major version that is made anyway**, where
possible. CI fails if `requires-python` excludes more versions without the change being marked as
breaking.

### Dependencies

| Change                                                       | Breaking?                     |
| ------------------------------------------------------------ | ----------------------------- |
| Raise a minimum, such as `httpx>=0.25` to `>=0.27`           | No                            |
| Add or remove a dependency                                   | No                            |
| Exclude a version that doesn't work                          | No                            |
| Require a new major version of a dependency                  | No, unless it's in our API    |
| Change a dependency so that users must change their own code | **Yes**                       |
| Need something new of the system because of a dependency     | **Yes**, see the table above  |
| Remove an optional extra, such as `mypackage[plot]`          | **Yes**, it's part of our API |

A dependency is **in our API** if users pass its objects to us or get them back, such as a function
that returns a `DataFrame`. A new major version of it may then break their code.

Otherwise, the installer upgrades it together with our package.
[SemVer also considers this compatible](https://semver.org/#what-should-i-do-if-i-update-my-own-dependencies-without-changing-the-public-api).

Use `fix:` or `feat:` for changes to what users install, so that they are listed in the changelog.
`build:` and `chore:` are for the tools used to develop the package.

**The drawback:** another package can hold a user back.

```text
our 2.2           needs httpx>=0.27
another package   needs httpx<0.27      the user stays on our 2.1, without fixes
```

We accept this. Nothing breaks, and the conflict usually goes away when the other package is
updated. If every raised minimum was breaking, major versions would be common and say little.
Instead, **only raise a minimum when the package needs it**, and not because a newer version exists.
CI tests the lowest versions that are allowed, so a low minimum is safe to keep.

## Releasing

### Everything on a development branch

The draft is a pull request that is kept up to date with `master`, as in the [overview](#overview).
`M` is always needed: without it, `R` would conflict with the version that is already on the release
branch.

The draft is started over when something is merged into `master`, **unless someone has pushed to
it**. It's then left alone, with a note of what is waiting. You can still choose to start it over,
which discards the edits.

### Only selected changes

To release a fix, or a correction of the changelog, without the rest of `master`:

```text
master                ──●──feat──F──
                                 ┆ cherry-pick
fix branch                       F'──R
                                /     \
release/master        ─────────●───────●──
                               1.4.0   1.4.1
```

`F'` is made with `git cherry-pick -x`, which adds the line `(cherry picked from commit ...)`. That
is how the next release knows that `F` is already released.

### The version

It's the version on the release branch, raised by the changes that the branch lacks:

| The release has                      | Raises | On `v0` |
| ------------------------------------ | ------ | ------- |
| A breaking change                    | Major  | Minor   |
| `feat:`                              | Minor  | Minor   |
| Anything else, also `ci:` or `docs:` | Patch  | Patch   |

- **Every merge into a release branch is a release**, so it always raises at least the patch
  version. A change to CI on an old branch therefore releases too. That is harmless, and simpler
  than an exception. No draft is opened for such changes alone.
- **The first release** works the same way. `release/master` starts at the first commit of `master`,
  with version `0`.

### Major versions

A new major version must be asked for. Until then, a draft with breaking changes can't be released,
except on `v0`. It can't happen by merging a pull request out of habit, and there is time to revert
a change that wasn't meant to be breaking.

This is also how `v0` becomes `v1`, which needs no breaking change.

### The changelog

- **It covers the history of its own commit.** `3.0.0` doesn't list `2.7.0` if that was released
  from `release/v2` afterwards.
- **It can be edited before the release**, such as to correct a typo. Only `CHANGELOG.md` may change
  after `R`, so that everything else is included in the version and the changelog. CI checks that
  the version has an entry, but not the text.
- **It can be corrected after the release**, as a change to the documentation. Like any other merge,
  that is a release, with at least a new patch version. Make the correction from the release branch,
  since development branches have no changelog.

```text
release-draft/master     M──R──R'                        R' edits the changelog of 1.5.0
                        /        \
release/master  ───────●──────────●───────────●──
                       1.4.0      1.5.0       1.5.1
                                   \         /
fix branch                          docs────R            docs corrects the entry of 1.5.0
```

`1.5.1` gets an entry of its own, which lists the correction. The package `1.5.0` keeps the old
text, as releases are never changed.

Writing `R` again would replace `R'`, so that stops unless you ask for it.

### Conflicts

They are resolved once, in `M`, before the changelog is written. If the result is the same as on
`master`, the conflict never returns. If it differs, it can return when the same line changes again.

Two release pull requests that are open at once conflict in the changelog, so they can't release the
same version. Write the release commit of the second one again.

### When something goes wrong

**Publishing failed:** publish the same commit again. It gives the same version and changelog.

**The release is bad:** [yank](https://docs.pypi.org/project-management/yanking/) it, and release a
new version. For example, when a breaking change slipped through:

```text
release/master  ──●────────●──────────●──
                  2.2.0    2.3.0      2.3.1
                           yanked     "Reverted: Remove the old parser"
```

If it went out as `3.0.0`, the correction is `3.0.1`, as versions never go backwards.

| The reverted change was | Version                                     | Changelog            |
| ----------------------- | ------------------------------------------- | -------------------- |
| **Not released**        | The change and its revert cancel out        | Neither is listed    |
| **Released**            | Patch, or major if the revert is marked `!` | The revert is listed |

Reverting a feature that people have started to use removes it, so that is a breaking change. The
patch version is for correcting a mistake soon after its release. SemVer suggests a
[minor version](https://semver.org/#what-do-i-do-if-i-accidentally-release-a-backward-incompatible-change-as-a-minor-version)
for that. We keep the patch version, as with any other correction.

## Fixes in several versions

A fix can start on any branch, and is cherry-picked to every other branch that has the bug. Starting
on `master` is often natural, but nothing depends on it.

Each release pull request lists the **fixes that are new in that release**, and the development and
release branches **that exist** but lack them:

```text
Release 3.1.1
  fix: Close files         not on release/v2
  fix: Handle empty input  on all branches
```

It's a reminder, and doesn't block the release. Ignore it if the branch doesn't have the bug. Each
fix is only listed in the release that includes it, so the list doesn't grow over time.

## Older versions

Both branches are created when there is work planned for them.

### `release/v2`, to fix 2.x

It starts at the last 2.x release. It's created the first time a fix is cherry-picked to it.

```text
master          ──●──feat!──●──────F──
                   \         \     ┆ cherry-pick
release/master  ────●─────────●──  ┆
                    2.6.0     3.0.0┆
release/v2          └──────────────F'──R──●
                                          2.6.1
```

Waiting doesn't make this harder, since the starting point never changes. What does age is its
content, such as old workflows, but creating the branch early wouldn't prevent that.

It can also be created **before** `3.0.0`, if 2.x needs new features while breaking changes gather
on `master`. From then on, all 2.x versions belong to `release/v2`, and the next release from
`release/master` must be `3.0.0`.

### `v2`, to develop 2.x

This is only for larger work. It starts where `master` and `release/v2` last had the same history,
with each fix made since cherry-picked:

```text
master          ──A──feat!──●──
                  │\
release/master    │ ●──
                  │ │ 2.6.0
release/v2        │ └──F'──R──●─────────────────●──
                  │           2.6.1            / 2.7.0
release-draft/v2  │                        M──R
                  │                       /
v2                └──F''──feat──feat─────●──
```

1. Find `A` with `git merge-base master release/v2`, and create `v2` there.
2. Cherry-pick the commits that `release/v2` has and `A` lacks. Skip merges, release commits, and
   fixes that `A` already has under another hash, which the `cherry picked from` lines tell.
3. Check with `git diff v2 release/v2`. Only the version and the changelog may differ.

Without those fixes, the next release from `v2` would conflict with them or bring the bug back. Each
fix on `release/v2` adds one to cherry-pick, so this does become somewhat more work over time.

## Steps

Each step is a script, which CI runs at the right time. All of them can be run locally.

| Step            | What it does                                                                                                    |
| --------------- | --------------------------------------------------------------------------------------------------------------- |
| **Draft**       | Creates the release draft from the development branch, with `M`                                                 |
| **Write**       | Writes the version and the changelog, as `R`. A major version is asked for here                                 |
| **Check**       | Checks that only the changelog changed after `R`, and that `R` has the right version for its changes and branch |
| **Publish**     | Checks again, then builds, tags and publishes the merged commit                                                 |
| **Cherry-pick** | Cherry-picks a commit to another branch, and creates the branch if it's missing                                 |

How CI starts them is not decided here.

## Rejected options

### How the version is decided

| Option                                    | Why not                                                                     |
| ----------------------------------------- | --------------------------------------------------------------------------- |
| Count from the latest tag                 | Tags can change, so the same commit can get another version                 |
| Recalculate all versions from the history | Reproducible, but complicated. Old versions change if the rules do          |
| Write the version by hand                 | Repeats what the commit messages say, and can contradict them               |
| A separate `version.txt`                  | `pyproject.toml` already has a version                                      |
| Write the version in the merge commit     | Hides it in a merge, where it can't be reviewed or checked before releasing |

### When to release

| Option                                 | Why not                                                        |
| -------------------------------------- | -------------------------------------------------------------- |
| Release every merge to `master`        | Breaking changes can't gather into one major version           |
| Release `master` with a button         | A fix can't be released without all other work                 |
| Create `release/v2` with every `3.0.0` | Most would never be used, but would be listed as lacking fixes |
| Start major versions automatically     | Too easy to do by accident                                     |

### How changes move between branches

| Option                                          | Why not                                                                        |
| ----------------------------------------------- | ------------------------------------------------------------------------------ |
| Merge release branches into `master` (git-flow) | Brings everything on the branch, and not only the fix                          |
| Merge the same fix branch into both             | Brings unreleased work along, without a conflict, if it started from `master`  |
| Always use the files of `master` in a conflict  | Silently removes fixes that were only made on the release branch               |
| Always fix `master` first                       | Nothing depends on the order, and the bug may not exist there                  |
| Create `v2` from `release/v2`                   | Must then remove the version and changelog. Cherry-picking is easier to follow |

### Names and tools

| Option                                | Why not                                                                  |
| ------------------------------------- | ------------------------------------------------------------------------ |
| `master-v2`, `v2.x-dev`, `develop/v2` | `release/` and `release-draft/` say what each is for, and `master` stays |
| `prepare/master`                      | Doesn't say what it's prepared for                                       |
| Commitizen, python-semantic-release   | git-cliff is more widely used, and can leave out specific commits        |
| release-please                        | Appears to rely on tags and GitHub. Not tested                           |

## Consequences

### Better

- The same commit always gives the same version and changelog.
- A release can be read, checked and made without CI.
- All versions are released the same way.

### Worse

- There are always two permanent branches, and a draft between them.
- A wrong commit message gives a wrong version. The title must be checked before merging.
- Fixes are cherry-picked to each branch, and one can be forgotten. The list only reminds.
- Users who can't upgrade within a major version get no fixes.
