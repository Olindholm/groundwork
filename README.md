# groundwork

The shared base of my repositories, as a [Copier](https://copier.readthedocs.io) template. Every
project gets a license of your choice, a contributing guide, formatting, linting, checks for secrets
and commit messages, editor settings, rules for AI agents, and checks in CI. Updates to the template
reach the projects as pull requests.

## Types of projects

| Type           | For                                         | Also has                                                                                           | Guide                              |
| -------------- | ------------------------------------------- | -------------------------------------------------------------------------------------------------- | ---------------------------------- |
| Generic        | Scripts, and everything that isn't released | Nothing more, and commit messages need no special type                                             | [Generic project](docs/generic.md) |
| Python package | Packages that are released to PyPI          | Type checking, tests, a documentation site, and automated releases based on [Conventional Commits] | [Python package](docs/python.md)   |

The guides describe how to start a project, add groundwork to an existing one, and update it. How to
work in a project is described in the `CONTRIBUTING.md` that it gets.

Rules for Ruff and mypy are included in all projects, since any project can contain some Python.

[Conventional Commits]: https://www.conventionalcommits.org

## Change the standard

1. Change the files in [template/](template), or in [sphinx-github-pages/](sphinx-github-pages) for
   the documentation sites of Python packages, and merge the change to `master`.
2. Tag it with a new version, e.g. `v0.2.0`. Projects only get tagged versions.

The versions of the development tools are the same in all projects, and are decided here. Renovate
updates them in a pull request each month, and leaves them alone in the projects. Projects get them
with the next tagged version.

When you raise the oldest supported version of Python, `requires-python` in
`template/pyproject.toml.jinja`, also raise `python` under `constraints` in `default.json` and
`.github/renovate.json`. Otherwise Renovate skips versions that need the newer Python.

The texts of the licenses come from
[markdown-licenses](https://github.com/IQAndreas/markdown-licenses), as a submodule pinned to a
commit. To add another license, add it to `copier.yml`, `template/LICENSE.md.jinja` and
`template/docs/license.rst.jinja`.

A new question without a default stops Renovate from updating the projects that get it, until
someone answers it.

To try a change first, generate a project from a local copy:

```sh
uvx copier copy --vcs-ref=HEAD path/to/groundwork /tmp/trial
```

The release decisions and the changelog have tests that run on Linux and Windows. They need uv or
pipx:

```sh
pip install -r requirements-dev.txt
pytest tests
```
