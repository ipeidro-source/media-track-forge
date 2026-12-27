"""Prepare tested portable review artifacts and checksums; never publish a Release."""

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from importlib.metadata import version as package_version
from pathlib import Path, PurePosixPath
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]


def sha256(path: Path) -> str:
    """Return the hexadecimal SHA-256 of a file."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def validate_zip(path: Path, destination: Path) -> Path:
    """Check a portable ZIP, extract it and return the path of its executable.

    Raises:
        ValueError: If the archive is unsafe, oversized or does not match its inventory.
    """
    with ZipFile(path) as archive:
        infos = archive.infolist()
        names = [item.filename for item in infos]
        if (
            not infos
            or len(names) != len(set(n.casefold() for n in names))
            or sum(i.file_size for i in infos) > 512 * 1024 * 1024
        ):
            raise ValueError("Invalid, duplicate or oversized portable archive.")
        for info in infos:
            name = PurePosixPath(info.filename)
            if (
                name.is_absolute()
                or ".." in name.parts
                or "\\" in info.filename
                or ":" in info.filename
                or not name.parts
                or name.parts[0] != "MediaTrackForge"
                or info.external_attr >> 16 & 0o170000 == 0o120000
            ):
                raise ValueError("Unsafe portable archive path.")
        manifest_name = "MediaTrackForge/FILES.json"
        if manifest_name not in names:
            raise ValueError("Portable archive manifest is missing.")
        manifest = json.loads(archive.read(manifest_name))
        if set(manifest) != set(names) - {manifest_name}:
            raise ValueError("Portable archive contents do not match the manifest.")
        for name, digest in manifest.items():
            if hashlib.sha256(archive.read(name)).hexdigest() != digest:
                raise ValueError("Portable archive checksum mismatch.")
        if "MediaTrackForge/MediaTrackForge.exe" not in manifest:
            raise ValueError("Portable executable is missing.")
        archive.extractall(destination)
    return destination / "MediaTrackForge/MediaTrackForge.exe"


def source_identity(require_clean: bool) -> dict[str, object]:
    """Return the identity of the checkout, including the head commit of a pull request."""
    from mediatrack_forge.build_identity import checkout_identity

    identity = checkout_identity(ROOT, packaged=True)
    head = os.environ.get("SOURCE_HEAD_SHA", identity.commit or "")
    if not re.fullmatch(r"[0-9a-f]{40}", head) or (require_clean and identity.dirty):
        raise ValueError("Artifact source identity is invalid or the checkout is dirty.")
    return {**identity.metadata(), "source_head_commit": head}


def verify_checksums(directory: Path) -> None:
    """Check that ``SHA256SUMS.txt`` lists exactly the files of a directory."""
    manifest = directory / "SHA256SUMS.txt"
    expected = {}
    for line in manifest.read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        if name in expected or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("Invalid artifact checksum manifest.")
        expected[name] = digest
    actual = {
        p.relative_to(directory).as_posix(): sha256(p)
        for p in directory.rglob("*")
        if p.is_file() and p != manifest
    }
    if expected != actual:
        raise ValueError("Final artifacts do not match their checksums.")


def package(*, require_clean: bool = False) -> Path:
    """Package the tested distributions, test the actual ZIP and return the final directory."""
    from mediatrack_forge import __version__
    from scripts.check_windows_exe import check_payload, verify
    from scripts.smoke_windows import smoke

    identity = source_identity(require_clean)
    final = ROOT / "dist/final"
    if final.exists() and any(final.iterdir()):
        raise ValueError("Final artifact directory must be empty before packaging.")
    final.mkdir(parents=True, exist_ok=True)
    onedir = ROOT / "dist/onedir/MediaTrackForge"
    onefile = ROOT / "dist/onefile/MediaTrackForge.exe"
    verify(onedir / "MediaTrackForge.exe", "onedir")
    verify(onefile, "onefile")
    # These are the exact bytes that will be made downloadable, not rebuilds.
    onedir_evidence = smoke(onedir / "MediaTrackForge.exe", "onedir")
    onefile_evidence = smoke(onefile, "onefile")
    standalone = final / "onefile"
    standalone.mkdir(exist_ok=True)
    shutil.copyfile(onefile, standalone / onefile.name)
    for file in (ROOT / "build/onefile/notices").iterdir():
        shutil.copyfile(file, standalone / file.name)
    bundle = final / f"MediaTrackForge-{__version__}-Windows-x64-portable.zip"
    manifest = {}
    with ZipFile(bundle, "w", compression=ZIP_DEFLATED) as archive:
        for file in sorted(onedir.rglob("*")):
            if not file.is_file():
                continue
            name = "MediaTrackForge/" + file.relative_to(onedir).as_posix()
            raw = file.read_bytes()
            check_payload(raw)
            manifest[name] = hashlib.sha256(raw).hexdigest()
            info = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            archive.writestr(info, raw)
        archive.writestr("MediaTrackForge/FILES.json", json.dumps(manifest, sort_keys=True))
    with tempfile.TemporaryDirectory(prefix="mtf-zip-verification-") as temporary:
        extracted = validate_zip(bundle, Path(temporary))
        verify(extracted, "onedir")
        zip_evidence = smoke(extracted, "onedir")
    provenance = {
        "schema_version": 1,
        **identity,
        "python": sys.version.split()[0],
        "pyinstaller": package_version("pyinstaller"),
        "uv": (ROOT / "tools/uv/version").read_text(encoding="utf-8").strip(),
        "validation": {
            "onedir": "passed",
            "onefile": "passed",
            "extracted_zip": "passed",
            "real_packaged_operations": 6,
        },
        "console_policy": {
            "onedir": onedir_evidence["console_subprocesses"],
            "onefile": onefile_evidence["console_subprocesses"],
            "extracted_zip": zip_evidence["console_subprocesses"],
        },
        "artifacts": {
            "onefile/MediaTrackForge.exe": sha256(standalone / onefile.name),
            bundle.name: sha256(bundle),
        },
    }
    (final / "PROVENANCE.json").write_text(
        json.dumps(provenance, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    files = sorted(p for p in final.rglob("*") if p.is_file() and p.name != "SHA256SUMS.txt")
    # LF endings on Windows too: sha256sum rejects CRLF.
    (final / "SHA256SUMS.txt").write_text(
        "".join(sha256(p) + "  " + p.relative_to(final).as_posix() + "\n" for p in files),
        encoding="utf-8",
        newline="\n",
    )
    for file in files:
        check_payload(file.read_bytes())
    verify_checksums(final)
    return final


def main() -> None:
    """Package the release files and report failures without private details."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-clean", action="store_true")
    args = parser.parse_args()
    try:
        package(require_clean=args.require_clean)
    except Exception:
        raise SystemExit("Portable artifact validation failed; no upload is authorized.") from None
    print("Final EXE, extracted portable ZIP, notices, provenance and SHA-256 checks passed.")


if __name__ == "__main__":
    main()
