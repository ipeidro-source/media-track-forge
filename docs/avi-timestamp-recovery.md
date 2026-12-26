# AVI timestamp recovery contract

Some AVI files with reordered video (B-frames) have no presentation timestamp (PTS) in part of their packets, and FFmpeg can refuse to write them to MKV. The application can ask FFmpeg to generate them (`-fflags +genpts`), only for a qualified file, with an explicit decision and with independent proof of the result.

The plan fields are in the [operation plan contract](operation-plan-contract.md), and the reasons in ADR-052 and ADR-053 of the [decisions](decisions/0001-0057-architecture-decisions.md).

## Eligible operations

| Condition | Reason |
| --- | --- |
| One AVI source, one selected MPEG-4 Part 2 video tagged XVID, output MKV | Keeps the flag and the timing reference unambiguous |
| Positive rational clocks, whole source ticks per frame, format and video start at zero, `nb_frames` consistent with `duration_ts` | Establishes each frame slot and a common origin without rounding |
| Zero to two selected AC3 tracks with known rate and channels, and whole source ticks per AC3 frame | Only this audio has a payload and timing validator |
| Reorder delay of one slot, at most eight pending packets | Matches the measured evidence |

External SRT is allowed and keeps its own cue validation. Recovery never applies to an external subtitle, another source or an extraction. Any other case keeps the original timestamps and can fail safely. There is no list of allowed channel counts or time bases: the complete validation must prove each track.

Real media tests cover 25 fps with two multichannel 48 kHz AC3 tracks, and 30 fps with one stereo 48 kHz AC3 track, including an empty video slot. Tests of other rates check the arithmetic only and do not qualify more profiles.

## Sample in Review

`TimestampReview.review` probes only the selected video. A headless client must call it on the plan before collecting warnings, and again after rebuilding with acknowledgements.

- The window is the smaller of 125 packets and five seconds, with limits of five seconds of time or the probe timeout if it is lower, 128 KiB of stdout and 64 KiB of stderr. A shorter file must be sampled whole; six packets is the minimum.
- It requires an initial key frame, contiguous DTS from zero, whole frame durations and no corrupt or discarded packets.
- For missing PTS it also requires a reorder indicator, an initial I picture, at least two I/P pictures without PTS, at least two reordered B pictures at their expected time, and every packet matched to a decoded picture.

| Sample | Result |
| --- | --- |
| `not_applicable` | Another operation; timestamps are preserved |
| `unsupported` | The profile is outside the eligible set; never authorizes generation |
| `clean` | Preserve. It does not prove that the rest of the file is correct |
| `inconclusive` | Preserve, with a warning |
| `qualified` | Execution requires `generate_missing_pts` |

If PTS are missing but recovery cannot be verified, the plan preserves them and warns with `TIMESTAMP_RISK_UNVERIFIED`. Results are bound to the source and the selection; an edit discards them. No raw sample is stored.

## After a failed remux

The interface offers **Return to Review** when a `preserve` job from AVI to MKV with a selected primary video fails because of missing timestamps, nothing was published and cleanup is complete. The offer is bound to that exact revision and unchanged source.

The file is qualified again. If the new prefix qualifies, it is offered directly. If the prefix is clean, the failure must have been a fatal write with an unknown timestamp, and a second bounded window before the end must qualify. At that seek, up to seven leading B pictures of the previous group can be discarded. The seek can miss the defect.

A new qualification only makes the control **Generate missing timestamps** available. Selecting it creates a new revision that needs acknowledgement and confirmation. There is no automatic retry, and a failed recovery cannot offer another attempt.

## Proof before publication

The original AVI and the private MKV are read completely, without generating timestamps, within the packet scan timeout (300 seconds per file by default). The limits are 1 GiB of accumulated stdout per file, 4096 bytes per record and 64 KiB of stderr. Exceeding one, a probe error or incomplete coverage rejects the output.

### Video

- The ordered SHA-256 of the packets must match for each mapping.
- Packets are joined to decoded pictures by position within each file, and the display order and picture types are compared between files. There must be one picture per nonempty packet.
- Absolute slot `k`, at rate `R` and destination tick `T`, corresponds to the integer nearest to `k / (R × T)`, with ties rounded up. Rounded durations are never added.
- All available source PTS, including at least two reordered B pictures, must agree with decoding from slot zero and presentation from slot one. All output PTS and DTS, the last slot and the elapsed time must be on their grid.

This proves a zero translation between the clocks. The original missing PTS cannot be observed directly.

### Empty slots

An AVI can contain a slot without a picture. An isolated gap of two steps in the source DTS is accepted only if:

- there is an original B picture with PTS before and after it;
- the file is a classic RIFF AVI with one flat `movi` list and a bounded `idx1` index, whose positions and sizes match every nonempty video packet;
- the index entry has zero length and no flags, the physical chunk is empty, and the chunks around it are consistent;
- the MKV keeps the same time gap without a new picture or packet.

Consecutive gaps, conflicting offsets, other index forms, truncation or extra payload are rejected. The index check shares the scan deadline, with a table of at most 16 MiB, reads of 64 KiB, 64 gaps and 1024 header reads.

### AC3 audio

Each track is checked against its origin plus the decoded samples divided by its rate, converted once to its tick. PTS and DTS must coincide, with 1536 samples per frame, the same channels and consistent layout. There must be one decoded frame per packet and an origin of zero.

One measured exception exists: a first packet of exactly 190399 zero bytes in a byte clock produces no frame. It must be the same packet in the MKV, and the first decoded frame must start at source tick 190399. It is not trimmed and does not move other tracks.

### Subtitles

Text, order, count and timing within ±2 ms, as in every [external SRT](codec-and-srt-compatibility.md). The clock is never derived from the cues.

## Limits

- An operating system read in progress can delay cancellation, mainly on network sources.
- Long or slow sources can exceed the scan time and fail safely.
- A correct structure does not guarantee playback in every player.
