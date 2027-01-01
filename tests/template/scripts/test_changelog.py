"""Tests the changelog page, by building the documentation of packages with a made-up history.

Also tests the command that prepares a correction of it.
"""

import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from conftest import FORWARD_TO_GIT, TEMPLATE, Repository, make_programs


def build(
    package: Repository, version: str = "", clean: bool = True, **environment: str
) -> tuple[int, str]:
    """Builds the documentation, and returns the exit status and the page or the error.

    With a version, it is the build of that release.
    """
    target = package.path / "dist"
    if clean:
        shutil.rmtree(target, ignore_errors=True)
    # The same as conf.py, which is only complete in a generated project.
    settings = ["root_doc=changelog", "extensions=myst_parser,changelog"]
    settings += [f"changelog_version={version}"] if version else []
    options = [option for setting in settings for option in ("-D", setting)]
    result = subprocess.run(
        [sys.executable, "-m", "sphinx", "-b", "text", "-C", *options, "docs", "dist"],
        check=False,
        capture_output=True,
        encoding="utf-8",
        cwd=package.path,
        env=package.environment
        | {"PYTHONPATH": "scripts", "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
        | environment,
    )
    if result.returncode:
        return result.returncode, result.stderr
    return 0, (target / "changelog.txt").read_text(encoding="utf-8")


def page(
    package: Repository, version: str = "", clean: bool = True, **environment: str
) -> list[str]:
    """Returns the lines of the changelog page, without underlines and empty lines."""
    status, output = build(package, version, clean, **environment)
    assert status == 0, output
    return [line for line in output.splitlines() if line.strip("*=- ")]


def today(package: Repository, date: str) -> None:
    """Sets the date of what is committed and tagged from now on."""
    package.environment["GIT_COMMITTER_DATE"] = f"{date}T12:00:00+00:00"


@pytest.fixture
def package(repository: Repository) -> Repository:
    """A package that has released all of master as v1.0.0, from v1."""
    for name in ["scripts/release.py", "scripts/changelog.py", "docs/changelog.md"]:
        (repository.path / name).parent.mkdir(exist_ok=True)
        shutil.copy(TEMPLATE / name, repository.path / name)
    (repository.path / ".gitignore").write_text("dist/\n", encoding="utf-8")
    repository.git("add", "--all")
    today(repository, "2026-01-01")
    repository.commit("chore: Add groundwork")
    repository.git("branch", "v1")
    repository.git("tag", "v1.0.0")
    return repository


def test_release(package: Repository) -> None:
    today(package, "2026-01-02")
    package.commit("fix: Close files (#2)")
    package.commit("feat(cli): Add colors (#3)")
    today(package, "2026-01-03")
    package.switch("v1")
    package.merge("master")
    assert page(package, "1.1.0") == [
        "Changelog",
        "v1.1.0",
        "*2026-01-03*",
        "Features",
        "* **cli:** Add colors (#3)",
        "Bug Fixes",
        "* Close files (#2)",
        "v1.0.0",
        "*2026-01-01*",
        "Features",
        "* Start (#1)",
    ]


# Which releases and notes are included


def release(package: Repository, version: str) -> list[str]:
    """Releases what is checked out like the release workflow, and returns the page."""
    # The tag is only created after building.
    lines = page(package, version)
    package.git("tag", "--annotate", f"v{version}", "--message=Release")
    return lines


def assert_same_later(package: Repository, version: str, lines: list[str]) -> None:
    """Checks that a release gets the same page if it is built again, after everything else."""
    package.git("switch", "--quiet", "--detach", f"v{version}")
    assert page(package, version) == lines


START = ["v1.0.0", "*2026-01-01*", "Features", "* Start (#1)"]


def test_cherry_pick_is_listed_once(package: Repository) -> None:
    today(package, "2026-01-02")
    original = package.commit("fix: Close files (#2)")
    package.commit("feat: Add colors (#3)")
    today(package, "2026-01-03")
    package.switch("v1")
    package.cherry_pick(original, "fix: Close files (#4)")
    fix = release(package, "1.0.1")
    expected = ["v1.0.1", "*2026-01-03*", "Bug Fixes", "* Close files (#4)", *START]
    assert fix == ["Changelog", *expected]

    today(package, "2026-01-04")
    package.merge("master")
    feature = release(package, "1.1.0")
    expected = ["v1.1.0", "*2026-01-04*", "Features", "* Add colors (#3)", *expected]
    assert feature == ["Changelog", *expected]

    assert_same_later(package, "1.0.1", fix)
    assert_same_later(package, "1.1.0", feature)


def test_fix_released_after_a_newer_major_version(package: Repository) -> None:
    today(package, "2026-01-02")
    package.commit("feat!: Rename the flag (#2)")
    package.git("switch", "--quiet", "--create", "v2")
    major = release(package, "2.0.0")
    newest = ["v2.0.0", "*2026-01-02*", "Features", "* Rename the flag (#2)"]
    assert major == ["Changelog", *newest, *START]

    package.switch("master")
    today(package, "2026-01-03")
    original = package.commit("fix: Close files (#3)")
    today(package, "2026-01-04")
    package.switch("v1")
    package.cherry_pick(original, "fix: Close files (#4)")
    old = release(package, "1.0.1")
    fix = ["v1.0.1", "*2026-01-04*", "Bug Fixes", "* Close files (#4)"]
    assert old == ["Changelog", *fix, *START]

    today(package, "2026-01-05")
    package.switch("v2")
    package.merge("master")
    new = release(package, "2.0.1")
    assert new == [
        "Changelog",
        *["v2.0.1", "*2026-01-05*", "Bug Fixes", "* Close files (#3)"],
        *newest,
        *fix,
        *START,
    ]

    # Did not exist when v2.0.0 was released.
    assert_same_later(package, "2.0.0", major)
    assert_same_later(package, "1.0.1", old)
    assert_same_later(package, "2.0.1", new)


def test_feature_merged_into_a_major_branch_after_later_releases(package: Repository) -> None:
    package.git("switch", "--quiet", "--create", "feature", "v1")
    today(package, "2026-01-02")
    package.commit("feat: Add colors (#2)")
    today(package, "2026-01-03")
    package.switch("v1")
    package.commit("fix: Close files (#3)")
    fix = release(package, "1.0.1")
    today(package, "2026-01-04")
    package.merge("feature")
    feature = release(package, "1.1.0")
    assert feature == [
        "Changelog",
        *["v1.1.0", "*2026-01-04*", "Features", "* Add colors (#2)"],
        *["v1.0.1", "*2026-01-03*", "Bug Fixes", "* Close files (#3)"],
        *START,
    ]
    assert_same_later(package, "1.0.1", fix)
    assert_same_later(package, "1.1.0", feature)


def test_new_major_branch_from_a_commit_that_is_older_than_the_last_release(
    package: Repository,
) -> None:
    today(package, "2026-01-02")
    original = package.commit("fix: Close files (#2)")
    package.commit("feat!: Rename the flag (#3)")
    today(package, "2026-01-03")
    package.switch("v1")
    package.cherry_pick(original, "fix: Close files (#4)")
    release(package, "1.0.1")
    fix = ["v1.0.1", "*2026-01-03*", "Bug Fixes", "* Close files (#4)"]

    today(package, "2026-01-04")
    package.switch("master")
    major = release(package, "2.0.0")
    newest = ["v2.0.0", "*2026-01-02*", "Features", "* Rename the flag (#3)"]
    assert major == ["Changelog", *newest, *fix, *START]

    today(package, "2026-01-05")
    package.switch("v1")
    package.commit("fix: Lock files (#5)")
    release(package, "1.0.2")
    assert_same_later(package, "2.0.0", major)


def test_other_tags_change_nothing(package: Repository) -> None:
    today(package, "2026-01-02")
    package.commit("fix: Close files (#2)")
    package.commit("fix: Lock files (#3)")
    lines = release(package, "1.0.1")
    package.git("tag", "demo", "HEAD~1")
    assert_same_later(package, "1.0.1", lines)


@pytest.fixture
def adopted(package: Repository) -> Repository:
    """An existing package, which only has the configuration since groundwork was added.

    Its latest release is v1.3.0, and there is a feature that isn't released.
    """
    package.git("switch", "--quiet", "--orphan", "old")
    package.commit("Not conventional")
    package.git("tag", "v1.3.0")
    package.git("switch", "--quiet", "--orphan", "new")
    package.git("reset", "--quiet", "--hard", "v1.3.0")
    package.git("checkout", "master", "--", ".")
    package.git("tag", "--delete", "v1.0.0")
    package.commit("chore: Add groundwork")
    package.commit("feat: Add colors (#2)")
    return package


def test_releases_before_the_release_model_are_left_out(adopted: Repository) -> None:
    assert release(adopted, "1.4.0") == [
        "Changelog",
        *["v1.4.0", "*2026-01-01*", "Features", "* Add colors (#2)"],
    ]


def test_release_without_notes(package: Repository) -> None:
    today(package, "2026-01-02")
    package.commit("chore: Tidy")
    assert page(package, "2.0.0") == [
        "Changelog",
        *["v2.0.0", "*2026-01-02*", "No notable changes."],
        *START,
    ]


# Builds that aren't a release


def test_unreleased(package: Repository) -> None:
    today(package, "2026-01-02")
    package.commit("fix: Close files (#2)")
    assert page(package) == ["Changelog", "Unreleased", "Bug Fixes", "* Close files (#2)", *START]


def test_nothing_unreleased(package: Repository) -> None:
    today(package, "2026-01-02")
    package.commit("chore: Tidy")
    assert page(package) == ["Changelog", "Unreleased", "No notable changes.", *START]


def test_unreleased_before_the_first_release(package: Repository) -> None:
    package.git("tag", "--delete", "v1.0.0")
    assert page(package) == ["Changelog", "Unreleased", "Features", "* Start (#1)"]


def test_unreleased_on_an_older_major_branch(package: Repository) -> None:
    today(package, "2026-01-02")
    package.commit("feat!: Rename the flag (#2)")
    package.git("tag", "v2.0.0")
    today(package, "2026-01-03")
    package.switch("v1")
    package.commit("fix: Close files (#3)")
    assert page(package) == ["Changelog", "Unreleased", "Bug Fixes", "* Close files (#3)", *START]


def test_unreleased_stays_the_same_after_it_is_released(package: Repository) -> None:
    today(package, "2026-01-02")
    package.commit("fix: Close files (#2)")
    before = page(package)
    package.git("tag", "v1.0.1")
    assert page(package) == before


@pytest.mark.parametrize("name", ["cliff.toml", "new.py"])
def test_uncommitted_changes(package: Repository, name: str) -> None:
    with (package.path / name).open("a", encoding="utf-8") as file:
        file.write("# Changed\n")
    package.git("tag", "--delete", "v1.0.0")
    assert page(package) == [
        "Changelog",
        *["Unreleased", "There are also uncommitted changes.", "Features", "* Start (#1)"],
    ]


# Corrections in docs/changelog.md


def write_notes(package: Repository, *versions: str) -> None:
    """Adds a section for each version to the changelog page, with a made-up correction."""
    with (package.path / "docs" / "changelog.md").open("a", encoding="utf-8") as file:
        for version in versions:
            file.write(f"\n## {version}\n\n### Bug Fixes\n\n- Corrected {version}\n")


def corrected(version: str) -> list[str]:
    """Returns the lines of the page for a section from write_notes."""
    return [version, "Bug Fixes", f"* Corrected {version}"]


def test_correction_replaces_the_generated_notes(package: Repository) -> None:
    today(package, "2026-01-02")
    package.commit("fix: Close files (#2)")
    package.git("tag", "v1.0.1")
    package.commit("fix: Lock files (#3)")
    package.git("tag", "v1.0.2")
    write_notes(package, "v1.0.1")
    package.git("add", "--all")
    today(package, "2026-01-03")
    package.commit("docs: Correct the changelog (#4)")
    newest = ["v1.0.2", "*2026-01-02*", "Bug Fixes", "* Lock files (#3)"]
    notes = ["Documentation", "* Correct the changelog (#4)"]
    expected = [*notes, *newest, *corrected("v1.0.1"), *START]
    assert page(package) == ["Changelog", "Unreleased", *expected]
    assert page(package, "1.0.3") == ["Changelog", "v1.0.3", "*2026-01-03*", *expected]


def test_versions_before_the_release_model_are_after_the_generated_ones(
    adopted: Repository,
) -> None:
    # There is no tag for v1.2.0.
    write_notes(adopted, "v1.3.0", "v1.2.0")
    adopted.git("add", "--all")
    adopted.commit("chore: Add older versions to the changelog")
    older = [*corrected("v1.3.0"), *corrected("v1.2.0")]
    feature = ["Features", "* Add colors (#2)"]
    assert page(adopted) == ["Changelog", "Unreleased", *feature, *older]
    lines = release(adopted, "1.4.0")
    assert lines == ["Changelog", "v1.4.0", "*2026-01-01*", *feature, *older]
    assert_same_later(adopted, "1.4.0", lines)


def test_corrections_of_newer_major_versions_are_left_out(package: Repository) -> None:
    today(package, "2026-01-02")
    package.commit("feat!: Rename the flag (#2)")
    package.git("tag", "v2.0.0")
    today(package, "2026-01-03")
    package.switch("v1")
    write_notes(package, "v2.0.0", "v1.0.0")
    package.git("add", "--all")
    package.commit("fix: Close files (#3)")
    fix = ["Bug Fixes", "* Close files (#3)"]
    assert page(package) == ["Changelog", "Unreleased", *fix, *corrected("v1.0.0")]
    expected = ["Changelog", "v1.0.1", "*2026-01-03*", *fix, *corrected("v1.0.0")]
    assert page(package, "1.0.1") == expected


def assert_invalid(package: Repository, *problems: str) -> None:
    """Checks that the documentation can't be built, and that the error has only these problems."""
    status, error = build(package)
    assert status != 0
    lines = [line.strip() for line in error.splitlines()]
    assert [line for line in lines if line.startswith("- ")] == [f"- {text}" for text in problems]


def test_versions_are_ordered_by_number(package: Repository) -> None:
    for version in ["v1.9.0", "v1.10.0"]:
        package.commit("feat: Add colors (#2)")
        package.git("tag", version)
    write_notes(package, "v1.10.0", "v1.9.0")
    assert build(package)[0] == 0
    package.git("checkout", "--", "docs")
    write_notes(package, "v1.9.0", "v1.10.0")
    assert_invalid(package, "v1.10.0 must be above v1.9.0, since it is newer.")


def test_same_version_twice(package: Repository) -> None:
    write_notes(package, "v1.0.0", "v1.0.0")
    assert_invalid(package, "v1.0.0 is there more than once.")


def test_version_that_is_not_released(package: Repository) -> None:
    write_notes(package, "v1.0.1", "v1.0.0")
    assert_invalid(package, "v1.0.1 isn't released, since it has no tag.")


def test_version_that_is_not_released_before_the_first_generated_one(adopted: Repository) -> None:
    write_notes(adopted, "v1.4.0", "v1.3.0")
    assert_invalid(adopted, "v1.4.0 isn't released, since it has no tag.")


def test_version_that_is_not_released_without_any_releases(package: Repository) -> None:
    package.git("tag", "--delete", "v1.0.0")
    write_notes(package, "v1.0.0")
    assert_invalid(package, "v1.0.0 isn't released, since it has no tag.")


def test_heading_that_is_not_a_version(package: Repository) -> None:
    write_notes(package, "1.0.0")
    assert_invalid(package, '"1.0.0" must be written like "## v1.2.3".')


@pytest.mark.parametrize("heading", ["# v9.0.0", "### v9.0.0", "# 9.0.0"])
def test_version_in_a_heading_of_another_level(package: Repository, heading: str) -> None:
    write_notes(package, "v1.0.0")
    with (package.path / "docs" / "changelog.md").open("a", encoding="utf-8") as file:
        file.write(f"\n{heading}\n\nSome text.\n")
    assert_invalid(package, f'"{heading}" must be written like "## v1.2.3".')


def test_all_problems_are_listed(package: Repository) -> None:
    write_notes(package, "v1.0.0", "v3.0.0", "v1.0.0")
    assert_invalid(
        package,
        "v3.0.0 must be above v1.0.0, since it is newer.",
        "v3.0.0 isn't released, since it has no tag.",
        "v1.0.0 is there more than once.",
    )


def test_headings_in_code_are_not_versions(package: Repository) -> None:
    write_notes(package, "v1.0.0")
    with (package.path / "docs" / "changelog.md").open("a", encoding="utf-8") as file:
        file.write("\n```sh\n## v3.0.0\n```\n")
    package.git("add", "--all")
    package.commit("docs: Correct the changelog (#2)")
    assert page(package)[-1].strip() == "## v3.0.0"


# Preparing a correction


def correct(package: Repository, version: str) -> tuple[int, str]:
    """Runs the command that prepares a correction, and returns the exit status and the error."""
    result = subprocess.run(
        [sys.executable, "scripts/changelog.py", version],
        check=False,
        stderr=subprocess.PIPE,
        encoding="utf-8",
        cwd=package.path,
        env=package.environment | {"PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"},
    )
    return result.returncode, result.stderr


def read_file(package: Repository) -> str:
    """Returns docs/changelog.md, with the line endings that it has."""
    return (package.path / "docs" / "changelog.md").read_bytes().decode()


def release_fixes(package: Repository) -> None:
    """Releases v1.0.1, v1.0.2 and v1.0.3, each with a fix."""
    for patch, title in enumerate(["Close files", "Lock files", "Sort files"], start=1):
        today(package, f"2026-01-0{patch + 1}")
        package.commit(f"fix: {title} (#{patch + 1})")
        package.git("tag", f"v1.0.{patch}")


def test_prepared_correction_gives_the_same_page(package: Repository) -> None:
    release_fixes(package)
    package.commit(
        "feat!: Rename the flag (#5)", "BREAKING CHANGE: Use this:\n\n## v9.9.9\n\n--new"
    )
    package.git("tag", "v2.0.0")
    before = read_file(package)
    pages = [build(package, "2.0.1")]
    for version in ["v2.0.0", "v1.0.2"]:
        assert correct(package, version) == (0, "")
        pages.append(build(package, "2.0.1"))
    assert pages[0][0] == 0
    assert pages == [pages[0]] * 3
    assert read_file(package).startswith(before)
    assert read_file(package).endswith("\n\n- Lock files (#3)\n")


LOCK_FILES = "## v1.0.2\n\n_2026-01-03_\n\n### Bug Fixes\n\n- Lock files (#3)\n"


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
@pytest.mark.parametrize(
    ("above", "below"),
    [
        ("# Changelog\n\n", ""),
        ("# Changelog\n\n", "## v1.0.1\n\nOld.\n\n## v1.0.0\n\nOldest.\n"),
        ("# Changelog\n\n## v1.0.3\n\nNew.  \n\n\n", "## v1.0.1\n* Old.\n"),
        ("# Changelog\n\n## v1.0.3\n\n```sh\n## v1.0.0\n```\n\n", ""),
    ],
)
def test_prepared_correction_only_adds_its_section_in_order(
    package: Repository, newline: str, above: str, below: str
) -> None:
    release_fixes(package)
    page = f"{above}{below}" if below else above.removesuffix("\n")
    (package.path / "docs" / "changelog.md").write_bytes(page.replace("\n", newline).encode())
    assert correct(package, "v1.0.2") == (0, "")
    section = f"{LOCK_FILES}\n" if below else LOCK_FILES
    assert read_file(package) == f"{above}{section}{below}".replace("\n", newline)
    assert build(package)[0] == 0


@pytest.mark.parametrize("end", ["", "\n", "\n\n"])
def test_prepared_correction_is_separated_from_what_is_above(package: Repository, end: str) -> None:
    release_fixes(package)
    (package.path / "docs" / "changelog.md").write_bytes(f"# Changelog{end}".encode())
    assert correct(package, "v1.0.2") == (0, "")
    assert read_file(package) == f"# Changelog\n\n{LOCK_FILES}"


def assert_refused(package: Repository, version: str, reason: str) -> None:
    """Checks that a correction can't be prepared, and that nothing is changed."""
    before = read_file(package)
    status, error = correct(package, version)
    assert status != 0
    assert reason in error
    assert "Traceback" not in error
    assert read_file(package) == before


def test_correction_of_a_version_that_is_already_written(package: Repository) -> None:
    write_notes(package, "v1.0.0")
    assert_refused(package, "v1.0.0", "v1.0.0 is already in docs/changelog.md.")


@pytest.mark.parametrize("version", ["v1.0.1", "v0.5.0"])
def test_correction_of_a_version_that_is_not_released(package: Repository, version: str) -> None:
    assert_refused(package, version, f"{version} isn't released, since it has no tag.")


def test_correction_of_a_version_before_the_release_model(adopted: Repository) -> None:
    release(adopted, "1.4.0")
    assert_refused(adopted, "v1.3.0", "v1.3.0 has no generated notes")


@pytest.mark.parametrize("version", ["1.0.0", "v1", "v1.0.0-rc1", "v01.0.0"])
def test_correction_of_something_that_is_not_a_version(package: Repository, version: str) -> None:
    assert_refused(package, version, f'"{version}" must be written like "v1.2.3".')


def test_correction_when_the_written_versions_are_invalid(package: Repository) -> None:
    release_fixes(package)
    write_notes(package, "v1.0.1", "v1.0.3")
    assert_refused(package, "v1.0.2", "v1.0.3 must be above v1.0.1, since it is newer.")


def test_correction_without_the_full_history(package: Repository, tmp_path: Path) -> None:
    clone = tmp_path / "clone"
    package.git("clone", "--quiet", "--depth=1", package.path.as_uri(), str(clone))
    package.path = clone
    assert_refused(package, "v1.0.0", "full Git history")


def test_correction_when_git_cliff_fails(package: Repository) -> None:
    (package.path / "cliff.toml").write_text("invalid", encoding="utf-8")
    assert_refused(package, "v1.0.0", "git-cliff")


# Without the full history


def assert_missing_history(package: Repository) -> None:
    """Checks that there is a note instead of the changelog, and that releases fail."""
    lines = page(package)
    assert lines[0] == "Changelog"
    assert "full Git history" in " ".join(lines)
    assert "Unreleased" not in lines
    assert "v1.0.0" not in lines

    status, error = build(package, "1.0.1")
    assert status != 0
    assert "full Git history" in error


def test_shallow_clone(package: Repository, tmp_path: Path) -> None:
    package.commit("fix: Close files (#2)")
    clone = tmp_path / "clone"
    package.git("clone", "--quiet", "--depth=1", package.path.as_uri(), str(clone))
    package.path = clone
    assert_missing_history(package)


def test_no_commits(package: Repository) -> None:
    package.git("switch", "--quiet", "--orphan", "empty")
    package.git("checkout", "master", "--", ".")
    assert_missing_history(package)


def test_no_repository(package: Repository) -> None:
    (package.path / ".git").rename(package.path / "renamed")
    assert_missing_history(package)


# How it is built


def test_needs_only_git_and_the_development_dependencies(
    package: Repository, tmp_path: Path
) -> None:
    today(package, "2026-01-02")
    package.commit("fix: Close files (#2)")
    expected = page(package, "1.0.1")

    # Not the GitHub CLI, uv or pipx, and git-cliff is next to Python.
    make_programs(tmp_path / "bin", {"git": FORWARD_TO_GIT})
    github: dict[str, Any] = {
        "GITHUB_ACTIONS": "true",
        "GITHUB_REF_NAME": "v7",
        "GITHUB_REPOSITORY": "someone/other",
    }
    assert package.git("remote") == ""
    assert page(package, "1.0.1", PATH=str(tmp_path / "bin"), GIT_CLIFF="") == expected
    assert page(package, "1.0.1", **github) == expected


def test_leaves_no_files(package: Repository) -> None:
    page(package, "1.0.1")
    assert package.git("status", "--porcelain") == ""


def test_error_in_git_cliff(package: Repository) -> None:
    (package.path / "cliff.toml").write_text("invalid", encoding="utf-8")
    status, _ = build(package)
    assert status != 0


def test_page_is_updated_when_only_the_history_changed(package: Repository) -> None:
    today(package, "2026-01-02")
    assert "* Close files (#2)" not in page(package)
    package.commit("fix: Close files (#2)")
    assert "* Close files (#2)" in page(package, clean=False)
