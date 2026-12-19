"""Display and clipboard text built exclusively from controlled failure evidence."""

import sys

from mediatrack_forge.domain.execution import ExecutionResult, FFmpegCategory


def _return_code(code: int | None) -> str:
    """Show the signed interpretation alongside a high-bit Windows exit status."""
    if code is None:
        return "unknown"
    if sys.platform == "win32" and 0x80000000 <= code <= 0xFFFFFFFF:
        return f"{code - 2**32} (Windows: {code})"
    return str(code)


def _explanation(category: FFmpegCategory) -> str:
    """Explain the likely cause without inferring stream type or recovery support."""
    match category:
        case FFmpegCategory.MISSING_TIMESTAMPS:
            return (
                "Missing packet timestamps\n"
                "Some packets lack timing information FFmpeg needs to create the output. "
                "Check whether another copy of the source is available."
            )
        case FFmpegCategory.NON_MONOTONIC_TIMESTAMPS:
            return (
                "Timestamps out of order\n"
                "FFmpeg reported inconsistent decoding times. Check the source for timing errors."
            )
        case FFmpegCategory.INVALID_MEDIA_DATA:
            return (
                "Invalid media data\n"
                "FFmpeg could not interpret the media. Check that the input is complete."
            )
        case FFmpegCategory.UNSUPPORTED_CODEC:
            return (
                "Unsupported codec\n"
                "FFmpeg could not use a selected codec. Review the tracks and output format."
            )
        case FFmpegCategory.UNSUPPORTED_CONTAINER:
            return (
                "Unsupported container\n"
                "FFmpeg could not use the requested format. Check format support in your build."
            )
        case FFmpegCategory.PERMISSION_DENIED:
            return (
                "File access denied\n"
                "Check input read permissions, output folder permissions and file locks."
            )
        case FFmpegCategory.NO_SPACE_LEFT:
            return "Storage full\nFree space on the output drive or choose another local drive."
        case FFmpegCategory.INPUT_READ_ERROR:
            return "Input read failed\nCheck that the source is still accessible and readable."
        case FFmpegCategory.OUTPUT_WRITE_ERROR:
            return "Output write failed\nCheck free space and access to the local output folder."
        case FFmpegCategory.UNKNOWN_FFMPEG_ERROR:
            return (
                "FFmpeg could not create the output\n"
                "The cause is unclear. Check the inputs and output format, "
                "or copy the diagnostics for support."
            )


def failure_report(result: ExecutionResult, *, technical: bool) -> str:
    """Render the summary or the same full report used by explicit copy."""
    detail = result.ffmpeg_diagnostic
    if detail is None:
        return ""
    lines = [
        _explanation(detail.category),
        f"Stage: {detail.stage} (FFmpeg)",
        f"Published: {'yes' if result.published else 'no'}",
        "Temporary cleanup: " + ("complete" if result.cleanup_complete else "INCOMPLETE"),
    ]
    if not result.cleanup_complete:
        lines.append(
            "Recovery required: inspect retained staging and verify process termination "
            "before cleanup. Do not delete unknown files."
        )
    for item in result.diagnostics:
        if item.code in ("TEMPORARY_CLEANUP_FAILED", "CLEANUP_UNSAFE", "PROGRESS_LISTENER_FAILED"):
            lines.append(item.code)
    if technical:
        code = detail.return_code
        index = detail.stream_index
        lines.extend(
            (
                "",
                "Technical details",
                "Code: FFMPEG_FAILED",
                f"Category: {detail.category}",
                f"Return code: {_return_code(code)}",
                f"FFmpeg version: {detail.version or 'unknown'}",
                f"Stream index: {index if index is not None else 'unknown'}",
                "Excerpt truncated: " + ("yes" if detail.truncated else "no"),
                detail.excerpt,
            )
        )
    return "\n".join(lines)
