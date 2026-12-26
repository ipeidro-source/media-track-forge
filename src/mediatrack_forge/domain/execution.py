"""Immutable execution requests, state histories and validation evidence."""

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Literal

from mediatrack_forge.domain.media import MediaAsset
from mediatrack_forge.domain.planning import OperationPlan

ExecutionState = Literal[
    "planned",
    "preparing",
    "running",
    "validating",
    "publishing",
    "completed",
    "failed",
    "timed_out",
    "cancelling",
    "cancelled",
]


@dataclass(frozen=True)
class ProcessConfiguration:
    """External tools and time limits, in seconds."""

    ffmpeg: str | None = None
    ffprobe: str | None = None
    timeout_seconds: float = 300.0
    probe_timeout_seconds: float = 30.0
    packet_scan_timeout_seconds: float = 300.0


@dataclass(frozen=True)
class ExecutionRequest:
    """Plan with the revisions that the user reviewed and confirmed."""

    plan: OperationPlan
    reviewed_revision: str
    confirmed_revision: str | None = None
    configuration: ProcessConfiguration = ProcessConfiguration()


@dataclass(frozen=True)
class ExecutionDiagnostic:
    """Stable code and safe message about an execution."""

    code: str
    message: str


@dataclass(frozen=True)
class ProgressEvent:
    """Progress of an execution; without a known duration it has no percentage."""

    phase: ExecutionState
    determinate: bool
    percent: float | None = None
    processed_seconds: float | None = None
    terminal: bool = False


class FFmpegCategory(StrEnum):
    """Stable process failure categories, independent of vendor wording."""

    MISSING_TIMESTAMPS = "MISSING_TIMESTAMPS"
    NON_MONOTONIC_TIMESTAMPS = "NON_MONOTONIC_TIMESTAMPS"
    INVALID_MEDIA_DATA = "INVALID_MEDIA_DATA"
    UNSUPPORTED_CODEC = "UNSUPPORTED_CODEC"
    UNSUPPORTED_CONTAINER = "UNSUPPORTED_CONTAINER"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    NO_SPACE_LEFT = "NO_SPACE_LEFT"
    INPUT_READ_ERROR = "INPUT_READ_ERROR"
    OUTPUT_WRITE_ERROR = "OUTPUT_WRITE_ERROR"
    UNKNOWN_FFMPEG_ERROR = "UNKNOWN_FFMPEG_ERROR"


@dataclass(frozen=True)
class FFmpegDiagnostic:
    """Safe evidence from the running phase, with no command or vendor log."""

    return_code: int | None
    category: FFmpegCategory = FFmpegCategory.UNKNOWN_FFMPEG_ERROR
    version: str | None = None
    stream_index: int | None = None
    excerpt: str = "No specific cause could be identified safely."
    truncated: bool = False
    stage: Literal["running"] = "running"
    unknown_timestamp_write: bool = False


@dataclass(frozen=True)
class ProcessOutcome:
    """Result of a managed process and whether its files can be removed."""

    return_code: int | None
    error_code: str | None = None
    safe_to_cleanup: bool = True
    stdout_bytes: int = 0
    stderr_bytes: int = 0
    ffmpeg_diagnostic: FFmpegDiagnostic | None = None


@dataclass(frozen=True)
class ValidationCheck:
    """One comparison between the plan and the output, with its timing evidence."""

    code: str
    status: Literal["passed", "warning", "error"]
    detail: str
    output_index: int | None = None
    expected_seconds: float | None = None
    observed_seconds: float | None = None
    tolerance_seconds: float | None = None


@dataclass(frozen=True)
class ValidationReport:
    """Expected and observed streams, and every check of the output."""

    expected_streams: tuple[tuple[str, str | None], ...]
    observed: MediaAsset | None
    checks: tuple[ValidationCheck, ...]

    @property
    def passed(self) -> bool:
        """Return whether no check found an error."""
        return not any(check.status == "error" for check in self.checks)


@dataclass(frozen=True)
class ExecutionResult:
    """Final state of an execution, its publication and its cleanup."""

    state: ExecutionState
    history: tuple[ExecutionState, ...]
    diagnostics: tuple[ExecutionDiagnostic, ...]
    validation: ValidationReport | None = None
    destination: Path | None = None
    published: bool = False
    cleanup_complete: bool = True
    ffmpeg_diagnostic: FFmpegDiagnostic | None = None


class ExecutionFailure(Exception):
    """Stable code only; infrastructure exceptions never become raw user diagnostics."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)
