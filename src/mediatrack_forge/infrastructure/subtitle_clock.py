"""Measure subtitle clock translation from independent copied-video timing evidence."""

import json
import math
import os
import re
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
) -> tuple[float, tuple[tuple[float, str], ...]]:
    """Return the clock evidence that ffprobe reads from a video stream."""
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
            "-read_intervals",
            "%+#3",
            "-show_packets",
            "-show_data_hash",
            "sha256",
            "-show_entries",
            "packet=stream_index,pts_time,data_hash:format=start_time",
            "-of",
            "json",
            "-i",
            str(path),
        ],
        timeout,
        cancellation=cancellation,
    )
    document = json.loads(raw)
    packets = document["packets"]
    origin = float(document["format"]["start_time"]) * 1000
    if not isinstance(packets, list) or not 1 <= len(packets) <= 3 or not math.isfinite(origin):
        raise ValueError("Video timing evidence is missing or invalid")
    samples = []
    for packet in packets:
        pts = float(packet["pts_time"]) * 1000
        digest = packet["data_hash"]
        if (
            packet["stream_index"] != index
            or not math.isfinite(pts)
            or not isinstance(digest, str)
            or re.fullmatch(r"SHA256:[0-9a-f]{64}", digest) is None
        ):
            raise ValueError("Video timing packet identity is invalid")
        samples.append((pts, digest))
    return origin, tuple(samples)


def subtitle_clock_shift(
    plan: OperationPlan,
    output: Path,
    executable: str | None,
    timeout: float,
    cancellation: CancellationToken | None,
) -> float:
    """Return the common offset, in seconds, between the source and output video clocks."""
    shifts = []
    for selected in plan.included:
        if selected.source_stream.kind != "video":
            continue
        origin, before = video_clock(
            selected.reference.source.path,
            selected.reference.index,
            executable,
            timeout,
            cancellation,
        )
        _, after = video_clock(output, selected.output_index, executable, timeout, cancellation)
        # FFmpeg removes each input's format start offset, then a muxer may translate
        # every output stream together. Never derive the translation from subtitle cues.
        if len(before) != len(after):
            raise ValueError("Video clock packet counts differ")
        for (start, source_hash), (finish, output_hash) in zip(before, after, strict=True):
            if source_hash != output_hash:
                raise ValueError("Video clock packet payloads differ")
            shifts.append(finish - (start - origin))
    if not shifts or not all(math.isfinite(s) and abs(s - shifts[0]) <= 2 for s in shifts):
        raise ValueError("Copied video streams do not establish one common clock")
    return shifts[0]
