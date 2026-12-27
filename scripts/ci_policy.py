# engineering-standards ci_policy v1.3.0
# Copied verbatim: do not edit. Project settings live in .github/ci-policy.toml.
"""Plan which CI jobs a change needs and evaluate the final result.

``plan`` classifies the changed paths and writes the ``full``, ``heavy`` and ``openspec``
outputs. A push to a branch never needs the ``heavy`` jobs: its pull request already ran them.
``result`` checks that every job required by that plan succeeded. Any doubt (unknown path,
missing history, invalid configuration) requires full validation. Standard library only.
"""

import argparse
import json
import os
import re
import subprocess
import tomllib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

CONFIG = Path(".github/ci-policy.toml")
DETECTION_JOB = "changes"
FLAGS = ("full", "heavy", "openspec")
PLANS = frozenset({"always", *FLAGS})

OPENSPEC_CONTRACT_FILES = frozenset(
    {
        "openspec/config.yaml",
        "openspec/schemas/platform-minimal/schema.yaml",
        "openspec/schemas/platform-minimal/templates/proposal.md",
        "openspec/schemas/platform-minimal/templates/specs/spec.md",
    }
)
OPENSPEC_DOCUMENT = re.compile(
    r"openspec/(?:specs/[^/]+/spec\.md|changes/(?:archive/)?[^/]+/"
    r"(?:proposal\.md|design\.md|tasks\.md|\.openspec\.yaml|specs/[^/]+/spec\.md))"
)


@dataclass(frozen=True)
class Policy:
    """Project settings: documentation-only paths and the plan that requires each job."""

    documentation: frozenset[str]
    jobs: dict[str, str]


def parse_policy(text: str) -> Policy:
    """Parse and validate the project settings.

    Raises:
        ValueError: If a key, path, job or plan is not valid.
    """
    document = tomllib.loads(text)
    if set(document) != {"documentation", "jobs"}:
        raise ValueError("Expected exactly the keys 'documentation' and 'jobs'")
    documentation, jobs = document["documentation"], document["jobs"]
    if not isinstance(documentation, list) or not isinstance(jobs, dict) or not jobs:
        raise ValueError("'documentation' must be a list and 'jobs' a non-empty table")
    for path in documentation:
        if (
            not isinstance(path, str)
            or not path.endswith(".md")
            or PurePosixPath(path).as_posix() != path
            or path.startswith(("/", "openspec/", ".github/"))
            or ".." in path.split("/")
            or any(character in path for character in "*?[\\")
        ):
            raise ValueError(f"Not an exact Markdown path: {path!r}")
    for job, required_by in jobs.items():
        if job == DETECTION_JOB or required_by not in PLANS:
            raise ValueError(f"Invalid job or plan: {job!r} = {required_by!r}")
    return Policy(frozenset(documentation), jobs)


def load_policy() -> Policy:
    """Read the project settings from the repository root."""
    return parse_policy(CONFIG.read_text(encoding="utf-8"))


def outputs(*, full: bool, openspec: bool) -> dict[str, str]:
    """Return the plan as GitHub Actions outputs. Full validation includes all the others."""
    return {
        "full": str(full).lower(),
        "heavy": str(full).lower(),
        "openspec": str(full or openspec).lower(),
    }


def classify(paths: list[str], documentation: frozenset[str]) -> dict[str, str]:
    """Return the plan for the changed paths. No paths at all requires full validation."""
    full = not paths
    openspec = False
    for path in paths:
        if path.startswith("openspec/"):
            openspec = True
            if path not in OPENSPEC_CONTRACT_FILES and not OPENSPEC_DOCUMENT.fullmatch(path):
                full = True
        elif path not in documentation:
            full = True
    return outputs(full=full, openspec=openspec)


def git(*args: str) -> bytes:
    """Run Git and return its standard output."""
    return subprocess.check_output(["git", *args], stderr=subprocess.PIPE)


def changed_paths(event: dict[str, Any], event_name: str) -> list[str]:
    """List the added, modified and deleted paths of a pull request or push.

    Raises:
        ValueError: If the event or the local history is not complete.
    """
    if git("rev-parse", "--is-shallow-repository").strip() != b"false":
        raise ValueError("Incomplete Git history")
    if event_name == "pull_request":
        base = event["pull_request"]["base"]["sha"]
        head = event["pull_request"]["head"]["sha"]
    elif event_name == "push":
        base, head = event["before"], event["after"]
    else:
        raise ValueError("Unclassified event")
    for revision in (base, head):
        if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}", revision):
            raise ValueError("Invalid revision")
        git("cat-file", "-e", f"{revision}^{{commit}}")
    if event_name == "pull_request":
        base = git("merge-base", base, head).decode("ascii").strip()
    # Without rename detection a rename is a deletion plus an addition: both names count.
    raw = git("diff", "--no-ext-diff", "--no-renames", "--name-only", "-z", base, head, "--")
    return [path.decode("utf-8", errors="strict") for path in raw.split(b"\0") if path]


def plan(event: dict[str, Any], event_name: str, *, reusable: bool) -> dict[str, str]:
    """Return the plan for an event. Only pull requests and branch pushes can skip jobs."""
    everything = outputs(full=True, openspec=True)
    if (
        reusable
        or event_name not in {"pull_request", "push"}
        or event.get("ref", "").startswith("refs/tags/")
    ):
        return everything
    try:
        flags = classify(changed_paths(event, event_name), load_policy().documentation)
    except (KeyError, OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"Change detection unavailable ({type(error).__name__}); requiring full CI.")
        return everything
    if event_name == "push":
        flags["heavy"] = "false"
    return flags


def evaluate(needs: dict[str, Any], jobs: dict[str, str]) -> list[str]:
    """Return the problems in the ``needs`` context; an empty list means success."""
    errors = []
    if set(needs) != {DETECTION_JOB, *jobs}:
        errors.append("The jobs in 'needs' and in the CI policy differ")
    detection = needs.get(DETECTION_JOB, {})
    detected = detection.get("result") == "success"
    if not detected:
        errors.append("The change detection job did not succeed")
    flags = detection.get("outputs", {})
    for flag in FLAGS:
        if flags.get(flag) not in {"true", "false"}:
            errors.append(f"Missing or invalid plan: {flag}")
    if flags.get("full") == "true" and flags.get("openspec") != "true":
        errors.append("Full validation must include OpenSpec")
    if flags.get("heavy") == "true" and flags.get("full") != "true":
        errors.append("Heavy jobs are part of full validation")
    for job, required_by in jobs.items():
        required = not detected or required_by == "always" or flags.get(required_by) != "false"
        result = needs.get(job, {}).get("result")
        if result != "success" and (required or result != "skipped"):
            errors.append(f"{job}: {result!r}; required={required}")
    return errors


def main() -> None:
    """Run the ``plan`` or ``result`` command inside GitHub Actions."""
    parser = argparse.ArgumentParser(description="Plan CI jobs or evaluate their results.")
    parser.add_argument("command", choices=("plan", "result"))
    if parser.parse_args().command == "result":
        errors = evaluate(json.loads(os.environ["CI_NEEDS"]), load_policy().jobs)
        if errors:
            raise SystemExit("\n".join(errors))
        print("All required jobs succeeded; skipped jobs match the plan.")
        return
    try:
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
        flags = plan(
            event,
            os.environ["GITHUB_EVENT_NAME"],
            reusable=os.environ.get("CI_REUSABLE") == "true",
        )
    except (KeyError, OSError, ValueError) as error:
        print(f"Cannot read the event ({type(error).__name__}); requiring full CI.")
        flags = outputs(full=True, openspec=True)
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as stream:
        stream.writelines(f"{key}={value}\n" for key, value in flags.items())
    print(json.dumps(flags))


if __name__ == "__main__":
    main()
