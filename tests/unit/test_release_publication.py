"""Release recovery must use the exact trusted build and never overwrite assets."""

import hashlib
import itertools
import json
import re
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import pytest
import yaml

from scripts import release_publication
from scripts.package_release import sha256, verify_checksums
from scripts.release_publication import (
    CI_JOBS,
    MANIFESTS,
    ONEFILE,
    VISIBILITY_DELAYS,
    ReleaseError,
    Target,
    check_run,
    matching_assets,
    prepare_files,
    publish,
    require_full_jobs,
    select_artifact,
    version_from_tag,
)

ROOT = Path(__file__).resolve().parents[2]
TARGET = Target("v0.1.0", "0.1.0", "a" * 40, 123)


def test_version_tags() -> None:
    assert version_from_tag("v0.1.0") == "0.1.0"
    for tag in ("0.1.0", "v01.1.0", "v0.1.0-rc", "v1.2.65536", "v../main"):
        with pytest.raises(ValueError):
            version_from_tag(tag)


def test_recovery_requires_exact_successful_manual_ci() -> None:
    run = {
        "id": TARGET.run_id,
        "head_sha": TARGET.commit,
        "head_branch": "main",
        "event": "workflow_dispatch",
        "path": ".github/workflows/ci.yml",
        "status": "completed",
        "conclusion": "success",
    }
    check_run(run, TARGET, True)
    check_run(run | {"head_branch": TARGET.tag}, TARGET, True)
    for change in (
        {"head_sha": "b" * 40},
        {"head_branch": "feature"},
        {"event": "pull_request"},
        {"event": "push"},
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


def test_recovery_knows_every_ci_job() -> None:
    workflow = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8"))
    names = set()
    for key, job in workflow["jobs"].items():
        name = job.get("name", key)
        if "strategy" not in job:
            names.add(name)
            continue
        matrix = job["strategy"]["matrix"]
        # The last JSON text of each expression is the full validation.
        python, include = (
            json.loads(re.findall(r"'(\[.*?\])'", matrix[key])[-1]) for key in ("python", "include")
        )
        cells = [*itertools.product(matrix["os"], python)]
        cells += [(cell["os"], cell["python"]) for cell in include]
        for system, python in cells:
            names.add(
                name.replace("${{ matrix.os }}", system).replace("${{ matrix.python }}", python)
            )
    assert names == CI_JOBS


class FakeGitHub:
    """Minimal release API whose lists can lag behind what was just created."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.releases: list[dict[str, Any]] = []
        self.assets: list[dict[str, Any]] = []
        self.hidden_release_lists = 0
        self.hidden_asset_lists = 0
        self.creation_error: subprocess.SubprocessError | None = None
        self.creations: list[dict[str, Any]] = []
        self.uploads: list[str] = []
        self.sleeps: list[float] = []

    def add_release(self, identifier: int, **values: Any) -> dict[str, Any]:
        release = {
            "id": identifier,
            "tag_name": TARGET.tag,
            "draft": True,
            "prerelease": True,
            "body": "notes",
        } | values
        self.releases.append(release)
        return release

    def api(
        self, endpoint: str, method: str = "GET", payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        if method == "POST":
            assert payload is not None and endpoint.endswith("/releases")
            self.creations.append(payload)
            if self.creation_error:
                raise self.creation_error
            return self.add_release(7)
        release = next(r for r in self.releases if endpoint.endswith(f"/releases/{r['id']}"))
        if method == "PATCH":
            assert payload is not None
            release.update(payload)
        return release

    def pages(self, endpoint: str) -> list[dict[str, Any]]:
        if endpoint.endswith("/assets"):
            if self.uploads and self.hidden_asset_lists:
                self.hidden_asset_lists -= 1
                return self.assets[:-1]
            return self.assets
        if self.creations and self.hidden_release_lists:
            self.hidden_release_lists -= 1
            return []
        return self.releases

    def gh(self, *args: str, payload: dict[str, Any] | None = None) -> str:
        assert args[:3] == ("release", "upload", TARGET.tag)
        file = Path(args[3])
        self.uploads.append(file.name)
        self.assets.append(
            {
                "name": file.name,
                "state": "uploaded",
                "size": file.stat().st_size,
                "digest": "sha256:" + sha256(file),
            }
        )
        return ""


@pytest.fixture
def github(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeGitHub]:
    ready = tmp_path / "ready"
    prepare_files(tmp_path / "source", ready, TARGET, source_fixture(tmp_path / "source"))
    fake = FakeGitHub(ready)
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/project")
    monkeypatch.setattr(release_publication, "api", fake.api)
    monkeypatch.setattr(release_publication, "pages", fake.pages)
    monkeypatch.setattr(release_publication, "gh", fake.gh)
    monkeypatch.setattr(release_publication, "git", lambda *args: "")
    monkeypatch.setattr(release_publication, "require_live_tag", lambda target: None)
    monkeypatch.setattr("scripts.release_publication.time.sleep", fake.sleeps.append)
    yield fake


@pytest.mark.parametrize("hidden", [0, 2, len(VISIBILITY_DELAYS)])
def test_publication_waits_for_a_delayed_release(github: FakeGitHub, hidden: int) -> None:
    github.hidden_release_lists = hidden
    publish(github.directory, TARGET)
    assert len(github.creations) == 1
    assert github.creations[0]["draft"] and github.creations[0]["prerelease"]
    assert github.sleeps == list(VISIBILITY_DELAYS[:hidden])
    assert sorted(github.uploads) == sorted(p.name for p in github.directory.iterdir())
    assert github.releases[0]["draft"] is False and github.releases[0]["prerelease"] is True


def test_exhausted_wait_keeps_the_draft_for_the_next_run(github: FakeGitHub) -> None:
    github.hidden_release_lists = len(VISIBILITY_DELAYS) + 1
    with pytest.raises(ReleaseError, match="Draft release 7 was created"):
        publish(github.directory, TARGET)
    assert not github.uploads and github.releases[0]["draft"] is True
    publish(github.directory, TARGET)
    assert len(github.creations) == 1 and github.releases[0]["draft"] is False


def test_existing_draft_receives_only_missing_assets(github: FakeGitHub) -> None:
    github.add_release(5)
    present = github.directory / "LICENSE.txt"
    github.gh("release", "upload", TARGET.tag, str(present))
    publish(github.directory, TARGET)
    assert not github.creations
    assert github.uploads.count(present.name) == 1
    assert github.releases[0]["draft"] is False


def test_delayed_assets_are_not_uploaded_again(github: FakeGitHub) -> None:
    github.hidden_asset_lists = 2
    publish(github.directory, TARGET)
    assert len(github.uploads) == len(set(github.uploads))
    assert github.sleeps == list(VISIBILITY_DELAYS[:2])


def test_ambiguous_releases_block_publication(github: FakeGitHub) -> None:
    github.add_release(5)
    github.add_release(6)
    with pytest.raises(ReleaseError, match="Ambiguous release"):
        publish(github.directory, TARGET)
    assert not github.creations and not github.uploads


def test_another_release_listed_after_creation_is_ambiguous(
    github: FakeGitHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = {"id": 8, "tag_name": TARGET.tag}
    lists = iter([[], [other]])
    monkeypatch.setattr(release_publication, "pages", lambda endpoint: next(lists))
    with pytest.raises(ReleaseError, match="Ambiguous release"):
        publish(github.directory, TARGET)
    assert not github.uploads


@pytest.mark.parametrize(
    ("error", "detail"),
    [
        (
            subprocess.CalledProcessError(1, "gh", stderr="gh: private text (HTTP 403)"),
            "HTTP 403",
        ),
        (subprocess.TimeoutExpired("gh", 120), "no HTTP status"),
    ],
)
def test_failed_creation_is_not_retried(
    github: FakeGitHub, error: subprocess.SubprocessError, detail: str
) -> None:
    github.creation_error = error
    with pytest.raises(ReleaseError, match=detail) as failure:
        publish(github.directory, TARGET)
    assert "private text" not in str(failure.value)
    assert len(github.creations) == 1 and not github.sleeps
