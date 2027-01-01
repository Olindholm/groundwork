"""Decides what a Major Branch releases, from the commits that it hasn't released yet.

What would be released if master was merged into v1:

  python scripts/release.py version v1 origin/v1 origin/master
  python scripts/release.py notes v1 origin/v1 origin/master
  python scripts/release.py check v1 origin/v1 origin/master

version  Prints the next tag, or nothing if there is nothing to release.
notes    Prints the release notes.
check    Fails if there are breaking changes that the Major Branch can't release, and lists them.

Without commits, it uses the one that is checked out. Several are treated as if they were merged.
Nothing is changed or released. The exit status is 0 if it succeeds, and otherwise 1 or 2.

Run it from the root of the repository, with the full history and all tags. It needs Git, and uv or
pipx to run git-cliff. To run git-cliff in another way, set GIT_CLIFF to the command.
"""

import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
from typing import Any

GIT_CLIFF_VERSION = "2.14.2"


def git(*arguments: str) -> str:
    """Returns what Git prints."""
    # Git needs an identity to create a merge, and CI has none.
    identity = {
        "GIT_AUTHOR_NAME": "release",
        "GIT_AUTHOR_EMAIL": "release@localhost",
        "GIT_COMMITTER_NAME": "release",
        "GIT_COMMITTER_EMAIL": "release@localhost",
    }
    return subprocess.run(
        ["git", *arguments],
        check=True,
        stdout=subprocess.PIPE,
        encoding="utf-8",
        errors="replace",  # Old commits can have any encoding.
        env=os.environ | identity,
    ).stdout.strip()


def origins(messages: str) -> set[str]:
    """Returns the commits that messages say they were copied from.

    These lines are written by cherry-pick.sh and git cherry-pick -x.
    """
    pattern = r"^\(cherry picked from commit ([0-9a-f]{40})\)$"
    return set(re.findall(pattern, messages, re.MULTILINE))


def version_tags(*options: str) -> list[str]:
    """Returns the tags of releases, such as v1.2.3, that git tag lists with these options."""
    pattern = r"^v[0-9]+\.[0-9]+\.[0-9]+$"
    return re.findall(pattern, git("tag", "--list", *options), re.MULTILINE)


def parse_version(tag: str) -> tuple[int, int, int]:
    """Returns the numbers of a tag such as v1.2.3."""
    major, minor, patch = tag.removeprefix("v").split(".")
    return int(major), int(minor), int(patch)


class Release:
    """The next release of a major version, with the changes in some commits."""

    def __init__(
        self,
        major: int,
        commits: list[str],
        tags: list[str] | None = None,
        git_cliff_path: str | None = None,
    ) -> None:
        """Finds the changes that aren't released yet.

        Args:
            major: The major version.
            commits: What to release.
            tags: The releases that exist, if not all that have a tag.
            git_cliff_path: The git-cliff to run, instead of GIT_CLIFF, uv or pipx.
        """
        self.major = major
        self.git_cliff_path = git_cliff_path

        # The latest release of this major version or, before its first one, of the versions before
        # it.
        tags = version_tags() if tags is None else tags
        earlier = [tag for tag in tags if parse_version(tag)[0] <= major]
        self.latest = max(earlier, key=parse_version, default=None)

        # The commits to release may not contain the latest release, for example when they are on
        # master. A merge that is not on any branch lets git-cliff see them together.
        names = [self.latest, *commits] if self.latest else commits
        parents = [git("rev-parse", "--verify", f"{name}^{{commit}}") for name in names]
        options = [option for parent in dict.fromkeys(parents) for option in ("-p", parent)]
        merge = git(
            "commit-tree", f"{commits[0]}^{{tree}}", *options, "-m", "Merge unreleased commits"
        )
        self.range = f"{self.latest}..{merge}" if self.latest else merge

        entries = git("log", "-z", "--format=%H%n%B", self.range).split("\0")
        messages = {commit: text for commit, _, text in (e.partition("\n") for e in entries)}

        # Leave out the originals of commits that were cherry-picked, since the copy is what gets
        # listed. Only those in the range, since Windows limits the length of commands.
        self.skipped = origins(git("log", "--format=%B", merge)) & messages.keys()

        # Leave out copies of what is already released, such as a fix that was made on this Major
        # Branch and then copied to master.
        if self.latest:
            released = set(git("rev-list", self.latest).splitlines())
            released |= origins(git("log", "--format=%B", self.latest))
            self.skipped |= {
                commit for commit, message in messages.items() if origins(message) & released
            }

    def git_cliff(self, *arguments: str) -> bytes:
        """Returns what git-cliff prints about the changes."""
        if self.git_cliff_path:
            command = [self.git_cliff_path]
        else:
            # GitHub's runners have pipx, but not uv, which is faster.
            command = (
                os.environ.get("GIT_CLIFF")
                or (
                    f"uvx git-cliff@{GIT_CLIFF_VERSION}"
                    if shutil.which("uvx")
                    else f"pipx run git-cliff=={GIT_CLIFF_VERSION}"
                )
            ).split()
        skip = [option for commit in sorted(self.skipped) for option in ("--skip-commit", commit)]
        # Otherwise it starts new notes at each tag, also those that aren't of releases.
        options = ["--config", "cliff.toml", "--ignore-tags", ".*", *skip, *arguments]
        return subprocess.run(
            [*command, *options, self.range],
            check=True,
            stdout=subprocess.PIPE,
            env=os.environ | {"RUST_LOG": "error"},
        ).stdout

    def changes(self) -> list[dict[str, Any]]:
        """Returns the commits to list, as git-cliff describes them."""
        releases = json.loads(self.git_cliff("--context"))
        return [commit for release in releases for commit in release["commits"]]

    def notes(self) -> bytes:
        """Returns the release notes, exactly as git-cliff prints them."""
        return self.git_cliff()

    def version(self) -> str | None:
        """Returns the next tag, or nothing if there is nothing to release."""
        major, minor, patch = parse_version(self.latest) if self.latest else (None, 0, 0)
        if major != self.major:
            # The first release of a Major Branch is the reason that it was created.
            return "v0.1.0" if self.major == 0 else f"v{self.major}.0.0"

        changes = self.changes()
        if any(change["breaking"] for change in changes):
            return f"v0.{minor + 1}.0" if major == 0 else f"v{major + 1}.0.0"
        if any(change["group"].endswith("Features") for change in changes):
            return f"v{major}.{minor + 1}.0"
        if changes:
            return f"v{major}.{minor}.{patch + 1}"
        return None

    def check(self) -> str | None:
        """Returns why this can't be released, if so."""
        version = self.version()
        if version is None or parse_version(version)[0] == self.major:
            return None
        branch = version.split(".")[0]
        lines = [f"Can't be released from v{self.major}, because of these breaking changes:"]
        lines += [f"- {change['message']}" for change in self.changes() if change["breaking"]]
        workflow = 'Run the workflow "New Major Branch"'
        return "\n".join([*lines, f"{workflow} to release them as {version} from {branch}."])


def major_branch(name: str) -> int:
    """Returns the major version of a Major Branch."""
    if not re.fullmatch(r"v(0|[1-9][0-9]*)", name):
        raise argparse.ArgumentTypeError(f"Not a Major Branch: {name}")
    return int(name.removeprefix("v"))


def main() -> int:
    """Runs a command, and returns the exit status."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("command", choices=["version", "notes", "check"])
    parser.add_argument("branch", type=major_branch, help="such as v1")
    parser.add_argument("commits", nargs="*", default=["HEAD"], metavar="COMMIT")
    arguments = parser.parse_args()

    # Windows uses other encodings by default, which don't have all characters.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")

    try:
        release = Release(arguments.branch, arguments.commits)
        if arguments.command == "notes":
            sys.stdout.buffer.write(release.notes())
        elif arguments.command == "version":
            if version := release.version():
                print(version)
        elif problem := release.check():
            print(problem)
            return 1
    except (OSError, subprocess.CalledProcessError) as error:
        # Git and git-cliff print the details themselves.
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
