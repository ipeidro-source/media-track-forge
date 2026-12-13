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
                (100_000.0, 100_000.0),
                (21.0, 0.0),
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
                (0.0, 0.0),
                (21.0, 0.0),
                (0.0, 0.0),
                (31.0, 0.0),
            ]
        ),
    )
    with pytest.raises(ValueError):
        subtitle_clock.subtitle_clock_shift(plan, Path("output.mkv"), None, 30, None)


@pytest.mark.parametrize(
    "document",
    [
        {"streams": [], "format": {"start_time": "0"}},
        {"streams": [{"index": 0, "start_time": "NaN"}], "format": {"start_time": "0"}},
        {"streams": [{"index": 1, "start_time": "0"}], "format": {"start_time": "0"}},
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
