# Implementation brief for execution diagnostics, AVI recovery and Windows identity

**2026-12-20 · Merged in [PR #33](https://github.com/ipeidro-source/media-track-forge/pull/33).**
The owner functionally accepted A through D. Issues #28, #27, #30 and #34 are
closed. This brief records the implementation and acceptance criteria. See the
[UX record](ux-validation.md) for evidence and limits and the
[v0.1.1 pre-release notes](releases/v0.1.1.md) for user-facing changes.

## A — [#28](https://github.com/ipeidro-source/media-track-forge/issues/28) Execution diagnostics

1. Preserve the managed runner's 64 KiB per channel, overflow failure, draining, timeouts, process-tree containment, quiet Windows startup and cancellation precedence. Keep progress separate. Before discarding stderr, classify known signatures in infrastructure. An isolated warning on a successful run is not a failure.
2. Keep FFMPEG_FAILED as the stable primary process code. Pass immutable optional details through ProcessOutcome and ExecutionResult for remux and extraction. Include stage, category, actual exit code, known tool version, validated stream index when available, bounded sanitized excerpt and truncation flag. Do not infer a process error from independent validation, publication or cleanup failure. Preserve simultaneous cleanup diagnostics.
3. Distinguish missing timestamps from non-monotonic timestamps, invalid data, unsupported codec/container, permission, storage, read and write errors. Default to unknown on ambiguous, empty or malformed output. Match positive signatures and reconstruct safe lines from approved templates and validated fields. Drop unrecognized text. Never retain raw stderr in result objects, exceptions, repr, clipboard or files. Omit paths including UNC, names, credentials, URLs, media metadata, subtitle text and raw arguments. Limit rendered excerpts to 12 lines and 4096 UTF-8 bytes.
4. Execution shows an actionable summary, actual publication and cleanup states, expandable Technical details and explicit Copy diagnostics. Copy only the same safe report. Clear stale results at the next run. Handle clipboard and classification failures without changing job outcome or blocking cleanup. No telemetry or automatic persistence.

**Local implementation.** The shared runner classifies only failed FFmpeg exits.
Both execution services retain the stable code and optional immutable evidence.
Execution uses a single report for technical display and explicit copy.
See [execution](execution-and-validation-contract.md), [desktop](windows-desktop-ui.md)
and [test coverage](quality-and-testing.md). [Block A CI](https://github.com/ipeidro-source/media-track-forge/actions/runs/50477662059)
passed. The owner reproduced the original failure in the desktop app.

**A review gate.** Exercise real nonzero FFmpeg exit, known and unknown signatures, misleading warnings, empty, malformed and oversized output on both channels, private input, classifier exception, clipboard failure, timeout, cancellation, unsafe cleanup and successive jobs. Check native display and copied text. Owner acceptance requires understanding a controlled failure without a CLI run.

## B — [#27](https://github.com/ipeidro-source/media-track-forge/issues/27) Review before execution

### Evidence and qualification

The owner completed a direct AVI to MKV run without SRT using the following sanitized command. This is reproduction evidence only. Preserve product mappings and safety arguments.

```text
ffmpeg -fflags +genpts -n -i "input.avi" -map 0:v -map 0:a -c copy "prueba-genpts.mkv"
```

First reproduce a genuine failure without recovery and success with it on a synthetic MPEG4/XviD AVI with two distinct AC3 5.1 tracks. Record FFmpeg and ffprobe versions on Windows and Ubuntu, stream indices, PTS/DTS availability and independently measured timing. Include a healthy AVI and reordered frames as negative controls. Missing PTS alone may be benign. A mock, argument assertion or successful process exit cannot qualify a layout.

### Local Block B qualification and limits

Windows x64, Python 3.12.2, matched FFmpeg/ffprobe N-127043-g5a54fcf75e-20260930
and 6.1.1 essentials. The synthetic source uses 128×96 testsrc2, XVID-tagged MPEG4
at 25 fps, a 12-frame GOP and two distinct 48 kHz AC3 5.1 tracks. With one or
two B-frames the ordinary MKV mux failed with an unknown packet timestamp
(Windows 4294967274, signed -22). With zero B-frames the ordinary mux succeeded.
The 48-picture case has video index 0 with DTS 0 through 47 in 1/25 seconds.
With two B-frames the initial PTS are missing, missing, 2, 3, missing, 5, 6.
Both AC3 streams (1 and 2) start at zero with 32 ms packets. Each build preserved
its own audio packet count (61 or 60). Recovery preserved every selected packet
hash and yielded display PTS 40 through 1920 ms, ending at 1960 ms for 1920 ms
elapsed video. The 40 ms start is measured from original reordered anchors.
The 6.4-second case also exercises the sample boundary, reversed AC3 mapping
and three external subtitles. The [hosted Ubuntu job](https://github.com/ipeidro-source/media-track-forge/actions/runs/50646424340/job/156278000527)
passed the integration suite with FFmpeg and ffprobe 6.1.1.

The generalized Windows evidence also includes adaptive XVID at 30 fps with
stereo 48 kHz AC3, a 1/16000 audio clock and 512 ticks per decoded frame.
The synthetic indexed variant has 193 video slots and 192 pictures. The second
owner AVI has 111245 slots and 111244 pictures. Both retain an independently
verified empty video slot beyond the initial window. Different rounding phases
produce a 67 or 66 ms DTS interval. The second owner case passed local desktop
backend checks with and without synthetic UTF-16 SRT, including a cue crossing
the gap. The first owner case passed manual checks before generalization and
is unavailable for another run. Arithmetic cases alone do not qualify additional
real-media profiles.

**Eligibility and supporting evidence**

* One AVI primary and its single selected MPEG4/XVID video going to MKV keep
  the input flag and timing reference unambiguous. Other tags, codecs and
  muxers lack equivalent reordered-picture and clock evidence. External SRT
  retains independent cue validation. Chapters keep their ordinary policy.
* Require positive rational source clocks, integral source ticks per frame,
  zero format and video start and agreement between nb_frames and duration_ts
  on the source grid. These establish slot identity and a common origin without
  inferring frame count from a rounded decimal. A variable grid or a nonzero
  common translation requires different evidence. Missing integer evidence
  leaves inspection inconclusive.
* Sample video independently of the audio choice. Generation admits zero to
  two selected AC3 tracks, the tested bound on concurrent decoded tracks in
  this profile. Each needs a known rate, channel count and integral source
  ticks per AC3 frame. Other codecs or internal track types lack a matching
  payload and presentation validator. There is no channel-count or time-base
  allowlist. Full validation must prove the layout, payload and timing of
  each track. Unknown layout at inspection requires decoded layout evidence.
* Full recovery requires the one-slot reorder delay supported by the measured
  anchors. The eight-packet join bound rejects unbounded reorder queues and
  packed or missing pictures cannot satisfy the one-to-one mapping. The
  [index and timing contract](execution-and-validation-contract.md) limits
  gap handling to provable isolated empty slots and the audio prefix exception
  to the one measured non-decoding representation. Other cases fail safely.

The synthetic byte-clock control uses 448 kb/s AC3. An indexed zero-filled
190399-byte initial audio packet at zero has a declared duration of 32 ms
but produces no frame. The first decoded packet starts at byte tick 190399,
then each advances by 1792 ticks. MKV retains the prefix and presents decoded
frames at 3400 ms, 3432 ms and so on. The difference at the origin is one
byte tick, exactly the result of rounding to milliseconds. The independent
checks in the [execution and validation contract](execution-and-validation-contract.md) reject any
other prefix content, lost packet, invented frame or unexplained timing change.

Review probes only the selected original video. Limit each window to the smaller
of 125 packets and five seconds of slots rounded down, with the smaller of five
seconds and the configured process timeout, 128 KiB stdout and 64 KiB stderr.
At 30 fps this covers about 4.17 seconds. Require the full window or all remaining
slots for a shorter file. Six packets is the minimum tested sample for repeated
evidence. Require a key start, contiguous DTS from zero for a prefix, whole
frame durations and no corrupt/discard flags. Complete PTS preserve timestamps
even when reordered. A clean window never establishes whole-file integrity.

For missing PTS require a reorder indicator and join the sampled packet
positions to decoded pictures. Bind ordered compressed hashes to the revision.
Require an initial I picture, at least two missing I/P presentation times and
at least two reordered B anchors at their expected source ticks. Varying runs
of reference pictures are valid. A partial join, a gap inside the window,
malformed timing or exhausted budget is inconclusive. An unsupported profile
or inconclusive result cannot authorize generation. Show observed missing
timestamps even when the remaining evidence blocks recovery. Read-ahead and
seeks can touch additional bytes. No raw sample is stored.

After a nonzero missing-timestamp failure of an AVI to MKV preserve job with
selected primary video, require safe cleanup, no publication and the exact
failed revision to return. This includes inconclusive and inapplicable samples.
Refresh qualification against unchanged intent. A newly qualified prefix can
support explicit selection directly. If the fresh prefix is clean, also require
a trusted fatal unknown-timestamp write, matching prior clean evidence when
available and enough material for two windows. Seek one rate-derived window
before the end and check another bounded key-aligned window beyond the prefix.
At a seek only, the decoder may discard leading B pictures belonging to the
previous group. Permit at most seven such packets after the key, within the
eight-packet reorder bound, with PTS equal to DTS. Require all remaining
packet-to-picture joins and the same anchor proof. Require independent
video qualification even if the diagnostic index is unknown. A seek may land
too early or miss the defect.
Only explicit selection, reinspection and renewed confirmation enable generation.
Failure after recovery cannot offer a further attempt. A synthetic join with missing
PTS beginning at packet 160 muxed normally on both builds. Late failure tests
therefore use controlled evidence. No genuine late mux failure is claimed.

Use the [v4 fields](operation-plan-contract.md) and
[streaming integrity contract](execution-and-validation-contract.md).
The [owner accepted Block B](ux-validation.md) after confirming playback
and synchronization around the verified gap with subtitle integration on the
second AVI. Review detected the risk on a third independent AVI and recovery
completed. These observations do not establish support for arbitrary AVI layouts.
This recovery path was absent from the v0.1.0 pre-release.

### Review state transitions

- Start with inspected AVI to MKV and selected MPEG4 video. Apply the qualification predicates and independent packet, byte and wall-time limits above. Never scan the entire file just to enter Review.
- Run a cancellable bounded ffprobe packet sample in the worker. Inspect original selected video indices and usable DTS evidence. Bind results to the source snapshot and selected streams. Drop stale results after edits. Disable Execute while sampling. Treat unavailable, truncated or inconclusive evidence separately from clean evidence. Keep existing inspection failures blocking. An inconclusive optional sample cannot authorize recovery.
- With no qualified defect, retain preserve. Explain that sampling cannot exclude later errors. For a qualified early defect, require generate_missing_pts on that input before Execute. Show the risk and exact change in Review. Declining leaves execution blocked for that plan. Never silently change policy after confirmation.
- For a late matching failure, terminate normally with diagnostics and safe cleanup. Preserve edits, ordering, external tracks and metadata. Offer Return to Review and an explicit Generate missing timestamps control only for the affected eligible source. Bind eligibility to the failed operation and unchanged source. Selection creates a fresh revision requiring acknowledgement and confirmation. No background retry, loop or escalation after recovery fails. Never infer eligibility from generic I/O, corruption, non-monotonic DTS or unrelated warnings.
- Keep the engine independent of the GUI. Rebuild trusted eligibility from source evidence or a trusted failure record, never from arbitrary caller strings. If reinspection changes material evidence, require a new review. Do not expose arbitrary flags.

### Remux OperationPlan v4

Represent the policy per primary media input, keyed by its existing canonical source identity. Values are `preserve` and `generate_missing_pts`. Include policy, affected input, material reason (early detection or explicit late selection) and warning occurrences in the canonical revision. Exclude raw samples, volatile process text and generated arguments. Reject invalid combinations. Rebuild older plans. v3 acknowledgements and confirmations cannot authorize v4. Keep extraction and inspection schemas independent.

For recovery require `TIMESTAMP_RECOVERY_REQUESTED` acknowledgement against the exact revision and separate final confirmation. Suggested warning: “Some video timestamps are missing. FFmpeg will reconstruct them where possible. Timing may change. The output must pass independent validation before publication.”

Generate exactly one `-fflags +genpts` before the affected input's `-i`. Preserve file protocol restrictions, explicit maps, stream copy for audio/video, subtitle normalization and all managed output options. Never apply recovery to external SRT, other sources or all AVI files. No implicit clock shifts, frame-rate forcing or extra recovery flags.

### Independent validation and regression gate

- Preserve all current checks and timing budgets. Verify source identity and original hashes in tests, track count, explicit selection/order, dispositions, metadata, codec, resolution, channels, sample rate and compressed payload continuity. Compare ordered packet hashes for qualified fixtures. Require bounded independent production evidence for each copied stream. Fail closed if completeness cannot be proven.
- Check elapsed duration separately from common mux translation. Correlate source and output packets by identity. Use trustworthy original timing anchors, usable decode order and audio evidence. Account for reordering. Never assume DTS equals PTS. Check start, interior, end, continuity and drift. Neither a second run of the same generator nor the first three packets alone proves correctness.
- Preserve subtitle text, order, cue boundaries and relative timing against independently established media time. Never derive the clock correction from subtitle cues. Exercise no SRT, multiple SRTs, UTF-8, BOM UTF-16 and explicitly selected Windows-1252, including non-ASCII text.
- Cover clean, early, late, inconclusive, unsupported and unrecoverable cases, stale workers, policy tampering, changed sources, stale acknowledgements, excluded/reordered tracks, truncation, shifted audio, progressive drift, subtitle skew, cancellation, concurrent destination creation and staging cleanup. A validation failure publishes nothing.
- Keep [#25](https://github.com/ipeidro-source/media-track-forge/issues/25) and [#26](https://github.com/ipeidro-source/media-track-forge/issues/26) independent. If mux offsets prevent proof, record the blocker and stop recovery for that layout. Never widen tolerances.

## C — [#30](https://github.com/ipeidro-source/media-track-forge/issues/30) Windows icon

Preserve the [approved SVG master](../img/icon-concept.svg). Derive a high-quality PNG and multi-resolution ICO with legible small variants. Document reproducible generation and notices. Set native window/taskbar identity and embedded PE resources for both PyInstaller formats. Resolve packaged resources independently of the working directory. Test source startup, frozen onefile, onedir and the actual extracted portable ZIP. Inspect icon resources and sizes, verify startup and both packaged media operations, then check Windows shell, taskbar, title bar and DPI manually. Keep the existing banner and published binaries unchanged.

## D — [#34](https://github.com/ipeidro-source/media-track-forge/issues/34) Version and build provenance

Show the canonical version, Development or Packaged, the checkout revision and
clean or dirty state in the upper-right header throughout the wizard. Resolve
once at startup. Keep unknown provenance usable and explicit. Use the same
identity in technical results and Copy diagnostics, with a deterministic short
source fingerprint to distinguish local edits at one HEAD. Exclude paths, Git
messages, credentials and other private context. Preserve the excerpt limits.

Verify clean, dirty and unavailable development provenance, header layout,
diagnostic agreement and fallback on malformed data. Require offline frozen
startup without Git, matching embedded metadata and distribution provenance in
both builds and the extracted ZIP. See [ADR-055](decisions/0001-0057-architecture-decisions.md),
[desktop](windows-desktop-ui.md) and [distribution](windows-portable-distribution.md).

## Delivery and evidence

Run repository quality checks, unit and regression suites, real FFmpeg integration on Windows 2025 and Ubuntu 24.04, native Windows GUI and complete distribution validation. Retain the Python 3.11–3.13 Windows and 3.12 Ubuntu matrix. Record exact versions, commands, results, skips and sanitized limitations in the PR. Review the final head and CI result. Distinguish owner checks from automation.

Advanced command options [#32](https://github.com/ipeidro-source/media-track-forge/issues/32), NAS/SMB writes, transcoding and release automation changes are outside this PR.
