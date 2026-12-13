"""Release recovery must use the exact trusted build and never overwrite assets."""

import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from scripts.package_release import sha256, verify_checksums
from scripts.release_publication import (
    CI_JOBS,
    MANIFESTS,
    ONEFILE,
    Target,
    check_run,
    matching_assets,
    prepare_files,
    require_environment,
    require_full_jobs,
    select_artifact,
    version_from_tag,
)

TARGET = Target("v0.1.0", "0.1.0", "a" * 40, 123)


def test_version_tags() -> None:
    assert version_from_tag("v0.1.0") == "0.1.0"
    for tag in ("0.1.0", "v01.1.0", "v0.1.0-rc", "v1.2.65536", "v../main"):
        with pytest.raises(ValueError):
            version_from_tag(tag)


def test_recovery_requires_exact_successful_main_ci() -> None:
    run = {
        "id": TARGET.run_id,
        "head_sha": TARGET.commit,
        "head_branch": "main",
        "event": "push",
        "path": ".github/workflows/ci.yml",
        "status": "completed",
        "conclusion": "success",
    }
    check_run(run, TARGET, True)
    for change in (
        {"head_sha": "b" * 40},
        {"head_branch": "feature"},
        {"event": "pull_request"},
        {"conclusion": "failure"},
        {"status": "in_progress"},
        {"path": ".github/workflows/release.yml"},
    ):
        with pytest.raises(ValueError):
            check_run(run | change, TARGET, True)


def test_recovery_rejects_skipped_qualification() -> None:
    jobs = [{"name": name, "conclusion": "success", "steps": []} for name in CI_JOBS]
    with pytest.raises(ValueError):
        require_full_jobs(jobs)


def test_artifact_identity_and_expiry() -> None:
    artifact = {
        "name": "MediaTrackForge-0.1.0-Windows-x64-onefile",
        "id": 42,
        "digest": "sha256:" + "b" * 64,
        "expired": False,
        "size_in_bytes": 100,
        "workflow_run": {
            "id": TARGET.run_id,
            "head_sha": TARGET.commit,
            "repository_id": 1,
            "head_repository_id": 1,
        },
    }
    assert select_artifact([artifact], TARGET, "onefile", "42")[0] == "42"
    for change in ({"expired": True}, {"digest": None}, {"id": 43}, {"size_in_bytes": 0}):
        with pytest.raises(ValueError):
            select_artifact([artifact | change], TARGET, "onefile", "42")
    with pytest.raises(ValueError):
        select_artifact([artifact, artifact], TARGET, "onefile", "")


def source_fixture(root: Path) -> dict[str, str]:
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
    return {
        "onefile_id": "42",
        "portable_id": "43",
        "onefile_digest": "sha256:" + "b" * 64,
        "portable_digest": "sha256:" + "c" * 64,
    }


def test_prepare_retains_payloads_and_provenance(tmp_path: Path) -> None:
    source, destination = tmp_path / "source", tmp_path / "ready"
    lineage = source_fixture(source)
    prepare_files(source, destination, TARGET, lineage)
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


def test_prepare_rejects_tampered_payload(tmp_path: Path) -> None:
    source = tmp_path / "source"
    lineage = source_fixture(source)
    (source / "onefile/onefile/MediaTrackForge.exe").write_bytes(b"tampered")
    with pytest.raises(ValueError):
        prepare_files(source, tmp_path / "ready", TARGET, lineage)


def test_existing_assets_are_never_replaced(tmp_path: Path) -> None:
    file = tmp_path / "MediaTrackForge.exe"
    file.write_bytes(b"tested")
    asset = {
        "name": file.name,
        "state": "uploaded",
        "size": file.stat().st_size,
        "digest": "sha256:" + sha256(file),
    }
    assert matching_assets([asset], tmp_path) == {file.name}
    for change in ({"digest": None}, {"state": "starter"}, {"name": "unknown"}, {"size": 0}):
        with pytest.raises(ValueError):
            matching_assets([asset | change], tmp_path)


def test_publication_requires_enabled_owner_review(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/project")
    monkeypatch.delenv("RELEASE_ENABLED", raising=False)
    with pytest.raises(ValueError):
        require_environment()
    monkeypatch.setenv("RELEASE_ENABLED", "true")
    monkeypatch.setattr("scripts.release_publication.api", lambda _: {"protection_rules": []})
    with pytest.raises(ValueError):
        require_environment()
    monkeypatch.setattr(
        "scripts.release_publication.api",
        lambda _: {
            "protection_rules": [
                {
                    "type": "required_reviewers",
                    "reviewers": [{"type": "User", "reviewer": {"login": "owner"}}],
                }
            ]
        },
    )
    require_environment()
