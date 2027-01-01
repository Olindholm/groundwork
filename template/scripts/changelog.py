"""Adds the release notes of all versions to the changelog page of the documentation.

This is an extension of Sphinx, which docs/conf.py enables. It adds them to docs/changelog.md, in
every build and without creating any files. Versions that are written there replace the generated
ones.

It is also a command, which prepares the correction of a release:

  python scripts/changelog.py v1.4.0

This adds the generated notes of that version to docs/changelog.md, for you to edit. It changes
nothing and says why if the version is already there, isn't released, or has no generated notes.

It needs the full history, all tags, and the development dependencies, but not GitHub.
"""

import argparse
import io
import math
import os
import re
import shutil
import subprocess
import sys
import sysconfig
from contextlib import chdir
from dataclasses import dataclass
from pathlib import Path

# Both are dependencies of myst-parser, which reads the page.
from markdown_it import MarkdownIt
from mdit_py_plugins.front_matter import front_matter_plugin
from release import Release, git, parse_version, version_tags
from sphinx.application import Sphinx
from sphinx.environment import BuildEnvironment
from sphinx.errors import ExtensionError

ROOT = Path(__file__).parents[1]
PAGE = "changelog"
# Without leading zeros, so that each version can only be written in one way.
VERSION_PATTERN = r"v(0|[1-9][0-9]*)(\.(0|[1-9][0-9]*)){2}"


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


def find_headings(page: str) -> list[tuple[int, str]]:
    """Returns the versions that are written in the changelog page, each after its line number.

    A version in a heading of another level is returned with its number signs, and isn't valid.
    """
    lines = page.split("\n")
    # Finds only real headings, and not for example those in code blocks.
    tokens = MarkdownIt().use(front_matter_plugin).parse(page)
    headings = []
    for index, token in enumerate(tokens):
        if token.type == "heading_open" and token.level == 0 and token.map:
            start = token.map[0]
            text = tokens[index + 1].content
            if token.tag == "h2":
                headings.append((start, text))
            elif re.match(r"v?[0-9]+\.[0-9]+\.[0-9]+", text):
                headings.append((start, lines[start].strip()))
    return headings


def split_page(page: str) -> tuple[str, list[tuple[str, str]]]:
    """Returns what is above the versions in the changelog page, and the section of each version."""
    lines = page.split("\n")
    headings = find_headings(page)
    # Each section ends where the next one starts.
    starts = [start for start, _ in headings] + [len(lines)]
    sections = [
        (version, "\n".join(lines[start:end]).strip() + "\n")
        for (start, version), end in zip(headings, starts[1:], strict=True)
    ]
    return "\n".join(lines[: starts[0]]).strip() + "\n", sections


class History:
    """The releases of a package."""

    def __init__(self, sections: list[tuple[str, str]]) -> None:
        """Finds all releases, from the newest version to the oldest.

        Args:
            sections: The versions that are written in the changelog page, with their sections.
        """
        tags = sorted(version_tags(), key=parse_version, reverse=True)
        self.releases = {tag: find_release(tag) for tag in tags}
        # Older releases are from before the release model was adopted.
        self.generated = [
            tag
            for tag, release in self.releases.items()
            if git("ls-tree", "--name-only", release.hash, "cliff.toml")
        ]
        if problems := self.find_problems([heading for heading, _ in sections]):
            lines = ["The versions in docs/changelog.md must be corrected:", *problems]
            raise ExtensionError("\n- ".join(lines))
        self.written = dict(sections)

    def is_released(self, version: str) -> bool:
        """Returns whether a version has a tag, or is so old that it can't be a future release."""
        if version in self.releases:
            return True
        # Nothing may be generated yet, but everything from now on is newer than the newest tag.
        tags = self.generated[-1:] or list(self.releases)[:1]
        return any(parse_version(version) < parse_version(tag) for tag in tags)

    def find_problems(self, headings: list[str]) -> list[str]:
        """Returns what is wrong with the versions that are written in the changelog page."""
        versions = [heading for heading in headings if re.fullmatch(VERSION_PATTERN, heading)]
        problems = [
            f'"{heading}" must be written like "## v1.2.3".'
            for heading in headings
            if heading not in versions
        ]
        for index, version in enumerate(versions):
            if version in versions[:index]:
                problems.append(f"{version} is there more than once.")
                continue
            above = versions[index - 1] if index else None
            if above and parse_version(version) > parse_version(above):
                problems.append(f"{version} must be above {above}, since it is newer.")
            if not self.is_released(version):
                problems.append(f"{version} isn't released, since it has no tag.")
        return problems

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

    def section_to_correct(self, version: str) -> str:
        """Returns the generated section of a release, if it can be added to the changelog page."""
        if version in self.written:
            raise ExtensionError(f"{version} is already in docs/changelog.md.")
        if version not in self.releases:
            raise ExtensionError(f"{version} isn't released, since it has no tag.")
        if version not in self.generated:
            reason = "since it is from before the package used groundwork"
            raise ExtensionError(f"{version} has no generated notes, {reason}.")
        return self.release_section(version, self.releases[version])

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
        tags = self.tags_before(commit, version)
        # Versions that are only written, and not generated, are from before the release model.
        earlier = [tag for tag in self.generated if tag in tags]
        earlier += [tag for tag in self.written if tag not in self.generated]
        earlier.sort(key=parse_version, reverse=True)

        if version:
            sections = [self.release_section(version, commit)]
            earlier = [tag for tag in earlier if parse_version(tag) < parse_version(version)]
        else:
            # What an older Major Branch releases next isn't compared to newer major versions.
            merged = version_tags("--merged", commit.hash)
            newest = next((tag for tag in tags if tag in merged), next(iter(tags), "v0.0.0"))
            major = parse_version(newest)[0]
            sections = [self.unreleased_section(major, commit)]
            earlier = [tag for tag in earlier if parse_version(tag)[0] <= major]

        sections += [
            self.written.get(tag) or self.release_section(tag, self.releases[tag])
            for tag in earlier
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


def changelog(version: str | None, page: str) -> str:
    """Returns the changelog page with the notes of all releases, in Markdown.

    Args:
        version: The release that is being built, such as 1.2.3, or nothing for other builds.
        page: What is written in the page.
    """
    introduction, sections = split_page(page)
    if has_history():
        text = History(sections).changelog(f"v{version}" if version else None)
    elif version:
        raise ExtensionError("The changelog of a release needs the full Git history.")
    else:
        text = "The changelog is missing, since this was built without the full Git history.\n"
    return f"{introduction}\n{text}"


def add_section(page: str, version: str, section: str) -> str:
    """Returns the changelog page with the section of a version, above all older versions.

    Everything else stays the same, also the line endings.
    """
    lines = io.StringIO(page, newline="").readlines()
    newline = "\r\n" if "\r\n" in page else "\n"
    older = (
        start
        for start, heading in find_headings(page)
        if parse_version(heading) < parse_version(version)
    )
    start = next(older, len(lines))
    above, below = "".join(lines[:start]), "".join(lines[start:])
    if above and not above.endswith(("\n", "\r")):
        above += newline
    if above and lines[start - 1].strip():
        above += newline
    # Commit messages can have other line endings.
    section = re.sub(r"\r\n?|\n", newline, section)
    return f"{above}{section}{newline if below else ''}{below}"


def prepare_correction(version: str) -> None:
    """Adds the generated notes of a release to the file of the changelog page."""
    path = Path("docs", f"{PAGE}.md")
    with path.open(encoding="utf-8", newline="") as file:
        page = file.read()
    if not has_history():
        raise ExtensionError("A correction needs the full Git history.")
    section = History(split_page(page)[1]).section_to_correct(version)
    corrected = add_section(page, version, section)
    with path.open("w", encoding="utf-8", newline="") as file:
        file.write(corrected)


def add_changelog(app: Sphinx, name: str, source: list[str]) -> None:
    """Adds the changelog to its page, when Sphinx reads it."""
    if name == PAGE:
        with chdir(ROOT):
            source[0] = changelog(app.config.changelog_version, source[0])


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


def version_argument(text: str) -> str:
    """Returns a version that is given to the command."""
    if not re.fullmatch(VERSION_PATTERN, text):
        raise argparse.ArgumentTypeError(f'"{text}" must be written like "v1.2.3".')
    return text


def main() -> int:
    """Runs the command, and returns the exit status."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("version", type=version_argument, help="such as v1.4.0")
    arguments = parser.parse_args()
    try:
        with chdir(ROOT):
            prepare_correction(arguments.version)
    except (ExtensionError, OSError, subprocess.CalledProcessError) as error:
        # Git and git-cliff print the details themselves.
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
