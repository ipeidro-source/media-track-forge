"""Local bounded compatibility checks; never install tools or contact update services."""

import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from mediatrack_forge.application.inspection import InspectionError
from mediatrack_forge.domain.execution import ExecutionFailure
from mediatrack_forge.domain.extraction import EXTRACTION_MATRIX, ExtractionPlan
from mediatrack_forge.domain.planning import OperationPlan
from mediatrack_forge.infrastructure.ffprobe import run_bounded

GUIDANCE = (
    "Install trusted FFmpeg and ffprobe, then restart the application. "
    "On Windows, an available option is: winget install --id Gyan.FFmpeg --exact. "
    "Run that command yourself after reviewing the package. "
    "No installation or update runs automatically."
)


class ToolCheckError(InspectionError):
    """FFmpeg or ffprobe is missing or not suitable."""


@dataclass(frozen=True)
class ToolReport:
    """Executables, versions and capabilities of the external tools."""

    ffmpeg: str
    ffprobe: str
    versions: tuple[str, str]
    encoders: frozenset[str]
    filters: frozenset[str]
    muxers: frozenset[str]
    decoders: frozenset[str]


def names(raw: bytes) -> frozenset[str]:
    """Return the names in the capability list that FFmpeg prints."""
    found = set()
    for line in raw.decode("utf-8", errors="replace").splitlines():
        parts = line.split()
        if len(parts) == 1:
            value = parts[0]
        elif len(parts) >= 2 and re.fullmatch(r"[A-Z.]{1,6}", parts[0]):
            value = parts[1]
        else:
            continue
        if re.fullmatch(r"[a-z0-9_,]+", value):
            found.update(value.split(","))
    return frozenset(found)


def check_tools(ffmpeg: str | None = None, ffprobe: str | None = None) -> ToolReport:
    """Find FFmpeg and ffprobe and read their versions and capabilities.

    Raises:
        ToolCheckError: If a tool is missing or not suitable.
    """
    binaries = []
    versions = []
    capabilities: dict[str, frozenset[str]] = {}
    for name, requested in (("ffmpeg", ffmpeg), ("ffprobe", ffprobe)):
        binary = shutil.which(requested or name)
        if binary is None or Path(binary).suffix.lower() in (".bat", ".cmd"):
            raise ToolCheckError(f"Required {name} executable is unavailable. " + GUIDANCE)
        binaries.append(binary)
        try:
            raw = run_bounded([binary, "-hide_banner", "-version"], 5)
            match = re.match(name.encode("ascii") + rb" version ([A-Za-z0-9._+\-]+)", raw)
            if match is None or len(match[1]) > 80:
                raise ToolCheckError("The media tool version could not be verified. " + GUIDANCE)
            versions.append(match[1].decode("ascii"))
            protocols = names(run_bounded([binary, "-hide_banner", "-protocols"], 5))
            if "file" not in protocols:
                raise ToolCheckError(f"Required {name} file access is unavailable. " + GUIDANCE)
            if name == "ffmpeg":
                for option in ("muxers", "encoders", "decoders", "bsfs"):
                    capabilities[option] = names(
                        run_bounded([binary, "-hide_banner", "-" + option], 5)
                    )
        except ToolCheckError:
            raise
        except (InspectionError, OSError, ValueError):
            raise ToolCheckError(
                f"Compatibility inspection failed for {name}. " + GUIDANCE
            ) from None
    if not {"matroska", "mp4"} <= capabilities["muxers"]:
        raise ToolCheckError("The media tools lack required MKV/MP4 output support. " + GUIDANCE)
    return ToolReport(
        binaries[0],
        binaries[1],
        (versions[0], versions[1]),
        capabilities["encoders"],
        capabilities["bsfs"],
        capabilities["muxers"],
        capabilities["decoders"],
    )


def check_operation(plan: OperationPlan, report: ToolReport) -> None:
    """Raise an error if the tools lack a capability that the plan needs."""
    required = {s.target_codec for s in plan.included if s.action == "convert_subtitle"}
    # FFmpeg's encoder names differ from the inspected SubRip codec name.
    required = {"srt" if c == "subrip" else c for c in required}
    filters = set(plan.bitstream_filters) if isinstance(plan, ExtractionPlan) else set()
    decoders = {
        "srt" if s.source_stream.codec == "subrip" else s.source_stream.codec
        for s in plan.included
        if s.action == "convert_subtitle"
    }
    muxer = (
        next((row[3] for row in EXTRACTION_MATRIX if row[2] == plan.output.container), "")
        if isinstance(plan, ExtractionPlan)
        else {"mkv": "matroska", "mp4": "mp4"}.get(plan.output.container, "")
    )
    if (
        not required <= report.encoders
        or not decoders <= report.decoders
        or not filters <= report.filters
        or muxer not in report.muxers
    ):
        raise ExecutionFailure("TOOL_CAPABILITY_MISSING")
