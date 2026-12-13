"""Measure subtitle clock translation from independent copied-video timing evidence."""

import json
import math
import os
import shutil
from pathlib import Path

from mediatrack_forge.application.control import CancellationToken
from mediatrack_forge.domain.planning import OperationPlan
from mediatrack_forge.infrastructure.ffprobe import run_bounded


def video_clock(
    path: Path,
    index: int,
    executable: str | None,
    timeout: float,
    cancellation: CancellationToken | None,
) -> tuple[float, float]:
    binary = shutil.which(executable or "ffprobe")
    if binary is None or (os.name == "nt" and Path(binary).suffix.lower() not in (".exe", ".com")):
        raise ValueError("Video timing probe unavailable")
    raw = run_bounded(
        [
            binary,
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-select_streams",
            str(index),
            "-show_entries",
            "stream=index,start_time:format=start_time",
            "-of",
            "json",
            "-i",
            str(path),
        ],
        timeout,
        cancellation=cancellation,
    )
    document = json.loads(raw)
    streams = document["streams"]
    if len(streams) != 1 or streams[0]["index"] != index:
        raise ValueError("Video timing stream identity is invalid")
    start = float(streams[0]["start_time"]) * 1000
    origin = float(document["format"]["start_time"]) * 1000
    if not math.isfinite(start) or not math.isfinite(origin):
        raise ValueError("Video timing evidence is not finite")
    return start, origin


def subtitle_clock_shift(
    plan: OperationPlan,
    output: Path,
    executable: str | None,
    timeout: float,
    cancellation: CancellationToken | None,
) -> float:
    shifts = []
    for selected in plan.included:
        if selected.source_stream.kind != "video":
            continue
        before, origin = video_clock(
            selected.reference.source.path,
            selected.reference.index,
            executable,
            timeout,
            cancellation,
        )
        after, _ = video_clock(output, selected.output_index, executable, timeout, cancellation)
        # FFmpeg removes each input's format start offset, then a muxer may translate
        # every output stream together. Never derive the translation from subtitle cues.
        shifts.append(after - (before - origin))
    if not shifts or not all(math.isfinite(s) and abs(s - shifts[0]) <= 2 for s in shifts):
        raise ValueError("Copied video streams do not establish one common clock")
    return shifts[0]
