"""Planning and aggregation gates run before dependency installation, using unittest."""

import subprocess
import unittest
from unittest.mock import patch

from scripts.ci_policy import DOCS_ONLY, changed_paths, classify, evaluate, plan


class PolicyTests(unittest.TestCase):
    def test_only_narrow_document_allowlist_skips_heavy_jobs(self) -> None:
        self.assertEqual(classify(list(DOCS_ONLY)), {"full": "false"})
        for path in (
            "README.md",
            "AGENTS.md",
            "docs/PORTABLE-USAGE.md",
            "LICENSE",
            "src/app.py",
            "tests/test.py",
            "requirements-build.txt",
            "pyproject.toml",
            "scripts/build_windows.py",
            ".github/workflows/ci.yml",
            "docs/SECURITY.md",
            "unknown",
        ):
            with self.subTest(path=path):
                self.assertEqual(classify([path]), {"full": "true"})
        self.assertEqual(classify([]), {"full": "true"})

    def test_rename_checks_both_names_and_handles_unicode(self) -> None:
        sha = "a" * 40

        def fake(*args: str) -> bytes:
            if args[0] == "rev-parse":
                return b"false"
            if args[0] == "diff":
                self.assertIn("--no-renames", args)
                return b"src/old.py\0docs/ux-validation.md\0"
            return b""

        with patch("scripts.ci_policy.git", side_effect=fake):
            self.assertEqual(plan({"before": sha, "after": sha}, "push"), {"full": "true"})

    def test_incomplete_history_and_missing_events_fail_full(self) -> None:
        for error in (ValueError(), KeyError(), subprocess.CalledProcessError(1, "git")):
            with patch("scripts.ci_policy.changed_paths", side_effect=error):
                self.assertEqual(plan({}, "pull_request"), {"full": "true"})
        with patch("scripts.ci_policy.git", return_value=b"true"):
            with self.assertRaises(ValueError):
                changed_paths({}, "push")
        for event in ("workflow_dispatch", "schedule", "release", "unrecognized"):
            self.assertEqual(plan({}, event), {"full": "true"})
        self.assertEqual(plan({}, "push", True), {"full": "true"})

    def test_aggregate_requires_every_planned_job(self) -> None:
        for full in ("true", "false"):
            needs = {
                "changes": {"result": "success", "outputs": {"full": full}},
                "test": {"result": "success"},
                "workflows": {"result": "success"},
                "openspec": {"result": "success"},
                "windows": {
                    "result": "success",
                    "outputs": {"onefile_id": "1", "portable_id": "2"},
                },
            }
            self.assertEqual(evaluate(needs), [])
            needs["windows"] = {"result": "skipped"}
            self.assertEqual(bool(evaluate(needs)), full == "true")
            for job in ("changes", "test", "workflows", "openspec", "windows"):
                for state in ("failure", "cancelled", "skipped", None):
                    with self.subTest(full=full, job=job, state=state):
                        old = needs[job]
                        needs[job] = {"result": state}
                        allowed = job == "windows" and full == "false" and state == "skipped"
                        self.assertEqual(bool(evaluate(needs)), not allowed)
                        needs[job] = old

    def test_missing_plan_jobs_and_artifact_ids_fail_closed(self) -> None:
        needs = {
            "changes": {"result": "success", "outputs": {"full": "true"}},
            "test": {"result": "success"},
            "workflows": {"result": "success"},
            "openspec": {"result": "success"},
            "windows": {"result": "success", "outputs": {}},
        }
        self.assertTrue(evaluate(needs))
        needs["windows"] = {
            "result": "success",
            "outputs": {"onefile_id": "123", "portable_id": "456"},
        }
        self.assertEqual(evaluate(needs), [])
        for job in list(needs):
            incomplete = {key: value for key, value in needs.items() if key != job}
            self.assertTrue(evaluate(incomplete))
        needs["changes"] = {"result": "success", "outputs": {"full": "unknown"}}
        self.assertTrue(evaluate(needs))


if __name__ == "__main__":
    unittest.main()
