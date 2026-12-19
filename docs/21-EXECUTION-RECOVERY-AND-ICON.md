# 21 — Implementation brief for execution diagnostics, AVI recovery and Windows identity

Owner review, 2026-12-19. Only Block A has local implementation approval. Use one feature branch and one Draft PR. Read AGENTS.md, documents 00, 06, 14–20 and this brief before coding. Keep A, B and C independently reviewable in that order. Do not start implementation until authorized. Do not merge, tag, change v0.1.0, publish assets or select a release version.

## A — [#28](https://github.com/ipeidro-source/media-track-forge/issues/28) Execution diagnostics

1. Preserve the managed runner's 64 KiB per channel, overflow failure, draining, timeouts, process-tree containment, quiet Windows startup and cancellation precedence. Keep progress separate. Before discarding stderr, classify known signatures in infrastructure. An isolated warning on a successful run is not a failure.
2. Keep FFMPEG_FAILED as the stable primary process code. Pass immutable optional details through ProcessOutcome and ExecutionResult for remux and extraction. Include stage, category, actual exit code, known tool version, validated stream index when available, bounded sanitized excerpt and truncation flag. Do not infer a process error from independent validation, publication or cleanup failure. Preserve simultaneous cleanup diagnostics.
3. Distinguish missing timestamps from non-monotonic timestamps, invalid data, unsupported codec/container, permission, storage, read and write errors. Default to unknown on ambiguous, empty or malformed output. Match positive signatures and reconstruct safe lines from approved templates and validated fields. Drop unrecognized text. Never retain raw stderr in result objects, exceptions, repr, clipboard or files. Omit paths including UNC, names, credentials, URLs, media metadata, subtitle text and raw arguments. Limit rendered excerpts to 12 lines and 4096 UTF-8 bytes.
4. Execution shows an actionable summary, actual publication and cleanup states, expandable Technical details and explicit Copy diagnostics. Copy only the same safe report. Clear stale results at the next run. Handle clipboard and classification failures without changing job outcome or blocking cleanup. No telemetry or automatic persistence.

**Local implementation.** The shared runner classifies only failed FFmpeg exits.
Both execution services retain the stable code and optional immutable evidence.
Execution uses a single report for technical display and explicit copy.
See [execution](15-EXECUTION-AND-VALIDATION-CONTRACT.md), [desktop](17-WINDOWS-DESKTOP-UI.md)
and [test coverage](07-QUALITY-AND-TESTING.md). Hosted CI and manual owner acceptance
remain pending. Blocks B and C are specifications only.

**A review gate.** Exercise real nonzero FFmpeg exit, known and unknown signatures, misleading warnings, empty, malformed and oversized output on both channels, private input, classifier exception, clipboard failure, timeout, cancellation, unsafe cleanup and successive jobs. Check native display and copied text. Owner acceptance requires understanding a controlled failure without a CLI run.

## B — [#27](https://github.com/ipeidro-source/media-track-forge/issues/27) Review before execution

### Evidence and qualification

The owner completed a direct AVI to MKV run without SRT using the following sanitized command. This is reproduction evidence only. Preserve product mappings and safety arguments.

```text
ffmpeg -fflags +genpts -n -i "input.avi" -map 0:v -map 0:a -c copy "prueba-genpts.mkv"
```

First reproduce a genuine failure without recovery and success with it on a synthetic MPEG4/XviD AVI with two distinct AC3 5.1 tracks. Record FFmpeg and ffprobe versions on Windows and Ubuntu, stream indices, PTS/DTS availability and independently measured timing. Include a healthy AVI and reordered frames as negative controls. Missing PTS alone may be benign. A mock, argument assertion or successful process exit cannot qualify a layout.

### Review state transitions

- Start with inspected AVI to MKV, selected MPEG4 video and a demonstrated recoverable signature. This is a candidate qualification matrix. Finalize the predicate and sample limits against fixtures before enabling it. Suggested initial window is five seconds with independent packet, byte and wall-time caps. Never scan the entire file just to enter Review.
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
- Preserve subtitle text, order, cue boundaries and relative timing against independently established media time. Never derive the clock correction from subtitle cues. Exercise no SRT, multiple SRTs, UTF-8, BOM UTF-16 and explicitly selected Windows-1252, including non-ASCII text. Owner will test the original AVI with SRT in the application.
- Cover clean, early, late, inconclusive, unsupported and unrecoverable cases, stale workers, policy tampering, changed sources, stale acknowledgements, excluded/reordered tracks, truncation, shifted audio, progressive drift, subtitle skew, cancellation, concurrent destination creation and staging cleanup. A validation failure publishes nothing.
- Keep [#25](https://github.com/ipeidro-source/media-track-forge/issues/25) and [#26](https://github.com/ipeidro-source/media-track-forge/issues/26) independent. If mux offsets prevent proof, record the blocker and stop recovery for that layout. Never widen tolerances.

## C — [#30](https://github.com/ipeidro-source/media-track-forge/issues/30) Windows icon

Preserve the [approved SVG master](../img/icon-concept.svg). Derive a high-quality PNG and multi-resolution ICO with legible small variants. Document reproducible generation and notices. Set native window/taskbar identity and embedded PE resources for both PyInstaller formats. Resolve packaged resources independently of the working directory. Test source startup, frozen onefile, onedir and the actual extracted portable ZIP. Inspect icon resources and sizes, verify startup and both packaged media operations, then check Windows shell, taskbar, title bar and DPI manually. Keep the existing banner and published binaries unchanged.

## Delivery and evidence

Run repository quality checks, unit and regression suites, real FFmpeg integration on Windows 2025 and Ubuntu 24.04, native Windows GUI and complete distribution validation. Retain the Python 3.11–3.13 Windows and 3.12 Ubuntu matrix. Record exact versions, commands, results, skips and sanitized limitations in the PR. Review the final head and CI result. Distinguish owner checks from automation.

Advanced command options [#32](https://github.com/ipeidro-source/media-track-forge/issues/32), NAS/SMB writes, transcoding and release automation changes are outside this PR.
