"""Validate the approved platform contract, specs and optional active Changes."""

import hashlib
import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check_contract(root: Path) -> None:
    """Raise ValueError if the OpenSpec config, schema or templates differ from the pins."""
    expected = json.loads(
        (root / "tools/openspec/platform-contract.json").read_text(encoding="utf-8")
    )
    files = {"openspec/config.yaml"} | {
        path.relative_to(root).as_posix()
        for path in (root / "openspec/schemas").rglob("*")
        if path.is_file()
    }
    if files != set(expected):
        raise ValueError("Platform contract file set differs from approved baseline")
    for name, digest in expected.items():
        data = (root / name).read_bytes().replace(b"\r\n", b"\n")
        blob = b"blob " + str(len(data)).encode("ascii") + b"\0" + data
        if hashlib.sha1(blob).hexdigest() != digest:
            raise ValueError(f"Platform contract differs from approved baseline: {name}")


def main() -> None:
    """Validate the repository with the pinned OpenSpec executable."""
    check_contract(ROOT)
    version = (ROOT / "tools/openspec/version").read_text(encoding="ascii").strip()
    executable = ROOT / ".tools/openspec" / version / "openspec"
    expected = (ROOT / "tools/openspec/SHA256SUMS").read_text(encoding="ascii").split()[0]
    if hashlib.sha256(executable.read_bytes()).hexdigest() != expected:
        raise ValueError("OpenSpec executable checksum mismatch")
    environment = {**os.environ, "OPENSPEC_TELEMETRY": "0", "CI": "true"}

    def run(*args: str) -> None:
        subprocess.run([str(executable), *args], cwd=ROOT, env=environment, check=True)

    actual = subprocess.check_output(
        [str(executable), "--version"], env=environment, text=True
    ).strip()
    if actual != version:
        raise ValueError("OpenSpec version mismatch")
    run("schema", "validate", "platform-minimal", "--json")
    run("validate", "--specs", "--strict", "--json", "--no-interactive")
    changes = ROOT / "openspec/changes"
    active = (
        sorted(path for path in changes.iterdir() if path.is_dir() and path.name != "archive")
        if changes.exists()
        else []
    )
    if active:
        run("validate", "--changes", "--strict", "--json", "--no-interactive")
    else:
        print("No active Changes; change validation is not required.")


if __name__ == "__main__":
    main()
