"""Real AVI failures, recovered payloads, timing and publication gates."""

import hashlib
import json
import re
import struct
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import pytest

from mediatrack_forge.application.control import CancellationToken, ExecutionControl
from mediatrack_forge.application.execution import RemuxExecutionService
from mediatrack_forge.application.planning import OperationPlanningService
from mediatrack_forge.domain.execution import (
    ExecutionFailure,
    ExecutionRequest,
    FFmpegCategory,
    ProcessConfiguration,
    ProgressEvent,
)
from mediatrack_forge.domain.planning import (
    MetadataIntent,
    OperationPlan,
    StreamReference,
    TrackSelection,
)
from mediatrack_forge.domain.timing import VideoClock
from mediatrack_forge.infrastructure.avi_timestamps import sample_video
from mediatrack_forge.infrastructure.ffmpeg_process import FFmpegProcessRunner
from mediatrack_forge.infrastructure.ffprobe import run_bounded
from mediatrack_forge.infrastructure.output_validation import FFprobeOutputValidator
from mediatrack_forge.infrastructure.srt import read_srt
from mediatrack_forge.infrastructure.subtitle_packets import subtitle_cues
from mediatrack_forge.ui.presentation_model import DesktopBackend, EditingIntent

from .conftest import generate

pytestmark = pytest.mark.integration


def byteclock(src: Path, dest: Path, lead: int) -> None:
    """Rebuild the tiny synthetic AVI with byte clocks, optional zero packets and a fresh idx1."""
    data = bytearray(src.read_bytes())
    movie = data.index(b"movi")
    idx = data.index(b"idx1", movie)
    assert data[movie - 8 : movie - 4] == b"LIST" and data[:4] == b"RIFF"
    for m in re.finditer(b"strh", data[:movie]):
        off = m.start() + 8
        if data[off : off + 4] == b"auds":
            fmt = data.index(b"strf", off) + 8
            rate = struct.unpack_from("<I", data, fmt + 8)[0]
            old = struct.unpack_from("<I", data, off + 32)[0]
            struct.pack_into("<II", data, off + 20, 1, rate)
            struct.pack_into("<I", data, off + 32, old * (rate * 4 // 125) + lead)
            struct.pack_into("<I", data, off + 44, 1)
            struct.pack_into("<H", data, fmt + 12, 1)
    contents = bytearray(b"movi")
    index = bytearray()
    seen: set[bytes] = set()
    for tag, flags, pos, n in struct.iter_unpack("<4sIII", data[idx + 8 :]):
        assert data[movie + pos : movie + pos + 4] == tag
        if lead and tag in (b"01wb", b"02wb") and tag not in seen:
            seen.add(tag)
            index.extend(struct.pack("<4sIII", tag, 16, len(contents), lead))
            contents.extend(struct.pack("<4sI", tag, lead) + bytes(lead + lead % 2))
        index.extend(struct.pack("<4sIII", tag, flags, len(contents), n))
        contents.extend(data[movie + pos : movie + pos + 8 + n + n % 2])
    out = (
        data[: movie - 4]
        + struct.pack("<I", len(contents))
        + contents
        + b"idx1"
        + struct.pack("<I", len(index))
        + index
    )
    struct.pack_into("<I", out, 4, len(out) - 8)
    with dest.open("xb") as f:
        f.write(out)


@lru_cache(maxsize=8)
def avi_bytes(ffmpeg: str, bf: int, duration: str, leading_bytes: int | None) -> bytes:
    """Share only immutable bytes within this test process, never a mutable source path."""
    # Keep decoded audio within the video span when a byte prefix precedes it.
    audio_duration = "3.0" if leading_bytes else duration
    arguments = [
        "-f",
        "lavfi",
        "-i",
        f"testsrc2=size=128x96:rate=25:duration={duration}",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=440:sample_rate=48000:duration={audio_duration}",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=880:sample_rate=48000:duration={audio_duration}",
        "-map",
        "0:v",
        "-map",
        "1:a",
        "-map",
        "2:a",
        "-c:v",
        "mpeg4",
        "-vtag",
        "XVID",
        "-bf",
        str(bf),
        "-g",
        "12",
        "-threads",
        "1",
        "-c:a",
        "ac3",
        "-ac",
        "6",
    ]
    with TemporaryDirectory() as folder:
        source = Path(folder) / "legacy.avi"
        generate(ffmpeg, arguments, source)
        if leading_bytes is not None:
            variant = source.with_name("byte-clock.avi")
            byteclock(source, variant, leading_bytes)
            source = variant
        return source.read_bytes()


def avi(
    tmp: Path,
    tools: tuple[str, str],
    bf: int,
    subtitles: bool = False,
    *,
    seconds: str = "1.92",
    leading_bytes: int | None = None,
) -> tuple[DesktopBackend, EditingIntent]:
    """Give each test an isolated AVI with two distinct AC3 tracks mapped in reverse."""
    source = tmp / "legacy.avi"
    with source.open("xb") as output:
        output.write(avi_bytes(tools[0], bf, "6.4" if subtitles else seconds, leading_bytes))
    backend = DesktopBackend(ProcessConfiguration(ffmpeg=tools[0], ffprobe=tools[1]))
    primary = backend.inspect(str(source))
    paths = []
    if subtitles:
        for i, encoding in enumerate(("utf-8", "utf-16", "windows-1252")):
            path = tmp / f"sub{i}.srt"
            path.write_bytes(
                (
                    f"1\n00:00:00,150 --> 00:00:00,500\nCaf\u00e9 {i}\n\n"
                    "2\n00:00:06,000 --> 00:00:07,401\nLonger cue\n"
                ).encode(encoding)
            )
            paths.append(str(path))
    imported = backend.import_subtitles(tuple(paths), (None, None, "windows-1252"))
    sources = (primary, *(a for a, _ in imported))
    selections = tuple(
        TrackSelection(
            StreamReference(primary.source, i),
            metadata=MetadataIntent(title=f"Track {i}", default=i != 1),
        )
        for i in (0, 2, 1)
    ) + tuple(TrackSelection(StreamReference(a.source, a.streams[0].index)) for a, _ in imported)
    return backend, EditingIntent(
        sources, selections, tuple(t for _, t in imported), destination=str(tmp / "product.mkv")
    )


def confirmed(backend: DesktopBackend, intent: EditingIntent) -> OperationPlan:
    """Rebuild with the specific codes and revision visible in Review."""
    first = backend.plan(intent)
    assert first.pending_warnings and not first.arguments
    plan = backend.plan(intent, codes=frozenset(first.pending_warnings), revision=first.revision)
    assert plan.revision == first.revision and plan.execution_allowed
    return plan


def packets(binary: str, path: Path, index: int) -> list[dict[str, Any]]:
    """Read the entire tiny test stream independently of production reducers."""
    rows: list[dict[str, Any]] = json.loads(
        run_bounded(
            [
                binary,
                "-v",
                "error",
                "-protocol_whitelist",
                "file",
                "-select_streams",
                str(index),
                "-show_packets",
                "-show_data_hash",
                "sha256",
                "-show_entries",
                "packet=pts,dts,duration,data_hash",
                "-of",
                "json",
                "-i",
                str(path),
            ],
            15,
        )
    )["packets"]
    return rows


@pytest.mark.parametrize(("bf", "subtitles"), [(0, False), (1, False), (2, False), (2, True)])
def test_real_avi(tmp_path: Path, media_tools: tuple[str, str], bf: int, subtitles: bool) -> None:
    """Reproduce the muxer failure without exposing a product bypass."""
    backend, intent = avi(tmp_path, media_tools, bf, subtitles)
    source = intent.sources[0]
    originals = {
        a.source.path: hashlib.sha256(a.source.path.read_bytes()).digest() for a in intent.sources
    }
    plan = confirmed(backend, intent)
    assert plan.arguments
    assert plan.recovering == bool(bf)
    assert [s.reference.index for s in plan.included[:3]] == [0, 2, 1]
    if bf:
        baseline = OperationPlanningService().plan((source,), intent.selections[:3], plan.output)
        baseline = OperationPlanningService().plan(
            (source,),
            intent.selections[:3],
            plan.output,
            acknowledged_warnings=frozenset(baseline.pending_warnings),
            acknowledged_revision=baseline.revision,
        )
        assert baseline.arguments and "-fflags" not in baseline.arguments
        # Direct negative-control process, confined to this disposable synthetic directory.
        outcome = FFmpegProcessRunner().run(
            (media_tools[0], *baseline.arguments[1:-1], str(tmp_path / "control.mkv")), 20
        )
        assert outcome.return_code and outcome.ffmpeg_diagnostic
        assert outcome.ffmpeg_diagnostic.category == FFmpegCategory.MISSING_TIMESTAMPS
        assert outcome.ffmpeg_diagnostic.unknown_timestamp_write
        assert plan.arguments.count("-fflags") == plan.arguments.count("+genpts") == 1
        assert plan.arguments[5:11] == (
            "-protocol_whitelist",
            "file",
            "-fflags",
            "+genpts",
            "-i",
            str(source.source.path),
        )
    else:
        assert "-fflags" not in plan.arguments and plan.timestamp_policies[0].sample == "clean"
    before = set(tmp_path.iterdir())
    result = backend.execute(
        ExecutionRequest(plan, plan.revision, plan.revision, backend.configuration),
        ExecutionControl(),
    )
    assert (
        result.published
        and result.cleanup_complete
        and result.validation
        and result.validation.passed
    )
    output = Path(intent.destination)
    assert set(tmp_path.iterdir()) == before | {output}
    assert all(hashlib.sha256(p.read_bytes()).digest() == h for p, h in originals.items())
    for i, original in enumerate((0, 2, 1)):
        prior = packets(media_tools[1], source.source.path, original)
        after = packets(media_tools[1], output, i)
        assert [p["data_hash"] for p in prior] == [p["data_hash"] for p in after]
        assert [p["dts"] for p in prior] == list(range(len(prior)))
        assert any("pts" not in p for p in prior) == (bf > 0 and i == 0)
        step = 40 if i == 0 else 32
        offset = 40 if bf and i == 0 else 0
        assert sorted(p["pts"] for p in after) == [offset + n * step for n in range(len(prior))]
        assert all(p["duration"] == step for p in after)
    for i, track in enumerate(intent.external_tracks, 3):
        cues = subtitle_cues(output, i, "subrip", media_tools[1], 15)
        assert read_srt(track.source.path, track.encoding).cues == cues
    if subtitles:
        # A cue shift just beyond the existing two-millisecond budget cannot be
        # absorbed into the independently proven zero video clock translation.
        ref = plan.external_tracks[0]
        shifted = tmp_path / "shifted.srt"
        shifted.write_bytes(ref.source.path.read_bytes().replace(b"00:00:00,150", b"00:00:00,153"))
        altered = replace(ref, source=replace(ref.source, path=shifted))
        altered_plan = replace(
            plan,
            external_tracks=(altered, *plan.external_tracks[1:]),
            included=tuple(
                replace(s, reference=replace(s.reference, source=altered.source))
                if s.reference.source == ref.source
                else s
                for s in plan.included
            ),
        )
        bad = FFprobeOutputValidator(media_tools[1]).validate(
            altered_plan, output, backend.inspector, 15
        )
        assert any(
            c.code == "EXTERNAL_SUBTITLE_CONTENT" and c.status == "error" for c in bad.checks
        )
        assert any(c.code == "RECOVERY_INTEGRITY" and c.status == "passed" for c in bad.checks)
        # A valid output with the wrong AC3 payload ordering must fail independently.
        reversed_plan = replace(
            plan,
            included=(
                plan.included[0],
                replace(plan.included[1], source_stream=plan.included[2].source_stream),
                replace(plan.included[2], source_stream=plan.included[1].source_stream),
                *plan.included[3:],
            ),
        )
        bad = FFprobeOutputValidator(media_tools[1]).validate(
            reversed_plan, output, backend.inspector, 15
        )
        assert any(c.code == "RECOVERY_INTEGRITY" and c.status == "error" for c in bad.checks)


@pytest.mark.parametrize(
    ("leading_bytes", "subtitles"), [(0, False), (190399, False), (190399, True)]
)
def test_ac3_byte_clock(
    tmp_path: Path, media_tools: tuple[str, str], leading_bytes: int, subtitles: bool
) -> None:
    """Preserve both AC3 tracks including the original zero prefix and decoded frame start."""
    backend, intent = avi(
        tmp_path, media_tools, 1, subtitles, seconds="6.4", leading_bytes=leading_bytes
    )
    source = intent.sources[0]
    assert all(s.properties.time_base == "1/56000" for s in source.streams[1:])
    original = hashlib.sha256(source.source.path.read_bytes()).digest()
    plan = confirmed(backend, intent)
    assert plan.recovering and plan.timestamp_policies[0].reason == "early_detection"
    result = backend.execute(
        ExecutionRequest(plan, plan.revision, plan.revision, backend.configuration),
        ExecutionControl(),
    )
    assert result.validation and result.validation.passed, (
        [c.code for c in result.validation.checks if c.status == "error"]
        if result.validation
        else result.state
    )
    assert result.published and result.cleanup_complete and not list(tmp_path.glob(".mediatrack-*"))
    assert hashlib.sha256(source.source.path.read_bytes()).digest() == original
    output = Path(intent.destination)
    for i, original_index in enumerate((2, 1), 1):
        before = packets(media_tools[1], source.source.path, original_index)
        after = packets(media_tools[1], output, i)
        assert [p["data_hash"] for p in before] == [p["data_hash"] for p in after]
        if leading_bytes:
            assert (
                before[0]["data_hash"]
                == "SHA256:" + hashlib.sha256(bytes(leading_bytes)).hexdigest()
            )
            assert before[0]["pts"] == after[0]["pts"] == 0
        for n, (a, b) in enumerate(
            zip(before[bool(leading_bytes) :], after[bool(leading_bytes) :], strict=True)
        ):
            assert a["pts"] == a["dts"] == leading_bytes + n * 1792
            assert b["pts"] == b["dts"] == (3400 if leading_bytes else 0) + 32 * n
            assert a["duration"] == 1792 and b["duration"] == 32
    for i, track in enumerate(intent.external_tracks, 3):
        assert read_srt(track.source.path, track.encoding).cues == subtitle_cues(
            output, i, "subrip", media_tools[1], 15
        )


def test_real_failure_then_fresh_review(
    tmp_path: Path, media_tools: tuple[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the unavailable initial sample is simulated. Both process outcomes are real."""
    from mediatrack_forge.domain.planning import TimestampPolicy

    backend, intent = avi(tmp_path, media_tools, 1, True, leading_bytes=190399)
    ref = intent.selections[0].reference
    with monkeypatch.context() as patch:
        patch.setattr(
            "mediatrack_forge.application.timestamp_review.sample_video",
            lambda *args: TimestampPolicy(ref.source, video_index=ref.index, sample="inconclusive"),
        )
        prior = confirmed(backend, intent)
        assert not prior.recovering
        failed = backend.execute(
            ExecutionRequest(prior, prior.revision, prior.revision, backend.configuration),
            ExecutionControl(),
        )
    assert failed.state == "failed" and failed.cleanup_complete and not failed.published
    assert failed.ffmpeg_diagnostic and failed.ffmpeg_diagnostic.unknown_timestamp_write
    assert backend.timestamps.can_return(prior)
    offer = backend.plan(intent)
    assert not offer.execution_allowed and not offer.recovering
    assert any(i.code == "TIMESTAMP_RECOVERY_AVAILABLE" for i in offer.issues)
    assert not Path(intent.destination).exists() and not list(tmp_path.glob(".mediatrack-*"))
    plan = confirmed(backend, replace(intent, timestamp_selection=ref))
    assert plan.timestamp_policies[0].reason == "late_selection"
    assert plan.revision not in (prior.revision, offer.revision)
    assert plan.selections == prior.selections and plan.external_tracks == prior.external_tracks
    result = backend.execute(
        ExecutionRequest(plan, plan.revision, plan.revision, backend.configuration),
        ExecutionControl(),
    )
    assert result.published and result.cleanup_complete and result.validation
    assert result.validation.passed and not backend.timestamps.can_return(prior)


def test_real_seek_window(tmp_path: Path, media_tools: tuple[str, str]) -> None:
    """Verify the later keyframe pattern without claiming a late mux failure."""
    backend, intent = avi(tmp_path, media_tools, 2, seconds="16")
    ref = intent.selections[0].reference
    assert backend.plan(intent).recovering
    tail = sample_video(
        ref, VideoClock.parse("25/1", "1/25"), media_tools[1], 5, None, late=True, slots=400
    )
    assert tail.sample == "qualified" and tail.reason == "late_selection"
    assert not Path(intent.destination).exists()


def test_cancel_review_probe(tmp_path: Path, media_tools: tuple[str, str]) -> None:
    """Cancel as soon as the real bounded native inspection process has launched."""
    backend, intent = avi(tmp_path, media_tools, 2)

    class StopAfterLaunch(CancellationToken):
        checks = 0

        def check(self) -> None:
            """Allow the preflight check, then cancel at the first process poll."""
            self.checks += 1
            if self.checks == 2:
                self.cancel()
            super().check()

    with pytest.raises(ExecutionFailure, match="PROCESS_CANCELLED"):
        backend.plan(intent, cancellation=StopAfterLaunch())
    assert set(tmp_path.iterdir()) == {intent.sources[0].source.path}


@pytest.mark.parametrize("event", ["running", "validating", "collision", "corruption", "changed"])
def test_no_publication(tmp_path: Path, media_tools: tuple[str, str], event: str) -> None:
    """Reject cancellation, lost identity, truncated media and a competing creator."""
    backend, intent = avi(tmp_path, media_tools, 2)
    intent = replace(
        intent, selections=(*intent.selections[:2], replace(intent.selections[2], include=False))
    )
    plan = confirmed(backend, intent)
    before = set(tmp_path.iterdir())
    output = Path(intent.destination)
    if event == "changed":
        intent.sources[0].source.path.touch()
        with intent.sources[0].source.path.open("ab") as stream:
            stream.write(b"changed")

    def listener(progress: ProgressEvent) -> None:
        """Intervene only at a known managed boundary."""
        if progress.phase == event:
            control.cancellation.cancel()
        if progress.phase == "validating":
            if event == "collision":
                output.write_bytes(b"competitor")
            if event == "corruption":
                (stage,) = set(tmp_path.iterdir()) - before
                staged = next(stage.iterdir()) if stage.is_dir() else stage
                staged.write_bytes(staged.read_bytes()[:512])

    control = ExecutionControl(listener=listener)
    result = RemuxExecutionService().execute(
        ExecutionRequest(plan, plan.revision, plan.revision, backend.configuration), control=control
    )
    assert not result.published and result.cleanup_complete and not control.callback_failed
    assert result.diagnostics[0].code == {
        "collision": "DESTINATION_COLLISION",
        "corruption": "OUTPUT_VALIDATION_FAILED",
        "changed": "CHANGED_INPUT",
    }.get(event, "PROCESS_CANCELLED")
    if event == "collision":
        assert output.read_bytes() == b"competitor"
        before.add(output)
    assert set(tmp_path.iterdir()) == before
