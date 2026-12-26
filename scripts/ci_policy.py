"""Conservative change planning and stable CI aggregation; standard library only."""

import argparse
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any

# These files are not distributed or executable. Unknown paths and all policy,
# security, licensing, shipped usage, tests, manifests and workflows require full CI.
DOCS_ONLY = frozenset(
    {
        "docs/status.md",
        "docs/vision-and-scope.md",
        "docs/roadmap.md",
        "docs/ux-validation.md",
    }
)


def classify(paths: list[str], *, force_full: bool = False) -> dict[str, str]:
    """Return the plan for the changed paths. Any doubt requires full validation."""
    full = force_full or not paths or any(path not in DOCS_ONLY for path in paths)
    return {"full": str(full).lower()}


def git(*arguments: str) -> bytes:
    """Run Git and return its standard output."""
    return subprocess.check_output(
        ["git", *arguments],
        stderr=subprocess.PIPE,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def changed_paths(event: dict[str, Any], event_name: str) -> list[str]:
    """List the paths changed by a pull request or push.

    Raises:
        ValueError: If the event or the local history is not complete.
    """
    if git("rev-parse", "--is-shallow-repository").strip() != b"false":
        raise ValueError("Incomplete history")
    if event_name == "pull_request":
        base, head = event["pull_request"]["base"]["sha"], event["pull_request"]["head"]["sha"]
    elif event_name == "push":
        base, head = event["before"], event["after"]
    else:
        raise ValueError("Unknown event")
    for revision in (base, head):
        if not isinstance(revision, str) or re.fullmatch(r"[0-9a-f]{40}", revision) is None:
            raise ValueError("Invalid revision")
        git("cat-file", "-e", revision + "^{commit}")
    if event_name == "pull_request":
        base = git("merge-base", base, head).decode("ascii").strip()
    # A rename is deletion + addition so BOTH names participate in classification.
    raw = git("diff", "--no-ext-diff", "--no-renames", "--name-only", "-z", base, head, "--")
    return [p.decode("utf-8", errors="strict") for p in raw.split(b"\0") if p]


def plan(event: dict[str, Any], event_name: str, reusable: bool = False) -> dict[str, str]:
    """Return the plan for an event. Only pull requests and branch pushes can skip jobs."""
    if (
        reusable
        or event_name not in ("pull_request", "push")
        or event.get("ref", "").startswith("refs/tags/")
    ):
        return classify([], force_full=True)
    try:
        return classify(changed_paths(event, event_name))
    except (ValueError, KeyError, UnicodeError, subprocess.SubprocessError):
        return classify([], force_full=True)


def evaluate(needs: dict[str, Any]) -> list[str]:
    """Return the problems in the ``needs`` context; an empty list means success."""
    errors = []
    if set(needs) != {"changes", "test", "workflows", "openspec", "windows"}:
        errors.append("The aggregate dependency graph does not match the validation policy.")
    changes = needs.get("changes", {})
    full = changes.get("outputs", {}).get("full")
    if changes.get("result") != "success" or full not in ("true", "false"):
        errors.append("A successful explicit validation plan is required.")
    for job in ("test", "workflows", "openspec", "windows"):
        allowed = (
            {"success", "skipped"}
            if job == "windows" and full == "false" and changes.get("result") == "success"
            else {"success"}
        )
        if needs.get(job, {}).get("result") not in allowed:
            errors.append("Required CI job did not succeed: " + job)
    windows = needs.get("windows", {})
    if windows.get("result") == "success":
        for name in ("onefile_id", "portable_id"):
            if not re.fullmatch(r"[1-9][0-9]*", str(windows.get("outputs", {}).get(name, ""))):
                errors.append("Missing tested artifact identity: " + name)
    return errors


def main() -> None:
    """Run the ``plan`` or ``result`` command inside GitHub Actions."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "result"))
    args = parser.parse_args()
    if args.command == "result":
        errors = evaluate(json.loads(os.environ["CI_NEEDS"]))
        if errors:
            raise SystemExit("\n".join(errors))
        print("CI result: every planned validation succeeded; skips are explicitly permitted.")
    else:
        try:
            event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
            result = plan(
                event, os.environ["GITHUB_EVENT_NAME"], os.environ.get("CI_REUSABLE") == "true"
            )
        except (OSError, KeyError, ValueError):
            result = classify([], force_full=True)
        with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
            output.write("full=" + result["full"] + "\n")
        print(json.dumps(result))


if __name__ == "__main__":
    main()
