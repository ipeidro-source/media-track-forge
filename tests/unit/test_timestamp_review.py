"""Policy, evidence, confirmation and fail-closed timing boundaries."""

import hashlib
import json
import sys
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
from unittest.mock import Mock

import pytest
from test_execution import service
from test_planning import asset, select, stream

from mediatrack_forge.application.control import CancellationToken
from mediatrack_forge.application.inspection import ProbeFailedError, ProbeTimeoutError
from mediatrack_forge.application.planning import OperationPlanningService
from mediatrack_forge.application.timestamp_review import TimestampReview, candidate
from mediatrack_forge.domain.execution import (
    ExecutionFailure,
    ExecutionRequest,
    ProcessConfiguration,
)
from mediatrack_forge.domain.planning import (
    OperationPlan,
    OutputProfile,
    StreamReference,
    TimestampPolicy,
)
from mediatrack_forge.domain.timing import VideoClock, rescale
from mediatrack_forge.infrastructure import avi_timestamps as avi
from mediatrack_forge.infrastructure.ffmpeg_arguments import build_arguments
from mediatrack_forge.infrastructure.ffmpeg_diagnostics import diagnose_failure
from mediatrack_forge.infrastructure.ffprobe import run_bounded
from mediatrack_forge.infrastructure.recovery_validation import AudioEvidence, VideoEvidence
from mediatrack_forge.ui.display import timing_text
from mediatrack_forge.ui.operation_plan_json import plan_document
from mediatrack_forge.ui.presentation_model import plan_text


@pytest.fixture
def base(tmp_path: Path) -> OperationPlan:
    """Build a pure unreviewed remux with a nonzero original video index."""
    source = asset(
        tmp_path,
        [
            dict(
                stream(3, "video", "mpeg4"),
                duration="16.0",
                avg_frame_rate="25/1",
                time_base="1/25",
            )
        ],
        name="input.avi",
    )
    source = replace(source, format=replace(source.format, name="avi"))
    return OperationPlanningService().plan(
        (source,), (select(source, 3),), OutputProfile("mkv", str(tmp_path / "out.mkv"))
    )


CLOCK = VideoClock.parse("25/1", "1/25")


def sample(pattern: str = "MMBBMB", start: int = 0, total: int = 6) -> bytes:
    """Model sparse anchors, valid reordering and incomplete evidence."""
    rows: list[dict[str, object]] = []
    for i, letter in enumerate(pattern, start):
        row: dict[str, object] = {
            "type": "packet",
            "stream_index": 3,
            "dts": i,
            "duration": 1,
            "flags": "K__" if i == start else "___",
            "pos": str(i + 100),
            "data_hash": f"SHA256:{i:064x}",
        }
        if letter != "M":
            row["pts"] = i if letter == "B" else i + 2
        rows.append(row)
    references = [i for i, x in enumerate(pattern) if x == "M"]
    order = [0]
    for k, i in enumerate(references[1:], 2):
        order.extend(range(i + 1, references[k] if k < len(references) else len(rows)))
        order.append(i)
    for i in order:
        picture = "I" if i == 0 else "P" if pattern[i] == "M" else "B"
        frame: dict[str, object] = {
            "type": "frame",
            "stream_index": 3,
            "pict_type": picture,
            "pkt_pos": rows[i]["pos"],
        }
        if "pts" in rows[i]:
            frame["pts"] = rows[i]["pts"]
        rows.append(frame)
    return json.dumps(
        {
            "streams": [
                {
                    "codec_tag_string": "XVID",
                    "avg_frame_rate": "25/1",
                    "time_base": "1/25",
                    "nb_frames": str(total),
                    "duration_ts": total,
                    "start_pts": 0,
                    "has_b_frames": 1,
                }
            ],
            "format": {"start_time": "0.000000"},
            "packets_and_frames": rows,
        }
    ).encode()


@pytest.mark.parametrize(
    ("pattern", "state"),
    [
        ("MMBBMB", "qualified"),
        ("MMBMBM", "qualified"),
        ("BBRBBB", "clean"),
        ("BBBBBB", "clean"),
        ("MMB", "inconclusive"),
        ("MMMMMM", "inconclusive"),
        ("MBBBBB", "inconclusive"),
        ("MMBRMB", "inconclusive"),
        ("MMBBBM", "qualified"),
    ],
)
def test_pattern(base: OperationPlan, pattern: str, state: str) -> None:
    """One absent PTS or complete reordered PTS cannot request generation."""
    ref = base.included[0].reference
    assert avi.classify(sample(pattern), ref, CLOCK, False).sample == state


@pytest.mark.parametrize(
    ("field", "value"),
    [("dts", 0), ("duration", 2), ("flags", "_C_"), ("stream_index", 0), ("pts", None)],
)
def test_bad_packet(base: OperationPlan, field: str, value: object) -> None:
    """Reject repeated DTS, variable duration, corruption and ambiguous values."""
    doc = json.loads(sample())
    doc["packets_and_frames"][2][field] = value
    assert (
        avi.classify(json.dumps(doc).encode(), base.included[0].reference, CLOCK, False).sample
        == "inconclusive"
    )


def test_scope_and_limits(base: OperationPlan, monkeypatch: pytest.MonkeyPatch) -> None:
    """Inspect only original candidate indices under explicit independent caps."""
    assert candidate(base) == (base.included[0].reference, CLOCK)
    assert base.timestamp_policies == (TimestampPolicy(base.sources[0].source),)
    assert candidate(replace(base, output=OutputProfile("mp4", "out.mp4"))) is None
    primary = base.sources[0]
    assert (
        candidate(
            replace(
                base, sources=(replace(primary, format=replace(primary.format, name="matroska")),)
            )
        )
        is None
    )
    assert (
        candidate(replace(base, sources=(replace(primary, streams=primary.streams * 2),))) is None
    )
    assert (
        candidate(
            replace(
                base,
                sources=(replace(primary, streams=(replace(primary.streams[0], codec="h264"),)),),
            )
        )
        is None
    )
    probe = Mock(
        side_effect=[
            ProbeTimeoutError("timeout"),
            b"{}",
            sample("BBBBBB", total=400),
            ExecutionFailure("PROCESS_CANCELLED"),
        ]
    )
    monkeypatch.setattr(avi, "probe_binary", lambda _: "ffprobe")
    monkeypatch.setattr(avi, "run_bounded", probe)
    token = CancellationToken()
    for _ in range(3):
        result = TimestampReview().review(base, ProcessConfiguration(), token)
        assert not result.recovering and "TIMESTAMP_SAMPLE_INCONCLUSIVE" in result.pending_warnings
    args, timeout = probe.call_args.args
    assert timeout == 5 and args[args.index("-read_intervals") + 1] == "%+#125"
    assert args[args.index("-select_streams") + 1] == "3" and "+genpts" not in args
    assert probe.call_args.kwargs == dict(
        cancellation=token, stdout_limit=131072, reject_errors=True
    )
    with pytest.raises(ExecutionFailure, match="PROCESS_CANCELLED"):
        TimestampReview().review(base, ProcessConfiguration(), token)


@pytest.mark.parametrize(
    "program",
    [
        "print('x'*4096)",
        "print('a'*3000);print('b'*3000)",
        "print('truncated',end='')",
        "import sys;print('problem',file=sys.stderr)",
    ],
)
def test_streaming_probe_fail_closed(program: str) -> None:
    """Reject oversized, truncated and error-bearing scans even on a zero exit."""
    rows: list[bytes] = []
    with pytest.raises(ProbeFailedError):
        run_bounded(
            [sys.executable, "-c", program],
            10,
            consume_line=rows.append,
            stdout_limit=5000,
            reject_errors=True,
        )
    assert len(rows) <= 1


def test_additional_primary_input_preserves_all(base: OperationPlan, tmp_path: Path) -> None:
    """Do not infer which primary is affected by an output index."""
    additional = asset(tmp_path, [stream(2, "video", "h264")])
    plan = OperationPlanningService().plan(
        (*base.sources, additional), (*base.selections, select(additional, 2)), base.output
    )
    assert candidate(plan) is None
    assert plan.timestamp_policies == tuple(TimestampPolicy(a.source) for a in plan.sources)
    assert plan.intrinsically_valid
    safe = replace(
        plan,
        acknowledged_warnings=frozenset(plan.pending_warnings),
        acknowledged_revision=plan.revision,
    )
    assert build_arguments(safe).count("-i") == 2 and "-fflags" not in build_arguments(safe)


def test_v4_rebuild_and_tampering(base: OperationPlan, monkeypatch: pytest.MonkeyPatch) -> None:
    """Even a self-consistent rehash cannot replace trusted policy regeneration."""
    ref = base.included[0].reference
    policy = avi.classify(sample(), ref, CLOCK, False)
    probe = Mock(return_value=policy)
    monkeypatch.setattr("mediatrack_forge.application.timestamp_review.sample_video", probe)
    review = TimestampReview()
    config = ProcessConfiguration()
    first = review.review(base, config)
    assert first.pending_warnings == ("TIMESTAMP_RECOVERY_REQUESTED",) and not first.arguments
    assert first.revision != base.revision and first.plan_version == 4
    doc = plan_document(first)
    assert doc["timestamp_policies"] == [
        {
            "source": dict(
                path=str(ref.source.path),
                size_bytes=ref.source.size_bytes,
                modified_time_ns=ref.source.modified_time_ns,
            ),
            "policy": "generate_missing_pts",
            "video_index": 3,
            "reason": "early_detection",
            "sample": "qualified",
            "evidence_sha256": policy.evidence_sha256,
            "missing_pts": True,
            "video_slots": 6,
        }
    ]
    accepted = replace(
        base,
        acknowledged_warnings=frozenset(first.pending_warnings),
        acknowledged_revision=first.revision,
    )
    plan = review.review(accepted, config)
    assert plan.arguments and plan.arguments[7:11] == (
        "-fflags",
        "+genpts",
        "-i",
        str(ref.source.path),
    )
    assert not review.review(
        replace(accepted, acknowledged_revision=base.revision), config
    ).execution_allowed
    bad_scope = replace(plan, timestamp_policies=(replace(policy, video_index=7),))
    with pytest.raises(ValueError):
        build_arguments(replace(bad_scope, acknowledged_revision=bad_scope.revision))
    for forged in (
        first,
        base,
        replace(plan, plan_version=3),
        bad_scope,
        replace(plan, arguments=plan.arguments + ("-fflags", "+genpts")),
        replace(plan, arguments=base.arguments),
        replace(plan, timestamp_policies=base.timestamp_policies),
        replace(plan, timestamp_policies=(replace(policy, reason="late_selection"),)),
    ):
        request = ExecutionRequest(forged, forged.revision, forged.revision)
        stage = Mock()
        result = service(request, staging=stage).execute(request)
        assert not result.published and result.diagnostics[0].code == "INVALID_PLAN"
        stage.allocate.assert_not_called()
    probe.return_value = replace(policy, evidence_sha256="b" * 64)
    request = ExecutionRequest(plan, plan.revision, plan.revision)
    assert service(request).execute(request).diagnostics[0].code == "INVALID_PLAN"
    stale = replace(request, confirmed_revision=base.revision)
    assert service(stale).execute(stale).diagnostics[0].code == "UNCONFIRMED_PLAN"


@pytest.mark.parametrize("assessed", [False, True])
def test_failure_navigation_is_not_recovery_authority(
    base: OperationPlan, monkeypatch: pytest.MonkeyPatch, assessed: bool
) -> None:
    """Re-enter unchanged intent even when the previous probe was skipped or inconclusive."""
    config = ProcessConfiguration()
    ref = base.included[0].reference
    unknown = TimestampPolicy(ref.source, video_index=ref.index, sample="inconclusive")
    probe = Mock(return_value=unknown)
    monkeypatch.setattr("mediatrack_forge.application.timestamp_review.sample_video", probe)
    reviewer = TimestampReview()
    prior = reviewer.review(base, config) if assessed else base
    failure = diagnose_failure(b"Can't write packet with unknown timestamp", -22)
    reviewer.finish(prior, failure)
    assert reviewer.can_return(prior)
    assert not reviewer.can_return(replace(prior, preserve_chapters=not prior.preserve_chapters))
    blocked = reviewer.review(base, config)
    assert not blocked.execution_allowed and not blocked.recovering
    assert "Inconclusive inspection" in plan_text(blocked)
    with pytest.raises(ExecutionFailure):
        reviewer.review(base, config, selection=ref)
    # A new qualified prefix requires a dedicated selection and a new acknowledgement.
    probe.return_value = avi.classify(sample("MM" + "BM" * 61 + "B", 0, 400), ref, CLOCK, False)
    offered = reviewer.review(base, config)
    assert not offered.execution_allowed and not offered.recovering
    assert any(i.code == "TIMESTAMP_RECOVERY_AVAILABLE" for i in offered.issues)
    selected = reviewer.review(base, config, selection=ref)
    assert selected.recovering and selected.revision not in (prior.revision, offered.revision)
    assert "TIMESTAMP_RECOVERY_REQUESTED" in selected.pending_warnings
    assert "explicitly selected after fresh inspection" in plan_text(selected)
    acknowledged = replace(
        base,
        acknowledged_warnings=frozenset(selected.pending_warnings),
        acknowledged_revision=selected.revision,
    )
    assert reviewer.review(acknowledged, config, selection=ref).execution_allowed
    with pytest.raises(ExecutionFailure):
        TimestampReview().review(acknowledged, config, selection=ref)
    reviewer.finish(selected, failure)
    assert not reviewer.can_return(selected)


def test_timing_details_and_unsupported_clocks(
    base: OperationPlan, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Distinguish unsupported input from a clean sample or non-AVI job."""
    ref = base.included[0].reference
    assert "Not applicable" in timing_text(TimestampPolicy(ref.source))
    policy = avi.classify(sample(), ref, CLOCK, False)
    assert "Qualified recovery required" in timing_text(policy)
    clean = avi.classify(sample("BBBBBB"), ref, CLOCK, False)
    assert "Later errors remain possible" in timing_text(clean)
    raw = json.loads(sample())
    raw["streams"][0]["codec_tag_string"] = "other"
    unsupported = avi.classify(json.dumps(raw).encode(), ref, CLOCK, False)
    assert "Unsupported profile" in timing_text(unsupported)
    primary = base.sources[0]
    audio = replace(
        primary.streams[0],
        index=4,
        kind="audio",
        codec="ac3",
        properties=replace(
            primary.streams[0].properties, time_base="1/44100", channels=6, sample_rate_hz=48000
        ),
    )
    primary = replace(primary, streams=(*primary.streams, audio))
    plan = OperationPlanningService().plan(
        (primary,), (select(primary, 3), select(primary, 4)), base.output
    )
    assert candidate(plan) == (ref, CLOCK)
    probe = Mock(return_value=policy)
    monkeypatch.setattr("mediatrack_forge.application.timestamp_review.sample_video", probe)
    reviewer = TimestampReview()
    result = reviewer.review(plan, ProcessConfiguration())
    probe.assert_called_once()
    assert not result.recovering and "Unsupported profile" in plan_text(result)
    assert "TIMESTAMP_RISK_UNVERIFIED" in result.pending_warnings
    assert "Missing video timestamps detected" in plan_text(result)
    reviewer.finish(result, diagnose_failure(b"Can't write packet with unknown timestamp", -22))
    assert reviewer.can_return(result)
    with pytest.raises(ExecutionFailure):
        reviewer.review(plan, ProcessConfiguration(), selection=ref)


def test_late_requires_fatal_evidence_and_fresh_sample(
    base: OperationPlan, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Separate an unknown-index fatal write from a generic warning."""
    ref = base.included[0].reference
    clean = avi.classify(sample("BBBBBB"), ref, CLOCK, False)
    clean = replace(clean, video_slots=400)
    later = avi.classify(sample("MBBMBB", 394, 400), ref, CLOCK, True)
    assert later.reason == "late_selection"
    probe = Mock(return_value=clean)
    monkeypatch.setattr("mediatrack_forge.application.timestamp_review.sample_video", probe)
    review = TimestampReview()
    config = ProcessConfiguration()
    normal = review.review(base, config)
    for message in (
        b"Timestamps are unset in a packet for stream 0",
        b"Invalid data found when processing input",
        b"Non-monotonically increasing DTS",
        b"Can't write packet with unknown timestamp\nInvalid data found when processing input",
        b"Can't write packet with unknown timestamp\nNon-monotonous DTS",
    ):
        review.finish(normal, diagnose_failure(message, 1))
        assert not review.matches(normal)
        with pytest.raises(ExecutionFailure):
            review.review(base, config, selection=ref)
    fatal = diagnose_failure(b"Can't write packet with unknown timestamp", -22)
    assert fatal.stream_index is None
    review.finish(normal, fatal)
    assert not review.matches(replace(normal, preserve_chapters=not normal.preserve_chapters))
    assert not review.review(base, config).intrinsically_valid
    probe.side_effect = [clean, later, clean, later, clean, later]
    offer = review.review(base, config)
    assert not offer.execution_allowed and not offer.recovering
    with pytest.raises(ExecutionFailure):
        review.review(base, config, selection=StreamReference(ref.source, 0))
    selected = review.review(base, config, selection=ref)
    assert selected.revision != offer.revision and selected.recovering and selected.pending_warnings
    review.finish(selected, fatal)
    assert not review.matches(normal)


def audio_row(stamp: int, step: int, *, padding: bool = False) -> dict[str, str]:
    """Describe a single synthetic AC3 clock event with no media payload retained."""
    size = 190399 if padding else 1792
    return dict(
        pts=str(stamp),
        dts=str(stamp),
        size=str(size),
        duration=str(step),
        flags="K__",
        data_hash="SHA256:" + hashlib.sha256(bytes(size)).hexdigest(),
    )


def decoded(stamp: int) -> dict[str, str]:
    """Supply positive evidence of one decoded 5.1 AC3 frame."""
    return dict(pts=str(stamp), channels="6", channel_layout="5.1(side)", nb_samples="1536")


def test_equivalent_clocks() -> None:
    """One AC3 frame spans one packet tick, 1792 byte ticks or 32 MKV ticks."""
    first = AudioEvidence(False, "4/125", 48000, 6)
    second = AudioEvidence(False, "1/56000", 48000, 6)
    out = AudioEvidence(True, "1/1000", 48000, 6)
    for item, ticks in [(first, 1), (second, 1792), (out, 32)]:
        for i in range(3):
            item.packet(audio_row(i * ticks, ticks))
            item.frame(decoded(i * ticks))
    assert first.finish() == second.finish() == out.finish()
    assert first.finish()[2] == Fraction(96, 1000)


@pytest.mark.parametrize(
    "defect",
    [
        "payload",
        "frame",
        "dropped",
        "shift",
        "drift",
        "boundary",
        "gap",
        "layout",
        "samples",
        "duration",
        "truncated",
    ],
)
def test_padding_and_first_frame_are_independent(defect: str) -> None:
    """Reject lost padding, invented frames and any unverified start or cadence change."""
    before = AudioEvidence(False, "1/56000", 48000, 6)
    before.packet(audio_row(0, 1792, padding=True))
    for k in range(2):
        stamp = 190399 + k * 1792
        before.packet(audio_row(stamp, 1792))
        before.frame(decoded(stamp))
    assert before.finish()[2:] == (Fraction(64, 1000), Fraction(190399, 56000))
    after = AudioEvidence(True, "1/1000", 48000, 6)
    after.source_start = before.finish()[3]
    with pytest.raises(ValueError):
        prefix = audio_row(0, 32, padding=True)
        if defect == "payload":
            prefix["data_hash"] = "SHA256:" + "a" * 64
        if defect != "dropped":
            after.packet(prefix)
        if defect == "frame":
            after.frame(decoded(0))
        for k in range(2):
            stamp = 3400 + 32 * k + int(defect == "shift") + int(defect == "drift") * k
            row = audio_row(stamp, 32)
            if defect == "boundary":
                row["size"] = "190399"
            if defect == "duration":
                row["duration"] = "31"
            after.packet(row)
            frame = decoded(stamp)
            if defect == "layout":
                frame["channel_layout"] = "5.1"
            if defect == "samples":
                frame["nb_samples"] = "1024"
            if defect != "gap":
                after.frame(frame)
            if defect == "truncated":
                break
        before.verify_copy(after)


@pytest.mark.parametrize("defect", ["start", "interior", "drift", "end", "payload", "missing"])
def test_elapsed_and_clock_are_independent(defect: str) -> None:
    """Constant offsets, drift, incomplete payloads and endpoint changes all fail."""
    before = AudioEvidence(False, "4/125", 48000, 6)
    after = AudioEvidence(True, "1/1000", 48000, 6)
    for i in range(5):
        row = dict(
            dts=str(i), pts=str(i), duration="1", data_hash="SHA256:" + "a" * 64, flags="K__"
        )
        row["size"] = "1792"
        before.packet(row)
        before.frame(
            {"pts": str(i), "nb_samples": "1536", "channels": "6", "channel_layout": "5.1(side)"}
        )
        if defect == "missing" and i == 4:
            break
        shift = {"start": 32, "interior": int(i == 2), "drift": i, "end": int(i == 4)}.get(
            defect, 0
        )
        row.update(dts=str(i * 32), pts=str(i * 32 + shift), duration="32")
        if defect == "payload" and i == 3:
            row["data_hash"] = "SHA256:" + "b" * 64
        if shift:
            with pytest.raises(ValueError):
                after.packet(row)
            return
        after.packet(row)
        after.frame(
            {
                "pts": str(i * 32),
                "nb_samples": "1536",
                "channels": "6",
                "channel_layout": "5.1(side)",
            }
        )
    assert before.finish() != after.finish()


@pytest.mark.parametrize("rate", ["25/1", "30/1", "24000/1001", "30000/1001", "50/1", "60000/1001"])
def test_absolute_grid_does_not_accumulate_rounding(rate: str) -> None:
    fps = Fraction(rate)
    clock = VideoClock.parse(rate, f"1/{fps.numerator * 3}")
    assert clock.step == fps.denominator * 3
    for i in (0, 1, 2, 3, 100, 111245, 2000000):
        exact = i * 1000 / fps
        stamp = rescale(i, clock.interval * 1000)
        assert abs(stamp - exact) <= Fraction(1, 2)
    if rate == "30/1":
        assert rescale(111245, clock.interval * 1000) == 3708167


@pytest.mark.parametrize(
    ("rate", "base", "step"),
    [
        (48000, "1/16000", 512),
        (48000, "1/48000", 1536),
        (32000, "1/1000", 48),
        (44100, "1/44100", 1536),
    ],
)
def test_sample_clock(rate: int, base: str, step: int) -> None:
    before = AudioEvidence(False, base, rate, 2)
    after = AudioEvidence(True, "1/1000", rate, 2)
    for i in range(120):
        for item, stamp, delta in [
            (before, i * step, step),
            (after, round(Fraction(i * 1536000, rate)), round(Fraction(1536000, rate))),
        ]:
            item.packet(audio_row(stamp, delta))
            frame = decoded(stamp)
            frame.update(channels="2", channel_layout="stereo")
            item.frame(frame)
    before.verify_copy(after)


@pytest.mark.parametrize(
    "error", ["wrong_picture", "missing_picture", "position", "duration", "clock"]
)
def test_risk_survives_insufficient_evidence(base: OperationPlan, error: str) -> None:
    doc = json.loads(sample())
    rows = doc["packets_and_frames"]
    if error == "wrong_picture":
        rows[7]["pict_type"] = "P"
    if error == "missing_picture":
        rows.pop()
    if error == "position":
        rows[7]["pkt_pos"] = rows[6]["pkt_pos"]
    if error == "duration":
        doc["streams"][0]["duration_ts"] = 7
    if error == "clock":
        doc["streams"][0]["time_base"] = "1/50"
    assessment = avi.classify(json.dumps(doc).encode(), base.included[0].reference, CLOCK, False)
    assert assessment.missing_pts and assessment.sample == "inconclusive"
    assert "Missing video timestamps" in timing_text(assessment)
    assert assessment.policy == "preserve"


def test_reject_incorrect_output_presentation_despite_valid_dts() -> None:
    stream = VideoEvidence(VideoClock.parse("30/1", "1/30"), 193, Fraction(1, 1000))
    stream.packet(
        dict(
            dts="0",
            pts="34",
            duration="33",
            pos="42",
            size="24",
            flags="K__",
            data_hash="SHA256:" + "a" * 64,
        )
    )
    with pytest.raises(ValueError, match="presentation"):
        stream.frame(dict(pts="34", pkt_pos="42", pict_type="I"))
