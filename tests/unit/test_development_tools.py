"""Validate development tool failure paths without network access."""

import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from mediatrack_forge.infrastructure.subprocess_options import quiet_creation_flags
from scripts.check_release import main
from scripts.check_yaml import UniqueKeyLoader

ROOT = Path(__file__).resolve().parents[2]


def test_yaml_duplicate_key_is_rejected() -> None:
    with pytest.raises(ValueError, match="Duplicate YAML key"):
        yaml.load("permissions: read\npermissions: write", Loader=UniqueKeyLoader)


def test_yaml_nested_duplicate_key_is_rejected() -> None:
    with pytest.raises(ValueError, match="Duplicate YAML key"):
        yaml.load("job:\n  name: first\n  name: second", Loader=UniqueKeyLoader)


def test_release_cli_rejects_mismatch(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["v9.9.9"])
    assert exc.value.code == 2
    assert "Release tag must be" in capsys.readouterr().err


def test_ci_uses_the_pinned_uv() -> None:
    version = (ROOT / "tools/uv/version").read_text(encoding="utf-8").strip()
    sums = (ROOT / "tools/uv/SHA256SUMS").read_text(encoding="utf-8")
    ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert ci.count("uses: astral-sh/setup-uv@") == ci.count(f"version: '{version}'") == 1
    used = re.findall(r"[0-9a-f]{64}", "".join(re.findall(r"checksum: .*", ci)))
    assert set(used) == {line.split()[0] for line in sums.splitlines()}


def test_release_scripts_run_without_the_installed_package() -> None:
    # The release jobs use a plain Python: -S hides the packages of this environment.
    code = "from scripts.release_publication import git; print(git('--version'))"
    output = subprocess.check_output(
        [sys.executable, "-S", "-c", code],
        cwd=ROOT,
        text=True,
        timeout=30,
        creationflags=quiet_creation_flags(),
    )
    assert output.startswith("git version")
