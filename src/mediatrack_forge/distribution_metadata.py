"""One version source and neutral application identity for Windows resources."""

import re

from mediatrack_forge import __version__

NAME = "MediaTrackForge"
FILENAME = NAME + ".exe"
PUBLISHER = "MediaTrack Forge contributors"


def version_tuple() -> tuple[int, int, int, int]:
    """Return the version as the four numbers of a Windows resource."""
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", __version__):
        raise ValueError("Distribution version requires major.minor.patch.")
    parts = tuple(int(p) for p in __version__.split("."))
    if any(p > 65535 for p in parts):
        raise ValueError("Version components exceed Windows resource limits.")
    return parts[0], parts[1], parts[2], 0


def resource_strings() -> dict[str, str]:
    """Return the text fields of the Windows version resource."""
    return {
        "CompanyName": PUBLISHER,
        "FileDescription": "MediaTrack Forge desktop media track manager",
        "FileVersion": __version__,
        "InternalName": NAME,
        "LegalCopyright": "Copyright (c) 2026 " + PUBLISHER,
        "OriginalFilename": FILENAME,
        "ProductName": "MediaTrack Forge",
        "ProductVersion": __version__,
        "Comments": "MIT application; FFmpeg and ffprobe are external dependencies.",
    }


def version_resource() -> str:
    """Return the version resource in the format that PyInstaller reads."""
    items = ",".join(f"StringStruct({k!r}, {v!r})" for k, v in resource_strings().items())
    version = version_tuple()
    return (
        f"VSVersionInfo(ffi=FixedFileInfo(filevers={version!r}, prodvers={version!r}, "
        "mask=0x3f, flags=0, OS=0x40004, fileType=1, subtype=0, date=(0,0)), "
        f"kids=[StringFileInfo([StringTable('040904B0',[{items}])]), "
        "VarFileInfo([VarStruct('Translation',[1033,1200])])])"
    )
