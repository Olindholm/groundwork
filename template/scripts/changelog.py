"""Adds the release notes of all versions to the changelog page of the documentation.

This is an extension of Sphinx, which docs/conf.py enables. It adds them below what is written in
docs/changelog.md, in every build and without creating any files.
"""

import math
import os
import re
import shutil
import subprocess
import sysconfig
from contextlib import chdir
from dataclasses import dataclass
from pathlib import Path

from release import Release, git, parse_version, version_tags
from sphinx.application import Sphinx
from sphinx.environment import BuildEnvironment
from sphinx.errors import ExtensionError

ROOT = Path(__file__).parents[1]
PAGE = "changelog"


def find_git_cliff() -> str | None:
    """Returns the path of the git-cliff that is installed with the development dependencies."""
    # Next to Python, since a virtual environment can be used without activating it.
    directories = [sysconfig.get_path("scripts"), os.environ.get("PATH", "")]
    return shutil.which("git-cliff", path=os.pathsep.join(directories))


@dataclass
class Commit:
    """A commit that is released, or that the documentation is built from."""

    hash: str
    date: str
    time: float
    """When it was released or, if that is unknown, committed."""


def find_commit(name: str) -> Commit:
    """Looks up a commit."""
    hash, date, time = git("log", "-1", "--format=%H %cs %ct", name).split()
    return Commit(hash, date, int(time))


def find_release(tag: str) -> Commit:
    """Looks up the commit of a release."""
    reference = f"refs/tags/{tag}"
    commit = find_commit(reference)
    # The release workflow creates annotated tags, which store when they were created. For others,
    # this is the date of the commit.
    commit.time = int(git("for-each-ref", "--format=%(creatordate:unix)", reference))
    return commit


class History:
    """The releases of a package."""

    def __init__(self) -> None:
        """Finds all releases, from the newest version to the oldest."""
        tags = sorted(version_tags(), key=parse_version, reverse=True)
        self.releases = {tag: find_release(tag) for tag in tags}

    def tags_before(self, commit: Commit, version: str | None) -> list[str]:
        """Returns the releases that existed before a commit was released as a version.

        This stays the same when there are newer releases.
        """
        merged = version_tags("--merged", commit.hash)
        tags = []
        for tag, release in self.releases.items():
            if release.hash == commit.hash:
                # Such as the last v0 and the first v1.
                earlier = version is not None and parse_version(tag) < parse_version(version)
            else:
                earlier = tag in merged or release.time < commit.time
            if earlier:
                tags.append(tag)
        return tags

    def notes(self, major: int, commit: Commit, version: str | None) -> str:
        """Returns the notes of a commit, as they are when a Major Branch releases it."""
        tags = self.tags_before(commit, version)
        text = Release(major, [commit.hash], tags, find_git_cliff()).notes().decode().strip()
        # Below the heading of the version.
        return re.sub("^##", "###", text, flags=re.MULTILINE) or "No notable changes."

    def release_section(self, version: str, commit: Commit) -> str:
        """Returns the section of a release."""
        text = self.notes(parse_version(version)[0], commit, version)
        return f"## {version}\n\n_{commit.date}_\n\n{text}\n"

    def unreleased_section(self, major: int, commit: Commit) -> str:
        """Returns the section of what isn't released yet."""
        changed = "There are also uncommitted changes.\n\n" if git("status", "--porcelain") else ""
        return f"## Unreleased\n\n{changed}{self.notes(major, commit, None)}\n"

    def changelog(self, version: str | None) -> str:
        """Returns the section of what is built, and of all earlier releases."""
        commit = find_commit("HEAD")
        if version:
            # Everything that is released already is earlier, if this isn't released yet.
            commit.time = self.releases[version].time if version in self.releases else math.inf
            sections = [self.release_section(version, commit)]
            earlier = [
                tag
                for tag in self.tags_before(commit, version)
                if parse_version(tag) < parse_version(version)
            ]
        else:
            tags = self.tags_before(commit, None)
            # What an older Major Branch releases next isn't compared to newer major versions.
            merged = version_tags("--merged", commit.hash)
            newest = next((tag for tag in tags if tag in merged), next(iter(tags), "v0.0.0"))
            major = parse_version(newest)[0]
            sections = [self.unreleased_section(major, commit)]
            earlier = [tag for tag in tags if parse_version(tag)[0] <= major]

        sections += [
            self.release_section(tag, self.releases[tag])
            for tag in earlier
            # Older releases are from before the release model was adopted.
            if git("ls-tree", "--name-only", self.releases[tag].hash, "cliff.toml")
        ]
        return "\n".join(sections)


def has_history() -> bool:
    """Returns whether all commits are available."""
    try:
        git("rev-parse", "--verify", "HEAD")
        return git("rev-parse", "--is-shallow-repository") == "false"
    except (OSError, subprocess.CalledProcessError):
        # There is no Git, no repository, or nothing is committed yet.
        return False


def changelog(version: str | None) -> str:
    """Returns the notes of all releases, in Markdown.

    Args:
        version: The release that is being built, such as 1.2.3, or nothing for other builds.
    """
    if has_history():
        return History().changelog(f"v{version}" if version else None)
    if version:
        raise ExtensionError("The changelog of a release needs the full Git history.")
    return "The changelog is missing, since this was built without the full Git history.\n"


def add_changelog(app: Sphinx, name: str, source: list[str]) -> None:
    """Adds the changelog to its page, when Sphinx reads it."""
    if name == PAGE:
        with chdir(ROOT):
            source[0] += "\n" + changelog(app.config.changelog_version)


def find_outdated(
    app: Sphinx, env: BuildEnvironment, added: set[str], changed: set[str], removed: set[str]
) -> list[str]:
    """Returns the page, since the history can change without the file."""
    return [PAGE] if PAGE in env.found_docs else []


def setup(app: Sphinx) -> dict[str, bool]:
    """Registers the extension."""
    app.add_config_value("changelog_version", None, "env", [str])
    app.connect("env-get-outdated", find_outdated)
    app.connect("source-read", add_changelog)
    return {"parallel_read_safe": True, "parallel_write_safe": True}
