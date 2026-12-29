"""Console suppression preserves lifecycle flags and real child-process behavior."""

import ast
import os
import sys
from pathlib import Path

import pytest

from mediatrack_forge.infrastructure import subprocess_options
from mediatrack_forge.infrastructure.ffprobe import run_bounded
from mediatrack_forge.ui.packaged_smoke import console_audit


def test_windows_no_window_flag_composes_with_existing_flags(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(subprocess_options, "WINDOWS", True)
    existing = 0x00000200  # CREATE_NEW_PROCESS_GROUP remains intact.
    result = subprocess_options.quiet_creation_flags(existing)
    assert result & existing and result & subprocess_options.NO_WINDOW


def test_non_windows_configuration_preserves_existing_flags(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(subprocess_options, "WINDOWS", False)
    assert subprocess_options.quiet_creation_flags() == 0
    assert subprocess_options.quiet_creation_flags(123) == 123


def test_real_child_has_no_windows_console_and_retains_stdout() -> None:
    program = (
        (
            "import ctypes; f=ctypes.windll.kernel32.GetConsoleWindow; "
            "f.restype=ctypes.c_void_p; print(f() or 0)"
        )
        if os.name == "nt"
        else "print('portable')"
    )
    with console_audit() as audit:
        assert run_bounded([sys.executable, "-c", program], 10).strip() == (
            b"0" if os.name == "nt" else b"portable"
        )
    assert audit.verified and audit.count == 1


# Copied from engineering-standards and never edited here, or equal in the repositories that
# publish releases. They run in CI or in a terminal, never inside the application.
SHARED = {
    "scripts/check_release.py",
    "scripts/ci_policy.py",
    "scripts/validate_openspec.py",
    "tests/test_ci_policy.py",
    "tests/unit/test_check_release.py",
}


def test_noninteractive_launch_inventory_requires_explicit_creation_flags() -> None:
    root = Path(__file__).resolve().parents[2]
    missing = []
    for folder in ("src", "scripts", "tests"):
        for path in (root / folder).rglob("*.py"):
            if path.relative_to(root).as_posix() in SHARED:
                continue
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "subprocess"
                    and node.func.attr in ("Popen", "run", "check_output", "call", "check_call")
                    and not any(k.arg == "creationflags" for k in node.keywords)
                ):
                    missing.append(f"{path.relative_to(root).as_posix()}:{node.lineno}")
    assert not missing, missing
