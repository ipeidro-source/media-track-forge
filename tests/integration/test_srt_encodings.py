"""Every supported encoding passes real import, staged normalization and remux validation."""

import codecs
import hashlib
import os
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
from mediatrack_forge.infrastructure.srt import read_srt
from mediatrack_forge.infrastructure.subtitle_packets import subtitle_cues

from .conftest import VIDEO, generate

pytestmark = pytest.mark.integration
TEXT = (
    "1\n00:00:00,000 --> 00:00:00,300\n"
    "\u00bfQu\u00e9 tal? \u00a1Caf\u00e9 y pi\u00f1a!\nSynthetic second line\n"
)


@pytest.mark.parametrize(
    "encoding", ["utf-8", "utf-8-sig", "utf-16-le", "utf-16-be", "windows-1252", "iso-8859-1"]
)
@pytest.mark.parametrize("container", ["mkv", "mp4"])
def test_encoding_product_e2e(
    tmp_path: Path, media_tools: tuple[str, str], encoding: str, container: str
) -> None:
    source = tmp_path / "source.mp4"
    generate(media_tools[0], [*VIDEO, "-map", "0:v:0", "-c:v", "libx264", "-threads", "1"], source)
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
    assert result.published and result.cleanup_complete, (result.diagnostics, result.validation)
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
