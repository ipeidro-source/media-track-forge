"""Positive evidence for empty video slots in classic indexed AVI files."""

import hashlib
import struct
import time
from pathlib import Path
from typing import BinaryIO

from mediatrack_forge.application.control import CancellationToken

MAX_INDEX = 16 * 1024 * 1024
MAX_SLOTS = 64
MAX_HEADERS = 1024


def _check(condition: bool) -> None:
    if not condition:
        raise ValueError("Unverified AVI slot evidence.")


class _Reader:
    """Bound seeks, bytes and elapsed time independently of container declarations."""

    def __init__(
        self, file: BinaryIO, size: int, deadline: float, cancellation: CancellationToken | None
    ) -> None:
        self.file = file
        self.size = size
        self.deadline = deadline
        self.cancellation = cancellation
        self.headers = MAX_HEADERS

    def poll(self) -> None:
        if self.cancellation:
            self.cancellation.check()
        if time.monotonic() >= self.deadline:
            raise ValueError("AVI evidence deadline exceeded.")

    def read(self, offset: int, length: int, *, index: bool = False) -> bytes:
        self.poll()
        if not index:
            self.headers -= 1
            _check(self.headers >= 0 and length <= 12)
        _check(0 <= offset <= self.size - length and 0 < length <= 65536)
        self.file.seek(offset)
        data = self.file.read(length)
        self.poll()
        _check(len(data) == length)
        return data

    def locations(self) -> tuple[int, int, int, int]:
        tag, size, form = struct.unpack("<4sI4s", self.read(0, 12))
        _check(tag == b"RIFF" and form == b"AVI " and size + 8 == self.size)
        movi = end = idx = length = 0
        pos = 12
        while pos < self.size:
            tag, n = struct.unpack("<4sI", self.read(pos, 8))
            stop = pos + 8 + n
            _check(stop <= self.size)
            if tag == b"LIST":
                _check(n >= 4)
                if self.read(pos + 8, 4) == b"movi":
                    _check(not movi)
                    movi, end = pos + 8, stop
            if tag == b"idx1":
                _check(bool(movi) and not idx and 0 < n <= MAX_INDEX and n % 16 == 0)
                idx, length = pos + 8, n
            pos = stop + (n & 1)
        _check(pos == self.size and bool(idx))
        return movi, end, idx, length

    def physical_chain(self, start: int, stop: int, empty: int, video: bytes) -> None:
        """Walk physical headers between two measured nonempty video chunks."""
        found = False
        pos = start
        while pos < stop:
            tag, size = struct.unpack("<4sI", self.read(pos, 8))
            if pos == empty:
                _check(tag == video and size == 0)
                found = True
            else:
                _check(tag == b"JUNK" or tag[2:] == b"wb")
            pos += 8 + size + (size & 1)
        _check(found and pos == stop)


def verify_slots(
    path: Path,
    size: int,
    video_index: int,
    slots: int,
    gaps: set[int],
    positions: bytes,
    deadline: float,
    cancellation: CancellationToken | None,
) -> None:
    """Match the entire video index to measured packet boundaries and isolated holes."""
    _check(0 < len(gaps) <= MAX_SLOTS and 0 <= video_index <= 99)
    video = f"{video_index:02d}dc".encode("ascii")
    with path.open("rb") as file:
        reader = _Reader(file, size, deadline, cancellation)
        movi, end, index, length = reader.locations()
        fingerprint = hashlib.sha256()
        slot = 0
        previous = previous_size = previous_end = empty = 0
        cursor = movi + 4
        for offset in range(0, length, 65536):
            block = reader.read(index + offset, min(65536, length - offset), index=True)
            for tag, flags, relative, n in struct.iter_unpack("<4sIII", block):
                pos = movi + relative
                _check(cursor <= pos and pos + 8 + n <= end)
                while cursor < pos:
                    skipped, pad = struct.unpack("<4sI", reader.read(cursor, 8))
                    _check(skipped == b"JUNK")
                    cursor += 8 + pad + (pad & 1)
                _check(cursor == pos)
                cursor = pos + 8 + n + (n & 1)
                if tag != video:
                    _check(tag[:2].isdigit() and tag[2:] == b"wb")
                    continue
                _check((slot in gaps) == (n == 0))
                if n == 0:
                    _check(bool(previous_end) and not empty and flags == 0)
                    empty = pos
                else:
                    fingerprint.update(struct.pack("<QQ", pos + 8, n))
                    if empty:
                        _check(
                            reader.read(previous, 8) == struct.pack("<4sI", video, previous_size)
                        )
                        reader.physical_chain(previous_end, pos, empty, video)
                        _check(reader.read(pos, 8) == struct.pack("<4sI", video, n))
                        empty = 0
                    previous, previous_size, previous_end = pos, n, cursor
                slot += 1
        reader.poll()
        _check(not empty and cursor == end and slot == slots and fingerprint.digest() == positions)
