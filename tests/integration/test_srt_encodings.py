"""Every supported encoding passes real import, staged normalization and remux validation."""

import codecs
import hashlib
import os
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from mediatrack_forge.application.execution import RemuxExecutionService
from mediatrack_forge.application.external_subtitles import ExternalSubtitleService
from mediatrack_forge.application.inspection import InspectionService
from mediatrack_forge.application.planning import OperationPlanningService
from mediatrack_forge.domain.execution import ExecutionRequest, ProcessConfiguration
from mediatrack_forge.domain.planning import OutputProfile, StreamReference, TrackSelection
from mediatrack_forge.infrastructure.ffprobe import FFprobeAdapter
from mediatrack_forge.infrastructure.output_validation import FFprobeOutputValidator
from mediatrack_forge.infrastructure.srt import read_srt
from mediatrack_forge.infrastructure.subprocess_options import quiet_creation_flags
from mediatrack_forge.infrastructure.subtitle_packets import subtitle_cues

from .conftest import VIDEO, generate

pytestmark = pytest.mark.integration
TEXT = (
    "1\n00:00:01,000 --> 00:00:01,300\n"
    "\u00bfQu\u00e9 tal? \u00a1Caf\u00e9 y pi\u00f1a!\nSynthetic second line\n\n"
    "2\n00:00:03,000 --> 00:00:03,300\nSynthetic later cue\n"
)


@pytest.mark.parametrize(
    "encoding", ["utf-8", "utf-8-sig", "utf-16-le", "utf-16-be", "windows-1252", "iso-8859-1"]
)
@pytest.mark.parametrize("container", ["mkv", "mp4"])
def test_encoding_product_e2e(
    tmp_path: Path, media_tools: tuple[str, str], encoding: str, container: str
) -> None:
    source = tmp_path / "source.mp4"
    generate(
        media_tools[0],
        [
            *VIDEO[:-1],
            VIDEO[-1].replace("d=0.4", "d=4"),
            "-map",
            "0:v:0",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-threads",
            "1",
        ],
        source,
    )
    path = tmp_path / "subtitle.srt"
    bom = (
        codecs.BOM_UTF16_LE
        if encoding == "utf-16-le"
        else codecs.BOM_UTF16_BE
        if encoding == "utf-16-be"
        else b""
    )
    raw = bom + TEXT.replace("\n", "\r\n").encode(encoding)
    path.write_bytes(raw)
    original_hash = hashlib.sha256(source.read_bytes()).digest()
    inspector = InspectionService(FFprobeAdapter(media_tools[1]))
    primary = inspector.inspect(source)
    asset, track = ExternalSubtitleService(inspector).import_srt(
        path, encoding=encoding if encoding in ("windows-1252", "iso-8859-1") else None
    )
    selections = tuple(
        TrackSelection(StreamReference(a.source, s.index))
        for a in (primary, asset)
        for s in a.streams
    )
    planner = OperationPlanningService()
    output = OutputProfile(container, str(tmp_path / f"result.{container}"))
    plan = planner.plan((primary, asset), selections, output, external_tracks=(track,))
    plan = planner.plan(
        (primary, asset),
        selections,
        output,
        external_tracks=(track,),
        acknowledged_warnings=frozenset(plan.pending_warnings),
        acknowledged_revision=plan.revision,
    )
    assert plan.plan_version == 3 and plan.execution_allowed
    assert track.source == asset.source and track.source.path == path.resolve()
    altered = replace(
        plan,
        external_tracks=(
            replace(track, encoding="iso-8859-1" if encoding != "iso-8859-1" else "windows-1252"),
        ),
    )
    assert altered.revision != plan.revision and not altered.effective_acknowledged_warnings
    config = ProcessConfiguration(ffmpeg=media_tools[0], ffprobe=media_tools[1])
    result = RemuxExecutionService().execute(
        ExecutionRequest(plan, plan.revision, plan.revision, config)
    )
    assert result.published and result.cleanup_complete, (
        result.diagnostics,
        tuple(c for c in result.validation.checks if c.status == "error")
        if result.validation
        else None,
    )
    assert result.validation and result.validation.passed
    assert any(
        c.code == "EXTERNAL_SUBTITLE_CONTENT" and c.status == "passed"
        for c in result.validation.checks
    )
    observed = inspector.inspect(Path(output.path))
    actual = subtitle_cues(
        Path(output.path), 1, observed.streams[1].codec or "", media_tools[1], 30
    )
    assert actual == read_srt(path, track.encoding).cues
    assert (
        path.read_bytes() == raw and hashlib.sha256(source.read_bytes()).digest() == original_hash
    )
    assert not list(tmp_path.glob(".mediatrack-*"))
    # Same size and timestamp cannot hide a change from the original-content hash.
    stat = path.stat()
    codec = "utf-8" if encoding == "utf-8-sig" else encoding
    changed = raw.replace("Synthetic".encode(codec), "Changed!!".encode(codec))
    assert changed != raw and len(changed) == len(raw)
    path.write_bytes(changed)
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    failure = RemuxExecutionService().execute(
        ExecutionRequest(plan, plan.revision, plan.revision, config)
    )
    assert not failure.published
    assert failure.diagnostics[0].code in ("SRT_SOURCE_CHANGED", "CHANGED_INPUT")


@pytest.mark.parametrize("skew_subtitle", [False, True])
def test_common_mux_clock_translation_is_measured_but_subtitle_skew_is_rejected(
    tmp_path: Path, media_tools: tuple[str, str], skew_subtitle: bool
) -> None:
    inspector = InspectionService(FFprobeAdapter(media_tools[1]))
    source = tmp_path / "primary.mp4"
    generate(
        media_tools[0],
        [
            *VIDEO[:-1],
            VIDEO[-1].replace("d=0.4", "d=4"),
            "-f",
            "lavfi",
            "-i",
            "sine=duration=4:sample_rate=48000",
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-threads",
            "1",
            "-c:a",
            "aac",
        ],
        source,
    )
    primary = inspector.inspect(source)
    path = tmp_path / "subtitle.srt"
    path.write_text(TEXT, encoding="utf-8")
    subtitle, track = ExternalSubtitleService(inspector).import_srt(path)
    selections = tuple(
        TrackSelection(StreamReference(a.source, s.index))
        for a in (primary, subtitle)
        for s in a.streams
    )
    planner = OperationPlanningService()
    output = OutputProfile("mkv", str(tmp_path / "translated.mkv"))
    plan = planner.plan((primary, subtitle), selections, output, external_tracks=(track,))
    plan = planner.plan(
        (primary, subtitle),
        selections,
        output,
        external_tracks=(track,),
        acknowledged_warnings=frozenset(plan.pending_warnings),
        acknowledged_revision=plan.revision,
    )
    assert plan.arguments
    arguments = [media_tools[0], *plan.arguments[1:]]
    if skew_subtitle:
        inputs = [i for i, value in enumerate(arguments) if value == "-i"]
        arguments[inputs[1] : inputs[1]] = ["-itsoffset", "0.025"]
    # Test-only explicit options reproduce old muxer timestamp translation on newer builds.
    arguments[-1:-1] = ["-avoid_negative_ts", "make_non_negative", "-output_ts_offset", "0.040"]
    subprocess.run(
        arguments,
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=30,
        creationflags=quiet_creation_flags(),
    )
    observed_cues = subtitle_cues(Path(output.path), 2, "subrip", media_tools[1], 30)
    assert observed_cues[0].start_ms - read_srt(path).cues[0].start_ms > 2
    report = FFprobeOutputValidator(media_tools[1]).validate(plan, Path(output.path), inspector, 30)
    assert report.passed is not skew_subtitle, tuple(
        c for c in report.checks if c.status == "error"
    )
    assert any(c.code == "EXTERNAL_SUBTITLE_CLOCK" and c.status == "passed" for c in report.checks)
    assert any(
        c.code == "EXTERNAL_SUBTITLE_CONTENT"
        and c.status == ("error" if skew_subtitle else "passed")
        for c in report.checks
    )
