"""Distribution identity, privacy and archive integrity checks use tiny synthetic inputs."""

import json
import types
from pathlib import Path
from zipfile import ZipFile

import pytest

from mediatrack_forge import __version__
from mediatrack_forge.distribution_metadata import resource_strings, version_resource, version_tuple
from scripts.check_windows_exe import check_code, check_payload
from scripts.package_release import sha256, source_identity, validate_zip, verify_checksums


def test_canonical_identity_and_version_resource() -> None:
    strings = resource_strings()
    assert strings["FileVersion"] == strings["ProductVersion"] == __version__
    assert strings["OriginalFilename"] == "MediaTrackForge.exe"
    assert strings["CompanyName"] == "MediaTrack Forge contributors"
    assert str(version_tuple()) in version_resource()


@pytest.mark.parametrize("filename", ["C:/private/build/source.py", "/private/build/source.py"])
def test_absolute_frozen_source_names_are_rejected(filename: str) -> None:
    code = compile("def nested(): return 1", filename, "exec")
    with pytest.raises(ValueError):
        check_code(code)
    assert isinstance(code, types.CodeType)


def test_private_build_profile_is_rejected() -> None:
    with pytest.raises(ValueError):
        check_payload(str(Path.home()).encode())


@pytest.mark.parametrize(
    "member",
    [
        "../escape",
        "/absolute",
        "MediaTrackForge/../escape",
        "MediaTrackForge/bad:stream",
        "MediaTrackForge\\escape",
    ],
)
def test_unsafe_archive_members_are_rejected(tmp_path: Path, member: str) -> None:
    archive = tmp_path / "input.zip"
    with ZipFile(archive, "w") as z:
        z.writestr(member, b"synthetic")
    with pytest.raises(ValueError):
        validate_zip(archive, tmp_path / "destination")


def test_corrupt_portable_manifest_is_rejected(tmp_path: Path) -> None:
    archive = tmp_path / "input.zip"
    with ZipFile(archive, "w") as z:
        z.writestr("MediaTrackForge/MediaTrackForge.exe", b"not an executable")
        z.writestr(
            "MediaTrackForge/FILES.json",
            json.dumps({"MediaTrackForge/MediaTrackForge.exe": "wrong"}),
        )
    with pytest.raises(ValueError):
        validate_zip(archive, tmp_path / "destination")


def test_internal_smoke_cannot_be_used_as_a_source_tree_cli() -> None:
    from mediatrack_forge.ui.packaged_smoke import internal_main

    assert internal_main(["--internal-packaged-smoke", "not-used.json"]) == 2


@pytest.mark.parametrize(
    "message,category",
    [
        ("Cannot find init.tcl in private folders", "TCL_RUNTIME_INITIALIZATION"),
        ("bad window path: private details", "TK_WIDGET_LIFETIME"),
        ("private exception details", "GUI_HARNESS"),
    ],
)
def test_frozen_failure_context_is_controlled_and_bounded(message: str, category: str) -> None:
    from mediatrack_forge.ui.packaged_smoke import failure_context

    context = failure_context(Exception(message))
    assert context == {"category": category, "functions": []}
    assert "private" not in str(context)


def test_final_checksums_detect_tampering_and_unlisted_files(tmp_path: Path) -> None:
    payload = tmp_path / "artifact.exe"
    payload.write_bytes(b"synthetic artifact")
    (tmp_path / "SHA256SUMS.txt").write_text(sha256(payload) + "  artifact.exe\n")
    verify_checksums(tmp_path)
    payload.write_bytes(b"changed")
    with pytest.raises(ValueError):
        verify_checksums(tmp_path)


def test_ci_provenance_rejects_dirty_checkout(monkeypatch: pytest.MonkeyPatch) -> None:
    def git(arguments: list[str], **kwargs: object) -> bytes:
        if "ls-files" in arguments:
            return b"pyproject.toml\0"
        return b"a" * 40 if "rev-parse" in arguments else b" M synthetic.py"

    monkeypatch.setattr("subprocess.check_output", git)
    monkeypatch.delenv("SOURCE_HEAD_SHA", raising=False)
    assert source_identity(False)["source_dirty"] is True
    with pytest.raises(ValueError):
        source_identity(True)
