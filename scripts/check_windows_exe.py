"""Inspect PE identity, resources, notices and frozen code privacy before execution."""

import argparse
import io
import marshal
import os
import re
import sys
import types
import zipfile
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]


def check_code(code: Any) -> None:
    if not isinstance(code, types.CodeType):
        return
    name = code.co_filename
    if PureWindowsPath(name).is_absolute() or PurePosixPath(name).is_absolute():
        raise ValueError("A frozen code object contains an absolute source filename.")
    for value in code.co_consts:
        check_code(value)


def check_payload(raw: bytes) -> None:
    for private in (str(Path.home()), str(ROOT), os.environ.get("COMPUTERNAME", "")):
        if not private:
            continue
        for spelling in {private, private.replace("\\", "/"), private.replace("/", "\\")}:
            if any(
                spelling.encode(encoding).lower() in raw.lower()
                for encoding in ("utf-8", "utf-16le")
            ):
                raise ValueError("An artifact contains a private build identifier.")
    if re.search(rb"gh[pousr]_[A-Za-z0-9]{20,}|AKIA[A-Z0-9]{16}", raw):
        raise ValueError("An artifact contains a credential-shaped value.")
    if raw.startswith(b"PK\x03\x04"):
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            for name in archive.namelist():
                payload = archive.read(name)
                check_payload(payload)
                if name.endswith(".pyc"):
                    check_code(marshal.loads(payload[16:]))


def verify(executable: Path, mode: str) -> None:
    import pefile
    from PyInstaller.archive.readers import CArchiveReader

    from mediatrack_forge.distribution_metadata import FILENAME, resource_strings, version_tuple

    if executable.name != FILENAME:
        raise ValueError("Incorrect executable filename.")
    with pefile.PE(str(executable)) as image:
        if image.FILE_HEADER.Machine != 0x8664 or image.OPTIONAL_HEADER.Subsystem != 2:
            raise ValueError("Expected a Windows x64 GUI executable.")
        strings: dict[str, str] = {}
        for group in getattr(image, "FileInfo", []):
            for entry in group:
                for table in getattr(entry, "StringTable", []):
                    strings.update({k.decode(): v.decode() for k, v in table.entries.items()})
        if any(strings.get(k) != value for k, value in resource_strings().items()):
            raise ValueError("Windows version-resource identity does not match the application.")
        major, minor, patch, revision = version_tuple()
        fixed = image.VS_FIXEDFILEINFO[0]
        for prefix in ("File", "Product"):
            if (
                getattr(fixed, prefix + "VersionMS") != major << 16 | minor
                or getattr(fixed, prefix + "VersionLS") != patch << 16 | revision
            ):
                raise ValueError("Fixed PE version does not match the canonical version.")
        manifests = []
        for entry in image.DIRECTORY_ENTRY_RESOURCE.entries:
            if entry.id == 24:
                for resource in entry.directory.entries:
                    for language in resource.directory.entries:
                        info = language.data.struct
                        manifests.append(image.get_data(info.OffsetToData, info.Size))
        if not manifests or any(b'level="asInvoker"' not in manifest for manifest in manifests):
            raise ValueError("The executable must use ordinary-user execution level.")
    archive = CArchiveReader(str(executable))
    for name in archive.toc:
        if name == "PYZ.pyz":
            pyz = archive.open_embedded_archive(name)
            for module in pyz.toc:
                code = pyz.extract(module)
                if isinstance(code, types.CodeType):
                    check_code(code)
                    check_payload(marshal.dumps(code))
            continue
        raw = archive.extract(name)
        if raw:
            check_payload(raw)
    internal = executable.parent / "_internal"
    if mode == "onedir":
        for file in internal.rglob("*"):
            if file.is_file():
                if file.name.lower() in ("ffmpeg.exe", "ffprobe.exe"):
                    raise ValueError("External media tools must not be bundled.")
                check_payload(file.read_bytes())
    required = [
        "notices/LICENSE.txt",
        "notices/THIRD_PARTY_NOTICES.txt",
        "notices/THIRD_PARTY_COMPONENTS.json",
        "notices/PORTABLE-USAGE.md",
        "customtkinter/assets/themes/blue.json",
        "customtkinter/assets/fonts/Roboto/Roboto-Regular.ttf",
        "_tcl_data/init.tcl",
        "_tk_data/tk.tcl",
    ]
    normalized = {name.replace("\\", "/"): name for name in archive.toc}
    if any(Path(name).name.lower() in ("ffmpeg.exe", "ffprobe.exe") for name in normalized):
        raise ValueError("External tools were bundled.")
    for name in required:
        raw = (
            (internal / name).read_bytes()
            if mode == "onedir"
            else archive.extract(normalized[name])
        )
        if not raw:
            raise ValueError("A required bundled resource is empty.")
        if name.startswith("notices/"):
            companion = executable.parent / Path(name).name
            if not companion.is_file() or companion.read_bytes() != raw:
                raise ValueError("A companion notice differs from the bundled notice.")
    check_payload(executable.read_bytes())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--executable", type=Path, required=True)
    parser.add_argument("--mode", choices=("onedir", "onefile"), required=True)
    args = parser.parse_args()
    try:
        verify(args.executable, args.mode)
    except Exception:
        raise SystemExit(
            "Executable identity/resource/privacy validation failed; inspect privately."
        ) from None
    print(
        "Verified x64 GUI PE identity/version, resources, notices "
        "and private-build-identifier checks."
    )


if __name__ == "__main__":
    main()
