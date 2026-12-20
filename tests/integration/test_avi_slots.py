"""Variable reorder runs, rational rescaling and independently evidenced empty AVI slots."""

import hashlib
import os
import struct
import time
from pathlib import Path

import pytest

from mediatrack_forge.application.control import CancellationToken, ExecutionControl
from mediatrack_forge.domain.execution import (
    ExecutionFailure,
    ExecutionRequest,
    ProcessConfiguration,
    ProgressEvent,
)
from mediatrack_forge.domain.planning import StreamReference, TrackSelection
from mediatrack_forge.infrastructure.avi_slots import verify_slots
from mediatrack_forge.infrastructure.ffmpeg_process import FFmpegProcessRunner
from mediatrack_forge.ui.presentation_model import DesktopBackend, EditingIntent

from .conftest import generate
from .test_avi_recovery import byteclock, confirmed, packets

pytestmark = pytest.mark.integration


def add_slot(data: bytearray, at: int) -> bytes:
    """Insert a zero-size video chunk without changing a single compressed packet."""
    movie = data.index(b"movi")
    idx = data.index(b"idx1", movie)
    hdr = data.index(b"strh") + 8
    assert data[hdr : hdr + 4] == b"vids"
    for off in [data.index(b"avih") + 8 + 16, hdr + 32]:
        n = struct.unpack_from("<I", data, off)[0]
        assert n == 192
        struct.pack_into("<I", data, off, n + 1)
    entries = list(struct.iter_unpack("<4sIII", data[idx + 8 :]))
    slot = [i for i, e in enumerate(entries) if e[0] == b"00dc"][at]
    pos = entries[slot][2]
    assert data[movie + pos : movie + pos + 4] == b"00dc"
    new = (
        entries[:slot]
        + [(b"00dc", 0, pos, 0)]
        + [(tag, flags, p + 8, n) for tag, flags, p, n in entries[slot:]]
    )
    table = b"".join(struct.pack("<4sIII", *row) for row in new)
    blob = (
        data[: movie + pos]
        + b"00dc"
        + bytes(4)
        + data[movie + pos : idx]
        + b"idx1"
        + struct.pack("<I", len(table))
        + table
    )
    struct.pack_into("<I", blob, movie - 4, idx - movie + 8)
    struct.pack_into("<I", blob, 4, len(blob) - 8)
    return bytes(blob)


@pytest.fixture(scope="module")
def variants(
    tmp_path_factory: pytest.TempPathFactory, media_tools: tuple[str, str]
) -> tuple[bytes, bytes]:
    """Reuse the verified investigation pair if explicitly supplied. CI generates it once."""
    if root := os.getenv("MTF_AVI_REGRESSION_DIR"):
        plain = (Path(root) / "clock.avi").read_bytes()
        gap = (Path(root) / "slot.avi").read_bytes()
        assert hashlib.sha256(plain).hexdigest() == (
            "1ba08765a9956023a95bb01109f4b3615af54092b71774f8807530978a9b6175"
        )
        assert hashlib.sha256(gap).hexdigest() == (
            "2eb053339e33ca737003c11daf5dbd66608db9e1d5840a9aae0f9395f171b809"
        )
        return plain, gap
    folder = tmp_path_factory.mktemp("reordered")
    original, clock = folder / "variable.avi", folder / "clock.avi"
    generate(
        media_tools[0],
        [
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=128x96:rate=30:duration=6.4",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=48000:duration=6.4",
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "mpeg4",
            "-vtag",
            "XVID",
            "-threads",
            "1",
            "-bf",
            "2",
            "-b_strategy",
            "1",
            "-g",
            "30",
            "-c:a",
            "ac3",
            "-b:a",
            "128k",
            "-ac",
            "2",
        ],
        original,
    )
    byteclock(original, clock, 0)
    pattern = "".join("B" if "pts" in p else "M" for p in packets(media_tools[1], clock, 0))
    # Place the hole between reordered anchors beyond Review, independent of encoder decisions.
    at = pattern.index("BMB", 126) + 2
    plain = clock.read_bytes()
    return plain, add_slot(bytearray(plain), at)


@pytest.mark.parametrize("case", ["ordinary_clock", "gap", "gap_srt", "payload_loss", "bad_index"])
def test_variable_reordering(
    tmp_path: Path, media_tools: tuple[str, str], variants: tuple[bytes, bytes], case: str
) -> None:
    """Drive the real backend and reject even a probeable but shortened replacement."""
    data = variants[0 if case == "ordinary_clock" else 1]
    src = tmp_path / "variable.avi"
    if case == "bad_index":
        altered = bytearray(data)
        entry = empty_entry(data)
        struct.pack_into("<I", altered, entry + 4, 16)
        data = bytes(altered)
    src.write_bytes(data)
    ff, fp = media_tools
    b = DesktopBackend(ProcessConfiguration(ffmpeg=ff, ffprobe=fp))
    a = b.inspect(str(src))
    assert a.streams[0].properties.time_base == "1/30"
    assert a.streams[1].properties.time_base == "1/16000" and a.streams[1].properties.channels == 2
    out = tmp_path / "result.mkv"
    if case == "gap_srt":
        srt = tmp_path / "check.srt"
        srt.write_bytes("1\n00:00:04,300 --> 00:00:06,100\nCaf\u00e9\n".encode("utf-16"))
        tracks = b.import_subtitles((str(srt),))
    else:
        tracks = ()
    assets = (a, *(x for x, _ in tracks))
    intent = EditingIntent(
        assets,
        tuple(
            TrackSelection(StreamReference(x.source, s.index)) for x in assets for s in x.streams
        ),
        tuple(t for _, t in tracks),
        destination=str(out),
    )
    plan = confirmed(b, intent)
    policy = plan.timestamp_policies[0]
    assert policy.missing_pts and policy.reason == "early_detection"
    assert policy.video_slots == (192 if case == "ordinary_clock" else 193)
    if case == "payload_loss":
        short = tmp_path / "short.mkv"
        outcome = FFmpegProcessRunner().run(
            (
                ff,
                "-nostdin",
                "-v",
                "error",
                "-n",
                "-protocol_whitelist",
                "file",
                "-fflags",
                "+genpts",
                "-i",
                str(src),
                "-map",
                "0:0",
                "-map",
                "0:1",
                "-c",
                "copy",
                "-t",
                "5.2",
                str(short),
            ),
            20,
        )
        assert outcome.return_code == 0 and len(packets(fp, short, 0)) < 192

    def intervene(event: ProgressEvent) -> None:
        if case == "payload_loss" and event.phase == "validating":
            (stage,) = tmp_path.glob(".mediatrack-*")
            staged = next(stage.iterdir()) if stage.is_dir() else stage
            staged.write_bytes(short.read_bytes())

    control = ExecutionControl(listener=intervene)
    result = b.execute(
        ExecutionRequest(plan, plan.revision, plan.revision, b.configuration), control
    )
    assert src.read_bytes() == data and not control.callback_failed
    assert result.cleanup_complete and not list(tmp_path.glob(".mediatrack-*"))
    assert result.validation
    checks = {c.code: c.status for c in result.validation.checks}
    if case in ("payload_loss", "bad_index"):
        assert not out.exists() and not result.published
        assert checks["RECOVERY_INTEGRITY"] == "error"
        return
    assert result.published and checks["RECOVERY_INTEGRITY"] == "passed"
    if tracks:
        assert checks["EXTERNAL_SUBTITLE_CONTENT"] == "passed"
    for index in (0, 1):
        before = packets(fp, src, index)
        after = packets(fp, out, index)
        assert [p["data_hash"] for p in before] == [p["data_hash"] for p in after]
        if index == 0:
            assert len(before) == 192
            assert [p["dts"] for p in after] == [round(p["dts"] * 1000 / 30) for p in before]
            expected = [p["dts"] for p in before[1:]] + [policy.video_slots]
            assert sorted(p["pts"] for p in after) == [round(t * 1000 / 30) for t in expected]
        else:
            assert [p["pts"] for p in after] == list(range(0, len(before) * 32, 32))


def empty_entry(data: bytes | bytearray) -> int:
    idx = data.index(b"idx1") + 8
    return next(
        i
        for i in range(idx, len(data), 16)
        if data[i : i + 4] == b"00dc" and data[i + 12 : i + 16] == bytes(4)
    )


@pytest.mark.parametrize(
    "defect", ["header", "index", "unexplained", "truncated", "deadline", "cancel"]
)
def test_slot_proof_fails_closed(
    tmp_path: Path, variants: tuple[bytes, bytes], defect: str
) -> None:
    data = bytearray(variants[1])
    movie = data.index(b"movi")
    idx = data.index(b"idx1") + 8
    entry = empty_entry(data)
    gap = sum(data[i : i + 4] == b"00dc" for i in range(idx, entry, 16))
    fingerprint = hashlib.sha256()
    for tag, _, offset, size in struct.iter_unpack("<4sIII", data[idx:]):
        if tag == b"00dc" and size:
            fingerprint.update(struct.pack("<QQ", movie + offset + 8, size))
    if defect == "header":
        pos = movie + struct.unpack_from("<I", data, entry + 8)[0]
        struct.pack_into("<I", data, pos + 4, 1)
    if defect == "index":
        struct.pack_into("<I", data, entry + 8, 0xFFFFFFFF)
    if defect == "truncated":
        del data[-64:]
    src = tmp_path / "bad.avi"
    src.write_bytes(data)
    token = CancellationToken()
    if defect == "cancel":
        token.cancel()
    deadline = time.monotonic() + (0 if defect == "deadline" else 5)
    with pytest.raises(ExecutionFailure if defect == "cancel" else ValueError):
        verify_slots(
            src,
            len(data),
            0,
            193,
            {gap + int(defect == "unexplained")},
            fingerprint.digest(),
            deadline,
            token,
        )
