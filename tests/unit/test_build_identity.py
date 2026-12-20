"""Startup, privacy and working-tree distinctions for application identity."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from mediatrack_forge import __version__, build_identity
from mediatrack_forge.build_identity import BuildIdentity, startup_identity
from scripts.package_release import source_identity


@pytest.fixture
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    package = tmp_path / "src/mediatrack_forge"
    package.mkdir(parents=True)
    (tmp_path / ".git").mkdir()
    monkeypatch.setattr(build_identity, "PACKAGE", package)
    monkeypatch.setattr("scripts.package_release.ROOT", tmp_path)
    return package


def test_working_bytes_and_names_distinguish_edits_at_same_head(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = [b"src/mediatrack_forge/main.py", b"src/mediatrack_forge/new.py"]
    status = b""

    def git(root: Path, *args: str) -> bytes:
        assert root == checkout.parents[1]
        if args[0] == "rev-parse":
            return b"abcdef12" * 5 + b"\n"
        if args[0] == "status":
            return status
        assert args[0] == "ls-files"
        assert {"--cached", "--others", "--exclude-standard"} <= set(args)
        return b"\0".join(files) + b"\0"

    monkeypatch.setattr(build_identity, "_git", git)
    monkeypatch.setenv("SOURCE_HEAD_SHA", "e" * 40)
    module = checkout / "main.py"
    module.write_bytes(b"first")
    clean = startup_identity()
    assert clean.header == f"v{__version__} · Development · abcdef12 · clean"
    assert source_identity(True) == {**clean.metadata(), "source_head_commit": "e" * 40}
    status = b" M private\n?? private"
    module.write_bytes(b"second")
    edited = startup_identity()
    assert edited.dirty and edited.commit == clean.commit
    files.reverse()
    (checkout / "ignored.log").write_bytes(b"irrelevant")
    assert startup_identity() == edited
    module.write_bytes(b"third")
    again = startup_identity()
    added = checkout / "new.py"
    added.write_bytes(b"private")
    extra = startup_identity()
    files[0] = b"src/mediatrack_forge/renamed.py"
    added.rename(checkout / "renamed.py")
    renamed = startup_identity()
    module.unlink()
    deleted = startup_identity()
    builds = [clean, edited, again, extra, renamed, deleted]
    assert len({b.fingerprint for b in builds}) == len(builds)
    assert all("private" not in b.details and len(b.details.encode()) < 128 for b in builds)
    assert source_identity(False)["source_fingerprint"] == deleted.fingerprint


@pytest.mark.parametrize(
    "error",
    [
        FileNotFoundError("private"),
        subprocess.TimeoutExpired("private", 2),
        subprocess.CalledProcessError(1, "private"),
    ],
)
def test_unavailable_git_is_optional_only_at_startup(
    checkout: Path, monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    def unavailable(*args: object, **kwargs: object) -> bytes:
        assert kwargs["timeout"] == 2 and kwargs["stderr"] == subprocess.DEVNULL
        raise error

    monkeypatch.setattr(subprocess, "check_output", unavailable)
    build = startup_identity()
    assert build == BuildIdentity(False)
    assert "private" not in build.details and "unknown" in build.details
    with pytest.raises(type(error)):
        source_identity(True)


def test_invalid_revision_and_missing_checkout_degrade_safely(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        build_identity,
        "_git",
        lambda _, cmd, *args: b"private\n" if cmd == "rev-parse" else b"file\0",
    )
    assert startup_identity() == BuildIdentity(False)
    (checkout.parents[1] / ".git").rmdir()
    monkeypatch.setattr(build_identity, "_git", lambda *_: pytest.fail("No checkout"))
    assert startup_identity() == BuildIdentity(False)


@pytest.mark.parametrize("dirty", [True, False])
def test_frozen_offline_round_trip_and_malformed_resources(
    checkout: Path, monkeypatch: pytest.MonkeyPatch, dirty: bool
) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(build_identity, "_git", lambda *_: pytest.fail("Frozen Git access"))
    expected = BuildIdentity(True, "a" * 40, dirty, "b" * 12)
    target = checkout / build_identity.RESOURCE
    assert startup_identity() == BuildIdentity(True)
    target.write_bytes(expected.encoded())
    assert startup_identity() == expected
    assert "Packaged" in expected.header and expected.header.endswith("dirty" if dirty else "clean")
    for bad in (
        {"version": "private"},
        {"source_commit": "a" * 40 + "\nprivate"},
        {"source_fingerprint": "private"},
        {"source_dirty": 1},
        {"source_dirty": "false"},
        {"extra": "private"},
    ):
        target.write_text(json.dumps({**expected.metadata(), **bad}, sort_keys=True))
        assert startup_identity() == BuildIdentity(True)
    for raw in (b"\xff", b"{}", b"null", b"[" * 1024, expected.encoded() + b" " * 1024):
        target.write_bytes(raw)
        assert startup_identity() == BuildIdentity(True)
