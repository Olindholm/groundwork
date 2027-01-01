# Generic project

For scripts, and everything else that isn't released. You need [uv](https://docs.astral.sh/uv/) and
the [GitHub CLI](https://cli.github.com).

## Start a new project

Create the files, and answer the questions:

```sh
uvx copier copy -d type=generic -d git_name="$(git config user.name)" \
  https://github.com/Olindholm/groundwork.git myproject
```

Copier asks for the license, and for the copyright holder if it is MIT. It suggests your name in
Git, which the command passes as `git_name`.

Use the full URL. Renovate can't look up updates with Copier's `gh:` shorthand.

Then create the repository on GitHub:

```sh
cd myproject
git init --initial-branch=master
git add --all
git commit -m "Add groundwork"
gh repo create myproject --source=. --push --public
```

Continue with [the settings on GitHub](#apply-the-settings-on-github).

## Add it to an existing project

The default branch must be named `master`. Commit everything first, and run this in the project:

```sh
uvx copier copy -d type=generic -d git_name="$(git config user.name)" \
  https://github.com/Olindholm/groundwork.git .
```

Copier asks before it replaces a file. Review the changes with `git diff`, and merge them to
`master`.

## Apply the settings on GitHub

Copier only creates files. Settings, such as how pull requests are merged, are applied with a script
in the project. Run it as an administrator of the repository:

```sh
.github/scripts/github-settings.sh
```

## Update

[Renovate](https://docs.renovatebot.com) opens a pull request for each new version, in repositories
where it is installed. To update without it, commit everything and run:

```sh
uvx copier update
```

Changes that the project has made to the files are kept. Overlapping changes become merge conflicts.
`README.md` is only created, and never updated.

If the update changes `github-settings.sh`, run it again after merging.

To change the license, run it with the new one, such as `-d license=MIT`. Change the README by hand.

### If Renovate could not update

Renovate can't answer new questions, such as the copyright holder. It then opens a pull request
without the update, with a comment that says _Artifact update problem_, and the checks fail. Check
out its branch, update it yourself as above, and push.
