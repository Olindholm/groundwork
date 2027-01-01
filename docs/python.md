# Python package

For packages that are released to PyPI, with documentation on GitHub Pages. You need
[uv](https://docs.astral.sh/uv/) and the [GitHub CLI](https://cli.github.com).

For a new package, follow all steps in order. For an existing one, start at
[Add it to an existing package](#add-it-to-an-existing-package).

## Start a new package

Create the files, and answer the questions:

```sh
uvx copier copy -d type=python -d git_name="$(git config user.name)" \
  https://github.com/Olindholm/groundwork.git mypackage
```

Copier asks for the license, and for the copyright holder. It suggests your name in Git, which the
command passes as `git_name`.

Use the full URL. Renovate can't look up updates with Copier's `gh:` shorthand.

Then create the repository on GitHub. GitHub Pages is only free for public repositories.

```sh
cd mypackage
git init --initial-branch=master
git add --all
git commit -m "chore: Add groundwork"
gh repo create mypackage --source=. --push --public
```

## Create the documentation site

The pages are written in `docs/` on `master`. The code that builds the site, with all versions of
them, is on a branch of its own named `github-pages`. Releases fail without it.

Create it in a directory of its own, so that no other files end up on the branch. This needs Git
2.42 or newer:

```sh
git worktree add --orphan -b github-pages ../mypackage-site
cd ../mypackage-site
uvx copier copy -d type=sphinx-github-pages https://github.com/Olindholm/groundwork.git .
git add --all
git commit -m "Build the documentation site"
git push --set-upstream origin github-pages
cd ../mypackage
git worktree remove ../mypackage-site
```

Enter the name of the repository when asked. How the site works is described in
[the README of the branch](../sphinx-github-pages/README.md.jinja).

## Apply the settings on GitHub

Copier only creates files. Settings, such as how pull requests are merged and which branches can
release, are applied with a script in the project. Run it as an administrator of the repository:

```sh
.github/scripts/github-settings.sh
```

## Add it to PyPI

Add a [trusted publisher](https://docs.pypi.org/trusted-publishers/) on PyPI, with the workflow
`python-release.yml` and the environment `pypi`. For a new package, add a
[pending publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/),
which creates the package with its first release.

## Make the first release

Nothing is released until there is a Major Branch. Create it from `master` when the package is
ready, as `v0` if it isn't stable yet and otherwise as `v1`:

```sh
gh workflow run new-major-branch.yml -f branch=v0
```

This releases `v0.1.0` or `v1.0.0` right away. Later releases are described under _Branches and
releases_ in the `CONTRIBUTING.md` of the package.

## Add it to an existing package

The default branch must be named `master`.

1. Commit everything, and run this on a new branch:

   ```sh
   uvx copier copy -d type=python -d git_name="$(git config user.name)" \
     -x /src -x /tests -x README.md -x pyproject.toml \
     https://github.com/Olindholm/groundwork.git .
   ```

   Copier asks before it replaces a file. Add `-x /docs` if the package already has Sphinx
   documentation there. To get the changelog page, then copy `changelog.md` from
   [the one for new packages](../template/docs), and what
   [`conf.py`](../template/docs/conf.py.jinja) has for `SCRIPTS_DIR` and `changelog`.

2. Compare `pyproject.toml` with [the one for new packages](../template/pyproject.toml.jinja). The
   version must be `"0"`, and the license the same as you chose. Copy the dependency group
   `groundwork`, which has the tools that the checks and the documentation need, and `setuptools`
   under `[build-system]`, without changing their versions. Groundwork updates them. The group `dev`
   must include `groundwork`, and have only the tools that the package needs besides those. If `dev`
   is an extra, move it there.
3. Remove what groundwork replaces, such as other workflows that release the package, and files with
   the version or the changelog. To keep the notes of earlier versions, move them to
   `docs/changelog.md`, as described under _Correcting release notes_ in `CONTRIBUTING.md`. The
   checks accept them once the latest release has a tag with all three numbers, as in step 5.
4. Review the changes with `git diff`, and open a pull request with a title such as
   `chore: Add groundwork`. Don't merge it yet.
5. If the package is already released,
   [create its Major Branch](#create-a-major-branch-from-a-release).
6. [Create the documentation site](#create-the-documentation-site). If there already is a branch
   named `github-pages`, run only the `copier copy` command, on a new branch created from it, and
   open a pull request.
7. [Apply the settings on GitHub](#apply-the-settings-on-github).
8. [Add it to PyPI](#add-it-to-pypi), even if the package is there already, since the workflow is
   another one.
9. Merge the pull request. If the package isn't released yet, continue with
   [the first release](#make-the-first-release).

### Create a Major Branch from a release

The next version is counted from the latest tag, which must have all three numbers, such as
`v1.3.0`. The Major Branch must start at that release, so that only newer changes are released from
it.

If the package has a workflow that starts when a tag is pushed, **disable it first**, or it may
release the package again:

```sh
gh workflow disable old-release.yml
```

For a package where the latest release is tagged `v1.3`, run:

```sh
git tag v1.3.0 v1.3
git branch v1 v1.3
git push origin v1.3.0 v1
```

Leave out the first line if the tag already has all three numbers, and push only the branch.

## Update

[Renovate](https://docs.renovatebot.com) opens pull requests for each new version, in repositories
where it is installed: one for `master`, and one for `github-pages`. To update without it, commit
everything and run this on a new branch created from each of them:

```sh
uvx copier update
```

Changes that the package has made to the files are kept. Overlapping changes become merge conflicts.
Only the code in `src/` and `tests/` is never updated.

The versions of the shared development tools, in the dependency group `groundwork`, come with these
updates. Renovate updates the package's own tools, in the group `dev`, separately. If the package
needs another version of a shared tool, change it in `groundwork`. Later updates of that tool may
then conflict.

If the update changes `github-settings.sh`, run it again after merging.

To change the license, run it with the new one, such as `-d license=MIT`.

### If Renovate could not update

Renovate can't answer new questions, such as the copyright holder. It then opens a pull request
without the update, with a comment that says _Artifact update problem_, and the checks fail. Check
out its branch, update it yourself as above, and push.
