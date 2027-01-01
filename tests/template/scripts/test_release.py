"""Tests what release.py decides, by running it like the workflows do.

Needs uv, pipx or GIT_CLIFF.
"""

import re
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import FORWARD_TO_GIT, TEMPLATE, Repository, make_programs


def run(repository: Repository, *arguments: str, **environment: str) -> tuple[int, str]:
    """Returns the exit status of release.py, and what it prints."""
    result = subprocess.run(
        [sys.executable, str(TEMPLATE / "scripts/release.py"), *arguments],
        stdout=subprocess.PIPE,
        cwd=repository.path,
        env=repository.environment | environment,
    )
    # Not as text, which would hide Windows line endings.
    return result.returncode, result.stdout.decode()


def version(repository: Repository, *arguments: str) -> str:
    """Returns the next tag, or nothing if there is nothing to release."""
    status, output = run(repository, "version", *arguments)
    assert status == 0
    return output.removesuffix("\n")


def notes(repository: Repository, *arguments: str) -> list[str]:
    """Returns the lines of the release notes."""
    status, output = run(repository, "notes", *arguments)
    assert status == 0
    return output.split("\n")


@pytest.fixture
def released(repository: Repository) -> Repository:
    """A package that has released all of master as v1.0.0, from v1."""
    repository.git("branch", "v1")
    repository.git("tag", "v1.0.0")
    return repository


@pytest.fixture
def two_versions(released: Repository) -> Repository:
    """A package that has released all of master as v2.0.0, from v2, and v1.0.0 before it."""
    released.commit("feat!: Rename the flag (#2)")
    released.git("branch", "v2")
    released.git("tag", "v2.0.0")
    return released


# The first release of a Major Branch


@pytest.mark.parametrize(("branch", "expected"), [("v0", "v0.1.0"), ("v1", "v1.0.0")])
def test_first_release(repository: Repository, branch: str, expected: str) -> None:
    assert version(repository, branch) == expected


def test_first_release_has_no_changes_since_the_previous_version(repository: Repository) -> None:
    repository.git("branch", "v0")
    repository.git("tag", "v0.1.0")
    repository.commit("feat!: Rename the flag (#2)")
    repository.merge_release("v0", "v0.2.0")
    repository.git("branch", "v1")
    assert version(repository, "v1", "master") == "v1.0.0"


# The next version


def test_nothing_new(released: Repository) -> None:
    assert version(released, "v1", "master") == ""


@pytest.mark.parametrize(
    "title",
    ["ci: Add job", "docs(repo): Explain", "chore: Tidy", "Not conventional", "test: Add test"],
)
def test_nothing_to_release(released: Repository, title: str) -> None:
    released.commit(title)
    assert version(released, "v1", "master") == ""


@pytest.mark.parametrize(
    "title", ["docs: Explain", "fix: Repair", "perf: Speed up", "revert: Undo"]
)
def test_patch(released: Repository, title: str) -> None:
    released.commit(title)
    assert version(released, "v1", "master") == "v1.0.1"


def test_minor(released: Repository) -> None:
    released.commit("fix: Handle empty lists (#3)")
    released.commit("feat(cli): Add colors (#4)")
    assert version(released, "v1", "master") == "v1.1.0"
    assert "- **cli:** Add colors (#4)" in notes(released, "v1", "master")


def test_earlier_releases_are_not_repeated(released: Repository) -> None:
    released.commit("feat: Add colors (#4)")
    released.merge_release("v1", "v1.1.0")
    assert version(released, "v1", "v1") == ""
    assert version(released, "v1", "master") == ""

    released.commit("fix: Close files (#6)")
    lines = notes(released, "v1", "master")
    assert "- Close files (#6)" in lines
    assert "- Add colors (#4)" not in lines


def test_releases_of_earlier_versions_are_not_repeated(released: Repository) -> None:
    released.commit("feat: Add colors (#4)")
    released.merge_release("v1", "v1.1.0")
    released.commit("feat!: Rename the flag (#2)")
    lines = notes(released, "v2", "master")
    assert "- Rename the flag (#2)" in lines
    assert "- Add colors (#4)" not in lines


# Breaking changes


def test_breaking_change_on_v0(repository: Repository) -> None:
    repository.git("branch", "v0")
    repository.git("tag", "v0.1.0")
    repository.commit("feat!: Rename the flag (#2)")
    assert version(repository, "v0", "master") == "v0.2.0"
    assert run(repository, "check", "v0", "master") == (0, "")


def test_breaking_change_needs_a_new_major_branch(released: Repository) -> None:
    released.commit("ci!: Drop Python 3.12 (#5)")
    assert version(released, "v1", "master") == "v2.0.0"
    assert version(released, "v2", "master") == "v2.0.0"

    status, output = run(released, "check", "v1", "master")
    assert status == 1
    assert "- Drop Python 3.12 (#5)" in output.split("\n")


def test_how_to_upgrade_is_in_notes(released: Repository) -> None:
    released.commit(
        "ci!: Drop Python 3.12 (#5)",
        "Some text.",
        "BREAKING CHANGE: Upgrade Python first.",
        "🤖 Generated with [Claude Code](https://claude.com/claude-code)",
    )
    lines = notes(released, "v2", "master")
    assert "  Upgrade Python first." in lines
    assert not any("Generated with" in line for line in lines)


# Cherry-picks


def test_backport(released: Repository) -> None:
    original = released.commit("fix: Handle empty lists (#3)")
    released.commit("feat: Add colors (#4)")
    released.switch("v1")
    released.cherry_pick(original, "fix: Handle empty lists (#3)")
    assert version(released, "v1") == "v1.0.1"
    assert "- Handle empty lists (#3)" in notes(released, "v1")

    released.git("tag", "v1.0.1")
    assert version(released, "v1", "master") == "v1.1.0"
    lines = notes(released, "v1", "master")
    assert "- Add colors (#4)" in lines
    assert "- Handle empty lists (#3)" not in lines

    released.merge_release("v1", "v1.1.0")
    assert version(released, "v1", "master") == ""


def test_backport_to_an_older_version_is_also_released_in_the_newest(
    two_versions: Repository,
) -> None:
    original = two_versions.commit("fix: Close files (#6)")
    two_versions.switch("v1")
    two_versions.cherry_pick(original, "fix: Close files (#6)")
    assert version(two_versions, "v1") == "v1.0.1"

    two_versions.git("tag", "v1.0.1")
    assert version(two_versions, "v2", "master") == "v2.0.1"
    assert "- Close files (#6)" in notes(two_versions, "v2", "master")


def test_released_fix_is_copied_to_master(two_versions: Repository) -> None:
    two_versions.switch("v2")
    original = two_versions.commit("fix: Lock files (#7)")
    assert version(two_versions, "v2") == "v2.0.1"

    two_versions.git("tag", "v2.0.1")
    two_versions.switch("master")
    two_versions.cherry_pick(original, "fix: Lock files (#8)")
    assert version(two_versions, "v2", "master") == ""

    two_versions.commit("feat: Add sounds (#9)")
    lines = notes(two_versions, "v2", "master")
    assert "- Add sounds (#9)" in lines
    assert "- Lock files (#8)" not in lines


def test_released_fix_is_copied_to_an_older_version(two_versions: Repository) -> None:
    two_versions.switch("v2")
    original = two_versions.commit("fix: Lock files (#7)")
    two_versions.git("tag", "v2.0.1")
    two_versions.switch("v1")
    two_versions.cherry_pick(original, "fix: Lock files (#7)")
    assert version(two_versions, "v1") == "v1.0.1"


def test_fix_from_an_older_version_is_copied_to_all(two_versions: Repository) -> None:
    two_versions.switch("v1")
    original = two_versions.commit("fix: Trim names (#10)")
    two_versions.switch("v2")
    two_versions.cherry_pick(original, "fix: Trim names (#11)")
    assert "- Trim names (#11)" in notes(two_versions, "v2")

    # Neither copy is the original of the other.
    two_versions.git("tag", "v2.0.1")
    two_versions.switch("master")
    two_versions.cherry_pick(original, "fix: Trim names (#12)")
    two_versions.commit("feat: Add sounds (#9)")
    lines = notes(two_versions, "v2", "master")
    assert "- Add sounds (#9)" in lines
    assert "- Trim names (#12)" not in lines

    two_versions.merge_release("v2", "v2.1.0")
    assert version(two_versions, "v2", "master") == ""


# How git-cliff is run


@pytest.mark.parametrize("command", ["version", "notes", "check"])
def test_error_in_git_cliff(released: Repository, command: str) -> None:
    released.commit("fix: Repair")
    # Git exists on all systems, and fails with this.
    assert run(released, command, "v1", "master", GIT_CLIFF="git --unknown") == (1, "")


@pytest.mark.parametrize(
    ("tools", "expected"),
    [
        (["pipx"], r"pipx run git-cliff==[0-9.]+ --config"),
        (["pipx", "uvx"], r"uvx git-cliff@[0-9.]+ --config"),
    ],
)
def test_git_cliff_is_run_through(
    released: Repository, tmp_path: Path, tools: list[str], expected: str
) -> None:
    # These print how they were called.
    scripts = {tool: f"import sys\nprint({tool!r}, *sys.argv[1:])\n" for tool in tools}
    target = tmp_path / "bin"
    make_programs(target, scripts | {"git": FORWARD_TO_GIT})

    # Only these tools can be found.
    status, output = run(released, "notes", "v1", "master", PATH=str(target), GIT_CLIFF="")
    assert status == 0
    assert re.match(expected, output)


def test_git_cliff_has_the_same_version_everywhere() -> None:
    # Otherwise the changelog page could differ from the published notes.
    script = (TEMPLATE / "scripts/release.py").read_text(encoding="utf-8")
    versions = re.findall(r'^GIT_CLIFF_VERSION = "(.+)"$', script, re.MULTILINE)
    for file in [TEMPLATE / "pyproject.toml.jinja", TEMPLATE.parent / "requirements-dev.txt"]:
        versions += re.findall(r"git-cliff==([0-9.]+)", file.read_text(encoding="utf-8"))
    assert len(versions) == 3
    assert len(set(versions)) == 1
