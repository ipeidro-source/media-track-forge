"""Bounded review of the original AVI video clock without timestamp generation."""

import hashlib
import json
import os
import re
import shutil
from dataclasses import replace
from pathlib import Path
from typing import Any

from mediatrack_forge.application.control import CancellationToken
from mediatrack_forge.application.inspection import InspectionError
from mediatrack_forge.domain.planning import StreamReference, TimestampPolicy
from mediatrack_forge.domain.timing import VideoClock, rational
from mediatrack_forge.infrastructure.ffprobe import run_bounded

WINDOW = 125


def window_size(clock: VideoClock) -> int:
    """Return the number of frames in a sample: five seconds, up to a fixed limit."""
    return min(WINDOW, int(5 * clock.rate))


def probe_binary(executable: str | None) -> str:
    """Resolve the same native-only probe used for inspection."""
    binary = shutil.which(executable or "ffprobe")
    if binary is None or (os.name == "nt" and Path(binary).suffix.lower() not in (".exe", ".com")):
        raise ValueError("Native probe unavailable.")
    return binary


def _pictures(packets: list[dict[str, Any]], frames: list[dict[str, Any]], late: bool) -> bool:
    """Join original packet positions to decoded pictures and verify reordered anchors."""
    index = {p["pos"]: i for i, p in enumerate(packets)}
    if len(index) != len(packets) or not frames:
        return False
    # Seeking to a key picture can discard leading B pictures belonging to
    # the previous GOP. Only those between the key and next reference may be absent.
    skipped = len(packets) - len(frames)
    if skipped < 0 or skipped > (7 if late else 0):
        return False
    for i in range(1, skipped + 1):
        if packets[i].get("pts") != packets[i]["dts"]:
            return False
        del index[packets[i]["pos"]]
    anchors = 0
    references = 0
    for j, frame in enumerate(frames):
        i = index.pop(frame["pkt_pos"])
        packet = packets[i]
        kind = frame["pict_type"]
        pts = packet.get("pts")
        if (
            frame["stream_index"] != packet["stream_index"]
            or frame.get("pts") != pts
            or (j == 0 and (i != 0 or kind != "I"))
        ):
            return False
        if kind == "B":
            # The next decode slot is this picture's presentation slot.
            if i != j + skipped + 1 or pts != packet["dts"]:
                return False
            anchors += 1
        elif kind in ("I", "P") and pts is None and i <= j + skipped:
            references += 1
        else:
            return False
    return not index and anchors >= 2 and references >= 2


def classify(raw: bytes, video: StreamReference, clock: VideoClock, late: bool) -> TimestampPolicy:
    """Use only the original declared integer timeline and this bounded decode."""
    document = json.loads(raw)
    rows = document["packets_and_frames"]
    packets = [row for row in rows if row["type"] == "packet"]
    frames = [row for row in rows if row["type"] == "frame"]
    missing = any("pts" not in p for p in packets)
    unknown = TimestampPolicy(
        video.source, video_index=video.index, sample="inconclusive", missing_pts=missing
    )
    try:
        (stream,) = document["streams"]
        if stream["codec_tag_string"].upper() != "XVID":
            return replace(unknown, sample="unsupported")
        limit = window_size(clock)
        slots = int(stream["nb_frames"])
        if (
            rational(stream["time_base"]) != clock.tick
            or rational(stream["avg_frame_rate"]) != clock.rate
            or stream["has_b_frames"] not in (0, 1)
            or not 0 < slots <= 0xFFFFFFFF
            or stream["duration_ts"] != slots * clock.step
            or stream["start_pts"] != 0
            or not re.fullmatch(r"0(?:\.0+)?", document["format"]["start_time"])
            or not 6 <= len(packets) <= limit
        ):
            return unknown
        start, remainder = divmod(packets[0]["dts"], clock.step)
        if (
            remainder
            or (start < limit if late else start != 0)
            or len(packets) != min(limit, slots - start)
            or not packets[0]["flags"].startswith("K")
        ):
            return unknown
        for ordinal, packet in enumerate(packets, start):
            if (
                packet["stream_index"] != video.index
                or type(packet["dts"]) is not int
                or packet["dts"] != ordinal * clock.step
                or packet["duration"] != clock.step
                or int(packet["pos"]) < 0
                or not re.fullmatch(r"SHA256:[0-9a-f]{64}", packet["data_hash"])
                or not re.fullmatch("[K_][_]{1,2}", packet["flags"])
                or ("pts" in packet and type(packet["pts"]) is not int)
            ):
                return unknown
        if missing and (stream["has_b_frames"] != 1 or not _pictures(packets, frames, late)):
            return unknown
        evidence = json.dumps([stream, packets, frames], sort_keys=True).encode()
        measured = replace(
            unknown, video_slots=slots, evidence_sha256=hashlib.sha256(evidence).hexdigest()
        )
        if not missing:
            return replace(measured, sample="clean")
        return replace(
            measured,
            policy="generate_missing_pts",
            sample="qualified",
            reason="late_selection" if late else "early_detection",
        )
    except (
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        IndexError,
        OverflowError,
        ZeroDivisionError,
    ):
        return unknown


def sample_video(
    video: StreamReference,
    clock: VideoClock,
    executable: str | None,
    timeout: float,
    cancellation: CancellationToken | None,
    *,
    late: bool = False,
    slots: int | None = None,
) -> TimestampPolicy:
    """Inspect one bounded prefix or seek near the end after a matching failure."""
    try:
        limit = window_size(clock)
        if limit < 6:
            raise ValueError("Too few slots within the Review budget.")
        start = ""
        if late:
            if slots is None or slots < 2 * limit:
                raise ValueError("No independent later window.")
            micros = int((slots - limit) * clock.interval * 1000000)
            start = f"{micros // 1000000}.{micros % 1000000:06d}"
        raw = run_bounded(
            [
                probe_binary(executable),
                "-v",
                "error",
                "-protocol_whitelist",
                "file",
                "-threads",
                "1",
                "-select_streams",
                str(video.index),
                "-read_intervals",
                f"{start}%+#{limit}",
                "-show_packets",
                "-show_frames",
                "-show_data_hash",
                "sha256",
                "-show_entries",
                "packet=stream_index,pts,dts,duration,flags,pos,data_hash:"
                "frame=stream_index,pts,pkt_pos,pict_type:frame_side_data=:packet_side_data=:"
                "stream=codec_tag_string,has_b_frames,avg_frame_rate,time_base,nb_frames,duration_ts,start_pts:"
                "format=start_time",
                "-of",
                "json=compact=1",
                "-i",
                str(video.source.path),
            ],
            min(timeout, 5.0),
            cancellation=cancellation,
            stdout_limit=128 * 1024,
            reject_errors=True,
        )
        result = classify(raw, video, clock, late)
        if slots is None or result.video_slots == slots:
            return result
    except (
        InspectionError,
        OSError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        IndexError,
        OverflowError,
        RecursionError,
    ):
        pass
    return TimestampPolicy(video.source, video_index=video.index, sample="inconclusive")
