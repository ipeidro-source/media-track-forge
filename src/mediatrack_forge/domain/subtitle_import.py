"""Controlled subtitle import diagnostics; never include vendor output or source text."""

from mediatrack_forge.domain.execution import ExecutionFailure

ENCODINGS = ("utf-8", "utf-8-sig", "utf-16-le", "utf-16-be", "windows-1252", "iso-8859-1")

SRT_MESSAGES = {
    "SRT_ENCODING_REQUIRED": (
        "The subtitle file is not valid UTF-8. Select its character encoding to continue."
    ),
    "SRT_ENCODING_UNSUPPORTED": (
        "The subtitle encoding or BOM is unsupported. Save a separate supported copy."
    ),
    "SRT_ENCODING_INVALID": (
        "The subtitle contains invalid encoded data. Check its declared encoding."
    ),
    "SRT_STRUCTURE_INVALID": "The subtitle is not valid SRT. Check cue numbering and timing lines.",
    "SRT_CUE_INVALID": "The subtitle contains an invalid timestamp or cue content.",
    "SRT_LIMIT_EXCEEDED": (
        "The subtitle exceeds an input, decoded, normalized-output or cue-count limit."
    ),
    "SRT_UNREADABLE": (
        "The subtitle cannot be read. Check file permissions and source availability."
    ),
    "SRT_STREAM_INVALID": (
        "The file must contain exactly one independently verified SubRip subtitle stream."
    ),
    "SRT_PROBE_FAILED": (
        "Subtitle inspection failed. Verify ffprobe availability and its timeout, then retry."
    ),
    "SRT_SOURCE_CHANGED": (
        "The subtitle changed during processing. Import it again and review the operation."
    ),
}


class SubtitleImportError(ExecutionFailure):
    """Controlled failure of an SRT import, with the affected cue if it is known."""

    def __init__(self, code: str, *, cue: int | None = None) -> None:
        super().__init__(code)
        self.message = SRT_MESSAGES[code] + (f" Check cue {cue}." if cue is not None else "")
        self.file_index: int | None = None
