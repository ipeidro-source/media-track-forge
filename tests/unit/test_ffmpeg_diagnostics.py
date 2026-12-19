"""Privacy and classification guarantees for the managed FFmpeg failure boundary."""

import sys
from dataclasses import FrozenInstanceError, fields
from pathlib import Path
from unittest.mock import Mock

import pytest

from mediatrack_forge.domain.execution import (
    ExecutionDiagnostic,
    ExecutionResult,
    FFmpegCategory,
    FFmpegDiagnostic,
)
from mediatrack_forge.infrastructure.ffmpeg_diagnostics import _bounded_excerpt, diagnose_failure
from mediatrack_forge.infrastructure.ffmpeg_process import FFmpegProcessRunner
from mediatrack_forge.ui.failure_report import failure_report

UNSET = b"[matroska @ 000000] Timestamps are unset in a packet for stream 0."
UNKNOWN_TIME = b"Can't write packet with unknown timestamp"
DTS = b"Application provided invalid, non monotonically increasing dts to muxer in stream 2: 8 >= 7"


@pytest.mark.parametrize(
    "stderr, category, index",
    [
        (UNSET, "MISSING_TIMESTAMPS", 0),
        (UNKNOWN_TIME, "MISSING_TIMESTAMPS", None),
        (UNSET + b"\n" + UNKNOWN_TIME, "MISSING_TIMESTAMPS", 0),
        (DTS, "NON_MONOTONIC_TIMESTAMPS", 2),
        (b"Non-monotonous DTS in output stream 0:7; previous: 15", "NON_MONOTONIC_TIMESTAMPS", 7),
        (b"Invalid data found when processing input", "INVALID_MEDIA_DATA", None),
        (b"Could not find tag for codec foo in stream #1", "UNSUPPORTED_CODEC", None),
        (b"Unknown encoder 'private'", "UNSUPPORTED_CODEC", None),
        (b"Unable to choose an output format for 'private'", "UNSUPPORTED_CONTAINER", None),
        (b"Requested output format 'private' is not known.", "UNSUPPORTED_CONTAINER", None),
        (b"private: Permission denied", "PERMISSION_DENIED", None),
        (b"Error writing trailer: No space left on device", "NO_SPACE_LEFT", None),
        (b"Error opening input file private", "INPUT_READ_ERROR", None),
        (b"Error reading packet: Input/output error", "INPUT_READ_ERROR", None),
        (b"Error writing output file: Input/output error", "OUTPUT_WRITE_ERROR", None),
        (b"Input/output error", "UNKNOWN_FFMPEG_ERROR", None),
    ],
)
def test_signatures_and_reports(stderr: bytes, category: str, index: int | None) -> None:
    """Every category has a readable summary and technical evidence."""
    detail = diagnose_failure(stderr, -22)
    assert detail.category == category and detail.stream_index == index
    assert detail.stage == "running" and detail.return_code == -22
    assert detail.excerpt and not detail.truncated
    result = ExecutionResult("failed", (), (), ffmpeg_diagnostic=detail)
    summary = failure_report(result, technical=False)
    report = failure_report(result, technical=True)
    assert summary and report.startswith(summary) and "private" not in report
    assert "FFMPEG_FAILED" in report and category in report and "Return code: -22" in report
    assert "FFmpeg version: unknown" in report


@pytest.mark.parametrize(
    "stderr",
    [
        b"",
        b"\xff\xfe",
        b"unrecognized text",
        UNKNOWN_TIME + b"\xff",
        b"\x00" + UNSET,
        b"Timestamp discontinuity",
        b"Invalid timestamps",
        b"Warning: " + UNKNOWN_TIME,
        b"[muxer @ 000] [warning] " + UNKNOWN_TIME,
        b"Title: Can't write packet with unknown timestamp",
        b"Timestamps are unset in a packet for stream -3",
        b"Timestamps are unset in a packet for stream 123456789",
        UNKNOWN_TIME + b"\n" + DTS,
        b"Permission denied\nNo space left on device",
    ],
)
def test_ambiguous_malformed_or_unrelated_evidence(stderr: bytes) -> None:
    """Unusable lines cannot establish a cause, stream or tool version."""
    assert diagnose_failure(stderr, 1, "private-build") == FFmpegDiagnostic(1)


@pytest.mark.parametrize("reverse", [False, True])
def test_specific_failures_outrank_warnings_and_generic_consequences(reverse: bool) -> None:
    """Order does not promote unrelated warnings or hide specific errors."""
    lines = [UNSET, b"Error writing trailer: Invalid argument", b"No space left on device"]
    result = diagnose_failure(b"\n".join(reversed(lines) if reverse else lines), 1)
    assert result.category == FFmpegCategory.NO_SPACE_LEFT and result.stream_index is None
    assert "timestamp" not in result.excerpt
    assert diagnose_failure(UNSET + b"\n" + DTS, 1).category == "NON_MONOTONIC_TIMESTAMPS"
    assert diagnose_failure(UNSET + b"\n" + UNSET.replace(b"0.", b"3."), 1).stream_index is None


def test_private_values_discarded_from_repr_and_both_reports() -> None:
    """Only numeric evidence and fixed templates cross the infrastructure boundary."""
    sensitive = (
        rb"C:\Users\synthetic\private movie.mkv",
        rb"\\example.invalid\share\private.avi",
        b"/home/synthetic/private",
        b"../private.mkv",
        b"private.mp4",
        b"subtitle cue text",
        b"https://user:pass@example.invalid/private?token=sample",
        b"Authorization: example",
        b"title=sample",
        b"ffmpeg -i synthetic.mp4 -map 0:0",
        b"unknown vendor output",
    )
    detail = diagnose_failure(
        b"\n".join((*sensitive, UNSET, UNKNOWN_TIME + b" private.mp4")), 7, "7.1.2-private"
    )
    assert detail.version == "7.1.2" and detail.stream_index == 0
    for field in fields(detail):
        with pytest.raises(FrozenInstanceError):
            setattr(detail, field.name, None)
    result = ExecutionResult(
        "failed",
        (),
        (ExecutionDiagnostic("FFMPEG_FAILED", "private"),),
        destination=Path("private.mp4"),
        ffmpeg_diagnostic=detail,
    )
    for rendered in (
        repr(detail),
        failure_report(result, technical=True),
        failure_report(result, technical=False),
    ):
        assert all(value.decode() not in rendered for value in sensitive)
        assert "private" not in rendered
    assert diagnose_failure(b"", 1, "N-123456-gabcdef0123-local").version == "N-123456-gabcdef0123"


def test_excerpt_limits_preserve_whole_utf8_lines() -> None:
    """Exact ceilings include separators and truncate without splitting characters."""
    lines = tuple(str(i) for i in range(12))
    assert _bounded_excerpt(lines) == ("\n".join(lines), False)
    assert _bounded_excerpt((*lines, "extra")) == ("\n".join(lines), True)
    line = "é" * 2047
    assert _bounded_excerpt((line, "a")) == (line + "\na", False)
    assert _bounded_excerpt((line, "é")) == (line, True)
    assert _bounded_excerpt(("é" * 2049,)) == ("", True)


@pytest.mark.parametrize("exit_code", [0, 7])
def test_runner_classifies_only_failed_processes(exit_code: int) -> None:
    """A successful process can warn without changing execution status."""
    child = f"import sys; sys.stderr.buffer.write({UNSET!r}); sys.exit({exit_code})"
    outcome = FFmpegProcessRunner().run((sys.executable, "-c", child), 10)
    assert outcome.return_code == exit_code and outcome.safe_to_cleanup
    if exit_code:
        assert outcome.error_code == "FFMPEG_FAILED"
        assert outcome.ffmpeg_diagnostic == diagnose_failure(UNSET, 7)
    else:
        assert outcome.error_code is None and outcome.ffmpeg_diagnostic is None


@pytest.mark.parametrize(
    "target", ["ffmpeg_process.diagnose_failure", "ffmpeg_diagnostics._bounded_excerpt"]
)
def test_classifier_fault_keeps_exit_and_discards_exception(
    target: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Neither vendor text nor exceptions from optional classification escape."""
    broken = Mock(side_effect=RuntimeError("private exception"))
    monkeypatch.setattr("mediatrack_forge.infrastructure." + target, broken)
    child = "import sys; print('private: Permission denied', file=sys.stderr); sys.exit(12)"
    outcome = FFmpegProcessRunner().run((sys.executable, "-c", child), 10)
    broken.assert_called_once()
    assert outcome.safe_to_cleanup and outcome.error_code == "FFMPEG_FAILED"
    assert outcome.ffmpeg_diagnostic == FFmpegDiagnostic(12)
    assert "private" not in repr(outcome)


def test_repeated_templates_keep_order_and_count_without_truncation() -> None:
    """Group safe lines without losing other evidence or inventing a stream index."""
    repeated = diagnose_failure((UNKNOWN_TIME + b"\n") * 2, 1)
    assert repeated.stream_index is None
    line = "Packet write failed because its timestamp was unknown."
    assert repeated.excerpt == f"{line} (×2)"
    mixed = diagnose_failure((UNSET + b"\r\n" + UNKNOWN_TIME + b"\n") * 13 + UNSET, 1)
    assert mixed.excerpt.splitlines() == ["Packet timestamps were unset. (×14)", f"{line} (×13)"]
    assert mixed.stream_index == 0 and not mixed.truncated


@pytest.mark.parametrize(
    "platform, code, expected",
    [
        ("win32", 4294967274, "-22 (Windows: 4294967274)"),
        ("win32", 2147483648, "-2147483648 (Windows: 2147483648)"),
        ("win32", 4294967295, "-1 (Windows: 4294967295)"),
        ("win32", 2147483647, "2147483647"),
        ("win32", -22, "-22"),
        ("win32", None, "unknown"),
        ("linux", 4294967274, "4294967274"),
    ],
)
def test_return_code_display(
    monkeypatch: pytest.MonkeyPatch, platform: str, code: int | None, expected: str
) -> None:
    """Format the technical report without changing the original process evidence."""
    detail = diagnose_failure(UNKNOWN_TIME, code)
    result = ExecutionResult("failed", (), (), ffmpeg_diagnostic=detail)
    monkeypatch.setattr(sys, "platform", platform)
    assert f"Return code: {expected}" in failure_report(result, technical=True).splitlines()
    assert "Return code:" not in failure_report(result, technical=False)
    assert detail.return_code == code
