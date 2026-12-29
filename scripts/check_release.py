"""Check a release that the owner starts by hand on main, and its tag once it is published."""

import argparse
import json
import os
import re
import subprocess
import time
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION_FORMAT = r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
# GitHub can take a few seconds to list a tag that it has just created.
TAG_WAITS_SECONDS = (1, 2, 4, 8, 0)


def project_version() -> str:
    """Return the version that pyproject.toml declares."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return str(project["project"]["version"])


def gh_api(path: str, *options: str) -> str:
    """Read a GitHub REST path of this repository."""
    command = ["gh", "api", f"repos/{os.environ['GITHUB_REPOSITORY']}/{path}", *options]
    return subprocess.check_output(command, text=True, encoding="utf-8")


def published_tags() -> list[str]:
    """Return the tags of the published releases, newest first, without the drafts."""
    query = ".[] | select(.draft | not) | .tag_name"
    return gh_api("releases?per_page=100", "--paginate", "--jq", query).splitlines()


def tag_target(tag: str) -> str | None:
    """Return the object that a remote tag points to, or None if the tag does not exist."""
    # The answer also has the tags that only start with the same text, such as v1.2.30 for v1.2.3.
    for ref in json.loads(gh_api(f"git/matching-refs/tags/{tag}")):
        if ref["ref"] == f"refs/tags/{tag}":
            return str(ref["object"]["sha"])
    return None


def check() -> str:
    """Require a run on main, the version of the project and a new tag, and return that tag."""
    version = project_version()
    ref = os.environ.get("GITHUB_REF", "")
    if ref != "refs/heads/main":
        raise SystemExit(f"The release must run on main, not on {ref!r}")
    if not re.fullmatch(VERSION_FORMAT, version):
        raise SystemExit(f"The project version, {version!r}, is not like 1.2.3")
    requested = os.environ.get("RELEASE_VERSION", "")
    if requested != version:
        raise SystemExit(f"The version entered, {requested!r}, is not the project one, {version}")
    tag = f"v{version}"
    if tag in published_tags():
        raise SystemExit(f"The release {tag} already exists: create a new version")
    if tag_target(tag) is not None:
        raise SystemExit(f"The tag {tag} already exists: create a new version")
    return tag


def summary(tag: str) -> str:
    """Describe what will be published, so that the owner can still cancel the run."""
    lines = [f"## Release {tag}", "", f"Commit: `{os.environ['GITHUB_SHA']}`", ""]
    published = published_tags()
    if not published:
        return "\n".join([*lines, "It is the first release.", ""])
    command = ["git", "log", "--format=- %s", f"{published[0]}..{os.environ['GITHUB_SHA']}"]
    changes = subprocess.check_output(command, text=True, encoding="utf-8").strip()
    return "\n".join([*lines, f"Changes since {published[0]}:", "", changes or "None.", ""])


def verify_tag(tag: str) -> None:
    """Require that the tag of the published release points to the commit of this run."""
    commit = os.environ["GITHUB_SHA"]
    for wait in TAG_WAITS_SECONDS:
        target = tag_target(tag)
        if target is not None:
            break
        time.sleep(wait)
    if target != commit:
        raise SystemExit(f"The tag {tag} points to {target}, not to {commit}: check the release")


def main(arguments: list[str] | None = None) -> None:
    """Run one of the checks of the release workflow."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=("validate", "recheck", "verify-tag"))
    step = parser.parse_args(arguments).step
    if step == "verify-tag":
        verify_tag(f"v{project_version()}")
        print("OK: the tag points to the commit of this run.")
        return
    tag = check()
    if step == "validate":
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as output:
            output.write(summary(tag))
        with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
            output.write(f"tag={tag}\n")
    print(f"OK: {tag} can be published from {os.environ['GITHUB_SHA']}.")


if __name__ == "__main__":
    main()
