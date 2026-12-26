"""Inspect PE identity, resources, notices and frozen code privacy before execution."""

import argparse
import io
import marshal
import os
import re
import struct
import sys
import types
import zipfile
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]


def check_code(code: Any) -> None:
    """Reject absolute source filenames in a code object and in the ones it contains."""
    if not isinstance(code, types.CodeType):
        return
    name = code.co_filename
    if PureWindowsPath(name).is_absolute() or PurePosixPath(name).is_absolute():
        raise ValueError("A frozen code object contains an absolute source filename.")
    for value in code.co_consts:
        check_code(value)


def check_payload(raw: bytes) -> None:
    """Reject private build identifiers and credentials, also inside nested ZIP files."""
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


def check_icons(ico: bytes, groups: list[bytes], frames: dict[int, bytes]) -> None:
    """Compare the PE group and every referenced RT_ICON with the shipped ICO."""
    from scripts.generate_icon import SIZES

    header = struct.pack("<HHH", 0, 1, len(SIZES))
    if (
        not ico.startswith(header)
        or len(groups) != 1
        or not groups[0].startswith(header)
        or len(groups[0]) != 6 + 14 * len(SIZES)
        or len(frames) != len(SIZES)
    ):
        raise ValueError("Missing or unexpected application icon resources.")
    for index, size in enumerate(SIZES):
        entry = ico[6 + index * 16 : 6 + (index + 1) * 16]
        group = groups[0][6 + index * 14 : 6 + (index + 1) * 14]
        length, offset = struct.unpack_from("<II", entry, 8)
        identifier = struct.unpack_from("<H", group, 12)[0]
        frame = ico[offset : offset + length]
        if (
            entry[:8] != struct.pack("<4BHH", size % 256, size % 256, 0, 0, 1, 32)
            or entry[:12] != group[:12]
            or not frame.startswith(struct.pack("<IIIHH", 40, size, size * 2, 1, 32))
            or len(frame) != length
            or frames.get(identifier) != frame
        ):
            raise ValueError(f"Incorrect {size}px application icon.")


def verify(executable: Path, mode: str) -> None:
    """Check the PE identity, resources, notices and privacy of a built executable."""
    import pefile
    from PyInstaller.archive.readers import CArchiveReader

    from mediatrack_forge import __version__
    from mediatrack_forge.build_identity import RESOURCE, checkout_identity
    from mediatrack_forge.distribution_metadata import FILENAME, resource_strings, version_tuple

    if executable.name != FILENAME:
        raise ValueError("Incorrect executable filename.")
    icon_name = "mediatrack_forge/app.ico"
    icon = (ROOT / "src" / icon_name).read_bytes()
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
        groups: list[bytes] = []
        frames: dict[int, bytes] = {}
        for entry in image.DIRECTORY_ENTRY_RESOURCE.entries:
            if entry.id in (3, 14, 24):  # RT_ICON, RT_GROUP_ICON, RT_MANIFEST
                for resource in entry.directory.entries:
                    for language in resource.directory.entries:
                        info = language.data.struct
                        data = image.get_data(info.OffsetToData, info.Size)
                        if entry.id == 3:
                            if resource.id in frames:
                                raise ValueError("Duplicate icon resource.")
                            frames[resource.id] = data
                        elif entry.id == 14:
                            groups.append(data)
                        else:
                            manifests.append(data)
        check_icons(icon, groups, frames)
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
    identity_name = f"mediatrack_forge/{RESOURCE}"
    required = [
        identity_name,
        icon_name,
        f"mediatrack_forge-{__version__}.dist-info/METADATA",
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
        if name == icon_name and raw != icon:
            raise ValueError("Bundled desktop icon differs from the executable icon.")
        if name == identity_name and raw != checkout_identity(ROOT, packaged=True).encoded():
            raise ValueError("Bundled identity differs from the current source.")
        if name.startswith("notices/"):
            companion = executable.parent / Path(name).name
            if not companion.is_file() or companion.read_bytes() != raw:
                raise ValueError("A companion notice differs from the bundled notice.")
    check_payload(executable.read_bytes())


def main() -> None:
    """Verify one executable and report failures without private details."""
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
