"""The release must contain exactly the files that CI tested."""

import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import pytest
import yaml

from scripts.package_release import sha256, verify_checksums
from scripts.prepare_release import MANIFESTS, ONEFILE, Target, prepare_files, target_from_env

ROOT = Path(__file__).resolve().parents[2]
TARGET = Target("0.1.0", "a" * 40, 123)


def source_fixture(root: Path) -> dict[str, int]:
    onefile = root / "onefile" / "onefile"
    onefile.mkdir(parents=True)
    portable = root / "portable"
    portable.mkdir()
    for name in ONEFILE:
        (onefile / name).write_bytes(b"synthetic " + name.encode())
    executable = "MediaTrackForge/MediaTrackForge.exe"
    payload = b"synthetic portable executable"
    with ZipFile(portable / TARGET.portable, "w") as archive:
        archive.writestr(executable, payload)
        archive.writestr(
            "MediaTrackForge/FILES.json",
            json.dumps({executable: hashlib.sha256(payload).hexdigest()}),
        )
    hashes = {
        "onefile/MediaTrackForge.exe": sha256(onefile / "MediaTrackForge.exe"),
        TARGET.portable: sha256(portable / TARGET.portable),
    }
    provenance = {
        "schema_version": 1,
        "version": TARGET.version,
        "source_commit": TARGET.commit,
        "source_head_commit": TARGET.commit,
        "source_dirty": False,
        "validation": {
            "onedir": "passed",
            "onefile": "passed",
            "extracted_zip": "passed",
            "real_packaged_operations": 6,
        },
        "artifacts": hashes,
    }
    (portable / "PROVENANCE.json").write_text(json.dumps(provenance), encoding="utf-8")
    files = {f"onefile/{p.name}": p for p in onefile.iterdir()}
    files[TARGET.portable] = portable / TARGET.portable
    files["PROVENANCE.json"] = portable / "PROVENANCE.json"
    (portable / "SHA256SUMS.txt").write_text(
        "".join(f"{sha256(p)}  {name}\n" for name, p in files.items()), encoding="utf-8"
    )
    for name in MANIFESTS:
        (root / "onefile" / name).write_bytes((portable / name).read_bytes())
    return {"onefile_id": 42, "portable_id": 43}


def test_prepare_retains_payloads_and_provenance(tmp_path: Path) -> None:
    source, destination = tmp_path / "source", tmp_path / "ready"
    artifacts = source_fixture(source)
    prepare_files(source, destination, TARGET, artifacts)
    verify_checksums(destination)
    assert (destination / "MediaTrackForge.exe").read_bytes() == (
        source / "onefile/onefile/MediaTrackForge.exe"
    ).read_bytes()
    assert (destination / TARGET.portable).read_bytes() == (
        source / "portable" / TARGET.portable
    ).read_bytes()
    assert (destination / "CI-SHA256SUMS.txt").read_bytes() == (
        source / "portable/SHA256SUMS.txt"
    ).read_bytes()
    evidence = json.loads((destination / "RELEASE-PROVENANCE.json").read_text(encoding="utf-8"))
    assert evidence["tag"] == "v0.1.0" and evidence["source_commit"] == TARGET.commit
    assert evidence["source_run_id"] == TARGET.run_id and evidence["source_artifacts"] == artifacts


def test_prepare_rejects_tampered_payload(tmp_path: Path) -> None:
    source = tmp_path / "source"
    artifacts = source_fixture(source)
    (source / "onefile/onefile/MediaTrackForge.exe").write_bytes(b"tampered")
    with pytest.raises(ValueError):
        prepare_files(source, tmp_path / "ready", TARGET, artifacts)


@pytest.mark.parametrize("target", [Target("0.1.1", "a" * 40, 123), Target("0.1.0", "b" * 40, 123)])
def test_prepare_rejects_another_version_or_commit(tmp_path: Path, target: Target) -> None:
    artifacts = source_fixture(tmp_path / "source")
    with pytest.raises(ValueError):
        prepare_files(tmp_path / "source", tmp_path / "ready", target, artifacts)
    assert not (tmp_path / "ready").exists()


def test_target_is_the_current_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TAG", "v0.1.0")
    monkeypatch.setenv("GITHUB_SHA", TARGET.commit)
    monkeypatch.setenv("GITHUB_RUN_ID", "123")
    assert target_from_env() == TARGET
    monkeypatch.setenv("GITHUB_SHA", "main")
    with pytest.raises(ValueError):
        target_from_env()


def test_release_workflow_contract() -> None:
    text = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
    workflow = yaml.safe_load(text)
    # YAML reads the key "on" as true.
    assert set(workflow[True]) == {"workflow_dispatch"}
    assert set(workflow[True]["workflow_dispatch"]["inputs"]) == {"version"}
    assert workflow["concurrency"] == {"group": "release", "cancel-in-progress": False}
    writers = {
        name for name, job in workflow["jobs"].items() if "write" in str(job.get("permissions"))
    }
    assert writers == {"publish"} and workflow["permissions"] == {"contents": "read"}
    assert workflow["jobs"]["publish"]["needs"] == ["validate", "build"]
    assert not any("if" in job for job in workflow["jobs"].values())
    # The entered version is not trusted, so it never appears in a command.
    uses = {line.strip() for line in text.splitlines() if "inputs." in line}
    assert uses == {"RELEASE_VERSION: ${{ inputs.version }}"}
    for step in ("validate", "recheck", "verify-tag"):
        assert text.count(f"check_release.py {step}\n") == 1
    command = text.split("gh release create ")[1]
    assert command.startswith('"$TAG" --target "$GITHUB_SHA" --title "$TAG" --prerelease ')
    for word in ("not signed", "manual acceptance"):
        assert word in command
