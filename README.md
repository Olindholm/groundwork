# groundwork

The shared base of my repositories, as a [Copier](https://copier.readthedocs.io) template: license,
contributing guide, formatting, linting, checks for secrets and commit messages, editor settings,
rules for AI agents, and checks in CI. Rules for Ruff and mypy are included in all projects, since
any project can contain some Python.

There are two types of projects:

- **Generic**, for scripts and everything else that isn't released. Commit messages need no special
  type.
- **Python package**, for packages that are released to PyPI. It also has type checking and tests in
  CI, a package to start from, and automated releases based on
  [Conventional Commits](https://www.conventionalcommits.org). How it works is described in the
  [contributing guide](template/CONTRIBUTING.md.jinja) that each project gets. It can also have
  [Sphinx](https://www.sphinx-doc.org) documentation, published to GitHub Pages for every version.

## Start a project

```sh
uvx copier copy https://github.com/Olindholm/groundwork.git myproject
```

Use the full URL. Renovate can't look up updates with Copier's `gh:` shorthand.

To add it to an existing project, run the same command in its directory with `.` as the destination,
and review the changes with `git diff`. For a Python project, leave out the starting files:

```sh
uvx copier copy -x /src -x /tests -x /docs -x README.md -x pyproject.toml \
  https://github.com/Olindholm/groundwork.git .
```

### Settings on GitHub

Copier only creates files. Once the project is on GitHub, apply the settings there, such as how pull
requests are merged, with the script that the project got. It needs the
[GitHub CLI](https://cli.github.com), signed in as an administrator of the repository:

```sh
.github/scripts/github-settings.sh
```

Run it again if an update changes the script.

### Documentation site

A Python package with documentation also needs a branch named `github-pages`, with the code that
builds the site. Create it before the first release, which fails without it. Commit everything
first, and then:

```sh
git switch --orphan github-pages
uvx copier copy -d type=github-pages https://github.com/Olindholm/groundwork.git .
git add --all
git commit -m "Build the documentation site"
git push --set-upstream origin github-pages
```

It gets its own updates from Renovate. How the site works is described in
[its README](github-pages/README.md.jinja).

### PyPI

A Python package must also be [added to PyPI](https://docs.pypi.org/trusted-publishers/) before its
first release, as a trusted publisher with the workflow `python-1-release.yml` and the environment
`pypi`.

## Update a project

[Renovate](https://docs.renovatebot.com) opens a pull request for each new version, in repositories
where it is installed. To update without it, commit everything and run:

```sh
uvx copier update
```

Changes that a project has made to the files are kept. Overlapping changes become merge conflicts.
`README.md`, `pyproject.toml`, `src/`, `tests/` and `docs/` are only created, and never updated. On
the `github-pages` branch, everything is updated.

## Change the standard

1. Change the files in [template/](template), or in [github-pages/](github-pages) for the
   documentation site, and merge the change to `master`.
2. Tag it with a new version, e.g. `v0.2.0`. Projects only get tagged versions.

To try a change first, generate a project from a local copy:

```sh
uvx copier copy --vcs-ref=HEAD path/to/groundwork /tmp/trial
```
