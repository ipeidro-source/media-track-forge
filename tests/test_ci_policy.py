# engineering-standards ci_policy v1.3.0
# Copied verbatim: do not edit.
"""Tests for scripts/ci_policy.py, runnable with unittest or pytest."""

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/ci_policy.py"
SPEC = importlib.util.spec_from_file_location("ci_policy", SCRIPT)
assert SPEC and SPEC.loader
ci_policy = importlib.util.module_from_spec(SPEC)
sys.modules["ci_policy"] = ci_policy
SPEC.loader.exec_module(ci_policy)

DOCS = frozenset({"README.md", "docs/status.md"})
JOBS = {"workflows": "always", "openspec": "openspec", "test": "full", "build": "heavy"}
FULL = {"full": "true", "heavy": "true", "openspec": "true"}


def needs(full: str, openspec: str, heavy: str | None = None) -> dict[str, Any]:
    """Return a successful ``needs`` context for a plan. ``heavy`` defaults to ``full``."""
    heavy = heavy or full
    flags = {"full": full, "heavy": heavy, "openspec": openspec}
    return {
        "changes": {"result": "success", "outputs": flags},
        "workflows": {"result": "success"},
        "openspec": {"result": "success" if openspec == "true" else "skipped"},
        "test": {"result": "success" if full == "true" else "skipped"},
        "build": {"result": "success" if heavy == "true" else "skipped"},
    }


class PolicyFileTests(unittest.TestCase):
    """Validation of .github/ci-policy.toml."""

    def test_valid_policy(self) -> None:
        policy = ci_policy.parse_policy(
            'documentation = ["README.md"]\n[jobs]\ntest = "full"\nworkflows = "always"\n'
        )
        self.assertEqual(policy.documentation, {"README.md"})
        self.assertEqual(policy.jobs, {"test": "full", "workflows": "always"})

    def test_invalid_policies(self) -> None:
        paths = ["docs/*.md", "../README.md", "/README.md", "src/app.py", "./README.md"]
        paths += ["openspec/README.md", ".github/README.md", "docs/a/../b.md"]
        cases = [f'documentation = ["{path}"]\n[jobs]\ntest = "full"\n' for path in paths]
        cases += [
            "",
            "documentation = []\n",
            "documentation = []\n[jobs]\n",
            "documentation = [1]\n[jobs]\ntest = 'full'\n",
            "documentation = 'README.md'\n[jobs]\ntest = 'full'\n",
            "documentation = []\n[jobs]\ntest = 'sometimes'\n",
            "documentation = []\n[jobs]\nchanges = 'full'\n",
            "documentation = []\nextra = 1\n[jobs]\ntest = 'full'\n",
            "not toml",
        ]
        for text in cases:
            with self.subTest(text=text), self.assertRaises(ValueError):
                ci_policy.parse_policy(text)


class ClassificationTests(unittest.TestCase):
    """Plan chosen for each kind of path."""

    def test_change_classes(self) -> None:
        change = "openspec/changes/example"
        cases: list[tuple[list[str], bool, bool]] = [
            (["README.md", "docs/status.md"], False, False),
            (["openspec/specs/example/spec.md"], False, True),
            (["openspec/config.yaml"], False, True),
            (["openspec/schemas/platform-minimal/schema.yaml"], False, True),
            ([f"{change}/proposal.md", f"{change}/design.md"], False, True),
            ([f"{change}/tasks.md", f"{change}/.openspec.yaml"], False, True),
            ([f"{change}/specs/example/spec.md"], False, True),
            (["openspec/changes/archive/2026-01-01-example/proposal.md"], False, True),
            (["README.md", "openspec/specs/example/spec.md"], False, True),
            (["openspec/unknown.py"], True, True),
            (["openspec/specs/example/unknown.md"], True, True),
            (["new-doc.md"], True, True),
            (["src/example.py", "README.md"], True, True),
            ([".github/ci-policy.toml"], True, True),
            ([".github/workflows/ci.yml"], True, True),
            ([], True, True),
        ]
        for paths, full, openspec in cases:
            with self.subTest(paths=paths):
                expected = {
                    "full": str(full).lower(),
                    "heavy": str(full).lower(),
                    "openspec": str(openspec).lower(),
                }
                self.assertEqual(ci_policy.classify(paths, DOCS), expected)

    def test_only_a_push_to_a_branch_omits_the_heavy_jobs(self) -> None:
        with (
            patch.object(ci_policy, "changed_paths", return_value=["src/example.py"]),
            patch.object(ci_policy, "load_policy", return_value=ci_policy.Policy(DOCS, JOBS)),
        ):
            branch = {"ref": "refs/heads/main"}
            push = ci_policy.plan(branch, "push", reusable=False)
            self.assertEqual(push, FULL | {"heavy": "false"})
            self.assertEqual(ci_policy.plan({}, "pull_request", reusable=False), FULL)
            self.assertEqual(ci_policy.plan(branch, "push", reusable=True), FULL)

    def test_other_events_require_full_ci(self) -> None:
        events: list[tuple[dict[str, Any], str, bool]] = [
            ({}, "workflow_dispatch", False),
            ({"ref": "refs/tags/v1.0.0"}, "push", False),
            ({}, "merge_group", False),
            ({}, "pull_request", True),
            ({}, "push", True),
        ]
        for event, name, reusable in events:
            with self.subTest(name=name, reusable=reusable):
                self.assertEqual(ci_policy.plan(event, name, reusable=reusable), FULL)

    def test_detection_errors_require_full_ci(self) -> None:
        for error in (ValueError(), KeyError(), subprocess.CalledProcessError(1, "git")):
            with (
                self.subTest(error=error),
                patch.object(ci_policy, "changed_paths", side_effect=error),
            ):
                self.assertEqual(ci_policy.plan({}, "push", reusable=False), FULL)

    def test_missing_policy_requires_full_ci(self) -> None:
        with (
            patch.object(ci_policy, "changed_paths", return_value=["README.md"]),
            patch.object(ci_policy, "CONFIG", Path("missing/ci-policy.toml")),
        ):
            self.assertEqual(ci_policy.plan({}, "push", reusable=False), FULL)


class ResultTests(unittest.TestCase):
    """Final gate."""

    def test_expected_results_pass(self) -> None:
        for full, openspec in (("false", "false"), ("false", "true"), ("true", "true")):
            self.assertEqual(ci_policy.evaluate(needs(full, openspec), JOBS), [])
        self.assertEqual(ci_policy.evaluate(needs("true", "true", heavy="false"), JOBS), [])

    def test_required_job_must_succeed(self) -> None:
        for job in ("changes", *JOBS):
            for result in ("failure", "cancelled", "skipped", None):
                with self.subTest(job=job, result=result):
                    state = needs("true", "true")
                    state[job]["result"] = result
                    self.assertTrue(ci_policy.evaluate(state, JOBS))

    def test_optional_job_may_only_be_skipped(self) -> None:
        for job in ("test", "openspec", "build"):
            for result in ("failure", "cancelled", None):
                with self.subTest(job=job, result=result):
                    state = needs("false", "false")
                    state[job]["result"] = result
                    self.assertTrue(ci_policy.evaluate(state, JOBS))

    def test_always_job_cannot_be_skipped(self) -> None:
        state = needs("false", "false")
        state["workflows"]["result"] = "skipped"
        self.assertTrue(ci_policy.evaluate(state, JOBS))

    def test_invalid_plan_or_different_jobs(self) -> None:
        for flags in (
            {},
            FULL | {"openspec": "false"},
            FULL | {"full": ""},
            FULL | {"full": "false"},
            {"full": "true", "openspec": "true"},
        ):
            state = needs("true", "true")
            state["changes"]["outputs"] = flags
            self.assertTrue(ci_policy.evaluate(state, JOBS))
        missing = needs("true", "true")
        del missing["test"]
        self.assertTrue(ci_policy.evaluate(missing, JOBS))
        extra = needs("true", "true") | {"new-job": {"result": "success"}}
        self.assertTrue(ci_policy.evaluate(extra, JOBS))


class GitDetectionTests(unittest.TestCase):
    """Changed paths from a real repository."""

    def test_add_modify_delete_rename_and_missing_history(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            def git(*args: str) -> bytes:
                return subprocess.check_output(["git", "-C", directory, *args])

            def commit(message: str) -> str:
                git("add", "-A")
                identity = ("-c", "user.name=CI test", "-c", "user.email=ci@example.invalid")
                git(*identity, "commit", "--quiet", "-m", message)
                return git("rev-parse", "HEAD").decode().strip()

            git("init", "--quiet", "-b", "main")
            (root / "README.md").write_text("baseline")
            (root / "runtime.txt").write_text("runtime resource")
            base = commit("baseline")
            (root / "README.md").write_text("changed")
            head = commit("documentation")
            with patch.object(ci_policy, "git", git):
                push = {"before": base, "after": head}
                self.assertEqual(ci_policy.changed_paths(push, "push"), ["README.md"])
                (root / "docs").mkdir()
                git("mv", "runtime.txt", "docs/status.md")
                (root / "README.md").unlink()
                added = "new-file.txt" if os.name == "nt" else "new\nfile.txt"
                (root / added).write_text("unknown")
                renamed = commit("rename, delete and add")
                expected = {"README.md", "runtime.txt", "docs/status.md", added}
                push = {"before": head, "after": renamed}
                self.assertEqual(set(ci_policy.changed_paths(push, "push")), expected)
                event = {"pull_request": {"base": {"sha": base}, "head": {"sha": renamed}}}
                self.assertEqual(set(ci_policy.changed_paths(event, "pull_request")), expected)
                unknown = {"before": "0" * 40, "after": renamed}
                self.assertEqual(ci_policy.plan(unknown, "push", reusable=False), FULL)
                (root / ".git/shallow").write_text(base + "\n")
                self.assertEqual(ci_policy.plan(event, "pull_request", reusable=False), FULL)


if __name__ == "__main__":
    unittest.main()
