"""Synthetic codec evidence exercises trusted product execution and validation."""

import hashlib
from pathlib import Path

import pytest

from mediatrack_forge.application.control import ExecutionControl
from mediatrack_forge.application.execution import RemuxExecutionService
from mediatrack_forge.application.external_subtitles import ExternalSubtitleService
from mediatrack_forge.application.inspection import InspectionService
from mediatrack_forge.application.planning import OperationPlanningService
from mediatrack_forge.application.timestamp_review import TimestampReview
from mediatrack_forge.domain.execution import ExecutionRequest, ProcessConfiguration, ProgressEvent
from mediatrack_forge.domain.planning import (
    MetadataIntent,
    OutputProfile,
    StreamReference,
    TrackSelection,
)
from mediatrack_forge.infrastructure.ffprobe import FFprobeAdapter

from .conftest import AUDIO, VIDEO, generate
from .test_pr05_e2e import packets

pytestmark = pytest.mark.integration

AUDIO_CASES = [
    ("ac3", "ac3"),
    ("eac3", "eac3"),
    ("dts", "dca"),
    ("flac", "flac"),
    ("alac", "alac"),
    ("vorbis", "libvorbis"),
    ("pcm_s16le", "pcm_s16le"),
    ("pcm_s24le", "pcm_s24le"),
    ("pcm_f32le", "pcm_f32le"),
    ("truehd", "truehd"),
]


def copy_case(
    source: Path,
    destination: Path,
    tools: tuple[str, str],
    *,
    srt: bool = False,
    reorder: bool = False,
    exclude: bool = False,
    preserve_metadata: bool = False,
) -> None:
    inspector = InspectionService(FFprobeAdapter(tools[1]))
    primary = inspector.inspect(source)
    assets = [primary]
    tracks = []
    streams = list(primary.streams)
    if reorder:
        streams = [streams[0], *reversed(streams[1:])]
    selections = []
    for number, stream in enumerate(streams):
        metadata = MetadataIntent(
            language="eng" if number < 2 else "fra",
            title=f"Synthetic track {number}",
            default=number < 2,
            forced=number == 2,
        )
        if preserve_metadata:
            metadata = MetadataIntent()
        selections.append(
            TrackSelection(
                StreamReference(primary.source, stream.index),
                include=not (exclude and number == 2),
                metadata=metadata,
            )
        )
    if srt:
        subtitle = source.parent / "synthetic.srt"
        subtitle.write_text(
            "1\n00:00:00,000 --> 00:00:00,200\nSynthetic subtitle\n", encoding="utf-8"
        )
        asset, track = ExternalSubtitleService(inspector).import_srt(subtitle)
        assets.append(asset)
        tracks.append(track)
        selections.append(TrackSelection(StreamReference(asset.source, track.stream_index or 0)))
    originals = {a.source.path: hashlib.sha256(a.source.path.read_bytes()).digest() for a in assets}
    planner = OperationPlanningService()
    timing = TimestampReview()
    config = ProcessConfiguration(ffmpeg=tools[0], ffprobe=tools[1])
    output = OutputProfile("mkv", str(destination))
    plan = planner.plan(tuple(assets), tuple(selections), output, external_tracks=tuple(tracks))
    plan = timing.review(plan, config)
    assert plan.intrinsically_valid, plan.issues
    plan = planner.plan(
        tuple(assets),
        tuple(selections),
        output,
        external_tracks=tuple(tracks),
        acknowledged_warnings=frozenset(plan.pending_warnings),
        acknowledged_revision=plan.revision,
    )
    plan = timing.review(plan, config)
    assert plan.arguments and "-fflags" not in plan.arguments
    assert [plan.arguments[i + 1] for i, a in enumerate(plan.arguments) if a == "-map"] == [
        f"{s.input_index}:{s.reference.index}" for s in plan.included
    ]
    result = RemuxExecutionService().execute(
        ExecutionRequest(
            plan,
            plan.revision,
            plan.revision,
            config,
        )
    )
    assert result.published and result.cleanup_complete, (result.diagnostics, result.validation)
    assert result.validation and result.validation.passed
    observed = inspector.inspect(destination)
    assert [s.codec for s in observed.streams] == [s.target_codec for s in plan.included]
    for expected, actual in zip(plan.included, observed.streams, strict=True):
        if expected.source_stream.kind in ("audio", "video"):
            assert expected.action == "copy"
            assert packets(
                tools[1], expected.reference.source.path, expected.reference.index
            ) == packets(tools[1], destination, actual.index)
        assert dict(actual.tags).get("title") == dict(expected.output_tags).get("title")
        for flag in ("default", "forced"):
            assert dict(actual.disposition).get(flag, 0) == dict(expected.output_disposition).get(
                flag, 0
            )
    assert all(hashlib.sha256(p.read_bytes()).digest() == h for p, h in originals.items())
    assert not list(destination.parent.glob(".mediatrack-*"))
    again = RemuxExecutionService().execute(ExecutionRequest(plan, plan.revision, plan.revision))
    assert not again.published and again.diagnostics[0].code == "DESTINATION_COLLISION"
    cancelled_path = destination.with_name("cancelled.mkv")
    cancelled_plan = planner.plan(
        tuple(assets),
        tuple(selections),
        OutputProfile("mkv", str(cancelled_path)),
        external_tracks=tuple(tracks),
    )
    cancelled_plan = timing.review(cancelled_plan, config)
    cancelled_plan = planner.plan(
        tuple(assets),
        tuple(selections),
        cancelled_plan.output,
        external_tracks=tuple(tracks),
        acknowledged_warnings=frozenset(cancelled_plan.pending_warnings),
        acknowledged_revision=cancelled_plan.revision,
    )
    cancelled_plan = timing.review(cancelled_plan, config)
    control = ExecutionControl()

    def cancel(event: ProgressEvent) -> None:
        if event.phase == "validating":
            control.cancellation.cancel()

    control.listener = cancel
    cancelled = RemuxExecutionService().execute(
        ExecutionRequest(
            cancelled_plan,
            cancelled_plan.revision,
            cancelled_plan.revision,
            config,
        ),
        control=control,
    )
    assert cancelled.state == "cancelled" and cancelled.cleanup_complete and not cancelled.published
    assert not cancelled_path.exists() and not list(destination.parent.glob(".mediatrack-*"))
    assert all(hashlib.sha256(p.read_bytes()).digest() == h for p, h in originals.items())


@pytest.mark.parametrize("codec,encoder", AUDIO_CASES)
def test_new_matroska_audio_copy(
    tmp_path: Path, media_tools: tuple[str, str], codec: str, encoder: str
) -> None:
    source = tmp_path / "source.mkv"
    generate(
        media_tools[0],
        [
            *VIDEO,
            *AUDIO,
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "mpeg4",
            "-c:a",
            encoder,
            "-ac",
            "2",
            "-strict",
            "-2",
        ],
        source,
    )
    assert (
        InspectionService(FFprobeAdapter(media_tools[1])).inspect(source).streams[1].codec == codec
    )
    copy_case(source, tmp_path / "result.mkv", media_tools)


@pytest.mark.parametrize(
    "codec,encoder", [("av1", "libaom-av1"), ("vp8", "libvpx"), ("mpeg2video", "mpeg2video")]
)
def test_new_matroska_video_copy(
    tmp_path: Path, media_tools: tuple[str, str], codec: str, encoder: str
) -> None:
    source = tmp_path / "source.mkv"
    generate(media_tools[0], [*VIDEO, "-map", "0:v:0", "-c:v", encoder, "-threads", "1"], source)
    assert (
        InspectionService(FFprobeAdapter(media_tools[1])).inspect(source).streams[0].codec == codec
    )
    copy_case(source, tmp_path / "result.mkv", media_tools)


@pytest.mark.parametrize(
    "container,reorder,exclude,count",
    [
        ("avi", False, False, 1),
        ("avi", False, False, 2),
        ("avi", True, False, 2),
        ("avi", True, True, 2),
        ("mkv", False, False, 2),
    ],
)
def test_ac3_two_tracks_and_external_srt(
    tmp_path: Path,
    media_tools: tuple[str, str],
    container: str,
    reorder: bool,
    exclude: bool,
    count: int,
) -> None:
    source = tmp_path / f"source.{container}"
    generate(
        media_tools[0],
        [
            *VIDEO,
            *AUDIO,
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=880:sample_rate=48000:duration=0.4",
            "-map",
            "0:v:0",
            *(["-map", "2:a:0"] if count == 2 else []),
            "-map",
            "1:a:0",
            "-c:v",
            "mpeg4",
            "-c:a",
            "ac3",
            "-ac",
            "2",
            "-metadata:s:a:0",
            "language=eng",
            "-metadata:s:a:0",
            "title=First AC3",
            *(
                ["-metadata:s:a:1", "language=fra", "-metadata:s:a:1", "title=Second AC3"]
                if count == 2
                else []
            ),
        ],
        source,
    )
    copy_case(
        source,
        tmp_path / "result.mkv",
        media_tools,
        srt=True,
        reorder=reorder,
        exclude=exclude,
        preserve_metadata=container == "mkv",
    )
