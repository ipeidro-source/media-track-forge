"""Translate a bounded failed process capture into allowlisted technical evidence."""

import re
from collections import Counter
from collections.abc import Iterable

from mediatrack_forge.domain.execution import FFmpegCategory as Category
from mediatrack_forge.domain.execution import FFmpegDiagnostic

# Specific operating system errors outrank muxer consequences. Generic I/O
# reports and timestamp warnings alone are weaker evidence than direct errors.
_SIGNATURES = (
    (4, Category.NO_SPACE_LEFT, r"(?:^|: )no space left on device\b", "Device has no space left."),
    (
        4,
        Category.PERMISSION_DENIED,
        r"(?:^|: )(?:permission denied|access is denied)\b",
        "File access denied.",
    ),
    (
        3,
        Category.MISSING_TIMESTAMPS,
        r"^(?:can't|cannot) write packet with unknown timestamp\b",
        "Packet write failed because its timestamp was unknown.",
    ),
    (
        3,
        Category.NON_MONOTONIC_TIMESTAMPS,
        r"^(?:application provided invalid,? )?non[- ]monotonically increasing dts\b",
        "Muxer received non-increasing decoding timestamps.",
    ),
    (
        3,
        Category.UNSUPPORTED_CODEC,
        r"^(?:unknown (?:encoder|decoder|codec)|unsupported codec|could not find tag for codec|"
        r"codec .{1,100} (?:is )?not (?:currently )?supported|"
        r"(?:encoder|decoder) .{1,100} not found)\b",
        "Codec unavailable or unsupported for the requested format.",
    ),
    (
        3,
        Category.UNSUPPORTED_CONTAINER,
        r"^(?:unable to (?:find|choose) (?:an? )?(?:suitable )?output format|"
        r"requested output format .{1,100} is not (?:known|a suitable output format)|"
        r"unknown (?:input|output) format|unsupported (?:container|output format))\b",
        "Container format unavailable or unsupported.",
    ),
    (
        2,
        Category.INVALID_MEDIA_DATA,
        r"(?:^|: )(?:invalid data found when processing input|moov atom not found|"
        r"ebml header parsing failed)\b",
        "Invalid media data or container header.",
    ),
    (
        1,
        Category.INPUT_READ_ERROR,
        r"^(?:error (?:opening input|reading (?:from )?(?:input|header|packet)|during demuxing)|"
        r"input read error|failed to read (?:input|packet))\b",
        "Input could not be opened or read.",
    ),
    (
        1,
        Category.OUTPUT_WRITE_ERROR,
        r"^(?:error (?:opening output|writing (?:to )?(?:output|header|trailer|packet)|"
        r"muxing a packet|"
        r"submitting a packet to the muxer)|could not write header|"
        r"av_interleaved_write_frame\(\)|output write error)\b",
        "Output could not be opened or written.",
    ),
    (
        0,
        Category.NON_MONOTONIC_TIMESTAMPS,
        r"^non[- ]monoton(?:ic|ous) dts\b",
        "Decoding timestamps were out of order.",
    ),
    (
        0,
        Category.MISSING_TIMESTAMPS,
        r"^timestamps are unset in a packet for stream [0-9]{1,5}(?=[.,:\s]|$)",
        "Packet timestamps were unset.",
    ),
)

_PREFIX = re.compile(r"^(?:\[[^\]\r\n]{1,96}\]\s*)+")
_STREAM = re.compile(
    r"(?:unset in a packet for|dts (?:in|to muxer in)|unknown timestamp for) "
    r"(?:output )?stream (?:0:)?([0-9]{1,5})(?=[.,;\s]|:\s|$)"
)


def _safe_version(version: str | None) -> str | None:
    """Keep numeric releases or snapshot identifiers, omitting vendor suffixes."""
    if version is None:
        return None
    match = re.match(
        r"(?:[0-9]{1,3}(?:\.[0-9]{1,3}){1,2}|N-[0-9]{1,8}-g[0-9a-f]{7,40})(?=[-+]|$)", version
    )
    return match[0] if match else None


def _bounded_excerpt(lines: Iterable[str]) -> tuple[str, bool]:
    """Keep whole reconstructed lines, counting encoded newlines in the budget."""
    kept: list[str] = []
    size = 0
    for line in lines:
        size += len(line.encode("utf-8")) + bool(kept)
        if len(kept) == 12 or size > 4096:
            return "\n".join(kept), True
        kept.append(line)
    return "\n".join(kept), False


def diagnose_failure(
    stderr: bytes | bytearray, return_code: int | None, version: str | None = None
) -> FFmpegDiagnostic:
    """Classify a nonzero exit without retaining any substring of stderr."""
    evidence: list[tuple[int, Category, str, int | None]] = []
    for raw in stderr.splitlines():
        line = raw.decode("utf-8", errors="replace").strip().lower()
        if "\ufffd" in line or "\x00" in line or "[warning]" in line:
            continue
        message = _PREFIX.sub("", line)
        if not message or message.startswith(("warning:", "title:", "comment:", "metadata:")):
            continue
        for rank, category, pattern, template in _SIGNATURES:
            if re.search(pattern, message):
                index = None
                if category in (Category.MISSING_TIMESTAMPS, Category.NON_MONOTONIC_TIMESTAMPS):
                    stream = _STREAM.search(message)
                    if stream and int(stream[1]) <= 65535:
                        index = int(stream[1])
                evidence.append((rank, category, template, index))
                break

    safe_version = _safe_version(version)
    if not evidence:
        return FFmpegDiagnostic(return_code, version=safe_version)
    strongest = max(item[0] for item in evidence)
    causes = {category for rank, category, _, _ in evidence if rank == strongest}
    if len(causes) != 1:
        return FFmpegDiagnostic(return_code, version=safe_version)
    cause = causes.pop()
    indices = {i for _, c, _, i in evidence if c == cause and i is not None}
    counts = Counter(template for _, c, template, _ in evidence if c == cause)
    excerpt, truncated = _bounded_excerpt(
        template if count == 1 else f"{template} (×{count})" for template, count in counts.items()
    )
    return FFmpegDiagnostic(
        return_code,
        cause,
        safe_version,
        indices.pop() if len(indices) == 1 else None,
        excerpt,
        truncated,
        unknown_timestamp_write=(
            cause == Category.MISSING_TIMESTAMPS
            and strongest == 3
            and all(
                category in (Category.MISSING_TIMESTAMPS, Category.OUTPUT_WRITE_ERROR)
                for _, category, _, _ in evidence
            )
        ),
    )
