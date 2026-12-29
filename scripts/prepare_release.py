"""Verify the exact artifacts that CI tested and prepare them for publication; never rebuild."""

import json
import os
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scripts.check_windows_exe import check_payload
from scripts.package_release import sha256, validate_zip, verify_checksums

NOTICES = {
    "LICENSE.txt",
    "THIRD_PARTY_NOTICES.txt",
    "THIRD_PARTY_COMPONENTS.json",
    "USAGE.md",
}
ONEFILE = {"MediaTrackForge.exe", *NOTICES}
MANIFESTS = {"SHA256SUMS.txt", "PROVENANCE.json"}


class ReleaseError(ValueError):
    """Controlled release-policy failure safe for workflow logs."""


def require(condition: bool, message: str) -> None:
    """Raise ``ReleaseError`` with a safe message unless the condition holds."""
    if not condition:
        raise ReleaseError(message)


def positive_id(value: str) -> int:
    """Parse a positive decimal identity."""
    require(re.fullmatch(r"[1-9][0-9]*", value) is not None, "Invalid numeric identity")
    return int(value)


@dataclass(frozen=True)
class Target:
    """Exact version, commit and run that a release publishes."""

    version: str
    commit: str
    run_id: int

    @property
    def tag(self) -> str:
        """Return the tag that the release creates."""
        return f"v{self.version}"

    @property
    def portable(self) -> str:
        """Return the file name of the portable ZIP."""
        return f"MediaTrackForge-{self.version}-Windows-x64-portable.zip"


def target_from_env() -> Target:
    """Build the target from the validated tag and the current run."""
    version = os.environ["TAG"].removeprefix("v")
    commit = os.environ["GITHUB_SHA"]
    require(re.fullmatch(r"[0-9a-f]{40}", commit) is not None, "Invalid target commit")
    return Target(version, commit, positive_id(os.environ["GITHUB_RUN_ID"]))


def inventory(directory: Path) -> set[str]:
    """List the relative paths of the files in a directory; reject links and special files."""
    result: set[str] = set()
    for path in directory.rglob("*"):
        require(not path.is_symlink(), "Unexpected symbolic link")
        if path.is_file():
            result.add(path.relative_to(directory).as_posix())
        else:
            require(path.is_dir(), "Unexpected filesystem entry")
    return result


def require_provenance(data: dict[str, Any], target: Target) -> None:
    """Check that the CI provenance matches the target and passed every validation."""
    require(
        data["schema_version"] == 1
        and data["version"] == target.version
        and data["source_commit"] == target.commit
        and data["source_head_commit"] == target.commit
        and data["source_dirty"] is False,
        "Source provenance mismatch",
    )
    validation = data["validation"]
    require(
        all(validation[key] == "passed" for key in ("onedir", "onefile", "extracted_zip"))
        and type(validation["real_packaged_operations"]) is int
        and validation["real_packaged_operations"] >= 6,
        "Missing packaged validation evidence",
    )


def prepare_files(
    source: Path, destination: Path, target: Target, artifacts: dict[str, int]
) -> None:
    """Verify the CI artifacts and copy them, with their origin and checksums, for publication."""
    onefile = source / "onefile"
    portable = source / "portable"
    expected_onefile = {"onefile/" + name for name in ONEFILE}
    require(inventory(onefile) == expected_onefile | MANIFESTS, "Unexpected onefile inventory")
    require(inventory(portable) == {target.portable} | MANIFESTS, "Unexpected portable inventory")
    for name in MANIFESTS:
        require(
            (onefile / name).read_bytes() == (portable / name).read_bytes(),
            "Artifacts have different manifests",
        )
    require(not destination.exists(), "Release preparation directory must be new")
    with tempfile.TemporaryDirectory(prefix="mtf-release-") as directory:
        combined = Path(directory) / "combined"
        shutil.copytree(onefile, combined)
        shutil.copyfile(portable / target.portable, combined / target.portable)
        verify_checksums(combined)
        provenance = json.loads((combined / "PROVENANCE.json").read_text(encoding="utf-8"))
        require_provenance(provenance, target)
        require(
            provenance["artifacts"]
            == {
                "onefile/MediaTrackForge.exe": sha256(combined / "onefile/MediaTrackForge.exe"),
                target.portable: sha256(combined / target.portable),
            },
            "Payload provenance mismatch",
        )
        validate_zip(combined / target.portable, Path(directory) / "extracted")
        destination.mkdir()
        for name in ONEFILE:
            shutil.copyfile(combined / "onefile" / name, destination / name)
        for name in (target.portable, "PROVENANCE.json"):
            shutil.copyfile(combined / name, destination / name)
        shutil.copyfile(combined / "SHA256SUMS.txt", destination / "CI-SHA256SUMS.txt")
    evidence = {
        "schema_version": 2,
        "tag": target.tag,
        "version": target.version,
        "source_commit": target.commit,
        "source_run_id": target.run_id,
        "source_artifacts": artifacts,
        "signature": "unsigned",
        "qualification": "Automated CI; consumer Windows manual acceptance pending",
    }
    (destination / "RELEASE-PROVENANCE.json").write_text(
        json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    files = sorted(destination.iterdir())
    for file in files:
        check_payload(file.read_bytes())
    (destination / "SHA256SUMS.txt").write_text(
        "".join(f"{sha256(file)}  {file.name}\n" for file in files), encoding="utf-8"
    )
    verify_checksums(destination)


def main() -> None:
    """Prepare the downloaded artifacts of this run."""
    artifacts = {
        "onefile_id": positive_id(os.environ["ONEFILE_ID"]),
        "portable_id": positive_id(os.environ["PORTABLE_ID"]),
    }
    prepare_files(Path("release-input"), Path("release-ready"), target_from_env(), artifacts)


if __name__ == "__main__":
    try:
        main()
    except ReleaseError as exc:
        raise SystemExit(str(exc)) from None
    except Exception:
        raise SystemExit("Release verification failed; inspect privately.") from None
