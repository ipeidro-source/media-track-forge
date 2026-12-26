"""Immutable, versioned planning intent; no process execution or filesystem writes."""

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

from mediatrack_forge.domain.media import MediaAsset, MediaSource, Stream, StreamKind, Tags


@dataclass(frozen=True)
class StreamReference:
    """Stream identified by its source and original index."""

    source: MediaSource
    index: int


@dataclass(frozen=True)
class MetadataIntent:
    """None preserves source values; empty text clears a tag, False clears a flag."""

    language: str | None = None
    title: str | None = None
    default: bool | None = None
    forced: bool | None = None


@dataclass(frozen=True)
class TrackSelection:
    """User decision about one stream: inclusion and metadata."""

    reference: StreamReference
    include: bool = True
    metadata: MetadataIntent = MetadataIntent()


@dataclass(frozen=True)
class ExternalTrack:
    """Caller-supplied validation claim must match a supplied inspected snapshot."""

    source: MediaSource
    intended_kind: StreamKind
    stream_index: int | None = None
    codec: str | None = None
    format_name: str | None = None
    metadata: MetadataIntent = MetadataIntent()
    validated: bool = False
    encoding: str | None = None
    source_sha256: str | None = None
    normalized_sha256: str | None = None


@dataclass(frozen=True)
class OutputProfile:
    """Requested container and destination path."""

    container: str
    path: str


@dataclass(frozen=True)
class CompatibilityIssue:
    """Finding of the compatibility policy, with a suggestion if there is one."""

    code: str
    severity: Literal["info", "warning", "error"]
    message: str
    suggestion: str | None = None
    reference: StreamReference | None = None


@dataclass(frozen=True)
class PreservationDecision:
    """What happens to a category of source information in the output."""

    category: str
    status: Literal["preserve", "modify", "exclude", "unsupported", "uncertain"]
    detail: str
    reference: StreamReference | None = None


@dataclass(frozen=True)
class PlannedStream:
    """Included stream with its mapping, action and output metadata."""

    reference: StreamReference
    source_stream: Stream
    input_index: int
    output_index: int
    action: Literal["copy", "convert_subtitle"]
    target_codec: str | None
    output_tags: Tags
    output_disposition: tuple[tuple[str, int], ...]


@dataclass(frozen=True)
class ExcludedStream:
    """Stream left out, and whether the user decided it."""

    reference: StreamReference
    source_stream: Stream
    explicit: bool
    action: Literal["exclude"] = "exclude"


@dataclass(frozen=True)
class TimestampPolicy:
    """Material result of reviewing one primary input, without raw packet data."""

    source: MediaSource
    policy: Literal["preserve", "generate_missing_pts"] = "preserve"
    reason: Literal["early_detection", "late_selection"] | None = None
    video_index: int | None = None
    sample: Literal["not_applicable", "unsupported", "clean", "inconclusive", "qualified"] = (
        "not_applicable"
    )
    evidence_sha256: str | None = None
    video_slots: int | None = None
    missing_pts: bool = False


@dataclass(frozen=True)
class OperationPlan:
    """Complete, immutable description of an operation, identified by its revision."""

    sources: tuple[MediaAsset, ...]
    output: OutputProfile
    destination_path: Path | None
    selections: tuple[TrackSelection, ...]
    external_tracks: tuple[ExternalTrack, ...]
    included: tuple[PlannedStream, ...]
    excluded: tuple[ExcludedStream, ...]
    preserve_chapters: bool
    chapter_input_index: int | None
    preservation: tuple[PreservationDecision, ...]
    issues: tuple[CompatibilityIssue, ...]
    acknowledged_warnings: frozenset[str]
    acknowledged_revision: str | None = None
    arguments: tuple[str, ...] | None = None
    plan_version: int = 4
    confirmation_required: bool = True
    output_format_tags: Tags = ()

    timestamp_policies: tuple[TimestampPolicy, ...] = ()

    @property
    def recovering(self) -> bool:
        """Return whether the reviewed remux requires input timestamp generation."""
        return any(item.policy == "generate_missing_pts" for item in self.timestamp_policies)

    def __post_init__(self) -> None:
        # Also keep dataclasses.replace() from retaining a stale proposed command.
        if self.arguments is not None and (not self.intrinsically_valid or self.pending_warnings):
            object.__setattr__(self, "arguments", None)

    @property
    def revision(self) -> str:
        """Fingerprint all intent, snapshots and diagnostics, excluding review state."""
        content = asdict(self)
        if self.plan_version == 2 and not self.timestamp_policies:
            del content["timestamp_policies"]  # Independent extraction schema.
        for key in ("acknowledged_warnings", "acknowledged_revision", "arguments"):
            del content[key]
        encoded = json.dumps(
            content,
            default=str,
            sort_keys=True,
            ensure_ascii=True,
            allow_nan=False,
            separators=(",", ":"),
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    @property
    def effective_acknowledged_warnings(self) -> frozenset[str]:
        """Codes alone, or codes bound to another revision, grant no acknowledgement."""
        if not self.acknowledged_warnings or self.acknowledged_revision != self.revision:
            return frozenset()
        return self.acknowledged_warnings

    @property
    def intrinsically_valid(self) -> bool:
        """Return whether the plan has no errors."""
        return not any(issue.severity == "error" for issue in self.issues)

    @property
    def pending_warnings(self) -> tuple[str, ...]:
        """Return the warning codes that the user has not acknowledged for this revision."""
        acknowledged = self.effective_acknowledged_warnings
        return tuple(
            sorted(
                {
                    issue.code
                    for issue in self.issues
                    if issue.severity == "warning" and issue.code not in acknowledged
                }
            )
        )

    @property
    def execution_allowed(self) -> bool:
        """Eligible for future confirmation/revalidation, never authorization to run now."""
        return self.intrinsically_valid and not self.pending_warnings and self.arguments is not None
