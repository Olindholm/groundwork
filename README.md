# groundwork

The shared base of my repositories, as a [Copier](https://copier.readthedocs.io) template: license,
contributing guide, formatting, linting, checks for secrets and commit messages, editor settings,
rules for AI agents, and checks in CI. Rules for Ruff and mypy are included in all projects, since
any project can contain some Python. Python projects also get type checking and tests in CI, and a
package to start from.

## Start a project

```sh
uvx copier copy https://github.com/Olindholm/groundwork.git myproject
```

Use the full URL. Renovate can't look up updates with Copier's `gh:` shorthand.

To add it to an existing project, run the same command in its directory with `.` as the destination,
and review the changes with `git diff`. For a Python project, leave out the starting files:

```sh
uvx copier copy -x /src -x /tests -x README.md -x pyproject.toml \
  https://github.com/Olindholm/groundwork.git .
```

## Update a project

[Renovate](https://docs.renovatebot.com) opens a pull request for each new version, in repositories
where it is installed. To update without it, commit everything and run:

```sh
uvx copier update
```

Changes that a project has made to the files are kept. Overlapping changes become merge conflicts.
`README.md`, `pyproject.toml`, `src/` and `tests/` are only created, and never updated.

## Change the standard

1. Change the files in [template/](template), and merge the change to `master`.
2. Tag it with a new version, e.g. `v0.2.0`. Projects only get tagged versions.

To try a change first, generate a project from a local copy:

```sh
uvx copier copy --vcs-ref=HEAD path/to/groundwork /tmp/trial
```
