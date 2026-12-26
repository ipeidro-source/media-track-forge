"""Tests for the pinned OpenSpec contract and its validation script."""

import hashlib
import json
import runpy
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
VALIDATION = runpy.run_path(str(ROOT / "scripts/validate_openspec.py"))


class ContractTests(unittest.TestCase):
    def test_approved_contract_and_rejection_of_schema_drift(self) -> None:
        VALIDATION["check_contract"](ROOT)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = json.loads((ROOT / "tools/openspec/platform-contract.json").read_text())
            for name in [*manifest, "tools/openspec/platform-contract.json"]:
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((ROOT / name).read_bytes())
            VALIDATION["check_contract"](root)
            schema = root / "openspec/schemas/platform-minimal/schema.yaml"
            schema.write_text(schema.read_text() + "# unapproved drift\n")
            with self.assertRaisesRegex(ValueError, "differs"):
                VALIDATION["check_contract"](root)

    def test_active_change_validation_and_checksum_guard(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pins = root / "tools/openspec"
            pins.mkdir(parents=True)
            (pins / "version").write_text("1.15.0\n")
            binary = root / ".tools/openspec/1.15.0/openspec"
            binary.parent.mkdir(parents=True)
            binary.write_bytes(b"synthetic executable")
            (pins / "SHA256SUMS").write_text(hashlib.sha256(binary.read_bytes()).hexdigest())
            processes = Mock()
            processes.check_output.return_value = "1.15.0\n"
            with patch.dict(
                VALIDATION["main"].__globals__,
                ROOT=root,
                check_contract=Mock(),
                subprocess=processes,
            ):
                VALIDATION["main"]()
                self.assertEqual(processes.run.call_count, 2)
                (root / "openspec/changes/archive").mkdir(parents=True)
                processes.reset_mock()
                VALIDATION["main"]()
                self.assertEqual(processes.run.call_count, 2)
                (root / "openspec/changes/example").mkdir()
                processes.reset_mock()
                VALIDATION["main"]()
                self.assertEqual(processes.run.call_count, 3)
                self.assertEqual(
                    processes.run.call_args.args[0],
                    [
                        str(binary),
                        "validate",
                        "--changes",
                        "--strict",
                        "--json",
                        "--no-interactive",
                    ],
                )
                processes.run.side_effect = subprocess.CalledProcessError(1, "openspec")
                with self.assertRaises(subprocess.CalledProcessError):
                    VALIDATION["main"]()
                processes.reset_mock()
                binary.write_bytes(b"tampered")
                with self.assertRaisesRegex(ValueError, "checksum"):
                    VALIDATION["main"]()
                processes.check_output.assert_not_called()
                processes.run.assert_not_called()
