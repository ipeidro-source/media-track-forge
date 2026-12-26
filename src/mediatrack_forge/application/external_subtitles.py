"""Validate local SRT structure and independently inspect its actual stream identity."""

from pathlib import Path

from mediatrack_forge.application.execution_ports import Inspector
from mediatrack_forge.application.inspection import (
    InspectionError,
    InvalidInputError,
    snapshot_source,
)
from mediatrack_forge.domain.media import MediaAsset
from mediatrack_forge.domain.planning import ExternalTrack, MetadataIntent
from mediatrack_forge.domain.subtitle_import import SubtitleImportError
from mediatrack_forge.infrastructure.srt import read_srt


class ExternalSubtitleService:
    """Import external SRT files as sources of an operation."""

    def __init__(self, inspector: Inspector) -> None:
        self._inspector = inspector

    def import_srt(
        self,
        path: str | Path,
        metadata: MetadataIntent | None = None,
        *,
        timeout_seconds: float = 30.0,
        encoding: str | None = None,
    ) -> tuple[MediaAsset, ExternalTrack]:
        """Validate an SRT file and return its media snapshot and external track."""
        path = Path(path)
        metadata = metadata if metadata is not None else MetadataIntent()
        document = read_srt(path, encoding)
        try:
            asset = self._inspector.inspect(path, timeout_seconds=timeout_seconds)
        except InvalidInputError:
            raise SubtitleImportError("SRT_UNREADABLE") from None
        except InspectionError:
            raise SubtitleImportError("SRT_PROBE_FAILED") from None
        after = read_srt(path, document.encoding, expected_sha256=document.source_sha256)
        try:
            current = snapshot_source(path)
        except InvalidInputError:
            raise SubtitleImportError("SRT_SOURCE_CHANGED") from None
        if after != document or current != asset.source or asset.source != document.source:
            raise SubtitleImportError("SRT_SOURCE_CHANGED")
        if (
            len(asset.streams) != 1
            or asset.streams[0].kind != "subtitle"
            or asset.streams[0].codec != "subrip"
            or asset.format.name != "srt"
        ):
            raise SubtitleImportError("SRT_STREAM_INVALID")
        stream = asset.streams[0]
        return asset, ExternalTrack(
            asset.source,
            "subtitle",
            stream.index,
            stream.codec,
            asset.format.name,
            metadata,
            True,
            document.encoding,
            document.source_sha256,
            document.normalized_sha256,
        )
