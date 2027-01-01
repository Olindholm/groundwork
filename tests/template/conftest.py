"""Creates Git repositories for tests."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest
from distlib.scripts import ScriptMaker  # type: ignore[import-untyped]

TEMPLATE = Path(__file__).parents[2] / "template"

# A script that runs the real Git, for tests where only some programs can be found.
FORWARD_TO_GIT = (
    f"import subprocess, sys\nsys.exit(subprocess.call([{shutil.which('git')!r}, *sys.argv[1:]]))\n"
)


def make_programs(directory: Path, scripts: dict[str, str]) -> None:
    """Creates a program for each Python script, by its name.

    Windows only finds programs, and not scripts.
    """
    source = directory.with_name(f"{directory.name}-source")
    source.mkdir()
    for name, script in scripts.items():
        (source / name).write_text(f"#!python\n{script}", encoding="utf-8")
        ScriptMaker(str(source), str(directory)).make(name)


class Repository:
    """A Git repository with a history that is made up by a test."""

    def __init__(self, path: Path, settings: Path) -> None:
        """Creates a repository without commits, on the branch master."""
        settings.touch()
        self.path = path
        # Nothing from whoever runs the tests, such as GIT_DIR in a Git hook. GIT_CLIFF isn't a
        # setting of Git, but how to run git-cliff.
        self.environment = {
            name: value
            for name, value in os.environ.items()
            if not name.startswith("GIT_") or name == "GIT_CLIFF"
        } | {
            "GIT_CONFIG_GLOBAL": str(settings),
            "GIT_CONFIG_SYSTEM": str(settings),
            "GIT_AUTHOR_NAME": "test",
            "GIT_AUTHOR_EMAIL": "test@localhost",
            "GIT_COMMITTER_NAME": "test",
            "GIT_COMMITTER_EMAIL": "test@localhost",
        }
        path.mkdir()
        self.git("init", "--quiet", "--initial-branch=master")

    def git(self, *arguments: str) -> str:
        """Returns what Git prints."""
        return subprocess.run(
            ["git", *arguments],
            check=True,
            stdout=subprocess.PIPE,
            encoding="utf-8",
            cwd=self.path,
            env=self.environment,
        ).stdout.strip()

    def commit(self, *paragraphs: str) -> str:
        """Adds a commit to the current branch, and returns its hash."""
        messages = [f"--message={paragraph}" for paragraph in paragraphs]
        self.git("commit", "--quiet", "--allow-empty", *messages)
        return self.git("rev-parse", "HEAD")

    def switch(self, branch: str) -> None:
        """Checks out a branch."""
        self.git("switch", "--quiet", branch)

    def cherry_pick(self, original: str, title: str) -> str:
        """Adds a commit with the message of a cherry-pick, and returns its hash."""
        return self.commit(title, "Some text.", f"(cherry picked from commit {original})")

    def merge(self, branch: str) -> None:
        """Merges a pull request into the current branch, which is a Major Branch."""
        self.git("merge", "--quiet", "--no-ff", branch, "--message=Merge pull request")

    def merge_release(self, branch: str, tag: str) -> None:
        """Releases what is on master from a Major Branch."""
        self.switch(branch)
        self.merge("master")
        self.git("tag", tag)
        self.switch("master")


@pytest.fixture
def repository(tmp_path: Path) -> Repository:
    """A package on master, with one feature that isn't released."""
    repository = Repository(tmp_path / "repository", tmp_path / "gitconfig")
    shutil.copy(TEMPLATE / "cliff.toml", repository.path)
    repository.commit("feat: Start (#1)")
    return repository
