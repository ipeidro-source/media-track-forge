"""Independent streaming validation of mapped payloads, decode order and presentation."""

import hashlib
import re
import struct
import time
from fractions import Fraction
from pathlib import Path

from mediatrack_forge.application.control import CancellationToken
from mediatrack_forge.domain.media import MediaAsset
from mediatrack_forge.domain.planning import OperationPlan
from mediatrack_forge.domain.timing import VideoClock, rational, rescale
from mediatrack_forge.infrastructure.avi_slots import MAX_SLOTS, verify_slots
from mediatrack_forge.infrastructure.avi_timestamps import probe_binary
from mediatrack_forge.infrastructure.ffprobe import run_bounded

# Only this separately verified non-decoding prefix is admitted. No silence is inferred.
PREFIX_BYTES = 190399
PREFIX_HASH = "SHA256:" + hashlib.sha256(bytes(PREFIX_BYTES)).hexdigest()


def _digest(fields: dict[str, str], duration: int) -> str:
    digest = fields["data_hash"]
    if (
        not re.fullmatch("SHA256:[0-9a-f]{64}", digest)
        or not re.fullmatch("[K_][_]{1,2}", fields["flags"])
        or int(fields["duration"]) != duration
        or duration <= 0
    ):
        raise ValueError("Invalid packet identity or duration.")
    return digest


class VideoEvidence:
    """Track decode slots and presentation slots separately, including verified holes."""

    def __init__(self, clock: VideoClock, slots: int, output_tick: Fraction | None = None) -> None:
        self.output = output_tick is not None
        self.tick = output_tick or clock.tick
        self.ratio = clock.interval / self.tick
        if self.ratio < 1:
            raise ValueError("Insufficient video clock resolution.")
        self.duration = rescale(1, self.ratio)
        self.slots = slots
        self.payload = hashlib.sha256()
        self.positions = hashlib.sha256()
        self.display = hashlib.sha256()
        self.pending: dict[int, tuple[int, int | None]] = {}
        self.gaps: set[int] = set()
        self.count = self.frames = self.anchors = self.missing = 0
        self.decode_slot = 0
        # The measured reorder delay must be corroborated by original B anchors.
        self.display_slot = 1
        self.last_anchor = -1

    def packet(self, fields: dict[str, str]) -> None:
        """Record a video packet and check its position, size and timing."""
        digest = _digest(fields, self.duration)
        dts = int(fields["dts"])
        pos = int(fields["pos"])
        size = int(fields["size"])
        pts = None if fields["pts"] == "N/A" else int(fields["pts"])
        if (
            pos < 0
            or size <= 0
            or pos in self.pending
            or len(self.pending) >= 8
            or (self.output and pts is None)
        ):
            raise ValueError("Unverifiable video packet.")
        if self.output:
            if self.decode_slot in self.gaps:
                self.decode_slot += 1
        elif dts != rescale(self.decode_slot, self.ratio):
            # A single isolated hole is provisional until the AVI adapter proves it.
            if (
                len(self.gaps) >= MAX_SLOTS
                or self.last_anchor < 0
                or self.last_anchor <= max(self.gaps, default=-1)
                or self.display_slot > self.decode_slot
            ):
                raise ValueError("Unanchored video discontinuity.")
            self.gaps.add(self.decode_slot)
            self.decode_slot += 1
        if self.decode_slot >= self.slots or dts != rescale(self.decode_slot, self.ratio):
            raise ValueError("Unexpected video decode instant.")
        self.pending[pos] = (self.count, pts)
        if not self.output:
            self.positions.update(struct.pack("<QQ", pos, size))
        self.payload.update(digest.encode("ascii"))
        self.count += 1
        self.decode_slot += 1

    def frame(self, fields: dict[str, str]) -> None:
        """Match a decoded frame with its packet and expected display slot."""
        ordinal, pts = self.pending.pop(int(fields["pkt_pos"]))
        kind = fields["pict_type"]
        if self.display_slot in self.gaps:
            self.display_slot += 1
        if (
            kind not in ("I", "P", "B")
            or (self.frames == 0 and kind != "I")
            or fields["pts"] != ("N/A" if pts is None else str(pts))
            or (pts is not None and pts != rescale(self.display_slot, self.ratio))
        ):
            raise ValueError("Unverifiable display order or presentation instant.")
        if kind == "B":
            if pts is None or ordinal <= self.frames:
                raise ValueError("Missing reordered anchor.")
            self.anchors += 1
            self.last_anchor = self.display_slot
        if pts is None:
            self.missing += 1
        self.display.update(ordinal.to_bytes(8, "big") + kind.encode("ascii"))
        self.display_slot += 1
        self.frames += 1

    def finish(self) -> tuple[bytes, bytes, int]:
        """Check that the coverage is complete and return the final evidence."""
        if (
            self.pending
            or self.frames != self.count
            or self.frames + len(self.gaps) != self.slots
            or self.decode_slot != self.slots
            or self.display_slot != self.slots + 1
            or self.anchors < 2
            or self.last_anchor <= max(self.gaps, default=-1)
            or (not self.output and not self.missing)
        ):
            raise ValueError("Insufficient video coverage or anchors.")
        return self.payload.digest(), self.display.digest(), self.frames


class AudioEvidence:
    """Require one decoded AC3 frame per ordinary packet on its own stream clock."""

    def __init__(
        self, output: bool, time_base: str, rate: int, channels: int, layout: str | None = None
    ) -> None:
        self.output = output
        self.tick = rational(time_base)
        self.rate = rate
        self.channels = channels
        self.layout = layout
        self.sample_ticks = 1 / (rate * self.tick)
        self.duration = rescale(1536, self.sample_ticks)
        if self.duration < 1 or (not output and (1536 * self.sample_ticks).denominator != 1):
            raise ValueError("Unrepresentable AC3 interval.")
        self.payload = hashlib.sha256()
        self.count = self.frames = self.samples = 0
        self.prefix = False
        self.origin: int | None = None
        self.source_start = Fraction(0)
        self.pending_stamp: int | None = None

    def packet(self, fields: dict[str, str]) -> None:
        """Record an audio packet and check its timing."""
        digest = _digest(fields, self.duration)
        stamp = int(fields["dts"])
        size = int(fields["size"])
        if int(fields["pts"]) != stamp or self.pending_stamp is not None:
            raise ValueError("Missing or non-coincident AC3 timing.")
        if self.count == 0 and size == PREFIX_BYTES:
            if stamp != 0 or digest != PREFIX_HASH:
                raise ValueError("Unverified leading audio packet.")
            self.prefix = True
        else:
            if not 0 < size <= 3840 or (self.prefix and not self.output and size != self.duration):
                raise ValueError("Unexpected AC3 packet boundary.")
            if self.origin is None:
                self.origin = stamp
                if (not self.prefix and stamp != 0) or (
                    self.prefix and not self.output and stamp != PREFIX_BYTES
                ):
                    raise ValueError("Unverified audio origin.")
            expected = rescale(self.samples, self.sample_ticks)
            if self.prefix:
                # Rescale the sum once, including any fractional part of the origin.
                base = self.source_start / self.tick if self.output else Fraction(self.origin)
                expected = rescale(1, base + self.samples * self.sample_ticks)
            if stamp != expected:
                raise ValueError("Audio timing changed.")
            self.pending_stamp = stamp
        self.payload.update(digest.encode("ascii"))
        self.count += 1

    def frame(self, fields: dict[str, str]) -> None:
        """Match a decoded audio frame with its packet and check its properties."""
        # Some headers omit layout until the first decoded frame after the prefix.
        layout = fields["channel_layout"]
        if self.layout is None:
            self.layout = layout
        samples = int(fields["nb_samples"])
        if (
            int(fields["pts"]) != self.pending_stamp
            or samples != 1536
            or int(fields["channels"]) != self.channels
            or not layout
            or layout in ("unknown", "N/A")
            or layout != self.layout
        ):
            raise ValueError("Unverified AC3 frame.")
        self.samples += samples
        self.pending_stamp = None
        self.frames += 1

    def finish(self) -> tuple[bytes, str, Fraction, Fraction]:
        """Check that the coverage is complete and return the final evidence."""
        if (
            not self.frames
            or self.frames + int(self.prefix) != self.count
            or self.pending_stamp is not None
            or self.origin is None
            or not self.layout
        ):
            raise ValueError("Insufficient audio coverage.")
        return (
            self.payload.digest(),
            self.layout,
            Fraction(self.samples, self.rate),
            self.origin * self.tick,
        )

    def verify_copy(self, other: "AudioEvidence") -> None:
        """Raise ``ValueError`` unless the other stream is an exact copy with the expected start."""
        *before, start = self.finish()
        *after, observed = other.finish()
        expected = rescale(1, start / other.tick) * other.tick if start else Fraction(0)
        if (
            before != after
            or self.channels != other.channels
            or self.rate != other.rate
            or self.prefix != other.prefix
            or observed != expected
        ):
            raise ValueError("Audio payload, layout or timing changed.")


StreamEvidence = VideoEvidence | AudioEvidence


def scan(
    path: Path,
    streams: dict[int, StreamEvidence],
    binary: str,
    timeout: float,
    cancellation: CancellationToken | None,
) -> None:
    """Drain fixed-size records under one deadline, discarding unselected tracks."""

    def consume(row: bytes) -> None:
        """Consume allowlisted numeric fields and hashes only."""
        kind, *parts = row.decode("ascii").strip().split("|")
        if kind not in ("packet", "frame"):
            return
        fields = dict(part.split("=", 1) for part in parts if "=" in part)
        evidence = streams.get(int(fields["stream_index"]))
        if evidence is not None:
            if kind == "packet":
                evidence.packet(fields)
            else:
                evidence.frame(fields)

    run_bounded(
        [
            binary,
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-threads",
            "1",
            "-show_packets",
            "-show_frames",
            "-show_data_hash",
            "sha256",
            "-show_entries",
            "packet=stream_index,pts,dts,duration,pos,size,data_hash,flags:"
            "frame=stream_index,pts,pkt_pos,pict_type,nb_samples,channels,channel_layout:"
            "frame_side_data=:packet_side_data=",
            "-of",
            "compact",
            "-i",
            str(path),
        ],
        timeout,
        cancellation=cancellation,
        stdout_limit=1024**3,
        consume_line=consume,
        reject_errors=True,
    )


def recovery_clock(
    plan: OperationPlan,
    observed: MediaAsset,
    path: Path,
    executable: str | None,
    timeout: float,
    cancellation: CancellationToken | None,
) -> float:
    """Prove zero common translation from the original zero-based AVI and matched A/V."""
    binary = probe_binary(executable)
    before: dict[int, StreamEvidence] = {}
    after: dict[int, StreamEvidence] = {}
    slots = plan.timestamp_policies[0].video_slots
    if not slots:
        raise ValueError("Missing video timeline.")
    for item in plan.included:
        if item.input_index != 0:
            continue
        source = item.source_stream
        actual = observed.streams[item.output_index]
        props = source.properties
        target = actual.properties
        if (
            actual.index != item.output_index
            or actual.kind != source.kind
            or target.pixel_format != props.pixel_format
        ):
            raise ValueError("Unqualified stream properties.")
        if source.kind == "video":
            clock = VideoClock.parse(props.average_frame_rate, props.time_base)
            if rational(target.average_frame_rate) != clock.rate:
                raise ValueError("Changed frame rate.")
            before[source.index] = VideoEvidence(clock, slots)
            after[item.output_index] = VideoEvidence(clock, slots, rational(target.time_base))
        elif (
            source.kind == "audio"
            and props.time_base
            and target.time_base
            and props.channels
            and props.sample_rate_hz
            and props.channels == target.channels
            and props.sample_rate_hz == target.sample_rate_hz
        ):
            before[source.index] = AudioEvidence(
                False, props.time_base, props.sample_rate_hz, props.channels, props.channel_layout
            )
            after[item.output_index] = AudioEvidence(
                True, target.time_base, props.sample_rate_hz, props.channels, target.channel_layout
            )
        else:
            raise ValueError("Unsupported recovery track.")
    primary = plan.sources[0].source
    deadline = time.monotonic() + timeout
    scan(primary.path, before, binary, timeout, cancellation)
    for (index, original), recovered in zip(before.items(), after.values(), strict=True):
        original.finish()
        if isinstance(original, AudioEvidence) and isinstance(recovered, AudioEvidence):
            recovered.source_start = original.finish()[3]
        if isinstance(original, VideoEvidence) and isinstance(recovered, VideoEvidence):
            if original.gaps:
                verify_slots(
                    primary.path,
                    primary.size_bytes,
                    index,
                    slots,
                    original.gaps,
                    original.positions.digest(),
                    deadline,
                    cancellation,
                )
                recovered.gaps = original.gaps.copy()
    scan(path, after, binary, timeout, cancellation)
    for original, recovered in zip(before.values(), after.values(), strict=True):
        if isinstance(original, AudioEvidence) and isinstance(recovered, AudioEvidence):
            original.verify_copy(recovered)
        elif original.finish() != recovered.finish():
            raise ValueError("Video payload or display order changed.")
    # All mapped instants were verified on their own grids with no common translation.
    return 0.0
