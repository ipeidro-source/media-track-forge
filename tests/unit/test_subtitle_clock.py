"""Clock alignment requires independent, consistent media evidence, never cue fitting."""

import json
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest
from test_execution import execution_request as execution_request

from mediatrack_forge.domain.execution import ExecutionRequest
from mediatrack_forge.infrastructure import subtitle_clock


def test_nonzero_input_origin_is_removed_before_measuring_mux_translation(
    execution_request: ExecutionRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        subtitle_clock,
        "video_clock",
        Mock(
            side_effect=[
                (100_000.0, ((100_000.0, "same"),)),
                (0.0, ((21.0, "same"),)),
            ]
        ),
    )
    assert (
        subtitle_clock.subtitle_clock_shift(
            execution_request.plan, Path("output.mkv"), None, 30, None
        )
        == 21
    )


def test_disagreeing_video_clocks_fail_closed(
    execution_request: ExecutionRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    video = next(s for s in execution_request.plan.included if s.source_stream.kind == "video")
    plan = replace(execution_request.plan, included=(video, replace(video, output_index=1)))
    monkeypatch.setattr(
        subtitle_clock,
        "video_clock",
        Mock(
            side_effect=[
                (0.0, ((0.0, "same"),)),
                (0.0, ((21.0, "same"),)),
                (0.0, ((0.0, "same"),)),
                (0.0, ((31.0, "same"),)),
            ]
        ),
    )
    with pytest.raises(ValueError):
        subtitle_clock.subtitle_clock_shift(plan, Path("output.mkv"), None, 30, None)


@pytest.mark.parametrize(
    "document",
    [
        {"packets": [], "format": {"start_time": "0"}},
        {
            "packets": [{"stream_index": 0, "pts_time": "NaN", "data_hash": "SHA256:" + "0" * 64}],
            "format": {"start_time": "0"},
        },
        {
            "packets": [{"stream_index": 1, "pts_time": "0", "data_hash": "SHA256:" + "0" * 64}],
            "format": {"start_time": "0"},
        },
    ],
)
def test_missing_invalid_or_wrong_identity_clock_evidence_is_rejected(
    document: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("shutil.which", lambda value: "ffprobe.exe")
    monkeypatch.setattr(
        subtitle_clock, "run_bounded", Mock(return_value=json.dumps(document).encode())
    )
    with pytest.raises((ValueError, KeyError)):
        subtitle_clock.video_clock(Path("synthetic.mkv"), 0, None, 30, None)


def test_packet_clock_does_not_trust_misleading_stream_start_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    digest = "SHA256:" + "a" * 64
    document = {
        "streams": [{"index": 0, "start_time": "0"}],
        "format": {"start_time": "0"},
        "packets": [{"stream_index": 0, "pts_time": "0.021", "data_hash": digest}],
    }
    probe = Mock(return_value=json.dumps(document).encode())
    monkeypatch.setattr("shutil.which", lambda value: "ffprobe.exe")
    monkeypatch.setattr(subtitle_clock, "run_bounded", probe)
    assert subtitle_clock.video_clock(Path("synthetic.mkv"), 0, None, 30, None) == (
        0.0,
        ((21.0, digest),),
    )
    assert "%+#3" in probe.call_args.args[0]
    assert "-show_data_hash" in probe.call_args.args[0]


@pytest.mark.parametrize("samples", [((21.0, "changed"),), ((21.0, "same"), (131.0, "same"))])
def test_clock_rejects_changed_payload_or_nonuniform_packet_translation(
    execution_request: ExecutionRequest,
    monkeypatch: pytest.MonkeyPatch,
    samples: tuple[tuple[float, str], ...],
) -> None:
    before = ((0.0, "same"),) if len(samples) == 1 else ((0.0, "same"), (100.0, "same"))
    monkeypatch.setattr(
        subtitle_clock,
        "video_clock",
        Mock(
            side_effect=[
                (0.0, before),
                (0.0, samples),
            ]
        ),
    )
    with pytest.raises(ValueError):
        subtitle_clock.subtitle_clock_shift(
            execution_request.plan, Path("output.mkv"), None, 30, None
        )
