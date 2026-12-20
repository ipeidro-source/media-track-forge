"""Verify the checked-in DIBs and the expected Windows resource mapping."""

import struct
from pathlib import Path

import pytest

from scripts.check_windows_exe import check_icons


def test_icon_frames_and_pe_resource_identity() -> None:
    root = Path(__file__).resolve().parents[2]
    png = (root / "img/icon.png").read_bytes()
    assert struct.unpack_from(">II", png, 16) == (512, 512)
    ico = (root / "src/mediatrack_forge/app.ico").read_bytes()
    group = ico[:6]
    frames = {}
    for index, size in enumerate((16, 20, 24, 32, 40, 48, 64, 96, 128, 256)):
        entry = ico[6 + index * 16 : 6 + (index + 1) * 16]
        length, offset = struct.unpack_from("<II", entry, 8)
        assert length == 40 + size * (size * 4 + ((size + 31) // 32) * 4)
        identifier = index + 1
        group += entry[:12] + struct.pack("<H", identifier)
        frames[identifier] = ico[offset : offset + length]
    check_icons(ico, [group], frames)
    with pytest.raises(ValueError):
        check_icons(ico, [], frames)
    with pytest.raises(ValueError):
        check_icons(ico, [group[:-2] + b"\x01\x00"], frames)
    frames[1] = frames[1][:-1]
    with pytest.raises(ValueError):
        check_icons(ico, [group], frames)
