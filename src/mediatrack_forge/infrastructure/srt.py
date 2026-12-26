"""Bounded explicit SRT input decoding and separate strict UTF-8 output validation."""

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from mediatrack_forge.application.inspection import InvalidInputError, snapshot_source
from mediatrack_forge.domain.execution import ExecutionFailure
from mediatrack_forge.domain.media import MediaSource
from mediatrack_forge.domain.subtitle_import import ENCODINGS, SubtitleImportError
from mediatrack_forge.domain.subtitles import SubtitleCue

MAX_SRT_BYTES = 8 * 1024 * 1024
MAX_CUES = 100_000
TIMESTAMP = re.compile(r"(\d{1,3}):([0-5]\d):([0-5]\d),(\d{3})")


@dataclass(frozen=True)
class SrtDocument:
    """Validated SRT file with its original identity and normalized UTF-8 content."""

    source: MediaSource
    encoding: str
    source_sha256: str
    normalized: bytes
    cues: tuple[SubtitleCue, ...]

    @property
    def normalized_sha256(self) -> str:
        """Return the SHA-256 of the normalized content."""
        return hashlib.sha256(self.normalized).hexdigest()


def parse_text(text: str) -> tuple[SubtitleCue, ...]:
    """Parse decoded SRT text into cues.

    Raises:
        SubtitleImportError: If a cue is invalid or there are too many.
    """
    if any((ord(c) < 32 and c not in "\n\r\t") or 127 <= ord(c) <= 159 for c in text):
        raise SubtitleImportError("SRT_CUE_INVALID")
    cues = []
    for number, block in enumerate(re.split(r"\n(?:[ \t]*\n)+", text.strip()), 1):
        if number > MAX_CUES:
            raise SubtitleImportError("SRT_LIMIT_EXCEEDED")
        lines = block.splitlines()
        if lines and lines[0].strip().isdigit():
            lines = lines[1:]
        if len(lines) < 2:
            raise SubtitleImportError("SRT_STRUCTURE_INVALID", cue=number)
        parts = re.split(r"[ \t]*-->[ \t]*", lines[0].strip())
        if len(parts) != 2:
            raise SubtitleImportError("SRT_STRUCTURE_INVALID", cue=number)
        times = []
        for part in parts:
            match = TIMESTAMP.fullmatch(part)
            if match is None:
                raise SubtitleImportError("SRT_CUE_INVALID", cue=number)
            h, m, s, ms = map(int, match.groups())
            times.append(((h * 60 + m) * 60 + s) * 1000 + ms)
        content = "\n".join(lines[1:]).strip()
        if times[0] >= times[1] or not content:
            raise SubtitleImportError("SRT_CUE_INVALID", cue=number)
        cues.append(SubtitleCue(times[0], times[1], content))
    return tuple(cues)


def read_srt(
    path: Path, encoding: str | None = None, *, expected_sha256: str | None = None
) -> SrtDocument:
    """Read, decode and validate an SRT file that must not change meanwhile.

    Without an encoding, only UTF-8 or a Unicode byte order mark is accepted.

    Raises:
        SubtitleImportError: If the file, its encoding or its hash is not valid.
    """
    if encoding is not None and encoding not in ENCODINGS:
        raise SubtitleImportError("SRT_ENCODING_UNSUPPORTED")
    try:
        before = snapshot_source(path)
        if path.suffix.lower() != ".srt":
            raise SubtitleImportError("SRT_STRUCTURE_INVALID")
        if before.size_bytes == 0:
            raise SubtitleImportError("SRT_STRUCTURE_INVALID")
        if before.size_bytes > MAX_SRT_BYTES:
            raise SubtitleImportError("SRT_LIMIT_EXCEEDED")
        with before.path.open("rb") as file:
            data = file.read(MAX_SRT_BYTES + 1)
        if len(data) > MAX_SRT_BYTES:
            raise SubtitleImportError("SRT_LIMIT_EXCEEDED")
        if snapshot_source(path) != before:
            raise SubtitleImportError("SRT_SOURCE_CHANGED")
    except (OSError, InvalidInputError):
        raise SubtitleImportError("SRT_UNREADABLE") from None
    original_hash = hashlib.sha256(data).hexdigest()
    if expected_sha256 is not None and original_hash != expected_sha256:
        raise SubtitleImportError("SRT_SOURCE_CHANGED")
    unsupported = (
        b"\xff\xfe\0\0",
        b"\0\0\xfe\xff",
        b"+/v8",
        b"+/v9",
        b"+/v+",
        b"+/v/",
        b"\xf7\x64\x4c",
        b"\x0e\xfe\xff",
        b"\xfb\xee\x28",
        b"\x84\x31\x95\x33",
    )
    if data.startswith(unsupported):
        raise SubtitleImportError("SRT_ENCODING_UNSUPPORTED")
    detected = None
    for bom, name in (
        (b"\xef\xbb\xbf", "utf-8-sig"),
        (b"\xff\xfe", "utf-16-le"),
        (b"\xfe\xff", "utf-16-be"),
    ):
        if data.startswith(bom):
            detected = name
            data_text = data[len(bom) :]
            break
    else:
        data_text = data
    if detected and encoding not in (None, detected):
        raise SubtitleImportError("SRT_ENCODING_INVALID")
    effective = detected or encoding or "utf-8"
    if effective.startswith("utf-16") and detected is None:
        raise SubtitleImportError("SRT_ENCODING_INVALID")
    try:
        text = data_text.decode(effective, errors="strict")
    except UnicodeError:
        raise SubtitleImportError(
            "SRT_ENCODING_REQUIRED"
            if encoding is None and detected is None
            else "SRT_ENCODING_INVALID"
        ) from None
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if len(text) > MAX_SRT_BYTES:
        raise SubtitleImportError("SRT_LIMIT_EXCEEDED")
    normalized = text.encode("utf-8")
    if len(normalized) > MAX_SRT_BYTES:
        raise SubtitleImportError("SRT_LIMIT_EXCEEDED")
    cues = parse_text(text)
    try:
        if snapshot_source(path) != before:
            raise SubtitleImportError("SRT_SOURCE_CHANGED")
    except InvalidInputError:
        raise SubtitleImportError("SRT_SOURCE_CHANGED") from None
    return SrtDocument(before, effective, original_hash, normalized, cues)


def validate_srt(path: Path, *, require_suffix: bool = True) -> tuple[SubtitleCue, ...]:
    """Return the cues of a bounded, valid UTF-8 SRT file."""
    try:
        before = snapshot_source(path)
        if (
            require_suffix and path.suffix.lower() != ".srt"
        ) or not 0 < before.size_bytes <= MAX_SRT_BYTES:
            raise ValueError
        with path.open("rb") as file:
            data = file.read(MAX_SRT_BYTES + 1)
        if len(data) > MAX_SRT_BYTES:
            raise ValueError
        text = data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
        if "\x00" in text:
            raise ValueError
        cues = parse_text(text)
        if snapshot_source(path) != before:
            raise ValueError
        return cues
    except SubtitleImportError as exc:
        raise ExecutionFailure("INVALID_EXTERNAL_SRT") from exc
    except (OSError, ValueError, UnicodeError) as exc:
        raise ExecutionFailure("INVALID_EXTERNAL_SRT") from exc
